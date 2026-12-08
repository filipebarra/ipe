"""0.100.178: no Ipê Web — marcas na barra de posição (imagem-chave, medida), ferramentas de apresentação, tarja,
ROI propagada, medidas ortopédicas e a barra de ícones configurável pelo botão direito."""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from ipe.central import web as WEB  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from _web_ui import ferramenta, menu  # noqa: E402

pytestmark = pytest.mark.skipif(not WEB.site_instalado(), reason="o site (web_dist) não foi construído")

PX = 0.5
N = 5


@pytest.fixture()
def servidor(env, tmp_path):
    from pydicom.uid import generate_uid

    from ipe.auth.backend import LocalAuth
    from ipe.central.server import CentralServer
    from ipe.core.sample_data import _base, _mono, _save
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    pat = {"name": "EXTRAS^TESTE", "id": "EXT1", "birth": "19700101", "sex": "F"}
    st = {"uid": generate_uid(), "date": "20261208", "accession": "EXTCT", "description": "TC JOELHO", "for": generate_uid()}
    sops = {}
    for num, desc in ((2, "AX A"), (3, "AX B")):
        se = {"uid": generate_uid(), "number": num, "description": desc}
        sops[desc] = (se["uid"], [])
        for z in range(N):
            ds = _base("1.2.840.10008.5.1.4.1.1.2", pat, st, se, "CT")
            ds.ImagePositionPatient, ds.ImageOrientationPatient = [0, 0, 2.0 * z], [1, 0, 0, 0, 1, 0]
            ds.PixelSpacing, ds.SliceThickness, ds.InstanceNumber = [PX, PX], 2.0, z + 1
            ds.RescaleSlope, ds.RescaleIntercept, ds.WindowCenter, ds.WindowWidth = 1, 0, 100, 400
            a = np.zeros((128, 128), np.int16)
            a[30:90, 40:100] = 100 + 20 * z + (50 if num == 3 else 0)
            _mono(ds, a, signed=True)
            _save(ds, tmp_path / "d")
            sops[desc][1].append(str(ds.SOPInstanceUID))
    Importer(db, paths.storage).import_paths([tmp_path / "d"])
    LocalAuth(repo).create_first_admin("admin", "Administrador", "admin123")
    srv = CentralServer(db, repo, paths.storage, port=0, host="127.0.0.1")
    srv.start()
    yield repo, srv, st["uid"], sops
    srv.stop()


def _esperar(cond, segundos=20):
    fim = time.time() + segundos
    while time.time() < fim:
        try:
            if cond():
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.2)
    return False


def _abrir(pg, srv):
    pg.goto(f"http://127.0.0.1:{srv.port}/web/")
    if pg.locator("#usuario").count():
        pg.fill("#usuario", "admin")
        pg.fill("#senha", "admin123")
        pg.click("button[type=submit]")
    pg.wait_for_selector("table.lista tbody tr")
    pg.locator("table.lista tbody tr", has_text="TC JOELHO").first.dblclick()
    pg.wait_for_selector(".quadro canvas")
    assert _esperar(lambda: pg.evaluate("""() => [0, 1].every((i) => { const vp = window.__ipeGrade.viewport(i);
        const im = vp && vp.getCornerstoneImage && vp.getCornerstoneImage(); return !!(im && im.imageQualityStatus >= 8); })"""))


def _tela(pg, x, y, i=0):
    c = pg.evaluate(f"""() => {{ const vp = window.__ipeGrade.viewport({i});
        const id = vp.getCurrentImageId(); const m = window.__ipeCs.imageToWorldCoords(id, [{x}, {y}]);
        return vp.worldToCanvas(m); }}""")
    b = pg.locator(".quadro .tela").nth(i).bounding_box()
    return b["x"] + c[0], b["y"] + c[1]


