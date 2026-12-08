"""0.100.178: a odontologia no Ipê Web — abrir pelo menu da imagem, traçar a arcada, panorâmica e cortes, canal,
implante e as medidas, tudo calculado pelo servidor (as contas do Ipê de mesa)."""
import sys
import time
from pathlib import Path

import pytest

from ipe.central import web as WEB  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from test_odonto_web import DZ, NX, NZ, PX, _fantoma  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not WEB.site_instalado(), reason="o site (web_dist) não foi construído")


@pytest.fixture()
def servidor(env, tmp_path):
    from pydicom.uid import generate_uid

    from ipe.auth.backend import LocalAuth
    from ipe.central import odonto_web as OW
    from ipe.central.server import CentralServer
    from ipe.core.sample_data import _base, _mono, _save
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    pat = {"name": "ODONTO^WEB", "id": "ODW1", "birth": "19800101", "sex": "M"}
    st = {"uid": generate_uid(), "date": "20261208", "accession": "ODWEB", "description": "CBCT WEB", "for": generate_uid()}
    se = {"uid": generate_uid(), "number": 1, "description": "CBCT"}
    vol = _fantoma()
    for k in range(NZ):
        ds = _base("1.2.840.10008.5.1.4.1.1.2", pat, st, se, "CT")
        ds.ImagePositionPatient, ds.ImageOrientationPatient = [0, 0, DZ * k], [1, 0, 0, 0, 1, 0]
        ds.PixelSpacing, ds.SliceThickness, ds.InstanceNumber = [PX, PX], DZ, k + 1
        ds.RescaleSlope, ds.RescaleIntercept, ds.WindowCenter, ds.WindowWidth = 1, 0, 500, 3000
        _mono(ds, vol[k], signed=True)
        _save(ds, tmp_path / "d")
    Importer(db, paths.storage).import_paths([tmp_path / "d"])
    LocalAuth(repo).create_first_admin("admin", "Administrador", "admin123")
    with OW._LOCK:
        OW._VOLUMES.clear()
        OW._SESSOES.clear()
    srv = CentralServer(db, repo, paths.storage, port=0, host="127.0.0.1")
    srv.start()
    yield repo, srv, se["uid"]
    srv.stop()


def _esperar(cond, segundos=30):
    fim = time.time() + segundos
    while time.time() < fim:
        try:
            if cond():
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.2)
    return False


def _no_canvas(pg, vista, u, v):
    """Ponto da imagem (canto do pixel em 0,0) da vista -> ponto da página."""
    return pg.evaluate(f"""() => {{ const o = window.__ipeOdonto; const v = o['{vista}'];
        const t = v.paraTela([{u}, {v}]); const r = v.canvas.getBoundingClientRect(); return [r.left + t[0], r.top + t[1]]; }}""")


