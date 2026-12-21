"""0.100.179: modelos de IA de terceiros — ver o resultado (1), rodar aqui (2) e num servidor (3)."""
import io
import json
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import pydicom
import pytest

from ipe.importer.scanner import Importer

SRC = str(Path(__file__).resolve().parents[1] / "src")


class _Cfg(dict):
    def set(self, k, v):
        self[k] = v

    def save(self):
        pass


def _ct(repo):
    st = {r.accession: r.study_uid for r in repo.search_studies()}
    uid = st["ACC1001"]
    se = next(s for s in repo.series_for_study(uid) if s.modality == "CT")
    return uid, se


def _mg(repo):
    for r in repo.search_studies():
        for s in repo.series_for_study(r.study_uid):
            if s.modality == "MG":
                return r.study_uid, s
    raise AssertionError


def _objetos(repo, uid, mod):
    from ipe.imaging import overlays as OV
    out = []
    for s in repo.series_for_study(uid):
        if s.modality == mod:
            for i in repo.instances_for_series(s.series_uid):
                ds = pydicom.dcmread(i["path"], force=True)
                out.append((s, ds, OV.parse_seg(ds, i["path"]) if mod == "SEG" else OV.parse_sr(ds)))
    return out


def test_manifesto_valida():
    from ipe.ai import externos as X
    with pytest.raises(X.Erro):
        X.de_dict({"nome": "sem id"})
    with pytest.raises(X.Erro, match="HTTPS"):
        X.de_dict({"id": "a", "nome": "A", "tipo": "remoto", "url": "http://exemplo.com/x"})
    with pytest.raises(X.Erro, match="DICOM"):
        X.de_dict({"id": "a", "nome": "A", "tipo": "remoto", "url": "https://exemplo.com/x", "formato": "dicom"})
    m = X.de_dict({"id": "a b/c", "nome": "A", "tipo": "remoto", "url": "http://localhost:9/x"})
    assert m.id == "abc" and m.destino() == "localhost:9"
    m = X.de_dict({"id": "x", "nome": "X", "comando": "python modelo.py {entrada} {saida}", "rotulos": {"1": "fígado"}})
    assert m.comando[0] == "python" and m.rotulos == {1: "fígado"}
    d = X.de_dict({"id": "d", "nome": "D", "tipo": "docker", "docker": {"imagem": "eu/modelo:1"}})
    assert "--network" in X._comando(d, Path("/tmp")) if X.shutil.which("docker") else True


def test_travas_de_seguranca(tmp_path, monkeypatch):
    from ipe.ai import externos as X
    monkeypatch.setattr(X, "pasta_padrao", lambda: tmp_path / "nada")
    cfg = _Cfg()
    p = X.criar_exemplo(tmp_path / "ex")
    m = X.ler_manifesto(p)
    X.adicionar(cfg, m)
    assert [x.id for x in X.modelos(cfg)] == ["exemplo-limiar"]
    assert X.pode_rodar(cfg, m)[0] is False                        # desligado por padrão
    cfg[X.CHAVE_LIGADO] = True
    assert "aceito" in X.pode_rodar(cfg, m)[1]                     # ainda não aceito
    X.confiar(cfg, m)
    assert X.pode_rodar(cfg, m) == (True, "")
    d = json.loads((p / X.ARQ_MANIFESTO).read_text())
    d["comando"] = ["{python}", "outro.py"]
    (p / X.ARQ_MANIFESTO).write_text(json.dumps(d))
    m2 = X.modelo(cfg, "exemplo-limiar")
    assert X.pode_rodar(cfg, m2)[0] is False                       # o comando mudou: pergunta de novo
    r = X.de_dict({"id": "r", "nome": "R", "tipo": "remoto", "url": "https://ia.exemplo.com/rodar"})
    X.adicionar(cfg, r)
    X.confiar(cfg, r)
    assert "remotos" in X.pode_rodar(cfg, r)[1]                    # os remotos têm a própria chave
    cfg[X.CHAVE_REMOTOS] = True
    assert X.pode_rodar(cfg, r)[0]
    X.guardar_token(cfg, "r", "segredo")
    X.remover(cfg, "r")
    assert X.modelo(cfg, "r") is None and X.token(cfg, "r") == "" and not X.confiavel(cfg, r)


