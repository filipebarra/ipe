"""O que a desinstalação pode apagar além do programa (0.100.176, pedido dele: "desinstalador: perguntar se quer
apagar banco de dados, configurações…").

O desinstalador do Windows (installer/ipe.iss) e o `install.sh --uninstall` do Linux perguntam, com tudo
**desmarcado**, e chamam `ipe uninstall-data --remove banco,config,ia` antes de tirar os arquivos do programa.
Quem decide o que é cada coisa é este módulo, que sabe onde o programa grava — o instalador não precisa repetir os
caminhos. Três grupos:

- **banco**: banco de dados e exames da pasta do banco deste computador (PostgreSQL embutido, `Storage`, lixeira,
  backups, cache do servidor central, o SQLite antigo) e os executáveis do PostgreSQL extraídos (`pgbin`).
  Só a pasta do banco **deste** computador: o servidor central e os bancos "+ Local" (HD externo) não são tocados.
- **config**: preferências e dados do programa nesta conta — settings.json, traduções editadas, certificados,
  cópias das configurações, sessão, registros (logs) e instaladores baixados das atualizações.
- **ia**: as IAs instaladas (ambientes e modelos em `segmentacao`), que costumam ter vários GB.

Nada é apagado fora dessas listas: numa pasta que mistura banco e configurações (o padrão no Windows), cada grupo
apaga só os seus itens, e a pasta só some se ficar vazia.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)

GRUPOS = ("banco", "config", "ia")
ITENS_BANCO = ("postgres", "Storage", "Lixeira", "Backups", "CacheCentral", "dicomviewer.sqlite",
               "dicomviewer.sqlite-wal", "dicomviewer.sqlite-shm")
ITENS_CONFIG = ("settings.json", "locale", "certificados", "backups_config")


def _base_local() -> Path:
    from platformdirs import user_data_dir

    from ipe import DATA_NAME
    return Path(user_data_dir(DATA_NAME, appauthor=False))


def caminhos(paths=None) -> dict[str, list[Path]]:
    """Os caminhos de cada grupo que existem neste computador."""
    from ipe.core.config import get_paths
    paths = paths or get_paths(criar=False)
    dados, config, logs = Path(paths.data), Path(paths.config), Path(paths.logs)
    base = _base_local()
    try:
        from ipe.ui.sessao import ARQUIVO as SESSAO
    except Exception:  # noqa: BLE001 — sem a interface (servidor sem Qt)
        SESSAO = "sessao.json"
    grupos = {
        "banco": [dados / n for n in ITENS_BANCO] + [base / "pgbin"],
        "config": [config / n for n in ITENS_CONFIG] + [config / SESSAO, logs, base / "Atualizacoes",
                                                        dados / "Atualizacoes"],
        "ia": [base / "segmentacao"],
    }
    vistos: set[Path] = set()
    out: dict[str, list[Path]] = {}
    for g, lista in grupos.items():
        out[g] = []
        for p in lista:
            try:
                r = p.resolve()
            except OSError:
                r = p
            if r in vistos or not p.exists():
                continue
            vistos.add(r)
            out[g].append(p)
    return out


def tamanho(p: Path) -> int:
    if p.is_file():
        try:
            return p.stat().st_size
        except OSError:
            return 0
    total = 0
    for raiz, _dirs, arqs in os.walk(p, onerror=lambda e: None):
        for a in arqs:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return total


def resumo(paths=None) -> dict:
    """{grupo: {"caminhos": [...], "bytes": n}} — o que `ipe uninstall-data --list` mostra."""
    c = caminhos(paths)
    return {g: {"caminhos": [str(p) for p in c[g]], "bytes": sum(tamanho(p) for p in c[g])} for g in GRUPOS}


def _parar_postgres(pgdata: Path) -> None:
    """Desliga o PostgreSQL embutido que ainda esteja de pé nesta pasta (senão o Windows não deixa apagar)."""
    if not (pgdata / "postmaster.pid").exists():
        return
    exe = "pg_ctl.exe" if sys.platform.startswith("win") else "pg_ctl"
    for bin_ in sorted((_base_local() / "pgbin").glob(f"*/**/{exe}")):
        try:
            subprocess.run([str(bin_), "stop", "-D", str(pgdata), "-m", "fast", "-w", "-t", "20"],
                           capture_output=True, timeout=40,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return
        except Exception:  # noqa: BLE001
            log.exception("pg_ctl stop")
    try:                                   # programa rodando do código-fonte: pixeltable_pgserver
        from ipe.core import pg_embutido
        pg_embutido.desligar_todos()
    except Exception:  # noqa: BLE001
        pass


def _apagar(p: Path) -> str | None:
    try:
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            p.unlink()
        return None
    except FileNotFoundError:
        return None
    except OSError as e:
        return f"{p}: {e}"


def apagar(grupos, paths=None) -> list[str]:
    """Apaga os grupos pedidos. Devolve a lista de erros (vazia = tudo certo). Pastas que ficarem vazias saem."""
    from ipe.core.config import get_paths
    paths = paths or get_paths(criar=False)
    pedidos = [g for g in grupos if g in GRUPOS]
    c = caminhos(paths)
    erros: list[str] = []
    if "banco" in pedidos:
        _parar_postgres(Path(paths.data) / "postgres")
    for g in pedidos:
        for p in c[g]:
            e = _apagar(p)
            if e:
                erros.append(e)
    for pasta in {Path(paths.data), Path(paths.config), _base_local()}:
        try:
            if pasta.is_dir() and not any(pasta.iterdir()):
                pasta.rmdir()
        except OSError:
            pass
    if "banco" in pedidos and sys.platform.startswith("win"):
        try:
            import winreg
            from ipe.core.config import REG_CHAVE
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_CHAVE, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, "DataDir")
        except OSError:
            pass
    return erros


def main_cli(lista: bool, remover: str) -> int:
    if lista:
        print(json.dumps(resumo(), ensure_ascii=False, indent=1))
        return 0
    grupos = [g.strip() for g in (remover or "").split(",") if g.strip()]
    ruins = [g for g in grupos if g not in GRUPOS]
    if ruins:
        print(f"Unknown group(s): {', '.join(ruins)} (use {', '.join(GRUPOS)})", file=sys.stderr)
        return 2
    erros = apagar(grupos)
    for e in erros:
        try:
            print(e, file=sys.stderr)
        except UnicodeEncodeError:
            print(e.encode("ascii", "replace").decode(), file=sys.stderr)
    return 1 if erros else 0
