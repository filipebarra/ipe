"""Vigia da interface (0.100.198): quando a janela fica parada, grava o que cada fio estava fazendo.

Hoje, quando alguém diz "o Ipê travou", não dá para saber onde. O vigia resolve isso:

- um relógio no fio da interface (Qt) bate a cada 250 ms;
- um fio à parte confere: se o relógio ficou mais de ``LIMITE_S`` sem bater, a interface está parada — grava
  a pilha de **todos** os fios (onde cada um está no código) no registro e em ``travamentos.log``;
- quando a interface volta, grava quanto tempo ficou parada;
- se o próprio fio do vigia também ficou parado (o computador dormiu ou o processo foi suspenso), não conta.

``travamentos.log`` (na pasta de registros, até ~1 MB, o mais antigo sai) vai junto no "Relatar um problema".
Desligar: ``IPE_SEM_VIGIA=1``.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
import traceback
from pathlib import Path

log = logging.getLogger(__name__)

LIMITE_S = 3.0           # parada maior que isto vira travamento registrado
BATIDA_MS = 250
CONFERE_S = 0.5
ARQUIVO = "travamentos.log"
MAX_BYTES = 1_000_000


def pilhas(excluir: set[int] | None = None) -> str:
    """Onde cada fio do processo está agora (o da interface primeiro)."""
    nomes = {t.ident: t.name for t in threading.enumerate()}
    principal = threading.main_thread().ident
    quadros = sys._current_frames()
    ordem = sorted(quadros, key=lambda i: (i != principal, nomes.get(i, "")))
    partes = []
    for ident in ordem:
        if excluir and ident in excluir:
            continue
        nome = nomes.get(ident, f"fio {ident}")
        if ident == principal:
            nome += " (interface)"
        partes.append(f"--- {nome} ---\n" + "".join(traceback.format_stack(quadros[ident])))
    return "\n".join(partes)


class Vigia:
    def __init__(self, pasta_logs: Path | None = None, limite_s: float = LIMITE_S, relogio=time.monotonic):
        self.pasta = Path(pasta_logs) if pasta_logs else None
        self.limite = float(limite_s)
        self.relogio = relogio
        self._batida = relogio()
        self._parado_desde: float | None = None
        self._parar = threading.Event()
        self._fio: threading.Thread | None = None
        self._timer = None
        self.travamentos = 0

    # ---------------------------------------------------------------- fio da interface
    def bater(self) -> None:
        self._batida = self.relogio()

    def ligar(self, parent=None) -> "Vigia":
        from PySide6.QtCore import QTimer
        self._timer = QTimer(parent)
        self._timer.setInterval(BATIDA_MS)
        self._timer.timeout.connect(self.bater)
        self._timer.start()
        self.bater()
        self._fio = threading.Thread(target=self._vigiar, name="ipe-vigia", daemon=True)
        self._fio.start()
        return self

    def desligar(self) -> None:
        self._parar.set()
        if self._timer is not None:
            try:
                self._timer.stop()
            except RuntimeError:
                pass

    # ---------------------------------------------------------------- fio do vigia
    def _vigiar(self) -> None:
        antes = self.relogio()
        while not self._parar.wait(CONFERE_S):
            agora = self.relogio()
            dormiu = (agora - antes) > max(5.0, self.limite)      # o próprio vigia ficou parado: suspensão
            antes = agora
            if dormiu:
                self._batida = agora
                self._parado_desde = None
                continue
            self.conferir(agora)

    def conferir(self, agora: float | None = None) -> str | None:
        """Uma conferência (separada para os testes). Devolve o texto gravado, se houve travamento novo."""
        agora = self.relogio() if agora is None else agora
        parado = agora - self._batida
        if parado > self.limite and self._parado_desde is None:
            self._parado_desde = self._batida
            self.travamentos += 1
            excluir = {self._fio.ident} if self._fio is not None else None
            texto = (f"=== interface parada há {parado:.1f} s ({time.strftime('%Y-%m-%d %H:%M:%S')}) ===\n"
                     + pilhas(excluir))
            log.warning("interface parada há %.1f s — onde cada fio estava:\n%s", parado, texto)
            self._gravar(texto)
            return texto
        if parado <= self.limite and self._parado_desde is not None:
            total = self._batida - self._parado_desde
            log.warning("interface voltou depois de %.1f s parada", total)
            self._gravar(f"=== voltou depois de {total:.1f} s ===\n")
            self._parado_desde = None
        return None

    def _gravar(self, texto: str) -> None:
        if self.pasta is None:
            return
        try:
            self.pasta.mkdir(parents=True, exist_ok=True)
            arq = self.pasta / ARQUIVO
            if arq.exists() and arq.stat().st_size > MAX_BYTES:
                velho = arq.read_text(encoding="utf-8", errors="replace")
                arq.write_text(velho[-MAX_BYTES // 2:], encoding="utf-8")
            with arq.open("a", encoding="utf-8") as fh:
                fh.write(texto + "\n")
        except OSError:
            log.debug("travamentos.log", exc_info=True)


def ultimos(pasta_logs: Path, maximo: int = 8000) -> str:
    """O fim de travamentos.log (para o "Relatar um problema")."""
    try:
        t = (Path(pasta_logs) / ARQUIVO).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    t = t[-maximo:]
    i = t.find("=== ")
    return t[i:] if i > 0 else t


_VIGIA: Vigia | None = None


def ligar(pasta_logs: Path, parent=None) -> Vigia | None:
    global _VIGIA
    if os.environ.get("IPE_SEM_VIGIA") or _VIGIA is not None:
        return _VIGIA
    _VIGIA = Vigia(pasta_logs).ligar(parent)
    return _VIGIA
