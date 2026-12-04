"""Odontologia, etapa 4 do pacote (0.100.175): redução de artefato metálico (NMAR no volume reconstruído) e
sobreposição do escaneamento intraoral (STL)."""
import struct

import numpy as np
import pytest

from ipe.imaging import dental_intraoral as DI
from ipe.imaging import dental_mar as M


def _fantoma(n=160):
    yy, xx = np.mgrid[0:n, 0:n] - n / 2
    img = np.where(xx ** 2 + yy ** 2 < 60 ** 2, 1000.0, 0.0).astype(np.float32)
    img[(xx - 20) ** 2 + yy ** 2 < 15 ** 2] = 1800
    for cx in (-25, 25):
        img[(xx - cx) ** 2 + (yy + 10) ** 2 < 4 ** 2] = 6000
    return img, xx, yy


def test_fbp_reconstroi_a_propria_projecao():
    img, *_ = _fantoma()
    geo = M._geometria(img.shape)
    rec = M.retroprojetar_filtrado(M.projetar(img, geo), geo, img.shape)
    dentro = (img > 0) & (img < 5000)
    assert np.abs(rec - img)[dentro].mean() < 0.05 * 1000


def test_nmar_tira_parte_das_listras():
    img, xx, yy = _fantoma()
    geo = M._geometria(img.shape)
    S = M.projetar(img, geo)
    limpa = M.retroprojetar_filtrado(S, geo, img.shape)
    traco = M.projetar((img > 5000).astype(np.float32), geo)
    art = M.retroprojetar_filtrado(S - 300 * traco ** 2, geo, img.shape)      # endurecimento do feixe no metal
    t_metal = 2500.0                                                          # acima do osso (1800), abaixo do metal
    cor = M.mar_fatia(art, t_metal, 0.0, 300.0, 1400.0, geo)
    longe = (img > 0) & (img < 5000)
    for cx in (-25, 25):
        longe &= (xx - cx) ** 2 + (yy + 10) ** 2 > 8 ** 2
    antes = np.percentile(np.abs(art - limpa)[longe], 99)
    depois = np.percentile(np.abs(cor - limpa)[longe], 99)
    assert depois < 0.85 * antes, (antes, depois)
    assert np.allclose(cor[art > t_metal], art[art > t_metal])                 # o metal volta como estava
    # corte sem metal: não muda
    assert np.array_equal(M.mar_fatia(limpa, 1e9, 0.0, 300.0, 1400.0, geo), limpa.astype(np.float32))


def test_mar_volume_so_mexe_nos_cortes_com_metal():
    img, *_ = _fantoma(96)
    vol = np.stack([img * 0 + np.where(img > 0, 1000, 0), img, img * 0 + np.where(img > 0, 1000, 0)]).astype(np.float32)
    vol = np.concatenate([vol] * 4)
    out = M.mar_volume(vol)
    assert out["cortes"] == 4 and np.array_equal(out["data"][0], vol[0])
    with pytest.raises(ValueError):
        M.mar_volume(np.where(vol > 5000, 1000, vol))


def _stl_binario(caminho, tri):
    with open(caminho, "wb") as f:
        f.write(b"\0" * 80 + struct.pack("<I", len(tri)))
        for t in tri:
            f.write(struct.pack("<3f", 0, 0, 0) + struct.pack("<9f", *np.asarray(t, float).ravel()) + b"\0\0")


def _caixa(c, lado):
    v = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float) * lado + c
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4),
         (1, 5, 7), (1, 7, 3)]
    return v, np.array(f)


def test_ler_stl_binario_e_ascii(tmp_path):
    v, f = _caixa(np.zeros(3), 2.0)
    _stl_binario(tmp_path / "b.stl", v[f])
    vb, fb = DI.ler_stl(tmp_path / "b.stl")
    assert len(vb) == 8 and fb.shape == (12, 3)
    linhas = ["solid x"] + [ln for t in v[f] for ln in (["facet normal 0 0 0", "outer loop"]
                                                      + [f"vertex {a} {b} {c}" for a, b, c in t] + ["endloop", "endfacet"])]
    (tmp_path / "a.stl").write_text("\n".join(linhas + ["endsolid x"]))
    va, fa = DI.ler_stl(tmp_path / "a.stl")
    assert len(va) == 8 and fa.shape == (12, 3)
    (tmp_path / "ruim.stl").write_text("nada")
    with pytest.raises(ValueError):
        DI.ler_stl(tmp_path / "ruim.stl")


