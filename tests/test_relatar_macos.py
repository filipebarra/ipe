"""0.100.187: com a barra de menu do sistema (macOS) o botão vermelho vai para a barra de status."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMainWindow, QToolButton

from ipe.ui.relatar import botao_vermelho


def _janela(nativa: bool) -> QMainWindow:
    QApplication.instance() or QApplication([])
    j = QMainWindow()
    j.menuBar().setNativeMenuBar(nativa)
    j.menuBar().addMenu("Ajuda")
    return j


def test_barra_do_sistema_vai_para_o_status():
    j = _janela(True)
    if not j.menuBar().isNativeMenuBar():          # plataforma sem barra do sistema: simula a do macOS
        j.menuBar().isNativeMenuBar = lambda: True
    b = botao_vermelho(j, lambda: None)
    assert b.parent() is not None and j.statusBar().findChild(QToolButton, "botao_relatar") is b
    assert j.menuBar().cornerWidget(Qt.TopRightCorner) is None


def test_barra_da_janela_fica_no_canto():
    j = _janela(False)
    b = botao_vermelho(j, lambda: None)
    assert j.menuBar().cornerWidget(Qt.TopRightCorner) is b
