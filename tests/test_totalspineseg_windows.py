"""0.100.186: no Windows não existe o "forkserver" — o TotalSpineSeg não pode receber --no-stalling lá."""
import subprocess

import numpy as np
import pytest

from ipe.ai import totalseg_worker as W


@pytest.mark.parametrize("metodos,espera", [(["spawn"], False), (["fork", "spawn", "forkserver"], True)])
def test_no_stalling_so_onde_existe_forkserver(tmp_path, monkeypatch, metodos, espera):
    import multiprocessing as mp
    monkeypatch.setattr(mp, "get_all_start_methods", lambda: metodos)
    monkeypatch.setattr(W, "_python_da_medula", lambda: "python")
    monkeypatch.setattr(W, "_pesos", lambda: tmp_path)
    visto = {}

    def rodar(cmd, **k):
        visto["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 1, "", "parou")
    monkeypatch.setattr(subprocess, "run", rodar)
    with pytest.raises(RuntimeError):
        W._totalspineseg(np.zeros((4, 8, 8), np.int16), {"affine": np.eye(4).tolist()}, tmp_path)
    assert ("--no-stalling" in visto["cmd"]) is espera
