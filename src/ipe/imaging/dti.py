"""Tensor de difusão (DTI): FA, MD, FA colorido e tratografia determinística (0.100.183).

Pedido dele (10/12/2026), depois de ver o Inobitec ("Diffusion Tensor Imaging Analysis Mode").

1. **Direções**: o gradiente de cada imagem vem do campo padronizado (Diffusion Gradient Orientation, dentro ou
   fora da sequência) ou dos privados de cada fabricante (Siemens 0019,100E; GE 0019,10BB–BD; Philips 2005,10B0–B2).
   As direções do padrão e da Siemens estão no sistema do paciente (LPS) e passam para o da imagem; a da GE já é
   da imagem. Inverter x/y/z é uma opção (como nos programas de tratografia).
2. **Tensor**: mínimos quadrados de ln S = ln S0 − b·gᵀDg (6 incógnitas + S0), voxel a voxel; autovalores e
   autovetores por voxel.
3. **Mapas**: FA, MD (mm²/s ×10⁻³), AD, RD e o FA colorido (vermelho direita-esquerda, verde ântero-posterior,
   azul crânio-caudal; brilho = FA).
4. **Tratografia**: linhas de corrente determinísticas (Euler com passo de 0,5 voxel, interpolação do autovetor
   principal com o sinal acertado), paradas por FA < limiar, curva > ângulo máximo ou saída do cérebro. Sementes:
   uma ROI desenhada (todos os voxels dela) ou o cérebro inteiro (um a cada n voxels com FA alto).
Pesquisa e ensino: a tratografia determinística tem falsos positivos e negativos conhecidos (cruzamentos).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

SERIE_DTI = 946


class DtiErro(ValueError):
    pass


def _tres(v) -> np.ndarray | None:
    try:
        a = np.asarray([float(x) for x in v], float)
    except (TypeError, ValueError):
        return None
    return a if a.shape == (3,) else None


def gradiente(ds) -> tuple[np.ndarray | None, str]:
    """(direção unitária, sistema: "paciente" ou "imagem"); (None, "") se o arquivo não diz."""
    for seq_kw in ("DiffusionGradientDirectionSequence",):
        seq = ds.get(seq_kw)
        if seq:
            g = _tres(seq[0].get("DiffusionGradientOrientation", []) or [])
            if g is not None:
                return g, "paciente"
    mf = ds.get("MRDiffusionSequence")
    if mf:
        sub = mf[0].get("DiffusionGradientDirectionSequence")
        if sub:
            g = _tres(sub[0].get("DiffusionGradientOrientation", []) or [])
            if g is not None:
                return g, "paciente"
    g = _tres(ds.get("DiffusionGradientOrientation", []) or [])
    if g is not None:
        return g, "paciente"
    el = ds.get((0x0019, 0x100E))
    if el is not None:
        v = el.value
        if isinstance(v, bytes) and len(v) >= 24:
            v = np.frombuffer(v[:24], "<f8")
        g = _tres(v)
        if g is not None:
            return g, "paciente"
    if all(ds.get((0x0019, t)) is not None for t in (0x10BB, 0x10BC, 0x10BD)):
        g = _tres([ds[(0x0019, t)].value for t in (0x10BB, 0x10BC, 0x10BD)])
        if g is not None:
            return g, "imagem"
    if all(ds.get((0x2005, t)) is not None for t in (0x10B0, 0x10B1, 0x10B2)):
        g = _tres([ds[(0x2005, t)].value for t in (0x10B0, 0x10B1, 0x10B2)])
        if g is not None:
            return g, "paciente"
    return None, ""


def para_imagem(g: np.ndarray, orientacao) -> np.ndarray:
    """Direção do sistema do paciente para o da imagem (i: colunas, j: linhas, k: normal)."""
    o = np.asarray(orientacao, float)
    r, c = o[:3], o[3:]
    n = np.cross(r, c)
    return np.array([g @ r, g @ c, g @ n])


@dataclass
class Aquisicao:
    sinal: np.ndarray                 # (N, Z, Y, X)
    bs: np.ndarray                    # (N,)
    gs: np.ndarray                    # (N, 3) no sistema da imagem (unitário; b0 = 0)
    pixel_mm: tuple[float, float, float]     # (dx colunas, dy linhas, dz cortes)
    origem: np.ndarray = field(default_factory=lambda: np.zeros(3))
    orientacao: np.ndarray = field(default_factory=lambda: np.array([1.0, 0, 0, 0, 1.0, 0]))
    passo: np.ndarray = field(default_factory=lambda: np.array([0, 0, 1.0]))
    fontes: list = field(default_factory=list)          # um arquivo por corte (a 1ª aquisição), para as saídas


@dataclass
class Tensor:
    fa: np.ndarray            # (Z, Y, X)
    md: np.ndarray
    ad: np.ndarray
    rd: np.ndarray
    v1: np.ndarray            # (Z, Y, X, 3) autovetor principal (sistema da imagem, em mm: já escalado)
    mascara: np.ndarray
    s0: np.ndarray


def ajustar(aq: Aquisicao, limiar_s0: float = 0.1, progresso=None) -> Tensor:
    N = len(aq.bs)
    dif = aq.bs > 50
    if dif.sum() < 6:
        raise DtiErro("o DTI precisa de pelo menos 6 direções com b > 0")
    if (~dif).sum() < 1:
        raise DtiErro("falta a imagem b0")
    g, b = aq.gs, aq.bs
    B = np.column_stack([np.ones(N), -b * g[:, 0] ** 2, -b * g[:, 1] ** 2, -b * g[:, 2] ** 2,
                         -2 * b * g[:, 0] * g[:, 1], -2 * b * g[:, 0] * g[:, 2], -2 * b * g[:, 1] * g[:, 2]])
    Bp = np.linalg.pinv(B)
    _N, Z, Y, X = aq.sinal.shape
    fa = np.zeros((Z, Y, X), np.float32)
    md = np.zeros_like(fa)
    ad = np.zeros_like(fa)
    rd = np.zeros_like(fa)
    v1 = np.zeros((Z, Y, X, 3), np.float32)
    s0m = aq.sinal[~dif].mean(0)
    mascara = s0m > limiar_s0 * float(np.percentile(s0m, 99))
    # anisotropia em mm: o voxel pode não ser cúbico; o tensor é estimado na direção física (g unitário em mm)
    for z in range(Z):
        m = mascara[z].reshape(-1)
        if not m.any():
            continue
        S = aq.sinal[:, z].reshape(N, -1)[:, m]
        L = np.log(np.clip(S, 1e-3, None))
        coef = Bp @ L                                     # (7, n)
        D = np.empty((coef.shape[1], 3, 3))
        D[:, 0, 0], D[:, 1, 1], D[:, 2, 2] = coef[1], coef[2], coef[3]
        D[:, 0, 1] = D[:, 1, 0] = coef[4]
        D[:, 0, 2] = D[:, 2, 0] = coef[5]
        D[:, 1, 2] = D[:, 2, 1] = coef[6]
        w, V = np.linalg.eigh(D)                          # crescente
        w = np.clip(w, 0, None)
        l1, l2, l3 = w[:, 2], w[:, 1], w[:, 0]
        mdv = (l1 + l2 + l3) / 3
        num = np.sqrt(((l1 - mdv) ** 2 + (l2 - mdv) ** 2 + (l3 - mdv) ** 2) * 1.5)
        den = np.sqrt(l1 ** 2 + l2 ** 2 + l3 ** 2)
        fav = np.where(den > 0, num / np.maximum(den, 1e-12), 0)
        for arr, val in ((fa, fav), (md, mdv * 1000), (ad, l1 * 1000), (rd, (l2 + l3) / 2 * 1000)):
            a = arr[z].reshape(-1)
            a[m] = val
            arr[z] = a.reshape(Y, X)
        vz = v1[z].reshape(-1, 3)
        vz[m] = V[:, :, 2]
        v1[z] = vz.reshape(Y, X, 3)
        if progresso is not None and progresso(z + 1, Z) is False:
            raise InterruptedError("cancelado")
    fa = np.clip(fa, 0, 1)
    return Tensor(fa, md, ad, rd, v1, mascara, s0m)


def fa_colorido(t: Tensor, orientacao) -> np.ndarray:
    """(Z, Y, X, 3) uint8: vermelho D-E, verde A-P, azul S-I (do paciente), brilho = FA."""
    o = np.asarray(orientacao, float)
    r, c = o[:3], o[3:]
    n = np.cross(r, c)
    M = np.column_stack([r, c, n])                        # imagem → paciente
    vp = t.v1 @ M.T
    rgb = np.abs(vp) * t.fa[..., None]
    return np.clip(rgb * 255 * 1.4, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------------------------- tratografia
def _amostrar_vetor(v1: np.ndarray, p: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Autovetor no ponto (vizinho mais próximo), com o sinal virado para seguir `ref`."""
    Z, Y, X, _ = v1.shape
    k, j, i = np.clip(np.round(p[:, 2]).astype(int), 0, Z - 1), np.clip(np.round(p[:, 1]).astype(int), 0, Y - 1), \
        np.clip(np.round(p[:, 0]).astype(int), 0, X - 1)
    v = v1[k, j, i]
    s = np.sign(np.sum(v * ref, 1))
    s[s == 0] = 1
    return v * s[:, None]


