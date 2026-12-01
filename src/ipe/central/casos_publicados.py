"""0.100.146: pacotes de casos **publicados** no servidor do Ipê, numa pasta do mesmo endereço do Ipê Web
(`http://servidor/casosmama/`). Quem abre não precisa de usuário e senha do Ipê: o acesso é livre ou pede só uma
palavra-chave que quem publicou escolheu.

O pacote é o mesmo da exportação em pasta (o Ipê Web em modo caso + os exames anonimizados), sem os lançadores. Fica em
`<pasta do servidor>/CasosPublicados/<nome>/`; a lista (nome, título, palavra-chave em hash) em `publicados.json`.
O servidor chama `tratar()` antes de qualquer rota: se o primeiro trecho do endereço é um caso publicado, quem responde
é este módulo — e só ele; nada do resto do servidor (API, DICOMweb, banco) fica ao alcance de quem tem só a palavra-chave.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import threading
import time
import unicodedata
from http import cookies
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

log = logging.getLogger(__name__)

#: o que já é rota do servidor (ou do navegador) e não pode virar nome de pasta
RESERVADOS = {"api", "dicomweb", "web", "assets", "favicon.ico", "robots.txt", "static", "wado", "ipe"}

_SEGREDO = secrets.token_bytes(32)          # novo a cada partida do servidor: os cookies de palavra-chave caem
_TENTATIVAS: dict[str, list[float]] = {}    # endereço -> instantes dos erros de palavra-chave
_LOCK = threading.Lock()

PAGINA_ENTRAR = """<!doctype html><html lang="pt"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{titulo}</title><style>
body{{font-family:system-ui,sans-serif;background:#16181d;color:#e8e8ea;display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0}}
form{{background:#20232a;padding:28px 30px;border-radius:12px;max-width:340px;width:calc(100% - 40px);box-shadow:0 6px 30px #0008}}
h1{{font-size:19px;margin:0 0 6px}}p{{margin:0 0 16px;color:#a9adb8;font-size:14px}}
input{{width:100%;box-sizing:border-box;padding:10px;border-radius:7px;border:1px solid #444a57;background:#14161a;color:#fff;font-size:16px}}
button{{margin-top:12px;width:100%;padding:10px;border:0;border-radius:7px;background:#e8b923;color:#222;font-size:16px;font-weight:600;cursor:pointer}}
.e{{color:#ff8a80;margin-top:10px;font-size:14px;min-height:18px}}</style></head><body>
<form method="post" action="__entrar"><h1>{titulo}</h1>
<p>Palavra-chave / Keyword / Palabra clave</p>
<input type="password" name="palavra" autofocus autocomplete="off"><button type="submit">Entrar / Enter / Entrar</button>
<div class="e">{aviso}</div></form></body></html>"""


def nome_valido(texto: str) -> str:
    """O nome da pasta no endereço: minúsculas, sem acento, letras, números, hífen e sublinhado ("Casos Mama" →
    "casos-mama"). Vazio se não sobrar nada ou se for um nome do próprio servidor."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower().strip()
    t = re.sub(r"[^a-z0-9_-]+", "-", t).strip("-_")[:40]
    return "" if (not t or t in RESERVADOS) else t


def _hash(sal: str, palavra: str) -> str:
    return hashlib.sha256((sal + palavra).encode("utf-8")).hexdigest()


def _tipo(alvo: Path) -> str:
    tipo = mimetypes.guess_type(alvo.name)[0] or "application/octet-stream"
    if alvo.suffix == ".wasm":
        tipo = "application/wasm"
    elif alvo.suffix in (".js", ".mjs"):
        tipo = "text/javascript"
    if tipo.startswith("text/") or tipo == "application/json":
        tipo += "; charset=utf-8"
    return tipo


def _ips_locais() -> list[str]:
    import socket
    achados: list[str] = []
    try:
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        u.connect(("192.0.2.1", 9))                  # não manda nada: só descobre a interface de saída
        achados.append(u.getsockname()[0])
        u.close()
    except OSError:
        pass
    try:
        for r in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = r[4][0]
            if ip not in achados and not ip.startswith(("127.", "169.254.")):
                achados.append(ip)
    except OSError:
        pass
    return [i for i in achados if not i.startswith("127.")]


def enderecos(srv, nome: str) -> list[str]:
    """Os endereços do caso publicado: pelo nome do computador, pelos IPs e (por último) pelo próprio computador."""
    import socket
    porta = int(getattr(srv, "port", 0) or 0)
    esquema = getattr(srv, "scheme", "http")
    sufixo = "" if porta in (0, 80, 443) else f":{porta}"
    hosts = []
    try:
        hosts.append(socket.gethostname())
    except OSError:
        pass
    hosts += _ips_locais()
    hosts.append("127.0.0.1")
    vistos, out = set(), []
    for h in hosts:
        if h and h not in vistos:
            vistos.add(h)
            out.append(f"{esquema}://{h}{sufixo}/{nome}/")
    return out


class Publicados:
    def __init__(self, raiz: Path):
        self.raiz = Path(raiz)
        self._cache: tuple[float, dict] | None = None

    # ------------------------------------------------------------------ lista
    @property
    def arquivo(self) -> Path:
        return self.raiz / "publicados.json"

    def _ler(self) -> dict:
        try:
            m = self.arquivo.stat().st_mtime
        except OSError:
            return {}
        if self._cache is not None and self._cache[0] == m:
            return self._cache[1]
        try:
            d = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        self._cache = (m, d)
        return d

    def _gravar(self, d: dict) -> None:
        self.raiz.mkdir(parents=True, exist_ok=True)
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.arquivo)
        self._cache = None

    def listar(self) -> list[dict]:
        """[{nome, titulo, casos, bytes, quando, com_palavra}], do mais novo para o mais antigo."""
        out = []
        for nome, v in self._ler().items():
            out.append({"nome": nome, "titulo": v.get("titulo", nome), "casos": int(v.get("casos", 0)),
                        "bytes": int(v.get("bytes", 0)), "quando": v.get("quando", ""),
                        "com_palavra": bool(v.get("hash"))})
        return sorted(out, key=lambda x: x["quando"], reverse=True)

    def existe(self, nome: str) -> bool:
        return nome in self._ler() and self.pasta(nome).is_dir()

    def pasta(self, nome: str) -> Path:
        return self.raiz / nome

    # ------------------------------------------------------------------ publicar / tirar
    def pasta_nova(self, nome: str) -> Path:
        """Pasta de trabalho (vazia) onde o pacote é montado antes de entrar no ar."""
        p = self.raiz / f".novo-{nome}"
        shutil.rmtree(p, ignore_errors=True)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def publicar(self, nome: str, montada: Path, titulo: str, palavra: str = "", casos: int = 0,
                 tamanho: int = 0) -> None:
        """Põe no ar a pasta `montada` com o nome `nome`, trocando a que já estava (de uma vez só)."""
        if nome != nome_valido(nome):
            raise ValueError("nome de pasta inválido")
        alvo = self.pasta(nome)
        velho = self.raiz / f".velho-{nome}"
        shutil.rmtree(velho, ignore_errors=True)
        if alvo.exists():
            os.replace(alvo, velho)
        os.replace(montada, alvo)
        shutil.rmtree(velho, ignore_errors=True)
        d = dict(self._ler())
        v = {"titulo": titulo or nome, "casos": casos, "bytes": tamanho,
             "quando": time.strftime("%Y-%m-%d %H:%M:%S")}
        if palavra:
            sal = secrets.token_hex(8)
            v["sal"], v["hash"] = sal, _hash(sal, palavra)
        d[nome] = v
        self._gravar(d)

    def trocar_palavra(self, nome: str, palavra: str) -> None:
        d = dict(self._ler())
        if nome not in d:
            raise KeyError(nome)
        v = dict(d[nome])
        v.pop("sal", None)
        v.pop("hash", None)
        if palavra:
            v["sal"] = secrets.token_hex(8)
            v["hash"] = _hash(v["sal"], palavra)
        d[nome] = v
        self._gravar(d)

    def tirar(self, nome: str) -> bool:
        """Tira do ar e apaga os arquivos."""
        d = dict(self._ler())
        if nome not in d:
            return False
        d.pop(nome)
        self._gravar(d)
        shutil.rmtree(self.pasta(nome), ignore_errors=True)
        return True

    # ------------------------------------------------------------------ servir
    def _cookie(self, nome: str, v: dict) -> str:
        return hmac.new(_SEGREDO, f"{nome}:{v.get('hash', '')}".encode(), hashlib.sha256).hexdigest()

    def _bloqueado(self, ip: str) -> bool:
        agora = time.time()
        with _LOCK:
            vivos = [t for t in _TENTATIVAS.get(ip, []) if agora - t < 600]
            _TENTATIVAS[ip] = vivos
            return len(vivos) >= 5

    def _errou(self, ip: str) -> None:
        with _LOCK:
            _TENTATIVAS.setdefault(ip, []).append(time.time())

    def tratar(self, h, method: str) -> bool:
        """Chamado pelo servidor com o tratador da requisição `h` (BaseHTTPRequestHandler do Ipê). Devolve True se o
        endereço era de um caso publicado e a resposta já foi dada."""
        dados = self._ler()
        if not dados:
            return False
        cru = urlsplit(h.path).path
        partes = [p for p in cru.split("/") if p != ""]
        if not partes:
            return False
        nome = unquote(partes[0])
        v = dados.get(nome)
        if v is None or not self.pasta(nome).is_dir():
            return False
        if method not in ("GET", "HEAD", "POST"):
            h._error(405, "método não permitido")
            return True
        if len(partes) == 1 and not cru.endswith("/"):                  # /casosmama → /casosmama/
            h._send(301, b"", "text/plain", {"Location": f"/{partes[0]}/"})
            return True
        resto = [unquote(p) for p in partes[1:]]
        ip = h.client_address[0]
        https = bool(h.central.certfile)
        if v.get("hash"):
            if resto == ["__entrar"] and method == "POST":
                return self._entrar(h, nome, v, ip, https)
            if not self._autorizado(h, nome, v):
                if "text/html" in (h.headers.get("Accept") or ""):
                    h._send(401, PAGINA_ENTRAR.format(titulo=v.get("titulo", nome), aviso="").encode("utf-8"),
                            "text/html; charset=utf-8")
                else:
                    h._error(401, "palavra-chave necessária")
                return True
        if method == "POST":
            h._error(405, "método não permitido")
            return True
        return self._arquivo(h, nome, resto, https)

    def _autorizado(self, h, nome: str, v: dict) -> bool:
        try:
            c = cookies.SimpleCookie(h.headers.get("Cookie") or "")
        except cookies.CookieError:
            return False
        m = c.get(f"ipecaso_{nome}")
        return bool(m) and hmac.compare_digest(m.value, self._cookie(nome, v))

    def _entrar(self, h, nome: str, v: dict, ip: str, https: bool) -> bool:
        titulo = v.get("titulo", nome)
        if self._bloqueado(ip):
            h._send(429, PAGINA_ENTRAR.format(
                titulo=titulo, aviso="Muitas tentativas. Espere 10 minutos. / Too many tries. Wait 10 minutes.")
                .encode("utf-8"), "text/html; charset=utf-8")
            return True
        corpo = h._body().decode("utf-8", "ignore")[:2000]
        palavra = (parse_qs(corpo).get("palavra") or [""])[0]
        if hmac.compare_digest(_hash(v.get("sal", ""), palavra), v.get("hash", "")):
            marca = "; Secure" if https else ""
            h._send(303, b"", "text/plain", {
                "Location": f"/{nome}/",
                "Set-Cookie": f"ipecaso_{nome}={self._cookie(nome, v)}; Path=/{nome}; HttpOnly; SameSite=Lax{marca}"})
            return True
        self._errou(ip)
        h._send(401, PAGINA_ENTRAR.format(
            titulo=titulo, aviso="Palavra-chave errada. / Wrong keyword. / Palabra clave incorrecta.")
            .encode("utf-8"), "text/html; charset=utf-8")
        return True

    def _arquivo(self, h, nome: str, resto: list[str], https: bool) -> bool:
        from ipe.central import web as WEB
        raiz = self.pasta(nome).resolve()
        alvo = raiz.joinpath(*resto).resolve() if resto else raiz / "index.html"
        if not str(alvo).startswith(str(raiz)) or alvo.name in ("servir.json",):      # nada fora da pasta
            h._error(404, "não encontrado")
            return True
        if alvo.is_dir():
            alvo = alvo / "index.html"
        if not alvo.is_file():
            h._error(404, "não encontrado")
            return True
        st = alvo.stat()
        etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
        tipo = _tipo(alvo)
        cab = WEB.cabecalhos(https, pagina=tipo.startswith("text/html"))
        cab["Cache-Control"] = "no-cache"            # confere o ETag; um pacote publicado de novo aparece na hora
        cab["ETag"] = etag
        if h.headers.get("If-None-Match") == etag:
            h.send_response(304)
            for k, val in cab.items():
                h.send_header(k, val)
            h.end_headers()
            return True
        h.send_response(200)
        h.send_header("Content-Type", tipo)
        h.send_header("Content-Length", str(st.st_size))
        for k, val in cab.items():
            h.send_header(k, val)
        h.end_headers()
        if h.command != "HEAD":
            with open(alvo, "rb") as f:
                shutil.copyfileobj(f, h.wfile, 256 * 1024)
        return True
