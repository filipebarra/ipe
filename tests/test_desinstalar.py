"""0.100.176: o que a desinstalação apaga além do programa (ipe uninstall-data), por grupo e só o que foi pedido."""
import json

import pytest

from ipe.core import desinstalar as D
from ipe.core.config import AppPaths


@pytest.fixture()
def casa(tmp_path, monkeypatch):
    base = tmp_path / "local" / "DicomViewer"
    dados = tmp_path / "banco"
    cfg = base                                   # no Windows, configurações e dados padrão moram juntos
    logs = base / "Logs"
    for d in (dados / "Storage" / "x", dados / "postgres", base / "segmentacao" / "venv", base / "pgbin" / "16",
              logs, cfg / "locale"):
        d.mkdir(parents=True, exist_ok=True)
    (dados / "Storage" / "x" / "a.dcm").write_bytes(b"0" * 1000)
    (cfg / "settings.json").write_text("{}")
    (base / "segmentacao" / "venv" / "w.bin").write_bytes(b"0" * 5000)
    (dados / "outra_coisa.txt").write_text("dele")          # fora das listas: nunca sai
    monkeypatch.setattr(D, "_base_local", lambda: base)
    return AppPaths(dados, cfg, logs), base, dados


def test_lista_por_grupo(casa):
    paths, base, dados = casa
    r = D.resumo(paths)
    assert r["banco"]["bytes"] >= 1000 and any(c.endswith("Storage") for c in r["banco"]["caminhos"])
    assert any(c.endswith("pgbin") for c in r["banco"]["caminhos"])
    assert any(c.endswith("settings.json") for c in r["config"]["caminhos"])
    assert r["ia"]["bytes"] >= 5000
    json.dumps(r)


def test_apaga_so_o_grupo_pedido(casa):
    paths, base, dados = casa
    assert D.apagar(["ia"], paths) == []
    assert not (base / "segmentacao").exists()
    assert (dados / "Storage").exists() and (base / "settings.json").exists()
    assert D.apagar(["config"], paths) == []
    assert not (base / "settings.json").exists() and not (base / "Logs").exists()
    assert (dados / "Storage").exists()                      # o banco ficou
    assert D.apagar(["banco"], paths) == []
    assert not (dados / "Storage").exists() and not (base / "pgbin").exists()
    assert (dados / "outra_coisa.txt").exists()              # o que não é do Ipê não sai, e a pasta fica
    assert not base.exists()                                 # pasta vazia sai


def test_cli_recusa_grupo_desconhecido(capsys):
    assert D.main_cli(False, "banco,tudo") == 2
    assert "tudo" in capsys.readouterr().err


def test_instaladores_perguntam():
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    iss = (raiz / "installer" / "ipe.iss").read_text(encoding="utf-8-sig")
    assert "procedure CurUninstallStepChanged" in iss and "uninstall-data --remove" in iss
    assert "Checked := False" in iss                         # nada vem marcado
    for lang in ("english", "brazilianportuguese", "spanish"):
        for k in ("DesTitulo", "DesTexto", "DesBanco", "DesBancoDet", "DesConfig", "DesConfigDet", "DesIa",
                  "DesIaDet", "DesConfirma", "DesErro", "DesOk", "DesCancelar"):
            assert f"{lang}.{k}=" in iss, (lang, k)
    sh = (raiz / "installer" / "linux" / "install.sh").read_text(encoding="utf-8")
    assert "uninstall-data --remove" in sh and "[s/N]" in sh
