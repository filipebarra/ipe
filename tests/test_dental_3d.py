"""Odontologia, etapa 1 do pacote (0.100.172): planejamento no 3D, mapa de cores da via aérea, exportar a vista e
exportar o planejamento em 3D."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from ipe.core.config import Settings
from ipe.imaging import dental_3d as D3
from ipe.imaging.dental_canal import Implante
from ipe.importer.scanner import Importer


def _dados():
    caminho = np.array([[x, 0.0, -10.0] for x in np.linspace(-20, 20, 41)])
    imp_longe = Implante([0, 8, 5], [0, 0, -1], 4.0, 10.0)          # ponta em z = −5: 5 mm acima da parede
    imp_dentro = Implante([10, 0, 0], [0, 0, -1], 4.0, 12.0)        # ponta em z = −12: invade o canal
    return {"canais": {"D": caminho.tolist()}, "raio": {"D": 1.5}, "visiveis": {"D": True},
            "implantes": [imp_longe.como_dict(), imp_dentro.como_dict()],
            "riscos": [{"nome": "Assoalho do seio", "pt": [0, 0, 20], "raio": 0.0}]}


def test_mascaras_do_planejamento():
    vols = D3.planejamento_volumes(_dados())
    assert [v.label.split(" (")[0] for v in vols] == ["Canal mandibular D", "Implante 1", "Implante 2", "Assoalho do seio"]
    canal, imp1, imp2, risco = vols
    assert canal.color == D3.COR_CANAL
    assert canal.contem([0, 0, -10]) and canal.contem([0, 1.2, -10]) and not canal.contem([0, 2.5, -10])
    assert imp1.color == D3.COR_ESTADO["ok"] and imp2.color == D3.COR_ESTADO["invade"]
    assert imp1.contem([0, 8, 0]) and imp1.contem([1.8, 8, 0]) and not imp1.contem([0, 8, 6]) and not imp1.contem([0, 8, -6])
    # volume do cilindro: π r² L = 125,7 mm³ (grade de 0,4 mm)
    vox = imp1.mascara.sum() * 0.4 ** 3
    assert vox == pytest.approx(np.pi * 4 * 10, rel=0.12)
    assert risco.contem([0, 0, 20]) and risco.contem([0, 0, 21.3]) and risco.color == D3.COR_RISCO
    # canal escondido não vai ao 3D
    d = _dados()
    d["visiveis"] = {"D": False}
    assert not any(v.label.startswith("Canal") for v in D3.planejamento_volumes(d))


def _fechada(f):
    """Toda aresta em exatamente dois triângulos (malha estanque, boa para impressão)."""
    from collections import Counter
    arestas = Counter(tuple(sorted(e)) for t in f for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])))
    return set(arestas.values()) == {2}


def test_malhas_fechadas_e_no_lugar():
    v, f = D3.malha_cilindro([0, 0, 0], [0, 0, -1], 4.0, 10.0)
    assert _fechada(f)
    assert v[:, 2].min() == pytest.approx(-10.0, abs=1e-5) and v[:, 2].max() == pytest.approx(0.0, abs=1e-5)
    assert np.hypot(v[:, 0], v[:, 1]).max() == pytest.approx(2.0, abs=1e-4)
    v, f = D3.malha_tubo([[x, 0, 0] for x in range(0, 30, 2)], 1.5)
    assert _fechada(f)
    raio = np.hypot(v[:-2, 1], v[:-2, 2])
    assert raio.min() == pytest.approx(1.5, abs=1e-3) and raio.max() == pytest.approx(1.5, abs=1e-3)
    v, f = D3.malha_esfera([5, 5, 5], 2.0)
    assert _fechada(f) and np.linalg.norm(v - 5, axis=1).max() == pytest.approx(2.0, abs=1e-4)
    partes = D3.planejamento_malhas(_dados())
    assert [p.name for p in partes][:2] == ["Canal mandibular D", "Implante 1 D4x10mm"]
    assert partes[2].color == D3.COR_ESTADO["invade"]


def test_mapa_de_area_vai_do_vermelho_ao_azul():
    m = np.zeros((30, 20, 20), bool)
    for k in range(30):
        r = 2 + abs(k - 10) * 0.4                     # estreita no corte 10
        yy, xx = np.mgrid[0:20, 0:20]
        m[k] = (yy - 10) ** 2 + (xx - 10) ** 2 <= r * r
    faixas = D3.mapa_de_area(m, (1.0, 0.5, 0.5))
    assert faixas[0]["cor"] == D3.CORES_MAPA[0] and faixas[-1]["cor"] == D3.CORES_MAPA[-1]
    assert faixas[0]["mascara"][10].any() and not faixas[0]["mascara"][29].any()
    assert faixas[-1]["mascara"][29].any()
    soma = sum(f["mascara"].astype(int) for f in faixas)
    assert (soma == m.astype(int)).all()                 # cada voxel da via aérea numa faixa só
    assert "vermelho" in D3.legenda_do_mapa(faixas) and "mm²" in D3.legenda_do_mapa(faixas)
    assert D3.mapa_de_area(np.zeros((3, 3, 3), bool), (1, 1, 1)) == []


def test_passo_para_malha():
    assert D3.passo_para_malha((100, 100, 100)) == 1
    assert D3.passo_para_malha((600, 600, 600)) == 3


def test_gui_planejamento_3d_vista_e_modelo(env, sample_dir, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox
    from ipe.imaging import dental_regioes as R
    from ipe.imaging.dental import CortesTransversais
    from ipe.ui.main_window import MainWindow
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    paths, db, repo = env
    app = QApplication.instance() or QApplication([])
    Importer(db, paths.storage).import_paths([sample_dir])
    w = MainWindow(paths, Settings(paths.settings_file))
    w.resize(1300, 800)
    w.show()
    w.browser.refresh()
    assert w.handle_external({"accession": "ACC1001"}) == "aberto"
    tab = w.tabs.currentWidget()
    tab.set_layout(1, 1)
    app.processEvents()
    a = tab.viewports[0]
    tab._activate(a)
    h, wd = a._img.pixels.shape
    pts = [a.pixel_to_patient(wd * fx, h * fy) for fx, fy in ((0.25, 0.7), (0.35, 0.4), (0.5, 0.3), (0.65, 0.4), (0.75, 0.7))]
    # sem arcada: avisa
    assert tab.planejamento_no_3d() is False
    assert tab.create_arch(a, np.array(pts)) is True
    arco = a._arcada
    cts_vp = next(v for v in tab._shown() if isinstance(v.mpr_plane, CortesTransversais))
    cts = cts_vp.mpr_plane
    k0 = cts.idx0 - 4
    cts_vp.go_to(k0)
    topo = cts.ponto3d(k0, cts.cols // 2, cts.rows // 2)
    centro = cts.centro(k0)
    arco.canais["D"] = np.array([centro + t * arco.tang[arco.indice_no_caminho(cts.numero(k0))] - 12 * arco.up
                                 for t in np.linspace(-10, 10, 21)])
    assert tab.colocar_implante(cts_vp, topo, None) is True
    # o 3D da série mostra o planejamento (a aba acrescenta as máscaras às estruturas do exame)
    extras = tab.volumes_3d_extras(a._arcada_uid)
    assert len(extras) == 2 and extras[0].label.startswith("Canal")
    assert tab.volumes_3d_extras(a._arcada_uid) is extras                 # cache
    assert tab.planejamento_no_3d() is True
    v3 = next(v for v in tab._shown() if getattr(v, "render3d", None) is not None)
    assert len(tab._shown()) == 4 and v3 is not a
    vista = v3.render3d
    assert vista.estruturas and vista.r.labels is not None and vista.r.labels.any()
    # a arcada continua aberta nos três quadros
    assert a._arcada is arco and isinstance(cts_vp.mpr_plane, CortesTransversais)
    # exportar a vista: PNG e no exame
    arquivos = tab.exportar_vista_odonto({"destino": "png", "pan": True, "corte": True, "lamina": True, "n": 5, "passo": 2},
                                         pasta=str(tmp_path))
    assert len(arquivos) == 3 and all((tmp_path / p.split("/")[-1]).is_file() for p in arquivos)
    from PySide6.QtGui import QImage
    lam = QImage(arquivos[2])
    assert lam.width() > QImage(arquivos[1]).width() * 4                 # 5 cortes lado a lado
    assert cts_vp.index == k0                                            # volta ao corte de antes
    antes = len(repo.series_for_study(a.study_uid))
    series = tab.exportar_vista_odonto({"destino": "dicom", "pan": True, "corte": False, "lamina": False, "n": 3, "passo": 1})
    assert len(series) == 1 and len(repo.series_for_study(a.study_uid)) == antes + 1
    # exportar o modelo: osso + canal + implante em 3MF (um arquivo) e em STL (um por peça)
    um = tab.exportar_modelo_odonto({"formato": "3mf", "osso": True, "plan": True}, caminho=str(tmp_path / "plan.3mf"))
    assert len(um) == 1 and (tmp_path / "plan.3mf").stat().st_size > 1000
    varios = tab.exportar_modelo_odonto({"formato": "stl", "osso": False, "plan": True}, caminho=str(tmp_path / "plan.stl"))
    assert len(varios) == 2 and any("Canal" in p for p in varios)
    # via aérea: o mapa de cores vira um objeto do exame (cortes e 3D) e a legenda entra no resultado
    mascara = np.zeros((6, 8, 8), bool)
    for k in range(6):
        r = 1 + k * 0.5
        yy, xx = np.mgrid[0:8, 0:8]
        mascara[k] = (yy - 4) ** 2 + (xx - 4) ** 2 <= r * r
    monkeypatch.setattr(R, "segmentar_cavidade", lambda *a_, **k_: {"mascara": mascara, "offset": (0, 0, 0), "limiar": 1.0,
                                                                    "ar": 0.0, "tecido": 10.0, "vazou": False})
    assert tab.via_aerea(a, pts[0]) is True
    mapa = [o for o in tab.overlay_objects if o.key.startswith("odonto:via_aerea")]
    assert len(mapa) == 1 and len(mapa[0].volumes) >= 2
    assert "Mapa de cores" in tab.ultimo_relatorio_odonto
    assert tab.via_aerea(a, pts[0]) is True                               # medir de novo troca, não duplica
    assert len([o for o in tab.overlay_objects if o.key.startswith("odonto:via_aerea")]) == 1
    w.close()