def _fa_em(fa: np.ndarray, p: np.ndarray) -> np.ndarray:
    Z, Y, X = fa.shape
    k, j, i = np.round(p[:, 2]).astype(int), np.round(p[:, 1]).astype(int), np.round(p[:, 0]).astype(int)
    dentro = (k >= 0) & (k < Z) & (j >= 0) & (j < Y) & (i >= 0) & (i < X)
    out = np.zeros(len(p))
    out[dentro] = fa[k[dentro], j[dentro], i[dentro]]
    return out


def tratografia(t: Tensor, sementes: np.ndarray, pixel_mm: tuple[float, float, float], fa_min: float = 0.2,
                angulo_max: float = 45.0, passo_mm: float = 0.5, comp_min_mm: float = 20.0,
                passos_max: int = 2000) -> list[np.ndarray]:
    """Linhas de corrente a partir das sementes (N, 3) em voxels (i, j, k). Devolve as linhas em voxels."""
    esc = np.array(pixel_mm, float)                      # mm por voxel em (i, j, k)
    cos_max = np.cos(np.radians(angulo_max))
    sem = np.asarray(sementes, float)
    if not len(sem):
        return []
    v0 = _amostrar_vetor(t.v1, sem, np.ones((len(sem), 3)))
    metades = []
    for sentido in (1.0, -1.0):
        p = sem.copy()
        d = v0 * sentido                                  # direção em mm (o vetor é do sistema físico da imagem)
        vivo = _fa_em(t.fa, p) >= fa_min
        trajetos = [[q.copy()] for q in p]
        for _ in range(passos_max):
            if not vivo.any():
                break
            idx = np.nonzero(vivo)[0]
            nd = _amostrar_vetor(t.v1, p[idx], d[idx])
            cosang = np.sum(nd * d[idx], 1) / (np.linalg.norm(nd, axis=1) * np.linalg.norm(d[idx], axis=1) + 1e-9)
            novo = p[idx] + nd / esc * passo_mm             # mm → voxels
            ok = (cosang >= cos_max) & (_fa_em(t.fa, novo) >= fa_min)
            para = idx[~ok]
            vivo[para] = False
            seguem = idx[ok]
            p[seguem] = novo[ok]
            d[seguem] = nd[ok]
            for a in seguem:
                trajetos[a].append(p[a].copy())
        metades.append(trajetos)
    linhas = []
    for a in range(len(sem)):
        ida, volta = metades[0][a], metades[1][a]
        pts = np.array(volta[::-1] + ida[1:])
        if len(pts) < 2:
            continue
        comp = float(np.sum(np.linalg.norm(np.diff(pts, axis=0) * esc, axis=1)))
        if comp >= comp_min_mm:
            linhas.append(pts.astype(np.float32))
    return linhas


