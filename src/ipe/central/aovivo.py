"""0.100.178: compartilhar ao vivo no Ipê Web (o "Live Share" do MedDream, à moda do Ipê).

Quem apresenta abre uma **sala** para o exame aberto. O que trafega é o **estado da tela**, não vídeo: layout, série
de cada quadro, corte, câmera (zoom e posição), janela, o quadro ativo e o laser/traço/seta. Cada convidado carrega as
imagens do próprio servidor, com qualidade diagnóstica, e aplica o estado. O servidor só guarda o último estado e o
repassa (Server-Sent Events) a quem está na sala.

- Entrar: com o login do Ipê (precisa ver o exame) ou com um link de convidado (um link de exame do Ipê, de validade
  curta e só leitura, que leva à sala).
- Modos: o convidado **segue** (padrão) ou fica **livre**; quem abriu a sala pode **passar a palavra** a um convidado
  e retomá-la.
- A sala fecha quando quem a abriu encerra, sai ou some (sem sinal por 45 s); o link de convidado é revogado junto.
- Auditoria: abrir, entrar, sair, passar a palavra e fechar.

Sem Qt.
"""
from __future__ import annotations

import json
import logging
import secrets
import threading
import time

log = logging.getLogger(__name__)

SUMIU_S = 45.0              # quem abriu a sala sem dar sinal por este tempo: a sala fecha
PING_S = 15.0               # comentário de "ainda aqui" no fluxo de eventos
LIMITE_ESTADO = 256 * 1024  # bytes de um estado

_LOCK = threading.Condition()
_SALAS: dict[str, dict] = {}


def _agora() -> float:
    return time.time()


def _nome(s) -> str:
    if getattr(s, "role", "") == "link":
        return "Convidado (link)"
    return getattr(s, "full_name", "") or getattr(s, "username", "")


def _audit(c, s, acao: str, detalhe: str, study: str) -> None:
    try:
        c.repo.audit("ao vivo", f"{acao}: {detalhe}", user=getattr(s, "username", ""), study_uid=study)
    except Exception:  # noqa: BLE001
        log.debug("ao vivo: auditoria", exc_info=True)


def _publico(sala: dict) -> dict:
    return {"sala": sala["id"], "study": sala["study"], "dono": sala["dono_pid"], "dono_nome": sala["dono_nome"],
            "controlador": sala["controlador"], "versao": sala["versao"], "fechada": sala["fechada"],
            "participantes": [{"pid": p, "nome": d["nome"], "mao": d.get("mao", False)} for p, d in sala["participantes"].items()],
            "criada": sala["criada"]}


def _avisar(sala: dict, tipo: str) -> None:
    """Põe um evento na fila da sala e acorda quem está ouvindo (chamar com _LOCK)."""
    sala["seq"] += 1
    sala["eventos"].append((sala["seq"], tipo))
    del sala["eventos"][:-50]
    _LOCK.notify_all()


def _faxina(c=None) -> None:
    """Fecha as salas cujo dono sumiu (chamar com _LOCK)."""
    agora = _agora()
    for sala in list(_SALAS.values()):
        if not sala["fechada"] and agora - sala["dono_visto"] > SUMIU_S:
            _fechar(c, sala, "quem apresentava saiu")
        if sala["fechada"] and agora - sala.get("fechada_em", agora) > 60:
            _SALAS.pop(sala["id"], None)


def _fechar(c, sala: dict, motivo: str) -> None:
    sala["fechada"], sala["fechada_em"], sala["motivo"] = True, _agora(), motivo
    _avisar(sala, "fim")
    if sala.get("link_id") and c is not None:
        try:
            from ipe.central import links_exame as LE
            LE.revogar(c.repo, sala["link_id"], sala["dono_nome"])
        except Exception:  # noqa: BLE001
            log.debug("ao vivo: revogar o link", exc_info=True)


def _sala(sid: str) -> dict:
    sala = _SALAS.get(str(sid or ""))
    if sala is None or sala["fechada"]:
        raise LookupError("A sessão ao vivo terminou ou não existe.")
    return sala


def _pode_exame(c, s, study: str) -> None:
    if not s.can("view"):
        raise PermissionError("sem permissão")
    if not study or not c.pode_ver(s, study):
        raise PermissionError("exame não visível")


def _participante(sala: dict, pid: str) -> dict:
    p = sala["participantes"].get(str(pid or ""))
    if p is None:
        raise PermissionError("você não está nesta sessão")
    p["visto"] = _agora()
    return p


