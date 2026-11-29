"""0.100.144: roda uma operação demorada (apagar série, apagar imagem…) numa linha à parte, sem travar a janela.

`rodar(janela, titulo, fn, ao_fim)`: `fn()` roda fora da tela; `ao_fim(resultado, erro)` roda na tela quando acabar.
A barra de andamento não é modal (dá para seguir usando o Ipê) e só aparece se demorar mais de meio segundo.
Uma operação por vez por janela: pedir outra enquanto uma roda avisa e devolve False."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QMessageBox, QProgressDialog

log = logging.getLogger(__name__)


def rodar(janela, titulo: str, fn, ao_fim) -> bool:
    from ipe.core.i18n import tr
    if getattr(janela, "_operacao_longa", False):
        QMessageBox.information(janela, tr(titulo), tr("Já há uma operação em andamento; espere terminar."))
        return False
    janela._operacao_longa = True
    estado: dict = {"fim": False, "res": None, "erro": None}

    def trabalho() -> None:
        try:
            estado["res"] = fn()
        except Exception as e:  # noqa: BLE001
            estado["erro"] = e
        finally:
            estado["fim"] = True

    dlg = QProgressDialog(tr(titulo) + "…", "", 0, 0, janela)
    dlg.setWindowTitle(tr(titulo))
    dlg.setWindowModality(Qt.NonModal)
    dlg.setCancelButton(None)
    dlg.setMinimumDuration(500)
    dlg.setAutoClose(False)
    dlg.setAutoReset(False)
    timer = QTimer(janela)
    timer.setInterval(100)

    def olhar() -> None:
        if not estado["fim"]:
            return
        timer.stop()
        dlg.close()
        janela._operacao_longa = False
        try:
            ao_fim(estado["res"], estado["erro"])
        except Exception:  # noqa: BLE001
            log.exception(titulo)

    timer.timeout.connect(olhar)
    threading.Thread(target=trabalho, name="ipe-operacao", daemon=True).start()
    timer.start()
    return True
