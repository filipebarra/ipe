"""0.100.184: angio-TC por vaso — linha central, cortes transversais, MPR curvo, estenose e a IA de vasos."""
from types import SimpleNamespace

import numpy as np
import pytest
from pydicom.uid import generate_uid

from ipe.imaging import vaso as V
from ipe.imaging.volume import Volume


def _volume(v):
    return Volume(v, np.zeros(3), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), 1.0, 1.0,
                  None, "")


def tubo_curvo(estenose=True):
    """Tubo contrastado (raio 4 mm, 400 HU) curvo em x, em tecido de 40 HU; estenose de 50% do diâmetro em z 60–70."""
    N = (120, 80, 80)
    k, j, i = np.mgrid[0:N[0], 0:N[1], 0:N[2]].astype(np.float32)
    cx = 40 + 15 * np.sin(k / 30)
    r = np.where((k >= 60) & (k <= 70), 2.0, 4.0) if estenose else 4.0
    d = np.where((i - cx) ** 2 + (j - 40) ** 2 <= r ** 2, 400, 40).astype(np.int16)
    masc = (i - cx) ** 2 + (j - 40) ** 2 <= 16
    return d, masc


def test_linha_cortes_e_estenose():
    d, masc = tubo_curvo()
    vol = _volume(d)
    linha, s = V.linha_do_vaso(masc, vol)
    assert len(linha) > 30 and s[-1] == pytest.approx(130, abs=12)
    assert linha[0][2] > linha[-1][2], "sem referência, a ponta proximal é a de cima"
    vs = V.recentrar_na_luz(V.Vaso("tubo", linha), vol)
    meio = vs.path[len(vs.path) // 2]
    assert abs(meio[0] - (40 + 15 * np.sin(meio[2] / 30))) < 0.8 and abs(meio[1] - 40) < 0.8
    ct = V.CortesDoVaso(vs, vol)

    def corte_em(z):
        return ct.indice_do_caminho(vs.mais_perto([40 + 15 * np.sin(z / 30), 40, z])[0])
    normal, apertado = ct.medir(corte_em(30)), ct.medir(corte_em(65))
    assert normal["deq"] == pytest.approx(8, abs=1.0) and apertado["deq"] == pytest.approx(4, abs=0.8)
    est = V.estenose(apertado, normal)
    assert est["diametro_eq"] == pytest.approx(50, abs=10) and est["area"] == pytest.approx(75, abs=10)
    # o corte é perpendicular: a luz é redonda (máximo ≈ mínimo) mesmo na curva
    assert normal["dmax"] - normal["dmin"] < 1.6
    # MPR curvo: uma linha por ponto do caminho; a coluna do meio é a luz do começo ao fim
    cv = V.CurvoDoVaso(vs, vol)
    im = cv.image(0).pixels
    assert im.shape == (len(vs.path), cv.cols)
    meio_col = im[10:-10, cv.cols // 2]
    assert (meio_col > 250).mean() > 0.95
    assert cv.image(9).pixels.shape == im.shape                      # girado 45°
    # ponto3d / projetar fecham
    P = ct.ponto3d(5, 30.0, 50.0)
    u, v, dist = ct.projetar(5, P)
    assert (u, v) == pytest.approx((30.0, 50.0), abs=1e-6) and abs(dist) < 1e-6
    # perfil acha a estenose
    pf = [x for x in V.perfil(ct, 2) if x[1] is not None]
    assert min(x[1] for x in pf) < 5.0 and max(x[1] for x in pf) > 7.0


def test_caminho_a_mao_e_dict():
    d, _m = tubo_curvo(estenose=False)
    vol = _volume(d)
    pts = [[40 + 15 * np.sin(z / 30), 40, z] for z in (10, 40, 70, 100)]
    vs = V.Vaso.de_pontos("Coronária 1", pts)
    assert vs.origem == "à mão" and vs.comprimento > 85
    vs2 = V.Vaso.de_dict(vs.para_dict())
    assert vs2.nome == "Coronária 1" and vs2.comprimento == pytest.approx(vs.comprimento, abs=3)
    m = V.CortesDoVaso(vs, vol).medir(40)
    assert m is not None and m["deq"] == pytest.approx(8, abs=1.2)
    with pytest.raises(Exception):
        V.Vaso("x", np.array([[0, 0, 0.0]]))


def fantoma_y():
    """Aorta vertical (x = 60, raio 9) de z 40 a 150; ilíacas descendo em diagonal até z 0 (x 35 e 85, raio 4);
    carótida esquerda subindo de z 150 a 190 em x = 70 (raio 3); veia cava em x = 90. Tudo "contrastado"
    (HU 3500 + código) dentro de uma parede (3000 + código) de 1 mm."""
    N = (200, 90, 120)
    v = np.full(N, 40, np.int16)
    k, j, i = np.mgrid[0:N[0], 0:N[1], 0:N[2]].astype(np.float32)

    def por(m_luz, m_tudo, cod):
        v[m_tudo] = 3000 + cod
        v[m_luz] = 3500 + cod
    r_ao = np.sqrt((i - 60) ** 2 + (j - 45) ** 2)
    zona = (k >= 40) & (k <= 150)
    por(zona & (r_ao <= 8), zona & (r_ao <= 9), 1)
    for x_fim, cod in ((35.0, 7), (85.0, 8)):                     # direita do paciente = x menor
        cx = 60 + (x_fim - 60) * (40 - k) / 40
        r = np.sqrt((i - cx) ** 2 + (j - 45) ** 2)
        z2 = (k < 40) & (k >= 0)
        por(z2 & (r <= 3), z2 & (r <= 4), cod)
    rc = np.sqrt((i - 70) ** 2 + (j - 45) ** 2)
    z3 = (k > 150) & (k < 195)
    por(z3 & (rc <= 2.5), z3 & (rc <= 3.2), 4)
    rv = np.sqrt((i - 95) ** 2 + (j - 45) ** 2)
    z4 = (k >= 20) & (k <= 140)
    por(z4 & (rv <= 7), z4 & (rv <= 8), 10)
    return v


def _conta(v):
    from ipe.ai import vasos as VS
    from ipe.ai.totalseg_worker import _simular
    t = SimpleNamespace(vol=_volume(v), series_uid="x", descricao_serie="ANGIO", frames=[], versao="")
    return VS.calcular(t, _simular(v, [{"nome": "total", "vasos": True}]), None)


def test_ia_vasos_no_fantoma():
    from ipe.ai import vasos as VS
    res = _conta(fantoma_y())
    assert res.calculado
    assert set(res.vasos) == {"aorta", "iliac_artery_right", "iliac_artery_left", "common_carotid_artery_left",
                              "inferior_vena_cava"}
    ao = res.vasos["aorta"]
    assert ao.comprimento == pytest.approx(110, abs=12) and ao.dmax == pytest.approx(18, abs=2.5)
    il = res.vasos["iliac_artery_right"]
    assert il.linha[0][2] > il.linha[-1][2], "a ponta proximal da ilíaca é a que encosta na aorta"
    assert il.linha[-1][0] < 45 and il.dmax == pytest.approx(8, abs=2)
    cc = res.vasos["common_carotid_artery_left"]
    assert cc.linha[0][2] < cc.linha[-1][2], "a carótida sai da aorta para cima"
    itens = VS.itens_para_o_banco(res, SimpleNamespace(series_uid="x"), "")
    assert {x["rotulo"] for x in itens} == {"AO", "ILD", "ILE", "CCE", "VCI"}
    d = VS.linhas_para_o_banco(res)
    vs = [V.Vaso.de_dict(x) for x in d["vasos"]]
    assert {x.nome for x in vs} >= {"Aorta", "Ilíaca direita"}
    txt = VS.laudo([dict(itens[0], estado="confirmado")])
    assert "maior diâmetro externo" in txt


def _serie(pasta, pat, study, desc, vol, numero):
    from ipe.core.sample_data import _base, _mono, _save
    series = {"uid": generate_uid(), "number": numero, "description": desc}
    for k in range(vol.shape[0]):
        ds = _base("1.2.840.10008.5.1.4.1.1.2", pat, study, series, "CT")
        ds.InstanceNumber = k + 1
        ds.ImagePositionPatient = [0, 0, float(k)]
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.PixelSpacing = [1.0, 1.0]
        ds.SliceThickness = 1.0
        ds.RescaleSlope, ds.RescaleIntercept = 1, 0
        _mono(ds, vol[k].astype(np.int16), signed=True)
        _save(ds, pasta / series["uid"])
    return series["uid"]


def test_trabalho_grava_seg_achados_e_linhas(env, tmp_path):
    from ipe.ai import ferramentas as FE
    from ipe.ai import totalseg as TS
    from ipe.ai import vasos as VS
    from ipe.imaging.series import FrameCache
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    pat = {"name": "VASOS^TESTE", "id": "VS1", "birth": "19500101", "sex": "M"}
    study = {"uid": generate_uid(), "date": "20261212", "accession": "VS1", "description": "ANGIOTC DE AORTA",
             "for": generate_uid()}
    _serie(tmp_path / "vs", pat, study, "ANGIO ARTERIAL 1.0", fantoma_y(), 2)
    Importer(db, paths.storage).import_paths([tmp_path / "vs"])
    assert VS.exame_serve({"modalities": "CT", "description": "ANGIOTC DE AORTA"})
    serie, motivo = VS.escolher_serie(repo, study["uid"])
    assert serie, motivo
    t = TS.Trabalho(repo, FrameCache(64), None, study["uid"], serie, simular=True)
    FE.preparar_trabalho(t, VS)
    t.preparar()
    t.rodar_aqui()
    res, versao = FE.rodar_conta(t, VS, None)
    out = FE.gravar(t, VS, res, versao, db, paths.storage, repo, None)
    assert out["seg_path"] and VS.ja_feita(repo, study["uid"]) and len(out["achados"]) == 5
    linhas = repo.get_app_setting(VS.chave_linhas(serie), None)
    assert linhas and len(linhas["vasos"]) == 5
    t.limpar()


def test_painel_angio_por_vaso(env, tmp_path, monkeypatch):
    import time

    from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

    from ipe.core.config import Settings
    from ipe.importer.scanner import Importer
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer.vasos_painel import VasosPainel, abrir_vasos
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    pat = {"name": "VASOS^TELA", "id": "VS2", "birth": "19500101", "sex": "F"}
    study = {"uid": generate_uid(), "date": "20261212", "accession": "VS2", "description": "ANGIOTC DE AORTA",
             "for": generate_uid()}
    _serie(tmp_path / "vs2", pat, study, "ANGIO ARTERIAL 1.0", fantoma_y(), 2)
    Importer(db, paths.storage).import_paths([tmp_path / "vs2"])
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", lambda _p, _t, msg, *a, **k: avisos.append(msg))
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, msg, *a, **k: avisos.append("ERRO " + msg))
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    w.resize(1400, 850)
    w.show()
    try:
        assert w.handle_external({"accession": "VS2"}) == "aberto"
        tab = w.tabs.currentWidget()
        app.processEvents()
        assert tab.app_na_barra("vasos") and "vasos.auto" in tab.actions_by_id
        assert "não validada" in tab.actions_by_id["vasos.auto"].toolTip()             # aviso pequeno (0.100.184)
        from PySide6.QtWidgets import QToolButton
        ext = tab.toolbar.findChild(QToolButton, "qt_toolbar_ext_button")                # 0.100.187: o "»" aparece
        assert ext is not None and not ext.icon().isNull() and ext.toolTip()
        vp = next(v for v in tab.viewports if v.frames)
        p = abrir_vasos(tab)
        assert isinstance(p, VasosPainel) and p.lista.count() == 0
        tab.ferramenta_ia("vasos", vp, simular=True)
        fim = time.time() + 240
        while not any(a.startswith("Vasos prontos") or a.startswith("ERRO") for a in avisos) and time.time() < fim:
            app.processEvents()
            time.sleep(0.05)
        assert any(a.startswith("Vasos prontos") for a in avisos), avisos
        p.carregar()
        nomes = [p.lista.item(k).data(0x0100).nome for k in range(p.lista.count())]
        assert "Aorta" in nomes and "Ilíaca direita" in nomes, nomes
        aorta = next(v for v in p.vasos if v.nome == "Aorta")
        assert p.abrir(aorta)
        a_cortes, a_curvo = p.alvos
        assert len(tab._shown()) >= 3 and a_cortes is not vp and a_curvo is not vp
        assert a_cortes.mpr_plane is p.cortes and a_curvo.mpr_plane is p.curvo
        p.ir_para(50)
        app.processEvents()
        assert a_cortes.index == 50 and p.pos.value() == 50
        assert p.medida is not None and p.medida["deq"] == pytest.approx(16, abs=2.5)
        # o axial foi ao corte do ponto do vaso
        c = p.cortes.centro(50)
        assert abs(vp.patient_to_pixel(c)[2]) <= 1.0
        p.usar_referencia()
        assert "Contra a referência" in p.info.text()
        for v in (vp, a_cortes, a_curvo):
            v.grab()                                                     # pinta rótulos, luz e faixa sem erro
        import os
        if os.environ.get("IPE_FOTO_VASOS"):
            app.processEvents()
            w.grab().save(os.environ["IPE_FOTO_VASOS"])
        # caminho à mão (coronária): o MPR curvo vira um vaso da lista
        monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **k: ("DA (descendente anterior)", True))
        p.comecar_caminho()
        assert p.capturando and tab.left_tool == "curve"
        pts = np.array([[60.0, 45, 60], [60, 45, 90], [60, 45, 120]])
        assert tab.create_curved(vp, pts)
        assert not p.capturando
        assert any(v.nome.startswith("DA") and v.origem == "à mão" for v in p.vasos)
        assert p.atual.nome.startswith("DA")
        p.apagar_caminho()
        assert not any(v.origem == "à mão" for v in p.vasos)
        p.close()
        assert getattr(tab, "_vasos_painel", None) is None
    finally:
        w.close()