def _arrastar(pg, a, b, i=0):
    ini, fim = np.array(_tela(pg, *a, i=i)), np.array(_tela(pg, *b, i=i))
    pg.mouse.move(*ini)
    time.sleep(0.1)
    pg.mouse.down()
    for t in np.linspace(0.1, 1.0, 8):
        pg.mouse.move(*(ini * (1 - t) + fim * t))
        time.sleep(0.03)
    time.sleep(0.1)
    pg.mouse.up()
    time.sleep(0.2)


def _clique(pg, x, y, i=0):
    pg.mouse.click(*_tela(pg, x, y, i=i))
    time.sleep(0.1)


def _ir(pg, n, i=0):
    pg.evaluate(f"async () => {{ await window.__ipeGrade.viewport({i}).setImageIdIndex({n}); }}")
    assert _esperar(lambda: pg.evaluate(f"() => window.__ipeGrade.viewport({i}).getCurrentImageIdIndex()") == n)
    time.sleep(0.2)


def _indice(pg, i=0):
    return pg.evaluate(f"() => window.__ipeGrade.viewport({i}).getCurrentImageIdIndex()")


def test_extras_no_web(servidor):
    repo, srv, study, sops = servidor
    serie_a, _ = sops["AX A"]
    serie_b, _ = sops["AX B"]
    pw = pytest.importorskip("playwright.sync_api")
    erros = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        pg = b.new_page(viewport={"width": 1500, "height": 900})
        pg.on("pageerror", lambda e: erros.append(str(e)))
        _abrir(pg, srv)
        assert pg.locator(".quadro").count() == 2
        # ---------- 1. barra de posição: sem marca, sem setas; imagem-chave marca e as setas pulam
        assert _esperar(lambda: pg.locator(".quadro").nth(0).locator(".posbar .trilho-pos").count() == 1)
        assert pg.locator(".quadro").nth(0).locator(".seta-pos").count() == 0
        _ir(pg, 2)
        if serie_a not in pg.evaluate("() => window.__ipeGrade.viewport(0).getCurrentImageId()"):
            serie_a, serie_b = serie_b, serie_a
        pg.evaluate("async () => { const vp = window.__ipeGrade.viewport(0); await window.__ipeExtras.alternarChave(vp.getCurrentImageId()); }")
        assert _esperar(lambda: len(repo.key_image_set(study)) == 1)
        assert _esperar(lambda: pg.locator(".quadro").nth(0).locator(".marca-pos.chave").count() == 1)
        assert pg.locator(".quadro").nth(0).locator(".seta-pos").count() == 2
        _ir(pg, 4)
        pg.locator(".quadro").nth(0).locator(".seta-pos").first.dispatch_event("mousedown")
        assert _esperar(lambda: _indice(pg) == 2)
        # ---------- 3. tarja: arrastar grava no banco (série toda) e pinta de preto
        ferramenta(pg, "tarja")
        _arrastar(pg, (10, 10), (50, 25))
        assert _esperar(lambda: any(r["kind"] == "tarja" for r in repo.annotations_for_series([serie_a])))
        t = next(r for r in repo.annotations_for_series([serie_a]) if r["kind"] == "tarja")
        d = json.loads(t["data"])
        assert np.allclose(d["points"], [[10, 10], [50, 25]], atol=0.8) and d["meta"]["escopo"] == "serie"
        assert d["meta"]["tam"] == [128, 128]
        # a da série vale nas outras imagens do mesmo tamanho
        _ir(pg, 0)
        assert _esperar(lambda: int(pg.locator(".quadro").nth(0).locator("canvas.camada-extra").get_attribute("data-desenhados") or 0) >= 1)
        # ---------- 5. TT-TG: três pontos num corte, o TT em outro
        ferramenta(pg, "tttg")
        _ir(pg, 1)
        for x, y in ((40, 80), (100, 80), (70, 50)):
            _clique(pg, x, y)
        _ir(pg, 3)
        _clique(pg, 82, 60)
        assert _esperar(lambda: any(r["kind"] == "tttg" for r in repo.annotations_for_series([serie_a])))
        r = next(r for r in repo.annotations_for_series([serie_a]) if r["kind"] == "tttg")
        assert r["sop_uid"] == pg.evaluate("() => window.__ipeGrade.viewport(0).getCurrentImageId()").split("/instances/")[1].split("/")[0]
        pts = json.loads(r["data"])["points"]
        assert len(pts) == 4
        from ipe.imaging import ortopedia as OR
        v = OR.calcular("tttg", pts, (PX, PX))["tttg_mm"]
        assert abs(v - 12 * PX) < 1.0, v                      # 12 px na direção da linha condilar
        # a medida ortopédica conta como marca na barra
        assert _esperar(lambda: pg.locator(".quadro").nth(0).locator(".marca-pos.medida").count() >= 1)
        # ---------- 2. apresentação: o laser e o traço somem sozinhos (não vão para o banco)
        antes = len(repo.annotations_for_series([serie_a]))
        ferramenta(pg, "traco")
        _arrastar(pg, (20, 100), (100, 110))
        assert pg.evaluate("() => window.__ipeExtras.efemeros.length") == 1
        ferramenta(pg, "laser")
        _arrastar(pg, (60, 60), (70, 70))
        assert _esperar(lambda: pg.evaluate("() => window.__ipeExtras.efemeros.length") == 0, 8)
        assert len(repo.annotations_for_series([serie_a])) == antes
        # ---------- 4. ROI propagada: o outro quadro recebe a cópia, que acompanha a de origem
        ferramenta(pg, "elipse")
        _ir(pg, 2)
        _ir(pg, 0, i=1)
        _arrastar(pg, (55, 55), (75, 75))
        assert _esperar(lambda: any(r["kind"] == "ellipse" for r in repo.annotations_for_series([serie_a])))
        # com 2 quadros (linhas de referência ligadas); clica na alça da direita, onde o Cornerstone a desenhou
        alcas = pg.evaluate("() => window.__ipeMed.alcas(document.querySelectorAll('.quadro .tela')[0])")
        direita = max(alcas, key=lambda q: q[0])
        pg.mouse.click(*direita, button="right")
        assert _esperar(lambda: "ROI" in pg.inner_text(".menu .menu-titulo"))
        menu(pg, "Propagar esta ROI")
        assert _esperar(lambda: any(r["kind"] == "ellipse" for r in repo.annotations_for_series([serie_b])))
        cp = next(r for r in repo.annotations_for_series([serie_b]) if r["kind"] == "ellipse")
        assert json.loads(cp["data"])["meta"].get("propagada") is True
        assert _esperar(lambda: _indice(pg, 1) == 2)               # o outro quadro foi ao mesmo corte
        ferramenta(pg, "elipse")
        pg.mouse.move(*direita)                                # mexer na alça da direita
        pg.mouse.down()
        for k in range(1, 9):
            pg.mouse.move(direita[0] + 18 * k, direita[1])
            time.sleep(0.03)
        pg.mouse.up()
        assert _esperar(lambda: any(r["kind"] == "ellipse" and json.loads(r["data"])["points"][1][0] > 85
                                    for r in repo.annotations_for_series([serie_b]))), \
            [json.loads(r["data"])["points"] for r in repo.annotations_for_series([serie_b])]
        assert len([r for r in repo.annotations_for_series([serie_b]) if r["kind"] == "ellipse"]) == 1
        # ---------- barra de ícones: botão direito muda o tamanho e esconde/mostra
        pg.locator("nav.barra button[aria-label='Layout dos quadros']").click(button="right")
        menu(pg, "Grande")
        assert "icones-g" in (pg.locator("nav.barra").get_attribute("class") or "")
        pg.locator("nav.barra button[aria-label='Layout dos quadros']").click(button="right")
        menu(pg, "Esconder todos os ícones")
        assert not pg.locator("nav.barra button[aria-label='Layout dos quadros']").is_visible()
        pg.locator("nav.barra").click(button="right", position={"x": 4, "y": 4})
        menu(pg, "Mostrar todos os ícones")
        assert pg.locator("nav.barra button[aria-label='Layout dos quadros']").is_visible()
        assert not erros, erros
        b.close()