def test_zip_seguro(tmp_path):
    from ipe.ai import externos as X
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../fora.txt", "x")
    with pytest.raises(X.Erro, match="proibido"):
        X.extrair_zip_seguro(buf.getvalue(), tmp_path / "s")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("saida/achados.json", "{}")
    assert X.extrair_zip_seguro(buf.getvalue(), tmp_path / "t") == 1 and (tmp_path / "t/achados.json").exists()


def _mascara_e_achados(vol, pasta: Path, deslocar=False):
    from ipe.imaging import nifti as NI
    lab = np.zeros(vol.data.shape, np.uint8)
    lab[30:33, 100:110, 120:140] = 1
    lab[40, 50:60, 50:60] = 2
    pasta.mkdir(parents=True, exist_ok=True)
    NI.gravar_volume(pasta / "mascara.nii.gz", vol, lab)
    (pasta / "achados.json").write_text(json.dumps({
        "rotulos": {"1": "nódulo", "2": "cisto"},
        "achados": [{"rotulo": "nódulo", "probabilidade": 0.83, "voxel": [130, 105, 31]},
                    {"rotulo": "massa", "caixa": [10, 10, 20, 40, 40, 22]},
                    {"rotulo": "sem lugar", "probabilidade": 0.2}],
        "medidas": [{"nome": "volume", "valor": 1.5, "unidade": "mL"}], "resumo": "teste"}))
    return lab


def test_etapa1_importa_nifti_e_json(env, sample_dir, tmp_path):
    from ipe.ai import externos as X
    from ipe.imaging.series import FrameCache, build_frames
    from ipe.imaging.volume import build_volume
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    uid, se = _ct(repo)
    vol = build_volume(build_frames(repo.instances_for_series(se.series_uid), se.series_uid), FrameCache())
    _mascara_e_achados(vol, tmp_path / "saida")
    out = X.importar(repo, db, paths.storage, uid, se.series_uid, [tmp_path / "saida"], "Meu modelo")
    assert out["rotulos"] == 2 and out["achados"] == 2 and len(out["series"]) == 2
    assert any("sem posição" in a for a in out["avisos"])
    (_s, ds, seg), = _objetos(repo, uid, "SEG")
    assert seg.series_ref == se.series_uid and set(seg.findings) == {"nódulo", "cisto"}
    assert str(ds.SegmentSequence[0].SegmentAlgorithmType) == "AUTOMATIC"
    nod = [m for m in seg.masks if m.label == "nódulo"]
    assert len(nod) == 3 and int(sum(m.mask.sum() for m in nod)) == 3 * 10 * 20
    (_s, ds, sr), = _objetos(repo, uid, "SR")
    assert sr.enabled and "Meu modelo" in sr.label
    sop31 = vol.origem_sops[31][0]
    gs = [g for (sop, _q), gl in sr.by_frame.items() if sop == sop31 for g in gl]
    assert gs and gs[0].kind == "point" and gs[0].points[0] == (130.0, 105.0) and "nódulo" in gs[0].text
    assert any("83" in g.text for g in gs)
    caixa = [k for (sop, _q) in sr.by_frame for k, (s_, _) in enumerate(vol.origem_sops) if s_ == sop and k in (20, 21, 22)]
    assert sorted(set(caixa)) == [20, 21, 22]                     # a caixa 3D aparece nos três cortes
    # só arquivos soltos: máscara em outra grade (reamostrada)
    from ipe.imaging import nifti as NI
    img = NI.ler(tmp_path / "saida/mascara.nii.gz")
    meia = NI.Imagem(img.dados[:, ::2, ::2].copy(), img.afim @ np.diag([2.0, 2.0, 1.0, 1.0]))
    NI.gravar(tmp_path / "outra.nii.gz", meia.dados, meia.afim)
    out = X.importar(repo, db, paths.storage, uid, se.series_uid, [tmp_path / "outra.nii.gz"], "Grade")
    assert out["rotulos"] == 2 and any("reamostrada" in a for a in out["avisos"])


