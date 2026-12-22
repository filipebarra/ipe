"""0.100.185: os textos das tabelas e das mensagens das IAs no idioma do programa.

As IAs montam o texto em português (a chave das traduções); aqui ele passa pela tradução na hora de ir para a
tela, para a tabela OT ou para a mensagem de pronto. Em inglês o decimal vira ponto ("10.4 %" → "10.4 %").
"""
from __future__ import annotations

import re

_DECIMAL = re.compile(r"(?<=\d),(?=\d)")
OUVINTES: list = []                 # testes: quem quer ver cada texto que passou (para achar o que falta traduzir)


def numeros(s: str) -> str:
    """0.100.193: o decimal é o ponto em todos os idiomas."""
    from ipe.core import i18n
    return i18n.ponto_decimal(s)


def T(s) -> str:
    """Para a tabela (imagem): traduz, acerta o decimal e troca o "⁻¹" que a fonte da tabela não tem."""
    if not isinstance(s, str) or not s:
        return s
    from ipe.core.i18n import tr
    for f in OUVINTES:
        f(s)
    return numeros(tr(s)).replace("⁻¹", "-1")


def M(s) -> str:
    """Para a mensagem de pronto (tela): traduz e acerta o decimal."""
    if not isinstance(s, str) or not s:
        return s
    from ipe.core.i18n import tr
    for f in OUVINTES:
        f(s)
    return numeros(tr(s))
