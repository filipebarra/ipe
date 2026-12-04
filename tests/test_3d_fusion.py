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


def _arco_de_teste(vol):
    from ipe.imaging.dental import Arcada
    ax = MPRPlane(vol, 0)
    z = ax.position(30)[2]
    # arco em U, aberto para trás (+y), da direita (x−) à esquerda (x+) do paciente
    t = np.linspace(np.pi, 0, 7)
    pts = np.array([[40 * np.cos(a), -30 + 45 * np.sin(-a) * -1 * -1, z] for a in t])
    pts[:, 1] = -40 * np.sin(np.linspace(0, np.pi, 7)) + 10
    return Arcada(vol, pts, up=ax.normal), z


def test_arcada_cortes_numerados(vol):
    from ipe.imaging.dental import CortesTransversais, PanoramicaArcada
    arco, z = _arco_de_teste(vol)
    cts, pan = CortesTransversais(arco), PanoramicaArcada(arco)
    assert cts.n == arco.k_min + arco.k_max + 1 and cts.numero(cts.idx0) == 0
    # direita do paciente (x−) = números negativos; esquerda (x+) = positivos
    assert cts.centro(0)[0] < cts.centro(cts.idx0)[0] < cts.centro(cts.n - 1)[0]
    assert cts.numero(0) < 0 < cts.numero(cts.n - 1)
    # linha média = ponto mais anterior da arcada (y mínimo, LPS)
    assert arco.path[arco.i_med][1] == pytest.approx(arco.path[:, 1].min(), abs=3)
    c = cts.image(cts.idx0)
    assert c.pixels.shape == (cts.rows, cts.cols) and np.isfinite(c.pixels).all()
    p = pan.image(pan.idx0)
    assert p.pixels.shape == (pan.rows, pan.cols)
    # espessura e MIP: >= média; folha deslocada é outra imagem
    pan.set_slab(6.0, "mip")
    mip = pan.image(pan.idx0).pixels.copy()
    pan.set_slab(6.0, "avg")
    assert (mip >= pan.image(pan.idx0).pixels - 1e-3).all()
    assert not np.allclose(pan.image(pan.idx0 + 5).pixels, pan.image(pan.idx0).pixels)
    assert len(cts.frames()) == cts.n and len(pan.frames()) == pan.n
    seg = cts.segmento(cts.idx0)
    assert seg.shape == (2, 3) and np.allclose(seg[:, 2], z)


def test_arcada_poucos_pontos(vol):
    from ipe.imaging.dental import Arcada
    from ipe.imaging.volume import VolumeError
    with pytest.raises(VolumeError):
        Arcada(vol, [[0, 0, 0], [10, 0, 0]])


def test_gui_arcada_dentaria(env, sample_dir):
    """A ferramenta da arcada abre a panorâmica e os cortes transversais em quadros ao lado do axial."""
    from ipe.imaging.dental import CortesTransversais, PanoramicaArcada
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
    h, wd = a._img.pixels.shape
    pts = [a.pixel_to_patient(wd * fx, h * fy) for fx, fy in ((0.25, 0.7), (0.35, 0.4), (0.5, 0.3), (0.65, 0.4), (0.75, 0.7))]
    assert tab.create_arch(a, np.array(pts)) is True
    app.processEvents()
    shown = tab._shown()
    planos = [v.mpr_plane for v in shown]
    assert any(isinstance(p, PanoramicaArcada) for p in planos) and any(isinstance(p, CortesTransversais) for p in planos)
    cts_vp = next(v for v in shown if isinstance(v.mpr_plane, CortesTransversais))
    assert cts_vp.series_label.startswith("Corte")
    cts_vp.go_to(cts_vp.mpr_plane.idx0 + 3)
    app.processEvents()
    assert cts_vp.series_label == "Corte +3" and len(a.curve_paths) == 2
    cts_vp.aplicar_espessura(5, "mip")
    cts_vp.grab()
    w.close()


def test_arcada_reorientada(vol):
    """Inclinar a vertical muda a panorâmica e os cortes, e o 'para cima' continua unitário."""
    from ipe.imaging.dental import Arcada, PanoramicaArcada
    arco, _ = _arco_de_teste(vol)
    inclinado = Arcada(vol, arco_pts(arco), up=arco.up, pitch=15.0, roll=-8.0)
    assert np.linalg.norm(inclinado.up) == pytest.approx(1.0) and inclinado.pitch == 15.0
    assert not np.allclose(inclinado.up, arco.up)
    a, b = PanoramicaArcada(inclinado).image(20).pixels, PanoramicaArcada(arco).image(20).pixels
    assert a.shape != b.shape or not np.allclose(a, b)


