"""0.100.178: marcas na barra de posição, ferramentas de apresentação, tarja, ROI propagada e medidas ortopédicas."""
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ipe.core.config import Settings
from ipe.imaging import overlays as O
from ipe.importer.scanner import Importer


@pytest.fixture()
def viewer(env, sample_dir):
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    app = QApplication.instance() or QApplication([])
    from ipe.ui.main_window import MainWindow
    w = MainWindow(paths, Settings(paths.settings_file))
    w.resize(1400, 850)
    w.show()
    yield app, w
    w.close()


def _open(w, acc):
    w.handle_external({"accession": acc})
    tab = w.all_viewer_tabs()[-1]
    tab.set_layout(1, 1)
    QApplication.processEvents()
    return tab, tab.viewports[0]


def _w(vp, x, y):
    return vp.image_to_widget(QPointF(x, y)).toPoint()


def _drag(vp, a, b, steps=6):
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, a)
    for i in range(1, steps + 1):
        QTest.mouseMove(vp, a + (b - a) * i / steps)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, b)


def _pintar(vp):
    vp.repaint()
    QApplication.processEvents()


# ------------------------------------------------------------------ 1. marcas na barra de posição
def test_marcas_na_barra_e_setas(viewer):
    app, w = viewer
    tab, vp = _open(w, "ACC1001")
    f5 = vp.frames[5]
    vp.key_frames.add((f5.sop_uid, f5.frame_index))
    tab.set_left_tool("measure")
    vp.go_to(10)
    _drag(vp, _w(vp, 20, 20), _w(vp, 80, 20))
    f20 = vp.frames[20]
    o = O.OverlayObject(key="x", source="CAD", label="teste")
    o.by_frame[(f20.sop_uid, f20.frame_index)] = [O.Graphic("point", [(30, 30)])]
    vp.overlays = [o]
    marcas = vp.marcas_da_serie()
    assert marcas == {5: {"chave"}, 10: {"medida"}, 20: {"ia"}}
    vp.go_to(0)
    tab.actions_by_id["marca.next"].trigger()
    assert vp.index == 5
    tab.actions_by_id["marca.next"].trigger()
    assert vp.index == 10
    tab.actions_by_id["marca.next"].trigger()
    assert vp.index == 20
    tab.actions_by_id["marca.next"].trigger()          # dá a volta
    assert vp.index == 5
    tab.actions_by_id["marca.prev"].trigger()
    assert vp.index == 20
    # ▼ e ▲ na barra
    _pintar(vp)
    assert "marca_prox" in vp._hotspots and "marca_ant" in vp._hotspots
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, vp._hotspots["marca_prox"].center().toPoint())
    assert vp.index == 5
    _pintar(vp)
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, vp._hotspots["marca_ant"].center().toPoint())
    assert vp.index == 20
    # objeto desligado no Overlay não marca
    o.enabled = False
    assert 20 not in vp.marcas_da_serie()


def test_sem_marcas_sem_setas(viewer):
    app, w = viewer
    tab, vp = _open(w, "ACC1001")
    vp.key_frames.clear()
    vp.overlays = []
    _pintar(vp)
    assert vp.marcas_da_serie() == {}
    assert "marca_prox" not in vp._hotspots
    assert vp.go_to_marca(1) is False


# ------------------------------------------------------------------ 2. apresentação
def test_laser_traco_e_seta_somem(viewer, monkeypatch):
    from ipe.ui.viewer import apresentacao as AP
    app, w = viewer
    tab, vp = _open(w, "ACC1001")
    n_medidas = len(vp.annotations)
    agora = [1000.0]
    monkeypatch.setattr(AP.time, "monotonic", lambda: agora[0])
    for tool in ("traco", "seta_temp", "laser"):
        tab.set_left_tool(tool)
        _drag(vp, _w(vp, 20, 20), _w(vp, 90, 70))
    assert [i["tipo"] for i in vp._efemeros] == ["traco", "seta", "laser"]
    assert len(vp._efemeros[1]["pts"]) == 2                 # a seta guarda cauda e ponta
    assert len(vp.annotations) == n_medidas                  # não vira medida
    _pintar(vp)                                              # desenha sem erro
    vp._ap_tique()
    assert len(vp._efemeros) == 3
    agora[0] += AP.FICA_S + AP.DESBOTA_S + 0.1                # passou o tempo: tudo some
    vp._ap_tique()
    assert vp._efemeros == [] and not vp._ap_timer.isActive()
    # Esc apaga na hora
    tab.set_left_tool("traco")
    _drag(vp, _w(vp, 20, 20), _w(vp, 60, 60))
    assert vp._efemeros
    vp.escape()
    assert vp._efemeros == []
    # a cor é preferência
    w.settings.set("apresentacao.cor", "azul")
    tab.set_left_tool("seta_temp")
    _drag(vp, _w(vp, 20, 20), _w(vp, 60, 60))
    assert vp._efemeros[-1]["cor"] == "azul"
    assert "tool.laser" in tab.actions_by_id and tab.actions_by_id["tool.laser"].shortcut().toString() == "L"


