"""0.100.10: pedir CAD/IA pelo visualizador web e acompanhar — as ferramentas que servem para o exame (com a série),
o pedido entrando na fila de IA do servidor (o TotalSegmentator simulado), as tarefas com a etapa até o "Pronto",
o cancelamento e a permissão de pedir CAD/IA (o residente não pede)."""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_cad_ia import _Rede, _exame_ct, _settings  # noqa: E402

from ipe.ai import tarefas as TA  # noqa: E402
from ipe.ai import totalseg as TS  # noqa: E402
from ipe.central import web as WEB  # noqa: E402


@pytest.fixture()
def servidor(env, tmp_path):
    from PySide6.QtWidgets import QApplication
    from ipe.auth.backend import LocalAuth
    from ipe.automation.engine import AutomationEngine
    from ipe.central.server import CentralServer
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    uid, serie = _exame_ct(env, tmp_path)
    LocalAuth(repo).create_first_admin("admin", "Administrador", "admin123")
    repo.save_user({"username": "res", "full_name": "Residente", "role": "residente", "password": "resid123"})
    st = _settings(paths)
    st.set(TS.CHAVE_COUINAUD, False)
    eng = AutomationEngine(repo, db, _Rede(), st, paths)
    eng._seg_simular = True
    srv = CentralServer(db, repo, paths.storage, port=0, host="127.0.0.1")
    srv.settings, srv.auto = st, eng
    srv.start()
    TA.REGISTRO.limpar_feitas()
    srv.app, srv.estudo, srv.serie, srv.repo_ = app, uid, serie["AX PORTAL"], repo
    yield srv
    srv.stop()


