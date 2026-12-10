"""Perfusão de crânio por TC ou RM (DSC) — CBV, CBF, MTT, Tmax e TTP (0.100.183).

Pedido dele (10/12/2026), depois de ver o Inobitec ("Perfusion Analysis": CBV, CBF, MTT e Tmax ao mesmo tempo).

Caminho, o de sempre na literatura (Østergaard 1996; Wintermark 2005):

1. **Série dinâmica**: os mesmos cortes repetidos no tempo (k imagens em cada posição). O tempo de cada fase vem
   do horário de aquisição; sem horário distinto, do TR (RM) ou do intervalo informado.
2. **Concentração**: TC — realce em HU sobre a linha de base (C = HU − HU₀); RM DSC — ΔR2* = −ln(S/S₀)/TE.
   A linha de base são as fases antes da chegada do contraste (achada pela curva média do encéfalo).
3. **Função arterial (AIF)**: automática — voxels com pico alto, chegada precoce e bolo estreito (média dos
   melhores), ou num ponto que ele escolhe.
4. **Deconvolução**: SVD em bloco circulante (Wu 2003) — insensível ao atraso da AIF — com o limiar escolhido por
   voxel pelo índice de oscilação (oSVD); ou um limiar fixo, se ele preferir. O resíduo R(t) dá **CBF** = máx R, **Tmax** = instante do máx.
5. **CBV** = ∫C / ∫AIF; **MTT** = CBV / CBF (teorema do volume central); **TTP** = instante do pico da curva.

Unidades: na TC, CBV em mL/100 g e CBF em mL/100 g/min (fator de hematócrito 0,73 e densidade 1,04 g/mL); na RM
os valores são **relativos** (a AIF em ΔR2* não é concentração absoluta) — a tela diz isso. MTT e Tmax em segundos.

Ferramenta de pesquisa e ensino: os limiares de penumbra (Tmax > 6 s, CBF < 30%) não são aplicados aqui.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

KH, RHO = 0.73, 1.04
_trap = getattr(np, "trapezoid", None) or np.trapz
SERIE_PERFUSAO = 945
MAPAS = (("cbf", "CBF", "mL/100 g/min"), ("cbv", "CBV", "mL/100 g"), ("mtt", "MTT", "s"), ("tmax", "Tmax", "s"),
         ("ttp", "TTP", "s"))


class PerfusaoErro(ValueError):
    pass


@dataclass
class Resultado:
    mapas: dict[str, np.ndarray]                    # (Z, Y, X) float32, NaN fora do encéfalo
    aif: np.ndarray                                 # curva de concentração da AIF
    vof: np.ndarray | None
    tempos: np.ndarray
    chegada: int
    base: tuple[int, int]
    aif_voxels: list = field(default_factory=list)  # (z, y, x) dos voxels usados
    relativo: bool = False
    tipo: str = "CT"
    reducao: int = 1


def _box2(a: np.ndarray) -> np.ndarray:
    """Média 3×3 no plano (últimos dois eixos), sem scipy."""
    p = np.pad(a, [(0, 0)] * (a.ndim - 2) + [(1, 1), (1, 1)], mode="edge")
    s = np.zeros_like(a, dtype=np.float32)
    for dy in range(3):
        for dx in range(3):
            s += p[..., dy:dy + a.shape[-2], dx:dx + a.shape[-1]]
    return s / 9.0


def reduzir(sinal: np.ndarray, f: int) -> np.ndarray:
    if f <= 1:
        return sinal.astype(np.float32)
    *pre, h, w = sinal.shape
    h2, w2 = (h // f) * f, (w // f) * f
    a = sinal[..., :h2, :w2].astype(np.float32)
    return a.reshape(*pre, h2 // f, f, w2 // f, f).mean((-3, -1))


def chegada_do_bolo(curva_media: np.ndarray, tipo: str) -> int:
    """Primeira fase em que a curva média do encéfalo sai da linha de base (3 desvios das primeiras fases)."""
    c = np.asarray(curva_media, float)
    n0 = max(3, min(8, len(c) // 5))
    base = c[1:n0] if len(c) > n0 + 2 else c[:n0]
    mu, sd = float(base.mean()), float(base.std()) or abs(float(base.mean())) * 0.01 + 1e-6
    sinal = (c - mu) if tipo == "CT" else (mu - c)
    acima = np.nonzero(sinal > 3 * sd)[0]
    acima = acima[acima >= n0 // 2]
    if not len(acima):
        raise PerfusaoErro("não achei a chegada do contraste na curva média")
    return int(acima[0])


def concentracao(sinal: np.ndarray, tipo: str, te_ms: float, base: tuple[int, int]) -> np.ndarray:
    """(T, Z, Y, X) → concentração (T, Z, Y, X). TC: ΔHU. RM: ΔR2* (1/s)."""
    b0, b1 = base
    s0 = sinal[b0:b1].mean(0)
    if tipo == "CT":
        return (sinal - s0[None]).astype(np.float32)
    te = max(te_ms, 1.0) / 1000.0
    with np.errstate(divide="ignore", invalid="ignore"):
        r = -np.log(np.clip(sinal, 1e-3, None) / np.clip(s0, 1e-3, None)[None]) / te
    return np.nan_to_num(r, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)


def mascara_encefalo(sinal: np.ndarray, tipo: str, base: tuple[int, int]) -> np.ndarray:
    s0 = sinal[base[0]:base[1]].mean(0)
    if tipo == "CT":
        return (s0 > 0) & (s0 < 80)                     # parênquima (sem osso, ar e calcificação)
    return s0 > 0.15 * float(np.percentile(s0, 99))


def _largura_meia_altura(c: np.ndarray) -> np.ndarray:
    """FWHM em fases, por voxel (c: T × N)."""
    pico = c.max(0)
    acima = c >= (pico / 2)[None]
    return acima.sum(0).astype(np.float32)


def aif_automatica(conc: np.ndarray, mascara: np.ndarray, quantos: int = 12) -> tuple[np.ndarray, list]:
    """Média dos voxels com perfil de artéria: pico alto, chegada cedo, bolo estreito."""
    T = conc.shape[0]
    c = conc.reshape(T, -1)
    m = mascara.reshape(-1)
    idx = np.nonzero(m)[0]
    if len(idx) < quantos:
        raise PerfusaoErro("poucos voxels de encéfalo para achar a artéria")
    cc = c[:, idx]
    pico = cc.max(0)
    corte = np.percentile(pico, 98)
    cand = np.nonzero(pico >= corte)[0]
    ttp = cc[:, cand].argmax(0)
    fw = _largura_meia_altura(cc[:, cand])
    # cedo e estreito: pontuação pelo pico sobre (chegada × largura)
    nota = pico[cand] / ((ttp + 1.0) * np.maximum(fw, 1.0))
    # descarta o que não volta perto da base no fim (veia, tecido): artéria tem recirculação baixa
    fim = cc[-max(2, T // 6):, cand].mean(0)
    nota = np.where(fim < 0.5 * pico[cand], nota, nota * 0.2)
    ordem = np.argsort(nota)[::-1][:quantos]
    ordem = ordem[nota[ordem] >= 0.5 * nota[ordem[0]]]          # só os que parecem mesmo artéria
    melhores = cand[ordem]
    escolhidos = idx[melhores]
    zyx = [tuple(int(v) for v in np.unravel_index(i, mascara.shape)) for i in escolhidos]
    return cc[:, melhores].mean(1), zyx


def vof_automatica(conc: np.ndarray, mascara: np.ndarray, aif: np.ndarray, quantos: int = 12) -> np.ndarray | None:
    """Saída venosa (seio sagital): maior área sob a curva, pico depois da AIF."""
    T = conc.shape[0]
    c = conc.reshape(T, -1)[:, mascara.reshape(-1)]
    if c.shape[1] < quantos:
        return None
    area = c.sum(0)
    tard = c.argmax(0) > int(np.argmax(aif))
    area = np.where(tard, area, -np.inf)
    melhores = np.argsort(area)[::-1][:quantos]
    melhores = melhores[area[melhores] >= 0.5 * area[melhores[0]]]
    return c[:, melhores].mean(1)


def _inversas(aif: np.ndarray, dt: float, limiares) -> list[np.ndarray]:
    T = len(aif)
    L = 2 * T
    a = np.zeros(L)
    a[:T] = aif
    # matriz circulante (Wu 2003): A[i, j] = a[(i - j) mod L] · dt
    idx = (np.arange(L)[:, None] - np.arange(L)[None, :]) % L
    A = a[idx] * dt
    U, s, Vt = np.linalg.svd(A)
    if not s.size or s[0] <= 0:
        raise PerfusaoErro("a curva arterial está vazia")
    out = []
    for lim in limiares:
        sinv = np.where(s >= lim * s[0], 1.0 / s, 0.0)
        out.append((Vt.T * sinv) @ U.T)
    return out


def indice_de_oscilacao(R: np.ndarray) -> np.ndarray:
    """OI de Wu 2003: o quanto o resíduo oscila (ruído amplificado pela deconvolução)."""
    L = R.shape[0]
    d2 = np.abs(R[2:] - 2 * R[1:-1] + R[:-2]).sum(0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(R.max(0) > 0, d2 / (L * R.max(0)), np.inf)


def deconvolver(conc_t_n: np.ndarray, aif: np.ndarray, dt: float, limiar: float | None = None,
                oi_max: float = 0.095) -> np.ndarray:
    """Resíduo R(t)·CBF por SVD em bloco circulante. conc: (T, N) → (2T, N).

    `limiar` fixo (fração do maior valor singular) ou None = **oSVD**: por voxel, o menor limiar (de 2% a 40%)
    cujo resíduo não oscila demais (OI ≤ `oi_max`). O limiar fixo alto subestima o CBF; o adaptativo, não."""
    T = len(aif)
    L = 2 * T
    cp = np.zeros((L, conc_t_n.shape[1]), np.float64)
    cp[:T] = conc_t_n
    if limiar is not None:
        return (_inversas(aif, dt, [limiar])[0] @ cp).astype(np.float32)
    limiares = (0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4)
    inv = _inversas(aif, dt, limiares)
    out = None
    feito = np.zeros(conc_t_n.shape[1], bool)
    for k, Ai in enumerate(inv):
        R = Ai @ cp
        ok = (indice_de_oscilacao(R) <= oi_max) & ~feito
        if out is None:
            out = np.empty_like(R)
        out[:, ok] = R[:, ok]
        feito |= ok
        if k == len(inv) - 1:
            out[:, ~feito] = R[:, ~feito]
        if feito.all():
            break
    return out.astype(np.float32)


def calcular(sinal: np.ndarray, tempos: np.ndarray, tipo: str = "CT", te_ms: float = 30.0,
             limiar_svd: float | None = None,
             aif: np.ndarray | None = None, suavizar: bool = True, reducao: int = 1,
             progresso=None) -> Resultado:
    """`sinal`: (T, Z, Y, X) em HU (TC) ou intensidade (RM); `tempos` em s (T,)."""
    tipo = "CT" if tipo.upper() == "CT" else "MR"
    sinal = np.asarray(sinal, np.float32)
    if sinal.ndim != 4 or sinal.shape[0] < 8:
        raise PerfusaoErro("são precisas pelo menos 8 fases no tempo")
    if reducao > 1:
        sinal = reduzir(sinal, reducao)
    bruto = sinal          # a artéria é pequena: a AIF sai do sinal sem suavizar (a média 3×3 a diluiria)
    tempos = np.asarray(tempos, float)
    T = sinal.shape[0]
    if len(tempos) != T or np.any(np.diff(tempos) <= 0):
        raise PerfusaoErro("os tempos das fases não são crescentes")
    dt = float(np.median(np.diff(tempos)))
    # tempos irregulares: reamostra na grade de dt
    if np.ptp(np.diff(tempos)) > 0.25 * dt:
        grade = np.arange(tempos[0], tempos[-1] + 1e-6, dt)
        flat = sinal.reshape(T, -1)
        novo = np.empty((len(grade), flat.shape[1]), np.float32)
        for k in range(flat.shape[1]):
            novo[:, k] = np.interp(grade, tempos, flat[:, k])
        sinal = novo.reshape((len(grade),) + sinal.shape[1:])
        bruto = sinal
        tempos, T = grade, len(grade)
    s0_rough = sinal[: max(2, T // 8)].mean(0)
    if tipo == "CT":
        m0 = (s0_rough > 0) & (s0_rough < 80)
    else:
        m0 = s0_rough > 0.15 * float(np.percentile(s0_rough, 99))
    if m0.sum() < 20:
        raise PerfusaoErro("não achei encéfalo na série")
    # a chegada é a da artéria (a primeira a realçar), não a do encéfalo médio: senão a linha de base pega o
    # começo do bolo nas artérias e a AIF sai menor do que é. 1ª passada com base curta → AIF → chegada.
    vox = sinal.reshape(T, -1)[:, m0.reshape(-1)]
    try:
        chegada_media = chegada_do_bolo(vox.mean(1), tipo)
    except PerfusaoErro:
        chegada_media = max(3, T // 6)
    base0 = (1 if chegada_media > 4 else 0, max(2, min(chegada_media - 2, T // 8 + 1)))
    conc0 = concentracao(sinal, tipo, te_ms, base0)
    conc0[:, ~m0] = 0
    try:
        aif0, _v = aif_automatica(conc0, m0)
        pico = float(aif0.max())
        chegada = int(np.nonzero(aif0 > 0.05 * pico)[0][0]) if pico > 0 else chegada_media
    except (PerfusaoErro, IndexError):
        chegada = chegada_media
    chegada = max(2, min(chegada, chegada_media))
    base = (1 if chegada > 3 else 0, chegada)
    mascara = mascara_encefalo(bruto, tipo, base)
    conc_bruta = concentracao(bruto, tipo, te_ms, base)
    conc_bruta[:, ~mascara] = 0
    if aif is None:
        aif_c, voxels = aif_automatica(conc_bruta, mascara)
    else:
        aif_c, voxels = np.asarray(aif, float), []
    vof = vof_automatica(conc_bruta, mascara, aif_c)
    del conc_bruta
    conc = concentracao(_box2(bruto) if suavizar else bruto, tipo, te_ms, base)
    conc[:, ~mascara] = 0
    # escala da AIF pela VOF (efeito de volume parcial na artéria pequena): área da AIF = área da VOF
    aif_usada = aif_c.copy()
    if vof is not None and _trap(aif_c, tempos) > 0 and _trap(vof, tempos) > _trap(aif_c, tempos):
        aif_usada = aif_c * (_trap(vof, tempos) / _trap(aif_c, tempos))
    Z, Y, X = sinal.shape[1:]
    mapas = {k: np.full((Z, Y, X), np.nan, np.float32) for k, _n, _u in MAPAS}
    area_aif = float(_trap(aif_usada, tempos))
    if area_aif <= 0:
        raise PerfusaoErro("a curva arterial não tem área")
    fator = 100.0 * KH / RHO
    for z in range(Z):
        m = mascara[z].reshape(-1)
        if not m.any():
            continue
        c = conc[:, z].reshape(T, -1)[:, m]
        R = deconvolver(c, aif_usada, dt, limiar_svd)
        rmax = R.max(0)
        tmax = R.argmax(0)
        tmax = np.where(tmax >= T, tmax - 2 * T, tmax) * dt        # circular: atraso negativo volta
        cbv = _trap(c, tempos, axis=0) / area_aif
        with np.errstate(divide="ignore", invalid="ignore"):
            mtt = np.where(rmax > 0, cbv / rmax, np.nan)
        ttp = tempos[c.argmax(0)] - tempos[0]
        for chave, v in (("cbf", rmax * fator * 60.0), ("cbv", cbv * fator), ("mtt", mtt),
                         ("tmax", np.maximum(tmax, 0.0)), ("ttp", ttp)):
            a = mapas[chave][z].reshape(-1)
            a[m] = v
            mapas[chave][z] = a.reshape(Y, X)
        if progresso is not None and progresso(z + 1, Z) is False:
            raise InterruptedError("cancelado")
    # MTT absurdo (ruído em voxel sem fluxo) fica de fora
    mapas["mtt"][(mapas["mtt"] < 0) | (mapas["mtt"] > 30)] = np.nan
    mapas["cbf"][mapas["cbf"] < 0] = 0
    mapas["cbv"][mapas["cbv"] < 0] = 0
    return Resultado(mapas, aif_c, vof, tempos - tempos[0], chegada, base, voxels, relativo=(tipo == "MR"),
                     tipo=tipo, reducao=reducao)


def janela_do_mapa(a: np.ndarray) -> tuple[float, float]:
    v = a[np.isfinite(a)]
    if not v.size:
        return 1.0, 0.5
    lo, hi = float(np.percentile(v, 2)), float(np.percentile(v, 98))
    if hi <= lo:
        hi = lo + 1.0
    return hi - lo, (hi + lo) / 2


def resumo(res: Resultado) -> dict[str, float]:
    out = {}
    for k, _n, _u in MAPAS:
        v = res.mapas[k][np.isfinite(res.mapas[k])]
        out[k] = float(np.median(v)) if v.size else float("nan")
    return out