def arco_pts(arco):
    return arco.path[::10]


def test_fdi_sugestao(vol):
    from ipe.imaging import fdi
    arco, _ = _arco_de_teste(vol)
    # perto da linha média, em cima: 11 (direita) ou 21 (esquerda); embaixo: 41 / 31
    assert fdi.numero_por_distancia(2, True, True) == "11" and fdi.numero_por_distancia(2, False, True) == "21"
    assert fdi.numero_por_distancia(2, True, False) == "41" and fdi.numero_por_distancia(2, False, False) == "31"
    assert fdi.numero_por_distancia(200, False, False) == "38"            # além do fim: terceiro molar
    assert fdi.numero_por_distancia(40, False, False).startswith("3")
    # no começo do caminho (direita do paciente) em cima = quadrante 1; no fim (esquerda) = quadrante 2
    assert fdi.sugerir(arco, 0, 5).startswith("1") and fdi.sugerir(arco, len(arco.path) - 1, 5).startswith("2")
    assert fdi.sugerir(arco, 0, -5).startswith("4") and fdi.sugerir(arco, len(arco.path) - 1, -5).startswith("3")
    assert fdi.lado_e_arcada("36") == "inferior esquerdo"


def test_gui_ferramenta_dente(env, sample_dir, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    from ipe.ui.main_window import MainWindow
    paths, db, repo = env
    app = QApplication.instance() or QApplication([])
    Importer(db, paths.storage).import_paths([sample_dir])
    w = MainWindow(paths, Settings(paths.settings_file))
    w.show()
    w.browser.refresh()
    assert w.handle_external({"accession": "ACC1001"}) == "aberto"
    tab = w.tabs.currentWidget()
    assert "dente" in tab.tool_actions and "arcada" in tab.tool_actions
    vp = tab.viewports[0]
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: ("36", True)))
    texto, ok = vp._pedir_dente((10.0, 10.0))
    assert (texto, ok) == ("36", True)
    w.close()


