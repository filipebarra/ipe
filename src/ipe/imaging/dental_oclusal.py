"""Odontologia, etapa 3 do pacote (0.100.174): plano oclusal automático e numeração FDI semiautomática.
Cálculo puro, sem Qt.

**Plano oclusal.** Ao longo da arcada (a cada 2 mm), uma linha vertical em três posições (vestibular, centro,
lingual) acha as coroas: o que é mais denso que o percentil 97 da faixa amostrada (esmalte e dentina). Em cada
coluna, o nível oclusal é o meio entre a ponta das cúspides de baixo das coroas superiores e a de cima das
inferiores (ou a ponta da única arcada que houver). Um plano por mínimos quadrados nesses pontos dá a nova
vertical da arcada, convertida em inclinação (pitch, em torno do eixo direita–esquerda) e rolagem (roll, em
torno do anteroposterior), os mesmos ajustes da "Orientação da arcada". Heurística: confere-se e ajusta-se à mão.

**FDI semiautomático.** O usuário diz o número de um dente e clica nele na panorâmica. Na faixa das coroas da
arcada (superior ou inferior) mede-se, ao longo da arcada, quanto osso denso há em cada posição; os dentes são os
trechos altos, os espaços interproximais os vales. A partir do dente clicado, numera-se para os dois lados na
ordem FDI (18…11, 21…28; 48…41, 31…38); um espaço sem dente mais largo que meio dente consome os números
dos que faltam, pela largura média de cada dente (`fdi.LARGURAS`).
"""
from __future__ import annotations

import numpy as np

from ipe.imaging import fdi as F

PASSO_MM = 2.0
ALCANCE_Z_MM = 28.0
LIMITE_GRAUS = 25.0

ORDEM = {"superior": [f"1{n}" for n in range(8, 0, -1)] + [f"2{n}" for n in range(1, 9)],
         "inferior": [f"4{n}" for n in range(8, 0, -1)] + [f"3{n}" for n in range(1, 9)]}


def _perfis(arco, passo_mm=PASSO_MM, alcance=ALCANCE_Z_MM, deslocs=(-3.0, 0.0, 3.0)):
    """Amostras verticais ao longo da arcada: (colunas, zs, valores máximos entre os deslocamentos)."""
    s = np.asarray(arco.s, float)
    alvo = np.arange(0.0, float(s[-1]) + 1e-9, passo_mm)
    cols = np.unique(np.clip(np.searchsorted(s, alvo), 0, len(s) - 1))
    zs = np.arange(-alcance, alcance + 1e-9, max(arco.step, 0.4))
    base = arco.path[cols]
    v = None
    for d in deslocs:
        P = (base + d * arco.out[cols])[:, None, :] + zs[None, :, None] * arco.up[None, None, :]
        a = arco.amostrar(P)
        v = a if v is None else np.maximum(v, a)
    return cols, zs, v


def limiar_dos_dentes(valores: np.ndarray, t_metal: float | None = None) -> float:
    """Percentil 97 da faixa amostrada. Com metal no exame (coroa, implante, restauração), o percentil é tirado
    só do que não é metal — senão o limiar sobe para o metal e só as coroas metálicas contam como dente
    (0.100.175, achado ao gravar os vídeos com a CBCT sintética)."""
    v = np.asarray(valores)
    if t_metal is not None:
        resto = v[v < t_metal]
        if resto.size > 100:
            return float(np.percentile(resto, 97))
    return float(np.percentile(v, 97))


def _limiar_do_metal(arco) -> float | None:
    try:
        from ipe.imaging.dental_mar import limiar_do_metal
        return limiar_do_metal(arco.vol.data)
    except Exception:  # noqa: BLE001 — sem o volume (testes com arcada falsa): segue sem descontar o metal
        return None


