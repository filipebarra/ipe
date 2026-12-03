"""Fusão, renderização 3D e MPR curvo."""
import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ipe.core.config import Settings
from ipe.imaging.curved import CurvedPlane
from ipe.imaging.fusion import Fusion
from ipe.imaging.render3d import Renderer3D, rotation
from ipe.imaging.series import FrameCache, build_frames
from ipe.imaging.volume import MPRPlane, build_volume, sample_trilinear
from ipe.importer.scanner import Importer


@pytest.fixture()
def vol(env, sample_dir):
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    uid = repo.find_study_uids(accession="ACC1001")[0]
    s = repo.series_for_study(uid)[0]
    return build_volume(build_frames(repo.instances_for_series(s.series_uid), s.series_uid), FrameCache(512))


def test_fusion_resample(vol):
    fu = Fusion(vol, "CT", cmap="hot", alpha=0.6)
    ax = MPRPlane(vol, 0)
    k = 30
    img = ax.image(k).pixels
    vals, stride = fu.values(ax.position(k), ax.orientation[:3], ax.orientation[3:], ax.row_spacing,
                             ax.col_spacing, *img.shape, max_side=512)
    assert stride == 1 and np.allclose(vals, img, atol=1e-3)
    rgba = fu.rgba(vals)
    assert rgba.shape == img.shape + (4,)
    assert (rgba[..., 3][vals <= fu.lo] == 0).all() and (rgba[..., 3][vals > fu.lo] == 153).all()
    assert fu.value_at(ax.position(k)) == pytest.approx(float(img[0, 0]), abs=1e-3)


def test_render3d(vol):
    u, v, d = rotation(0, 0)
    assert np.allclose(u, [1, 0, 0]) and np.allclose(v, [0, 0, -1]) and np.allclose(d, [0, 1, 0])
    assert np.allclose(rotation(90, 0)[2], [-1, 0, 0], atol=1e-9)
    r = Renderer3D(vol, max_dim=96)
    mip = r.render("mip", 0, 0, (96, 96))
    assert mip.shape == (96, 96) and abs(float(mip.max()) - float(vol.data.max())) < 60
    minip = r.render("minip", 30, 20, (64, 64), fast=True)
    assert minip.max() <= mip.max()
    vr = r.render("vr", 45, 15, (80, 80), lo=150, hi=900, cmap="vr_bone", opacity=0.35)
    assert vr.shape == (80, 80, 3) and vr.dtype == np.uint8 and vr.max() > 100


