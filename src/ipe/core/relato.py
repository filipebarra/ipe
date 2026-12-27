"""Relatar um problema ou uma sugestão (0.100.176) — o "botão vermelho".

Pedido dele (18/11 e 05/12/2026): um botão vermelho em todas as telas para relatar erros e sugestões, com
descrição e o registro (log), que chegue a ele "via Google Forms ou algo assim", testando se o computador tem
acesso. Escolhas:

- **Google Forms** como destino: não pede conta nem senha a quem relata, as respostas caem numa planilha dele e o
  Google avisa por e-mail. O envio é um POST simples para ``…/formResponse``, como o navegador faria.
- O formulário é dele. Para ligar, ele cria um formulário com 4 perguntas (Tipo, Descrição, Contato, Detalhes
  técnicos — esta de parágrafo) e cola o **link pré-preenchido** (Google Forms ▸ ⋮ ▸ Obter link pré-preenchido,
  preenchendo cada pergunta com 1, 2, 3, 4): ``configurar_pelo_link`` tira dele o endereço e os ``entry.N`` na
  ordem. O padrão de fábrica fica em ``FORMULARIO`` (vale para todo mundo que usa o Ipê); Configurações pode trocar.
- **Teste de acesso** antes de mandar (e no botão "Testar"), porque hospital costuma bloquear sites: sem acesso, o
  relato é gravado num arquivo para mandar por e-mail — nada se perde.
- **O registro pode ter nome de paciente.** Vai só o fim dele (``MAX_LOG`` caracteres), com os nomes no formato
  DICOM (SOBRENOME^NOME), CPFs e datas de nascimento trocados por marcas, e a pessoa vê e pode editar o que vai
  antes de mandar. A caixa "Incluir o registro" vem marcada para erro e desmarcada para sugestão.
"""
from __future__ import annotations

import json
import logging
import platform
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

#: o formulário de fábrica (o do Filipe). Vazio = não configurado: o relato vai para arquivo.
FORMULARIO: dict = {               # "Relatos do Ipê" (Google Forms do Filipe, criado em 07/12/2026)
    "url": "https://docs.google.com/forms/d/e/1FAIpQLSf69aBE5NgOPutjDjFmUhQffEp5FqSGEPRW9Tk4LFE_A1h7dQ/formResponse",
    "campos": {"tipo": "entry.352590034", "descricao": "entry.1510055365", "contato": "entry.1197999361",
               "detalhes": "entry.14503540"},
}
CHAVE = "relato.formulario"         # nas configurações: {"url":…, "campos":{…}} (vazio = o de fábrica)
MAX_LOG = 30_000                    # caracteres do fim do registro
MAX_DESC = 8_000
TIPOS = ("Erro", "Sugestão")
TIMEOUT = 12


@dataclass
class Relato:
    tipo: str
    descricao: str
    contato: str = ""
    incluir_log: bool = True
    log_texto: str = ""
    extra: dict = field(default_factory=dict)


# ------------------------------------------------------------------ o formulário
def configurar_pelo_link(link: str) -> dict:
    """Do link pré-preenchido (ou do endereço do formulário com ``entry.N=…``) para {"url", "campos"}.

    Os campos são tomados na ordem em que aparecem no link: Tipo, Descrição, Contato, Detalhes técnicos."""
    link = (link or "").strip()
    u = urllib.parse.urlsplit(link)
    if "docs.google.com" not in u.netloc or "/forms/" not in u.path:
        raise ValueError("Não é um link do Google Forms.")
    caminho = re.sub(r"/(viewform|formResponse|edit)$", "", u.path.rstrip("/"))
    if "/forms/d/e/" not in caminho:
        raise ValueError("Use o link de responder (…/forms/d/e/…/viewform), não o de editar.")
    entradas = [k for k, _v in urllib.parse.parse_qsl(u.query, keep_blank_values=True) if k.startswith("entry.")]
    vistos: list[str] = []
    for e in entradas:
        if e not in vistos:
            vistos.append(e)
    if len(vistos) < 2:
        raise ValueError("O link não tem as perguntas preenchidas (use Obter link pré-preenchido, respondendo "
                         "cada pergunta).")
    nomes = ("tipo", "descricao", "contato", "detalhes")
    campos = {n: (vistos[i] if i < len(vistos) else "") for i, n in enumerate(nomes)}
    return {"url": f"https://docs.google.com{caminho}/formResponse", "campos": campos}


def formulario(settings=None) -> dict:
    f = None
    if settings is not None:
        try:
            f = settings.get(CHAVE) or None
        except Exception:  # noqa: BLE001
            f = None
    f = f or FORMULARIO
    return {"url": str(f.get("url") or ""), "campos": dict(f.get("campos") or {})}


def configurado(settings=None) -> bool:
    f = formulario(settings)
    return bool(f["url"] and f["campos"].get("descricao"))


# ------------------------------------------------------------------ o registro
_NOME_DICOM = re.compile(r"\b[A-ZÀ-Ý][A-ZÀ-Ý' .-]*\^[A-ZÀ-Ý' .^-]*[A-ZÀ-Ý]", re.UNICODE)
_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_NASC = re.compile(r"(?i)(birth\w*|nascimento|PatientBirthDate)\W{0,3}\d{4}-?\d{2}-?\d{2}")
_NOME_CAMPO = re.compile(r"(?i)(PatientName|patient_name|paciente)(['\"]?\s*[:=]\s*['\"]?)([^'\",;\n]{2,60})")


