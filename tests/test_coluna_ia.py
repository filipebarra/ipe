"""0.100.138: a coluna IA do banco reconhece toda série que uma IA do Ipê grava."""
from __future__ import annotations

import importlib
import pkgutil

import pytest

import ipe.ai as ai_pkg
from ipe.ai.tarefas import ferramentas_da_serie


def _descricoes() -> list[tuple[str, str]]:
    achadas = []
    for m in pkgutil.iter_modules(ai_pkg.__path__):
        try:
            mod = importlib.import_module(f"ipe.ai.{m.name}")
        except Exception:  # noqa: BLE001
            continue
        for nome in dir(mod):
            if not nome.startswith("DESC") or nome.startswith("DESCR"):
                continue
            v = getattr(mod, nome)
            if isinstance(v, str) and v and nome != "DESC_RIGIDEZ_X":
                achadas.append((f"{m.name}.{nome}", v.replace("{}", "1")))
    return achadas


def test_toda_serie_de_ia_aparece_na_coluna():
    descs = _descricoes()
    assert len(descs) > 25
    sem = [n for n, d in descs if not ferramentas_da_serie(d)]
    assert not sem, f"séries de IA que a coluna IA não reconhece: {sem}"


@pytest.mark.parametrize("desc,esperado", [
    ("Calcio coronariano (Agatston) · Ipê", "cálcio coronariano"),
    ("Escore de cálcio coronariano (Agatston) na TC · tabela · Ipê", "cálcio coronariano"),
    ("Aorta por segmento · Ipê", "aorta"),
    ("Dinâmica alinhada 2 · Ipê", "dinâmica alinhada"),
    ("Densidade e calcificações (Ipê) SR", "mama: densidade e calcificações"),
    ("Qualquer coisa · overlay colorido · Ipê", "IA"),
])
def test_nomes_da_coluna(desc, esperado):
    assert ferramentas_da_serie(desc) == esperado


def test_serie_comum_nao_vira_ia():
    for d in ("SCORE CALCIO", "RECON PULMAO", "Scout", "T1 AX", ""):
        assert ferramentas_da_serie(d) == ""
