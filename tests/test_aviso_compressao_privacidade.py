"""0.100.181: compressão ligada de fábrica com o aviso ao abrir ("Entendi, não mostrar mais" em vermelho) e o
"Ocultar" do banco valendo também para os exames abertos depois."""
from PySide6.QtWidgets import QApplication, QMessageBox

from ipe.core import compress as K
from ipe.core.config import Settings
from ipe.importer.scanner import Importer


def _janela(env):
    from ipe.ui.main_window import MainWindow
    paths, db, repo = env
    return MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)


def test_compressao_ao_chegar_e_o_padrao(env):
    paths, _db, _repo = env
    pol = K.Politica.from_settings(Settings(paths.settings_file))
    assert pol.ligada and pol.ao_chegar and pol.dias == 0


def _clicar(monkeypatch, texto):
    vistos = []

    def fake(self):
        vistos.append((self.text(), self.informativeText()))
        b = next(b for b in self.buttons() if texto.lower() in b.text().lower())
        if "entendi" in texto.lower():
            assert "c62828" in b.styleSheet()          # o botão vermelho
        b.click()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", fake)
    return vistos


def test_aviso_da_compressao(env, monkeypatch):
    from ipe.ui import aviso_compressao as AC
    QApplication.instance() or QApplication([])
    monkeypatch.delenv("IPE_SEM_GITHUB", raising=False)
    w = _janela(env)
    try:
        vistos = _clicar(monkeypatch, "Mais tarde")
        assert AC.avisar(w) == "depois" and "Compressão do acervo" in vistos[0][1]
        assert AC.precisa_avisar(w.settings, w.repo)                 # "Mais tarde": aparece de novo
        abertos = []
        monkeypatch.setattr(type(w), "abrir_compressao", lambda self: abertos.append(1))
        _clicar(monkeypatch, "Abrir as configurações")
        assert AC.avisar(w) == "configurar" and abertos
        w.settings.set(AC.CHAVE_VISTO, False)
        _clicar(monkeypatch, "Entendi")
        assert AC.avisar(w) == "entendi" and AC.avisar(w) == ""
        # desligada: não avisa
        w.settings.set(AC.CHAVE_VISTO, False)
        w.settings.set("compress.enabled", False)
        assert not AC.precisa_avisar(w.settings, w.repo)
    finally:
        w.close()


def test_aviso_das_ias_tem_o_botao_vermelho(env, monkeypatch):
    from ipe.ai import aviso_instalacao as AV
    from ipe.ui import aviso_ias
    QApplication.instance() or QApplication([])
    w = _janela(env)
    try:
        _clicar(monkeypatch, "Entendi")
        assert aviso_ias.avisar(w, {"segmentacao": True, "extras": []}) == "nunca"
        assert w.settings.get(AV.CHAVE_AVISAR, True) is False
    finally:
        w.close()


def test_ocultar_vale_para_o_exame_aberto_depois(env, sample_dir):
    QApplication.instance() or QApplication([])
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    w = _janela(env)
    try:
        uid, info = next((s.study_uid, repo.study_info(s.study_uid)) for s in repo.search_studies())
        nome = info.get("patient_name", "")
        w.set_privacy(True)
        w.open_study(uid)
        tab = w.all_viewer_tabs()[-1]
        idx = w.tabs.indexOf(tab)
        assert tab.anonymize and not tab.anon_action.isEnabled()
        if nome:
            assert nome not in w.tabs.tabText(idx) and nome not in w.tabs.tabToolTip(idx)
        w.set_privacy(False)                             # mostrar de novo devolve o nome
        assert not tab.anonymize and tab.anon_action.isEnabled()
    finally:
        w.close()
