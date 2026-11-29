"""0.100.37: o servidor central compartilha nós de busca com os clientes. O Ipê cliente e o Ipê Web buscam no PACS e
baixam pelo servidor; o exame entra no banco do servidor. O "PACS" é um nó de teste em loopback."""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_network import Node  # noqa: E402


@pytest.fixture()
def servidor(env, tmp_path, sample_dir):
    from PySide6.QtWidgets import QApplication

    from ipe.auth.backend import LocalAuth
    from ipe.central.server import CentralServer
    from ipe.core.config import Settings
    from ipe.importer.scanner import Importer
    from ipe.network.service import NetworkService
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    LocalAuth(repo).create_first_admin("admin", "Administrador", "admin123")
    repo.save_user({"username": "res", "full_name": "Residente", "role": "residente", "password": "resid123"})
    repo.save_user({"username": "med", "full_name": "Médica", "role": "medico", "password": "medic123"})
    pacs = Node(tmp_path / "pacs", "PACS")
    Importer(pacs.db, pacs.storage).import_paths([sample_dir])
    assert pacs.server.start()
    # o PACS conhece o servidor (C-MOVE não; o servidor baixa por C-GET)
    no = repo.save_node(pacs.as_node())
    st = Settings(paths.settings_file)
    net = NetworkService(db, repo, paths.storage, st)
    srv = CentralServer(db, repo, paths.storage, port=0, host="127.0.0.1")
    srv.settings, srv.net = st, net
    srv.start()
    srv.app, srv.no, srv.pacs, srv.repo_, srv.paths = app, no, pacs, repo, paths
    estudo = next(r for r in pacs.repo.search_studies() if r.accession == "ACC1001")
    srv.estudo = estudo.study_uid
    yield srv
    srv.stop()
    net.shutdown()
    pacs.close()


