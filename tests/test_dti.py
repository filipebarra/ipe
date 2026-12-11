"""0.100.183: DTI (FA, MD, tratografia) e endoscopia virtual — ideias do Inobitec."""
import numpy as np
from PySide6.QtWidgets import QApplication
from pydicom.uid import generate_uid

from dicom_sintetico import gravar_serie
from ipe.core.config import Settings
from ipe.imaging import dti as D
from ipe.imaging import endoscopia as EN
from ipe.importer.scanner import Importer

DIRS = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1],
                 [1, -1, 0], [1, 0, -1], [0, 1, -1], [1, 1, 1], [-1, 1, 1], [1, -1, 1]], float)
DIRS /= np.linalg.norm(DIRS, axis=1, keepdims=True)
B = 1000.0


def _fantoma(nz=6, ny=32, nx=40):
    """Cérebro isotrópico (MD 0,8e-3) com um feixe ao longo de x (λ 1,7 / 0,3 / 0,3 e-3) nas linhas 12–19."""
    s0 = np.full((nz, ny, nx), 1000.0)
    iso = np.eye(3) * 0.8e-3
    feixe = np.diag([1.7e-3, 0.3e-3, 0.3e-3])
    sinais = [s0.copy()]
    for g in DIRS:
        s = s0 * np.exp(-B * g @ iso @ g)
        s[:, 12:20, 4:36] = 1000.0 * np.exp(-B * g @ feixe @ g)
        sinais.append(s)
    return sinais


def test_tensor_e_tratos():
    sinais = _fantoma()
    aq = D.Aquisicao(np.stack(sinais).astype(np.float32), np.r_[0.0, np.full(len(DIRS), B)],
                     np.vstack([np.zeros(3), DIRS]), (1.5, 1.5, 3.0))
    t = D.ajustar(aq)
    assert np.median(t.fa[:, 13:19, 8:32]) > 0.6
    assert np.median(t.fa[:, 2:8, 8:32]) < 0.05
    assert abs(np.median(t.md[:, 2:8, 8:32]) - 0.8) < 0.05            # ×1000
    assert abs(abs(t.v1[3, 15, 20, 0]) - 1) < 0.02, "o autovetor principal segue o feixe (x)"
    linhas = D.tratografia(t, np.array([[20.0, 15.5, 3.0]]), aq.pixel_mm)
    assert len(linhas) == 1
    xs = linhas[0][:, 0]
    assert xs.min() < 8 and xs.max() > 31, "o trato percorre o feixe de ponta a ponta"
    assert D.cor_da_linha(linhas[0], aq.orientacao)[0] > 200         # vermelho = esquerda-direita
    todas = D.tratografia(t, D.sementes_do_cerebro(t, cada=2), aq.pixel_mm)
    assert todas and all(abs(l[:, 1].mean() - 15.5) < 4 for l in todas), "tratos só no feixe"


def test_endoscopia_segue_o_tubo():
    z, y, x = np.mgrid[0:100, 0:60, 0:60].astype(np.float32)
    cx = 30 + 10 * np.sin(z / 25.0)
    d = np.where((x - cx) ** 2 + (y - 30) ** 2 < 9 ** 2, -1000, 40).astype(np.float32)
    g = EN.Grade(d, np.zeros(3), 1.0)
    cam = EN.Camera([30.0, 30, 3], [0, 0, 1.0], [0, -1.0, 0])
    q = EN.renderizar(g, cam, 64, 64)
    assert np.isfinite(q.profundidade).mean() > 0.9
    assert q.rgb[:, :5].mean() > q.rgb[28:36, 28:36].mean(), "parede perto clara, fundo escuro"
    for _ in range(35):
        q = EN.renderizar(g, cam, 64, 64)
        assert EN.piloto(cam, q, g)
    assert cam.pos[2] > 50, "o piloto anda pela luz"
    centro = 30 + 10 * np.sin(cam.pos[2] / 25.0)
    assert abs(cam.pos[0] - centro) < 3 and abs(cam.pos[1] - 30) < 3, "e fica no meio"
    v = g.valor(cam.pos[None])[0]
    assert v < -500