def test_canal_projecao_e_corte(vol):
    """0.100.165: o canal marcado na panorâmica reaparece, no mesmo lugar, nos cortes transversais."""
    from ipe.imaging.dental import CortesTransversais, PanoramicaArcada
    arco, _ = _arco_de_teste(vol)
    pan, cts = PanoramicaArcada(arco), CortesTransversais(arco)
    # ida e volta: pixel da panorâmica -> ponto 3D -> pixel
    P = pan.ponto3d(pan.idx0 + 4, 30.0, 10.0)
    c, r, d = pan.projetar(P)
    assert c == pytest.approx(30.0, abs=1.5) and r == pytest.approx(10.0, abs=0.5) and d == pytest.approx(4.0, abs=0.2)
    # um canal ao longo da arcada, 4 mm para lingual e 12 mm abaixo do plano da arcada
    v_canal = pan.rows // 2 + 12 / arco.step
    caminho = np.array([pan.ponto3d(pan.idx0 - 4, c, v_canal) for c in range(10, 60, 2)])
    arco.canais["D"] = caminho
    idx = cts.idx0 - 10
    onde = cts.no_corte(idx, caminho)
    assert onde is not None
    col, lin = onde
    # esquerda da imagem = vestibular: 4 mm para lingual cai à direita do centro; 12 mm abaixo cai abaixo dele
    assert (col - cts.cols // 2) * arco.step == pytest.approx(4.0, abs=0.5)
    assert (lin - cts.rows // 2) * arco.step == pytest.approx(12.0, abs=0.5)
    # um pedaço do canal que não chega nesse corte não deixa marca
    assert cts.no_corte(cts.n - 1, caminho[:3]) is None
    assert arco.lado_do_ponto(caminho.mean(axis=0)) in ("D", "E")


def test_gui_canal_e_arcada_salva(env, sample_dir):
    from ipe.imaging.dental import CortesTransversais, PanoramicaArcada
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
    h, wd = a._img.pixels.shape
    pts = [a.pixel_to_patient(wd * fx, h * fy) for fx, fy in ((0.25, 0.7), (0.35, 0.4), (0.5, 0.3), (0.65, 0.4), (0.75, 0.7))]
    assert tab.create_arch(a, np.array(pts)) is True
    pan_vp = next(v for v in tab._shown() if isinstance(v.mpr_plane, PanoramicaArcada))
    cts_vp = next(v for v in tab._shown() if isinstance(v.mpr_plane, CortesTransversais))
    # linha do corte na panorâmica já aparece
    assert any(m["tipo"] == "linha" for m in pan_vp.marcas_img)
    # canal: pontos 3D pela panorâmica, como a ferramenta faz
    pl = pan_vp.mpr_plane
    canal = np.array([pl.ponto3d(pl.idx0, c, pl.rows // 2 + 20) for c in range(15, 70, 4)])
    assert tab.adicionar_canal(pan_vp, canal) is True
    # a ferramenta Canal: cliques na panorâmica (pontos 3D) e duplo clique para terminar
    arco_antes = len(a._arcada.canais)
    tab.set_left_tool("canal")
    pan_vp.resize(600, 400)
    app.processEvents()
    c0 = pan_vp.rect().center()
    for dx in (-100, -30, 40, 110):
        QTest.mouseClick(pan_vp, Qt.LeftButton, Qt.NoModifier, c0 + QPoint(dx, 20))
    assert len(pan_vp._curve_pts) >= 2 and len(pan_vp.canal_vivo) == len(pan_vp._curve_pts)
    # os pontos têm de aparecer na tela (0.100.166: a panorâmica não tem posição 3D e não desenhava)
    im = pan_vp.grab().toImage()
    amarelo = sum(1 for x in range(0, im.width(), 2) for y in range(0, im.height(), 2)
                  if (c := im.pixelColor(x, y)).red() > 220 and c.green() > 200 and c.blue() < 120)
    assert amarelo > 10
    QTest.mouseDClick(pan_vp, Qt.LeftButton, Qt.NoModifier, c0 + QPoint(110, 20))
    app.processEvents()
    assert len(a._arcada.canais) >= 1 and not pan_vp.canal_vivo
    tab.set_left_tool("wl")
    arco = a._arcada
    n_canais = len(arco.canais)
    cts_vp.go_to(cts_vp.mpr_plane.idx0 + 2)
    app.processEvents()
    # salvo no banco e reaberto
    chave = f"arcada.{a._arcada_uid}"
    dados = repo.get_app_setting(chave)
    assert dados and len(dados["pts"]) == 5 and dados["canais"]
    assert tab.create_arch(a, np.array(pts), 5.0, 0.0) is True              # reorientar mantém o canal
    assert len(a._arcada.canais) == n_canais
    a._arcada.canais.clear()
    assert tab.abrir_arcada_salva() is True and len(a._arcada.canais) == n_canais
    w.close()


# ---------------------------------------------------------------- 0.100.167: canal em 1 clique, implante, arcada automática
def _mandibula_sintetica(vox=0.6, ruido=40.0, seed=0, realista=False):
    """Volume sintético: mandíbula em ferradura (osso 1200 HU) com um canal escuro (250 HU, raio 1,6 mm)
    1 mm para lingual do eixo da arcada, subindo de 8 mm (frente) para 14 mm (atrás)."""
    from ipe.imaging.volume import Volume
    nx, ny, nz = 200, 170, 130
    x = (np.arange(nx) - nx / 2) * vox
    y = (np.arange(ny) - ny / 2) * vox
    z = np.arange(nz) * vox - 10
    s = np.linspace(-42, 42, 400)
    ap = np.stack([s, -15 + 0.03 * s ** 2], 1)
    X, Y = np.meshgrid(x, y, indexing="xy")
    P = np.stack([X.ravel(), Y.ravel()], 1)
    d2 = ((P[:, None, :] - ap[None, :, :]) ** 2).sum(-1)
    j = d2.argmin(1)
    dist = np.sqrt(d2[np.arange(len(P)), j])
    tg = np.gradient(ap, axis=0)
    tg /= np.linalg.norm(tg, axis=1, keepdims=True)
    nrm = np.stack([tg[:, 1], -tg[:, 0]], 1)
    sinal = np.sign(((P - ap[j]) * nrm[j]).sum(1))
    if nrm[200, 1] > 0:
        sinal = -sinal
    off = (sinal * dist).reshape(ny, nx)
    sj = s[j].reshape(ny, nx)
    zc = 8 + 0.004 * sj ** 2
    Z = z[:, None, None]
    osso = (np.abs(off)[None] < 6) & (Z > 0) & (Z < 28)
    canal = ((off[None] + 1.0) ** 2 + (Z - zc[None]) ** 2) < 1.6 ** 2
    vol = np.zeros((nz, ny, nx), np.float32)
    vol[osso] = 1200
    vol[osso & canal] = 250
    rng = np.random.default_rng(seed)
    if realista:
        # osso esponjoso 700 HU com casca cortical 1500 HU (1,2 mm), parede fina do canal e falhas de medula
        casca = osso & ~((np.abs(off)[None] < 4.8) & (Z > 1.2) & (Z < 26.8))
        vol[osso] = 700
        vol[casca] = 1500
        parede = (((off[None] + 1.0) ** 2 + (Z - zc[None]) ** 2) < 2.2 ** 2) & ~canal & osso
        vol[parede] = 1000
        vol[osso & canal] = 250
        for _ in range(25):
            cx, cy, cz = rng.integers(20, nx - 20), rng.integers(20, ny - 20), rng.integers(10, nz - 10)
            blob = ((np.arange(nx)[None, None, :] - cx) ** 2 + (np.arange(ny)[None, :, None] - cy) ** 2
                    + (np.arange(nz)[:, None, None] - cz) ** 2) < 2.5 ** 2
            vol[blob & (osso & ~canal & ~parede & ~casca)] = 380
    vol += rng.normal(0, ruido, vol.shape).astype(np.float32)
    V = Volume(vol, np.array([x[0], y[0], z[0]]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]),
               np.array([0, 0, vox]), vox, vox, None, "")
    pts = [(-35, -15 + .03 * 35 ** 2, 14), (-20, -15 + .03 * 400, 14), (0, -15, 14), (20, -15 + .03 * 400, 14),
           (35, -15 + .03 * 35 ** 2, 14)]
    return V, np.array(pts), ap


def test_canal_em_um_clique_segue_o_canal_e_para_na_linha_media():
    from ipe.imaging.dental import Arcada
    from ipe.imaging.dental_canal import tracar_canal
    V, pts, ap = _mandibula_sintetica()
    arco = Arcada(V, pts)
    for lado, x0 in (("D", -22.0), ("E", 22.0)):
        c = arco.coluna_mais_proxima(np.array([x0, -15 + 0.03 * x0 ** 2, 14]))
        # clique 1 mm acima do centro do canal: o rastreio tem de achar o canal de verdade
        semente = arco.path[c] - 1.0 * arco.out[c] + np.array([0, 0, 8 + 0.004 * x0 ** 2 + 1.0 - arco.path[c][2]])
        cam = tracar_canal(arco, semente)
        err = np.array([abs(q[2] - (8 + 0.004 * ap[np.argmin(np.abs(ap[:, 0] - q[0])), 0] ** 2)) for q in cam])
        assert err.mean() < 0.8 and err.max() < 1.6, (lado, err.mean(), err.max())
        assert arco.lado_do_ponto(cam.mean(axis=0)) == lado
        # não atravessa a linha média: o fim fica a poucos mm dela
        assert abs(cam[-1][0] if lado == "D" else cam[0][0]) < 3.0
        assert len(cam) > 40


def test_canal_em_um_clique_sem_contraste_avisa():
    from ipe.imaging.dental import Arcada
    from ipe.imaging.dental_canal import tracar_canal
    V, pts, _ap = _mandibula_sintetica(ruido=0.0)
    V.data[:] = 100.0                                   # volume uniforme
    arco = Arcada(V, pts)
    with pytest.raises(ValueError):
        tracar_canal(arco, arco.path[20])


def test_implante_distancia_e_estado():
    from ipe.imaging.dental_canal import Implante, estado_da_distancia
    canal = np.array([[x, 0.0, 0.0] for x in np.linspace(-10, 10, 81)])
    longe = Implante([0, 0, 12], [0, 0, -1], 4.0, 8.0)                   # ponta em z=4; eixo a 4 mm; superfície a 2
    assert longe.distancia_ao_caminho(canal) == pytest.approx(2.0, abs=0.1)
    assert longe.distancia_ao_caminho(canal, 1.5) == pytest.approx(0.5, abs=0.1)
    assert estado_da_distancia(2.5) == "ok" and estado_da_distancia(1.0) == "alerta" and estado_da_distancia(-0.2) == "invade"
    dentro = Implante([0, 0, 6], [0, 0, -1], 4.0, 8.0)                   # atravessa o canal
    assert dentro.distancia_ao_caminho(canal) < 0
    assert Implante.de_dict(longe.como_dict()).comprimento == 8.0


def test_detectar_arcada_no_sintetico():
    from ipe.imaging.dental_canal import detectar_arcada
    V, _pts, ap = _mandibula_sintetica()
    pts = detectar_arcada(V.data[int((14 + 10) / 0.6)], 0.6)
    assert pts and len(pts) == 9
    xs = np.array([((u - 100) * 0.6, (v - 85) * 0.6) for u, v in pts])
    # os 7 pontos do meio seguem a parábola (as pontas ficam no fim do osso)
    meio = xs[1:-1]
    assert np.abs(meio[:, 1] - (-15 + 0.03 * meio[:, 0] ** 2)).mean() < 2.5
    assert detectar_arcada(np.zeros((100, 100), np.float32), 0.6) is None


def test_posicao_do_dente_fdi():
    from ipe.imaging.fdi import posicao_do_dente
    d36, direita, sup = posicao_do_dente("36")
    assert not direita and not sup and 35 < d36 < 45
    assert posicao_do_dente("11")[1] is True and posicao_do_dente("99") is None


def test_gui_odonto_menu_implante_e_salvar(env, sample_dir, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from ipe.imaging.dental import CortesTransversais, PanoramicaArcada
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
    # o botão do dente existe e o menu 3D não tem mais as funções odontológicas
    from ipe.ui.viewer.aplicacoes import APLICACOES
    assert "odonto" in APLICACOES
    assert "odonto.menu" in tab.actions_by_id
    assert all(k in tab.tool_actions for k in ("canal1", "implante", "arcada", "dente", "canal"))
    h, wd = a._img.pixels.shape
    pts = [a.pixel_to_patient(wd * fx, h * fy) for fx, fy in ((0.25, 0.7), (0.35, 0.4), (0.5, 0.3), (0.65, 0.4), (0.75, 0.7))]
    assert tab.create_arch(a, np.array(pts)) is True
    pan_vp = next(v for v in tab._shown() if isinstance(v.mpr_plane, PanoramicaArcada))
    cts_vp = next(v for v in tab._shown() if isinstance(v.mpr_plane, CortesTransversais))
    arco = a._arcada
    # canal em 1 clique (rastreio trocado por um caminho conhecido: o fantasma não tem canal)
    import ipe.imaging.dental_canal as dc
    cts = cts_vp.mpr_plane
    k0 = cts.idx0 - 10
    cts_vp.go_to(k0)
    centro = cts.centro(k0)
    caminho = np.array([centro + t * arco.tang[arco.indice_no_caminho(cts.numero(k0))] * 1.0 - 3.0 * arco.up
                        for t in np.linspace(-15, 15, 31)])
    monkeypatch.setattr(dc, "tracar_canal", lambda *a_, **k_: caminho)
    assert tab.canal_automatico(cts_vp, centro) is True
    lado = arco.lado_do_ponto(centro)
    assert lado in arco.canais
    # implante no corte: clique (vertical) e arrasto (inclinado)
    topo = cts.ponto3d(k0, cts.cols // 2, cts.rows // 2)
    assert tab.colocar_implante(cts_vp, topo, None) is True
    imp = arco.implantes[-1]
    assert np.allclose(imp.eixo, -arco.up, atol=1e-6) or np.allclose(imp.eixo, arco.up, atol=1e-6)
    inclinado = cts.ponto3d(k0, cts.cols // 2 + 6, cts.rows // 2 + 20)
    assert tab.colocar_implante(cts_vp, topo, inclinado) is True and len(arco.implantes) == 1
    assert abs(float(arco.implantes[-1].eixo @ arco.tang[arco.indice_no_caminho(cts.numero(k0))])) < 1e-6
    assert any(m["tipo"] == "poligono" for m in cts_vp.marcas_img)
    assert any(m["tipo"] == "tubo" for m in pan_vp.marcas_img)
    # aparece na tela: pixels verdes/laranja/vermelhos do implante no corte
    app.processEvents()
    im = cts_vp.grab().toImage()
    cor = sum(1 for x in range(0, im.width(), 2) for y in range(0, im.height(), 2)
              if (c := im.pixelColor(x, y)).red() > 150 and (c.green() > 120 or c.blue() < 90) and c.red() - c.blue() > 90)
    assert cor > 20
    # distância ao canal do mesmo lado vem no texto e muda com as dimensões
    assert any("Ø" in m.get("texto", "") for m in cts_vp.marcas_img)
    # camadas, diâmetro e janelas
    tab.alternar_canal(lado)
    assert not arco.canais_visiveis[lado]
    assert not any(str(m.get("texto", "")).startswith("Canal") for m in cts_vp.marcas_img)
    tab.alternar_canal(lado)
    tab.preset_de_janela_odonto("Osso (W 2000 / L 500)")
    assert (pan_vp.state.width, pan_vp.state.level) == (2000.0, 500.0)
    # ir ao dente
    assert tab.ir_ao_dente("36") is True
    assert cts.numero(cts_vp.index) == min(cts.numero(cts.n - 1), 41) or cts.numero(cts_vp.index) > 0
    # salvar e reabrir levam o canal e o implante
    dados = repo.get_app_setting(f"arcada.{a._arcada_uid}")
    assert dados["implantes"] and dados["canais"]
    arco.implantes.clear()
    arco.canais.clear()
    assert tab.abrir_arcada_salva() is True
    assert len(a._arcada.implantes) == 1 and a._arcada.canais
    # reorientar mantém o implante
    assert tab.create_arch(a, np.array(pts), 3.0, 0.0) is True and len(a._arcada.implantes) == 1
    # alcance da panorâmica
    a._arcada.pan_alcance_mm = 10
    assert tab.create_arch(a, np.array(pts)) is True
    assert next(v for v in tab._shown() if isinstance(v.mpr_plane, PanoramicaArcada)).mpr_plane.n == 21
    w.close()


def test_gui_mover_pontos_da_arcada(env, sample_dir, monkeypatch):
    """0.100.168: depois que a arcada existe (manual ou automática), os pontos se arrastam no axial."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QMessageBox
    from ipe.imaging.dental import PanoramicaArcada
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
    assert tab.create_arch(a, np.array(pts)) is True
    assert a.alcas_arcada is not None and len(a.alcas_arcada) == 5
    arco0 = a._arcada
    arco0.canais["D"] = np.array([[-20.0, 0, 0], [-10.0, 0, 0], [-5.0, 0, 0]])     # tem de sobreviver às edições
    tab.set_left_tool("arcada_editar")
    a.resize(700, 500)
    app.processEvents()
    # arrasta o 3.º ponto 30 px para o lado
    c = a._alca_widget(a.alcas_arcada[2])
    ini = QPoint(int(c.x()), int(c.y()))
    assert a.alca_em(c) == 2
    QTest.mousePress(a, Qt.LeftButton, Qt.NoModifier, ini)
    for k in range(1, 7):
        QTest.mouseMove(a, ini + QPoint(5 * k, 0))
    QTest.mouseRelease(a, Qt.LeftButton, Qt.NoModifier, ini + QPoint(30, 0))
    app.processEvents()
    assert a._arcada is not arco0 and len(a._arcada_pts) == 5
    mov = np.linalg.norm(a._arcada_pts[2] - np.array(pts)[2])
    assert mov > 3.0                                                  # saiu do lugar (mm)
    assert np.allclose(a._arcada_pts[[0, 1, 3, 4]], np.array(pts)[[0, 1, 3, 4]])
    assert abs((a._arcada_pts[2] - np.array(pts)[2]) @ a._arcada.up) < 1e-6   # mesma altura
    assert "D" in a._arcada.canais                                    # o canal sobreviveu
    assert next(v for v in tab._shown() if isinstance(v.mpr_plane, PanoramicaArcada)).mpr_plane.arco is a._arcada
    # clique na linha acrescenta um ponto; duplo clique num ponto tira
    p0, p1 = a._alca_widget(a.alcas_arcada[0]), a._alca_widget(a.alcas_arcada[1])
    meio = QPoint(int((p0.x() + p1.x()) / 2), int((p0.y() + p1.y()) / 2))
    QTest.mouseClick(a, Qt.LeftButton, Qt.NoModifier, meio)
    app.processEvents()
    assert len(a._arcada_pts) == 6
    c = a._alca_widget(a.alcas_arcada[1])
    QTest.mouseDClick(a, Qt.LeftButton, Qt.NoModifier, QPoint(int(c.x()), int(c.y())))
    app.processEvents()
    assert len(a._arcada_pts) == 5
    # clique longe da linha não faz nada
    QTest.mouseClick(a, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
    app.processEvents()
    assert len(a._arcada_pts) == 5
    # as alças aparecem na tela (círculos brancos com borda laranja)
    im = a.grab().toImage()
    laranja = sum(1 for x in range(0, im.width(), 1) for y in range(0, im.height(), 1)
                  if (cc := im.pixelColor(x, y)).red() > 240 and 140 < cc.green() < 185 and cc.blue() < 70)
    assert laranja > 20
    w.close()


def test_canal_em_um_clique_realista_clique_fora_do_canal():
    """Osso esponjoso + cortical + parede do canal + falhas de medula + ruído: o clique 2,5 mm fora do canal
    (como na panorâmica) tem de ser encostado no canal; o traçado não pode ir para a borda do osso."""
    from ipe.imaging.dental import Arcada
    from ipe.imaging.dental_canal import tracar_canal
    V, pts, ap = _mandibula_sintetica(ruido=90.0, realista=True)
    arco = Arcada(V, pts)
    erros = []
    for lado, x0, dz, dd in (("D", -22.0, 2.5, 0.0), ("E", 22.0, -2.0, 1.5), ("D", -12.0, 0.0, 2.5)):
        c = arco.coluna_mais_proxima(np.array([x0, -15 + 0.03 * x0 ** 2, 14]))
        semente = arco.path[c] + (-1.0 + dd) * arco.out[c] + np.array([0, 0, 8 + 0.004 * x0 ** 2 + dz - arco.path[c][2]])
        cam = tracar_canal(arco, semente)
        err = np.array([abs(q[2] - (8 + 0.004 * ap[np.argmin(np.abs(ap[:, 0] - q[0])), 0] ** 2)) for q in cam])
        assert err.mean() < 1.0 and np.percentile(err, 95) < 2.0, (lado, x0, err.mean(), err.max())
        assert len(cam) > 30
        erros.append(err.mean())
    assert max(erros) < 1.0


def test_gui_corrigir_canal_arrastando(env, sample_dir, monkeypatch):
    """0.100.169: o canal rastreado se corrige arrastando o círculo no corte transversal."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QMessageBox
    from ipe.imaging.dental import CortesTransversais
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
    assert tab.create_arch(a, np.array(pts)) is True
    arco = a._arcada
    cts_vp = next(v for v in tab._shown() if isinstance(v.mpr_plane, CortesTransversais))
    cts = cts_vp.mpr_plane
    k0 = cts.idx0 - 10
    cts_vp.go_to(k0)
    tg = arco.tang[arco.indice_no_caminho(cts.numero(k0))]
    centro = cts.centro(k0)
    arco.canais["D"] = np.array([centro + t * tg - 3.0 * arco.up for t in np.linspace(-20, 20, 81)])
    tab._marcas_da_arcada(a)
    cts_vp.resize(500, 600)
    app.processEvents()
    tab.set_left_tool("canal_editar")
    onde = cts.no_corte(k0, arco.canais["D"])
    c = cts_vp.image_to_widget(__import__("PySide6.QtCore", fromlist=["QPointF"]).QPointF(*onde))
    ini = QPoint(int(c.x()), int(c.y()))
    orig = arco.canais["D"].copy()
    QTest.mousePress(cts_vp, Qt.LeftButton, Qt.NoModifier, ini)
    for k in range(1, 6):
        QTest.mouseMove(cts_vp, ini + QPoint(0, 6 * k))
    QTest.mouseRelease(cts_vp, Qt.LeftButton, Qt.NoModifier, ini + QPoint(0, 30))
    app.processEvents()
    novo = arco.canais["D"]
    dist = np.linalg.norm(novo - orig, axis=1)
    meio = len(orig) // 2
    assert dist[meio] > 1.0                                    # o ponto arrastado se moveu (mm)
    assert dist[0] < 0.05 and dist[-1] < 0.05                  # as pontas, longe, não mexem
    assert dist[meio] > dist[meio + 10] > dist[meio + 30]      # o efeito cai com a distância ao longo do canal
    dados = repo.get_app_setting(f"arcada.{a._arcada_uid}")
    assert np.allclose(np.array(dados["canais"]["D"]), novo, atol=1e-2)
    # clicar longe do canal não mexe em nada
    antes = arco.canais["D"].copy()
    QTest.mousePress(cts_vp, Qt.LeftButton, Qt.NoModifier, QPoint(10, 10))
    QTest.mouseMove(cts_vp, QPoint(40, 40))
    QTest.mouseRelease(cts_vp, Qt.LeftButton, Qt.NoModifier, QPoint(40, 40))
    assert np.allclose(arco.canais["D"], antes)
    w.close()


def test_gui_odonto_regioes_risco_atm_e_via_aerea(env, sample_dir, monkeypatch):
    """0.100.170: estruturas de risco avisam o implante e são gravadas; ATM abre o corte perpendicular;
    via aérea / seio / altura viram estruturas e texto de resultado."""
    from PySide6.QtWidgets import QMessageBox
    from ipe.imaging import dental_regioes as R
    from ipe.imaging.dental import CortesTransversais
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
    assert all(k in tab.tool_actions for k in ("regiao", "atm"))
    h, wd = a._img.pixels.shape
    pts = [a.pixel_to_patient(wd * fx, h * fy) for fx, fy in ((0.25, 0.7), (0.35, 0.4), (0.5, 0.3), (0.65, 0.4), (0.75, 0.7))]
    # aviso de que o cinza da CBCT não é HU: uma vez por série, ao abrir a arcada
    msgs = []
    tab.status_message.connect(msgs.append)
    monkeypatch.setattr(R, "parece_cbct", lambda *a_, **k_: True)
    assert tab.create_arch(a, np.array(pts)) is True
    assert any("Hounsfield" in m for m in msgs)
    n_avisos = sum("Hounsfield" in m for m in msgs)
    assert tab.create_arch(a, np.array(pts)) is True
    assert sum("Hounsfield" in m for m in msgs) == n_avisos
    cts_vp = next(v for v in tab._shown() if isinstance(v.mpr_plane, CortesTransversais))
    arco = a._arcada
    cts = cts_vp.mpr_plane
    k0 = cts.idx0 - 6
    cts_vp.go_to(k0)
    topo = cts.ponto3d(k0, cts.cols // 2, cts.rows // 2)
    # forame mentual a 3 mm do eixo do implante: alerta (margem 2 mm + raio 1,5 mm + Ø/2)
    tab.escolher_regiao("risco:Forame mentual")
    assert tab.regiao_clicada(cts_vp, topo + arco.tang[arco.indice_no_caminho(cts.numero(k0))] * 4.5 - arco.up * 5) is True
    assert len(arco.riscos) == 1
    assert tab.colocar_implante(cts_vp, topo, None) is True
    imp = arco.implantes[-1]
    tab.tamanho_de_implante(4.3, 11.5)
    assert (imp.diametro, imp.comprimento) == (4.3, 11.5)
    nome, d, margem = tab._risco_do_implante(arco, imp)
    assert nome == "Forame mentual" and margem == 2.0 and d < 10
    d_antes = d
    # o risco entra no texto do implante (quando o corte passa perto) e é gravado
    dados = repo.get_app_setting(f"arcada.{a._arcada_uid}")
    assert dados["riscos"] and dados["riscos"][0]["nome"] == "Forame mentual"
    arco.riscos.clear()
    assert tab.abrir_arcada_salva() is True
    assert len(a._arcada.riscos) == 1
    assert tab._risco_do_implante(a._arcada, a._arcada.implantes[-1])[1] == pytest.approx(d_antes, abs=0.05)
    tab.limpar_riscos()
    assert a._arcada.riscos == []
    # ATM: linha no axial vira corte perpendicular; fora do axial avisa
    p0, p1 = a.pixel_to_patient(wd * 0.3, h * 0.5), a.pixel_to_patient(wd * 0.45, h * 0.55)
    assert tab.atm_linha(a, p0, p1) is True
    assert a.oblique_targets
    # via aérea e seio: o cálculo é trocado por um resultado conhecido; o painel recebe as estruturas
    mascara = np.zeros((3, 6, 6), bool)
    mascara[:, 1:5, 1:5] = True
    monkeypatch.setattr(R, "segmentar_cavidade", lambda *a_, **k_: {"mascara": mascara, "offset": (0, 0, 0), "limiar": 1.0,
                                                                    "ar": 0.0, "tecido": 10.0, "vazou": False})
    assert tab.via_aerea(a, pts[0]) is True
    painel = tab._estruturas
    assert any(e.nome == "Via aérea" for e in painel.estruturas)
    assert "Via aérea" in tab.ultimo_relatorio_odonto and "mL" in tab.ultimo_relatorio_odonto
    assert "não é HU" in tab.ultimo_relatorio_odonto
    monkeypatch.setattr(R, "analisar_seio", lambda *a_, **k_: {"ar": mascara, "mucosa": mascara.copy(), "offset": (0, 0, 0),
                                                              "volume_ar_ml": 5.0, "volume_mucosa_ml": 2.0, "velamento_pct": 28.0,
                                                              "espessamento_max_mm": 6.0, "vazou": False, "limiar": 1.0})
    assert tab.seio_maxilar(a, pts[0]) is True
    assert any("Seio" in e.nome for e in painel.estruturas)
    assert "Seio maxilar" in tab.ultimo_relatorio_odonto
    assert tab.copiar_relatorio_odonto() is True
    w.close()
