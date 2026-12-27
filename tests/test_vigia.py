"""0.100.198: vigia da interface — grava onde cada fio estava quando a janela fica parada."""
import threading
import time

from ipe.core import relato, vigia


class _Relogio:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def test_trava_e_volta(tmp_path):
    r = _Relogio()
    v = vigia.Vigia(tmp_path, limite_s=3.0, relogio=r)
    v.bater()
    r.t += 2.0
    assert v.conferir() is None and v.travamentos == 0
    r.t += 2.0                                     # 4 s sem bater
    texto = v.conferir()
    assert texto and "interface parada há 4.0 s" in texto and "(interface)" in texto
    assert "test_vigia.py" in texto                # a pilha mostra onde o fio da interface estava
    r.t += 5.0
    assert v.conferir() is None and v.travamentos == 1           # o mesmo travamento não repete
    v.bater()
    v.conferir()
    arq = (tmp_path / vigia.ARQUIVO).read_text(encoding="utf-8")
    assert "interface parada" in arq and "voltou depois de" in arq
    assert "travamentos (vigia)" in relato.ler_log(tmp_path)   # vai junto no Relatar um problema


def test_pilha_de_outro_fio():
    pronto, sair = threading.Event(), threading.Event()

    def dorminhoco():
        pronto.set()
        sair.wait(5)
    t = threading.Thread(target=dorminhoco, name="fio-de-teste", daemon=True)
    t.start()
    pronto.wait(2)
    try:
        p = vigia.pilhas()
        assert "fio-de-teste" in p and "dorminhoco" in p
        assert p.index("(interface)") < p.index("fio-de-teste")
    finally:
        sair.set()


def test_vigia_de_verdade_com_qt(tmp_path, monkeypatch):
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    app = QCoreApplication.instance()
    if app is None:
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
    monkeypatch.setattr(vigia, "CONFERE_S", 0.05)
    v = vigia.Vigia(tmp_path, limite_s=0.4)
    v.ligar()
    try:
        laco = QEventLoop()
        QTimer.singleShot(300, laco.quit)
        laco.exec()
        assert v.travamentos == 0                  # com a interface respondendo, nada
        time.sleep(1.0)                            # a interface "trava" (o fio principal não volta ao Qt)
        laco = QEventLoop()
        QTimer.singleShot(400, laco.quit)
        laco.exec()
        assert v.travamentos == 1
        texto = (tmp_path / vigia.ARQUIVO).read_text(encoding="utf-8")
        assert "test_vigia_de_verdade_com_qt" in texto and "voltou depois de" in texto
    finally:
        v.desligar()


def test_desligar_pelo_ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("IPE_SEM_VIGIA", "1")
    monkeypatch.setattr(vigia, "_VIGIA", None)
    assert vigia.ligar(tmp_path) is None
