"""0.100.198: confirmações pelo teclado (Y/N, S/N; Enter = Sim) e, no banco, Enter abre, Delete apaga e a
contagem dos escolhidos no rodapé."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from ipe.ui import confirmacao as CF


def _app():
    app = QApplication.instance() or QApplication([])
    CF.ligar(app)
    return app


def _pergunta(tecla, botoes=QMessageBox.Yes | QMessageBox.No, padrao=QMessageBox.No, textos=None):
    app = _app()
    caixa = QMessageBox(QMessageBox.Question, "t", "Apagar?", botoes)
    caixa.setDefaultButton(padrao)
    for b, t in (textos or {}).items():
        caixa.button(b).setText(t)
    estado = {}

    def apertar():
        estado["padrao"] = caixa.defaultButton()
        alvo = caixa.focusWidget() or caixa
        if tecla == "enter":
            QTest.keyClick(alvo, Qt.Key_Return)
        else:
            QTest.keyClick(alvo, tecla)
        if caixa.isVisible():                       # a tecla não respondeu
            estado["aberta"] = True
            caixa.reject()
    QTimer.singleShot(50, apertar)
    r = caixa.exec()
    app.processEvents()
    return caixa.standardButton(caixa.clickedButton()) if caixa.clickedButton() else r, estado, caixa


def test_enter_e_sim_mesmo_com_nao_como_padrao():
    r, estado, caixa = _pergunta("enter")
    assert r == QMessageBox.Yes and estado["padrao"] is caixa.button(QMessageBox.Yes)


def test_letras_y_n_e_s_n():
    assert _pergunta("n")[0] == QMessageBox.No
    assert _pergunta("Y")[0] == QMessageBox.Yes
    pt = {QMessageBox.Yes: "&Sim", QMessageBox.No: "&Não"}
    assert _pergunta("s", textos=pt)[0] == QMessageBox.Yes
    assert _pergunta("n", textos=pt)[0] == QMessageBox.No


def test_letra_ambigua_ou_sem_botao_nao_faz_nada():
    r, estado, _c = _pergunta("x")
    assert estado.get("aberta")
    caixa = QMessageBox(QMessageBox.Question, "t", "?", QMessageBox.No | QMessageBox.NoToAll)
    assert CF.botao_da_letra(caixa, "n") is None                     # No e No to All
    assert CF._letra("Y&es") == "e" and CF._letra("Sim") == "s"


def test_banco_enter_delete_e_contagem(env, sample_dir, monkeypatch):
    from ipe.importer.scanner import Importer
    from ipe.ui.browser import Browser
    _app()
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    b = Browser(repo, paths.storage)
    abertos, apagados = [], []
    monkeypatch.setattr(b, "_open_selected", lambda *a: abertos.append(1))
    monkeypatch.setattr(b, "_delete", lambda rows: apagados.append(len(rows)))
    assert "selecionados" not in b.count_label.text()
    b.table.selectAll()
    rows = b.selected_rows()
    assert rows
    txt = b.count_label.text()
    assert f"selecionados: {len(rows)} exame(s), {sum(r.num_series for r in rows)} série(s), " \
           f"{sum(r.num_images for r in rows)} imagem(ns)" in txt
    b.table.setFocus()
    QTest.keyClick(b.table, Qt.Key_Return)
    QTest.keyClick(b.table, Qt.Key_Enter)
    QTest.keyClick(b.table, Qt.Key_Delete)
    QTest.keyClick(b.table, Qt.Key_Backspace)
    assert abertos == [1, 1] and apagados == [len(rows), len(rows)]
    b.table.clearSelection()
    QTest.keyClick(b.table, Qt.Key_Delete)
    assert apagados == [len(rows), len(rows)] and "selecionados" not in b.count_label.text()
