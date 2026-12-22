"""Limite de CPU e de memória do Ipê (0.100.187).

Configurações ▸ Desempenho: "Uso máximo de CPU" e "Uso máximo de memória", 80% por padrão.

- **CPU**: as IAs e o processamento pesado usam no máximo uma parte dos núcleos (80% de 10 núcleos = 8). Vale nos
  três sistemas pelo número de linhas de execução (OMP/MKL/torch/onnxruntime/ITK). No Windows e no Linux o processo da
  IA também fica preso a esses núcleos (afinidade) e roda com prioridade abaixo do normal, para a máquina continuar
  respondendo. No Mac não existe teto rígido: vale só o número de linhas.
- **Memória**: limite "macio". Um teto rígido do sistema mata o processo sem aviso; aqui o Ipê vigia o processo da IA
  e, se o programa inteiro (a janela + a IA) passar do limite, para a IA com uma mensagem clara.
"""

from __future__ import annotations

import logging
import os
import sys
import threading

log = logging.getLogger(__name__)

CHAVE_CPU = "performance.cpu_pct"
CHAVE_RAM = "performance.ram_pct"
CHAVE_GPU = "performance.gpu"                  # 0.100.193: auto / gpu / mps / cpu
PADRAO = 80
MINIMO = 10
DISPOSITIVOS = ("auto", "gpu", "mps", "cpu")

_cfg = {"cpu": PADRAO, "ram": PADRAO, "gpu": "auto"}

#: variáveis que as bibliotecas numéricas leem ao iniciar (torch, numpy/BLAS, ITK/SimpleITK, numexpr)
VARIAVEIS = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS",
             "NUMEXPR_MAX_THREADS", "VECLIB_MAXIMUM_THREADS", "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS",
             "nnUNet_n_proc_DA", "nnUNet_def_n_proc")


def _pct(v) -> int:
    try:
        v = int(round(float(v)))
    except (TypeError, ValueError):
        return PADRAO
    return max(MINIMO, min(100, v))


def configurar(settings) -> None:
    """Lê as duas porcentagens das configurações (na abertura e ao salvar as Configurações)."""
    try:
        _cfg["cpu"] = _pct(settings.get("performance.cpu_pct", PADRAO))
        _cfg["ram"] = _pct(settings.get("performance.ram_pct", PADRAO))
        g = str(settings.get("performance.gpu", "auto") or "auto").lower()
        _cfg["gpu"] = g if g in DISPOSITIVOS else "auto"
    except Exception:  # noqa: BLE001
        log.debug("limites de CPU/memória", exc_info=True)
    aplicar_no_proprio_processo()


def dispositivo() -> str:
    """0.100.193: onde as IAs rodam — "auto" (a GPU NVIDIA se houver), "gpu", "mps" (Apple, experimental), "cpu"."""
    return _cfg["gpu"]


def placa_nvidia() -> str:
    """0.100.193: "NVIDIA GeForce RTX 3060, 12 GB" pelo nvidia-smi, ou "" sem placa (ou sem o driver)."""
    import shutil
    import subprocess
    if not shutil.which("nvidia-smi"):
        return ""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10)
        linha = (r.stdout or "").strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""
        if not linha:
            return ""
        nome, _, mem = linha.partition(",")
        mb = float(mem.strip()) if mem.strip() else 0.0
        return f"{nome.strip()}, {mb / 1024:.0f} GB" if mb else nome.strip()
    except Exception:  # noqa: BLE001
        return ""


def torch_da_segmentacao_tem_cuda(py) -> bool | None:
    """True/False pelo torch/version.py do ambiente da segmentação (sem abrir o PyTorch); None se não achou."""
    from pathlib import Path
    if py is None:
        return None
    base = Path(py).resolve().parents[1]
    for v in list(base.glob("lib/python*/site-packages/torch/version.py")) + \
            list(base.glob("Lib/site-packages/torch/version.py")):
        try:
            for linha in v.read_text(encoding="utf-8", errors="replace").splitlines():
                if linha.replace(" ", "").startswith("cuda:") or linha.replace(" ", "").startswith("cuda="):
                    return "None" not in linha.split("=", 1)[-1]
        except OSError:
            continue
    return None


def cpu_pct() -> int:
    return _cfg["cpu"]


def ram_pct() -> int:
    return _cfg["ram"]


def nucleos_do_computador() -> int:
    return max(1, os.cpu_count() or 1)


def nucleos(pct: int | None = None) -> int:
    """Quantos núcleos o Ipê pode usar: a porcentagem dos núcleos, arredondada para baixo, no mínimo 1."""
    n = nucleos_do_computador()
    p = _cfg["cpu"] if pct is None else _pct(pct)
    return n if p >= 100 else max(1, int(n * p / 100))


def limite_ram_mb(pct: int | None = None) -> int:
    from ipe.core.sysinfo import total_ram_mb
    p = _cfg["ram"] if pct is None else _pct(pct)
    return int(total_ram_mb() * p / 100)


def ambiente(env: dict | None = None) -> dict:
    """As variáveis de ambiente para um processo de IA, com o limite de núcleos. Devolve o próprio `env`."""
    env = dict(os.environ) if env is None else env
    n = str(nucleos())
    for k in VARIAVEIS:
        env[k] = n
    env["IPE_NUCLEOS"] = n
    env["IPE_LIMITE_RAM_MB"] = str(limite_ram_mb())
    env["IPE_DISPOSITIVO"] = dispositivo()            # 0.100.193: as IAs (e os modelos externos) leem daqui
    return env