def _arcada_de_dentes(seed=0):
    """Pontos de superfície de "dentes": caixinhas em ferradura (não simétrica, para o ICP ter uma só resposta)."""
    pts = []
    for k, t in enumerate(np.linspace(-35, 35, 12)):
        c = np.array([t, -15 + 0.03 * t ** 2, 0.0])
        lado = 6.0 + 0.4 * k
        v, f = _caixa(c, lado)
        pts.append(DI.amostrar_malha(v, f, n=500, seed=seed + k))
    return np.concatenate(pts)


def test_registro_recupera_o_movimento():
    alvo = _arcada_de_dentes()
    ang = np.radians(25)
    R = np.array([[np.cos(ang), -np.sin(ang), 0], [np.sin(ang), np.cos(ang), 0], [0, 0, 1]])
    t = np.array([40.0, -12.0, 7.0])
    scan = (alvo[::2] - t) @ R                   # o scanner vê os mesmos dentes noutra posição
    reg = DI.registrar(scan, alvo)
    assert reg["rms_mm"] < 0.3 and reg["fracao_05mm"] > 0.9, reg
    volta = DI.transformar(scan, reg["R"], reg["t"])
    assert np.abs(volta - alvo[::2]).max() < 0.5


def test_mascara_da_malha_no_lugar():
    v, f = _caixa(np.array([10.0, 20.0, 30.0]), 4.0)
    m = DI.mascara_da_malha(v, f, passo=0.3)
    assert m.contem([10.0, 22.0, 32.0]) and m.contem([14.0, 22.0, 32.0]) and not m.contem([12.0, 22.0, 32.0])


def test_gui_mar_e_escaneamento(env, sample_dir, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication, QMessageBox
    from ipe.core.config import Settings
    from ipe.importer.scanner import Importer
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
    # MAR: o exame de teste não tem metal → avisa; com um "metal" conhecido, grava a série nova
    assert tab.reduzir_artefato_metalico() is None
    monkeypatch.setattr(M, "mar_volume", lambda data, progresso=None: {"data": np.asarray(data, np.float32) + 1,
                                                                       "cortes": 2, "limiar": 1.0})
    antes = len(repo.series_for_study(a.study_uid))
    s_uid = tab.reduzir_artefato_metalico()
    assert s_uid and len(repo.series_for_study(a.study_uid)) == antes + 1
    assert any(s.description.startswith("MAR do Ipê") for s in repo.series_for_study(a.study_uid))
    assert any(v.series_uid == s_uid for v in tab._shown())
    # escaneamento: STL lido, encaixado (registro trocado por um conhecido) e sobreposto como objeto do exame
    v, f = _caixa(np.zeros(3), 5.0)
    _stl_binario(tmp_path / "scan.stl", v[f])
    monkeypatch.setattr(DI, "pontos_dos_dentes", lambda vol, arco=None: np.zeros((10, 3)))
    monkeypatch.setattr(DI, "registrar", lambda s, d: {"R": np.eye(3), "t": np.array([1.0, 2.0, 3.0]), "rms_mm": 0.2,
                                                       "fracao_05mm": 0.9, "partida": "identidade"})
    tab._activate(a)
    reg = tab.abrir_escaneamento_intraoral(str(tmp_path / "scan.stl"))
    assert reg is not None and "0.20 mm" in tab.ultimo_relatorio_odonto
    objs = [o for o in tab.overlay_objects if o.key.startswith("odonto:intraoral:")]
    assert len(objs) == 1 and objs[0].volumes[0].contem([1.0, 2.0 + 2.5, 3.0 + 2.5])
    uid = objs[0].key.split(":", 2)[2]
    assert repo.get_app_setting(f"intraoral.{uid}", {})["t"] == [1.0, 2.0, 3.0]
    partes = tab.malhas_intraorais(uid)
    assert partes and np.allclose(partes[0].verts.min(0), [1.0, 2.0, 3.0])
    w.close()