# ------------------------------------------------------------------ rotas
def criar(c, s, d: dict) -> dict:
    study = str(d.get("study") or "")
    _pode_exame(c, s, study)
    with _LOCK:
        _faxina(c)
        sid = secrets.token_urlsafe(9)
        pid = secrets.token_urlsafe(9)
        sala = {"id": sid, "study": study, "dono_pid": pid, "dono_user": s.username, "dono_nome": _nome(s),
                "controlador": pid, "criada": _agora(), "dono_visto": _agora(), "estado": None, "versao": 0,
                "participantes": {pid: {"nome": _nome(s), "user": s.username, "entrou": _agora(), "visto": _agora()}},
                "seq": 0, "eventos": [], "fechada": False, "link_id": ""}
        _SALAS[sid] = sala
        out = _publico(sala)
    _audit(c, s, "abriu a sala", sid, study)
    out["pid"] = pid
    return out


def salas(c, s, q: dict) -> dict:
    """As sessões ao vivo abertas neste exame (para o colega que abre o exame poder entrar)."""
    study = str((q.get("study") or [""])[0])
    _pode_exame(c, s, study)
    with _LOCK:
        _faxina(c)
        return {"salas": [_publico(x) for x in _SALAS.values() if x["study"] == study and not x["fechada"]]}


def info(c, s, q: dict) -> dict:
    """Qual exame é o da sala (o convite #/aovivo/<sala> abre o exame e entra)."""
    with _LOCK:
        _faxina(c)
        sala = _sala((q.get("sala") or [""])[0])
        study = sala["study"]
    _pode_exame(c, s, study)
    return {"sala": sala["id"], "study": study, "dono_nome": sala["dono_nome"]}


def entrar(c, s, d: dict) -> dict:
    with _LOCK:
        _faxina(c)
        sala = _sala(d.get("sala"))
        study = sala["study"]
    _pode_exame(c, s, study)
    with _LOCK:
        pid = secrets.token_urlsafe(9)
        sala["participantes"][pid] = {"nome": _nome(s), "user": s.username, "entrou": _agora(), "visto": _agora()}
        _avisar(sala, "participantes")
        out = _publico(sala)
        out.update(pid=pid, estado=sala["estado"])
    _audit(c, s, "entrou na sala", sala["id"], study)
    return out


def estado(c, s, d: dict) -> dict:
    """O estado da tela de quem está com a palavra (também é o sinal de vida do dono)."""
    with _LOCK:
        sala = _sala(d.get("sala"))
        pid = str(d.get("pid") or "")
        _participante(sala, pid)
        if pid == sala["dono_pid"]:
            sala["dono_visto"] = _agora()
        if pid != sala["controlador"]:
            return {"ok": False, "controlador": sala["controlador"]}
        e = d.get("estado")
        if e is not None:
            if len(json.dumps(e)) > LIMITE_ESTADO:
                raise ValueError("estado grande demais")
            sala["estado"] = e
            sala["versao"] += 1
            _avisar(sala, "estado")
        return {"ok": True, "versao": sala["versao"]}


def controle(c, s, d: dict) -> dict:
    """O dono passa a palavra a um participante (ou a retoma: `para` vazio); o convidado levanta a mão."""
    with _LOCK:
        sala = _sala(d.get("sala"))
        pid = str(d.get("pid") or "")
        p = _participante(sala, pid)
        if "mao" in d:                                     # pedir a palavra / baixar a mão
            p["mao"] = bool(d["mao"])
            _avisar(sala, "participantes")
            return _publico(sala)
        if pid != sala["dono_pid"]:
            raise PermissionError("só quem abriu a sessão passa a palavra")
        para = str(d.get("para") or "") or sala["dono_pid"]
        if para not in sala["participantes"]:
            raise ValueError("participante desconhecido")
        sala["controlador"] = para
        sala["participantes"][para]["mao"] = False
        _avisar(sala, "controle")
        nome = sala["participantes"][para]["nome"]
        out = _publico(sala)
    _audit(c, s, "passou a palavra", nome, sala["study"])
    return out


def sair(c, s, d: dict) -> dict:
    with _LOCK:
        sala = _SALAS.get(str(d.get("sala") or ""))
        if sala is None or sala["fechada"]:
            return {"ok": True}
        pid = str(d.get("pid") or "")
        if pid == sala["dono_pid"] or d.get("encerrar"):
            if pid != sala["dono_pid"]:
                raise PermissionError("só quem abriu a sessão a encerra")
            _fechar(c, sala, "encerrada")
            acao = "encerrou a sala"
        else:
            sala["participantes"].pop(pid, None)
            if sala["controlador"] == pid:
                sala["controlador"] = sala["dono_pid"]
                _avisar(sala, "controle")
            _avisar(sala, "participantes")
            acao = "saiu da sala"
    _audit(c, s, acao, sala["id"], sala["study"])
    return {"ok": True}


