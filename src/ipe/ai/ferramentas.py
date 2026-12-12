"""As IAs que seguem o contrato comum (0.99.46): um módulo por ferramenta, sem um ramo novo em cada
lugar do programa para cada IA nova.

O módulo de uma ferramenta tem:
`FERRAMENTA`, `TITULO`, `MIN_CORTES`, `MODALIDADES`, `MOTIVO_MODALIDADE`, `CHAVE_SAIDA`, `CHAVE_AUTO`,
`CHAVE_DESTINOS`, `config(settings, chave)`, `exame_serve(info, settings)`,
`escolher_serie(repo, study_uid, settings)`, `ja_feita(repo, study_uid)`, `tarefas(modalidade, settings)`,
`calcular(trabalho, rotulos, settings)`, `gravar(trabalho, res, versao, db, storage, repo=, settings=)`,
`resumo(res)`, `n_itens(res)`, `mensagem(res, minutos)`.

O automático da chegada (`automation/engine.py`), a segmentação pedida à mão (`ui/segmentacao.py`) e a
aba de CAD/IA usam só isto.
"""
from __future__ import annotations

import importlib

#: tipo -> módulo
GENERICAS = {
    "nodulos": "ipe.ai.nodulos",
    "composicao": "ipe.ai.composicao",          # 0.99.47
    "figado_rm": "ipe.ai.figado_rm",            # 0.99.49
    "enfisema": "ipe.ai.enfisema",              # 0.99.77
    "genant": "ipe.ai.genant",                  # 0.99.77
    "figado_lesoes": "ipe.ai.figado_lesoes",    # 0.99.82
    "autopet": "ipe.ai.autopet",                # 0.99.83 (modelo extra)
    "brats": "ipe.ai.brats",                    # 0.99.83 (modelo extra)
    "aorta": "ipe.ai.aorta",                    # 0.99.90: linha central + planos perpendiculares
    "vasos": "ipe.ai.vasos",                    # 0.100.184: vasos da angio-TC (painel Angio por vaso)
    "calcio": "ipe.ai.calcio",                  # 0.99.89: Agatston + órgãos do TotalSegmentator
    "medula": "ipe.ai.medula",                  # 0.100.26: medula e canal por nível (TotalSpineSeg, modelo extra)
    "flames": "ipe.ai.flames",                  # 0.100.25: lesões de substância branca no FLAIR (modelo extra)
    "synthsr": "ipe.ai.synthsr",                # 0.100.23: T1 sintético de 1 mm (imagem, sem achados)
    "carga_pet": "ipe.ai.carga_pet",            # 0.99.88: limiar + órgãos do TotalSegmentator (FDG/PSMA/DOTA)
    "prostata": "ipe.ai.prostata",              # 0.100.79: volume da próstata (+ zonas, modelo de pesquisa opcional)
    "picai": "ipe.ai.picai",                    # 0.100.79: lesões da próstata — modelo de PESQUISA (PI-CAI)
}


def modulo(tipo: str):
    nome = GENERICAS.get(tipo)
    return importlib.import_module(nome) if nome else None


def tipos() -> list[str]:
    return list(GENERICAS)


def preparar_trabalho(t, mod) -> None:
    """Configura um `totalseg.Trabalho` para a ferramenta."""
    t.tarefas_proprias = mod.tarefas
    t.min_cortes = mod.MIN_CORTES
    t.modalidades = tuple(mod.MODALIDADES)
    t.motivo_modalidade = mod.MOTIVO_MODALIDADE
    t.canais_extras = getattr(mod, "canais_extras", None)       # 0.99.83: autoPET, BraTS


def rodar_conta(t, mod, settings):
    """Depois do trabalhador: lê os rótulos e faz a conta. Devolve (resultado, versão)."""
    rotulos, versao, _s = t.ler_rotulos()
    res = mod.calcular(t, rotulos, settings)
    if getattr(res, "versao", None) == "" and versao:
        res.versao = versao
    return res, versao


def gravar(t, mod, res, versao, db, storage, repo, settings) -> dict:
    saida = mod.gravar(t, res, versao, db, storage, repo=repo, settings=settings)
    from ipe.ai import tabela_ot as TO                     # 0.100.133: OT para todas as IAs
    TO.completar(repo, db, storage, settings, t.study_uid, mod.FERRAMENTA, getattr(mod, "TITULO", ""), saida)
    saida[mod.CHAVE_SAIDA] = res
    saida["ferramenta"] = mod.FERRAMENTA
    saida["series_uid"] = t.series_uid
    return saida
