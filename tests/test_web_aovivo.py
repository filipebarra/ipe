"""0.100.178: compartilhar ao vivo no Ipê Web — quem apresenta abre a sala; o colega (login) e o convidado (link, sem
login) seguem a tela: corte, janela, zoom, laser e as medidas; passar a palavra; encerrar fecha tudo."""
import json
import sys
import time
from pathlib import Path

import pytest

from ipe.central import web as WEB  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from _web_ui import ferramenta  # noqa: E402
from test_web_extras import _arrastar, servidor  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not WEB.site_instalado(), reason="o site (web_dist) não foi construído")


def _esperar(cond, segundos=25):
    fim = time.time() + segundos
    while time.time() < fim:
        try:
            if cond():
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.2)
    return False


def _entrar(pg, srv):
    pg.goto(f"http://127.0.0.1:{srv.port}/web/")
    pg.fill("#usuario", "admin")
    pg.fill("#senha", "admin123")
    pg.click("button[type=submit]")
    pg.wait_for_selector("table.lista tbody tr")


def _pronto(pg, n=2):
    return _esperar(lambda: pg.evaluate(f"""() => window.__ipeGrade && window.__ipeGrade.quadros.length === {n} &&
        [...Array({n}).keys()].every((i) => {{ const vp = window.__ipeGrade.viewport(i);
        const im = vp && vp.getCornerstoneImage && vp.getCornerstoneImage(); return !!(im && im.imageQualityStatus >= 8); }})"""))


def _idx(pg, i=0):
    return pg.evaluate(f"() => window.__ipeGrade.viewport({i}).getCurrentImageIdIndex()")


def test_compartilhar_ao_vivo(servidor):  # noqa: F811
    repo, srv, study, _sops = servidor
    pw = pytest.importorskip("playwright.sync_api")
    erros = []
    args = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=args)
        ap = b.new_context(viewport={"width": 1400, "height": 900}).new_page()     # quem apresenta
        co = b.new_context(viewport={"width": 1400, "height": 900}).new_page()     # o colega (com login)
        cv = b.new_context(viewport={"width": 1400, "height": 900}).new_page()     # o convidado (link, sem login)
        for pg in (ap, co, cv):
            pg.on("pageerror", lambda e: erros.append(str(e)))
        _entrar(ap, srv)
        ap.locator("table.lista tbody tr", has_text="TC JOELHO").first.dblclick()
        assert _pronto(ap)
        ap.evaluate("() => window.__ipeCompartilhar()")
        assert _esperar(lambda: ap.locator(".aovivo-barra").is_visible() and "Ao vivo" in ap.inner_text(".aovivo-barra"))
        sala = ap.evaluate("() => window.__ipeAoVivo.sala.sala")
        convite = ap.evaluate("() => window.__ipeAoVivo.conviteInterno()")
        externo = ap.evaluate("async () => await window.__ipeAoVivo.conviteExterno()")
        assert f"#/aovivo/{sala}" in convite and f"/aovivo/{sala}" in externo and "#/link/" in externo
        # o colega abre o convite (com login) e o convidado o link (sem login)
        _entrar(co, srv)
        co.goto(convite)
        cv.goto(externo)
        assert _pronto(co) and _pronto(cv)
        for pg in (co, cv):
            assert _esperar(lambda: pg.evaluate("() => !!window.__ipeAoVivo") and "Ao vivo com" in pg.inner_text(".aovivo-barra"))
        assert _esperar(lambda: "2 participantes" in ap.inner_text(".aovivo-barra"))
        # rolar, janela e zoom de quem apresenta aparecem nos dois
        ap.evaluate("async () => { const vp = window.__ipeGrade.viewport(0); await vp.setImageIdIndex(3);"
                    " vp.setProperties({ voiRange: { lower: 0, upper: 222 } }); vp.setZoom(2); vp.render(); }")
        for pg in (co, cv):
            assert _esperar(lambda: _idx(pg) == 3), _idx(pg)
            assert _esperar(lambda: abs(pg.evaluate("() => window.__ipeGrade.viewport(0).getProperties().voiRange.upper") - 222) < 0.01)
            assert _esperar(lambda: abs(pg.evaluate("() => window.__ipeGrade.viewport(0).getZoom()") - 2) < 0.05)
        # o laser de quem apresenta chega aos convidados
        ferramenta(ap, "laser")
        ap.evaluate("() => { window.__ipeExtras.efemeros.push({ tipo: 'laser', imageId: window.__ipeGrade.viewport(0).getCurrentImageId(),"
                    " pts: [[40, 40]], cor: 'rgb(255, 60, 60)', solto: null }); }")
        assert _esperar(lambda: cv.evaluate("() => window.__ipeExtras.efemeros.length") >= 1)
        ap.evaluate("() => { window.__ipeExtras.efemeros = []; }")
        # medida nova de quem apresenta aparece no convidado (vem do banco)
        ferramenta(ap, "regua")
        _arrastar(ap, (50, 60), (80, 60))                      # dentro da parte visível com zoom 2
        assert _esperar(lambda: any(r["kind"] == "line" for r in repo.annotations_for_series([ap.evaluate(
            "() => window.__ipeGrade.quadros[0].serie.series")])))
        assert _esperar(lambda: "Length" in cv.evaluate("() => window.__ipeMed.todas()"))
        # o convidado fica livre: rolar nele não volta; "seguir" realinha
        co.evaluate("() => window.__ipeAoVivo.seguir(false)")
        co.evaluate("async () => { await window.__ipeGrade.viewport(0).setImageIdIndex(0); }")
        ap.evaluate("async () => { await window.__ipeGrade.viewport(0).setImageIdIndex(4); }")
        assert _esperar(lambda: _idx(cv) == 4)
        time.sleep(0.6)
        assert _idx(co) == 0
        co.evaluate("() => window.__ipeAoVivo.seguir(true)")
        assert _esperar(lambda: _idx(co) == 4)
        # passar a palavra ao colega: os outros (e quem abriu) seguem a tela dele
        pid_co = co.evaluate("() => window.__ipeAoVivo.pid")
        ap.evaluate(f"async () => await window.__ipeAoVivo.passarAPalavra('{pid_co}')")
        assert _esperar(lambda: co.evaluate("() => window.__ipeAoVivo.comAPalavra"))
        co.evaluate("async () => { await window.__ipeGrade.viewport(0).setImageIdIndex(1); }")
        assert _esperar(lambda: _idx(ap) == 1 and _idx(cv) == 1)
        # encerrar: todos saem, o link de convidado é revogado
        ap.evaluate("() => window.__ipeAoVivo.sair()")
        for pg in (co, cv):
            assert _esperar(lambda: not pg.evaluate("() => !!window.__ipeAoVivo"))
        from ipe.central import links_exame as LE
        assert all(x.get("revogado") for x in LE.listar(repo, study) if "ao vivo" in (x.get("rotulo") or ""))
        assert not erros, erros
        b.close()
    pass