def test_etapa1_mamografia_png(env, sample_dir, tmp_path):
    from PIL import Image

    from ipe.ai import externos as X
    from ipe.imaging import overlays as OV
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    uid, se = _mg(repo)
    e = X.montar_contexto(repo, uid, se.series_uid)
    assert e.tipo == "2d"
    from ipe.imaging.series import read_frame
    fi = read_frame(e.imagens[0]["frame_obj"])
    h, w = fi.pixels.shape[:2]
    m = np.zeros((h, w), np.uint8)
    m[10:20, 30:50] = 3
    d = tmp_path / "saida" / "mascaras"
    d.mkdir(parents=True)
    Image.fromarray(m).save(d / "img_0001.png")
    (tmp_path / "saida/achados.json").write_text(json.dumps({"rotulos": {"3": "calcificação"}, "achados": [
        {"rotulo": "calcificação", "imagem": "img_0001", "caixa": [30, 10, 50, 20], "probabilidade": 0.9}]}))
    out = X.importar(repo, db, paths.storage, uid, se.series_uid, [tmp_path / "saida"], "Mama X")
    assert out["rotulos"] == 1 and out["achados"] == 1
    (_s, ds, seg), = _objetos(repo, uid, "SEG")
    mf = seg.masks[0]
    assert mf.label == "calcificação" and mf.ref[0] == e.imagens[0]["sop"] and seg.series_ref == se.series_uid
    assert OV.mask_rect(mf, None, None, None, None, None, 1.0, e.imagens[0]["sop"], 0) == (0.0, 0.0, float(w), float(h))
    assert int(mf.mask.sum()) == 200
    (_s, ds, sr), = _objetos(repo, uid, "SR")
    assert any(sop == e.imagens[0]["sop"] for sop, _q in sr.by_frame)


MODELO = r'''
import json, sys
sys.path.insert(0, sys.argv[3])
from pathlib import Path
import numpy as np
from ipe.imaging import nifti as NI
ent, sai = Path(sys.argv[1]), Path(sys.argv[2])
info = json.loads((ent / "info.json").read_text())
assert "Patient" not in json.dumps(info)
img = NI.ler(ent / "imagem_0000.nii.gz")
print("IPE_PROGRESSO 50 pensando", flush=True)
lab = (img.dados >= np.percentile(img.dados, 99)).astype(np.uint8)
NI.gravar(sai / "mascara.nii.gz", lab, img.afim)
(sai / "achados.json").write_text(json.dumps({"resumo": "ok", "medidas": [{"nome": "voxels", "valor": int(lab.sum())}]}))
'''


def _modelo_local(tmp_path, extra=None):
    from ipe.ai import externos as X
    p = tmp_path / "modelo"
    p.mkdir()
    (p / "m.py").write_text(MODELO)
    man = {"id": "teste", "nome": "Teste local", "comando": ["{python}", "m.py", "{entrada}", "{saida}", SRC],
           "modalidades": ["CT"], "rotulos": {"1": "osso"}, **(extra or {})}
    (p / X.ARQ_MANIFESTO).write_text(json.dumps(man))
    return X.ler_manifesto(p)


def test_etapa2_modelo_local(env, sample_dir, tmp_path):
    from ipe.ai import externos as X
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    uid, se = _ct(repo)
    m = _modelo_local(tmp_path)
    cfg = _Cfg({X.CHAVE_LIGADO: True})
    with pytest.raises(X.Erro, match="aceito"):
        X.rodar(repo, db, paths.storage, cfg, uid, se.series_uid, m)
    X.confiar(cfg, m)
    passos = []
    out = X.rodar(repo, db, paths.storage, cfg, uid, se.series_uid, m, progresso=lambda f, t, txt: passos.append(txt))
    assert out["rotulos"] == 1 and out["resumo"] == "ok" and out["medidas_lista"][0]["nome"] == "voxels"
    assert "pensando" in passos
    (_s, _ds, seg), = _objetos(repo, uid, "SEG")
    assert seg.findings == ["osso"]
    assert "voxels" in X.texto_do_resultado(out)
    # série errada para o modelo
    mg_uid, mg = _mg(repo)
    with pytest.raises(X.Erro, match="CT"):
        X.rodar(repo, db, paths.storage, cfg, mg_uid, mg.series_uid, m)


