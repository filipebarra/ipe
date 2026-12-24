"""Apagar os resultados de uma IA num exame (0.100.195).

Pedido dele: *"quero também poder apagar toda a análise de alguma IA … uma opção de 'apagar resultados dessa IA'"*.
Sai tudo o que a ferramenta gravou no exame: os achados revisáveis (também os confirmados e corrigidos) e as séries
dela — SEG, imagens de conferência, tabelas, a tabela OT e, no “O que mudou?”, o anterior registrado. As séries
originais do exame nunca entram: só as que têm exatamente a descrição que a ferramenta grava.

Sem Qt.
"""
from __future__ import annotations

import importlib
import logging
from pathlib import Path

log = logging.getLogger(__name__)

#: tipo (o do menu) → módulo, além das IAs genéricas de `ai/ferramentas.py`
OUTRAS = {"neuro": "ipe.ai.neuro", "cefalometria": "ipe.ai.cefalometria", "linfonodos": "ipe.ai.linfonodos",
          "coluna": "ipe.ai.coluna", "abdome": "ipe.ai.totalseg", "mudanca": "ipe.imaging.mudanca"}


def modulo(tipo: str):
    from ipe.ai import ferramentas as FE
    nome = FE.GENERICAS.get(tipo) or OUTRAS.get(tipo)
    return importlib.import_module(nome) if nome else None


def ferramenta_dos_achados(tipo: str) -> str:
    mod = modulo(tipo)
    f = getattr(mod, "FERRAMENTA", None) if mod is not None else None
    return f if isinstance(f, str) and f else tipo


def descricoes(tipo: str) -> tuple[set, tuple]:
    """(descrições exatas, trechos) das séries que a ferramenta grava."""
    mod = modulo(tipo)
    exatas: set = set()
    trechos: tuple = ()
    if mod is None:
        return exatas, trechos
    for nome in dir(mod):
        v = getattr(mod, nome)
        if nome.startswith("DESC") and isinstance(v, str) and len(v) >= 4:
            exatas.add(v)
    if tipo == "coluna":
        exatas.add(getattr(mod, "MARCA", ""))
    if tipo == "mudanca":
        trechos = (" · " + mod.MARCA_ANTERIOR + " ", mod.DESC_SEG + " · ")    # 0.100.197: um mapa por série
    titulo = getattr(mod, "TITULO", "")
    if titulo:
        try:
            from ipe.ai import tabela_ot as TO
            exatas.add(TO.descricao(titulo))
        except Exception:  # noqa: BLE001
            log.debug("descrição da tabela OT", exc_info=True)
    exatas.discard("")
    return exatas, trechos


def series(repo, study_uid: str, tipo: str) -> list:
    exatas, trechos = descricoes(tipo)
    out = []
    for se in repo.series_for_study(study_uid, ocultas=True):
        d = se.description or ""
        if d in exatas or any(t in d for t in trechos):
            out.append(se)
    return out


def resumo(repo, study_uid: str, tipo: str) -> tuple[int, list]:
    """(nº de achados, séries) que sairiam."""
    try:
        n = len(repo.achados(study_uid, ferramenta_dos_achados(tipo)))
    except Exception:  # noqa: BLE001
        n = 0
    return n, series(repo, study_uid, tipo)


def apagar(repo, storage_root, study_uid: str, tipo: str) -> dict:
    n = repo.apagar_achados(study_uid, ferramenta_dos_achados(tipo))
    apagadas = []
    for se in series(repo, study_uid, tipo):
        try:
            repo.delete_series(se.series_uid, Path(storage_root))
            apagadas.append(se.description or se.series_uid)
        except Exception:  # noqa: BLE001
            log.exception("apagar a série %s", se.series_uid)
    return {"achados": n, "series": apagadas}