def sementes_do_cerebro(t: Tensor, cada: int = 3, fa_min: float = 0.3) -> np.ndarray:
    k, j, i = np.nonzero(t.fa >= fa_min)
    sel = (k % cada == 0) & (j % cada == 0) & (i % cada == 0)
    return np.column_stack([i[sel], j[sel], k[sel]]).astype(float)


def sementes_da_mascara(m: np.ndarray, z: int, por_voxel: int = 1) -> np.ndarray:
    """Sementes num corte z a partir da máscara 2D (Y, X)."""
    j, i = np.nonzero(m)
    s = np.column_stack([i, j, np.full(len(i), z)]).astype(float)
    if por_voxel > 1:
        rng = np.random.default_rng(0)
        s = np.repeat(s, por_voxel, 0) + rng.uniform(-0.4, 0.4, (len(s) * por_voxel, 3)) * [1, 1, 0]
    return s


def cor_da_linha(pts: np.ndarray, orientacao) -> tuple[int, int, int]:
    o = np.asarray(orientacao, float)
    M = np.column_stack([o[:3], o[3:], np.cross(o[:3], o[3:])])
    d = pts[-1] - pts[0]
    d = M @ d
    d = np.abs(d) / (np.linalg.norm(d) + 1e-9)
    return tuple(int(40 + 215 * x) for x in d)


