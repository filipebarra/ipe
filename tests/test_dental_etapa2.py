"""Odontologia, etapa 2 do pacote (0.100.173): ATM (espaço articular), cisto do seio, panorâmica sintética e
ceph lateral."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from ipe.core.config import Settings
from ipe.imaging import dental_medidas as DM
from ipe.imaging import dental_projecoes as DP
from ipe.importer.scanner import Importer

AR, MOLE, OSSO = -1000.0, 40.0, 1200.0


class _Vol:
    def __init__(self, data, passo=0.5, origem=(0, 0, 0)):
        self.data = data
        self.passo = passo
        self.origin = np.asarray(origem, float)

    def matrix(self):
        return np.eye(3) * self.passo


def _grade(n, passo):
    k, j, i = np.mgrid[0:n, 0:n, 0:n]
    return np.stack([i, j, k], axis=-1) * passo            # (x, y, z) em mm


def test_atm_espacos_iguais_em_volta_do_condilo():
    n, p = 60, 0.5
    P = _grade(n, p)
    c = np.array([15.0, 15.0, 12.0])
    r = np.linalg.norm(P - c, axis=-1)
    data = np.full((n, n, n), MOLE, np.float32)
    data[r <= 5] = OSSO                                    # côndilo
    data[(r >= 8) & (r <= 11) & (P[..., 2] > c[2])] = OSSO  # fossa (cúpula 3 mm acima)
    data[P[..., 2] < 3] = AR
    row, col = np.array([0, 1.0, 0]), np.array([0, 0, -1.0])   # corte sagital
    out = DM.medir_atm(data, np.eye(3) * p, (0, 0, 0), c, row, col, t_osso=600.0)
    for nome in ("anterior", "superior", "posterior"):
        assert out["espacos"][nome] == pytest.approx(3.0, abs=0.6), nome   # meio voxel de cada lado
    assert out["largura_ap_mm"] == pytest.approx(10.0, abs=0.8)
    a, b = out["segmentos"]["anterior"]
    assert b[1] < c[1] and b[2] > c[2]                     # anterior = −y, acima
    with pytest.raises(ValueError):                          # corte axial não serve
        DM.medir_atm(data, np.eye(3) * p, (0, 0, 0), c, np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), t_osso=600.0)
    with pytest.raises(ValueError):                          # clique fora do osso
        DM.medir_atm(data, np.eye(3) * p, (0, 0, 0), c + [0, 0, 6.5], row, col, t_osso=600.0)
    txt = DM.texto_atm({"direita": out, "esquerda": {**out, "espacos": {**out["espacos"], "superior": 2.0}}})
    assert "ATM direita" in txt and "ATM esquerda" in txt and "Diferença D − E" in txt and "superior +0.5 mm" in txt


def test_cisto_do_seio():
    n, p = 80, 0.5
    P = _grade(n, p)
    data = np.full((n, n, n), OSSO, np.float32)
    dentro = np.all((P > 4) & (P < 36), axis=-1)
    data[dentro] = MOLE                                       # mucosa
    ar = np.all((P > 5) & (P < 35), axis=-1)
    data[ar] = AR                                             # ar do seio
    centro = np.array([20.0, 20.0, 9.0])
    cisto = np.linalg.norm(P - centro, axis=-1) <= 5.0
    data[cisto & dentro] = MOLE                               # cúpula no assoalho
    ijk = centro / p                                          # (i, j, k)
    out = DM.cisto_do_seio(data, (p, p, p), ijk)
    vol_esperado = (cisto & dentro).sum() * p ** 3 / 1000
    assert out["volume_ml"] == pytest.approx(vol_esperado, rel=0.3)
    assert out["diametros_mm"][0] == pytest.approx(10.0, abs=1.6)
    with pytest.raises(ValueError):
        DM.cisto_do_seio(data, (p, p, p), np.array([20.0, 20.0, 20.0]) / p)   # no ar
    with pytest.raises(ValueError):
        DM.cisto_do_seio(data, (p, p, p), np.array([1.0, 1.0, 1.0]) / p)      # no osso


def test_ceph_lateral_orientacao():
    n = 40
    data = np.full((n, n, n), AR, np.float32)                 # data[k, j, i]: z, y, x
    data[30:34, 2:6, 15:25] = OSSO                             # superior (k alto) e anterior (j baixo: −y)
    vol = _Vol(data, 0.5)
    out = DP.ceph_lateral(vol)
    img = out["img"]
    assert out["eixo"] == "i" and img.shape == (n, n)
    yy, xx = np.unravel_index(np.argmax(img), img.shape)
    assert yy < n // 2 and xx > n // 2                         # em cima e à direita (face para a direita)
    # voxel anisotrópico: pixel quadrado
    vol2 = _Vol(data, 0.5)
    vol2.matrix = lambda: np.diag([0.5, 0.5, 1.0])
    out2 = DP.ceph_lateral(vol2)
    assert out2["img"].shape == (2 * n - 1, n) or out2["img"].shape == (2 * n, n)
    assert out2["espacamento"] == (0.5, 0.5)


def test_exposicao_claro_onde_atenua():
    s = np.array([[0.0, 10.0, 100.0]])
    g = DP._exposicao(s)
    assert g[0, 0] < g[0, 1] < g[0, 2]


def test_gui_atm_cisto_panoramica_e_ceph(env, sample_dir, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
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
    assert tab.panoramica_sintetica() is None                 # sem arcada: avisa
    assert tab.create_arch(a, np.array(pts)) is True
    antes = len(repo.series_for_study(a.study_uid))
    s_pan = tab.panoramica_sintetica()
    assert s_pan and len(repo.series_for_study(a.study_uid)) == antes + 1
    assert any(v.series_uid == s_pan for v in tab._shown())    # abriu num quadro livre
    assert a._arcada is not None                               # sem estragar a arcada
    s_ceph = tab.ceph_lateral()
    assert s_ceph and any(v.series_uid == s_ceph for v in tab._shown())
    # ATM e cisto: o despacho do clique e o texto (cálculo trocado por um conhecido)
    falso = {"espacos": {"anterior": 2.0, "superior": 3.0, "posterior": 2.5}, "largura_ap_mm": 9.0,
             "segmentos": {"superior": ([0, 0, 0], [0, 0, 3])}, "limiar": 1.0}
    monkeypatch.setattr(DM, "medir_atm", lambda *a_, **k_: falso)
    tab.escolher_regiao("atm_medir")
    assert tab.regiao_clicada(a, pts[2]) is True
    assert "ATM" in tab.ultimo_relatorio_odonto and "superior 3.0 mm" in tab.ultimo_relatorio_odonto
    tab.limpar_atm()
    m = np.zeros((4, 4, 4), bool)
    m[1:3, 1:3, 1:3] = True
    monkeypatch.setattr(DM, "cisto_do_seio", lambda *a_, **k_: {"mascara": m, "offset": (0, 0, 0), "volume_ml": 0.5,
                                                                 "diametros_mm": [10.0, 8.0, 6.0], "vazou": False})
    tab.escolher_regiao("cisto")
    assert tab.regiao_clicada(a, pts[2]) is True
    assert "10 × 8 × 6 mm" in tab.ultimo_relatorio_odonto
    w.close()
