"""Numeração dentária FDI (ISO 3950) e a sugestão do número a partir do ponto clicado na panorâmica.

Permanentes: 11–18, 21–28 (superiores, direita e esquerda do paciente), 31–38, 41–48 (inferiores, esquerda e direita).
Decíduos: 51–55, 61–65, 71–75, 81–85. O Ipê só **sugere**; quem decide é o usuário.
"""
from __future__ import annotations

# largura mesiodistal média (mm) de 1 (incisivo central) a 8 (terceiro molar), média de superior e inferior
LARGURAS = (8.0, 6.5, 7.5, 7.0, 6.8, 10.0, 9.5, 8.5)

PERMANENTES = [f"{q}{n}" for q in (1, 2, 3, 4) for n in range(1, 9)]
DECIDUOS = [f"{q}{n}" for q in (5, 6, 7, 8) for n in range(1, 6)]


def numero_por_distancia(dist_mm: float, direita: bool, superior: bool) -> str:
    """Número FDI estimado a `dist_mm` da linha média, ao longo da arcada, no lado dado."""
    acc = 0.0
    n = len(LARGURAS)
    for i, w in enumerate(LARGURAS, start=1):
        acc += w
        if dist_mm < acc:
            n = i
            break
    if superior:
        q = 1 if direita else 2
    else:
        q = 4 if direita else 3
    return f"{q}{n}"


def sugerir(arco, col: float, z_mm: float) -> str:
    """Sugestão para um clique na panorâmica: `col` = coluna (ponto do caminho), `z_mm` = altura em relação
    ao plano da arcada (positivo = acima → superior)."""
    i = int(max(0, min(len(arco.path) - 1, round(col))))
    dist = abs(float(arco.s[i]) - arco.s_med)
    direita = float(arco.s[i]) < arco.s_med        # o caminho vai da direita do paciente para a esquerda
    return numero_por_distancia(dist, direita, z_mm >= 0)


def lado_e_arcada(numero: str) -> str:
    """Texto do número: '36' → 'inferior esquerdo'."""
    if len(numero) != 2 or not numero.isdigit():
        return ""
    q = int(numero[0])
    return {1: "superior direito", 2: "superior esquerdo", 3: "inferior esquerdo", 4: "inferior direito",
            5: "superior direito (decíduo)", 6: "superior esquerdo (decíduo)",
            7: "inferior esquerdo (decíduo)", 8: "inferior direito (decíduo)"}.get(q, "")


LARGURAS_DECIDUOS = (6.5, 6.0, 7.0, 7.0, 9.0)


def posicao_do_dente(numero: str):
    """(distância do centro do dente à linha média em mm, direita?, superior?) ou None se o número não existe."""
    if len(numero) != 2 or not numero.isdigit():
        return None
    q, n = int(numero[0]), int(numero[1])
    dec = q >= 5
    larg = LARGURAS_DECIDUOS if dec else LARGURAS
    if q not in (1, 2, 3, 4, 5, 6, 7, 8) or not (1 <= n <= len(larg)):
        return None
    dist = sum(larg[:n - 1]) + larg[n - 1] / 2
    qq = q - 4 if dec else q
    direita = qq in (1, 4)
    superior = qq in (1, 2)
    return dist, direita, superior
