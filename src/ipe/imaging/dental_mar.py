"""Odontologia, etapa 4 do pacote (0.100.175): redução de artefato metálico (MAR) no volume já reconstruído.
Cálculo puro, sem Qt nem SciPy.

A CBCT chega reconstruída, sem as projeções do aparelho. O Ipê **reprojeta** cada corte axial com metal (feixe
paralelo) e faz o MAR normalizado (NMAR, Meyer et al., Med Phys 2010): uma imagem "prévia" (ar, tecido mole com
um valor só e osso como está, o metal trocado por tecido) é projetada; o sinograma é dividido por ela,
interpolado linearmente no traço do metal e multiplicado de volta. Corrige-se a imagem pela diferença:

    corrigida = original − FBP(S − S_corrigido)

Num fantoma, o NMAR tirou mais das listras que a interpolação simples (LI-MAR), que criava listras novas.

A subtração só mexe no que vem do traço do metal (o resto da imagem fica com a resolução original); o metal
volta por cima no fim. É bem menos que o MAR do aparelho (que tem as projeções de verdade): tira parte das
listras escuras e claras entre implantes, coroas e restaurações. A série corrigida é **nova** ("MAR do Ipê");
a original nunca é trocada.
"""
from __future__ import annotations

import numpy as np

N_ANGULOS = 180


def limiar_do_metal(data: np.ndarray) -> float | None:
    """O cinza acima do qual é metal; None se o exame não tem metal claro.

    Metal é o que passa bem do osso cortical: acima de 1,5× o percentil 99,5 (o osso e o esmalte mais densos),
    contado em relação ao ar."""
    amostra = np.asarray(data[::2, ::2, ::2], np.float32)
    ar = float(np.percentile(amostra, 1))
    p995 = float(np.percentile(amostra, 99.5))
    t = ar + 1.5 * (p995 - ar)
    n = int((amostra > t).sum())
    if n < 20:
        return None
    return t


def _geometria(forma, n_ang=N_ANGULOS):
    ny, nx = forma
    yy, xx = np.mgrid[0:ny, 0:nx].astype(np.float32)
    xx -= (nx - 1) / 2
    yy -= (ny - 1) / 2
    ang = np.linspace(0, np.pi, n_ang, endpoint=False)
    n_det = int(np.ceil(np.hypot(nx, ny))) + 2
    return xx.ravel(), yy.ravel(), ang, n_det


def projetar(img: np.ndarray, geo) -> np.ndarray:
    """Sinograma (ângulos × detectores), feixe paralelo, com divisão linear entre os dois detectores vizinhos."""
    xx, yy, ang, n_det = geo
    v = np.asarray(img, np.float32).ravel()
    sino = np.zeros((len(ang), n_det), np.float32)
    c = (n_det - 1) / 2
    nz = v != 0
    xv, yv, vv = xx[nz], yy[nz], v[nz]
    for a, th in enumerate(ang):
        t = xv * np.cos(th) + yv * np.sin(th) + c
        i0 = np.floor(t).astype(np.int64)
        w = (t - i0).astype(np.float32)
        sino[a] += np.bincount(i0, weights=vv * (1 - w), minlength=n_det)[:n_det]
        sino[a] += np.bincount(np.minimum(i0 + 1, n_det - 1), weights=vv * w, minlength=n_det)[:n_det]
    return sino


def _rampa(n_det: int) -> np.ndarray:
    n = 1 << int(np.ceil(np.log2(2 * n_det)))
    f = np.fft.rfftfreq(n)
    filtro = np.abs(f) * (0.54 + 0.46 * np.cos(np.pi * f / f.max()))     # Ram-Lak com janela de Hamming
    return filtro, n


