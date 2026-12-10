"""0.100.183: emenda de estações (volumes) e de radiografias em partes — ideia do Inobitec."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from pydicom.uid import generate_uid

from dicom_sintetico import gravar_serie
from ipe.core.config import Settings
from ipe.imaging import emenda as E
from ipe.imaging.volume import Volume
from ipe.importer.scanner import Importer


def _vol(full, j0, j1, ganho=1.0):
    d = (full[:, j0:j1] * ganho).astype(np.int16)
    return Volume(data=d, origin=np.array([0.0, 0.0, -float(j0)]), row_dir=np.array([0, 1.0, 0]),
                  col_dir=np.array([0, 0, -1.0]), slice_vec=np.array([1.0, 0, 0]), dx=1.0, dy=1.0, window=None,
                  source_path="x")


def _cheio():
    z, y, x = np.mgrid[0:8, 0:260, 0:90]
    return (1000 + 300 * np.sin(y / 17.0) + 200 * np.cos(x / 11.0) + 30 * z).astype(np.int16)


def test_volumes_emendados_pela_posicao_e_ganho():
    full = _cheio()
    a, b, c = _vol(full, 0, 110), _vol(full, 90, 200, 1.4), _vol(full, 180, 260, 0.7)
    v, info = E.emendar_volumes([c, a, b])
    assert v.shape == full.shape
    assert info["ordem"] == [0, 2, 1] or info["ordem"] == [1, 2, 0]
    k = float(np.median(full)) / float(np.median(v.data))
    assert np.abs(v.data * k - full).mean() / full.mean() < 0.01, "sem degrau nas emendas"
    with pytest.raises(E.EmendaErro):
        E.emendar_volumes([a])
    torto = Volume(data=a.data, origin=a.origin, row_dir=np.array([1.0, 0, 0]), col_dir=np.array([0, 1.0, 0]),
                   slice_vec=np.array([0, 0, 1.0]), dx=1, dy=1, window=None, source_path="x")
    with pytest.raises(E.EmendaErro, match="mesmo plano"):
        E.emendar_volumes([a, torto])


def _rx():
    rng = np.random.default_rng(3)
    y = np.arange(1500)[:, None]
    x = np.arange(600)[None, :]
    return (rng.normal(0, 25, (1500, 600)) + 400 * np.sin(y / 23) + 300 * np.cos(x / 9) + 2000).astype(np.float32)


def test_radiografias_achar_e_montar():
    img = _rx()
    p1, p2, p3 = img[0:650, 20:600], img[520:1100, 0:580] * 1.25, img[1000:1500, 10:590]
    j1, j2 = E.achar_juncao(p1, p2), E.achar_juncao(p2, p3)
    assert j1[:2] == (520, -20) and j2[:2] == (480, 10)
    out = E.montar_imagens([p1, p2, p3], [E.Juncao(*j1), E.Juncao(*j2)])
    assert out.shape == (1500, 600)
    ref = img[:, 0:600]
    assert np.abs(out[50:1450, 30:570] - ref[50:1450, 30:570]).mean() / ref.mean() < 0.02
    iguais = E.igualar_pixel([p1, p1[::2, ::2]], [(0.2, 0.2), (0.4, 0.4)])
    assert abs(iguais[1].shape[0] - p1.shape[0]) <= 2


@pytest.fixture()
def aba(env, tmp_path):
    from test_pedidos_29_10 import _sem_protocolos
    from ipe.ui.main_window import MainWindow
    paths, db, repo = env
    study = generate_uid()
    full = _cheio().astype(np.int32)
    forr = generate_uid()
    # estações sagitais: cortes em x, imagem (y, -z)
    for n, (j0, j1) in enumerate(((0, 110), (90, 200), (180, 260)), 1):
        fatias = [full[k, j0:j1] for k in range(full.shape[0])]
        pos = [(float(k), 0.0, -float(j0)) for k in range(full.shape[0])]
        gravar_serie(tmp_path / "mr", fatias, study=study, modality="MR", descricao=f"SAG T2 estacao {n}",
                     numero=n, posicoes=pos, orientacao=(0, 1, 0, 0, 0, -1), forr=forr,
                     study_desc="RM COLUNA TOTAL", accession="EMENDA1")
    img = _rx()
    for n, (a, b, x0) in enumerate(((0, 650, 20), (520, 1100, 0), (1000, 1500, 10)), 11):
        gravar_serie(tmp_path / "mr", [img[a:b, x0:x0 + 580]], study=study, modality="DX",
                     descricao=f"COLUNA PARTE {n - 10}", numero=n, pixel=(0.2, 0.2), study_desc="RM COLUNA TOTAL",
                     accession="EMENDA1")
    Importer(db, paths.storage).import_paths([tmp_path / "mr"])
    app = QApplication.instance() or QApplication([])
    w = MainWindow(paths, _sem_protocolos(Settings(paths.settings_file)))
    w.resize(1300, 800)
    w.show()
    w.handle_external({"accession": "EMENDA1"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    yield app, w, tab, repo, study
    w.close()


def test_janela_emenda_salva_series(aba):
    from ipe.ui.viewer.emenda_dialog import EmendaDialog
    app, w, tab, repo, study = aba
    antes = len(repo.series_for_study(study))
    est = sorted([s for s in tab.series if s.description.startswith("SAG T2")], key=lambda s: s.series_number)
    dlg = EmendaDialog(tab)
    dlg.marcar([s.series_uid for s in est])
    dlg.calcular()
    assert dlg.modo == "volumes" and dlg.resultado.shape == (8, 260, 90)
    uid, sops = dlg.salvar()
    assert len(sops) == 8
    rx = sorted([s for s in tab.series if s.description.startswith("COLUNA PARTE")], key=lambda s: s.series_number)
    dlg.marcar([s.series_uid for s in rx])
    dlg.calcular()
    assert dlg.modo == "imagens" and dlg.resultado.shape == (1500, 600)
    assert [(j.dy, j.dx) for j in dlg.juncoes] == [(520, -20), (480, 10)]
    dlg.tab_j.cellWidget(0, 0).setValue(521)      # correção à mão
    dlg._refazer_manual()
    assert dlg.juncoes[0].manual and dlg.resultado.shape[0] == 1501
    uid2, sops2 = dlg.salvar()
    novas = [s for s in repo.series_for_study(study) if (s.description or "").startswith("Emenda de")]
    assert len(repo.series_for_study(study)) == antes + 2 and len(novas) == 2
    assert {s.series_number for s in novas} == {E.SERIE_EMENDA}
    dlg.close()
