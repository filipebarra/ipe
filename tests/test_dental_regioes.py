"""Via aérea, seio, altura óssea, ATM e risco do implante (0.100.170): cálculo puro, volumes sintéticos."""
import numpy as np
import pytest

from ipe.imaging import dental_regioes as R
from ipe.imaging.dental_canal import Implante
from ipe.imaging.estruturas import Grade


def _grade(shape, passo=1.0):
    return Grade(shape, np.zeros(3), np.diag([passo, passo, passo]))


def _tubo_com_estreitamento():
    n = 70
    z, y, x = np.mgrid[:n, :n, :n].astype(float)
    data = np.full((n, n, n), 1000.0, np.float32)
    raio = np.where((z > 30) & (z < 40), 3.0, 7.0)
    data[((x - 35) ** 2 + (y - 35) ** 2) < raio ** 2] = 0.0
    return data


def test_via_aerea_volume_e_area_minima():
    d = _tubo_com_estreitamento()
    seg = R.segmentar_cavidade(d, (1, 1, 1), (35, 35, 20), (25, 25, 33), 0.0)
    assert not seg["vazou"]
    res = R.resumo_via_aerea(seg["mascara"], (1, 1, 1), seg["offset"], margem_mm=3)
    assert 20 < res["area_min_mm2"] < 40            # pi * 3^2 ~ 28
    assert 31 <= res["k_min"] <= 39
    assert 100 > res["volume_ml"] * 1000 / 1000 > 1   # mL: cerca de 70 * 154 mm3
    estreita = R.faixa_estreita_mascara(seg["mascara"], res["estreita"])
    assert estreita.sum() < seg["mascara"].sum()


def test_cavidade_fora_do_ar_e_erro():
    d = _tubo_com_estreitamento()
    with pytest.raises(ValueError):
        R.segmentar_cavidade(d, (1, 1, 1), (5, 5, 20))


def test_vazamento_e_detectado():
    d = np.full((60, 60, 60), 1000.0, np.float32)
    d[:, 25:35, 25:35] = 0.0
    d[30, :, 25:35] = 0.0                 # um corredor que sai pelos lados da caixa
    seg = R.segmentar_cavidade(d, (1, 1, 1), (30, 30, 30), (10, 10, 10))
    assert seg["vazou"]


def test_seio_com_velamento():
    n = 80
    z, y, x = np.mgrid[:n, :n, :n].astype(float)
    r = np.sqrt((x - 40) ** 2 + (y - 40) ** 2 + (z - 40) ** 2)
    d = np.full((n, n, n), 1000.0, np.float32)
    d[r < 20] = 0.0
    d[(r < 20) & (z < 28)] = 1000.0        # mucosa espessada no assoalho (12 mm)
    d[(r >= 20) & (r < 23)] = 2500.0       # parede óssea
    out = R.analisar_seio(d, (1, 1, 1), (40, 40, 45))
    assert out["volume_mucosa_ml"] > 0.5
    assert out["volume_ar_ml"] > 4
    assert 5 < out["velamento_pct"] < 60
    assert out["espessamento_max_mm"] >= 4


def test_seio_sem_velamento_tem_mucosa_quase_nula():
    n = 80
    z, y, x = np.mgrid[:n, :n, :n].astype(float)
    r = np.sqrt((x - 40) ** 2 + (y - 40) ** 2 + (z - 40) ** 2)
    d = np.full((n, n, n), 1000.0, np.float32)
    d[r < 20] = 0.0
    d[(r >= 20) & (r < 23)] = 2500.0
    out = R.analisar_seio(d, (1, 1, 1), (40, 40, 40))
    assert out["velamento_pct"] < 5


def test_altura_ossea_residual():
    n = 60
    d = np.zeros((n, n, n), np.float32)            # ar
    d[:, :, :] = 0.0
    d[10:20, :, :] = 2000.0                        # osso de z=10 a 19
    d[20:40, :, :] = 0.0                           # seio
    d[40:, :, :] = 1000.0
    g = _grade(d.shape)
    out = R.altura_ossea_residual(d, g, (30, 30, 10.0), t_ar=500.0)
    assert out["altura_mm"] == pytest.approx(10.0, abs=0.6)
    with pytest.raises(ValueError):
        R.altura_ossea_residual(d, g, (30, 30, 25.0), t_ar=500.0)    # clique já no seio


def test_plano_da_atm_perpendicular_a_linha():
    pl = R.plano_da_atm((0, 0, 0), (20, 10, 0))
    assert abs(float(pl["h"] @ pl["normal"])) < 1e-9
    assert pl["v"].tolist() == [0, 0, 1]
    with pytest.raises(ValueError):
        R.plano_da_atm((0, 0, 0), (0.2, 0.2, 0))


def test_risco_do_implante():
    imp = Implante((0, 0, 0), (0, 0, -1), diametro=4.0, comprimento=10.0)
    assert R.distancia_ao_risco(imp, [(0, 6, -5)], 1.5) == pytest.approx(6 - 2 - 1.5, abs=0.05)
    assert R.distancia_ao_risco(imp, [(0, 1, -5)], 1.5) < 0
    assert R.distancia_ao_risco(imp, [], 1.0) == float("inf")


def test_aviso_cbct():
    assert R.parece_cbct((0.3, 0.3, 0.3), (120, 120, 90))
    assert not R.parece_cbct((1.25, 0.9, 0.9), (400, 350, 500))
    assert R.parece_cbct((1, 1, 1), (400, 400, 400), "CBCT maxila")
