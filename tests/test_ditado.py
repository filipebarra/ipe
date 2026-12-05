"""Ditado do laudo (0.100.171): faster-whisper na CPU, num ambiente só dele.

O Whisper de verdade roda no computador dele; aqui um faster_whisper e um sounddevice falsos testam o caminho
inteiro: o trabalhador (arquivo e microfone, com parar e cancelar), a prontidão, o comando e o botão no laudo.
"""
import json
import os
import subprocess
import sys
import textwrap
import time
import wave

import numpy as np
import pytest

from ipe.ai import ditado as DT
from ipe.ai import extras as EX

FALSO_WHISPER = '''
class _S:
    def __init__(self, t): self.text = t
class WhisperModel:
    def __init__(self, pasta, **kw):
        assert kw.get("device") == "cpu" and kw.get("compute_type") == "int8"
    def transcribe(self, audio, language=None, initial_prompt=None, **kw):
        assert kw.get("vad_filter") is True
        dur = len(audio) / 16000
        return [_S(" nódulo espiculado no QSL"), _S(f" {language} {dur:.0f}s ")], None
'''
FALSO_SOUNDDEVICE = '''
import threading, time
import numpy as np
class InputStream:
    def __init__(self, samplerate, channels, dtype, callback, device=None):
        self.cb, self.para = callback, threading.Event()
    def _rodar(self):
        while not self.para.is_set():
            self.cb(np.full((1600, 1), 0.1, dtype=np.float32), 1600, None, None)
            time.sleep(0.02)
    def __enter__(self):
        self.t = threading.Thread(target=self._rodar, daemon=True); self.t.start(); return self
    def __exit__(self, *a):
        self.para.set(); self.t.join()
'''


@pytest.fixture()
def falsos(tmp_path):
    d = tmp_path / "falsos"
    (d / "faster_whisper").mkdir(parents=True)
    (d / "faster_whisper" / "__init__.py").write_text(FALSO_WHISPER, encoding="utf-8")
    (d / "sounddevice.py").write_text(FALSO_SOUNDDEVICE, encoding="utf-8")
    return d


def _env(falsos):
    e = dict(os.environ)
    e["PYTHONPATH"] = str(falsos)
    e["PYTHONIOENCODING"] = "utf-8"
    return e


# ------------------------------------------------------------------ sem Qt
def test_vocabulario_pelo_exame():
    assert DT.chave_vocab({"modalities": "MG"}) == "MG"
    assert DT.chave_vocab({"modalities": "MR", "description": "RM DAS MAMAS"}) == "MR_MAMA"
    assert DT.chave_vocab({"modalities": "MR", "description": "RM Prostata multiparametrica"}) == "MR_PROSTATA"
    assert DT.chave_vocab({"modalities": "CT\\PT"}) == "PT"
    assert DT.chave_vocab({}) == ""
    p = DT.prompt_inicial({"modalities": "MG"}, extra="… achado no quadrante")
    assert "BI-RADS" in p and p.endswith("achado no quadrante")


def test_juntar_no_cursor():
    assert DT.juntar("", " nódulo no QSL. ") == "Nódulo no QSL."
    assert DT.juntar("Mamas densas.", "sem nódulos") == " Sem nódulos"
    assert DT.juntar("Mamas ", "densas", "e simétricas") == "densas "
    assert DT.juntar("Achado:\n", "nódulo") == "Nódulo"
    assert DT.juntar("medindo", "8 mm") == " 8 mm"
    assert DT.juntar("x", "   ") == ""


def test_ler_saida():
    assert DT.ler_saida("GRAVANDO\nNIVEL 3\n{\"texto\": \"ok\"}\n") == {"texto": "ok"}
    assert "erro" in DT.ler_saida("Traceback: falhou")


def test_prontidao_e_comando(tmp_path, monkeypatch):
    from ipe.ai import totalseg as TS
    monkeypatch.setattr(TS, "pasta_base", lambda: tmp_path / "seg")
    monkeypatch.delenv("IPE_DITADO_PYTHON", raising=False)
    monkeypatch.delenv("IPE_PESOS", raising=False)
    assert "ambiente" in EX.prontidao("ditado").falta            # não precisa da segmentação para dizer isso
    py = tmp_path / "seg" / "venv_ditado" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("")
    assert "small" in EX.prontidao("ditado").falta
    m = tmp_path / "seg" / "pesos" / "whisper" / "small"
    m.mkdir(parents=True)
    (m / "model.bin").write_bytes(b"x")
    (m / "config.json").write_text("{}")
    assert EX.prontidao("ditado").pronto and not EX.prontidao("ditado_turbo").pronto

    class S(dict):
        def set(self, k, v): self[k] = v
    s = S({DT.CHAVE_IDIOMA: "pt-BR"})
    cmd = DT.comando(s, {"modalities": "MG"})
    assert cmd[0] == str(py) and cmd[1].endswith("ditado_trabalhador.py")
    assert cmd[cmd.index("--modelo") + 1] == str(m) and cmd[cmd.index("--idioma") + 1] == "pt"
    assert "BI-RADS" in cmd[cmd.index("--prompt") + 1]
    s.set(DT.CHAVE_MODELO, "turbo")
    assert "turbo" in DT.falta(s)
    # o instalador conhece os dois passos e não importa o Ipê
    from ipe.ai import instalar_modelos_extras as IN
    assert {"ditado", "ditado_turbo"} <= set(IN.PASSOS) and set(IN.OPCIONAIS) == set(EX.OPCIONAIS)
    assert IN.WHISPER["small"] == DT.MODELOS["small"][0] and IN.WHISPER["turbo"] == DT.MODELOS["turbo"][0]
    assert "import ipe" not in DT.caminho_do_trabalhador().read_text(encoding="utf-8")