def test_curved_straight_line(vol):
    ax = MPRPlane(vol, 0)
    z = ax.position(30)[2]
    p0, p1 = np.array([-100.0, 0.0, z]), np.array([100.0, 0.0, z])
    cpr = CurvedPlane(vol, [p0, (p0 + p1) / 2, p1], ax.normal)
    assert cpr.length_mm == pytest.approx(200, abs=2)
    img = cpr.image(0).pixels
    mid = img[:, cpr.cols // 2]
    ijk = ((cpr.path - vol.origin) @ np.linalg.inv(vol.matrix()).T).astype(np.float32)
    direct = sample_trilinear(vol.data, ijk)
    assert np.allclose(mid, direct, atol=1e-2)
    assert np.allclose(cpr.image(18).pixels[:, cpr.cols // 2], direct, atol=1e-2)   # gira em volta do caminho


def test_gui_fusion_3d_curved(env, sample_dir):
    from ipe.ui.main_window import MainWindow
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
    prior = repo.find_study_uids(accession="ACC0901")[0]
    tab.add_study(prior)
    puid = repo.series_for_study(prior)[0].series_uid
    tab.set_layout(1, 1)
    a = tab.viewports[0]
    tab._activate(a)
    app.processEvents()
    fu = tab.set_fusion(a, puid)
    assert fu is not None and a.fusion is fu and tab.fusion_bar.isVisibleTo(tab)
    q, stride = a._fusion_image()
    assert q.width() > 10
    tab.fusion_alpha.setValue(30)
    assert fu.alpha == pytest.approx(0.3)
    a.grab()
    tab.remove_fusion(a)
    assert a.fusion is None
    # MPR curvo com cliques
    tab.set_left_tool("curve")
    c = a.rect().center()
    for dx in (-120, 0, 120):
        QTest.mouseClick(a, Qt.LeftButton, Qt.NoModifier, c + QPoint(dx, dx // 4))
    assert len(a._curve_pts) == 3
    QTest.mouseDClick(a, Qt.LeftButton, Qt.NoModifier, c + QPoint(120, 30))
    app.processEvents()
    b = tab.viewports[1]
    assert tab._layout == (1, 2) and isinstance(b.mpr_plane, CurvedPlane) and len(b.frames) == 36
    assert a.curve_paths and b._img is not None
    res = tab.save_reconstruction(b)
    assert res and len(res[1]) == 36
    # 3D
    tab._activate(a)
    tab.set_left_tool("wl")
    v3 = tab.open_3d("mip")
    assert v3 is not None and a.render3d is v3 and a._img is not None
    assert tab.render3d_bar.isVisibleTo(tab)
    v3.set_mode("vr")
    assert a._img is not None and a._img.is_color            # VR sai colorido
    recado = v3.to_film(a)
    assert recado
    w.film_composer().dirty = False
    tab.close_3d(a)
    assert a.render3d is None and a.frames
    w.close()


def test_volume_nasce_em_int16_e_nao_enche_o_cache(env, sample_dir):
    """0.100.155: o volume da TC é montado direto em int16 (sem o temporário float32) e, em paralelo, sai igual à
    leitura corte a corte; o progresso é chamado do começo ao fim."""
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    uid = repo.find_study_uids(accession="ACC1001")[0]
    s = repo.series_for_study(uid)[0]
    frames = build_frames(repo.instances_for_series(s.series_uid), s.series_uid)
    vistos = []
    cache = FrameCache(4)                       # cache minúsculo: o volume não pode depender dele
    v = build_volume(frames, cache, lambda a, b: vistos.append((a, b)) or True)
    assert v.data.dtype == np.int16
    assert vistos[0] == (1, len(frames)) and vistos[-1] == (len(frames), len(frames))
    assert [a for a, _ in vistos] == list(range(1, len(frames) + 1))
    from ipe.imaging.series import read_frame
    for k in (0, len(frames) // 2, len(frames) - 1):
        assert np.array_equal(v.data[k], read_frame(frames[k]).pixels.astype(np.int16))
    assert cache.usado_bytes() <= 4 * 1024 * 1024


def test_giro_do_3d_guarda_os_quadros(vol):
    """0.100.155: no giro automático cada ângulo é desenhado uma só vez; refresh() esvazia a guarda."""
    from PySide6.QtWidgets import QWidget
    from ipe.ui.viewer.render3d_view import View3D
    QApplication.instance() or QApplication([])
    host = QWidget()
    r = Renderer3D(vol, max_dim=64)
    v3 = View3D(host, r, "t", "CT", mode="mip")
    chamadas = {"n": 0}
    original = v3._image_desenhar

    def contado():
        chamadas["n"] += 1
        return original()
    v3._image_desenhar = contado
    class _Vp:
        def width(self): return 96
        def height(self): return 96
    v3.vp = _Vp()
    v3._cine_timer.start(10000)
    a = v3.image()
    b = v3.image()
    assert a is b and chamadas["n"] == 1
    v3.az = 6
    v3.image()
    assert chamadas["n"] == 2
    v3.az = 0
    v3.image()
    assert chamadas["n"] == 2          # voltou ao ângulo 0: veio da guarda
    v3._cine_guarda.clear()
    v3.image()
    assert chamadas["n"] == 3
    v3._cine_timer.stop()



def test_janela_escolher_fusoes_associa_o_par():
    """0.100.156: cada linha é um par (base, sobreposta) escolhido por quem usa — não o produto de duas listas."""
    from types import SimpleNamespace as NS
    from ipe.ui.viewer.fusao_escolha import FusoesDialog
    QApplication.instance() or QApplication([])
    series = [NS(series_uid="c1", modality="CT", series_number=2, description="Corpo todo", num_images=400),
              NS(series_uid="c2", modality="CT", series_number=3, description="Neuro", num_images=120),
              NS(series_uid="c3", modality="CT", series_number=4, description="Pulmão", num_images=300),
              NS(series_uid="p1", modality="PT", series_number=5, description="PET AC", num_images=300),
              NS(series_uid="p2", modality="PT", series_number=6, description="PET NAC", num_images=300)]
    dlg = FusoesDialog(None, series)
    assert dlg.pares() == [("c1", "p1")]                    # sugere a TC maior com o PET corrigido
    dlg._nova()
    _w, cb, cs = dlg.linhas[1]
    cb.setCurrentIndex(cb.findData("c3"))
    cs.setCurrentIndex(cs.findData("p2"))
    assert dlg.pares() == [("c1", "p1"), ("c3", "p2")]
    dlg._tirar(dlg.linhas[0][0])
    assert dlg.pares() == [("c3", "p2")]


def test_curvo_com_espessura(vol):
    """0.100.163: o MPR curvo aceita espessura; MIP >= média >= MinIP e fino fica como era."""
    ax = MPRPlane(vol, 0)
    z = ax.position(30)[2]
    p0, p1 = np.array([-100.0, 0.0, z]), np.array([100.0, 0.0, z])
    cpr = CurvedPlane(vol, [p0, (p0 + p1) / 2, p1], ax.normal)
    fino = cpr.image(0).pixels.copy()
    cpr.set_slab(10.0, "mip")
    mip = cpr.image(0).pixels.copy()
    cpr.set_slab(10.0, "minip")
    mn = cpr.image(0).pixels.copy()
    cpr.set_slab(10.0, "avg")
    med = cpr.image(0).pixels.copy()
    assert cpr.image(0).header["SliceThickness"] == "10.00"
    assert (mip >= med - 1e-3).all() and (med >= mn - 1e-3).all() and (mip > mn).any()
    cpr.set_slab(0.0, "avg")
    assert np.allclose(cpr.image(0).pixels, fino)


def test_pilha_com_espessura(env, sample_dir):
    """A pilha comum (sem MPR) também espessa: o MIP de N cortes é >= ao corte fino."""
    from ipe.ui.main_window import MainWindow
    paths, db, repo = env
    app = QApplication.instance() or QApplication([])
    Importer(db, paths.storage).import_paths([sample_dir])
    w = MainWindow(paths, Settings(paths.settings_file))
    w.show()
    w.browser.refresh()
    assert w.handle_external({"accession": "ACC1001"}) == "aberto"
    tab = w.tabs.currentWidget()
    tab.set_layout(1, 1)
    app.processEvents()
    vp = tab.viewports[0]
    vp.index = len(vp.frames) // 2
    vp._load_current()
    fino = vp._img.pixels.copy()
    vp.aplicar_espessura(10, "mip")
    assert float(vp._img.header["SliceThickness"]) >= 10 and (vp._img.pixels >= fino - 1e-3).all()
    vp.aplicar_espessura(0, "mip")
    assert np.allclose(vp._img.pixels, fino)
    w.close()