def _token(srv, u="admin", p="admin123"):
    req = urllib.request.Request(f"http://127.0.0.1:{srv.port}/api/login", method="POST",
                                 data=json.dumps({"username": u, "password": p}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())["token"]


def _api(srv, rota, corpo=None, tok=None):
    """O pedido numa linha à parte, com a linha principal girando o laço de eventos (a fila de IA mora nela)."""
    tok = tok or _token(srv)
    caixa = {}

    def ir():
        req = urllib.request.Request(f"http://127.0.0.1:{srv.port}{rota}", method="POST" if corpo is not None else "GET",
                                     data=json.dumps(corpo).encode() if corpo is not None else None,
                                     headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
        try:
            caixa["r"] = json.loads(urllib.request.urlopen(req).read())
        except urllib.error.HTTPError as e:
            caixa["e"] = e
    t = threading.Thread(target=ir)
    t.start()
    while t.is_alive():
        srv.app.processEvents()
        time.sleep(0.02)
    if "e" in caixa:
        raise caixa["e"]
    return caixa["r"]


def _esperar(srv, f, t=30.0):
    fim = time.time() + t
    while time.time() < fim:
        srv.app.processEvents()
        if f():
            return True
        time.sleep(0.05)
    return f()


def test_ferramentas_pedir_e_acompanhar(servidor):
    srv = servidor
    q = f"?study={srv.estudo}"
    d = _api(srv, "/api/web/ia" + q)
    assert d["instalado"]
    abd = next(f for f in d["ferramentas"] if f["tipo"] == "abdome")
    assert abd["serie"] == srv.serie and "AX PORTAL" in abd["serie_rotulo"] and not abd["ja_feita"]
    assert any(f["tipo"] == "cefalometria" for f in d["ferramentas"])
    r = _api(srv, "/api/web/ia/pedir", {"study": srv.estudo, "tipo": "abdome"})
    assert r["ok"] and r["tarefa"]

    def estado():
        ts = _api(srv, "/api/web/ia/tarefas" + q)["tarefas"]
        return ts[0]["estado"] if ts else ""
    assert _esperar(srv, lambda: estado() == TA.PRONTO, 60), _api(srv, "/api/web/ia/tarefas" + q)
    t = _api(srv, "/api/web/ia/tarefas" + q)["tarefas"][0]
    assert t["ferramenta"] == "Órgãos abdominais" and t["origem"] == "manual · admin" and not t["ativa"]
    assert len(TS.series_locais(srv.repo_, srv.estudo)) == 2
    d2 = _api(srv, "/api/web/ia" + q)
    assert next(f for f in d2["ferramentas"] if f["tipo"] == "abdome")["ja_feita"]
    assert srv.repo_.access_log(limit=5, action="ia", study_uid=srv.estudo)
    # série de outro exame e ferramenta desconhecida
    for corpo in ({"study": srv.estudo, "tipo": "abdome", "serie": "1.2.3"}, {"study": srv.estudo, "tipo": "xyz"}):
        with pytest.raises(urllib.error.HTTPError) as e:
            _api(srv, "/api/web/ia/pedir", corpo)
        assert e.value.code == 400


def test_cancelar_na_fila_e_permissao(servidor):
    srv = servidor
    TS.EM_CURSO.add("outro-exame")          # outra segmentação rodando: a pedida fica na fila
    try:
        r = _api(srv, "/api/web/ia/pedir", {"study": srv.estudo, "tipo": "abdome"})
        ts = _api(srv, f"/api/web/ia/tarefas?study={srv.estudo}")["tarefas"]
        assert ts[0]["estado"] == TA.FILA and ts[0]["pode_cancelar"]
        # o residente não pede nem cancela
        tok = _token(srv, "res", "resid123")
        for rota, corpo in (("/api/web/ia/pedir", {"study": srv.estudo, "tipo": "abdome"}),
                            ("/api/web/ia/cancelar", {"id": r["tarefa"]})):
            with pytest.raises(urllib.error.HTTPError) as e:
                _api(srv, rota, corpo, tok)
            assert e.value.code == 403
        # pedir de novo a mesma enquanto está na fila: não duplica
        with pytest.raises(urllib.error.HTTPError) as e:
            _api(srv, "/api/web/ia/pedir", {"study": srv.estudo, "tipo": "abdome"})
        assert e.value.code == 400
        assert _api(srv, "/api/web/ia/cancelar", {"id": r["tarefa"]})["ok"]
        assert _api(srv, f"/api/web/ia/tarefas?study={srv.estudo}")["tarefas"][0]["estado"] == TA.CANCELADO
        assert not srv.auto._seg_fila
    finally:
        TS.EM_CURSO.discard("outro-exame")


@pytest.mark.skipif(not WEB.site_instalado(), reason="o site (web_dist) não foi construído")
def test_pelo_navegador(servidor):
    pw = pytest.importorskip("playwright.sync_api")
    srv = servidor
    erros = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for usuario, senha, pode in (("res", "resid123", False), ("admin", "admin123", True)):
            pg = b.new_page(viewport={"width": 1920, "height": 1080})
            pg.on("pageerror", lambda e: erros.append(str(e)))
            pg.goto(f"http://127.0.0.1:{srv.port}/web/")
            pg.evaluate("() => localStorage.setItem('ipe.web.painelDir', 'true')")   # 0.100.19: o painel da direita vem recolhido
            pg.fill("#usuario", usuario)
            pg.fill("#senha", senha)
            pg.click("button[type=submit]")
            pg.wait_for_selector("table.lista tbody tr")
            pg.locator("table.lista tbody tr").first.dblclick()
            pg.wait_for_selector(".quadro canvas")
            botao = pg.locator("nav.barra button[aria-label='CAD/IA neste exame']")
            aba = pg.locator(".lateral .abas button[data-aba='IA']")
            assert botao.is_visible() == pode
            # 0.100.12: a aba IA só com a permissão; 0.100.16: o residente (escreve laudos) vê a aba para revisar
            # achados, mas sem as ferramentas
            assert aba.is_visible()
            if not pode:
                aba.click()
                pg.wait_for_selector(".aba-ia")
                assert pg.locator(".aba-ia .ferramenta-ia").count() == 0
                pg.close()
                continue
            # a aba lista todas as ferramentas: as que servem para o exame primeiro, as outras com o motivo
            aba.click()
            assert _esperar(srv, lambda: pg.locator(".aba-ia .ferramenta-ia[data-tipo='abdome'] button").count() == 1, 20)
            tipos = pg.eval_on_selector_all(".aba-ia .ferramenta-ia", "els => els.map(e => e.dataset.tipo)")
            assert len(tipos) >= 4 and tipos[0] == "abdome", tipos
            assert pg.locator(".aba-ia .ferramenta-ia.sem-serie").count() >= 1
            # o botão da barra também leva à aba
            pg.click(".lateral .abas button[data-aba='Medidas']")
            botao.click()
            assert _esperar(srv, lambda: pg.locator(".aba-ia").count() == 1, 10)
            linha = pg.locator(".aba-ia .ferramenta-ia[data-tipo='abdome']")
            assert "AX PORTAL" in linha.inner_text()
            linha.locator("button").click()
            # a tarefa aparece na própria aba, com o andamento, até ficar pronta
            assert _esperar(srv, lambda: pg.locator(".aba-ia .tarefas-ia .tarefa").count() == 1, 20)
            series_antes = pg.locator(".tira .serie").count()
            assert _esperar(srv, lambda: "O resultado já está neste exame." in pg.inner_text(".area"), 60), pg.inner_text(".area")
            assert _esperar(srv, lambda: pg.locator(".aba-ia .tarefas-ia .tarefa.pronto").count() == 1, 15)
            assert "Órgãos abdominais" in pg.inner_text(".aba-ia .tarefas-ia")
            # depois de feita, a ferramenta vira "Refazer"
            assert _esperar(srv, lambda: "Refazer" in linha.inner_text(), 15), linha.inner_text()
            pg.screenshot(path=str(Path(os.environ.get("IPE_SHOT_DIR", "/tmp")) / "aba_ia.png")) if os.environ.get("IPE_SHOT_DIR") else None
            pg.click(".lateral .abas button[data-aba='Medidas']")
            pg.click(".rodape button:has-text('IA')")
            assert _esperar(srv, lambda: pg.locator(".aba-ia .tarefas-ia .tarefa.pronto").count() == 1, 10)
            # 0.100.15: na mesma sessão — a SEG no menu (e já mostrada) e o selo IA, sem fechar e abrir o exame
            assert not pg.locator("nav.barra button[aria-label='Segmentação (SEG)']").is_disabled()
            assert _esperar(srv, lambda: pg.locator(".tira .serie .selo-ia").count() >= 1, 15)
            assert pg.locator(".tira .serie").count() >= series_antes
            assert _esperar(srv, lambda: "Órgãos abdominais" in pg.inner_text(".area") or
                            pg.evaluate("() => [...document.querySelectorAll('canvas.camada-ov')].some(c => Number(c.dataset.desenhados) > 0)"), 20)
            pg.close()
        b.close()
    assert not erros, erros


def test_mamografia_na_lista_do_navegador(servidor, tmp_path):
    """0.100.106: no Ipê Web, a mamografia mostra densidade, calcificações e "tirar o silicone"; tirar o silicone roda
    mesmo sem o pacote de segmentação e com a correção na chegada desligada."""
    from tests.test_implante_chegada import _exame
    from ipe.automation import implante as IMP
    from ipe.imaging import mammo as M
    srv = servidor
    srv.auto._seg_simular = False
    uid = _exame((srv.auto.paths, srv.db, srv.repo_), tmp_path, [("L", "CC", "YES", True)])
    srv.settings.set(IMP.CHAVE, False)
    lista = {f["tipo"]: f for f in _api(srv, f"/api/web/ia?study={uid}")["ferramentas"]}
    assert {"mama_densidade", "mama_calc", "mama_implante"} <= set(lista)
    assert lista["mama_implante"]["sem_pacote"] and lista["mama_implante"]["serie"]
    assert not lista.get("abdome", {}).get("sem_pacote")
    r = _api(srv, "/api/web/ia/pedir", {"study": uid, "tipo": "mama_implante", "serie": None})
    assert r["tarefa"]
    deadline = time.time() + 30
    while time.time() < deadline and not any(i.sem_implante for i in M.read_images(srv.repo_, uid)):
        srv.app.processEvents()
        time.sleep(0.05)
    assert any(i.sem_implante for i in M.read_images(srv.repo_, uid))


def test_modelo_externo_pelo_navegador(servidor, tmp_path, monkeypatch):
    """0.100.179: o modelo externo aceito no servidor aparece na aba IA do Ipê Web e roda lá."""
    from ipe.ai import externos as X
    sys.path.insert(0, str(Path(__file__).parent))
    from test_modelos_externos import _modelo_local
    monkeypatch.setattr(X, "pasta_padrao", lambda: tmp_path / "nada")
    st = servidor.settings
    m = _modelo_local(tmp_path, {"modalidades": []})
    X.adicionar(st, m)
    lista = _api(servidor, f"/api/web/ia?study={servidor.estudo}")["ferramentas"]
    assert not any(f.get("externo") for f in lista)                   # desligado
    st.set(X.CHAVE_LIGADO, True)
    lista = _api(servidor, f"/api/web/ia?study={servidor.estudo}")["ferramentas"]
    assert not any(f.get("externo") for f in lista)                   # ligado, mas não aceito
    X.confiar(st, m)
    lista = _api(servidor, f"/api/web/ia?study={servidor.estudo}")["ferramentas"]
    ext = next(f for f in lista if f.get("externo"))
    assert ext["tipo"] == "externo:teste" and ext["serie"] and not ext["remoto"]
    r = _api(servidor, "/api/web/ia/pedir", {"study": servidor.estudo, "tipo": ext["tipo"], "serie": servidor.serie})
    _esperar(servidor, lambda: next((x for x in TA.REGISTRO.tarefas() if x.id == r["tarefa"] and not x.ativa), None), 60)
    t = next(x for x in TA.REGISTRO.tarefas() if x.id == r["tarefa"])
    assert t is not None and t.estado == TA.PRONTO, t and t.mensagem
    mods = [s.modality for s in servidor.repo_.series_for_study(servidor.estudo)]
    assert "SEG" in mods and "SR" in mods
    # o residente não pede
    with pytest.raises(urllib.error.HTTPError):
        _api(servidor, "/api/web/ia/pedir", {"study": servidor.estudo, "tipo": ext["tipo"], "serie": servidor.serie},
             tok=_token(servidor, "res", "resid123"))


def test_modelo_externo_na_aba_do_navegador(servidor, tmp_path, monkeypatch):
    pw = pytest.importorskip("playwright.sync_api")
    from ipe.ai import externos as X
    sys.path.insert(0, str(Path(__file__).parent))
    from test_modelos_externos import _modelo_local
    monkeypatch.setattr(X, "pasta_padrao", lambda: tmp_path / "nada")
    st = servidor.settings
    m = _modelo_local(tmp_path, {"modalidades": [], "descricao": "Meu modelo de teste"})
    X.adicionar(st, m)
    st.set(X.CHAVE_LIGADO, True)
    X.confiar(st, m)
    srv = servidor
    erros = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        pg.on("pageerror", lambda e: erros.append(str(e)))
        pg.goto(f"http://127.0.0.1:{srv.port}/web/")
        pg.evaluate("() => localStorage.setItem('ipe.web.painelDir', 'true')")
        pg.fill("#usuario", "admin")
        pg.fill("#senha", "admin123")
        pg.click("button[type=submit]")
        pg.wait_for_selector("table.lista tbody tr")
        pg.locator("table.lista tbody tr").first.dblclick()
        pg.wait_for_selector(".quadro canvas")
        pg.locator(".lateral .abas button[data-aba='IA']").click()
        linha = pg.locator(".aba-ia .ferramenta-ia[data-tipo='externo:teste']")
        assert _esperar(srv, lambda: linha.count() == 1, 20)
        assert "Teste local" in linha.inner_text() and "modelo externo · pesquisa" in linha.inner_text()
        assert linha.get_attribute("title") == "Meu modelo de teste"
        assert linha.locator("button").is_enabled()
        faltam = pg.evaluate("() => [...(window.__ipeFaltam || [])]")
        assert not [f for f in faltam if "modelo" in f.lower() or "série vai" in f], faltam
        b.close()
    assert not erros, erros