# ------------------------------------------------------------------ o trabalhador
def test_trabalhador_transcreve_wav(tmp_path, falsos):
    wav = tmp_path / "fala.wav"
    with wave.open(str(wav), "wb") as w:                      # 3 s a 8 kHz estéreo: reamostra e junta canais
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes((np.ones((24000, 2)) * 1000).astype(np.int16).tobytes())
    r = subprocess.run([sys.executable, str(DT.caminho_do_trabalhador()), "--modelo", str(tmp_path),
                        "--idioma", "pt", "--arquivo", str(wav)], env=_env(falsos), capture_output=True,
                       text=True, encoding="utf-8", timeout=60)
    d = DT.ler_saida(r.stdout)
    assert d.get("texto") == "nódulo espiculado no QSL pt 3s", r.stdout + r.stderr
    assert d["segundos_de_audio"] == 3.0


@pytest.mark.parametrize("comando", ["parar", "cancelar"])
def test_trabalhador_microfone(tmp_path, falsos, comando):
    p = subprocess.Popen([sys.executable, str(DT.caminho_do_trabalhador()), "--modelo", str(tmp_path),
                          "--idioma", "pt"], env=_env(falsos), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8")
    assert p.stdout.readline().strip() == "GRAVANDO"
    time.sleep(1.2)
    out, err = p.communicate(comando + "\n", timeout=60)
    assert "NIVEL" in out
    d = DT.ler_saida(out)
    if comando == "cancelar":
        assert d == {"cancelado": True}
    else:
        assert d["texto"].startswith("nódulo espiculado no QSL pt") and d["segundos_de_audio"] >= 0.5, out + err


# ------------------------------------------------------------------ o botão
def test_botao_ditar_insere_no_cursor(tmp_path, falsos, monkeypatch):
    from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget
    from ipe.ai import totalseg as TS
    monkeypatch.setattr(TS, "pasta_base", lambda: tmp_path / "seg")
    monkeypatch.delenv("IPE_PESOS", raising=False)
    m = tmp_path / "seg" / "pesos" / "whisper" / "small"
    m.mkdir(parents=True)
    (m / "model.bin").write_bytes(b"x")
    (m / "config.json").write_text("{}")
    # o "Python do ambiente": um script que põe os falsos no caminho (o botão limpa o PYTHONPATH)
    py = tmp_path / "py_ditado"
    py.write_text(textwrap.dedent(f"""\
        #!/bin/sh
        PYTHONPATH="{falsos}" exec "{sys.executable}" "$@"
        """))
    py.chmod(0o755)
    monkeypatch.setenv("IPE_DITADO_PYTHON", str(py))
    app = QApplication.instance() or QApplication([])
    from ipe.ui.ditado_ui import Ditado
    w = QWidget()
    ed = QPlainTextEdit("Mamas densas.\nACHADOS: fim")
    c = ed.textCursor()
    c.setPosition(len("Mamas densas."))
    ed.setTextCursor(c)
    d = Ditado(w, ed, None, {"modalities": "MG"})
    saida = []
    d.terminou.connect(saida.append)
    d.alternar()
    fim = time.time() + 20
    while d.estado != "gravando" and time.time() < fim:
        app.processEvents()
        time.sleep(0.02)
    assert d.estado == "gravando" and "Parar" in d.botao.text()
    fim = time.time() + 1.0
    while time.time() < fim:
        app.processEvents()
        time.sleep(0.02)
    d.alternar()
    fim = time.time() + 30
    while not saida and time.time() < fim:
        app.processEvents()
        time.sleep(0.02)
    assert saida and saida[0].startswith(" Nódulo espiculado no QSL pt")
    assert ed.toPlainText().startswith("Mamas densas. Nódulo espiculado no QSL pt")
    assert ed.toPlainText().endswith("\nACHADOS: fim") and d.estado == "parado" and d.botao.text() == "Ditar"


def test_botao_sem_instalar_oferece_o_instalador(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget
    from ipe.ai import totalseg as TS
    monkeypatch.setattr(TS, "pasta_base", lambda: tmp_path / "seg")
    monkeypatch.delenv("IPE_DITADO_PYTHON", raising=False)
    QApplication.instance() or QApplication([])
    from ipe.ui import ditado_ui as DU
    pedidos = []
    monkeypatch.setattr(DU.Ditado, "instalar", lambda self, nome=None, motivo="": pedidos.append(motivo) or False)
    d = DU.Ditado(QWidget(), QPlainTextEdit(), None)
    d.alternar()
    assert d.estado == "parado" and pedidos and "ambiente do ditado" in pedidos[0]