def _token(srv, u="admin", p="admin123"):
    req = urllib.request.Request(f"http://127.0.0.1:{srv.port}/api/login", method="POST",
                                 data=json.dumps({"username": u, "password": p}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())["token"]


def _api(srv, rota, corpo=None, tok=None):
    tok = tok or _token(srv)
    req = urllib.request.Request(f"http://127.0.0.1:{srv.port}{rota}", method="POST" if corpo is not None else "GET",
                                 data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def _esperar(srv, f, t=60.0):
    fim = time.time() + t
    while time.time() < fim:
        srv.app.processEvents()             # a resposta da fila de rede volta pela linha da tela
        if f():
            return True
        time.sleep(0.1)
    return f()


def _compartilhar(srv, sim=True):
    srv.repo_.save_node({"id": srv.no, "compartilhar_clientes": sim})


def test_no_so_aparece_quando_compartilhado(servidor):
    assert _api(servidor, "/api/web/pacs/nos")["nos"] == []
    _compartilhar(servidor)
    r = _api(servidor, "/api/web/pacs/nos")
    assert [n["nome"] for n in r["nos"]] == ["PACS"] and r["baixar"]
    assert set(r["nos"][0]) == {"id", "nome", "busca", "anteriores", "dicomweb"}    # sem endereço, AE nem senha


def test_navegador_busca_e_baixa_para_o_banco_do_servidor(servidor):
    _compartilhar(servidor)
    tok = _token(servidor, "res", "resid123")
    with pytest.raises(urllib.error.HTTPError) as e:
        _api(servidor, "/api/web/pacs/buscar", {"no": servidor.no, "filtros": {}}, tok)
    assert e.value.code == 400                                                  # sem filtro: não pesa no PACS
    r = _api(servidor, "/api/web/pacs/buscar", {"no": servidor.no, "filtros": {"accession": "ACC1001"}}, tok)
    assert len(r["estudos"]) == 1 and r["estudos"][0]["study_uid"] == servidor.estudo
    assert not r["estudos"][0]["no_servidor"]
    se = _api(servidor, "/api/web/pacs/series", {"no": servidor.no, "study": servidor.estudo}, tok)
    assert len(se["series"]) == 1 and se["series"][0]["num_images"] == 60
    with pytest.raises(urllib.error.HTTPError) as e:                           # o banco de outro: não
        _api(servidor, "/api/web/pacs/baixar", {"no": servidor.no, "study": servidor.estudo, "banco": ["med", ""]},
             tok)
    assert e.value.code == 403
    d = _api(servidor, "/api/web/pacs/baixar", {"no": servidor.no, "study": servidor.estudo, "rotulo": "TC",
                                                 "banco": ["res", ""]}, tok)["download"]
    assert _esperar(servidor, lambda: _api(servidor, "/api/web/pacs/downloads", tok=tok)["downloads"][0]["estado"]
                    in ("done", "error"))
    feito = _api(servidor, "/api/web/pacs/downloads", tok=tok)["downloads"][0]
    assert feito["id"] == d["id"] and feito["estado"] == "done", feito
    assert servidor.repo_.counts()["instances"] >= 60
    info = servidor.repo_.study_info(servidor.estudo)
    assert info is not None and info.get("dono") == "res"                      # no banco de quem pediu
    r = _api(servidor, "/api/web/pacs/buscar", {"no": servidor.no, "filtros": {"accession": "ACC1001"}}, tok)
    assert r["estudos"][0]["no_servidor"]
    # outro usuário não vê os downloads dele
    assert _api(servidor, "/api/web/pacs/downloads", tok=_token(servidor, "med", "medic123"))["downloads"] == []
    acoes = [a["action"] for a in servidor.repo_.access_log(limit=50)]
    assert "busca" in acoes and "baixar" in acoes


def test_sem_permissao_de_buscar(servidor):
    _compartilhar(servidor)
    roles = {"residente": ["view"]}
    servidor.repo_.set_app_setting("roles", roles)
    tok = _token(servidor, "res", "resid123")
    for rota in ("/api/web/pacs/nos",):
        with pytest.raises(urllib.error.HTTPError) as e:
            _api(servidor, rota, None, tok)
        assert e.value.code == 403


def test_cliente_busca_e_baixa_pelo_servidor(servidor, tmp_path):
    """O Ipê cliente: os nós do servidor entram na lista de busca, e o download vai para o servidor."""
    from ipe.central.client_repo import ClientRepository
    from ipe.central.remote import RemoteClient
    from ipe.core.config import Settings
    from ipe.db.repository import Repository
    from ipe.db.session import Database
    from ipe.network import nodes as NODES
    from ipe.network.service import NetworkService
    _compartilhar(servidor)
    cli = RemoteClient(f"http://127.0.0.1:{servidor.port}")
    cli.login("med", "medic123")
    cache = Database(tmp_path / "cache" / "cache.sqlite")
    repo = ClientRepository(Repository(cache), cli, tmp_path / "cache" / "Storage")
    assert repo.nodes(gerenciar=True) == []                                    # a configuração não mostra
    nos = [n for n in repo.nodes(only_active=True) if n["kind"] in NODES.CONSULTA]
    assert len(nos) == 1 and nos[0]["kind"] == "servidor" and nos[0]["id"] == -servidor.no
    assert repo.node(-servidor.no)["name"] == "PACS (pelo servidor)"
    assert NODES.search_nodes(repo) == nos and NODES.prior_candidates(repo) == nos
    net = NetworkService(cache, repo, tmp_path / "cache" / "Storage", Settings(tmp_path / "c.json"))
    try:
        assert net.identities_for(nos[0]) == []
        achou = {}
        net.search(nos, None, {"accession": "ACC1001"}, lambda r, e: achou.update(r=r, e=e))
        assert _esperar(servidor, lambda: "r" in achou)
        resultados, erros = achou["r"]
        assert not erros and [x["study_uid"] for x in resultados] == [servidor.estudo]
        assert resultados[0]["node_id"] == -servidor.no
        series = {}
        net.series(nos[0], None, servidor.estudo, lambda r, e: series.update(r=r))
        assert _esperar(servidor, lambda: "r" in series) and series["r"][0]["num_images"] == 60
        job = net.retrieve(nos[0], None, servidor.estudo, "TC pelo servidor")
        assert _esperar(servidor, lambda: not job.active, 90)
        assert job.status == "done", job.message
        assert "banco do servidor" in job.message
        assert servidor.repo_.study_info(servidor.estudo) is not None           # no servidor
        assert not repo.local.study_uids_present([servidor.estudo])             # e não no cache
    finally:
        net.shutdown()


def test_pelo_navegador(servidor):
    """Ipê Web: o botão "Buscar no PACS…" na lista, a busca, o download pelo servidor e abrir o exame baixado."""
    pw = pytest.importorskip("playwright.sync_api")
    srv = servidor
    erros = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        pg = b.new_page(viewport={"width": 1500, "height": 950})
        pg.on("pageerror", lambda e: erros.append(str(e)))
        pg.goto(f"http://127.0.0.1:{srv.port}/web/")
        pg.fill("#usuario", "admin")
        pg.fill("#senha", "admin123")
        pg.click("button[type=submit]")
        pg.wait_for_selector("form.filtros")
        botao = pg.locator("form.filtros button:has-text('Buscar no PACS')")
        pg.wait_for_timeout(800)
        assert not botao.is_visible()                                  # nada compartilhado: sem o botão
        _compartilhar(srv)
        pg.reload()
        pg.wait_for_selector("form.filtros button:has-text('Buscar no PACS'):visible")
        botao.click()
        pg.wait_for_selector(".tela-pacs")
        pg.fill(".tela-pacs input[aria-label='Acesso']", "ACC1001")
        pg.click(".tela-pacs button.primario")
        pg.wait_for_selector(".lista-pacs tbody tr")
        assert pg.locator(".lista-pacs tbody tr").count() == 1
        pg.click(".lista-pacs button.baixar")
        assert _esperar(srv, lambda: pg.locator(".downloads-pacs .envio.done").count() == 1, 60), \
            pg.inner_text(".tela-pacs")
        assert srv.repo_.study_info(srv.estudo) is not None
        pg.click(".downloads-pacs button:has-text('Abrir o exame')")
        pg.wait_for_selector(".quadro canvas")
        b.close()
    assert not erros, erros


def test_janela_do_pacs_no_cliente(servidor, tmp_path):
    """0.100.45: na janela do PACS do cliente, o nó do servidor aparece (a lista é pedida de novo ao abrir), o
    "Como" some para ele, e uma falha passageira não deixa a lista vazia para sempre."""
    from ipe.central.client_repo import ClientRepository
    from ipe.central.remote import RemoteClient
    from ipe.core.config import Settings
    from ipe.db.repository import Repository
    from ipe.db.session import Database
    from ipe.network.service import NetworkService
    from ipe.ui.pacs_panel import PacsPanel
    cli = RemoteClient(f"http://127.0.0.1:{servidor.port}")
    cli.login("med", "medic123")
    cache = Database(tmp_path / "cache" / "cache.sqlite")
    repo = ClientRepository(Repository(cache), cli, tmp_path / "cache" / "Storage")
    net = NetworkService(cache, repo, tmp_path / "cache" / "Storage", Settings(tmp_path / "c.json"))
    try:
        p = PacsPanel(net, repo)
        assert "Compartilhar com os clientes" in p.node.itemText(0)          # nada compartilhado ainda
        _compartilhar(servidor)
        p.refresh_nodes(recarregar=True)
        assert p.node.itemText(0) == "PACS (pelo servidor)" and p.node.currentData() == -servidor.no
        assert p._single_node()["kind"] == "servidor", p._single_node()
        assert p.identity.isHidden() and not p.lbl_servidor.isHidden()
        # o servidor falha uma vez: a falha aparece e não fica guardada
        real = cli.rpc

        def falha(m, *a, **k):
            if m == "pacs_nos":
                raise RuntimeError("caiu")
            return real(m, *a, **k)
        cli.rpc = falha
        p.refresh_nodes(recarregar=True)
        assert "caiu" in p.node.itemText(0)
        cli.rpc = real
        p.refresh_nodes()
        assert p.node.itemText(0) == "PACS (pelo servidor)"
    finally:
        net.shutdown()


def test_navegador_hoje_ontem_numero_e_ordenar(servidor):
    """0.100.80: na busca do PACS do Ipê Web — os botões Hoje e Ontem, o nº do exame (Study ID) e as colunas que
    ordenam (clicar de novo inverte)."""
    import datetime as dt
    pw = pytest.importorskip("playwright.sync_api")
    srv = servidor
    _compartilhar(srv)
    hoje = dt.date.today().strftime("%Y%m%d")
    de_hoje = [r for r in srv.pacs.repo.search_studies() if r.study_date == hoje]
    assert de_hoje
    erros = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        pg = b.new_page(viewport={"width": 1500, "height": 950})
        pg.on("pageerror", lambda e: erros.append(str(e)))
        pg.goto(f"http://127.0.0.1:{srv.port}/web/")
        pg.fill("#usuario", "admin")
        pg.fill("#senha", "admin123")
        pg.click("button[type=submit]")
        pg.click("form.filtros button:has-text('Buscar no PACS')")
        pg.wait_for_selector(".tela-pacs")
        # Hoje: põe a data de hoje nos dois campos e busca
        pg.click(".tela-pacs button:has-text('Hoje')")
        pg.wait_for_selector(".lista-pacs tbody tr")
        iso = dt.date.today().isoformat()
        assert pg.input_value(".tela-pacs input[type=date] >> nth=0") == iso
        assert pg.input_value(".tela-pacs input[type=date] >> nth=1") == iso
        assert pg.locator(".lista-pacs tbody tr").count() == len(de_hoje)
        # ordenar pelo paciente: A→Z, de novo Z→A
        nomes = lambda: [pg.inner_text(f".lista-pacs tbody tr >> nth={i} >> td >> nth=1")  # noqa: E731
                         for i in range(pg.locator(".lista-pacs tbody tr").count())]
        pg.click(".lista-pacs th[data-col=patient_name]")
        asc = nomes()
        assert asc == sorted(asc, key=str.casefold)
        assert pg.get_attribute(".lista-pacs th[data-col=patient_name]", "aria-sort") == "ascending"
        pg.click(".lista-pacs th[data-col=patient_name]")
        assert nomes() == asc[::-1]
        assert pg.get_attribute(".lista-pacs th[data-col=patient_name]", "aria-sort") == "descending"
        # Ontem
        pg.click(".tela-pacs button:has-text('Ontem')")
        ontem = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        pg.wait_for_function(f"() => document.querySelector('.tela-pacs input[type=date]').value === '{ontem}'")
        # nº do exame (Study ID) sozinho já é filtro aceito; a coluna mostra o Study ID
        pg.fill(".tela-pacs input[type=date] >> nth=0", "")
        pg.fill(".tela-pacs input[type=date] >> nth=1", "")
        pg.fill(".tela-pacs input[aria-label='Nº do exame']", "1")
        pg.click(".tela-pacs button.primario")
        pg.wait_for_function("() => document.querySelectorAll('.lista-pacs tbody tr').length > 0")
        assert pg.inner_text(".lista-pacs tbody tr >> nth=0 >> td >> nth=4") == "1"
        b.close()
    assert not erros, erros


def test_numero_do_exame_vai_na_consulta():
    from ipe.network.client import linha_estudo, query_estudos
    q = query_estudos(study_id=" 4567 ")
    assert q.StudyID == "4567"
    q.StudyInstanceUID = "1.2.3"
    assert linha_estudo(q)["study_id"] == "4567"
    assert query_estudos().StudyID == ""                 # vazio: só pede de volta


def _cliente(servidor, tmp_path):
    from ipe.central.client_repo import ClientRepository
    from ipe.central.remote import RemoteClient
    from ipe.core.config import Settings
    from ipe.db.repository import Repository
    from ipe.db.session import Database
    from ipe.network.service import NetworkService
    _compartilhar(servidor)
    cli = RemoteClient(f"http://127.0.0.1:{servidor.port}")
    cli.login("admin", "admin123")
    cache = Database(tmp_path / "cache" / "cache.sqlite")
    repo = ClientRepository(Repository(cache), cli, tmp_path / "cache" / "Storage")
    net = NetworkService(cache, repo, tmp_path / "cache" / "Storage", Settings(tmp_path / "c.json"))
    return repo, net


def test_baixar_direto_para_o_cliente(servidor, tmp_path):
    """0.100.110: o servidor baixa do PACS, o cliente traz para o banco dele e o servidor apaga a cópia dele (o exame
    não estava lá antes). As regras de chegada do servidor não rodam no exame de passagem."""
    repo, net = _cliente(servidor, tmp_path)
    try:
        no = repo.node(-servidor.no)
        job = net.retrieve(no, None, servidor.estudo, "TC direto", para_cliente=True)
        assert job.para_cliente
        assert _esperar(servidor, lambda: not job.active, 120)
        assert job.status == "done", job.message
        assert "apagado do servidor" in job.message, job.message
        assert repo.local.study_uids_present([servidor.estudo])                 # aqui, inteiro
        assert repo.local.imagens_por_exame([servidor.estudo])[servidor.estudo] == 60
        assert servidor.repo_.study_info(servidor.estudo) is None               # e saiu do servidor
        acoes = [a["action"] for a in servidor.repo_.access_log(limit=50)]
        assert "transito_apagado" in acoes
        srv_job = next(j for j in servidor.net.jobs if j.id == job.servidor_id)
        assert srv_job.transito and "passagem" in srv_job.label
    finally:
        net.shutdown()


def test_direto_para_o_cliente_nao_apaga_o_que_ja_estava_no_servidor(servidor, tmp_path):
    repo, net = _cliente(servidor, tmp_path)
    try:
        no = repo.node(-servidor.no)
        antes = net.retrieve(no, None, servidor.estudo, "TC no servidor")             # entra no servidor primeiro
        assert _esperar(servidor, lambda: not antes.active, 120) and antes.status == "done"
        job = net.retrieve(no, None, servidor.estudo, "TC direto", para_cliente=True)
        assert _esperar(servidor, lambda: not job.active, 120)
        assert job.status == "done", job.message
        assert "fica lá" in job.message, job.message
        assert repo.local.study_uids_present([servidor.estudo])
        assert servidor.repo_.study_info(servidor.estudo) is not None           # continua no servidor
        # outro usuário não confirma a cópia do download de outro; e o "copiado" com menos imagens não apaga
        from ipe.central import pacs_servidor as PS
        from ipe.auth.session import UserSession
        outro = UserSession(username="med", full_name="", role="medico", user_id=None, perms={"view"})
        with pytest.raises(KeyError):
            PS.copiado(servidor, outro, job.servidor_id, 60)
    finally:
        net.shutdown()


def test_direto_para_o_cliente_com_serie_escolhida_traz_so_a_serie(servidor, tmp_path):
    """0.100.140: baixar UMA série do PACS direto para o cliente não traz o exame inteiro, mesmo que o exame já
    esteja inteiro no servidor."""
    repo, net = _cliente(servidor, tmp_path)
    try:
        series = list(servidor.pacs.repo.series_for_study(servidor.estudo))
        if len(series) < 2:                       # a amostra tem uma série só: junta uma segunda ao exame do PACS
            import pydicom
            from pydicom.uid import generate_uid

            from ipe.importer.scanner import Importer
            extra = tmp_path / "extra"
            extra.mkdir()
            nova = generate_uid()
            for i, f in enumerate(servidor.pacs.repo.files_for_study(servidor.estudo)[:4]):
                ds = pydicom.dcmread(f)
                ds.SeriesInstanceUID, ds.SOPInstanceUID = nova, generate_uid()
                ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
                ds.SeriesNumber, ds.SeriesDescription, ds.InstanceNumber = 99, "SEGUNDA", i + 1
                ds.save_as(extra / f"x{i}.dcm")
            Importer(servidor.pacs.db, servidor.pacs.storage).import_paths([extra])
            series = list(servidor.pacs.repo.series_for_study(servidor.estudo))
        assert len(series) >= 2
        no = repo.node(-servidor.no)
        antes = net.retrieve(no, None, servidor.estudo, "TC no servidor")           # o exame inteiro já está lá
        assert _esperar(servidor, lambda: not antes.active, 120) and antes.status == "done"
        escolhida = series[0]
        job = net.retrieve(no, None, servidor.estudo, "TC uma série", [escolhida.series_uid], para_cliente=True)
        assert _esperar(servidor, lambda: not job.active, 120)
        assert job.status == "done", job.message
        locais = {s.series_uid: s.num_images for s in repo.local.series_for_study(servidor.estudo)}
        assert list(locais) == [escolhida.series_uid]
        assert locais[escolhida.series_uid] == escolhida.num_images
    finally:
        net.shutdown()


def _exame_de_duas_series(servidor, tmp_path):
    import pydicom
    from pydicom.uid import generate_uid

    from ipe.importer.scanner import Importer
    series = list(servidor.pacs.repo.series_for_study(servidor.estudo))
    if len(series) < 2:
        extra = tmp_path / "extra"
        extra.mkdir()
        nova = generate_uid()
        for i, f in enumerate(servidor.pacs.repo.files_for_study(servidor.estudo)[:4]):
            ds = pydicom.dcmread(f)
            ds.SeriesInstanceUID, ds.SOPInstanceUID = nova, generate_uid()
            ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
            ds.SeriesNumber, ds.SeriesDescription, ds.InstanceNumber = 99, "SEGUNDA", i + 1
            ds.save_as(extra / f"x{i}.dcm")
        Importer(servidor.pacs.db, servidor.pacs.storage).import_paths([extra])
        series = list(servidor.pacs.repo.series_for_study(servidor.estudo))
    return series


def test_direto_para_o_cliente_exame_novo_baixa_so_a_serie_no_servidor_tambem(servidor, tmp_path):
    """0.100.141: o servidor também baixa só a série escolhida (não o exame inteiro) quando é passagem."""
    repo, net = _cliente(servidor, tmp_path)
    try:
        series = _exame_de_duas_series(servidor, tmp_path)
        escolhida = series[-1]
        no = repo.node(-servidor.no)
        job = net.retrieve(no, None, servidor.estudo, "TC uma série", [escolhida.series_uid], para_cliente=True)
        assert _esperar(servidor, lambda: not job.active, 120)
        assert job.status == "done", job.message
        srv_job = next(j for j in servidor.net.jobs if j.id == job.servidor_id)
        assert list(srv_job.series_uids) == [escolhida.series_uid]
        assert srv_job.done_series == {escolhida.series_uid}
        assert [s.series_uid for s in repo.local.series_for_study(servidor.estudo)] == [escolhida.series_uid]
    finally:
        net.shutdown()


def test_painel_serie_selecionada_sem_marca_baixa_so_ela(servidor, tmp_path):
    """0.100.141: selecionar a linha da série (ou duplo clique) vale como pedir só aquela série."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

    from ipe.ui.pacs_panel import PacsPanel
    tree = QTreeWidget()
    top = QTreeWidgetItem(tree)
    filhos = []
    for u in ("a", "b", "c"):
        c = QTreeWidgetItem(top)
        c.setData(0, Qt.UserRole + 1, {"series_uid": u})
        c.setFlags(c.flags() | Qt.ItemIsUserCheckable)
        c.setCheckState(0, Qt.Unchecked)
        filhos.append(c)
    f = PacsPanel._series_marcadas
    assert f(None, top) == []                         # nada pedido = exame inteiro
    filhos[1].setSelected(True)
    assert [x["series_uid"] for x in f(None, top)] == ["b"]
    filhos[2].setCheckState(0, Qt.Checked)            # com ✔, vale o ✔
    assert [x["series_uid"] for x in f(None, top)] == ["c"]


def test_botao_direto_para_o_cliente_so_no_cliente(servidor, tmp_path):
    from ipe.ui.pacs_panel import PacsPanel
    repo, net = _cliente(servidor, tmp_path)
    try:
        p = PacsPanel(net, repo)
        assert not p.b_cliente.isHidden()
        p.results.clear()
        from PySide6.QtWidgets import QTreeWidgetItem
        it = QTreeWidgetItem(["x"])
        it.setData(0, 0x0100, {"node_id": -servidor.no, "study_uid": servidor.estudo, "patient_name": "", "study_date": "",
                               "modalities": "", "description": "", "num_images": 60})
        p.results.addTopLevelItem(it)
        it.setSelected(True)
        textos = [a.text() for a in p.menu_dos_resultados().actions()]
        assert "Baixar direto para o cliente" in textos
    finally:
        net.shutdown()
    p2 = PacsPanel(servidor.net, servidor.repo_)                                 # no servidor/autônomo: não tem
    assert p2.b_cliente.isHidden()


def _local_ativo(servidor, tmp_path, com_central=True):
    """0.100.127: o cliente com um banco deste computador (HD externo) como local ativo; o servidor central fica à parte."""
    from ipe.auth import session as S
    from ipe.auth.session import UserSession
    from ipe.core.config import Settings
    from ipe.db.repository import Repository
    from ipe.db.session import Database
    from ipe.network.service import NetworkService
    repo, net_central = _cliente(servidor, tmp_path)
    S.set_current(UserSession(username="admin", full_name="", role="admin", user_id=None, perms={"view"}))
    hd_db = Database(tmp_path / "hd" / "hd.sqlite")
    hd = Repository(hd_db)
    net = NetworkService(hd_db, hd, tmp_path / "hd" / "Storage", Settings(tmp_path / "hd.json"))
    net.central_repo = repo if com_central else None
    return repo, hd, net, net_central


def test_pacs_pelo_servidor_com_banco_local_ativo_traz_o_exame_para_o_hd(servidor, tmp_path):
    """Com o HD externo ativo o PACS (nó do servidor) deu `'Repository' object has no attribute 'client'` e o exame
    ficava só no servidor. Agora o exame vem para o banco ativo e o servidor apaga a cópia dele."""
    repo, hd, net, net_central = _local_ativo(servidor, tmp_path)
    try:
        no = repo.node(-servidor.no)
        assert net.servidor_central() is repo and not net._local_e_o_servidor()
        job = net.retrieve(no, None, servidor.estudo, "TC para o HD")      # sem pedir "direto": o local ativo não é o servidor
        assert job.para_cliente
        assert _esperar(servidor, lambda: not job.active, 180)
        assert job.status == "done", job.message
        assert "apagado do servidor" in job.message, job.message
        assert hd.imagens_por_exame([servidor.estudo])[servidor.estudo] == 60      # no HD, inteiro
        assert servidor.repo_.study_info(servidor.estudo) is None                  # e fora do servidor
    finally:
        net.shutdown()
        net_central.shutdown()


def test_pacs_pelo_servidor_sem_conexao_com_o_servidor_diz_o_motivo(servidor, tmp_path):
    repo, hd, net, net_central = _local_ativo(servidor, tmp_path, com_central=False)
    try:
        no = repo.node(-servidor.no)
        job = net.retrieve(no, None, servidor.estudo, "TC sem servidor")
        assert _esperar(servidor, lambda: not job.active, 60)
        assert job.status == "error" and "conexão com o servidor" in job.message, (job.status, job.message)
        assert hd.study_info(servidor.estudo) is None
    finally:
        net.shutdown()
        net_central.shutdown()


def test_nos_do_servidor_aparecem_com_o_banco_local_ativo(servidor, tmp_path):
    """0.100.129: com o HD externo ativo a lista de nós do PACS vazia; agora traz os do servidor (e resolve o id negativo)."""
    repo, hd, net, net_central = _local_ativo(servidor, tmp_path)
    try:
        assert any(n["kind"] == "servidor" for n in hd.nodes(only_active=True))
        no = hd.node(-servidor.no)
        assert no is not None and no["kind"] == "servidor"
        assert all(n["kind"] != "servidor" for n in hd.nodes(todos=True))       # a tela de configuração/máquina só vê os locais
        net.central_repo = None
        assert not any(n["kind"] == "servidor" for n in hd.nodes(only_active=True))
    finally:
        net.shutdown()
        net_central.shutdown()