# ------------------------------------------------------------------ 3. tarja
def test_tarja_na_tela_na_serie_e_na_saida(viewer, tmp_path):
    import numpy as np
    import pydicom
    from ipe.exporter import tarjas as T
    from ipe.exporter.anonymize import AnonOptions, anonymize
    from ipe.imaging import measure as M
    app, w = viewer
    tab, vp = _open(w, "ACC1001")
    vp.go_to(3)
    tab.set_left_tool("tarja")
    _drag(vp, _w(vp, 2, 2), _w(vp, 40, 12))
    t = next(a for a in vp.annotations if a.kind == "tarja")
    assert t.done and t.meta["escopo"] == "serie" and t.meta["tam"]
    assert vp.annotated_indices() == [] and M.e_rascunho(t)      # não é medida: não sai no SR/laudo/GSPS
    vp.go_to(7)                                                   # vale na série toda
    assert vp.tarjas_do_quadro() == [t]
    _pintar(vp)
    vp.trocar_escopo_da_tarja(t)
    assert t.meta["escopo"] == "imagem" and vp.tarjas_do_quadro() == []
    vp.go_to(3)
    assert vp.tarjas_do_quadro() == [t]
    vp.trocar_escopo_da_tarja(t)
    # na saída anonimizada, os pixels debaixo da tarja viram preto (a fonte é o banco do programa)
    T._CACHE.clear()
    f = vp.frames[7]
    path = next(r["path"] for r in w.repo.instances_for_series(vp.series_uid) if r["sop_uid"] == f.sop_uid)
    ds = pydicom.dcmread(path)
    antes = ds.pixel_array.copy()
    anonymize(ds, AnonOptions(enabled=True), 1, "sal")
    depois = ds.pixel_array
    (xa, ya), (xb, yb) = t.points
    x0, x1 = sorted((int(xa), int(round(xb))))
    y0, y1 = sorted((int(ya), int(round(yb))))
    assert np.all(depois[y0 + 1:y1, x0 + 1:x1] == 0)
    assert np.array_equal(depois[y1 + 3:, :], antes[y1 + 3:, :])   # fora da tarja nada muda


def test_tarja_retangulos_por_escopo():
    from ipe.exporter.tarjas import retangulos
    ts = [{"sop": "A", "frame": 0, "pts": [(5, 5), (2, 1)], "escopo": "imagem", "tam": (10, 10)},
          {"sop": "", "frame": 0, "pts": [(0, 0), (3, 3)], "escopo": "serie", "tam": (10, 10)},
          {"sop": "", "frame": 0, "pts": [(0, 0), (3, 3)], "escopo": "serie", "tam": (20, 20)}]
    assert retangulos(ts, "A", 10, 10, 1) == {0: [(2, 1, 6, 6), (0, 0, 4, 4)]}
    assert retangulos(ts, "B", 10, 10, 2) == {0: [(0, 0, 4, 4)], 1: [(0, 0, 4, 4)]}