_aplicado = {"n": None}


def aplicar_no_proprio_processo() -> None:
    """No processo da janela: as bibliotecas que rodam aqui dentro (onnxruntime da densidade/BAC, numpy, ITK)."""
    n = nucleos()
    if _aplicado["n"] == n:
        return
    _aplicado["n"] = n
    for k in VARIAVEIS:
        os.environ[k] = str(n)
    if "torch" in sys.modules:
        try:
            sys.modules["torch"].set_num_threads(n)
        except Exception:  # noqa: BLE001
            pass
    try:
        import SimpleITK as sitk  # noqa: N813
        sitk.ProcessObject.SetGlobalDefaultNumberOfThreads(n)
    except Exception:  # noqa: BLE001
        pass


def threads_onnx() -> int:
    """Linhas do onnxruntime numa sessão dentro do programa."""
    return nucleos()


def _psutil():
    try:
        import psutil
        return psutil
    except Exception:  # noqa: BLE001
        return None


def limitar_processo(pid: int) -> None:
    """Prende o processo (e o que ele abrir depois) aos núcleos permitidos e baixa a prioridade.

    Windows e Linux; no Mac a afinidade não existe e fica só a prioridade."""
    ps = _psutil()
    if ps is None or not pid:
        return
    try:
        p = ps.Process(int(pid))
    except Exception:  # noqa: BLE001
        return
    try:
        if os.name == "nt":
            p.nice(ps.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            p.nice(10)
    except Exception:  # noqa: BLE001
        log.debug("prioridade do processo %s", pid, exc_info=True)
    if cpu_pct() >= 100 or not hasattr(p, "cpu_affinity"):
        return
    try:
        todos = p.cpu_affinity()
        n = min(len(todos), nucleos())
        if 0 < n < len(todos):
            p.cpu_affinity(todos[-n:])         # os últimos: o núcleo 0 fica com o sistema e a janela
    except Exception:  # noqa: BLE001
        log.debug("afinidade do processo %s", pid, exc_info=True)


def memoria_livre_mb() -> int | None:
    ps = _psutil()
    if ps is None:
        return None
    try:
        return int(ps.virtual_memory().available / 1024 / 1024)
    except Exception:  # noqa: BLE001
        return None


def memoria_da_arvore_mb(pid: int) -> float | None:
    """Memória física do processo e de todos os filhos."""
    ps = _psutil()
    if ps is None:
        return None
    try:
        p = ps.Process(int(pid))
        total = p.memory_info().rss
        for c in p.children(recursive=True):
            try:
                total += c.memory_info().rss
            except Exception:  # noqa: BLE001
                pass
        return total / 1024 / 1024
    except Exception:  # noqa: BLE001
        return None


def mensagem_estouro(limite: int | None = None) -> str:
    lim = limite_ram_mb() if limite is None else limite
    return ("Parei a IA: o Ipê passou do limite de memória ({:.1f} GB, {}% da RAM). Feche exames abertos ou aumente "
            "o limite em Configurações ▸ Desempenho.").format(lim / 1024, ram_pct())


class Vigia:
    """Olha a memória do processo da IA a cada `intervalo` segundos. Se a janela + a IA passarem do limite, encerra
    a árvore do processo (`matar`) e marca `estourou`. Sem o psutil, não faz nada."""

    def __init__(self, pid: int, matar=None, intervalo: float = 2.0, limite_mb: int | None = None,
                 base_mb=None) -> None:
        self.pid = int(pid or 0)
        self.matar = matar
        self.intervalo = intervalo
        self.limite_mb = limite_mb
        self.base_mb = base_mb
        self.estourou = False
        self._parar = threading.Event()
        self._t: threading.Thread | None = None

    def comecar(self) -> Vigia:
        if self.pid and _psutil() is not None and ram_pct() < 100:
            self._t = threading.Thread(target=self._rodar, name="ipe-vigia-memoria", daemon=True)
            self._t.start()
        return self

    def parar(self) -> None:
        self._parar.set()

    def _base(self) -> float:
        if self.base_mb is not None:
            return float(self.base_mb() if callable(self.base_mb) else self.base_mb)
        from ipe.core.sysinfo import process_ram_mb
        return float(process_ram_mb() or 0.0)

    def checar(self) -> bool:
        """Uma olhada; True se estourou (e já mandou encerrar)."""
        usado = memoria_da_arvore_mb(self.pid)
        if usado is None:
            return False
        limite = self.limite_mb if self.limite_mb is not None else limite_ram_mb()
        if usado + self._base() <= limite:
            return False
        self.estourou = True
        log.warning("IA parada: %.0f MB (+ %.0f MB da janela) > limite %d MB", usado, self._base(), limite)
        try:
            if self.matar is not None:
                self.matar()
            else:
                from ipe.ai.totalseg import _filhos_de, encerrar_processos
                encerrar_processos(_filhos_de(self.pid) | {self.pid})
        except Exception:  # noqa: BLE001
            log.debug("encerrar a IA que estourou a memória", exc_info=True)
        return True

    def _rodar(self) -> None:
        while not self._parar.wait(self.intervalo):
            if self.checar():
                return