def salvar_trk(caminho, linhas: list[np.ndarray], forma: tuple[int, int, int], pixel_mm) -> None:
    """TrackVis (.trk) — abre no TrackVis, DSI Studio, MRtrix (tckconvert), 3D Slicer."""
    import struct
    Z, Y, X = forma
    cab = bytearray(1000)
    cab[0:6] = b"TRACK\0"
    struct.pack_into("<3h", cab, 6, X, Y, Z)
    struct.pack_into("<3f", cab, 12, *[float(v) for v in pixel_mm])
    struct.pack_into("<3f", cab, 24, 0.0, 0.0, 0.0)
    struct.pack_into("<h", cab, 36, 0)
    struct.pack_into("<h", cab, 238, 0)
    cab[948:952] = b"LPS\0"
    cab[956:960] = b"LPS\0"
    struct.pack_into("<i", cab, 988, len(linhas))
    struct.pack_into("<i", cab, 992, 2)
    struct.pack_into("<i", cab, 996, 1000)
    esc = np.array(pixel_mm, np.float32)
    with open(caminho, "wb") as f:
        f.write(bytes(cab))
        for pts in linhas:
            mm = (pts + 0.5) * esc
            f.write(struct.pack("<i", len(mm)))
            f.write(mm.astype("<f4").tobytes())


def montar_da_serie(repo, series_uid: str, ler_pixels, inverter=(False, False, False), progresso=None) -> Aquisicao:
    """Lê a série de difusão: agrupa por corte e por (b, direção). `ler_pixels(caminho, quadro)` devolve o 2D."""
    import pydicom
    from ipe.imaging.difusao import valor_b
    insts = sorted(repo.instances_for_series(series_uid), key=lambda i: (i.get("instance_number") or 0))
    itens = []
    ori0 = None
    for n, it in enumerate(insts):
        try:
            ds = pydicom.dcmread(it["path"], stop_before_pixels=True, force=True)
        except Exception:  # noqa: BLE001
            continue
        ori = ds.get("ImageOrientationPatient")
        pos = ds.get("ImagePositionPatient")
        if ori is None or pos is None:
            continue
        if ori0 is None:
            ori0 = np.asarray([float(x) for x in ori], float)
        b = valor_b(ds)
        g, sist = gradiente(ds)
        if b is None:
            continue
        if g is None or np.linalg.norm(g) < 1e-6 or b <= 50:
            gi = np.zeros(3)
            if b > 50:
                continue                                  # b alto sem direção (o traço/média): fica fora
        else:
            g = g / np.linalg.norm(g)
            gi = para_imagem(g, ori0) if sist == "paciente" else g
        gi = gi * np.where(inverter, -1, 1)
        itens.append((tuple(round(float(x), 1) for x in pos), float(b), gi, it["path"]))
        if progresso is not None and n % 50 == 0 and progresso(n, len(insts)) is False:
            raise InterruptedError("cancelado")
    if not itens:
        raise DtiErro("a série não tem b e direção dos gradientes")
    normal = np.cross(ori0[:3], ori0[3:])
    posicoes = sorted({p for p, _b, _g, _c in itens}, key=lambda p: float(np.dot(p, normal)))
    por_pos = {p: [] for p in posicoes}
    for p, b, g, c in itens:
        por_pos[p].append((b, g, c))
    # as aquisições na ordem do primeiro corte; cada corte precisa ter todas
    chave = lambda b, g: (round(b), tuple(np.round(g, 2)))  # noqa: E731
    ref = [chave(b, g) for b, g, _c in por_pos[posicoes[0]]]
    ref_unicas = list(dict.fromkeys(ref))
    if len(ref_unicas) < 7:
        raise DtiErro(f"só {len(ref_unicas)} aquisições por corte (b0 + 6 direções, no mínimo)")
    primeiro = ler_pixels(por_pos[posicoes[0]][0][2])
    h, w = primeiro.shape
    sinal = np.zeros((len(ref_unicas), len(posicoes), h, w), np.float32)
    fontes = []
    for z, p in enumerate(posicoes):
        mapa = {}
        for b, g, c in por_pos[p]:
            mapa.setdefault(chave(b, g), c)
        fontes.append(mapa[ref_unicas[0]] if ref_unicas[0] in mapa else por_pos[p][0][2])
        for a, k in enumerate(ref_unicas):
            if k not in mapa:
                raise DtiErro("os cortes não têm as mesmas direções")
            sinal[a, z] = ler_pixels(mapa[k])
    bs = np.array([k[0] for k in ref_unicas], float)
    gs = np.array([k[1] for k in ref_unicas], float)
    nrm = np.linalg.norm(gs, axis=1)
    gs = np.where(nrm[:, None] > 0, gs / np.maximum(nrm[:, None], 1e-9), 0)
    ds0 = pydicom.dcmread(por_pos[posicoes[0]][0][2], stop_before_pixels=True, force=True)
    px = [float(x) for x in ds0.get("PixelSpacing", [1, 1])]
    p0 = np.asarray(posicoes[0], float)
    passo = (np.asarray(posicoes[-1], float) - p0) / max(len(posicoes) - 1, 1)
    dz = float(np.linalg.norm(passo)) or float(ds0.get("SliceThickness", 1) or 1)
    return Aquisicao(sinal, bs, gs, (px[1], px[0], dz), p0, ori0, passo, fontes)
