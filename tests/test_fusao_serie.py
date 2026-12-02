"""0.100.148: série de fusão pronta e compressão quase sem perda dos casos."""
import numpy as np

from test_3d_fusion import vol  # noqa: F401
from test_pacote_casos import pacote  # noqa: F401
from test_pet_onco import janela  # noqa: F401


def test_compor_serie(vol, env, sample_dir):  # noqa: F811
    from ipe.imaging.fusion import Fusion
    from ipe.imaging.fusao_serie import compor_serie
    paths, db, repo = env
    uid = repo.find_study_uids(accession="ACC1001")[0]
    s = repo.series_for_study(uid)[0]
    insts = repo.instances_for_series(s.series_uid)
    fu = Fusion(vol, "CT", cmap="hot", alpha=0.6)
    itens = compor_serie(fu, insts[:5])
    assert itens and itens[0][0].ndim == 3 and itens[0][0].shape[2] == 3 and itens[0][0].dtype == np.uint8


def test_quase_sem_perda():
    from ipe.central import envio
    rng = np.random.default_rng(1)
    y, x = np.mgrid[0:256, 0:256]
    arr = (1000 + 800 * np.sin(x / 20.) * np.cos(y / 17.) + rng.normal(0, 3, (256, 256))).astype(np.uint16)
    sem = envio.codificar(arr, "htj2k")
    perto = envio.codificar_quase(arr, 5e-4, 12)
    assert perto is not None and perto[1] == envio.HTJ2K_PERDA and len(perto[0]) < len(sem[0])
    import imagecodecs
    volta = imagecodecs.htj2k_decode(perto[0]).reshape(arr.shape)
    assert np.abs(volta.astype(int) - arr.astype(int)).max() <= 6
    rgb = np.repeat((arr[..., None] // 16).astype(np.uint8), 3, 2)
    c = envio.codificar_cor(rgb)
    assert c is not None and len(c[0]) < rgb.nbytes


def test_pacote_usa_perda_minima(pacote):
    _repo, _lid, destino, _r, _x = pacote
    tipos = set()
    for f in (destino / "casos" / "dw").rglob("frames/*"):
        cab = f.read_bytes()[:200].decode("latin-1")
        tipos.add(cab.split("transfer-syntax=")[1].split("\r")[0])
    assert tipos <= {"1.2.840.10008.1.2.4.203", "1.2.840.10008.1.2.4.202", "1.2.840.10008.1.2.1"}, tipos
    print("sintaxes no pacote:", tipos)


def test_serie_rgb_no_navegador(env, sample_dir, tmp_path):
    """Uma série de fusão (RGB) no caso: comprimida em HTJ2K e aberta de verdade no navegador."""
    import functools
    import threading
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    import pytest
    pw = pytest.importorskip("playwright.sync_api")
    from test_web_mpr import _esperar

    from ipe.casos import pacote as PC
    from ipe.imaging.derived import save_secondary_capture_stack
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    estudos = sorted(repo.search_studies(), key=lambda r: r.study_date)
    a = estudos[0].study_uid
    s0 = repo.series_for_study(a)[0]
    insts = repo.instances_for_series(s0.series_uid)[:4]
    y, x = np.mgrid[0:200, 0:200]
    itens = []
    for k, i in enumerate(insts):
        g = (100 + 50 * np.sin(x / 15. + k)).astype(np.uint8)
        rgb = np.stack([g, g, g], -1)
        rgb[(x - 100) ** 2 + (y - 90) ** 2 < 30 ** 2] = [255, 180, 0]
        itens.append((rgb, i["path"]))
    save_secondary_capture_stack(itens, db, paths.storage, "FUSAO TESTE", series_number=992)
    lid = repo.create_case_list("Fusão")
    repo.add_to_case_list(lid, a, friendly_name="Caso com fusão")
    destino = tmp_path / "pacote"
    PC.exportar(repo, lid, destino, settings=None)
    sint = set()
    for f in (destino / "casos" / "dw").rglob("frames/*"):
        sint.add(f.read_bytes()[:200].decode("latin-1").split("transfer-syntax=")[1].split("\r")[0])
    assert "1.2.840.10008.1.2.4.202" in sint

    class Quieto(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quieto, directory=str(destino.parent)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    erros = []
    try:
        with pw.sync_playwright() as p:
            b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            pg = b.new_page(viewport={"width": 1920, "height": 1080})
            pg.on("pageerror", lambda e: erros.append(str(e)))
            pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/pacote/")
            pg.wait_for_selector(".cartao-caso")
            pg.click(".cartao-caso")
            assert _esperar(lambda: pg.locator(".painel-caso").count() > 0, 30)
            pg.locator(".tira .series button.serie", has_text="FUSAO TESTE").first.click()
            assert _esperar(lambda: pg.evaluate(
                "() => { const v = window.__ipeGrade.viewport(0); const d = v && v.getImageData && v.getImageData();"
                " return !!d && !!d.scalarData && d.scalarData.length > 0 && v.getCurrentImageId().length > 0; }"), 30)
            n = pg.evaluate("() => window.__ipeGrade.viewport(0).getImageData().dimensions.join('x')")
            assert n.startswith("200x200"), n
            b.close()
    finally:
        srv.shutdown()
    assert not erros, erros


def test_salvar_giro_na_tela(janela):  # noqa: F811
    app, w, repo, st = janela
    w.handle_external({"accession": "PET001"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    assert tab.leitura_pet()
    for _ in range(10):
        app.processEvents()
    v3 = [v for v in tab._shown() if getattr(v, "render3d", None) is not None][-1]
    v3.render3d.cine(False)
    tab.active = v3
    antes = len(repo.series_for_study(st))
    quadros = v3.render3d.quadros_giro(6)
    assert len(quadros) == 6 and quadros[0].ndim == 3 and quadros[0].shape[2] == 3
    tab.salvar_giro_serie(6)
    for _ in range(10):
        app.processEvents()
    novas = [s for s in repo.series_for_study(st) if (s.description or "").startswith("Giro 3D")]
    assert len(repo.series_for_study(st)) == antes + 1 and novas and novas[0].num_images == 6


def test_janela_do_pet_separada(janela):  # noqa: F811
    app, w, repo, st = janela
    w.handle_external({"accession": "PET001"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    vp = tab.viewports[0]
    pt = tab.series_da_leitura_pet()[1]
    fu = tab.set_fusion(vp, pt)
    assert fu is not None
    lo, hi = fu.lo, fu.hi
    wl0 = (vp.state.width, vp.state.level)
    fu.arrastar_janela(30, 0)
    assert fu.hi - fu.lo > hi - lo and (vp.state.width, vp.state.level) == wl0
    fu.set_janela(0, 10)
    assert (fu.lo, fu.hi) == (0.0, 10.0) or fu.suv is None
    assert "–" in fu.janela_texto()
    linhas = vp._text_lines()["bl"]
    assert any(h == "wl_fusao" and t.startswith("Fusão:") and "–" in t for t, h in linhas), linhas


def test_protocolo_pet_ct_de_fabrica(janela):  # noqa: F811
    from ipe.ui.viewer import etapas as ET
    from ipe.ui.viewer import hanging as H
    cands = [("a", {"PET", "ZMODPT", "AC"}, "PET AC"), ("b", {"PET", "NAC", "ZMODPT"}, "PET NAC"),
             ("t", {"TOPOGRAMA", "ZMODCT"}, "TOPOGRAMA"), ("c", {"CORPO", "ZMODCT"}, "CORPO")]
    tam = {"a": 300, "b": 300, "t": 2, "c": 400}
    assert H.escolher_serie("mod:CT", cands, set(), tam) == "c"
    assert H.escolher_serie("mod:PT AC|mod:PT", cands, set(), tam) == "a"
    assert H.escolher_serie("mod:PT NAC", cands, set(), tam) == "b"
    q = H.quadro({"series": "x", "fusao": " mod:PT ", "fusao_alfa": "300"})
    assert q["fusao"] == "mod:PT" and q["fusao_alfa"] == 100 and "fusão" in H.descrever_quadro(q)
    app, w, repo, st = janela
    proto = next(p for p in H.DEFAULT_PROTOCOLS if p["name"] == "PET/CT")
    assert H.find_protocol(None, {"PT", "CT"}, "PET CT TORAX") is not None
    w.handle_external({"accession": "PET001"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    assert ET.iniciar(tab, proto)               # só há PET: os quadros sem série avisam e o resto monta
    for _ in range(10):
        app.processEvents()
    assert any(v.frames for v in tab._shown())
    for i in range(1, len(proto["steps"])):
        ET.aplicar_etapa(tab, i)
        app.processEvents()


def test_arrastar_na_zona_do_pet(janela):  # noqa: F811
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    app, w, repo, st = janela
    w.handle_external({"accession": "PET001"})
    tab = w.tabs.currentWidget()
    app.processEvents()
    vp = tab.viewports[0]
    fu = tab.set_fusion(vp, tab.series_da_leitura_pet()[1])
    for _ in range(5):
        app.processEvents()
    vp.grab()
    r = vp._hotspots["wl_fusao"]
    wl0, (lo, hi) = (vp.state.width, vp.state.level), (fu.lo, fu.hi)
    c = QPoint(int(r.center().x()), int(r.center().y()))
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, c)
    QTest.mouseMove(vp, c + QPoint(40, -20))
    QTest.mouseMove(vp, c + QPoint(80, -40))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, c + QPoint(80, -40))
    assert (vp.state.width, vp.state.level) == wl0
    assert (fu.lo, fu.hi) != (lo, hi)


def test_ultrassom_jpeg_ybr_nao_converte_duas_vezes(tmp_path):
    """Samsung US: JPEG com PhotometricInterpretation YBR. O pydicom já entrega RGB; converter de novo = verde/magenta."""
    import io

    import pydicom
    from PIL import Image
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.encaps import encapsulate
    from pydicom.uid import JPEGBaseline8Bit, generate_uid

    from ipe.imaging.series import Frame, read_frame
    y, x = np.mgrid[0:128, 0:128]
    rgb = np.stack([(x * 2) % 256, (y * 2) % 256, np.full_like(x, 90)], -1).astype(np.uint8)
    rgb[40:80, 40:80] = [200, 60, 60]
    for pi, sub in (("YBR_FULL_422", 2), ("YBR_FULL", 0)):
        buf = io.BytesIO()
        Image.fromarray(rgb).save(buf, "JPEG", quality=95, subsampling=sub)
        ds = Dataset()
        ds.file_meta = FileMetaDataset()
        ds.file_meta.TransferSyntaxUID = JPEGBaseline8Bit
        ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.6.1"
        ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
        ds.SOPClassUID, ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPClassUID, ds.file_meta.MediaStorageSOPInstanceUID
        ds.Modality, ds.Rows, ds.Columns, ds.SamplesPerPixel = "US", 128, 128, 3
        ds.PhotometricInterpretation, ds.PlanarConfiguration = pi, 0
        ds.BitsAllocated = ds.BitsStored = 8
        ds.HighBit, ds.PixelRepresentation = 7, 0
        ds.PixelData = encapsulate([buf.getvalue()])
        ds["PixelData"].is_undefined_length = True
        p = tmp_path / f"{pi}.dcm"
        ds.save_as(str(p), enforce_file_format=True)
        out = read_frame(Frame(str(p), 0, str(ds.SOPInstanceUID), 1)).pixels
        assert np.abs(out.astype(int) - rgb).mean() < 4, pi
    # YBR nativo: o pydicom também já entrega RGB
    nat = Dataset()
    nat.file_meta = FileMetaDataset()
    nat.file_meta.TransferSyntaxUID = pydicom.uid.ExplicitVRLittleEndian
    nat.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.6.1"
    nat.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    nat.SOPClassUID, nat.SOPInstanceUID = nat.file_meta.MediaStorageSOPClassUID, nat.file_meta.MediaStorageSOPInstanceUID
    nat.Modality, nat.Rows, nat.Columns, nat.SamplesPerPixel = "US", 128, 128, 3
    nat.PhotometricInterpretation, nat.PlanarConfiguration = "YBR_FULL", 0
    nat.BitsAllocated = nat.BitsStored = 8
    nat.HighBit, nat.PixelRepresentation = 7, 0
    from pydicom.pixels import convert_color_space
    nat.PixelData = convert_color_space(rgb, "RGB", "YBR_FULL").tobytes()
    q = tmp_path / "nat.dcm"
    nat.save_as(str(q), enforce_file_format=True)
    out = read_frame(Frame(str(q), 0, str(nat.SOPInstanceUID), 1)).pixels
    assert np.abs(out.astype(int) - rgb).mean() < 4


def _us_ybr_jpeg(tmp_path, nome, rgb):
    import io

    from PIL import Image
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.encaps import encapsulate
    from pydicom.uid import JPEGBaseline8Bit, generate_uid
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "JPEG", quality=95, subsampling=2)
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = JPEGBaseline8Bit
    ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.6.1"
    ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    ds.SOPClassUID, ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPClassUID, ds.file_meta.MediaStorageSOPInstanceUID
    ds.Modality, ds.Rows, ds.Columns, ds.SamplesPerPixel = "US", rgb.shape[0], rgb.shape[1], 3
    ds.PhotometricInterpretation, ds.PlanarConfiguration = "YBR_FULL_422", 0
    ds.BitsAllocated = ds.BitsStored = 8
    ds.HighBit, ds.PixelRepresentation = 7, 0
    ds.PixelData = encapsulate([buf.getvalue()])
    ds["PixelData"].is_undefined_length = True
    p = tmp_path / nome
    ds.save_as(str(p), enforce_file_format=True)
    return p, str(ds.SOPInstanceUID)


def test_ultrassom_modo_b_em_cor_vira_cinza_e_aceita_cores_e_janela(tmp_path):
    """US só em modo B gravado em YBR/RGB vira 1 canal (janela, inversão e tabela de cores); com Doppler continua RGB."""
    from ipe.imaging.series import Frame, read_frame
    from ipe.imaging.windowing import to_display
    y, x = np.mgrid[0:128, 0:128]
    cinza = ((x + y) % 256).astype(np.uint8)
    rgb = np.stack([cinza] * 3, -1)
    p, uid = _us_ybr_jpeg(tmp_path, "b.dcm", rgb)
    img = read_frame(Frame(str(p), 0, uid, 1))
    assert not img.is_color and img.pixels.ndim == 2
    assert np.abs(img.pixels - cinza).mean() < 4
    w, l = img.window
    assert to_display(img, w, l, cmap="hot").ndim == 3          # a tabela de cores se aplica
    dop = rgb.copy()
    dop[20:70, 20:70] = [220, 30, 30]                              # Doppler: bem mais de 0,1% dos pixels
    p2, uid2 = _us_ybr_jpeg(tmp_path, "d.dcm", dop)
    assert read_frame(Frame(str(p2), 0, uid2, 1)).is_color
