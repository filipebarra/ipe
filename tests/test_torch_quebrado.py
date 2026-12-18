"""0.100.188: "torch.jit has no attribute interface" (relato de um Mac M4) — o PyTorch 2.15+ tirou o TorchScript.
Os instaladores ficam no 2.14 (torchvision 0.29), conferem e refazem; ao segmentar, mensagem clara."""
from pathlib import Path

from ipe.ai import totalseg as TS

RAIZ = Path(__file__).resolve().parents[1]


def test_reconhece_torch_incompleto():
    assert TS.torch_quebrado("AttributeError: module 'torch.jit' has no attribute 'interface'")
    assert TS.torch_quebrado("ModuleNotFoundError: No module named 'torch._C'")
    assert TS.torch_quebrado("OSError: .../torch/lib/libtorch_cpu.dylib: file too short")
    assert not TS.torch_quebrado("RuntimeError: operator torchvision::nms does not exist")
    assert not TS.torch_quebrado("MemoryError")


def test_mensagem_aponta_o_conserto_e_traduz():
    from ipe.core import i18n as I
    assert "Instalar a segmentação" in TS.MSG_TORCH_QUEBRADO
    for lang, palavra in (("en", "PyTorch"), ("es", "PyTorch")):
        I.load(lang)
        try:
            t = I.tr(TS.MSG_TORCH_QUEBRADO)
            assert t != TS.MSG_TORCH_QUEBRADO and palavra in t
        finally:
            I.load("pt-BR")


def test_instaladores_conferem_e_refazem_o_torch():
    sh = (RAIZ / "instalar_segmentacao.sh").read_text()
    bat = (RAIZ / "instalar_segmentacao.bat").read_text()
    for s in (sh, bat):
        assert "torch.jit.interface" in s and "refazer_torch" in s and "--no-cache-dir" in s
        assert "PIP_RETRIES" in s and "cache purge" in s
        assert '"torch>=2.4,<2.15" "torchvision<0.30"' in s            # o par que o TotalSegmentator aceita
        assert "pip install torch torchvision" not in s and "--no-deps torch torchvision" not in s
    import subprocess
    assert subprocess.run(["bash", "-n", str(RAIZ / "instalar_segmentacao.sh")]).returncode == 0


def test_extras_apaga_e_reinstala_sem_cache():
    from ipe.ai import instalar_modelos_extras as X
    assert "torch.jit.interface" in X.TESTE_TORCH and callable(X.apagar_torch)
    assert X.TORCH == ("torch>=2.4,<2.15", "torchvision<0.30")
    fonte = Path(X.__file__).read_text()
    assert '"torch", "torchvision", *indice_torch()' not in fonte