def test_servidor_regras_da_sala(servidor):  # noqa: F811
    from ipe.auth.session import UserSession
    from ipe.central import aovivo as AV
    repo, srv, study, _s = servidor
    c = srv
    s = UserSession(username="admin", full_name="Admin", role="admin")
    r = AV.rota(c, s, "POST", "criar", {}, {"study": study})
    dono, sala = r["pid"], r["sala"]
    e = AV.rota(c, s, "POST", "entrar", {}, {"sala": sala})
    conv = e["pid"]
    assert AV.rota(c, s, "POST", "estado", {}, {"sala": sala, "pid": conv, "estado": {"x": 1}})["ok"] is False   # sem a palavra
    with pytest.raises(PermissionError):
        AV.rota(c, s, "POST", "controle", {}, {"sala": sala, "pid": conv, "para": conv})                         # só o dono
    AV.rota(c, s, "POST", "controle", {}, {"sala": sala, "pid": dono, "para": conv})
    assert AV.rota(c, s, "POST", "estado", {}, {"sala": sala, "pid": conv, "estado": {"x": 2}})["ok"] is True
    assert AV.rota(c, s, "GET", "salas", {"study": [study]}, {})["salas"]
    # o dono some: a sala fecha
    with AV._LOCK:
        AV._SALAS[sala]["dono_visto"] -= AV.SUMIU_S + 1
    assert AV.rota(c, s, "GET", "salas", {"study": [study]}, {})["salas"] == []
    with pytest.raises(LookupError):
        AV.rota(c, s, "POST", "entrar", {}, {"sala": sala})
    assert json.dumps(AV.rota(c, s, "POST", "sair", {}, {"sala": sala, "pid": dono}))