def retroprojetar_filtrado(sino: np.ndarray, geo, forma) -> np.ndarray:
    """FBP (feixe paralelo) do sinograma, na grade do corte."""
    xx, yy, ang, n_det = geo
    filtro, n = _rampa(n_det)
    F = np.fft.rfft(sino, n=n, axis=1) * filtro[None, :]
    filt = np.fft.irfft(F, n=n, axis=1)[:, :n_det].astype(np.float32)
    c = (n_det - 1) / 2
    out = np.zeros(xx.shape, np.float32)
    det = np.arange(n_det, dtype=np.float32)
    for a, th in enumerate(ang):
        t = xx * np.cos(th) + yy * np.sin(th) + c
        out += np.interp(t, det, filt[a])
    return (out * (np.pi / len(ang))).reshape(forma)


def interpolar_traco(sino: np.ndarray, traco: np.ndarray) -> np.ndarray:
    """Em cada ângulo, troca o trecho marcado pela reta entre as bordas (LI-MAR)."""
    out = sino.copy()
    idx = np.arange(sino.shape[1])
    for a in range(sino.shape[0]):
        m = traco[a]
        if not m.any() or m.all():
            continue
        out[a, m] = np.interp(idx[m], idx[~m], sino[a, ~m])
    return out


def _suavizar(img: np.ndarray, vezes: int = 3) -> np.ndarray:
    s = img
    for _ in range(vezes):
        s = (s + np.roll(s, 1, 0) + np.roll(s, -1, 0) + np.roll(s, 1, 1) + np.roll(s, -1, 1)) / 5
    return s


def _dilatar2d(m: np.ndarray, r: int) -> np.ndarray:
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dy * dy + dx * dx <= r * r:
                out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out


def mar_fatia(img: np.ndarray, t_metal: float, ar: float, t_ar: float, t_osso: float, geo=None,
              dilatar_px: int = 1) -> np.ndarray:
    """Um corte axial corrigido pelo NMAR (mesma forma e unidade da entrada)."""
    img = np.asarray(img, np.float32)
    metal = img > t_metal
    if not metal.any():
        return img
    geo = geo or _geometria(img.shape)
    m = _dilatar2d(metal, dilatar_px) if dilatar_px else metal
    base = np.clip(img - ar, 0, None)
    # a imagem prévia: ar → 0, tecido mole → um valor só, osso como está, metal → tecido
    mole = (img > t_ar) & (img < t_osso) & ~m
    tecido = float(np.median(base[mole])) if mole.any() else float(np.median(base[base > 0])) if (base > 0).any() else 1.0
    sm = _suavizar(base)
    prior = np.where(sm < (t_ar - ar), 0.0, np.where(sm < (t_osso - ar), tecido, sm)).astype(np.float32)
    prior[m] = tecido
    S = projetar(base, geo)
    Sp = projetar(prior, geo) + 1.0
    traco = projetar(m.astype(np.float32), geo) > 0.05
    S_corr = interpolar_traco(S / Sp, traco) * Sp
    corr = img - retroprojetar_filtrado(S - S_corr, geo, img.shape)
    corr[metal] = img[metal]
    return corr


def mar_volume(data: np.ndarray, t_metal: float | None = None, progresso=None) -> dict:
    """{"data" corrigida (float32), "cortes": quantos tinham metal, "limiar"}. `progresso(feitos, total)` devolve
    False para parar."""
    from ipe.imaging.dental_regioes import limiares_globais
    data = np.asarray(data)
    if t_metal is None:
        t_metal = limiar_do_metal(data)
    if t_metal is None:
        raise ValueError("Não achei metal neste exame (nada passa bem do osso mais denso).")
    ar = float(np.percentile(data[::2, ::2, ::2], 1))
    t_ar, t_osso = (float(v) for v in limiares_globais(data))
    com = [k for k in range(data.shape[0]) if (data[k] > t_metal).any()]
    if not com:
        raise ValueError("Não achei metal neste exame.")
    out = data.astype(np.float32, copy=True)
    geo = _geometria(data.shape[1:])
    for n, k in enumerate(com, 1):
        out[k] = mar_fatia(data[k], t_metal, ar, t_ar, t_osso, geo)
        if progresso is not None and progresso(n, len(com)) is False:
            raise InterruptedError("Redução de artefato interrompida.")
    return {"data": out, "cortes": len(com), "limiar": float(t_metal)}