def test_etapa2_erro_e_cancelar(env, sample_dir, tmp_path):
    from ipe.ai import externos as X
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    uid, se = _ct(repo)
    p = tmp_path / "ruim"
    p.mkdir()
    (p / "m.py").write_text("import sys, time\nprint('quebrou feio', flush=True)\nsys.exit(3)\n")
    (p / X.ARQ_MANIFESTO).write_text(json.dumps({"id": "ruim", "nome": "Ruim", "comando": ["{python}", "m.py"]}))
    m = X.ler_manifesto(p)
    cfg = _Cfg({X.CHAVE_LIGADO: True})
    X.confiar(cfg, m)
    with pytest.raises(X.Erro, match="quebrou feio"):
        X.rodar(repo, db, paths.storage, cfg, uid, se.series_uid, m)
    (p / "m.py").write_text("import time\ntime.sleep(60)\n")
    pedido = threading.Timer(1.0, lambda: parar.append(1))
    parar = []
    pedido.start()
    with pytest.raises(X.Cancelado):
        X.rodar(repo, db, paths.storage, cfg, uid, se.series_uid, m, cancelar=lambda: bool(parar))
    assert not _objetos(repo, uid, "SEG")


class _Servidor(BaseHTTPRequestHandler):
    recebido: list = []
    modo = "sincrono"

    def log_message(self, *a):
        pass

    def _zip_saida(self, corpo):
        from ipe.imaging import nifti as NI
        tmp = Path(self.server.pasta)
        ent = tmp / "ent"
        with zipfile.ZipFile(io.BytesIO(corpo)) as z:
            z.extractall(ent)
        info = json.loads((ent / "info.json").read_text())
        img = NI.ler(ent / "imagem_0000.nii.gz")
        lab = (img.dados > 200).astype(np.uint8)
        NI.gravar(tmp / "m.nii.gz", lab, img.afim)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.write(tmp / "m.nii.gz", "saida/mascara.nii.gz")
            z.writestr("saida/achados.json", json.dumps({"resumo": info["modalidade"]}))
        return buf.getvalue()

    def do_POST(self):
        corpo = self.rfile.read(int(self.headers["Content-Length"]))
        _Servidor.recebido.append((self.headers.get("Authorization"), corpo))
        if _Servidor.modo == "sincrono":
            dados = self._zip_saida(corpo)
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
        else:
            self.server.pronto = self._zip_saida(corpo)
            dados = json.dumps({"status_url": "/estado/1", "esperar_s": 0.1}).encode()
            self.send_response(202)
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        self.server.perguntas = getattr(self.server, "perguntas", 0) + 1
        if self.server.perguntas < 2:
            dados = json.dumps({"status_url": "/estado/1", "esperar_s": 0.1, "progresso": 50}).encode()
            self.send_response(202)
            self.send_header("Content-Type", "application/json")
        else:
            dados = self.server.pronto
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)


