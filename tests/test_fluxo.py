"""0.100.183: fluxo por contraste de fase — ideia do Inobitec ("Evaluation of Blood Flow Parameters")."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from pydicom.uid import generate_uid

from dicom_sintetico import gravar_serie
from ipe.core.config import Settings
from ipe.imaging import fluxo as FX
from ipe.importer.scanner import Importer

N, PX, VENC, RR = 64, 1.5, 250.0, 1000.0


def _velocidades(nf=20):
    yy, xx = np.mgrid[0:N, 0:N]
    r = np.hypot(yy - 32, xx - 32)
    vaso = r < 8
    perfil = np.clip(1 - (r / 8) ** 2, 0, None) * 2          # parabólico: média no círculo = 1
    t = np.arange(nf) * RR / nf
    onda = np.where(t < 350, 100 * np.sin(np.pi * t / 350), -10 * np.sin(np.pi * (t - 350) / 650))
    return [perfil * v for v in onda], vaso, t, onda


def test_analise_de_vazao():
    vel, vaso, t, onda = _velocidades()
    r = FX.analisar(vel, vaso, (PX, PX), t, RR, venc=VENC)
    area = vaso.sum() * PX * PX / 100
    assert r.area_cm2 == pytest.approx(area)
    assert np.allclose(r.v_media, onda * (vel[5][vaso].mean() / onda[5]), atol=1e-6)
    # anterógrado ≈ ∫ 100·sen × área (média na ROI discreta ≈ 1)
    k = vel[5][vaso].mean() / onda[5]
    esperado = 100 * k * area * 2 * 0.350 / np.pi
    assert r.anterogrado_ml == pytest.approx(esperado, rel=0.06)
    assert 0 < r.fracao_regurgitante < 0.2 and r.debito_l_min > 0
    # vaso no sentido contrário: os volumes não trocam de nome
    r2 = FX.analisar([-v for v in vel], vaso, (PX, PX), t, RR)
    assert r2.anterogrado_ml == pytest.approx(r.anterogrado_ml)
    with pytest.raises(FX.FluxoErro):
        FX.analisar(vel[:1], vaso, (PX, PX), t[:1])


def test_venc_e_conversao():
    import pydicom
    ds = pydicom.Dataset()
    ds.add_new((0x0051, 0x1014), "LO", "v150in")
    assert FX.venc_do_cabecalho(ds) == 150
    ds2 = pydicom.Dataset()
    ds2.BitsStored, ds2.PixelRepresentation, ds2.RescaleSlope, ds2.RescaleIntercept = 12, 0, 2, -4096
    lo, hi = FX.faixa_do_pixel(ds2)
    assert (lo, hi) == (-4096, 4094)
    assert FX.velocidade_da_imagem(np.array([hi]), 150, (lo, hi), False)[0] == pytest.approx(150)
    ds3 = pydicom.Dataset()
    ds3.Manufacturer = "Philips Medical Systems"
    assert FX.ja_em_velocidade(ds3)


def test_janela_do_fluxo(env, tmp_path):
    from test_pedidos_29_10 import _sem_protocolos
    from ipe.imaging.measure import Annotation
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer.fluxo_dialog import FluxoDialog
    paths, db, repo = env
    vel, vaso, t, onda = _velocidades()
    study = generate_uid()
    fatias, extra = [], []
    for k, v in enumerate(vel):
        fatias.append(np.full((N, N), 800, np.int32))                         # magnitude
        extra.append({"ImageType": ["ORIGINAL", "PRIMARY", "M", "ND"], "TriggerTime": float(t[k])})
        bruto = np.round(v / VENC * 2048 + 2048).astype(np.int32)              # 0..4095, centro 2048
        fatias.append(bruto)
        extra.append({"ImageType": ["ORIGINAL", "PRIMARY", "P", "ND"], "TriggerTime": float(t[k])})

    def priv(ds, k):
        ds.add_new((0x0051, 0x1014), "LO", "v250through")
        ds.BitsStored, ds.HighBit, ds.NominalInterval = 12, 11, RR
    gravar_serie(tmp_path / "pc", fatias, study=study, modality="MR", descricao="FLOW AORTA VENC150", numero=9,
                 posicoes=[(0.0, 0.0, 0.0)] * len(fatias), pixel=(PX, PX), study_desc="RM CARDIACA",
                 accession="FLUXO1", por_fatia=extra, extra=priv)
    Importer(db, paths.storage).import_paths([tmp_path / "pc"])
    app = QApplication.instance() or QApplication([])
    w = MainWindow(paths, _sem_protocolos(Settings(paths.settings_file)))
    w.resize(1300, 800)
    w.show()
    w.handle_external({"accession": "FLUXO1"})
    tab = w.tabs.currentWidget()
    tab.set_layout(1, 1)
    app.processEvents()
    vp = tab.viewports[0]
    tab.active = vp
    roi = Annotation("ellipse", vp.frame_key(), [(24.0, 24.0), (40.0, 40.0)], study_uid=vp.study_uid,
                     series_uid=vp.series_uid)
    vp.annotations.append(roi)
    vp.selected = roi
    dlg = FluxoDialog(tab)
    assert dlg.calcular()
    assert dlg.venc.value() == 250 and len(dlg.res.tempos_ms) == 20
    assert np.max(np.abs(dlg.res.v_pico)) == pytest.approx(200, rel=0.05), "pico parabólico = 2× a média"
    assert dlg.res.anterogrado_ml > 0 and "Débito" in dlg.resumo()
    dlg.close()
    w.close()
