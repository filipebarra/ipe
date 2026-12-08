"""Reunião ao vivo conduzida pelo Ipê de mesa (0.100.179).

Pedido dele (08/12/2026): a reunião ao vivo também a partir do Ipê de mesa — *"não quero misturar reuniões do
Ipê de mesa e Web. Quero poder escolher e decidir individualmente. Se começar por um, tem que terminar pra começar
por outro."* E escolheu: quem conduz usa o Ipê de mesa; os participantes assistem pelo Ipê Web.

- A sala é a mesma das reuniões do Ipê Web (central/aovivo.py), marcada como do Ipê de mesa: a palavra fica com
  quem conduz; o servidor não deixa o mesmo usuário ter duas reuniões ao vivo abertas (de mesa e web).
- Este computador fala com a sala pelo RPC do servidor central (modo cliente) ou direto, se ele é o servidor.
- O que vai para os participantes é o estado da tela, como no Web: layout, quadro ativo e, em cada quadro, a série,
  a imagem (pelo SOP Instance UID e o número do quadro, que não dependem da ordem das imagens), o plano do MPR,
  a janela, a inversão e o zoom. Vídeo, nunca: cada navegador carrega as imagens do servidor.
- As chamadas vão por uma linha de trabalho própria (a tela não espera a rede); o estado é mandado só quando muda
  (ou a cada 5 s), e a sala é consultada a cada 3 s (quantos participantes; sinal de vida de quem conduz).
"""
from __future__ import annotations

import logging
import queue
import threading
import time

log = logging.getLogger(__name__)

PLANOS = {"Axial": "AXIAL", "Coronal": "CORONAL", "Sagital": "SAGITTAL", "Sagittal": "SAGITTAL"}
VIRTUAIS = ("mpr:", "dyn:", "dynph:", "group:", "key:")


# ------------------------------------------------------------------ o estado da tela (sem Qt)
def _quadro(tab, vp) -> dict:
    st = vp.state
    voi = None
    if getattr(st, "window_set", False):
        w, lv = float(st.width), float(st.level)
        voi = [round(lv - w / 2, 3), round(lv + w / 2, 3)]
    q = {"s": "", "st": "", "t": "pilha", "p": "AXIAL", "i": None, "cam": None, "voi": voi,
         "inv": bool(getattr(st, "invert", False)), "z": round(float(getattr(st, "zoom", 1.0) or 1.0), 3)}
    frames = getattr(vp, "frames", None) or []
    if not frames:
        return q
    uid = str(getattr(vp, "series_uid", "") or "")
    estudo = str(getattr(vp, "study_uid", "") or "") or str(getattr(tab, "study_uid", "") or "")
    plano = getattr(vp, "mpr_plane", None)
    if plano is not None and uid.startswith("mpr:"):
        p = PLANOS.get(str(getattr(plano, "name", "")))
        if p:
            q.update(s=uid.split(":")[1], st=estudo, t="plano", p=p)
        return q
    i = max(0, min(int(getattr(vp, "index", 0) or 0), len(frames) - 1))
    f = frames[i]
    serie = str(getattr(f, "series_uid", "") or "") or uid
    if getattr(f, "provider", None) is not None or not getattr(f, "sop_uid", "") or serie.startswith(VIRTUAIS):
        return q
    q.update(s=serie, st=estudo, i=i, sop=str(f.sop_uid), fr=int(getattr(f, "frame_index", 0) or 0) + 1)
    return q


def estado_da_tela(tab) -> dict:
    """O estado da tela no formato do Ipê Web (o mesmo que o navegador de quem conduz manda)."""
    rows, cols = tab._layout
    vps = list(tab.viewports[: rows * cols])
    q = [_quadro(tab, vp) for vp in vps]
    ativo = vps.index(tab.active) if getattr(tab, "active", None) in vps else 0
    return {"l": int(rows), "c": int(cols), "a": ativo, "q": q, "ef": [], "mv": 0, "xv": 0}


# ------------------------------------------------------------------ com quem falar
class Canal:
    """A sala no servidor central (pelo RPC, no Ipê cliente) ou neste computador, se ele é o servidor."""

    def __init__(self, repo, central=None) -> None:
        self.repo, self.central = repo, central
        self.cliente = getattr(repo, "client", None) if hasattr(repo, "upload_study") else None

    def disponivel(self) -> str:
        if self.cliente is not None or self.central is not None:
            return ""
        return ("Os participantes assistem pelo Ipê Web do servidor central. Este computador não é servidor nem está "
                "ligado a um (Configurações ▸ Servidor central).")

    def base(self) -> str:
        if self.cliente is not None:
            return str(self.cliente.url).rstrip("/")
        from ipe.ui.link_exame_dialogo import _ip_da_rede
        srv = self.central
        return f"{srv.scheme}://{_ip_da_rede()}:{srv.port}"

    def chamar(self, acao: str, corpo: dict) -> dict:
        if self.cliente is not None:
            return self.cliente.rpc(f"aovivo_{acao}", corpo)
        from ipe.auth import session as S
        from ipe.central import aovivo as AV
        c = dict(corpo)
        if acao == "criar":
            c["origem"] = "mesa"
        return AV.rota(self.central, S.get(), "POST", acao, {}, c)


