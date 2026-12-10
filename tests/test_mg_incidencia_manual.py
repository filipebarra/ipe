"""Mamografia posta à mão no quadro (0.100.182).

Pedido dele (10/12/2026): *"quero clicar no nome da serie no viewer e que apareça a incidencia tambem, nao somente o
nome da serie"* e *"quando arrasto manualmente uma serie da miniaturas para o viewer, as outras series daquela
incidencia nao ficam acessiveis, como ficam durante o protocolo de exibicao. quero isso como padrao."*
"""
from PySide6.QtWidgets import QApplication

from ipe.core.config import Settings
from ipe.importer.scanner import Importer
from test_mammo import _make_mg_single_series


def _aba(env, tmp_path):
    from ipe.ui.main_window import MainWindow
    paths, db, repo = env
    app = QApplication.instance() or QApplication([])
    uid = _make_mg_single_series(tmp_path / "mg")
    Importer(db, paths.storage).import_paths([tmp_path / "mg"])
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    w.resize(1300, 800)
    w.show()
    w.open_study(uid)
    tab = w.tabs.currentWidget()
    app.processEvents()
    tab.close_mg()
    return app, w, tab


def test_serie_arrastada_traz_a_incidencia_inteira(env, tmp_path):
    app, w, tab, = _aba(env, tmp_path)
    tomo = next(s for s in tab.series if s.description == "TOMO R CC")
    vp = tab.viewports[0]
    tab.load_series_into(vp, tomo.series_uid)          # o mesmo caminho do soltar da tira
    assert vp.series_uid.startswith("mg:")
    assert len(vp.frames) == 12 and vp.tomo_range == (2, 12), "as 2D da CC D e os cortes da tomo, na roda"
    assert vp.series_label.startswith("CC D")
    assert vp.in_tomo(), "entra na imagem que ele soltou"
    # desligado na preferência: volta a ser só a série
    tab.settings.set("viewer.mg_incidencia_inteira", False)
    tab.load_series_into(vp, tomo.series_uid)
    assert vp.series_uid == tomo.series_uid and len(vp.frames) == 10
    w.close()


def test_menu_de_series_diz_as_incidencias(env, tmp_path):
    app, w, tab = _aba(env, tmp_path)
    menu = tab.menu_de_series(tab.viewports[0])
    textos = [a.text() for a in menu.actions()]
    assert any("MAMOGRAFIA 2D" in t and "CC D" in t and "MLO E" in t for t in textos)
    assert any("TOMO R CC" in t and "CC D tomo" in t for t in textos)
    s2d = next(s for s in tab.series if s.description == "MAMOGRAFIA 2D")
    vp = tab.viewports[1]
    tab.load_series_into(vp, s2d.series_uid)            # série com as 4 incidências: fica como está
    assert vp.series_uid == s2d.series_uid
    assert "CC D" in vp.series_label and "MAMOGRAFIA 2D" in vp.series_label
    w.close()