def niveis_oclusais(arco) -> dict:
    """Nível oclusal (mm ao longo da vertical da arcada) em colunas ao longo dela."""
    cols, zs, v = _perfis(arco)
    t = limiar_dos_dentes(v, _limiar_do_metal(arco))
    niveis, usados = [], []
    for k in range(len(cols)):
        z = zs[v[k] >= t]
        if z.size < 3:
            continue
        zc = float(np.median(z))
        sup, inf = z[z > zc], z[z <= zc]
        if sup.size >= 2 and inf.size >= 2 and float(np.percentile(sup, 5)) - float(np.percentile(inf, 95)) < 12.0:
            nivel = (float(np.percentile(sup, 5)) + float(np.percentile(inf, 95))) / 2
        else:
            nivel = zc
        niveis.append(nivel)
        usados.append(int(cols[k]))
    return {"colunas": np.asarray(usados, int), "niveis": np.asarray(niveis, float), "limiar": t}


def angulos_da_vertical(n) -> tuple[float, float]:
    """(pitch, roll) em graus que levam a vertical (0, 0, 1) ao vetor n, como a `Arcada` aplica (roll ∘ pitch)."""
    n = np.asarray(n, float)
    n = n / (np.linalg.norm(n) + 1e-12)
    if n[2] < 0:
        n = -n
    pitch = float(np.degrees(-np.arcsin(np.clip(n[1], -1, 1))))
    roll = float(np.degrees(np.arctan2(n[0], n[2])))
    return pitch, roll


def plano_oclusal(arco) -> dict:
    """{"pitch", "roll" (graus, somados aos atuais da arcada), "normal", "residuo_mm", "n_pontos"}."""
    r = niveis_oclusais(arco)
    if len(r["colunas"]) < 6:
        raise ValueError("Não achei dentes suficientes ao longo da arcada para o plano oclusal.")
    P = arco.path[r["colunas"]] + r["niveis"][:, None] * arco.up[None, :]
    c = P.mean(axis=0)
    # mínimos quadrados robustos: duas passadas, tirando o pior quinto
    for _ in range(2):
        _u, _s, vt = np.linalg.svd(P - c, full_matrices=False)
        n = vt[-1]
        d = np.abs((P - c) @ n)
        if len(P) > 10:
            manter = d <= np.percentile(d, 80)
            P = P[manter]
            c = P.mean(axis=0)
    _u, _s, vt = np.linalg.svd(P - c, full_matrices=False)
    n = vt[-1]
    if n @ arco.up < 0:
        n = -n
    pitch, roll = angulos_da_vertical(n)
    if abs(pitch) > LIMITE_GRAUS or abs(roll) > LIMITE_GRAUS:
        raise ValueError(f"O plano achado está inclinado demais ({pitch:.0f}°, {roll:.0f}°); ajuste à mão "
                         "(Orientação da arcada).")
    residuo = float(np.sqrt(np.mean(((P - c) @ n) ** 2)))
    return {"pitch": pitch, "roll": roll, "normal": n.tolist(), "residuo_mm": residuo, "n_pontos": int(len(P)),
            "centro": c.tolist()}


# ---------------------------------------------------------------- numeração FDI
def perfil_das_coroas(arco, superior: bool, faixa_mm: float = 9.0, passo_mm: float = 0.5):
    """(s ao longo da arcada em mm, colunas, quanto de dente há em cada posição) na faixa das coroas."""
    oc = niveis_oclusais(arco)
    s = np.asarray(arco.s, float)
    alvo = np.arange(0.0, float(s[-1]) + 1e-9, passo_mm)
    cols = np.clip(np.searchsorted(s, alvo), 0, len(s) - 1)
    if len(oc["colunas"]):
        nivel = np.interp(s[cols], s[oc["colunas"]], oc["niveis"])
    else:
        nivel = np.zeros(len(cols))
    zs = np.arange(0.5, faixa_mm + 1e-9, max(arco.step, 0.4)) * (1 if superior else -1)
    tot = np.zeros(len(cols))
    for d in (-2.0, 0.0, 2.0):
        P = (arco.path[cols] + d * arco.out[cols])[:, None, :] + (nivel[:, None] + zs[None, :])[..., None] * arco.up[None, None, :]
        v = arco.amostrar(P)
        tot += (v >= oc["limiar"]).sum(axis=1)
    # suaviza 1,5 mm
    k = max(1, int(round(1.5 / passo_mm)))
    perfil = np.convolve(tot, np.ones(2 * k + 1) / (2 * k + 1), mode="same")
    return s[cols], cols, perfil, nivel


