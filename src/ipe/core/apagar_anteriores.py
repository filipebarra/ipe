"""Apagar as versões anteriores ao instalar a nova (0.100.197).

Pedido dele: *"na mensagem de versão nova, crie um checkbox (apagar versões anteriores), para apagar as versões
anteriores automaticamente quando instalar a nova"*.

Marcado no aviso de versão nova (fica lembrado em ``atualizar.apagar_anteriores``):

- **Windows (instalador):** o instalador recebe ``/LIMPAR=1`` e esvazia a pasta do programa (``_internal``) antes de
  copiar — sem isso, arquivos das versões antigas que a nova não usa ficavam lá para sempre.
- **Na primeira abertura da versão nova** (``atualizar.limpar_pendente``): apaga os pacotes baixados (centenas de
  MB) e as **outras cópias** do programa que estão nos lugares de sempre e não são a que está aberta nem a que o
  instalador registrou: ``%LOCALAPPDATA%\\Programs\\Ipe`` e ``…\\DicomViewer`` (nome até a 0.99.10) no Windows;
  ``Ipe.app``/``DicomViewer.app`` em Aplicativos (do sistema ou do usuário) e as sobras ``Ipe.app.antigo``/``.novo``
  no Mac.
- Uma pasta só é apagada se tiver **apenas arquivos do programa** (executáveis, bibliotecas, ``_internal``,
  desinstalador…). Qualquer outra coisa dentro (um banco, exames, planilhas) e ela fica — e vai para o registro.
- Banco, exames, configurações e IAs baixadas nunca são tocados (ficam fora da pasta do programa).
"""
from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

log = logging.getLogger(__name__)

CHAVE = "atualizar.apagar_anteriores"          # a marca do checkbox, lembrada
PENDENTE = "atualizar.limpar_pendente"         # versão para a qual a limpeza ficou pendente

NOMES_WINDOWS = ("Ipe", "DicomViewer")
NOMES_MAC = ("Ipe.app", "DicomViewer.app")
# o que pode haver numa pasta de programa (nada de dados do usuário)
_PERMITIDOS = {"_internal", "base_library.zip", "unins000.dat", "unins000.exe", "unins000.msg", "license.txt",
               "licenca.txt", "readme.txt", "leia-me.txt", "_modelos_guardados"}
_EXTENSOES = {".exe", ".dll", ".pyd", ".ico", ".manifest", ".dat", ".msg", ".zip"}


def so_programa(pasta: Path) -> bool:
    """A pasta só tem arquivos do programa (pode ser apagada sem levar nada do usuário)?"""
    try:
        itens = list(Path(pasta).iterdir())
    except OSError:
        return False
    if not itens:
        return True
    for it in itens:
        nome = it.name.lower()
        if nome in _PERMITIDOS:
            continue
        if it.is_file() and it.suffix.lower() in _EXTENSOES:
            continue
        return False
    return any(i.name.lower() in ("ipe.exe", "dicomviewer.exe", "_internal") for i in itens)


def _mesma(a: Path, b: Path | None) -> bool:
    if b is None:
        return False
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return str(a).lower().rstrip("\\/") == str(b).lower().rstrip("\\/")


def copias_antigas(exe: Path | None = None, plataforma: str | None = None, registrada: Path | None = None,
                   locais: list[Path] | None = None) -> list[Path]:
    """As outras cópias do programa nos lugares de sempre (não a aberta, não a registrada pelo instalador)."""
    plataforma = plataforma or sys.platform
    exe = Path(exe or sys.executable)
    out: list[Path] = []
    if plataforma.startswith("win"):
        atual = exe.parent
        if registrada is None and locais is None:
            try:
                from ipe.core import instalacoes as I
                r = I.registrada()
                registrada = Path(r["pasta"]) if r else None
            except Exception:  # noqa: BLE001
                registrada = None
        if locais is None:
            base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Programs"
            locais = [base / n for n in NOMES_WINDOWS]
        for p in locais:
            if p.is_dir() and not _mesma(p, atual) and not _mesma(p, registrada):
                out.append(p)
    elif plataforma == "darwin":
        from ipe.core.atualizar_github import app_do_mac
        atual = app_do_mac(exe)
        if locais is None:
            locais = [Path("/Applications") / n for n in NOMES_MAC] + [Path.home() / "Applications" / n
                                                                       for n in NOMES_MAC]
            if atual is not None:
                locais += [atual.with_name(atual.name + ".antigo"), atual.with_name(atual.name + ".novo")]
        for p in locais:
            if p.is_dir() and not _mesma(p, atual):
                out.append(p)
    return out


def _app_do_mac_so_programa(app: Path) -> bool:
    """Um .app é só programa se tiver Contents/ (e nada de fora dele além de ícones)."""
    try:
        return (app / "Contents").is_dir() and all(i.name in ("Contents", "Icon\r", ".DS_Store")
                                                    for i in app.iterdir())
    except OSError:
        return False


def limpar(dados: Path, exe: Path | None = None, plataforma: str | None = None, registrada: Path | None = None,
           locais: list[Path] | None = None) -> dict:
    """Apaga os pacotes baixados e as cópias antigas. {"apagados": [...], "ficaram": [(pasta, motivo)], "mb": n}."""
    plataforma = plataforma or sys.platform
    apagados: list[str] = []
    ficaram: list[tuple[str, str]] = []
    total = 0
    baixados = Path(dados) / "Atualizacoes"
    if baixados.is_dir():
        for f in baixados.iterdir():
            if f.is_file() and (f.name.startswith(("Ipe-", "Ipe_", "DicomViewer-")) or f.suffix.lower() in
                                (".exe", ".dmg", ".zip", ".part")):
                try:
                    total += f.stat().st_size
                    f.unlink()
                    apagados.append(str(f))
                except OSError as e:
                    ficaram.append((str(f), str(e)))
    for p in copias_antigas(exe, plataforma, registrada, locais):
        ok = _app_do_mac_so_programa(p) if p.suffix == ".app" or ".app." in p.name else so_programa(p)
        if not ok:
            ficaram.append((str(p), "tem arquivos que não são do programa"))
            continue
        try:
            tam = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
        except OSError:
            tam = 0
        try:
            shutil.rmtree(p)
            total += tam
            apagados.append(str(p))
        except OSError as e:
            ficaram.append((str(p), str(e)))
    for a in apagados:
        log.info("versões anteriores: apagado %s", a)
    for p, m in ficaram:
        log.warning("versões anteriores: ficou %s (%s)", p, m)
    return {"apagados": apagados, "ficaram": ficaram, "mb": total / 1024 / 1024}


def marcar_pendente(settings, versao: str) -> None:
    settings.set(PENDENTE, str(versao))
    settings.save()


def tirar_pendente(settings, versao_atual: str) -> bool:
    """Se a limpeza ficou pendente e esta já é a versão nova (ou mais nova): desmarca e diz que é para limpar."""
    alvo = settings.get(PENDENTE, "") or ""
    if not alvo:
        return False
    from ipe.central.atualizacoes import mais_nova
    if mais_nova(alvo, versao_atual):
        return False                        # a versão nova ainda não abriu (o instalador falhou?): espera
    settings.set(PENDENTE, "")
    settings.save()
    return True


def ao_abrir(settings, dados: Path, versao_atual: str, **kw) -> dict | None:
    """Na abertura: se a limpeza ficou pendente e esta já é a versão nova, faz e desmarca."""
    return limpar(dados, **kw) if tirar_pendente(settings, versao_atual) else None
