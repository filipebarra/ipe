"""0.100.37: as IAs da barra num botão só ("IA"), com a lista das que valem para o exame — como a lista das medidas.
O botão de cada IA sai da barra; a escolha de mostrar cada uma com o seu botão continua no menu."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_achados_nodulos import _exame  # noqa: E402


def test_botao_ia_junta_as_ias(env, tmp_path):
    from PySide6.QtWidgets import QApplication

    from ipe.core.config import Settings
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer import aplicacoes as AP
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    _exame(env, tmp_path)
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    w.resize(1300, 800)
    w.show()
    try:
        assert w.handle_external({"accession": "NOD01"}) == "aberto"
        tab = w.tabs.currentWidget()
        app.processEvents()
        assert tab._acao_ia.isVisible()
        # os botões das IAs saíram da barra; as que não são de IA continuam
        assert not any(tab._apps[a][1].isVisible() for a in AP.IA if a in tab._apps)
        assert tab._apps["mpr"][1].isVisible()
        valem, outras = tab.ias_do_exame()
        assert "nodulos" in valem and "enfisema" in valem and "brats" in dict(outras)
        assert tab.app_na_barra("nodulos")
        tab._encher_menu_ia()
        textos = [a.text() for a in tab.ia_menu.actions()]
        assert "Nódulos" in textos and "Achados de IA (revisar, confirmar, descartar)…" in textos
        assert any(t.startswith("Outras IAs") for t in textos)
        sub = next(a.menu() for a in tab.ia_menu.actions() if a.text() == "Nódulos")
        itens = [a.text() for a in sub.actions()]
        assert itens == ["Procurar nódulos pulmonares nesta série (IA)…",          # os achados vão no fim da lista
                         "Refazer no exame (série preferida das Configurações)…",
                         "Apagar resultados desta IA (neste exame)…"]                  # 0.100.195
        # cada uma com o seu botão, como antes
        tab.agrupar_ia(False)
        app.processEvents()
        assert not tab._acao_ia.isVisible() and tab._apps["nodulos"][1].isVisible()
        assert w.settings.get(AP.CHAVE_IA_AGRUPADA) is False
        tab.agrupar_ia(True)
        assert tab._acao_ia.isVisible() and not tab._apps["nodulos"][1].isVisible()
    finally:
        w._really_quit = True
        w.settings.set("ui.confirmar_sair", False)
        w.close()


def test_ia_importada_aparece_sem_ia_do_ipe_para_o_exame(env, tmp_path, monkeypatch):
    """0.100.191 (Filipe, RM de mama): o botão IA só aparecia quando alguma IA do Ipê valia para o exame, e a IA
    importada ficava inalcançável. Agora aparece com modelo externo ligado, e o menu Aplicações também a lista."""
    from PySide6.QtWidgets import QApplication

    from ipe.ai import externos as X
    from ipe.core.config import Settings
    from ipe.ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    _exame(env, tmp_path)
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    w.show()
    try:
        assert w.handle_external({"accession": "NOD01"}) == "aberto"
        tab = w.tabs.currentWidget()
        monkeypatch.setattr(tab, "ias_do_exame", lambda: ([], []))
        monkeypatch.setattr(tab, "estado_das_aplicacoes", lambda: {a: (False, "") for a in tab._apps})
        tab._atualizar_aplicacoes_base()
        assert not tab._acao_ia.isVisible()                         # sem IA do Ipê e sem modelo externo
        m = X.criar_exemplo(tmp_path / "exemplo")
        X._settings_set(w.settings, X.CHAVE_LIGADO, True)
        X.adicionar(w.settings, X.ler_manifesto(m))
        tab._atualizar_aplicacoes_base()
        app.processEvents()
        assert tab._acao_ia.isVisible()
        nome = X.ler_manifesto(m).nome
        tab._encher_menu_ia()
        assert any(a.text().startswith(nome) for a in tab.ia_menu.actions())
        tab._encher_todas_as_aplicacoes()
        assert any(a.text().startswith(nome) for a in tab.todas_menu.actions())
    finally:
        w._really_quit = True
        w.settings.set("ui.confirmar_sair", False)
        w.close()


def test_volta_a_juntar_as_ias_sem_o_botao_ia(env, tmp_path):
    """0.100.196: com cada IA no seu botão o botão IA some; "Juntar as IAs no botão IA" fica no menu Aplicações, no
    botão direito da barra e no de cada IA."""
    from PySide6.QtWidgets import QApplication
    from ipe.core.config import Settings
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer import aplicacoes as AP
    QApplication.instance() or QApplication([])
    paths, db, repo = env
    _exame(env, tmp_path)
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    try:
        assert w.handle_external({"accession": "NOD01"}) == "aberto"
        tab = w.tabs.currentWidget()
        tab.agrupar_ia(False)
        assert not AP.ia_agrupada(tab.settings)
        tab._encher_todas_as_aplicacoes()
        a = next(x for x in tab.todas_menu.actions() if x.text() == "Juntar as IAs no botão IA")
        assert not a.isChecked()
        a.trigger()
        assert AP.ia_agrupada(tab.settings)
        aid = next(x for x in AP.IA if x in tab._apps)
        assert any(x.text() == "Juntar as IAs no botão IA" for x in tab.menu_da_aplicacao(aid).actions())
    finally:
        w._really_quit = True
        w.settings.set("ui.confirmar_sair", False)
        w.close()