def segmentar_dentes(s: np.ndarray, perfil: np.ndarray, largura_min_mm: float = 3.0) -> list[dict]:
    """Trechos com dente: [{"ini", "fim", "centro" (mm)}], separados nos vales do perfil."""
    if perfil.max() <= 0:
        return []
    alto = perfil >= 0.25 * float(np.percentile(perfil[perfil > 0], 75))
    # vales dentro dos trechos altos: mínimos locais bem mais baixos que os vizinhos
    passo = float(np.median(np.diff(s))) if len(s) > 1 else 0.5
    r = max(2, int(round(2.5 / passo)))
    corte = np.zeros(len(perfil), bool)
    for i in range(r, len(perfil) - r):
        if not alto[i]:
            continue
        janela = perfil[i - r:i + r + 1]
        if perfil[i] == janela.min() and perfil[i] < 0.7 * min(perfil[i - r:i].max(), perfil[i + 1:i + r + 1].max()):
            corte[i] = True
    dentes, ini = [], None
    for i in range(len(perfil)):
        dentro = alto[i] and not corte[i]
        if dentro and ini is None:
            ini = i
        if (not dentro or i == len(perfil) - 1) and ini is not None:
            fim = i if dentro else i - 1
            if s[fim] - s[ini] >= largura_min_mm:
                peso = perfil[ini:fim + 1]
                c = float((s[ini:fim + 1] * peso).sum() / max(peso.sum(), 1e-9))
                dentes.append({"ini": float(s[ini]), "fim": float(s[fim]), "centro": c})
            ini = None
    return dentes


def _largura(numero: str) -> float:
    return F.LARGURAS[int(numero[1]) - 1]


def numerar(dentes: list[dict], k_clicado: int, numero: str) -> dict:
    """Números FDI dos trechos, a partir do clicado; os espaços sem dente consomem os números que faltam."""
    q = int(numero[0])
    ordem = ORDEM["superior" if q in (1, 2) else "inferior"]
    if numero not in ordem:
        raise ValueError("Use um número de dente permanente (11–48).")
    out = {k_clicado: numero}
    for passo in (1, -1):
        idx = ordem.index(numero)
        k = k_clicado
        while 0 <= k + passo < len(dentes):
            a, b = (dentes[k], dentes[k + passo]) if passo > 0 else (dentes[k + passo], dentes[k])
            vao = b["ini"] - a["fim"]
            idx += passo
            # o vão pode ter dentes faltando: cada um que caiba (mais de meia largura) pula um número
            while 0 <= idx < len(ordem) and vao > 0.5 * _largura(ordem[idx]) + 1.0:
                vao -= _largura(ordem[idx])
                idx += passo
            if not (0 <= idx < len(ordem)):
                break
            k += passo
            out[k] = ordem[idx]
    return out


def numerar_pela_arcada(arco, ponto_mm, numero: str) -> dict:
    """{número: {"s", "col", "nivel"}} dos dentes da arcada do número, a partir do dente clicado."""
    numero = str(numero).strip()
    if len(numero) != 2 or not numero.isdigit() or int(numero[0]) not in (1, 2, 3, 4) or not 1 <= int(numero[1]) <= 8:
        raise ValueError("Use um número de dente permanente (11–48).")
    superior = int(numero[0]) in (1, 2)
    s, cols, perfil, nivel = perfil_das_coroas(arco, superior)
    dentes = segmentar_dentes(s, perfil)
    if not dentes:
        raise ValueError("Não achei as coroas dos dentes nesta arcada.")
    col = arco.coluna_mais_proxima(np.asarray(ponto_mm, float))
    s_clic = float(arco.s[col])
    k = int(np.argmin([0 if d["ini"] <= s_clic <= d["fim"] else min(abs(d["ini"] - s_clic), abs(d["fim"] - s_clic))
                       for d in dentes]))
    nums = numerar(dentes, k, numero)
    out = {}
    for kk, num in nums.items():
        c = dentes[kk]["centro"]
        i = int(np.argmin(np.abs(s - c)))
        out[num] = {"s": c, "col": int(cols[i]), "nivel": float(nivel[i]) + (4.0 if superior else -4.0)}
    return out