def convite(c, s, d: dict) -> dict:
    """Link de convidado sem conta: um link do exame (só ver, validade curta) que já entra na sala."""
    from ipe.central import links_exame as LE
    with _LOCK:
        sala = _sala(d.get("sala"))
        if str(d.get("pid") or "") != sala["dono_pid"]:
            raise PermissionError("só quem abriu a sessão convida")
        study = sala["study"]
    if not s.can("export"):
        raise PermissionError("seu perfil não cria links de exame")
    horas = float(d.get("horas") or 4)
    horas = max(1.0, min(24.0, horas))
    with _LOCK:
        if sala.get("link_id"):                           # um link por sala: refaz (o anterior é revogado)
            try:
                LE.revogar(c.repo, sala["link_id"], s.username)
            except Exception:  # noqa: BLE001
                pass
    token, lk = LE.criar(c.repo, study, [], horas, rotulo="Convidado da sessão ao vivo", criado_por=s.username)
    lid = lk["id"]
    with _LOCK:
        sala["link_id"] = lid
    _audit(c, s, "criou o convite", sala["id"], study)
    return {"caminho": f"#/link/{token}/aovivo/{sala['id']}", "horas": horas}


def ouvir(c, s, q: dict, handler) -> None:
    """O fluxo de eventos da sala (text/event-stream). Fica aberto até a sala fechar ou o navegador sair."""
    from ipe.central import web as WEB
    with _LOCK:
        sala = _sala((q.get("sala") or [""])[0])
        pid = str((q.get("pid") or [""])[0])
        _participante(sala, pid)
        visto = sala["seq"]
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Connection", "close")
    handler.send_header("X-Accel-Buffering", "no")
    for k, v in WEB.cabecalhos(bool(handler.central.certfile), pagina=False).items():
        if k.lower() not in ("content-type", "cache-control", "connection"):
            handler.send_header(k, v)
    handler.end_headers()
    handler.close_connection = True

    def mandar(tipo: str, dados) -> None:
        handler.wfile.write(f"event: {tipo}\ndata: {json.dumps(dados, ensure_ascii=False)}\n\n".encode("utf-8"))
        handler.wfile.flush()
    try:
        with _LOCK:
            pub = _publico(sala)
            est = sala["estado"]
        mandar("sala", pub)
        if est is not None:
            mandar("estado", {"versao": pub["versao"], "controlador": pub["controlador"], "estado": est})
        ultimo_ping = _agora()
        while True:
            with _LOCK:
                if sala["seq"] == visto and not sala["fechada"]:
                    _LOCK.wait(timeout=PING_S)
                novos = [t for n, t in sala["eventos"] if n > visto]
                visto = sala["seq"]
                if pid in sala["participantes"]:
                    sala["participantes"][pid]["visto"] = _agora()
                    if pid == sala["dono_pid"]:
                        sala["dono_visto"] = _agora()
                pub = _publico(sala)
                est = sala["estado"]
                fechada = sala["fechada"]
                fora = pid not in sala["participantes"]
                _faxina(c)
            if fechada or fora:
                mandar("fim", {"motivo": sala.get("motivo", "")})
                return
            if "estado" in novos and est is not None:
                mandar("estado", {"versao": pub["versao"], "controlador": pub["controlador"], "estado": est})
            if "participantes" in novos or "controle" in novos:
                mandar("sala", pub)
            if not novos and _agora() - ultimo_ping >= PING_S - 0.5:
                handler.wfile.write(b": ping\n\n")
                handler.wfile.flush()
                ultimo_ping = _agora()
    except (BrokenPipeError, ConnectionResetError, OSError):
        return


def rota(c, s, method: str, acao: str, query: dict, corpo: dict) -> dict:
    if method == "GET":
        if acao == "salas":
            return salas(c, s, query)
        if acao == "info":
            return info(c, s, query)
    if method == "POST":
        f = {"criar": criar, "entrar": entrar, "estado": estado, "controle": controle, "sair": sair,
             "convite": convite}.get(acao)
        if f is not None:
            return f(c, s, corpo)
    raise LookupError("rota")
