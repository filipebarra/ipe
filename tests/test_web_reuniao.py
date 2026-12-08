"""0.100.179: listas de casos e modo reunião no Ipê Web — as rotas das listas, a sala de reunião (seguir/livre,
navegar, revelar a resposta) e o convite anonimizado que vale só para os exames da lista."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_links_exame import _codigo, _req, dois_exames  # noqa: E402,F401
from test_pacs_pelo_servidor import servidor  # noqa: E402,F401

from ipe.auth.session import UserSession  # noqa: E402
from ipe.central import aovivo as AV  # noqa: E402
from ipe.central import listas_web as LW  # noqa: E402


def _admin():
    from ipe.auth.permissions import PERMISSIONS
    return UserSession(username="admin", full_name="Admin", role="admin", perms=set(PERMISSIONS))


def _lista(srv, uid, outro):
    lid = srv.repo_.create_case_list("Reunião de mama")
    srv.repo_.add_to_case_list(lid, uid, "Caso das calcificações", clinical_summary="Rastreamento, 52 anos",
                               hidden_diagnosis="CDIS de alto grau")
    srv.repo_.add_to_case_list(lid, outro, "")
    return lid


def test_rotas_das_listas(dois_exames):  # noqa: F811
    srv, uid, outro = dois_exames
    s = _admin()
    lid = _lista(srv, uid, outro)
    arv = LW.rota(srv, s, "GET", "arvore", {}, {})
    assert any(x["id"] == lid and x["n"] == 2 for x in arv["listas"])
    it = LW.rota(srv, s, "GET", "itens", {"id": [str(lid)]}, {})
    assert [c["nome"] for c in it["casos"]] == ["Caso das calcificações", "Caso 2"]
    assert it["casos"][0]["historia"] == "Rastreamento, 52 anos" and it["casos"][0]["tem_resposta"]
    assert "paciente" in it["casos"][0] and "CDIS" not in json.dumps(it)          # a resposta não vai na lista
    anon = LW.rota(srv, s, "GET", "itens", {"id": [str(lid)], "anon": ["1"]}, {})
    assert all("paciente" not in c and "id" not in c and "data" not in c for c in anon["casos"])
    assert LW.rota(srv, s, "GET", "resposta", {"id": [str(lid)], "study": [uid]}, {})["resposta"] == "CDIS de alto grau"
    nova = LW.rota(srv, s, "POST", "criar", {}, {"nome": "Para a reunião de quinta"})["id"]
    assert LW.rota(srv, s, "POST", "adicionar", {}, {"id": nova, "study": uid})["novo"]
    assert not LW.rota(srv, s, "POST", "adicionar", {}, {"id": nova, "study": uid})["novo"]
    LW.rota(srv, s, "POST", "remover", {}, {"id": nova, "study": uid})
    assert LW.rota(srv, s, "GET", "itens", {"id": [str(nova)]}, {})["casos"] == []
    # sem a permissão de listas: não
    sem = UserSession(username="tec", full_name="Técnico", role="tecnico", perms={"view"})
    with pytest.raises(PermissionError):
        LW.rota(srv, sem, "GET", "arvore", {}, {})


def test_anonimizar_json():
    o = [{"0020000D": {"vr": "UI", "Value": ["1.2.3.4"]}, "00100010": {"vr": "PN", "Value": [{"Alphabetic": "SILVA^ANA"}]},
          "00100020": {"vr": "LO", "Value": ["123"]}, "00100030": {"vr": "DA", "Value": ["19700101"]},
          "00080080": {"vr": "LO", "Value": ["IMEB"]}, "00080020": {"vr": "DA", "Value": ["20260101"]},
          "0008103E": {"vr": "LO", "Value": ["Ax T1"]}}]
    a = LW.anonimizar_json(o, {"1.2.3.4": "Caso 7"})[0]
    assert a["00100010"]["Value"][0]["Alphabetic"] == "Caso 7" and a["00100020"]["Value"] == ["CASO 7"]
    assert not {"00100030", "00080080", "00080020"} & set(a) and a["0008103E"]["Value"] == ["Ax T1"]
    assert "SILVA" not in json.dumps(a)


def test_sala_de_reuniao(dois_exames):  # noqa: F811
    srv, uid, outro = dois_exames
    s = _admin()
    lid = _lista(srv, uid, outro)
    r = AV.rota(srv, s, "POST", "criar", {}, {"lista": lid, "anon": True, "modo": "seguir"})
    dono, sala = r["pid"], r["sala"]
    L = r["lista"]
    assert L["anon"] and L["modo"] == "seguir" and L["idx"] == -1 and r["study"] == ""
    assert "SILVA" not in json.dumps(L) and all("paciente" not in c for c in L["casos"])
    conv = AV.rota(srv, s, "POST", "entrar", {}, {"sala": sala})["pid"]
    # só quem está com a palavra conduz
    with pytest.raises(PermissionError):
        AV.rota(srv, s, "POST", "navegar", {}, {"sala": sala, "pid": conv, "idx": 0})
    r = AV.rota(srv, s, "POST", "navegar", {}, {"sala": sala, "pid": dono, "idx": 1})
    assert r["study"] == outro and r["lista"]["idx"] == 1
    # o estado da tela de outro caso não vale
    assert AV.rota(srv, s, "POST", "estado", {}, {"sala": sala, "pid": dono, "study": uid, "estado": {"x": 1}})["ok"] is False
    assert AV.rota(srv, s, "POST", "estado", {}, {"sala": sala, "pid": dono, "study": outro, "estado": {"x": 1}})["ok"]
    # a sala aparece para quem abre qualquer exame da lista
    assert AV.rota(srv, s, "GET", "salas", {"study": [uid]}, {})["salas"]
    # modo livre e a resposta
    assert AV.rota(srv, s, "POST", "modo", {}, {"sala": sala, "pid": dono, "modo": "livre"})["lista"]["modo"] == "livre"
    with pytest.raises(PermissionError):
        AV.rota(srv, s, "POST", "revelar", {}, {"sala": sala, "pid": conv, "study": uid})
    r = AV.rota(srv, s, "POST", "revelar", {}, {"sala": sala, "pid": dono, "study": uid})
    assert r["lista"]["respostas"][uid]["resposta"] == "CDIS de alto grau"
    r = AV.rota(srv, s, "POST", "revelar", {}, {"sala": sala, "pid": dono, "study": uid, "esconder": True})
    assert uid not in r["lista"]["respostas"]
    # volta à lista
    assert AV.rota(srv, s, "POST", "navegar", {}, {"sala": sala, "pid": dono, "idx": -1})["study"] == ""
    AV.rota(srv, s, "POST", "sair", {}, {"sala": sala, "pid": dono})


def test_convite_anonimizado_da_reuniao(dois_exames):  # noqa: F811
    srv, uid, outro = dois_exames
    s = _admin()
    lid = srv.repo_.create_case_list("Só um")
    srv.repo_.add_to_case_list(lid, uid, "Caso A")
    r = AV.rota(srv, s, "POST", "criar", {}, {"lista": lid, "anon": True})
    cv = AV.rota(srv, s, "POST", "convite", {}, {"sala": r["sala"], "pid": r["pid"]})
    assert f"/reuniao/{r['sala']}" in cv["caminho"]
    tok = cv["caminho"].split("#/link/")[1].split("/")[0]
    t = _req(srv, "/api/link/entrar", {"token": tok})["token"]
    # vê o exame da lista, anonimizado
    st = _req(srv, f"/dicomweb/studies?StudyInstanceUID={uid}", tok=t)
    nome = srv.repo_.study_info(uid).get("patient_name", "")
    assert st and st[0]["00100010"]["Value"][0]["Alphabetic"] == "Caso A" and (not nome or nome not in json.dumps(st))
    se = srv.repo_.series_for_study(uid)[0].series_uid
    md = _req(srv, f"/dicomweb/studies/{uid}/series/{se}/metadata", tok=t)
    assert md and all(m.get("00100010", {}).get("Value", [{}])[0].get("Alphabetic") in (None, "Caso A") for m in md)
    assert all("00100030" not in m and "00080020" not in m for m in md)
    # o arquivo DICOM, os documentos e o exame fora da lista: não
    assert _codigo(srv, f"/dicomweb/studies/{uid}/series/{se}", tok=t) == 403
    assert _codigo(srv, f"/api/web/documentos?study={uid}", tok=t) == 403
    assert _codigo(srv, f"/dicomweb/studies/{outro}/series", tok=t) == 403
    # a sala: o convidado entra
    assert _req(srv, f"/api/web/aovivo/info?sala={r['sala']}", tok=t)["reuniao"] is True
    assert _req(srv, "/api/web/aovivo/entrar", {"sala": r["sala"]}, tok=t)["lista"]["nome"] == "Reunião"
    AV.rota(srv, s, "POST", "sair", {}, {"sala": r["sala"], "pid": r["pid"]})


def _esperar(cond, segundos=25):
    import time
    fim = time.time() + segundos
    while time.time() < fim:
        try:
            if cond():
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.2)
    return False


def test_reuniao_ao_vivo_no_navegador(dois_exames):  # noqa: F811
    """Quem conduz abre a reunião anonimizada da lista; o colega (login) e o convidado (link) seguem: caso 2, volta à
    lista, caso 1; a resposta revelada aparece para todos; no modo livre o convidado abre o caso que quiser."""
    from ipe.central import web as WEB
    if not WEB.site_instalado():
        pytest.skip("o site (web_dist) não foi construído")
    pw = pytest.importorskip("playwright.sync_api")
    srv, uid, outro = dois_exames
    lid = _lista(srv, uid, outro)
    nome_real = srv.repo_.study_info(uid).get("patient_name", "")
    erros = []
    base = f"http://127.0.0.1:{srv.port}/web/"
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        ctx = lambda: b.new_context(viewport={"width": 1400, "height": 900}).new_page()  # noqa: E731
        ap, co, cv = ctx(), ctx(), ctx()
        for pg in (ap, co, cv):
            pg.on("pageerror", lambda e: erros.append(f"{e} {getattr(e, 'stack', '')}"))
        for pg in (ap, co):
            pg.goto(base)
            pg.fill("#usuario", "admin")
            pg.fill("#senha", "admin123")
            pg.click("button[type=submit]")
            pg.wait_for_selector("table.lista tbody tr")
        # as listas
        ap.click("button.listas-abrir")
        ap.click(f".listas-arvore button.lista[data-id='{lid}']")
        ap.wait_for_selector(".lista-casos tbody tr")
        assert "Caso das calcificações" in ap.inner_text(".lista-casos")
        ap.select_option(".reuniao-modo", "seguir")
        ap.click("button.reuniao-aovivo")
        ap.wait_for_selector(".tela-reuniao .cartao-caso")
        assert _esperar(lambda: "Reunião ao vivo" in ap.inner_text(".tela-reuniao .aovivo-barra"))
        convite = ap.evaluate("() => window.__ipeAoVivo.conviteInterno()")
        externo = ap.evaluate("async () => await window.__ipeAoVivo.conviteExterno()")
        assert "#/reuniao/" in convite and "/reuniao/" in externo and "#/link/" in externo
        co.goto(convite)
        cv.goto(externo)
        for pg in (co, cv):
            assert _esperar(lambda: pg.locator(".tela-reuniao .cartao-caso").count() == 2), pg.url
        assert _esperar(lambda: "2 participantes" in ap.inner_text(".aovivo-barra"))
        # quem conduz abre o caso 2: todos vão junto
        ap.locator(".tela-reuniao .cartao-caso").nth(1).click()
        for pg in (ap, co, cv):
            assert _esperar(lambda: pg.evaluate("location.hash") == f"#/exame/{outro}"), pg.evaluate("location.hash")
            pg.wait_for_selector(".reuniao-barra")
            assert "2/2" in pg.inner_text(".reuniao-barra")
        # anonimizada: o nome do paciente não aparece para ninguém
        for pg in (co, cv):
            assert _esperar(lambda: "Caso 2" in pg.inner_text(".paciente"))
            if nome_real:
                assert nome_real.replace("^", " ").strip() not in pg.inner_text("body")
        # ◀: caso 1; revelar a resposta
        ap.click(".reuniao-barra button.nav >> nth=0")
        for pg in (co, cv):
            assert _esperar(lambda: pg.evaluate("location.hash") == f"#/exame/{uid}")
        ap.click(".reuniao-barra button:has-text('Revelar resposta')")
        for pg in (co, cv):
            assert _esperar(lambda: "CDIS de alto grau" in pg.inner_text(".reuniao-painel"))
        # Casos: todos voltam à lista
        ap.click(".reuniao-barra button:has-text('Casos')")
        for pg in (ap, co, cv):
            assert _esperar(lambda: pg.evaluate("location.hash") == "#/reuniao")
        # modo livre: o convidado abre o caso 2 sozinho; quem conduz fica na lista
        ap.select_option(".tela-reuniao .aovivo-modo", "livre")
        assert _esperar(lambda: not cv.locator(".tela-reuniao .cartao-caso").nth(1).is_disabled())
        cv.locator(".tela-reuniao .cartao-caso").nth(1).click()
        assert _esperar(lambda: cv.evaluate("location.hash") == f"#/exame/{outro}")
        assert ap.evaluate("location.hash") == "#/reuniao" and co.evaluate("location.hash") == "#/reuniao"
        # encerrar: o convidado sai
        ap.on("dialog", lambda d: d.accept())
        ap.click(".tela-reuniao button:has-text('Encerrar reunião')")
        assert _esperar(lambda: cv.evaluate("location.hash") == "#/fim")
        b.close()
    assert not erros, erros


def test_uma_reuniao_ao_vivo_por_usuario_e_rpc_do_ipe_de_mesa(dois_exames):  # noqa: F811
    """0.100.179: a reunião é do Ipê de mesa OU do Ipê Web — o mesmo usuário termina uma para começar outra. O Ipê
    de mesa conduz pelo RPC; na reunião dele a palavra não passa para os participantes."""
    from ipe.central.remote import RemoteClient
    srv, uid, outro = dois_exames
    s = _admin()
    lid = _lista(srv, uid, outro)
    cli = RemoteClient(f"http://127.0.0.1:{srv.port}")
    cli.login("admin", "admin123")
    r = cli.rpc("aovivo_criar", {"lista": lid, "anon": True, "modo": "seguir"})
    assert r["origem"] == "mesa" and r["lista"]["anon"]
    sala, dono = r["sala"], r["pid"]
    # o mesmo usuário não abre outra (nem pelo Web nem pelo Ipê de mesa)
    with pytest.raises(ValueError, match="Ipê de mesa"):
        AV.rota(srv, s, "POST", "criar", {}, {"lista": lid})
    with pytest.raises(Exception, match="Encerre"):
        cli.rpc("aovivo_criar", {"lista": lid})
    # conduz: navegar, estado do caso, revelar, sala
    cli.rpc("aovivo_navegar", {"sala": sala, "pid": dono, "idx": 0})
    assert cli.rpc("aovivo_estado", {"sala": sala, "pid": dono, "study": uid, "estado": {"q": []}})["ok"]
    assert cli.rpc("aovivo_revelar", {"sala": sala, "pid": dono, "study": uid})["lista"]["respostas"][uid]["resposta"]
    conv = AV.rota(srv, s, "POST", "entrar", {}, {"sala": sala})["pid"]
    with pytest.raises(PermissionError):
        AV.rota(srv, s, "POST", "controle", {}, {"sala": sala, "pid": dono, "para": conv})
    assert len(cli.rpc("aovivo_sala", {"sala": sala, "pid": dono})["participantes"]) == 2
    cli.rpc("aovivo_sair", {"sala": sala, "pid": dono, "encerrar": True})
    # encerrada: agora pode começar pelo Web
    r2 = AV.rota(srv, s, "POST", "criar", {}, {"lista": lid})
    assert r2["origem"] == "web"
    AV.rota(srv, s, "POST", "sair", {}, {"sala": r2["sala"], "pid": r2["pid"]})


def test_ipe_de_mesa_conduz_e_o_web_segue(dois_exames):  # noqa: F811
    """0.100.179: a reunião conduzida pelo Ipê de mesa (aqui, este computador é o servidor): o convidado do Ipê Web
    vai para o caso aberto e para a mesma imagem (pelo SOP, seja qual for a ordem), e sai quando ela termina."""
    from ipe.central import web as WEB
    if not WEB.site_instalado():
        pytest.skip("o site (web_dist) não foi construído")
    pw = pytest.importorskip("playwright.sync_api")
    from ipe.ui import reuniao_ao_vivo as RV
    srv, uid, outro = dois_exames
    lid = _lista(srv, uid, outro)
    t = RV.Transmissao(RV.Canal(srv.repo_, srv), lid, True, "seguir")
    externo = t.convite_externo().replace(t.canal.base(), f"http://127.0.0.1:{srv.port}")
    se = max(srv.repo_.series_for_study(outro), key=lambda x: x.num_images or 0).series_uid
    sops = [i["sop_uid"] for i in srv.repo_.instances_for_series(se)]
    erros = []
    try:
        with pw.sync_playwright() as p:
            b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            cv = b.new_context(viewport={"width": 1400, "height": 900}).new_page()
            cv.on("pageerror", lambda e: erros.append(str(e)))
            cv.goto(externo)
            assert _esperar(lambda: cv.locator(".tela-reuniao .cartao-caso").count() == 2)
            assert "Ipê de mesa" in cv.inner_text(".tela-reuniao .aovivo-barra")
            assert not cv.locator(".aovivo-barra button:has-text('Pedir a palavra')").count()
            t.navegar(1)
            assert _esperar(lambda: cv.evaluate("location.hash") == f"#/exame/{outro}")
            alvo = sops[-1]
            est = {"l": 1, "c": 1, "a": 0, "ef": [], "mv": 0, "xv": 0, "q": [
                {"s": se, "st": outro, "t": "pilha", "p": "AXIAL", "i": 0, "cam": None, "voi": [0, 200], "inv": False,
                 "z": 1.5, "sop": alvo, "fr": 1}]}
            t.estado(outro, est)
            assert _esperar(lambda: alvo in cv.evaluate("() => window.__ipeGrade.viewport(0).getCurrentImageId()"), 30)
            t.encerrar()
            assert _esperar(lambda: cv.evaluate("location.hash") == "#/fim")
            b.close()
    finally:
        t.encerrar()
    assert not erros, erros
