"""Fluxo por contraste de fase (RM PC) — velocidade, vazão, volume por batimento (0.100.183).

Pedido dele (10/12/2026), depois de ver o Inobitec ("Evaluation of Blood Flow Parameters").

A imagem de fase codifica a velocidade através do plano: o valor do pixel vai de −VENC a +VENC.
- Philips grava a velocidade já em cm/s (RescaleSlope/Intercept); os outros, o valor bruto: 0…2^bits−1 com o
  centro em zero (Siemens: 0–4095; GE: −VENC…+VENC em mm/s ou bruto, conforme a versão).
- VENC: dos campos padronizados (Velocity Encoding Maximum Value) ou dos privados conhecidos; ele confirma.

Com uma ROI no vaso (fixa em todas as fases do ciclo):
- velocidade média e de pico (cm/s) em cada fase;
- vazão Q = velocidade média × área (cm/s × cm² = mL/s);
- volume anterógrado, retrógrado e líquido por batimento (integral de Q no ciclo), fração regurgitante;
- débito (mL/min) quando a frequência cardíaca é conhecida (do RR: o intervalo nominal ou o último TriggerTime).
Correção de fundo opcional: subtrair a velocidade média de uma ROI em tecido parado (erro de fase de fundo).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

PRIVADOS_VENC = (((0x0019, 0x10CC), 0.1),     # GE: VENC em mm/s
                 ((0x2001, 0x101A), 1.0),     # Philips: PC Velocity (cm/s), às vezes 3 valores
                 ((0x0051, 0x1014), None))    # Siemens: texto "v150in"


class FluxoErro(ValueError):
    pass


def venc_do_cabecalho(ds) -> float | None:
    """VENC em cm/s, ou None se o arquivo não disser."""
    for kw in ("VelocityEncodingMaximumValue",):
        v = ds.get(kw)
        if v not in (None, ""):
            try:
                return abs(float(v))
            except (TypeError, ValueError):
                pass
    for tag, fator in PRIVADOS_VENC:
        el = ds.get(tag)
        if el is None:
            continue
        v = el.value
        try:
            if fator is None:                      # Siemens "v150in" / "v150through"
                import re
                m = re.search(r"v(\d+(?:\.\d+)?)", str(v))
                if m:
                    return float(m.group(1))
                continue
            if isinstance(v, (list, tuple)) or hasattr(v, "__len__") and not isinstance(v, (str, bytes)):
                vals = [abs(float(x)) for x in v if float(x) != 0]
                if vals:
                    return max(vals) * fator
                continue
            if isinstance(v, bytes):
                v = np.frombuffer(v[:8], "<f8")[0] if len(v) >= 8 else 0
            f = abs(float(v)) * fator
            if f > 0:
                return f
        except (TypeError, ValueError):
            continue
    return None


def para_velocidade(px: np.ndarray, venc: float, ja_em_velocidade: bool = False, bits: int = 12,
                    com_sinal: bool = False) -> np.ndarray:
    """Pixels de fase → cm/s. `ja_em_velocidade`: o fabricante já gravou a velocidade (Philips)."""
    a = np.asarray(px, np.float64)
    if ja_em_velocidade:
        return a
    if com_sinal:
        meio, faixa = 0.0, float(2 ** (bits - 1))
    else:
        faixa = float(2 ** bits) / 2
        meio = faixa
    return (a - meio) / faixa * float(venc)


def faixa_do_pixel(ds) -> tuple[float, float]:
    """(menor, maior) valor possível depois do Rescale — o −VENC e o +VENC na imagem de fase."""
    bits = int(ds.get("BitsStored", 12) or 12)
    sinal = int(ds.get("PixelRepresentation", 0) or 0) == 1
    lo_raw, hi_raw = (-(2 ** (bits - 1)), 2 ** (bits - 1) - 1) if sinal else (0, 2 ** bits - 1)
    from ipe.imaging.series import rescale_do_quadro
    s, b = rescale_do_quadro(ds, 0)                      # 0.100.198: também no Enhanced MR (grupos funcionais)
    a, c = lo_raw * s + b, hi_raw * s + b
    return (min(a, c), max(a, c))


def ja_em_velocidade(ds) -> bool:
    """Philips grava a velocidade em cm/s (o Rescale já dá cm/s); idem quando a unidade diz."""
    fab = str(ds.get("Manufacturer", "") or "").upper()
    uni = str(ds.get("RescaleType", "") or ds.get("Units", "") or "").upper()
    return "PHILIPS" in fab or "CM/S" in uni or "CMS" in uni


def velocidade_da_imagem(px: np.ndarray, venc: float, faixa: tuple[float, float], direto: bool) -> np.ndarray:
    """Pixels (já com Rescale) → cm/s."""
    a = np.asarray(px, np.float64)
    if direto:
        return a
    lo, hi = faixa
    centro, meia = (lo + hi) / 2, max((hi - lo) / 2, 1e-6)
    return (a - centro) / meia * float(venc)


@dataclass
class Resultado:
    tempos_ms: np.ndarray
    v_media: np.ndarray          # cm/s
    v_pico: np.ndarray           # cm/s (o maior |v| com sinal)
    vazao: np.ndarray            # mL/s
    area_cm2: float
    rr_ms: float
    anterogrado_ml: float
    retrogrado_ml: float
    liquido_ml: float
    fracao_regurgitante: float
    debito_l_min: float | None
    fundo_cm_s: float = 0.0
    avisos: list = field(default_factory=list)


def analisar(velocidades: list[np.ndarray], mascara: np.ndarray, pixel_mm: tuple[float, float],
             tempos_ms: list[float], rr_ms: float | None = None, fundo: np.ndarray | None = None,
             venc: float | None = None) -> Resultado:
    """`velocidades`: uma imagem (cm/s) por fase do ciclo. `mascara`: a ROI do vaso (mesmo tamanho)."""
    if len(velocidades) < 2:
        raise FluxoErro("são precisas pelo menos duas fases do ciclo")
    m = np.asarray(mascara, bool)
    if not m.any():
        raise FluxoErro("a ROI está vazia")
    area_cm2 = float(m.sum()) * pixel_mm[0] * pixel_mm[1] / 100.0
    t = np.asarray(tempos_ms, float)
    ordem = np.argsort(t)
    t = t[ordem]
    vs = [np.asarray(velocidades[i], float) for i in ordem]
    off = 0.0
    if fundo is not None and np.asarray(fundo, bool).any():
        off = float(np.mean([v[np.asarray(fundo, bool)].mean() for v in vs]))
    vm = np.array([v[m].mean() - off for v in vs])
    vp = np.array([(lambda x: x[np.argmax(np.abs(x))])(v[m] - off) for v in vs])
    q = vm * area_cm2                                   # mL/s
    if rr_ms is None or rr_ms <= t[-1]:
        passo = float(np.median(np.diff(t))) if len(t) > 1 else 0.0
        rr_ms = float(t[-1] + passo)
    # integral no ciclo (amostras na fase; trapézio fechando o ciclo no começo)
    tt = np.append(t, t[0] + rr_ms) / 1000.0
    qq = np.append(q, q[0])
    pos = np.clip(qq, 0, None)
    neg = np.clip(qq, None, 0)
    trap = getattr(np, "trapezoid", None) or np.trapz
    ant = float(trap(pos, tt))
    ret = float(-trap(neg, tt))
    if ret > ant:                                       # o vaso está ao contrário do sentido de codificação
        ant, ret = ret, ant
        vm, vp, q = -vm, -vp, -q
    liq = ant - ret
    fr = ret / ant if ant > 0 else 0.0
    debito = liq * 60000.0 / rr_ms / 1000.0 if rr_ms > 0 else None
    avisos = []
    if venc and np.nanmax(np.abs(vp)) > 0.95 * venc:
        avisos.append("velocidade perto do VENC: pode haver aliasing (dobra de fase)")
    return Resultado(t, vm, vp, q, area_cm2, rr_ms, ant, ret, liq, fr, debito, off, avisos)


def separar_magnitude_fase(cabecalhos: list) -> tuple[list[int], list[int]]:
    """Índices das imagens de magnitude e de fase pelo ImageType (P/PHASE/VELOCITY × M/MAG)."""
    mag, fase = [], []
    for i, ds in enumerate(cabecalhos):
        tipos = [str(x).upper() for x in (ds.get("ImageType", []) or [])]
        texto = " ".join(tipos) + " " + str(ds.get("ComplexImageComponent", "") or "").upper()
        if any(x in ("P", "PHASE", "VELOCITY", "PHASE MAP", "VEL") for x in tipos) or "PHASE" in texto:
            fase.append(i)
        else:
            mag.append(i)
    return mag, fase