# ------------------------------------------------------------------ 4. ROI propagada
def test_roi_propagada_acompanha_e_para(viewer):
    app, w = viewer
    tab, vp = _open(w, "ACC1001")
    tab.set_layout(1, 2)
    QApplication.processEvents()
    a, b = tab.viewports[0], tab.viewports[1]
    if b.series_uid != a.series_uid:              # o 1×2 pode trazer um MPR: põe a mesma série nos dois
        tab.load_series_into(b, a.series_uid)
    b.go_to(a.index)
    QApplication.processEvents()
    tab.set_left_tool("ellipse")
    _drag(a, _w(a, 20, 20), _w(a, 50, 40))
    roi = next(x for x in a.annotations if x.kind == "ellipse")
    tab.propagar_roi(a, roi)
    copias = [x for x in b.annotations if (x.meta or {}).get("propagada")]
    assert len(copias) == 1
    c0 = copias[0]
    assert abs(c0.points[0][0] - 20) < 1.5 and abs(c0.points[1][1] - 40) < 1.5
    # mexer na origem refaz a cópia no outro quadro
    roi.points = [(30.0, 30.0), (70.0, 60.0)]
    a._store("save", roi)
    copias = [x for x in b.annotations if (x.meta or {}).get("propagada")]
    assert len(copias) == 1 and copias[0] is not c0 and c0 not in b.annotations
    assert abs(copias[0].points[1][0] - 70) < 1.5
    assert tab.propagacao_ativa(roi)
    # apagar a origem para a propagação; as cópias ficam
    a.delete_annotation(roi)
    assert not tab.propagacao_ativa()
    assert copias[0] in b.annotations


# ------------------------------------------------------------------ 5. ortopedia (pontos guiados)
def _clique(vp, x, y):
    pt = _w(vp, x, y)
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, pt)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, pt)


def test_ortopedia_por_cliques_e_tttg_entre_cortes(viewer):
    app, w = viewer
    tab, vp = _open(w, "ACC1001")
    assert "Ortopedia" in [a.text() for a in tab.measure_menu.actions()]
    tab.set_left_tool("arco_pe")
    assert tab.measure_button.defaultAction() is tab.tool_actions["arco_pe"]
    for x, y in ((5, 50), (20, 40), (30, 30), (60, 50)):
        _clique(vp, x, y)
    _pintar(vp)
    arco = [a for a in vp.annotations if a.kind == "arco_pe"]
    assert len(arco) == 1 and arco[0].done and len(arco[0].points) == 4
    # TT-TG: três pontos num corte, o TT dois cortes abaixo
    tab.set_left_tool("tttg")
    i0 = vp.index
    for x, y in ((10, 60), (60, 60), (35, 30)):
        _clique(vp, x, y)
    vp.go_to(i0 + 2)
    QApplication.processEvents()
    _clique(vp, 47, 40)
    tt = [a for a in vp.annotations if a.kind == "tttg"]
    assert len(tt) == 1 and tt[0].done and tt[0].frame_key == vp.frame_key()
    rs, cs = vp.measure_spacing() or (1.0, 1.0)
    assert M_labels(tt[0], vp)[0].startswith("TT-TG")


def M_labels(a, vp):
    from ipe.imaging import measure as M
    return M.labels(a, None, vp.measure_spacing())


# ------------------------------------------------------------------ barra configurável e aviso de cortes
def test_barra_configuravel_tamanho_e_icones(viewer):
    app, w = viewer
    tab, vp = _open(w, "ACC1001")
    itens = dict(tab.itens_da_barra())
    assert len(itens) > 10
    alvo = next(i for i, n in itens.items() if n == "Pan")
    acao = next(x[2] for x in tab._itens_barra if x[0] == alvo)
    assert acao.isVisible()
    tab.mudar_barra(escondidos={alvo})
    assert not acao.isVisible() and tab.settings.get("viewer.barra_escondidos") == [alvo]
    tab.mudar_barra(escondidos=set(itens))
    assert not any(x[2].isVisible() for x in tab._itens_barra)
    tab.mudar_barra(escondidos=set())
    assert acao.isVisible()
    tab.mudar_barra(tamanho="grande")
    assert tab.toolbar.iconSize().width() == 36
    tab.mudar_barra(tamanho="pequeno")
    assert tab.toolbar.iconSize().width() == 18


def test_aviso_de_cortes_pulados_pode_sair(viewer):
    app, w = viewer
    tab, vp = _open(w, "ACC1001")
    import time
    vp._pulados = (3, time.monotonic())
    assert vp.cortes_pulados() == 3
    tab.settings.set("viewer.aviso_cortes_pulados", False)
    _pintar(vp)                                   # não desenha nem quebra
    tab.settings.set("viewer.aviso_cortes_pulados", True)