def limpar_log(texto: str) -> str:
    """Tira do registro o que identifica paciente (o que dá para reconhecer sem saber o nome)."""
    t = _NOME_DICOM.sub("<nome>", texto or "")
    t = _CPF.sub("<cpf>", t)
    t = _NASC.sub(lambda m: m.group(1) + ": <data>", t)
    t = _NOME_CAMPO.sub(lambda m: m.group(1) + m.group(2) + "<nome>", t)
    return t


def ler_log(pasta_logs: Path, maximo: int = MAX_LOG) -> str:
    """O fim do registro atual (e do anterior, se o atual for curto), já limpo."""
    pasta = Path(pasta_logs)
    arqs = [pasta / "dicomviewer.log.1", pasta / "dicomviewer.log"]
    texto = ""
    for a in arqs:
        try:
            texto += a.read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    texto = texto[-maximo:]
    if "\n" in texto[:200]:
        texto = texto[texto.index("\n") + 1:]               # começa numa linha inteira
    from ipe.core import vigia                               # 0.100.198: onde a interface travou, se travou
    trav = vigia.ultimos(pasta, maximo // 4)
    if trav:
        texto = texto[-(maximo - len(trav) - 40):] + "\n----- travamentos (vigia) -----\n" + trav
    return limpar_log(texto)


def sistema() -> dict:
    from ipe import __version__
    return {"versao": __version__, "sistema": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "python": platform.python_version(), "quando": datetime.now().isoformat(timespec="seconds")}


def detalhes(r: Relato) -> str:
    """O texto do campo "Detalhes técnicos": versão, sistema, extras e o registro."""
    info = {**sistema(), **(r.extra or {})}
    linhas = [f"{k}: {v}" for k, v in info.items()]
    if r.incluir_log and r.log_texto:
        linhas += ["", "----- registro (fim) -----", r.log_texto]
    return "\n".join(linhas)[:MAX_LOG + 2000]


# ------------------------------------------------------------------ envio
def _host(f: dict) -> str:
    return f["url"].rsplit("/formResponse", 1)[0] + "/viewform"


def testar_acesso(settings=None, timeout: float = TIMEOUT) -> tuple[bool, str]:
    """Se este computador alcança o formulário (rede, proxy, firewall). Não manda nada."""
    f = formulario(settings)
    if not configurado(settings):
        return False, "O formulário de relatos ainda não foi configurado."
    try:
        with urllib.request.urlopen(urllib.request.Request(_host(f), headers={"User-Agent": "Ipe"}),
                                    timeout=timeout) as resp:
            if resp.status == 200:
                return True, "Este computador alcança o formulário de relatos."
            return False, f"O formulário respondeu {resp.status}."
    except urllib.error.HTTPError as e:
        return False, f"O formulário respondeu {e.code} (o formulário está aceitando respostas?)."
    except Exception as e:  # noqa: BLE001
        return False, f"Este computador não alcança o Google Forms ({e.__class__.__name__}: {e}). A rede pode bloquear."


def enviar(r: Relato, settings=None, timeout: float = TIMEOUT) -> tuple[bool, str]:
    f = formulario(settings)
    if not configurado(settings):
        return False, "O formulário de relatos ainda não foi configurado."
    c = f["campos"]
    dados = {c["descricao"]: (r.descricao or "")[:MAX_DESC]}
    if c.get("tipo"):
        dados[c["tipo"]] = r.tipo
    if c.get("contato"):
        dados[c["contato"]] = r.contato or ""
    if c.get("detalhes"):
        dados[c["detalhes"]] = detalhes(r)
    corpo = urllib.parse.urlencode(dados).encode("utf-8")
    req = urllib.request.Request(f["url"], data=corpo, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "Ipe"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status in (200, 302):
                return True, "Relato enviado. Obrigado!"
            return False, f"O formulário respondeu {resp.status}."
    except urllib.error.HTTPError as e:
        if e.code in (302, 303):
            return True, "Relato enviado. Obrigado!"
        return False, f"O formulário recusou o envio ({e.code}). Confira as perguntas do formulário."
    except Exception as e:  # noqa: BLE001
        return False, f"Não deu para enviar ({e.__class__.__name__}: {e})."


def gravar_em_arquivo(r: Relato, pasta: Path) -> Path:
    """Sem acesso ao formulário: o relato vai para um arquivo, para mandar por e-mail."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"Relato-Ipe-{datetime.now():%Y%m%d-%H%M%S}.txt"
    texto = (f"Tipo: {r.tipo}\nContato: {r.contato}\n\nDescrição:\n{r.descricao}\n\n"
             f"Detalhes técnicos:\n{detalhes(r)}\n")
    p = pasta / nome
    p.write_text(texto, encoding="utf-8")
    return p


def resumo_json(r: Relato) -> str:
    return json.dumps({"tipo": r.tipo, "descricao": r.descricao, "contato": r.contato,
                       "log": len(r.log_texto) if r.incluir_log else 0}, ensure_ascii=False)