@pytest.mark.parametrize("modo", ["sincrono", "assincrono"])
def test_etapa3_remoto(env, sample_dir, tmp_path, modo):
    from ipe.ai import externos as X
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    uid, se = _ct(repo)
    srv = HTTPServer(("127.0.0.1", 0), _Servidor)
    srv.pasta = str(tmp_path)
    _Servidor.modo, _Servidor.recebido = modo, []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        m = X.de_dict({"id": "rem", "nome": "Remoto", "tipo": "remoto", "url": f"http://127.0.0.1:{srv.server_port}/rodar",
                       "rotulos": {"1": "osso"}})
        cfg = _Cfg({X.CHAVE_LIGADO: True})
        X.confiar(cfg, m)
        with pytest.raises(X.Erro, match="remotos"):
            X.rodar(repo, db, paths.storage, cfg, uid, se.series_uid, m)
        cfg[X.CHAVE_REMOTOS] = True
        X.guardar_token(cfg, "rem", "abc")
        out = X.rodar(repo, db, paths.storage, cfg, uid, se.series_uid, m)
        assert out["rotulos"] == 1 and out["resumo"] == "CT"
        auth, corpo = _Servidor.recebido[0]
        assert auth == "Bearer abc"
        with zipfile.ZipFile(io.BytesIO(corpo)) as z:
            nomes = z.namelist()
            tudo = b"".join(z.read(n) for n in nomes if n.endswith(".json"))
        assert sorted(nomes) == ["imagem_0000.nii.gz", "info.json"]       # nada de DICOM
        assert b"TESTE" not in tudo and b"FANT001" not in tudo
        log = [a for a in repo.audit_log(limit=50)] if hasattr(repo, "audit_log") else []
        assert not log or any("envio para 127.0.0.1" in str(x) for x in log)
    finally:
        srv.shutdown()


def test_exemplo_tem_contrato(tmp_path):
    from ipe.ai import externos as X
    p = X.criar_exemplo(tmp_path / "ex")
    m = X.ler_manifesto(p)
    assert m.tipo == "local" and (p / "modelo.py").exists() and "{entrada}" in m.comando


def test_tela_menu_ia_e_rodar(env, tmp_path, monkeypatch):
    """O menu IA do visualizador: abrir um resultado de fora e rodar um modelo aceito, em segundo plano."""
    sys.path.insert(0, str(Path(__file__).parent))
    from test_achados_nodulos import _exame
    from PySide6.QtWidgets import QApplication, QMessageBox

    from ipe.ai import externos as X
    from ipe.ai import tarefas as TA
    from ipe.core.config import Settings
    from ipe.ui import modelos_externos as MX
    from ipe.ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    _exame(env, tmp_path)
    monkeypatch.setattr(X, "pasta_padrao", lambda: tmp_path / "nada")
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: avisos.append(a[2]))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: avisos.append(a[2]) or QMessageBox.No)
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    w.resize(1300, 800)
    w.show()
    try:
        assert w.handle_external({"accession": "NOD01"}) == "aberto"
        tab = w.tabs.currentWidget()
        app.processEvents()
        tab._encher_menu_ia()
        textos = [a.text() for a in tab.ia_menu.actions()]
        assert "Abrir resultado de modelo externo (arquivos)…" in textos and "Modelos externos…" in textos
        m = _modelo_local(tmp_path, {"modalidades": []})
        X.adicionar(w.settings, m)
        tab._encher_menu_ia()
        assert "Teste local" not in [a.text() for a in tab.ia_menu.actions()]        # desligado: não aparece
        w.settings.set(X.CHAVE_LIGADO, True)
        X.confiar(w.settings, m)
        tab._encher_menu_ia()
        acao = next(a for a in tab.ia_menu.actions() if a.text() == "Teste local")
        assert acao.isEnabled()
        antes = {s.series_uid for s in repo.series_for_study(tab.study_uid)}
        acao.trigger()
        for _ in range(600):
            app.processEvents()
            if not MX._rodando:
                break
            import time
            time.sleep(0.05)
        assert not MX._rodando
        depois = [s for s in repo.series_for_study(tab.study_uid) if s.series_uid not in antes]
        assert [s.modality for s in depois] == ["SEG", "SR"], avisos
        assert any("estrutura" in a for a in avisos)
        t = [x for x in TA.REGISTRO.tarefas() if x.ferramenta == "Teste local"][-1]
        assert t.estado == TA.PRONTO
        # a lista nas Configurações
        dlg = MX.ModelosExternosDialog(w.settings, repo)
        assert dlg.tabela.rowCount() == 1 and dlg.tabela.item(0, MX.ModelosExternosDialog.COLUNAS.index("Situação")).text() == "Pronto"
        dlg.tabela.selectRow(0)
        assert dlg.b_remover.isEnabled() and not dlg.b_aceitar.isEnabled()
        dlg.close()
    finally:
        w._really_quit = True
        w.settings.set("ui.confirmar_sair", False)
        w.close()
