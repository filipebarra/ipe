"""0.100.176: o botão vermelho — relatar problema ou sugestão pelo Google Forms, com o registro limpo."""
import urllib.parse

import pytest

from ipe.core import relato as R

LINK = ("https://docs.google.com/forms/d/e/1FAIpQLSdTESTE/viewform?usp=pp_url&entry.111=1&entry.222=2"
        "&entry.333=3&entry.444=4")


class _S(dict):
    def get(self, k, d=None):
        return super().get(k, d)

    def set(self, k, v):
        self[k] = v

    def save(self):
        pass


def test_link_pre_preenchido_vira_formulario():
    f = R.configurar_pelo_link(LINK)
    assert f["url"] == "https://docs.google.com/forms/d/e/1FAIpQLSdTESTE/formResponse"
    assert f["campos"] == {"tipo": "entry.111", "descricao": "entry.222", "contato": "entry.333",
                           "detalhes": "entry.444"}
    with pytest.raises(ValueError):
        R.configurar_pelo_link("https://docs.google.com/forms/d/ABC/edit")
    with pytest.raises(ValueError):
        R.configurar_pelo_link("https://example.com/x")


def test_registro_sai_sem_paciente():
    t = ("abrindo SILVA^JOAO DA COSTA (CT)\nPatientName='MARIA SOUZA', id 5\nCPF 123.456.789-09\n"
         "PatientBirthDate 19700101\nnormal line")
    s = R.limpar_log(t)
    assert "SILVA" not in s and "MARIA" not in s and "123.456" not in s and "19700101" not in s
    assert "normal line" in s and "<nome>" in s


def test_ler_log_pega_o_fim(tmp_path):
    (tmp_path / "dicomviewer.log").write_text("x\n" * 50000 + "ULTIMA LINHA\n", encoding="utf-8")
    t = R.ler_log(tmp_path, maximo=1000)
    assert t.endswith("ULTIMA LINHA\n") and len(t) <= 1000


def test_envio_monta_o_post(monkeypatch):
    st = _S({R.CHAVE: R.configurar_pelo_link(LINK)})
    visto = {}

    class _Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def falso(req, timeout=0):
        visto["url"], visto["dados"] = req.full_url, urllib.parse.parse_qs(req.data.decode())
        return _Resp()
    monkeypatch.setattr(R.urllib.request, "urlopen", falso)
    ok, msg = R.enviar(R.Relato("Erro", "travou ao abrir", "eu@x", True, "linha do log"), st)
    assert ok and visto["url"].endswith("/formResponse")
    d = visto["dados"]
    assert d["entry.111"] == ["Erro"] and d["entry.222"] == ["travou ao abrir"] and d["entry.333"] == ["eu@x"]
    assert "linha do log" in d["entry.444"][0] and "versao:" in d["entry.444"][0]


def test_sem_acesso_ou_sem_formulario(monkeypatch, tmp_path):
    st = _S()
    monkeypatch.setattr(R, "FORMULARIO", {"url": "", "campos": {}})
    assert not R.configurado(st)
    assert not R.enviar(R.Relato("Sugestão", "x"), st)[0]
    st[R.CHAVE] = R.configurar_pelo_link(LINK)

    def cai(*a, **k):
        raise OSError("bloqueado")
    monkeypatch.setattr(R.urllib.request, "urlopen", cai)
    ok, msg = R.testar_acesso(st)
    assert not ok and "bloque" in msg.lower()
    p = R.gravar_em_arquivo(R.Relato("Sugestão", "botão maior", incluir_log=False), tmp_path)
    assert "botão maior" in p.read_text(encoding="utf-8")


def test_janela_e_botao(qtbot, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QMainWindow, QToolButton

    from ipe.ui import relatar as UI
    (tmp_path / "dicomviewer.log").write_text("ok\nSOUZA^ANA abriu\n", encoding="utf-8")
    d = UI.RelatarDialog(_S(), SimpleNamespace(logs=tmp_path))
    qtbot.addWidget(d)
    assert "SOUZA" not in d.e_log.toPlainText()
    d.c_tipo.setCurrentIndex(1)                         # sugestão: o registro desmarca
    assert not d.cb_log.isChecked()
    w = QMainWindow()
    qtbot.addWidget(w)
    b = UI.botao_vermelho(w, lambda: None)
    assert w.menuBar().cornerWidget() is b and isinstance(b, QToolButton) and "c62828" in b.styleSheet()
