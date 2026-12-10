"""Emenda de imagens e de volumes (0.100.183).

Pedido dele (10/12/2026), depois de ver o Inobitec ("Image Stitching" e "Volume Stitching"):

**Volumes** — as estações de uma RM de coluna total (cervical, torácica, lombar) ou de uma TC em várias
aquisições viram uma série só. As estações têm posição no espaço (ImagePositionPatient), então não há nada a
adivinhar: o volume de saída tem a orientação e o pixel da primeira estação e cobre todas; cada voxel é a média
ponderada das estações que passam por ele, com peso que cai perto da borda de cada uma (emenda sem degrau). Na
RM, o ganho de cada estação é acertado pela região em comum (a bobina muda de uma estação para outra).

**Imagens** — as radiografias de coluna ou de membro inferior inteiros feitas em partes, sem posição no espaço.
A sobreposição é achada pela correlação das bordas (gradiente, que não depende da exposição), primeiro em
imagem reduzida e depois refinada; o resultado pode ser corrigido à mão (deslocamento em pixels por junção).
Junção com peso linear na sobreposição e ganho acertado pela região em comum.

Só numpy (sem scipy). A série nova é derivada, local, como as reconstruções.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ipe.imaging.volume import Volume

SERIE_EMENDA = 940


class EmendaErro(ValueError):
    pass


# ------------------------------------------------------------------------------------------ volumes
def _amostrar(data: np.ndarray, i: np.ndarray, j: np.ndarray, k: np.ndarray):
    """Trilinear em (k, j, i) com máscara do que cai dentro. Devolve (valores float32, dentro)."""
    nz, ny, nx = data.shape
    dentro = (i >= 0) & (i <= nx - 1) & (j >= 0) & (j <= ny - 1) & (k >= -0.5) & (k <= nz - 0.5)
    out = np.zeros(i.shape, np.float32)
    if not dentro.any():
        return out, dentro
    ii, jj = i[dentro], j[dentro]
    kk = np.clip(k[dentro], 0, nz - 1)
    i0 = np.clip(np.floor(ii).astype(np.int64), 0, max(nx - 2, 0))
    j0 = np.clip(np.floor(jj).astype(np.int64), 0, max(ny - 2, 0))
    k0 = np.clip(np.floor(kk).astype(np.int64), 0, max(nz - 2, 0))
    fi, fj, fk = ii - i0, jj - j0, kk - k0
    i1 = np.minimum(i0 + 1, nx - 1)
    j1 = np.minimum(j0 + 1, ny - 1)
    k1 = np.minimum(k0 + 1, nz - 1)
    d = data

    def v(kz, jy, ix):
        return d[kz, jy, ix].astype(np.float32)
    c00 = v(k0, j0, i0) * (1 - fi) + v(k0, j0, i1) * fi
    c01 = v(k0, j1, i0) * (1 - fi) + v(k0, j1, i1) * fi
    c10 = v(k1, j0, i0) * (1 - fi) + v(k1, j0, i1) * fi
    c11 = v(k1, j1, i0) * (1 - fi) + v(k1, j1, i1) * fi
    c0 = c00 * (1 - fj) + c01 * fj
    c1 = c10 * (1 - fj) + c11 * fj
    out[dentro] = c0 * (1 - fk) + c1 * fk
    return out, dentro


def _peso_da_borda(i, j, k, shape, rampa: tuple[float, float, float]) -> np.ndarray:
    """Peso 0 na borda e 1 a `rampa` voxels dela (por eixo; o menor dos três)."""
    nz, ny, nx = shape
    w = np.ones(i.shape, np.float32)
    for x, n, r in ((i, nx, rampa[0]), (j, ny, rampa[1]), (k, nz, rampa[2])):
        if r <= 0:
            continue
        dist = np.minimum(x + 0.5, n - 0.5 - x)
        w = np.minimum(w, np.clip(dist / r, 0.0, 1.0).astype(np.float32))
    return np.maximum(w, 1e-3)


@dataclass
class Grade:
    origem: np.ndarray
    R: np.ndarray          # direção das colunas (i)
    C: np.ndarray          # direção das linhas (j)
    N: np.ndarray          # direção dos cortes (k)
    dx: float
    dy: float
    dz: float
    forma: tuple[int, int, int]           # (nz, ny, nx)

    def pontos_do_corte(self, k: int) -> np.ndarray:
        nz, ny, nx = self.forma
        jj, ii = np.mgrid[0:ny, 0:nx]
        base = self.origem + self.N * (k * self.dz)
        return (base[None, None, :] + ii[..., None] * (self.R * self.dx) + jj[..., None] * (self.C * self.dy))


def _cantos(v: Volume) -> np.ndarray:
    nz, ny, nx = v.shape
    return np.array([v.voxel_to_patient(i, j, k) for i in (0, nx - 1) for j in (0, ny - 1) for k in (0, nz - 1)])


def grade_comum(vols: list[Volume]) -> Grade:
    if len(vols) < 2:
        raise EmendaErro("escolha pelo menos duas séries")
    ref = vols[0]
    R = ref.row_dir / np.linalg.norm(ref.row_dir)
    C = ref.col_dir / np.linalg.norm(ref.col_dir)
    N = np.cross(R, C)
    if np.dot(N, ref.slice_vec) < 0:
        N = -N
    for v in vols[1:]:
        n2 = np.cross(v.row_dir, v.col_dir)
        if abs(abs(float(np.dot(n2 / np.linalg.norm(n2), N))) - 1) > 0.02:
            raise EmendaErro("as séries não estão no mesmo plano (ex.: uma sagital e outra axial)")
    cantos = np.vstack([_cantos(v) for v in vols]) - ref.origin
    proj = np.column_stack([cantos @ R, cantos @ C, cantos @ N])
    lo, hi = proj.min(0), proj.max(0)
    dx, dy, dz = float(ref.dx), float(ref.dy), float(ref.dz) or 1.0
    nx = int(np.floor((hi[0] - lo[0]) / dx + 1e-6)) + 1
    ny = int(np.floor((hi[1] - lo[1]) / dy + 1e-6)) + 1
    nz = int(np.floor((hi[2] - lo[2]) / dz + 1e-6)) + 1
    if nx * ny * nz > 600_000_000:
        raise EmendaErro("o volume emendado ficaria grande demais")
    origem = ref.origin + R * lo[0] + C * lo[1] + N * lo[2]
    return Grade(origem, R, C, N, dx, dy, dz, (nz, ny, nx))


def _indices(v: Volume, p: np.ndarray):
    inv = np.linalg.inv(v.matrix())
    q = (p.reshape(-1, 3) - v.origin) @ inv.T
    forma = p.shape[:-1]
    return q[:, 0].reshape(forma), q[:, 1].reshape(forma), q[:, 2].reshape(forma)


def ganhos(vols: list[Volume], grade: Grade, amostras: int = 9) -> list[float]:
    """Ganho de cada estação para casar com a anterior na região em comum (mediana do que tem sinal)."""
    g = [1.0] * len(vols)
    nz = grade.forma[0]
    ks = sorted(set(int(round(x)) for x in np.linspace(0, nz - 1, min(amostras, nz))))
    for a in range(1, len(vols)):
        va, vb = [], []
        for k in ks:
            p = grade.pontos_do_corte(k)
            x0, d0 = _amostrar(vols[a - 1].data, *_indices(vols[a - 1], p))
            x1, d1 = _amostrar(vols[a].data, *_indices(vols[a], p))
            m = d0 & d1
            if m.sum() > 50:
                va.append(x0[m])
                vb.append(x1[m])
        if not va:
            continue
        va, vb = np.concatenate(va), np.concatenate(vb)
        limiar = np.percentile(np.concatenate([va, vb]), 50)
        m = (va > limiar) & (vb > limiar)
        if m.sum() < 50:
            continue
        ma, mb = float(np.median(va[m])), float(np.median(vb[m]))
        if mb > 0 and ma > 0:
            g[a] = g[a - 1] * ma / mb
    return g


def emendar_volumes(vols: list[Volume], acertar_ganho: bool = True, rampa_mm: float = 20.0,
                    progresso=None) -> tuple[Volume, dict]:
    """O volume emendado na grade da primeira estação. Devolve (volume, info)."""
    # ordem ao longo do eixo em que as estações mais se afastam
    centros = np.array([v.voxel_to_patient(*(np.array(v.shape[::-1]) - 1) / 2) for v in vols])
    eixo = int(np.argmax(centros.max(0) - centros.min(0)))
    ordem = sorted(range(len(vols)), key=lambda a: centros[a, eixo])
    vols = [vols[a] for a in ordem]
    grade = grade_comum(vols)
    g = ganhos(vols, grade) if acertar_ganho else [1.0] * len(vols)
    if acertar_ganho:                                # ganho centrado na média: nenhuma estação domina
        m = float(np.exp(np.mean(np.log(np.maximum(g, 1e-6)))))
        g = [x / m for x in g]
    nz, ny, nx = grade.forma
    inteiro = all(np.issubdtype(v.data.dtype, np.integer) for v in vols)
    out = np.empty((nz, ny, nx), np.float32)
    rampas = [(rampa_mm / v.dx, rampa_mm / v.dy, rampa_mm / max(v.dz, 1e-3)) for v in vols]
    for k in range(nz):
        p = grade.pontos_do_corte(k)
        soma = np.zeros((ny, nx), np.float32)
        peso = np.zeros((ny, nx), np.float32)
        for v, ga, ra in zip(vols, g, rampas):
            i, j, kk = _indices(v, p)
            x, dentro = _amostrar(v.data, i, j, kk)
            w = _peso_da_borda(i, j, kk, v.shape, ra) * dentro
            soma += x * ga * w
            peso += w
        out[k] = np.where(peso > 0, soma / np.maximum(peso, 1e-6), 0)
        if progresso is not None and progresso(k + 1, nz) is False:
            raise InterruptedError("cancelado")
    if inteiro and out.min() >= -32768 and out.max() <= 32767:
        data = np.round(out).astype(np.int16)
    else:
        data = out
    ref = vols[0]
    vol = Volume(data=data, origin=grade.origem, row_dir=grade.R, col_dir=grade.C, slice_vec=grade.N * grade.dz,
                 dx=grade.dx, dy=grade.dy, window=ref.window, source_path=ref.source_path,
                 monochrome1=ref.monochrome1, origem_header=dict(ref.origem_header),
                 origem_sops=[s for v in vols for s in (v.origem_sops or [])])
    return vol, {"ordem": ordem, "ganhos": g, "forma": grade.forma}


# ------------------------------------------------------------------------------------------ imagens
def _reduzir(a: np.ndarray, f: int) -> np.ndarray:
    if f <= 1:
        return a.astype(np.float32)
    h, w = (a.shape[0] // f) * f, (a.shape[1] // f) * f
    return a[:h, :w].astype(np.float32).reshape(h // f, f, w // f, f).mean((1, 3))


def _bordas(a: np.ndarray) -> np.ndarray:
    a = a.astype(np.float32)
    gy = np.zeros_like(a)
    gx = np.zeros_like(a)
    gy[1:-1] = a[2:] - a[:-2]
    gx[:, 1:-1] = a[:, 2:] - a[:, :-2]
    g = np.hypot(gx, gy)
    s = np.percentile(g, 99) or 1.0
    return np.clip(g / s, 0, 1)


def _ncc(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean()
    b = b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else -1.0


def _melhor_desloc(a: np.ndarray, b: np.ndarray, faixa_dy: range, faixa_dx: range, min_sobre: int):
    """b abaixo de a: dy = linha de a onde começa b; dx = deslocamento horizontal de b. Devolve (dy, dx, ncc)."""
    ha, wa = a.shape
    hb, wb = b.shape
    melhor = (None, 0, -2.0)
    for dy in faixa_dy:
        sob = ha - dy
        if sob < min_sobre or sob > hb:
            continue
        for dx in faixa_dx:
            x0, x1 = max(0, dx), min(wa, wb + dx)
            if x1 - x0 < max(8, wa // 4):
                continue
            pa = a[dy:dy + sob, x0:x1]
            pb = b[0:sob, x0 - dx:x1 - dx]
            c = _ncc(pa, pb)
            if c > melhor[2]:
                melhor = (dy, dx, c)
    return melhor


def achar_juncao(a: np.ndarray, b: np.ndarray, sobre_min: float = 0.03, sobre_max: float = 0.5,
                 dx_max: float = 0.1) -> tuple[int, int, float]:
    """Onde a imagem b (de baixo) encaixa na a (de cima), mesmo pixel: (dy, dx, correlação)."""
    ea, eb = _bordas(a), _bordas(b)
    f = max(1, int(round(max(a.shape) / 400)))
    ra, rb = _reduzir(ea, f), _reduzir(eb, f)
    ha = ra.shape[0]
    mn = max(4, int(sobre_min * min(ra.shape[0], rb.shape[0])))
    mx = int(sobre_max * min(ra.shape[0], rb.shape[0]))
    dxm = max(1, int(dx_max * ra.shape[1]))
    dy, dx, c = _melhor_desloc(ra, rb, range(max(0, ha - mx), ha - mn + 1), range(-dxm, dxm + 1, 1), mn)
    if dy is None:
        raise EmendaErro("não achei a região em comum entre as imagens")
    # refinar na resolução cheia, em volta do achado
    dy, dx = dy * f, dx * f
    mn_full = max(8, int(sobre_min * min(a.shape[0], b.shape[0])))
    dy2, dx2, c2 = _melhor_desloc(ea, eb, range(dy - 2 * f, dy + 2 * f + 1), range(dx - 2 * f, dx + 2 * f + 1),
                                  mn_full)
    if dy2 is not None:
        return int(dy2), int(dx2), float(c2)
    return int(dy), int(dx), float(c)


@dataclass
class Juncao:
    dy: int        # linha da imagem de cima onde começa a de baixo
    dx: int        # deslocamento horizontal da de baixo em relação à de cima
    ncc: float = 0.0
    manual: bool = False


@dataclass
class Montagem:
    imagens: list[np.ndarray]
    juncoes: list[Juncao] = field(default_factory=list)


def montar_imagens(imagens: list[np.ndarray], juncoes: list[Juncao], acertar_ganho: bool = True) -> np.ndarray:
    """A imagem longa, de cima para baixo, com peso linear na sobreposição."""
    if len(imagens) < 2:
        raise EmendaErro("escolha pelo menos duas imagens")
    if len(juncoes) != len(imagens) - 1:
        raise EmendaErro("uma junção por par de imagens")
    pos = [(0, 0)]
    for jn in juncoes:
        y, x = pos[-1]
        pos.append((y + jn.dy, x + jn.dx))
    x_min = min(x for _y, x in pos)
    pos = [(y, x - x_min) for y, x in pos]
    H = max(y + im.shape[0] for (y, _x), im in zip(pos, imagens))
    W = max(x + im.shape[1] for (_y, x), im in zip(pos, imagens))
    ganho = [1.0] * len(imagens)
    if acertar_ganho:
        for a in range(1, len(imagens)):
            (ya, xa), (yb, xb) = pos[a - 1], pos[a]
            A, B = imagens[a - 1], imagens[a]
            y0, y1 = yb, min(ya + A.shape[0], yb + B.shape[0])
            x0, x1 = max(xa, xb), min(xa + A.shape[1], xb + B.shape[1])
            if y1 - y0 > 4 and x1 - x0 > 4:
                pa = A[y0 - ya:y1 - ya, x0 - xa:x1 - xa].astype(np.float32)
                pb = B[y0 - yb:y1 - yb, x0 - xb:x1 - xb].astype(np.float32)
                ma, mb = float(np.median(pa)), float(np.median(pb))
                if ma > 0 and mb > 0:
                    ganho[a] = ganho[a - 1] * ma / mb
    soma = np.zeros((H, W), np.float32)
    peso = np.zeros((H, W), np.float32)
    for a, ((y, x), im) in enumerate(zip(pos, imagens)):
        h, w = im.shape
        wy = np.ones(h, np.float32)
        if a > 0:                         # rampa no topo (sobre a de cima)
            sob = pos[a - 1][0] + imagens[a - 1].shape[0] - y
            if sob > 1:
                wy[:sob] = np.linspace(0, 1, sob, dtype=np.float32)
        if a < len(imagens) - 1:          # rampa embaixo (sob a de baixo)
            sob = y + h - pos[a + 1][0]
            if sob > 1:
                wy[h - sob:] = np.minimum(wy[h - sob:], np.linspace(1, 0, sob, dtype=np.float32))
        wy = np.maximum(wy, 1e-4)
        soma[y:y + h, x:x + w] += im.astype(np.float32) * ganho[a] * wy[:, None]
        peso[y:y + h, x:x + w] += wy[:, None]
    return np.where(peso > 0, soma / np.maximum(peso, 1e-6), 0).astype(np.float32)


def igualar_pixel(imagens: list[np.ndarray], espacamentos: list[tuple[float, float]]) -> list[np.ndarray]:
    """Todas no pixel da primeira (o detector pode ter mudado entre as partes): reamostragem bilinear."""
    ry, rx = espacamentos[0]
    out = []
    for im, (sy, sx) in zip(imagens, espacamentos):
        if abs(sy - ry) < 1e-4 and abs(sx - rx) < 1e-4:
            out.append(im)
            continue
        h, w = im.shape
        H, W = max(2, int(round(h * sy / ry))), max(2, int(round(w * sx / rx)))
        j = np.linspace(0, h - 1, H)
        i = np.linspace(0, w - 1, W)
        jj, ii = np.meshgrid(j, i, indexing="ij")
        v, _ = _amostrar(im[None].astype(np.float32), ii, jj, np.zeros_like(ii))
        out.append(v)
    return out
