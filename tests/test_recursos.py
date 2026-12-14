"""0.100.187: limite de CPU e de memória (Configurações ▸ Desempenho)."""
import subprocess
import sys
import time

import pytest

from ipe.core import recursos as RC


class _S(dict):
    def get(self, k, d=None):
        return super().get(k, d)


@pytest.fixture(autouse=True)
def _volta():
    yield
    RC._cfg.update(cpu=RC.PADRAO, ram=RC.PADRAO)


def test_padrao_80_e_limites(monkeypatch):
    monkeypatch.setattr(RC.os, "cpu_count", lambda: 10)
    RC.configurar(_S())
    assert RC.cpu_pct() == 80 and RC.ram_pct() == 80
    assert RC.nucleos() == 8
    assert RC.nucleos(100) == 10 and RC.nucleos(10) == 1 and RC.nucleos(1) == 1    # mínimo 10%, ao menos 1
    RC.configurar(_S({RC.CHAVE_CPU: 50, RC.CHAVE_RAM: "lixo"}))
    assert RC.nucleos() == 5 and RC.ram_pct() == 80


def test_ambiente_leva_o_limite(monkeypatch):
    monkeypatch.setattr(RC.os, "cpu_count", lambda: 8)
    RC.configurar(_S({RC.CHAVE_CPU: 50}))
    env = RC.ambiente({})
    assert env["OMP_NUM_THREADS"] == "4" and env["MKL_NUM_THREADS"] == "4" and env["IPE_NUCLEOS"] == "4"
    assert int(env["IPE_LIMITE_RAM_MB"]) == RC.limite_ram_mb()


def test_limite_de_memoria_em_mb(monkeypatch):
    import ipe.core.sysinfo as SI
    monkeypatch.setattr(SI, "total_ram_mb", lambda: 16000)
    assert RC.limite_ram_mb(80) == 12800 and RC.limite_ram_mb(50) == 8000


def test_vigia_para_o_processo_que_passa_do_limite():
    pytest.importorskip("psutil")
    p = subprocess.Popen([sys.executable, "-c", "import time; x = bytearray(80 * 1024 * 1024); time.sleep(30)"])
    try:
        time.sleep(1.0)
        v = RC.Vigia(p.pid, limite_mb=20, base_mb=0)
        assert v.checar() is True and v.estourou
        p.wait(timeout=10)
        assert p.returncode != 0
    finally:
        if p.poll() is None:
            p.kill()


def test_vigia_deixa_quem_esta_abaixo():
    pytest.importorskip("psutil")
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
    try:
        time.sleep(0.5)
        v = RC.Vigia(p.pid, limite_mb=10 ** 7, base_mb=0)
        assert v.checar() is False and p.poll() is None
    finally:
        p.kill()


def test_limitar_processo_baixa_a_prioridade_e_prende_nucleos(monkeypatch):
    ps = pytest.importorskip("psutil")
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
    try:
        RC.limitar_processo(p.pid)
        pr = ps.Process(p.pid)
        if hasattr(pr, "cpu_affinity") and len(ps.Process().cpu_affinity()) > 1:
            assert len(pr.cpu_affinity()) == RC.nucleos(RC.cpu_pct()) or len(pr.cpu_affinity()) <= RC.nucleos()
        if RC.os.name != "nt":
            assert pr.nice() >= 10
    finally:
        p.kill()


def test_mensagem_de_estouro_traduz():
    from ipe.core import i18n as I
    I.load("en")
    try:
        t = I.tr(RC.mensagem_estouro(12800))
        assert "Stopped" in t or "stopped" in t
    finally:
        I.load("pt-BR")
