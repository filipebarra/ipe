"""“O que mudou?” e linha do tempo do paciente (0.100.194, Pixel Pandemonium)."""
import numpy as np
import pydicom
from pydicom.uid import generate_uid

from ipe.imaging import mudanca as MU
from ipe.imaging import registro_rigido as RR
from ipe.imaging.volume import Volume
from test_registro_rigido import _cabeca, _movido, _serie


def _par(n=48, sp=4.0, lesao=True, seed=0):
    rng = np.random.default_rng(seed)
    B = _cabeca(n, sp)
    a = B.data.copy()
    z, y, x = np.mgrid[0:n, 0:n, 0:n]
    c = (30, 22, 22)
    if lesao:
        a[((x - c[0]) ** 2 + (y - c[1]) ** 2 + (z - c[2]) ** 2) < 9] = 260
    A = Volume((a * 1.2 + rng.normal(0, 3, a.shape)).astype(np.float32), B.origin, B.row_dir, B.col_dir,
               B.slice_vec, sp, sp, None, "")
    M = RR.matriz((0, 0, 5, 3, -2, 1), RR._cantos(A).mean(0))
    Bm = _movido(B, M)
    Bm.data += rng.normal(0, 3, Bm.data.shape).astype(np.float32)
    return A, Bm, A.voxel_to_patient(*c)


def test_acha_a_lesao_nova_e_nao_acusa_o_resto():
    A, B, p = _par()
    r = MU.calcular(A, B, "rigido", tempo_max=60)
    assert r.qualidade == "boa"
    novas = [g for g in r.regioes if g["tipo"] in ("nova", "aumentou")]
    assert novas and min(np.linalg.norm(np.asarray(g["posicao"]) - p) for g in novas) < 8
    assert r.fracao < 0.05 and not any("espalhada" in a for a in r.avisos)
    assert "Desde 01/01/2025" in MU.frase(r, "20250101")


def test_sem_mudanca_quase_nada():
    A, B, _p = _par(lesao=False, seed=1)
    r = MU.calcular(A, B, "rigido", tempo_max=60)
    assert sum(g["ml"] for g in r.regioes if g["tipo"] in ("nova", "aumentou")) < 1.0
    assert r.fracao < 0.02


def test_por_partes_e_modo_sugerido():
    A, B, p = _par()
    r = MU.calcular(A, B, "partes", tempo_max=40)
    assert r.modo in ("partes", "rigido")
    assert any(np.linalg.norm(np.asarray(g["posicao"]) - p) < 8 for g in r.regioes)
    assert MU.modo_sugerido("SAG T2 COLUNA LOMBAR") == "partes"
    assert MU.modo_sugerido("RM JOELHO DIREITO") == "partes"
    assert MU.modo_sugerido("AX FLAIR CRANIO") == "rigido"


def test_semelhanca_avisa_o_que_nao_bate():
    a = {"modalidade": "MR", "descricao": "AX T2 FLAIR", "plano": "axial", "espessura": 5.0, "tipo": "2D", "n": 20}
    b = dict(a, espessura=1.2, tipo="3D", campo=3.0)
    a["campo"] = 1.5
    pts, avisos = MU.semelhanca(a, b)
    assert pts > 0 and any("espessura" in x for x in avisos) and any("campo" in x for x in avisos)
    assert MU.semelhanca(a, dict(a, modalidade="CT"))[0] < 0


def _dois_exames(tmp_path, env):
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    A, B, p = _par()
    ea, eb = generate_uid(), generate_uid()
    sa = _serie(tmp_path / "a", A, ea, generate_uid(), "AX FLAIR", "20260731")
    sb = _serie(tmp_path / "b", B, eb, generate_uid(), "AX FLAIR", "20250115")
    _serie(tmp_path / "c", _cabeca(20, 4.0), eb, generate_uid(), "SAG T1 SPIN ECO", "20250115")
    Importer(db, paths.storage).import_paths([tmp_path / "a", tmp_path / "b", tmp_path / "c"])
    return paths, db, repo, ea, eb, sa, sb, p


