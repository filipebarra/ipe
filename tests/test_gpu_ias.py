"""0.100.193: as IAs na GPU — escolha do dispositivo, volta para a CPU, instaladores e Configurações."""
import json
import sys
import types

import pytest


def _torch_falso(cuda=False, mps=False, nome="NVIDIA RTX Teste"):
    t = types.ModuleType("torch")
    t.cuda = types.SimpleNamespace(is_available=lambda: cuda, get_device_name=lambda i: nome, empty_cache=lambda: None)
    t.backends = types.SimpleNamespace(mps=types.SimpleNamespace(is_available=lambda: mps))
    return t


def test_escolher_dispositivo(monkeypatch):
    from ipe.ai import totalseg_worker as W
    monkeypatch.setitem(sys.modules, "torch", _torch_falso(cuda=True))
    assert W.escolher_dispositivo({"device": "auto"}) == "cuda" and W._DISP["ts"] == "gpu"
    assert W._DISP["nome"] == "NVIDIA RTX Teste"
    assert W.escolher_dispositivo({"device": "cpu"}) == "cpu" and W._DISP["ts"] == "cpu"
    assert W.escolher_dispositivo({"device": "auto", "simular": True}) == "cpu"
    monkeypatch.setitem(sys.modules, "torch", _torch_falso(cuda=False, mps=True))
    assert W.escolher_dispositivo({"device": "auto"}) == "cpu"            # o MPS só quando pedido
    assert W.escolher_dispositivo({"device": "mps"}) == "mps" and W._DISP["ts"] == "mps"
    assert W.escolher_dispositivo({"device": "gpu"}) == "cpu"
    monkeypatch.setenv("IPE_DISPOSITIVO", "cpu")
    monkeypatch.setitem(sys.modules, "torch", _torch_falso(cuda=True))
    assert W.escolher_dispositivo({}) == "cpu"
    assert W.erro_de_gpu(RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB"))
    assert not W.erro_de_gpu(ValueError("a série tem poucos cortes"))


def test_gpu_falha_e_roda_de_novo_na_cpu(tmp_path, monkeypatch):
    from ipe.ai import totalseg_worker as W
    monkeypatch.setitem(sys.modules, "torch", _torch_falso(cuda=True))
    (tmp_path / "job.json").write_text(json.dumps({"device": "auto", "tarefas": []}), encoding="utf-8")
    vistos = []

    def executar(d, job, resultado):
        vistos.append(W._DISP["torch"])
        if W._DISP["torch"] == "cuda":
            raise RuntimeError("CUDA out of memory")
        resultado["tarefas"]["x"] = {"classes": {}, "segundos": 1}
        resultado["versao"] = "v"
    monkeypatch.setattr(W, "_executar", executar)
    assert W.main(str(tmp_path)) == 0
    r = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))
    assert vistos == ["cuda", "cpu"] and r["ok"] and r["dispositivo"] == "cpu"
    assert "a GPU (NVIDIA RTX Teste) falhou" in r["aviso_dispositivo"]

    def executar_erro(d, job, resultado):
        raise ValueError("outro erro")
    monkeypatch.setattr(W, "_executar", executar_erro)
    assert W.main(str(tmp_path)) == 1                         # erro que não é da GPU: não tenta de novo
    assert "outro erro" in json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))["erro"]


def test_versao_mostra_onde_rodou(tmp_path):
    import numpy as np

    from ipe.ai.totalseg import Trabalho
    s = Trabalho.__new__(Trabalho)
    s.pasta = tmp_path
    np.save(tmp_path / "rotulos_total.npy", np.zeros((2, 2, 2), np.uint8))
    for disp, aviso, fim in (("cuda", "", " · GPU"), ("cpu", "a GPU falhou", " · CPU (a GPU falhou)"), ("cpu", "", "2.1")):
        (tmp_path / "resultado.json").write_text(json.dumps({"ok": True, "versao": "2.1", "dispositivo": disp,
                                                             "aviso_dispositivo": aviso,
                                                             "tarefas": {"total": {"classes": {}, "segundos": 1}}}))
        _r, versao, _s = s.ler_rotulos()
        assert versao.endswith(fim)


def test_indice_do_pytorch(monkeypatch):
    from ipe.ai import instalar_modelos_extras as IN
    assert IN.cuda_do_driver("| NVIDIA-SMI 550.54  Driver Version: 550.54  CUDA Version: 12.4 |") == (12, 4)
    assert IN.indice_cuda((12, 4)) == "cu124" and IN.indice_cuda((12, 9)) == "cu128"
    assert IN.indice_cuda((11, 2)) == "cpu" and IN.indice_cuda(None) == "cpu"
    monkeypatch.setattr(IN.sys, "platform", "linux")
    monkeypatch.setattr(IN, "_cuda_do_torch_instalado", lambda: "cu126")        # o já instalado vale mais
    assert IN.indice_torch()[-1].endswith("/cu126")
    monkeypatch.setattr(IN, "_cuda_do_torch_instalado", lambda: "")
    monkeypatch.setattr(IN, "cuda_do_driver", lambda saida=None: None)
    assert IN.indice_torch() == ["--index-url", IN.INDICE_CPU]


def test_instaladores_escolhem_a_cuda():
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    for nome in ("instalar_segmentacao.bat", "instalar_segmentacao.sh"):
        t = (raiz / nome).read_text(encoding="utf-8")
        assert "nvidia-smi" in t and "cu124" in t and "IPE_TORCH_CPU" in t


def test_configuracao_e_ambiente(monkeypatch):
    from ipe.core import recursos as RC

    class _S(dict):
        def get(self, k, d=None):
            return super().get(k, d)
    RC.configurar(_S({"performance.gpu": "cpu"}))
    assert RC.dispositivo() == "cpu" and RC.ambiente({})["IPE_DISPOSITIVO"] == "cpu"
    RC.configurar(_S({"performance.gpu": "qualquer"}))
    assert RC.dispositivo() == "auto"
    RC.configurar(_S())


def test_tela_de_desempenho(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from ipe.core import recursos as RC
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(RC, "placa_nvidia", lambda: "NVIDIA RTX Teste, 12 GB")
    monkeypatch.setattr(RC, "torch_da_segmentacao_tem_cuda", lambda py: False)
    from ipe.ui import preferences as P
    assert "Instalar a segmentação" in P.PreferencesDialog._texto_gpu(types.SimpleNamespace(settings=None)) \
        or sys.platform == "darwin"


def test_script_nnunet_respeita_a_configuracao(tmp_path):
    from ipe.ai import importar_ia as I
    assert "IPE_DISPOSITIVO" in I.RODAR_NNUNET and "de novo na CPU" in I.RODAR_NNUNET
    (tmp_path / "ipe-nnunet.json").write_text("{}")
    (tmp_path / "rodar_nnunet.py").write_text("velho")
    assert I.atualizar_script(tmp_path) and (tmp_path / "rodar_nnunet.py").read_text() == I.RODAR_NNUNET
    assert not I.atualizar_script(tmp_path)
