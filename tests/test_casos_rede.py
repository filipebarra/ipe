"""0.100.146: pacote de casos na rede (lançador com rede e palavra-chave) e publicado no servidor (/casosmama/)."""
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_pacote_casos import pacote  # noqa: E402,F401  (fixture)

from ipe.casos import pacote as PC  # noqa: E402
from ipe.central import casos_publicados as CP  # noqa: E402


class _NaoSegue(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _pedir(url, dados=None, cab=None):
    """(código, corpo, cabeçalhos) sem seguir redirecionamentos."""
    req = urllib.request.Request(url, data=dados, headers=cab or {}, method="POST" if dados is not None else "GET")
    op = urllib.request.build_opener(_NaoSegue)
    try:
        with op.open(req, timeout=20) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def test_nome_da_pasta():
    assert CP.nome_valido("Casos Mama!") == "casos-mama"
    assert CP.nome_valido("  Ação Mamária ") == "acao-mamaria"
    assert CP.nome_valido("api") == "" and CP.nome_valido("web") == "" and CP.nome_valido("///") == ""


def test_servir_json_do_pacote(tmp_path):
    PC.gravar_servir(tmp_path, rede=True, palavra="mama", porta=8123)
    d = json.loads((tmp_path / "casos" / "servir.json").read_text())
    assert d["rede"] is True and d["porta"] == 8123 and "mama" not in json.dumps(d)
    import hashlib
    assert d["palavra_sha256"] == hashlib.sha256((d["sal"] + "mama").encode()).hexdigest()
    PC.gravar_servir(tmp_path)                           # sem nada: o arquivo some (acesso só neste computador)
    assert not (tmp_path / "casos" / "servir.json").exists()


def test_exporta_com_rede_e_sem_lancadores(pacote, tmp_path, env):  # noqa: F811
    repo, lid, _destino, _r, _x = pacote
    d1 = tmp_path / "rede"
    PC.exportar(repo, lid, d1, rede=True, palavra="aula")
    assert json.loads((d1 / "casos" / "servir.json").read_text())["rede"] is True
    assert "intranet" in (d1 / "LEIA-ME.txt").read_text(encoding="utf-8")
    d2 = tmp_path / "servidor"
    PC.exportar(repo, lid, d2, lancadores=False)
    assert not (d2 / "LEIA-ME.txt").exists() and not (d2 / "casos" / "servir.json").exists()
    assert (d2 / "index.html").is_file() and (d2 / "casos" / "casos.json").is_file()


@pytest.fixture()
def servidor_casos(env, pacote, tmp_path):  # noqa: F811
    from ipe.central.server import CentralServer
    paths, db, repo = env
    srv = CentralServer(db, repo, paths.storage, port=0, host="127.0.0.1")
    srv.start()
    montada = srv.casos.pasta_nova("casosmama")
    PC.exportar(pacote[0], pacote[1], montada, lancadores=False)
    srv.casos.publicar("casosmama", montada, "Aula de mama", "mama", 2, 1000)
    yield srv
    srv.stop()


def test_publicado_com_palavra_chave(servidor_casos):
    srv = servidor_casos
    base = f"http://127.0.0.1:{srv.port}"
    assert [x["nome"] for x in srv.casos.listar()] == ["casosmama"] and srv.casos.listar()[0]["com_palavra"]
    cod, _, cab = _pedir(base + "/casosmama")
    assert cod == 301 and cab["Location"] == "/casosmama/"
    cod, corpo, _ = _pedir(base + "/casosmama/", cab={"Accept": "text/html"})
    assert cod == 401 and b"Palavra-chave" in corpo and b"casos.json" not in corpo
    assert _pedir(base + "/casosmama/casos/casos.json")[0] == 401
    cod, corpo, _ = _pedir(base + "/casosmama/__entrar", urllib.parse.urlencode({"palavra": "errada"}).encode())
    assert cod == 401 and b"errada" in corpo
    cod, _, cab = _pedir(base + "/casosmama/__entrar", urllib.parse.urlencode({"palavra": "mama"}).encode())
    assert cod == 303 and cab["Location"] == "/casosmama/"
    cookie = cab["Set-Cookie"].split(";")[0]
    assert "Path=/casosmama" in cab["Set-Cookie"] and "HttpOnly" in cab["Set-Cookie"]
    cod, corpo, cab = _pedir(base + "/casosmama/", cab={"Cookie": cookie})
    assert cod == 200 and b"<html" in corpo.lower() and cab["Content-Type"].startswith("text/html")
    cod, corpo, _ = _pedir(base + "/casosmama/casos/casos.json", cab={"Cookie": cookie})
    assert cod == 200 and json.loads(corpo)["titulo"] == "Aula de tórax"
    cod, _, cab = _pedir(base + "/casosmama/casos/casos.json", cab={"Cookie": cookie})
    etag = cab["ETag"]
    assert _pedir(base + "/casosmama/casos/casos.json", cab={"Cookie": cookie, "If-None-Match": etag})[0] == 304
    # saída da pasta: não vale, nem com a palavra-chave
    assert _pedir(base + "/casosmama/..%2f..%2fpublicados.json", cab={"Cookie": cookie})[0] == 404
    assert _pedir(base + "/casosmama/casos/servir.json", cab={"Cookie": cookie})[0] == 404
    # o resto do servidor continua pedindo o login do Ipê
    assert _pedir(base + "/api/ping")[0] == 200
    assert _pedir(base + "/api/web/exames")[0] in (401, 404)


def test_bloqueia_depois_de_cinco_erros(servidor_casos):
    base = f"http://127.0.0.1:{servidor_casos.port}"
    CP._TENTATIVAS.clear()
    for _ in range(5):
        assert _pedir(base + "/casosmama/__entrar", b"palavra=x")[0] == 401
    assert _pedir(base + "/casosmama/__entrar", b"palavra=mama")[0] == 429
    CP._TENTATIVAS.clear()


def test_trocar_palavra_livre_e_tirar_do_ar(servidor_casos):
    srv = servidor_casos
    base = f"http://127.0.0.1:{srv.port}"
    srv.casos.trocar_palavra("casosmama", "")                  # acesso livre
    assert _pedir(base + "/casosmama/casos/casos.json")[0] == 200
    srv.casos.trocar_palavra("casosmama", "nova")
    assert _pedir(base + "/casosmama/casos/casos.json")[0] == 401
    assert srv.casos.tirar("casosmama") is True
    assert not srv.casos.pasta("casosmama").exists()
    assert _pedir(base + "/casosmama/")[0] in (302, 401, 404)    # não é mais um caso: cai nas rotas do servidor
    assert srv.casos.listar() == []


def test_publicar_de_novo_troca_tudo(servidor_casos, pacote):  # noqa: F811
    srv = servidor_casos
    montada = srv.casos.pasta_nova("casosmama")
    PC.exportar(pacote[0], pacote[1], montada, titulo="Segunda versão", lancadores=False)
    srv.casos.publicar("casosmama", montada, "Segunda versão", "", 2, 5)
    base = f"http://127.0.0.1:{srv.port}"
    cod, corpo, _ = _pedir(base + "/casosmama/casos/casos.json")
    assert cod == 200 and json.loads(corpo)["titulo"] == "Segunda versão"
    assert not any(p.name.startswith((".novo", ".velho")) for p in srv.casos.raiz.iterdir())


def test_enderecos(servidor_casos):
    urls = CP.enderecos(servidor_casos, "casosmama")
    assert urls[-1] == f"http://127.0.0.1:{servidor_casos.port}/casosmama/"
    assert all(u.endswith("/casosmama/") for u in urls)


@pytest.mark.skipif(shutil.which("go") is None, reason="sem o Go para compilar o lançador")
def test_lancador_na_rede_com_palavra(pacote, tmp_path):  # noqa: F811
    repo, lid, _d, _r, _x = pacote
    pasta = tmp_path / "rede"
    PC.exportar(repo, lid, pasta, rede=True, palavra="aula", porta=0)
    exe = tmp_path / "lancador"
    fonte = Path(__file__).resolve().parent.parent / "tools" / "lancador"
    subprocess.run(["go", "build", "-o", str(exe), "."], cwd=fonte, check=True, env={**__import__("os").environ, "CGO_ENABLED": "0"})
    shutil.copy2(exe, pasta / "abrir")
    from test_network import free_port
    porta = free_port()
    proc = subprocess.Popen([str(pasta / "abrir"), "-sem-navegador", "-porta", str(porta)], cwd=pasta,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        base = f"http://127.0.0.1:{porta}"
        for _ in range(50):
            try:
                _pedir(base + "/")
                break
            except OSError:
                time.sleep(0.2)
        assert _pedir(base + "/casos/casos.json")[0] == 401
        assert _pedir(base + "/", cab={"Accept": "text/html"})[0] == 401
        assert _pedir(base + "/__entrar", b"palavra=errada")[0] == 401
        cod, _, cab = _pedir(base + "/__entrar", b"palavra=aula")
        assert cod == 303
        ck = cab["Set-Cookie"].split(";")[0]
        assert _pedir(base + "/casos/casos.json", cab={"Cookie": ck})[0] == 200
        assert _pedir(base + "/casos/servir.json", cab={"Cookie": ck})[0] == 404
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        out = proc.stdout.read().decode("utf-8", "ignore")
    assert "Na rede" in out and "palavra-chave" in out.lower()


def test_publicado_no_navegador(env, pacote):  # noqa: F811
    """O Ipê Web em modo caso abre dentro de /casosmama/ (palavra-chave, depois a lista de casos), por um endereço de
    rede comum (http, sem ser localhost) como o de quem abre pela intranet."""
    from ipe.central import web as WEB
    if not WEB.site_instalado():
        pytest.skip("o site (web_dist) não foi construído")
    pw = pytest.importorskip("playwright.sync_api")
    from ipe.central.server import CentralServer
    paths, db, repo = env
    srv = CentralServer(db, repo, paths.storage, port=0, host="0.0.0.0")
    srv.start()
    try:
        montada = srv.casos.pasta_nova("casosmama")
        PC.exportar(pacote[0], pacote[1], montada, lancadores=False)
        srv.casos.publicar("casosmama", montada, "Aula de tórax", "mama", 2, 1)
        host = next((e.split("//")[1].split(":")[0] for e in CP.enderecos(srv, "casosmama")
                     if "127.0.0.1" not in e and not e.split("//")[1][0].isalpha()), "127.0.0.1")
        erros = []
        with pw.sync_playwright() as p:
            b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            pg = b.new_page(viewport={"width": 1600, "height": 900})
            pg.on("pageerror", lambda e: erros.append(str(e)))
            pg.goto(f"http://{host}:{srv.port}/casosmama")
            pg.wait_for_selector("input[name=palavra]")
            pg.fill("input[name=palavra]", "errada")
            pg.click("button[type=submit]")
            pg.wait_for_selector(".e:has-text('errada')")
            pg.fill("input[name=palavra]", "mama")
            pg.click("button[type=submit]")
            pg.wait_for_selector(".cartao-caso", timeout=60000)
            assert pg.locator(".cartao-caso").count() == 2
            assert pg.url.rstrip("/").endswith("/casosmama") or "/casosmama/" in pg.url
            b.close()
        assert not erros, erros
    finally:
        srv.stop()


def test_janela_do_pacote(env, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QApplication, QMessageBox

    from ipe.ui.caselists import PacoteCasosDialog
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    sem = PacoteCasosDialog(None, {"name": "Aula", "count": 2}, None, None)
    assert not sem.r_srv.isEnabled() and sem.r_pasta.isChecked() and sem.c_rede.isEnabled()
    srv = SimpleNamespace(running=True, port=8043, scheme="http", casos=CP.Publicados(paths.storage.parent / "CP"))
    d = PacoteCasosDialog(None, {"name": "Aula", "count": 2}, srv, None)
    d.r_srv.setChecked(True)
    d.e_nome.setText("Casos Mama")
    app.processEvents()
    assert d.nome() == "casos-mama" and "8043/casos-mama/" in d.l_url.text() and not d.c_rede.isEnabled()
    assert d.b_ok.text() == "Publicar"
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: avisos.append(a[2]))
    d.r_palavra.setChecked(True)                     # palavra-chave marcada e em branco
    d._aceitar()
    assert avisos and d.result() == 0
    d.e_palavra.setText("  mama ")
    assert d.palavra() == "mama"
    d.r_livre.setChecked(True)
    assert d.palavra() == ""
    d._aceitar()
    assert d.result() == 1


def test_publicar_sem_servidor_avisa_em_vermelho_e_ativa_pela_janela(env):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QApplication

    from ipe.ui.caselists import PacoteCasosDialog
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    srv = SimpleNamespace(running=True, port=8043, scheme="http", casos=CP.Publicados(paths.storage.parent / "CP2"))
    d = PacoteCasosDialog(None, {"name": "Aula", "count": 2}, None, None, ativar=lambda: srv)
    d.show()
    app.processEvents()
    assert not d.r_srv.isEnabled() and "e05050" in d.r_srv.styleSheet()
    assert "ativar o servidor central" in d.l_aviso_srv.text() and "e05050" in d.l_aviso_srv.styleSheet()
    assert d.b_ativar.isVisible() and not d.b_pub.isVisible()
    d.b_ativar.click()                                       # liga ali mesmo
    app.processEvents()
    assert d.r_srv.isEnabled() and d.r_srv.isChecked() and d.r_srv.styleSheet() == ""
    assert not d.b_ativar.isVisible() and d.b_pub.isVisible() and d.b_ok.text() == "Publicar"
    assert "enquanto o Ipê estiver aberto" in d.l_aviso_srv.text()
    # desistir na confirmação: nada muda
    d2 = PacoteCasosDialog(None, {"name": "Aula", "count": 2}, None, None, ativar=lambda: None)
    d2.show()
    d2.b_ativar.click()
    assert not d2.r_srv.isEnabled() and d2.r_pasta.isChecked()
    # cliente de outro servidor: avisa e não oferece o botão
    d3 = PacoteCasosDialog(None, {"name": "Aula", "count": 2}, None, None, ativar=lambda: srv, cliente=True)
    d3.show()
    assert not d3.b_ativar.isVisible() and "cliente de outro servidor" in d3.l_aviso_srv.text()
