"""0.100.183: perfusão de crânio (CBF, CBV, MTT, Tmax, TTP) — ideia do Inobitec."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from pydicom.uid import generate_uid

from dicom_sintetico import gravar_serie
from ipe.core.config import Settings
from ipe.imaging import perfusao as P
from ipe.importer.scanner import Importer

DT, T = 1.5, 40


def _gv(t, t0=8.0, a=3.0, b=1.5):
    x = np.clip(t - t0, 0, None)
    return x ** a * np.exp(-x / b)


def _fantoma(ny=40, nx=40, nz=3, ruido=1.0):
    t = np.arange(T) * DT
    aif = _gv(t)
    aif = aif / aif.max() * 300

    def tecido(cbf, mtt, atraso=0.0):
        R = np.exp(-t / mtt)
        a = np.interp(t - atraso, t, aif, left=0)
        return cbf * np.convolve(a, R)[:T] * DT
    s = np.full((T, nz, ny, nx), 35.0)
    s[..., : nx // 2] += tecido(0.010, 4.0)[:, None, None, None]
    s[..., nx // 2:] += tecido(0.004, 6.0, 1.5)[:, None, None, None]
    s[:, :, 5, 5] = 35 + aif[:, None]
    s[:, :, 5, 6] = 35 + aif[:, None]
    s[:, :, ny - 5, nx - 5] = 35 + np.interp(t - 4, t, aif, left=0)[:, None] * 0.9
    s += np.random.default_rng(0).normal(0, ruido, s.shape)
    return s, t


def test_mapas_do_fantoma():
    s, t = _fantoma()
    r = P.calcular(s, t, "CT", suavizar=False)
    cin = np.nanmedian(r.mapas["cbf"][:, 10:30, 2:18])
    bra = np.nanmedian(r.mapas["cbf"][:, 10:30, 22:38])
    assert 2.0 < cin / bra < 2.9, "substância cinzenta com ~2,5× o fluxo da branca"
    assert 30 < cin < 50 and 12 < bra < 22, (cin, bra)          # mL/100 g/min (verdade ≈ 42 e 17)
    cbv = np.nanmedian(r.mapas["cbv"][:, 10:30, 2:18])
    assert 3.0 < cbv < 3.8                                       # verdade discreta ≈ 3,4 mL/100 g
    assert np.nanmedian(r.mapas["tmax"][:, 10:30, 22:38]) > np.nanmedian(r.mapas["tmax"][:, 10:30, 2:18])
    assert (1, 5, 5) in r.aif_voxels or (0, 5, 5) in r.aif_voxels
    fixo = P.calcular(s, t, "CT", suavizar=False, limiar_svd=0.2)
    assert np.nanmedian(fixo.mapas["cbf"][:, 10:30, 2:18]) < cin, "limiar fixo alto subestima o fluxo"


def test_rm_dsc_e_erros():
    s, t = _fantoma()
    # RM: sinal cai com o contraste (S = S0·exp(-TE·k·C))
    rm = 800 * np.exp(-0.030 * 0.02 * (s - 35))
    r = P.calcular(rm, t, "MR", te_ms=30)
    assert r.relativo and np.nanmedian(r.mapas["cbf"][:, 10:30, 2:18]) > np.nanmedian(r.mapas["cbf"][:, 10:30, 22:38])
    with pytest.raises(P.PerfusaoErro):
        P.calcular(s[:5], t[:5], "CT")
    with pytest.raises(P.PerfusaoErro):
        P.calcular(s, t[::-1], "CT")


def test_janela_salva_os_mapas(env, tmp_path):
    from test_pedidos_29_10 import _sem_protocolos
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer.perfusao_dialog import PerfusaoDialog
    paths, db, repo = env
    s, t = _fantoma(ny=32, nx=32, nz=3)
    study = generate_uid()
    fatias, pos, extra = [], [], []
    for k in range(T):
        for z in range(3):
            fatias.append(np.round(s[k, z]).astype(np.int16))
            pos.append((-16.0, -16.0, 10.0 * z))
            seg = 36000 + k * DT
            hh, mm, ss = int(seg // 3600), int(seg % 3600 // 60), seg % 60
            extra.append({"AcquisitionTime": f"{hh:02d}{mm:02d}{ss:09.6f}"})
    gravar_serie(tmp_path / "pf", fatias, study=study, modality="CT", descricao="PERFUSAO CEREBRAL", numero=5,
                 posicoes=pos, pixel=(1.0, 1.0), study_desc="TC PERFUSAO CRANIO", accession="PERF1", por_fatia=extra)
    Importer(db, paths.storage).import_paths([tmp_path / "pf"])
    app = QApplication.instance() or QApplication([])
    w = MainWindow(paths, _sem_protocolos(Settings(paths.settings_file)))
    w.resize(1300, 800)
    w.show()
    w.handle_external({"accession": "PERF1"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    dlg = PerfusaoDialog(tab)
    assert dlg.cands and dlg.cands[0][2] == T and dlg.cands[0][3] == 3
    assert dlg.calcular()
    assert dlg.res.chegada in (5, 6)
    uids = dlg.salvar_e_mostrar()
    assert len(uids) == 5
    descs = [s.description for s in repo.series_for_study(study) if s.series_number == P.SERIE_PERFUSAO]
    assert any(d.startswith("Perfusão CBF") for d in descs) and len(descs) == 5
    assert tab.viewports[0].state.cmap == "cardiac"
    dlg.close()
    w.close()
