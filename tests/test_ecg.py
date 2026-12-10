"""0.100.183: ECG em DICOM (Waveform) — ideia do Inobitec ("ECG Viewer")."""
import numpy as np
import pydicom
import pytest
from PySide6.QtWidgets import QApplication
from pydicom.uid import generate_uid

from dicom_sintetico import gravar_ecg
from ipe.core.config import Settings
from ipe.imaging import ecg as E
from ipe.importer.scanner import Importer


def test_ler_e_frequencia(tmp_path):
    gravar_ecg(tmp_path, study=generate_uid(), fc=72)
    e = E.ler(pydicom.dcmread(tmp_path / "ecg.dcm"))
    assert [c.nome for c in e.canais] == list(E.ORDEM_12)
    assert e.canal("II").mv.max() == pytest.approx(1.0, abs=0.05), "µV viram mV"
    fc, rr = E.frequencia(e)
    assert fc == pytest.approx(72, abs=1.5) and rr == pytest.approx(833, abs=20)
    img = E.renderizar(e, 25, 10, False)
    assert img.dtype == np.uint8 and img.shape[2] == 3
    # 4 colunas de 2,5 s a 25 mm/s + margens: ~270 mm de largura
    assert img.shape[1] == pytest.approx((10 + 4 * 2.5 * 25 + 10) * E.PX_POR_MM, abs=E.PX_POR_MM)
    assert (img < 60).all(-1).sum() > 1000, "tem traçado escuro sobre o papel"


def test_ecg_abre_no_visualizador(env, tmp_path):
    from test_pedidos_29_10 import _sem_protocolos
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer.ecg_dialog import EcgDialog
    paths, db, repo = env
    study = generate_uid()
    gravar_ecg(tmp_path / "e", study=study, accession="ECG77")
    Importer(db, paths.storage).import_paths([tmp_path / "e"])
    assert any(s.modality == "ECG" for s in repo.series_for_study(study)), "o ECG entra no banco"
    app = QApplication.instance() or QApplication([])
    w = MainWindow(paths, _sem_protocolos(Settings(paths.settings_file)))
    w.resize(1300, 800)
    w.show()
    w.handle_external({"accession": "ECG77"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    vp = next(v for v in tab.viewports if v.frames)
    assert vp._img is not None and vp._img.is_color
    assert vp._img.pixel_spacing == (1 / E.PX_POR_MM, 1 / E.PX_POR_MM), "pixel em mm: a régua mede no papel"
    tab.active = vp
    dlg = EcgDialog(tab)
    assert "FC 7" in dlg.info.text()
    largura = vp._img.pixels.shape[1]
    dlg.vel.setCurrentIndex(dlg.vel.findData(50.0))
    dlg.aplicar()
    assert vp._img.pixels.shape[1] > 1.8 * largura, "a 50 mm/s o papel dobra"
    E.PARAMETROS.update(velocidade=25.0, ganho=10.0, filtro=True)
    dlg.close()
    w.close()
