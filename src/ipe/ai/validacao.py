"""IAs e ferramentas que o autor do Ipê ainda não validou (0.100.184).

Aviso pequeno, sem destaque: uma frase no fim da dica do botão, da mensagem de "pronto" e das janelas próprias.
Quando uma for validada, basta tirá-la de `NAO_VALIDADAS`.
"""
from __future__ import annotations

NAO_VALIDADAS = frozenset({
    "calc_vascular",            # calcificações vasculares na mama
    "composicao",               # composição corporal (e a densidade óssea oportunista, que sai junto)
    "densidade_osso",
    "nodulos", "genant", "figado_lesoes", "aorta", "vasos", "calcio", "carga_pet",
    "autopet", "brats", "flames", "medula", "synthsr", "prostata", "picai",
    "indices", "neuro",         # índices do crânio (MRPI, Evans…)
    "medsam2",                  # segmentação pela caixa
    "cefalometria",
    "elastografia",             # rigidez do fígado na elastografia por RM
    "posicionamento",           # 0.100.198: posicionamento da mamografia (detecção clássica)
})

AVISO = "Ainda não validada."


def nao_validada(chave: str) -> bool:
    return bool(chave) and chave in NAO_VALIDADAS


def aviso() -> str:
    from ipe.core.i18n import tr
    return tr(AVISO)


def nota(chave: str) -> str:
    """Para o fim de uma mensagem: uma linha em branco e a frase (ou nada)."""
    return f"\n\n{aviso()}" if nao_validada(chave) else ""


def dica(texto: str, chave: str) -> str:
    return f"{texto} — {aviso()}" if nao_validada(chave) and texto else texto


def rotulo(chave: str, parent=None):
    """QLabel pequeno e cinza para o pé de uma janela (None se a ferramenta já foi validada)."""
    if not nao_validada(chave):
        return None
    from PySide6.QtWidgets import QLabel
    lb = QLabel(aviso(), parent)
    lb.setObjectName("aviso_nao_validada")
    lb.setStyleSheet("color: gray; font-size: 11px")
    return lb
