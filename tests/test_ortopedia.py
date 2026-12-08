"""Medidas ortopédicas por pontos guiados (0.100.178)."""
import math

import pytest

from ipe.imaging import measure as M
from ipe.imaging import ortopedia as OR

SP = (1.0, 1.0)


def test_tttg_projeta_na_linha_condilar():
    r = OR.calcular("tttg", [(50, 200), (150, 200), (100, 150), (118, 170)], SP)
    assert r["tttg_mm"] == pytest.approx(18.0)
    # linha condilar inclinada 30°: só a componente paralela conta
    c = math.cos(math.radians(30)); s = math.sin(math.radians(30))
    r = OR.calcular("tttg", [(0, 0), (100 * c, 100 * s), (10, 10), (10 + 20 * c - 5 * s, 10 + 20 * s + 5 * c)], SP)
    assert r["tttg_mm"] == pytest.approx(20.0, abs=1e-6)
    # pixel não quadrado entra antes da conta
    r = OR.calcular("tttg", [(0, 0), (100, 0), (10, 0), (30, 0)], (0.5, 0.8))
    assert r["tttg_mm"] == pytest.approx(16.0)


def test_membro_varo_e_valgo():
    base = [(80, 400), (160, 400), (80, 410), (160, 410)]          # côndilos e platô (lateral = +x)
    r = OR.calcular("membro", [(100, 0), (120, 400), (100, 800)] + base, SP)
    assert r["hka_tipo"] == "varo" and r["hka"] == pytest.approx(5.72, abs=0.05)
    assert r["mad_mm"] == pytest.approx(20.0) and r["mad_lado"] == "medial"
    assert r["membro_mm"] == pytest.approx(800.0)
    r = OR.calcular("membro", [(100, 0), (80, 400), (100, 800)] + base, SP)
    assert r["hka_tipo"] == "valgo" and r["mad_lado"] == "lateral"
    r = OR.calcular("membro", [(100, 0), (100, 400), (100, 800)] + base, SP)
    assert r["hka_tipo"] == "neutro" and r["mldfa"] == pytest.approx(90.0) and r["mmpta"] == pytest.approx(90.0)


def test_hto_leva_a_carga_ao_ponto_de_fujisawa():
    pts = [(100, 0), (100, 800), (80, 410), (160, 410), (150, 450), (85, 440)]
    r = OR.calcular("hto", pts, SP)
    assert r["carga_pct"] == pytest.approx(25.0)
    assert 5 < r["correcao"] < 15 and r["cunha_mm"] > 0
    # o tornozelo novo fica na reta quadril → 62,5% do platô
    a2 = r["tornozelo_novo"]
    w = (80 + 0.625 * 80, 410)
    assert abs((w[0] - 100) * (a2[1] - 0) - (w[1] - 0) * (a2[0] - 100)) < 1e-6 * 800 * 800
    # rodar o tornozelo pela correção leva a carga ao alvo
    dx, dy = 100 - 150, 800 - 450
    erros = []
    for sinal in (1, -1):
        ang = sinal * math.radians(r["correcao"])
        novo = (150 + dx * math.cos(ang) - dy * math.sin(ang), 450 + dx * math.sin(ang) + dy * math.cos(ang))
        erros.append(math.hypot(novo[0] - a2[0], novo[1] - a2[1]))
    assert min(erros) < 1e-6


def test_arco_do_pe_e_equilibrio_sagital():
    r = OR.calcular("arco_pe", [(0, 100), (40, 80), (80, 60), (200, 100)], SP)
    assert r["costa_bartani"] == pytest.approx(135.0, abs=0.1) and r["altura_mm"] == pytest.approx(40.0)
    assert "pé plano" in OR.rotulos("arco_pe", [(0, 100), (40, 80), (80, 60), (200, 100)], SP)[0]
    r = OR.calcular("balanco", [(130, 0), (100, 480), (140, 500), (150, 560)], SP)
    assert r["pi"] == pytest.approx(r["pt"] + r["ss"], abs=0.01)
    assert r["sva_mm"] == pytest.approx(30.0)
    # paciente virado para a esquerda: o SVA continua positivo para a frente
    r2 = OR.calcular("balanco", [(70, 0), (100, 480), (60, 500), (50, 560)], SP)
    assert r2["sva_mm"] == pytest.approx(30.0) and r2["pi"] == pytest.approx(r["pi"])


def test_rotulo_guia_o_proximo_ponto_e_clique_acerta():
    a = M.Annotation("hto", ("x", 0), [(100, 0)])
    assert "centro do tornozelo" in M.labels(a, None, SP)[0] and "(2/6)" in M.labels(a, None, SP)[0]
    a = M.Annotation("tttg", ("x", 0), [(50, 200), (150, 200), (100, 150), (118, 170)])
    assert M.labels(a, None, SP)[0].startswith("TT-TG 18.0 mm")
    assert M.hit(a, (100, 201), 2) and not M.hit(a, (10, 10), 2)