def test_janela_dti_com_dicom(env, tmp_path):
    from test_pedidos_29_10 import _sem_protocolos
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer.dti_dialog import DtiDialog, candidatos
    paths, db, repo = env
    sinais = _fantoma()
    study = generate_uid()
    fatias, pos, extra = [], [], []
    for a, s in enumerate(sinais):
        for zz in range(s.shape[0]):
            fatias.append(np.round(s[zz]).astype(np.uint16))
            pos.append((-30.0, -24.0, 3.0 * zz))
            b = 0.0 if a == 0 else B
            e = {"DiffusionBValue": b}
            if a:
                e["DiffusionGradientOrientation"] = [float(v) for v in DIRS[a - 1]]
            extra.append(e)
    gravar_serie(tmp_path / "dti", fatias, study=study, descricao="DTI 12 DIR", numero=7, posicoes=pos,
                 pixel=(1.5, 1.5), espessura=3.0, study_desc="RM CRANIO", accession="DTI1", por_fatia=extra)
    Importer(db, paths.storage).import_paths([tmp_path / "dti"])
    app = QApplication.instance() or QApplication([])
    w = MainWindow(paths, _sem_protocolos(Settings(paths.settings_file)))
    w.resize(1300, 800)
    w.show()
    w.handle_external({"accession": "DTI1"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    assert candidatos(tab)
    dlg = DtiDialog(tab)
    assert dlg.calcular()
    assert dlg.t.fa.shape == (6, 32, 40)
    assert np.median(dlg.t.fa[:, 13:19, 8:32]) > 0.6
    dlg.semente.setCurrentIndex(1)                       # cérebro inteiro
    assert dlg.tratos() > 0
    assert dlg.v3d.imagem().width() > 0
    dlg.b_quadro.setChecked(True)
    assert any(getattr(f, "_dti", False) for f in tab.viewports[0].pintores_extras)
    tab.viewports[0].grab()                              # pinta os tratos sem erro
    trk = dlg.exportar_trk(str(tmp_path / "t.trk"))
    assert (tmp_path / "t.trk").stat().st_size > 1000 and trk
    uids = dlg.salvar_mapas()
    assert len(uids) == 3
    descs = [s.description for s in repo.series_for_study(study) if s.series_number == D.SERIE_DTI]
    assert any(d.startswith("DTI FA") for d in descs) and any("colorido" in d for d in descs)
    dlg.close()
    assert not any(getattr(f, "_dti", False) for f in tab.viewports[0].pintores_extras)
    w.close()


def test_janela_endoscopia(env, tmp_path):
    from test_pedidos_29_10 import _sem_protocolos
    from ipe.ui.main_window import MainWindow
    from ipe.ui.viewer.endoscopia_dialog import abrir_endoscopia
    paths, db, repo = env
    y, x = np.mgrid[0:64, 0:64]
    fatias, pos = [], []
    for zz in range(60):
        cx = 32 + 8 * np.sin(zz / 20.0)
        fatias.append(np.where((x - cx) ** 2 + (y - 32) ** 2 < 8 ** 2, -1000, 40).astype(np.int16))
        pos.append((0.0, 0.0, 1.0 * zz))
    study = generate_uid()
    gravar_serie(tmp_path / "ct", fatias, study=study, modality="CT", descricao="ABDOME", numero=2, posicoes=pos,
                 study_desc="COLONOGRAFIA", accession="ENDO1")
    Importer(db, paths.storage).import_paths([tmp_path / "ct"])
    app = QApplication.instance() or QApplication([])
    w = MainWindow(paths, _sem_protocolos(Settings(paths.settings_file)))
    w.resize(1300, 800)
    w.show()
    w.handle_external({"accession": "ENDO1"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    vp = tab.active
    vp.cursor_point = None
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.information = staticmethod(lambda *a, **k: None)
    assert abrir_endoscopia(tab) is None                  # sem cursor 3D: pede para marcar
    vp.cursor_point = np.array([32.0, 32.0, 4.0])
    dlg = abrir_endoscopia(tab)
    assert dlg is not None and dlg.modo == "ar"
    assert dlg.cam.frente[2] > 0.5, "começa olhando para o lado livre (o tubo segue em z)"
    z0 = dlg.cam.pos[2]
    for _ in range(10):
        dlg._passo_do_piloto()
    assert dlg.cam.pos[2] > z0 + 8
    assert vp.cursor_point is not None and abs(vp.cursor_point[2] - dlg.cam.pos[2]) < 1e-6
    p = dlg.salvar_png(str(tmp_path / "e.png"))
    assert p and (tmp_path / "e.png").stat().st_size > 500
    dlg.close()
    w.close()


def test_piloto_nao_sai_pela_borda_do_volume():
    """O raio que sai pela borda do volume não é luz livre: o piloto para dentro do exame."""
    z, y, x = np.mgrid[0:60, 0:40, 0:40].astype(np.float32)
    d = np.where((x - 20) ** 2 + (y - 20) ** 2 < 8 ** 2, -1000, 40).astype(np.float32)
    g = EN.Grade(d, np.zeros(3), 1.0)
    cam = EN.Camera([20.0, 20, 40], [0, 0, 1.0], [0, -1.0, 0])
    for _ in range(60):
        if not EN.piloto(cam, EN.renderizar(g, cam, 48, 48), g):
            break
    assert cam.pos[2] < 59, "não atravessa a borda"
    assert not np.isnan(g.valor(cam.pos[None])[0])