# ------------------------------------------------------------------ a transmissão
class Transmissao:
    """A sala aberta por este computador: abre (na hora, para o erro aparecer), manda o estado e os comandos por
    uma linha de trabalho e encerra."""

    def __init__(self, canal: Canal, list_id: int, anon: bool, modo: str) -> None:
        self.canal = canal
        r = canal.chamar("criar", {"lista": int(list_id), "anon": bool(anon), "modo": modo, "idx": -1})
        self.sala_id, self.pid = r["sala"], r["pid"]
        self.publico: dict = r
        self.anon, self.modo = bool(anon), modo
        self.erro = ""
        self._fila: queue.Queue = queue.Queue()
        self._estado: tuple[str, dict] | None = None
        self._enviado = ""
        self._enviado_em = 0.0
        self._sala_em = 0.0
        self._trava = threading.Lock()
        self._fim = threading.Event()
        self._t = threading.Thread(target=self._rodar, name="ipe-reuniao-ao-vivo", daemon=True)
        self._t.start()

    # comandos (na ordem)
    def navegar(self, idx: int) -> None:
        self._fila.put(("navegar", {"idx": int(idx)}))

    def mudar_modo(self, modo: str) -> None:
        self.modo = modo
        self._fila.put(("modo", {"modo": modo}))

    def revelar(self, study: str, mostrar: bool) -> None:
        self._fila.put(("revelar", {"study": study, "esconder": not mostrar}))

    def estado(self, study: str, e: dict) -> None:
        with self._trava:
            self._estado = (study, e)

    def convite_interno(self) -> str:
        return f"{self.canal.base()}/web/#/reuniao/{self.sala_id}"

    def convite_externo(self, horas: float = 4) -> str:
        r = self.canal.chamar("convite", {"sala": self.sala_id, "pid": self.pid, "horas": horas})
        return f"{self.canal.base()}/web/{r['caminho']}"

    @property
    def participantes(self) -> int:
        return max(0, len(self.publico.get("participantes") or []) - 1)

    @property
    def ativa(self) -> bool:
        return not self._fim.is_set() and not self.publico.get("fechada")

    def encerrar(self) -> None:
        if self._fim.is_set():
            return
        self._fim.set()
        self._t.join(timeout=3)
        try:
            self.canal.chamar("sair", {"sala": self.sala_id, "pid": self.pid, "encerrar": True})
        except Exception:  # noqa: BLE001
            log.debug("reunião ao vivo: encerrar", exc_info=True)

    def _chamar(self, acao: str, corpo: dict) -> dict | None:
        try:
            r = self.canal.chamar(acao, {"sala": self.sala_id, "pid": self.pid, **corpo})
            self.erro = ""
            return r
        except LookupError:                               # a sala terminou (servidor reiniciado, sumiço)
            self.publico = {**self.publico, "fechada": True}
            self._fim.set()
        except Exception as e:  # noqa: BLE001
            self.erro = str(e)
            log.debug("reunião ao vivo: %s", acao, exc_info=True)
        return None

    def _rodar(self) -> None:
        while not self._fim.is_set():
            try:
                acao, corpo = self._fila.get(timeout=0.25)
            except queue.Empty:
                acao = ""
            if acao:
                r = self._chamar(acao, corpo)
                if isinstance(r, dict) and r.get("sala"):
                    self.publico = r
                if acao == "navegar":
                    self._enviado = ""
                continue
            agora = time.monotonic()
            with self._trava:
                pend = self._estado
            if pend is not None:
                study, e = pend
                import json
                s = json.dumps(e, sort_keys=True)
                if s != self._enviado or agora - self._enviado_em > 5:
                    r = self._chamar("estado", {"study": study, "estado": e})
                    if r is not None and r.get("ok"):
                        self._enviado, self._enviado_em = s, agora
            if agora - self._sala_em > 3:
                self._sala_em = agora
                r = self._chamar("sala", {})
                if isinstance(r, dict) and r.get("sala"):
                    self.publico = r