def test_par_gravar_e_linha_do_tempo(env, tmp_path):
    from ipe.ai import linha_do_tempo as LT
    paths, db, repo, ea, eb, sa, sb, p = _dois_exames(tmp_path, env)
    assert [r.study_uid for r in MU.anteriores(repo, ea)] == [eb]
    par = MU.escolher_par(repo, ea, sa)
    assert par is not None and par.serie_b == sb and par.data_b == "20250115"
    A, frames = MU.volume_da_serie(repo, sa)
    B, _f = MU.volume_da_serie(repo, sb)
    res = MU.calcular(A, B, "rigido", tempo_max=60)
    g = MU.gravar(res, A, frames, repo, db, paths.storage, ea, sa, par, "teste")
    descs = {s.series_uid: s.description for s in repo.series_for_study(ea)}
    assert MU.MARCA_ANTERIOR in descs[g["anterior"]]
    assert g["seg"] and descs[g["seg"][0]] == MU.desc_do_mapa(repo, sa) == f"{MU.DESC_SEG} · AX FLAIR"
    ds = pydicom.dcmread(repo.instances_for_series(g["anterior"])[0]["path"], stop_before_pixels=True)
    da = pydicom.dcmread(repo.instances_for_series(sa)[0]["path"], stop_before_pixels=True)
    assert ds.FrameOfReferenceUID == da.FrameOfReferenceUID and ds.StudyInstanceUID == ea
    ach = repo.achados(ea, MU.FERRAMENTA)
    assert ach[0]["rotulo"] == "R" and ach[0]["numeros"]["dias"]["v"] == 562
    assert any(a["rotulo"].startswith("M") and a["posicao"] for a in ach)
    # rodar de novo troca (não duplica) a série e a SEG
    g2 = MU.gravar(res, A, frames, repo, db, paths.storage, ea, sa, par, "teste")
    descs2 = [s.description for s in repo.series_for_study(ea)]
    assert descs2.count(MU.desc_do_mapa(repo, sa)) == 1 and sum(MU.MARCA_ANTERIOR in d for d in descs2) == 1
    assert g2["anterior"] != g["anterior"]
    lin = LT.coletar(repo, ea)
    assert [e["uid"] for e in lin.exames] == [eb, ea]
    nomes = {b.nome for b in lin.biomarcadores if b.ferramenta == MU.TITULO}
    assert "Volume novo" in nomes or "Regiões novas" in nomes


def test_linha_do_tempo_variacao_relevancia_e_comparavel(env, tmp_path):
    from ipe.ai import achados as AC
    from ipe.ai import linha_do_tempo as LT
    paths, db, repo, ea, eb, sa, sb, p = _dois_exames(tmp_path, env)

    def pet(uid, mtv, focos, trac, figado):
        repo.gravar_achados(uid, "carga_pet", [
            {"rotulo": "T", "tipo": "Carga", "local": f"{trac} · miT0", "numeros": {
                "mtv": AC.numero(mtv, "mL", "Volume tumoral (MTV)"), "n": AC.numero(focos, "", "Focos"),
                "f": AC.numero(figado, "", "Fígado (SUV médio)")}},
            {"rotulo": "L1", "tipo": "Foco", "local": "osso", "numeros": {"v": AC.numero(3.0, "mL", "Volume")}}])
    pet(eb, 100.0, 10, "PSMA", 5.0)
    pet(ea, 160.0, 14, "PSMA", 5.5)
    lin = LT.coletar(repo, ea)
    mtv = next(b for b in lin.biomarcadores if b.nome == "Volume tumoral (MTV)")
    assert mtv.unidade == "mL" and [q.valor for q in mtv.pontos] == [100.0, 160.0]
    assert abs(mtv.pontos[1].variacao_ant - 60.0) < 1e-6 and mtv.pontos[1].relevante
    focos = next(b for b in lin.biomarcadores if b.nome == "Focos")
    assert focos.pontos[1].relevante                                   # contagem subiu
    assert not any(b.nome == "Volume" for b in lin.biomarcadores)        # L1 é por foco: fica de fora
    assert lin.biomarcadores[0].mudou                                    # os que mudaram vêm primeiro
    pet(ea, 160.0, 14, "FDG", 5.5)                                       # traçador trocou → não comparável
    lin = LT.coletar(repo, ea)
    mtv = next(b for b in lin.biomarcadores if b.nome == "Volume tumoral (MTV)")
    assert not mtv.pontos[1].comparavel and not mtv.pontos[1].relevante and "traçador" in mtv.pontos[1].nota
    cab, linhas = LT.tabela(lin)
    assert cab[3:5] == ["15/01/2025", "31/07/2026"]
    LT.exportar(lin, tmp_path / "lt.xlsx")
    assert (tmp_path / "lt.xlsx").stat().st_size > 0


