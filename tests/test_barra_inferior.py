"""0.100.154: a barra inferior (sinal à esquerda, usuário no meio, ⓘ com a lista à direita)."""
import pytest
from PySide6.QtWidgets import QApplication, QLabel

from ipe.ui.barra_inferior import montar_itens


def test_itens_da_lista():
    secoes = montar_itens(
        "Nó DICOM: DICOMVIEWER :11112  ·  cliente de https://192.168.1.216:8053  ·  "
        "Impressora do programa: AE DICOMPRINT, porta 11113  ·  API :8042  ·  2 transferência(s)",
        "RAM do programa: 251 MB   ·   Cache de imagens: 1807 / 2018 MB", "Não destinado a uso diagnóstico")
    assert secoes[0] == [("Nó DICOM", "DICOMVIEWER :11112"), ("Servidor", "https://192.168.1.216:8053"),
                         ("Impressora do programa", "AE DICOMPRINT, porta 11113"), ("API", ":8042"),
                         ("Transferências", "2")]
    assert secoes[1] == [("RAM do programa", "251 MB"), ("Cache de imagens", "1807 / 2018 MB")]
    assert secoes[2] == [("Não destinado a uso diagnóstico", "")]
    assert montar_itens("", "") == []


def test_barra_na_janela(env, sample_dir, tmp_path):
    from ipe.core.config import Settings
    from ipe.importer.scanner import Importer
    from ipe.ui.main_window import MainWindow
    paths, db, repo = env
    app = QApplication.instance() or QApplication([])
    Importer(db, paths.storage).import_paths([sample_dir])
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    w.resize(1200, 700)
    w.show()
    app.processEvents()
    b = w.barra_inferior
    # os textos antigos continuam nos rótulos (a lista lê deles) e a barra mostra só o ⓘ
    assert b.selo.isVisible() and not w.net_label.isVisible() and not w.cache_label.isVisible()
    b.abrir_lista()
    app.processEvents()
    textos = " ".join(x.text() for x in b._lista.findChildren(QLabel))
    assert "Cache de imagens" in textos and "Não destinado" in textos
    b.fechar_lista()
    assert not b._lista.isVisible()
    # a mensagem passageira toma o lugar do sinal e some depois
    w.statusBar().showMessage("Preferências salvas.", 50)
    app.processEvents()
    assert b.msg.isVisible() and b.msg.text() == "Preferências salvas."
    w.statusBar().clearMessage()
    app.processEvents()
    assert not b.msg.isVisible()
    w.close()