def test_odontologia_no_web(servidor):
    repo, srv, series = servidor
    pw = pytest.importorskip("playwright.sync_api")
    erros = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        pg = b.new_page(viewport={"width": 1500, "height": 950})
        pg.on("pageerror", lambda e: erros.append(str(e)))
        pg.goto(f"http://127.0.0.1:{srv.port}/web/")
        pg.fill("#usuario", "admin")
        pg.fill("#senha", "admin123")
        pg.click("button[type=submit]")
        pg.wait_for_selector("table.lista tbody tr")
        pg.locator("table.lista tbody tr", has_text="CBCT WEB").first.dblclick()
        pg.wait_for_selector(".quadro canvas")
        assert _esperar(lambda: pg.evaluate("""() => { const vp = window.__ipeGrade.viewport(0);
            const im = vp && vp.getCornerstoneImage && vp.getCornerstoneImage(); return !!(im && im.imageQualityStatus >= 8); }"""))
        # abrir pelo menu da imagem
        caixa = pg.locator(".quadro .tela").first.bounding_box()
        pg.mouse.click(caixa["x"] + 40, caixa["y"] + 40, button="right")
        pg.locator(".menu .menu-item", has_text="Odontologia").first.click()
        assert _esperar(lambda: pg.locator(".odonto").count() == 1)
        assert _esperar(lambda: pg.evaluate("() => !!(window.__ipeOdonto && window.__ipeOdonto.est && window.__ipeOdonto.vAx.img)"))
        # vai ao corte 25 e traça a arcada com cliques no axial (no meio do osso da parábola)
        pg.evaluate("async () => { const o = window.__ipeOdonto; o.k = 25; await o.carregarAxial(); }")
        for x in (25, 45, 65, 80, 95, 115, 135):
            y = 40 + 0.012 * (x - NX / 2) ** 2
            pg.mouse.click(*_no_canvas(pg, "vAx", x + 0.5, y + 0.5))
        assert pg.evaluate("() => window.__ipeOdonto.pontos.length") == 7
        pg.locator(".odonto-painel button", has_text="Gerar").first.click()
        assert _esperar(lambda: pg.evaluate("() => !!(window.__ipeOdonto.est.arcada && window.__ipeOdonto.vPan.img && window.__ipeOdonto.vCorte.img)"))
        assert repo.get_app_setting(f"arcada.{series}")["pts"]                    # o Ipê de mesa abre a mesma arcada
        # implante: clique no corte transversal 25 mm à direita
        pg.evaluate("async () => { const o = window.__ipeOdonto; o.kCorte -= 25; await o.carregarCorte(); }")
        pg.locator(".odonto-painel button[data-ferr=implante]").click()
        w, h = pg.evaluate("() => [window.__ipeOdonto.vCorte.img.w, window.__ipeOdonto.vCorte.img.h]")
        passo = pg.evaluate("() => window.__ipeOdonto.est.arcada.cortes.passo")
        v_topo = h // 2 - (40 * DZ - 25 * DZ) / passo
        pg.mouse.click(*_no_canvas(pg, "vCorte", w / 2, v_topo))
        assert _esperar(lambda: pg.evaluate("() => window.__ipeOdonto.est.arcada.implantes.length") == 1)
        assert _esperar(lambda: any(m["tipo"] == "poligono" for m in pg.evaluate("() => window.__ipeOdonto.vCorte.marcas")))
        # régua no corte: mm pelo passo da arcada
        pg.locator(".odonto-painel button[data-ferr=regua]").click()
        a, c = _no_canvas(pg, "vCorte", 10, 10), _no_canvas(pg, "vCorte", 30, 10)
        pg.mouse.move(*a)
        pg.mouse.down()
        pg.mouse.move((a[0] + c[0]) / 2, a[1])
        pg.mouse.move(*c)
        pg.mouse.up()
        mm = pg.evaluate("() => { const o = window.__ipeOdonto; const r = o.reguas.get(o.vCorte)[0]; return o.vCorte.mm(r[0], r[1]); }")
        assert abs(mm - 20 * passo) < 0.6
        # altura óssea no corte: vai para o relatório
        pg.locator(".odonto-painel button[data-ferr=altura]").click()
        pg.evaluate("async () => { const o = window.__ipeOdonto; o.kCorte = o.est.arcada.cortes.idx0; await o.carregarCorte(); }")
        pg.mouse.click(*_no_canvas(pg, "vCorte", w / 2, h / 2))
        assert _esperar(lambda: "Altura óssea residual" in pg.inner_text(".odonto-relatorio"))
        import os
        if os.environ.get("IPE_FOTO_ODONTO"):
            pg.evaluate("async () => { const o = window.__ipeOdonto; o.kCorte -= 25; await o.carregarCorte(); await o.carregarPan(); }")
            time.sleep(0.5)
            pg.screenshot(path=os.environ["IPE_FOTO_ODONTO"])
        # fechar e reabrir: a arcada e o implante voltam
        pg.locator(".odonto-fechar").click()
        assert pg.locator(".odonto").count() == 0
        pg.mouse.click(caixa["x"] + 40, caixa["y"] + 40, button="right")
        pg.locator(".menu .menu-item", has_text="Odontologia").first.click()
        assert _esperar(lambda: pg.evaluate("() => !!(window.__ipeOdonto && window.__ipeOdonto.est && window.__ipeOdonto.est.arcada && window.__ipeOdonto.vPan.img)"))
        assert pg.evaluate("() => window.__ipeOdonto.est.arcada.implantes.length") == 1
        assert not erros, erros
        b.close()