def test_telas(env, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from ipe.core.config import Settings
    from ipe.ui import linha_do_tempo_dialog as LTD
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer import mudanca_ui as MUI
    QApplication.instance() or QApplication([])
    paths, db, repo, ea, eb, sa, sb, p = _dois_exames(tmp_path, env)
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    try:
        w.open_study(ea)
        QApplication.processEvents()
        tab = next(iter(w.all_viewer_tabs()))
        tab.load_series_into(tab.active, sa)
        QApplication.processEvents()
        esc = MUI.EscolhaDialog(repo, ea, sa, tab)
        assert esc.c_exame.currentData() == eb and esc.par().serie_b == sb
        assert esc.c_modo.currentData() == "rigido"
        monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
        res, g = MUI.executar(tab, perguntar=False)
        QApplication.processEvents()
        assert g.get("anterior") and len(tab.viewports) == 2
        assert tab.viewports[1].series_uid == g["anterior"]
        dlg = tab._mudanca_dialogo
        assert dlg.t.rowCount() == min(len(res.regioes), MU.MAX_REGIOES)
        if dlg.t.rowCount():
            dlg.ir(0)
        assert "change.map" in tab.actions_by_id and "timeline.open" in tab.actions_by_id
        lt = tab.linha_do_tempo()
        QApplication.processEvents()
        assert lt.lista.count() >= 1 and lt.tabela.rowCount() >= 1
        lt.so_mudou.setChecked(True)
        lt.grafico.repaint()
        lt.close()
        # 0.100.196: o » fora da barra aparece quando os botões não cabem e lista os escondidos
        from PySide6.QtWidgets import QMenu
        from ipe.ui.viewer import barra as BA
        w.resize(500, 700)
        w.show()
        for _ in range(5):
            QApplication.processEvents()
        assert tab.botao_de_sobra.isVisible()
        m = QMenu()
        assert BA.encher_menu_de_sobra(tab.toolbar, m) > 0
        # 0.100.197: com o » à vista a barra não fica espremida, e o tamanho dos ícones muda a altura dela
        alturas = {}
        for t in ("pequeno", "medio", "grande"):
            tab.mudar_barra(tamanho=t)
            for _ in range(3):
                QApplication.processEvents()
            assert tab.toolbar.height() >= tab.toolbar.sizeHint().height()
            alturas[t] = tab.toolbar.height()
        assert alturas["pequeno"] < alturas["medio"] < alturas["grande"]
        # botões que entram depois (protocolo de RM mama, PET…) ficam do tamanho escolhido
        tab.mudar_barra(tamanho="grande")
        tab.update_modality_buttons()
        tab._aplicar_barra_do_usuario()
        lados = {b.iconSize().width() for _i, _n, _a, b, _t, _o in tab._itens_barra if b is not None}
        assert lados == {36}
        tab.mudar_barra(tamanho="medio")
        d = LTD.LinhaDoTempoDialog(repo, ea, None)
        assert d.linha.exames and isinstance(d, QDialog)
        d.close()
    finally:
        w._really_quit = True
        w.settings.set("ui.confirmar_sair", False)
        w.close()


def test_menu_de_series_uma_coluna_com_data():
    """0.100.195: a lista de séries do canto do quadro rola numa coluna só e tem a data de cada exame em destaque."""
    from PySide6.QtWidgets import QApplication, QMenu, QStyle
    from ipe.ui.viewer import viewer_tab as VT
    QApplication.instance() or QApplication([])
    m = QMenu()
    VT._uma_coluna(m)
    VT._cabecalho_do_exame(m, True, {"study_date": "20261223", "description": "RM CRANIO"}, True)
    VT._cabecalho_do_exame(m, False, {"study_date": "20240206"}, True)
    assert m.style().styleHint(QStyle.SH_Menu_Scrollable) == 1
    textos = [a.text() for a in m.actions()]
    assert textos == ["Exame atual · 23/12/2026 · RM CRANIO", "Exame anterior · 06/02/2024"]
    assert not any(a.isEnabled() for a in m.actions())


def test_apagar_resultados_da_ia_e_coluna_ia_no_painel(env, tmp_path):
    """0.100.195: coluna e filtro da IA nos achados; "Apagar resultados desta IA" leva achados e séries dela."""
    from PySide6.QtWidgets import QApplication, QMessageBox
    from ipe.ai import achados as AC
    from ipe.ai import apagar_ia as AP
    from ipe.core.config import Settings
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer import achados_painel as PAI
    QApplication.instance() or QApplication([])
    paths, db, repo, ea, eb, sa, sb, p = _dois_exames(tmp_path, env)
    par = MU.escolher_par(repo, ea, sa)
    A, frames = MU.volume_da_serie(repo, sa)
    B, _f = MU.volume_da_serie(repo, sb)
    MU.gravar(MU.calcular(A, B, "rigido", tempo_max=60), A, frames, repo, db, paths.storage, ea, sa, par, "t")
    repo.gravar_achados(ea, "flames", [{"rotulo": "SB", "tipo": "Lesões", "local": "encéfalo",
                                         "numeros": {"n": AC.numero(3, "", "Lesões")}}])
    n, ss = AP.resumo(repo, ea, "mudanca")
    assert n >= 1 and len(ss) >= 2                                  # anterior registrado + SEG
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    try:
        w.open_study(ea)
        QApplication.processEvents()
        tab = next(iter(w.all_viewer_tabs()))
        pai = PAI.abrir(tab)
        assert PAI.COLUNAS[0] == "IA"
        ias = {pai.c_ia.itemData(i) for i in range(pai.c_ia.count())}
        assert {"mudanca", "flames"} <= ias
        pai.c_ia.setCurrentIndex(pai.c_ia.findData("flames"))
        assert pai.t.rowCount() == 1 and "FLAIR" in pai.t.item(0, 0).toolTip()
        res = tab.apagar_resultados_ia("mudanca", confirmar=False)
        assert res["achados"] == n and len(res["series"]) == len(ss)
        assert not repo.achados(ea, MU.FERRAMENTA) and repo.achados(ea, "flames")
        descs = [s.description for s in repo.series_for_study(ea)]
        assert MU.DESC_SEG not in descs and not any(MU.MARCA_ANTERIOR in d for d in descs) and "AX FLAIR" in descs
        pai.c_ia.setCurrentIndex(0)
        pai.recarregar()
        assert pai.c_ia.findData("mudanca") < 0
        assert any("Apagar resultados" in a.text() for a in tab.findChildren(type(tab.mudanca_action)))
    finally:
        w._really_quit = True
        w.settings.set("ui.confirmar_sair", False)
        w.close()


def test_botao_de_sobra_mostra_os_que_nao_cabem():
    """0.100.195: o » da barra abre um menu com os botões que não couberam (no Windows a janelinha do Qt vinha vazia)."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QApplication, QMenu, QToolBar, QToolButton
    from ipe.ui.viewer import barra as BA
    QApplication.instance() or QApplication([])
    tb = QToolBar()
    for i in range(30):
        b = QToolButton()
        b.setDefaultAction(QAction(f"Botão {i}", tb))
        if i == 29:
            m = QMenu(b)
            m.addAction("opção")
            b.setMenu(m)
        tb.addWidget(b)
    tb.resize(300, 60)
    tb.show()
    QApplication.processEvents()
    BA._mostrar_botao_de_sobra(tb)
    menu = QMenu()
    n = BA.encher_menu_de_sobra(tb, menu)
    assert n > 0 and any(a.text() == "Botão 29" for a in menu.actions())
    sub = next(a.menu() for a in menu.actions() if a.text() == "Botão 29")
    assert [x.text() for x in sub.actions() if x.text()][:2] == ["Botão 29", "opção"]
    ext = tb.findChild(QToolButton, "qt_toolbar_ext_button")
    assert ext.menu() is not None
    tb.close()


# ------------------------------------------------------------------ em lote (0.100.197)
def _tres_exames(tmp_path, env):
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    A, B, _p = _par()
    ex = {d: generate_uid() for d in ("20260731", "20250115", "20240110")}
    flair, t1 = {}, {}
    for i, (d, st) in enumerate(ex.items()):
        flair[d] = _serie(tmp_path / f"f{i}", A if i == 0 else B, st, generate_uid(), "AX FLAIR", d)
        t1[d] = _serie(tmp_path / f"t{i}", _cabeca(20, 4.0), st, generate_uid(), "SAG T1 SPIN ECO", d)
    Importer(db, paths.storage).import_paths(sorted(tmp_path.iterdir()))
    return paths, db, repo, ex, flair, t1


def test_tarefas_em_lote_consecutivos_e_basal(env, tmp_path):
    paths, db, repo, ex, flair, t1 = _tres_exames(tmp_path, env)
    marc = {ex[d]: [flair[d], t1[d]] for d in ex}
    tarefas, sem = MU.tarefas_em_lote(repo, marc)
    pares = {(t.par.serie_a, t.par.serie_b) for t in tarefas}
    assert pares == {(flair["20260731"], flair["20250115"]), (t1["20260731"], t1["20250115"]),
                     (flair["20250115"], flair["20240110"]), (t1["20250115"], t1["20240110"])} and not sem
    assert all(t.study_a == ex[t.data_a] for t in tarefas)
    tarefas_b, _ = MU.tarefas_em_lote(repo, marc, basal=True)
    assert len(tarefas_b) == 6 and (flair["20260731"], flair["20240110"]) in {(t.par.serie_a, t.par.serie_b)
                                                                            for t in tarefas_b}
    # só o FLAIR no exame do meio: o T1 do mais novo fica sem par (não pula para o mais antigo)
    tarefas_c, sem_c = MU.tarefas_em_lote(repo, {ex["20260731"]: [flair["20260731"], t1["20260731"]],
                                                 ex["20250115"]: [flair["20250115"]]})
    assert len(tarefas_c) == 1 and [s for s, _m in sem_c] == [t1["20260731"]]
    assert MU.tarefas_em_lote(repo, {ex["20260731"]: [flair["20260731"]]})[0] == []


def test_duas_series_no_mesmo_exame_nao_se_apagam(env, tmp_path):
    paths, db, repo, ex, flair, t1 = _tres_exames(tmp_path, env)
    ea, eb = ex["20260731"], ex["20250115"]
    tarefas, _ = MU.tarefas_em_lote(repo, {ea: [flair["20260731"], t1["20260731"]], eb: [flair["20250115"],
                                                                                       t1["20250115"]]})
    for t in tarefas:
        A, fa = MU.volume_da_serie(repo, t.par.serie_a)
        B, _fb = MU.volume_da_serie(repo, t.par.serie_b)
        res = MU.calcular(A, B, "rigido", tempo_max=30)
        MU.gravar(res, A, fa, repo, db, paths.storage, ea, t.par.serie_a, t.par, "teste")
    descs = [s.description for s in repo.series_for_study(ea)]
    assert sum(MU.MARCA_ANTERIOR in d for d in descs) == 2
    resumos = [a for a in repo.achados(ea, MU.FERRAMENTA) if a["rotulo"] == "R"]
    assert {a["series_uid"] for a in resumos} == {flair["20260731"], t1["20260731"]}
    assert any("AX FLAIR" in a["tipo"] for a in resumos)
    from ipe.ai import apagar_ia
    assert len([s for s in apagar_ia.series(repo, ea, "mudanca")]) >= 2


def test_janela_do_lote_marca_parecidas_e_roda(env, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt, Signal
    from PySide6.QtWidgets import QApplication, QWidget

    from ipe.ui.viewer import mudanca_lote_ui as ML
    from ipe.ui.viewer import mudanca_ui as MUI
    QApplication.instance() or QApplication([])
    paths, db, repo, ex, flair, t1 = _tres_exames(tmp_path, env)
    d = ML.LoteDialog(repo, ex["20260731"], flair["20260731"])
    marc = d.marcadas()
    assert marc == {ex[k]: [flair[k]] for k in ex}             # a do quadro ativo e as parecidas nos outros
    assert d.pares.count() == 2 and d.ok.isEnabled()
    d.k_parecidas.setChecked(False)
    d._item_da_serie(t1["20250115"]).setCheckState(0, Qt.Checked)
    assert d.marcadas()[ex["20250115"]] == [flair["20250115"], t1["20250115"]]
    assert ex["20260731"] in d.marcadas() and t1["20260731"] not in d.marcadas()[ex["20260731"]]
    d.desmarcar_tudo()
    assert d.marcadas() == {} and not d.ok.isEnabled()

    class Aba(QWidget):
        status_message = Signal(str)

        def __init__(self):
            super().__init__()
            self.repo, self.active, self.mudou = repo, None, 0

        def achados_mudaram(self):
            self.mudou += 1
    tab = Aba()
    feitos = []
    monkeypatch.setattr(MUI, "_calcular_par", lambda tab, serie, par, *a: (None, None, "res-" + serie))
    monkeypatch.setattr(MUI, "_gravar_par", lambda tab, res, A, f, st, serie, par: feitos.append((st, serie))
                        or {"anterior": "x"})
    monkeypatch.setattr(MU, "contagem", lambda r: {"nova": (1, 0.1), "aumentou": (0, 0), "diminuiu": (0, 0)})
    monkeypatch.setattr(MU, "frase", lambda r, data: "mudou")
    tarefas, _ = MU.tarefas_em_lote(repo, {ex[k]: [flair[k], t1[k]] for k in ex})
    linhas = ML.executar_lote(tab, tarefas, {})
    assert len(linhas) == 4 and len(feitos) == 4 and tab.mudou == 1
    assert {st for st, _s in feitos} == {ex["20260731"], ex["20250115"]}
    dlg = tab._mudanca_lote_dialogo
    assert dlg.tabela.rowCount() == 4 and dlg.tabela.item(0, 3).text() == "1"
    dlg.close()
