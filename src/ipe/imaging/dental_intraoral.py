"""Odontologia, etapa 4 do pacote (0.100.175): sobreposição do escaneamento intraoral (STL) à CBCT.
Cálculo puro, sem Qt nem SciPy.

O STL do scanner vem no sistema do scanner (mm). O Ipê pega a superfície dos dentes na CBCT (o que passa do
limiar dos dentes, na borda, perto da arcada quando ela existe) e encaixa o STL nela por ICP rígido com corte
dos piores pares (a gengiva do escaneamento não tem par no osso). Como o ICP depende do começo, tenta várias
partidas — a identidade (o STL já pode vir nas coordenadas da CBCT) e os eixos principais das duas nuvens nos
quatro sentidos possíveis — e fica com a de menor erro. O resultado diz o erro (RMS) e quanto do escaneamento
ficou a menos de 0,5 mm dos dentes: abaixo disso não vale para planejamento.
"""
from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

from ipe.imaging.overlays import MaskVolume

COR_SCAN = (255, 200, 170)


# ---------------------------------------------------------------- STL
def ler_stl(caminho) -> tuple[np.ndarray, np.ndarray]:
    """(vértices únicos float64 (n, 3), faces int (m, 3)) de um STL binário ou ASCII."""
    dados = Path(caminho).read_bytes()
    tri = None
    if len(dados) >= 84:
        n = struct.unpack("<I", dados[80:84])[0]
        if 84 + 50 * n == len(dados):
            reg = np.frombuffer(dados, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]),
                                count=n, offset=84)
            tri = reg["v"].astype(np.float64)
    if tri is None:
        texto = dados.decode("utf-8", "replace")
        vs = [list(map(float, ln.split()[1:4])) for ln in texto.splitlines() if ln.strip().startswith("vertex")]
        if not vs or len(vs) % 3:
            raise ValueError("Arquivo STL inválido ou vazio.")
        tri = np.asarray(vs, float).reshape(-1, 3, 3)
    if len(tri) == 0:
        raise ValueError("O STL não tem triângulos.")
    flat = np.round(tri.reshape(-1, 3), 5)
    verts, inv = np.unique(flat, axis=0, return_inverse=True)
    return verts, inv.reshape(-1, 3)


def amostrar_malha(verts, faces, n: int = 6000, seed: int = 0) -> np.ndarray:
    """Pontos espalhados na superfície (proporcional à área de cada triângulo)."""
    v = np.asarray(verts, float)
    f = np.asarray(faces, int)
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    if area.sum() <= 0:
        return v[:n]
    rng = np.random.default_rng(seed)
    k = rng.choice(len(f), size=n, p=area / area.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s = np.sqrt(r1)
    return (1 - s)[:, None] * a[k] + (s * (1 - r2))[:, None] * b[k] + (s * r2)[:, None] * c[k]


# ---------------------------------------------------------------- superfície dos dentes na CBCT
def limiar_dos_dentes(data: np.ndarray) -> float:
    amostra = np.asarray(data[::2, ::2, ::2], np.float32)
    ar = float(np.percentile(amostra, 1))
    return ar + 0.55 * (float(np.percentile(amostra, 99.7)) - ar)


def pontos_dos_dentes(vol, arco=None, n: int = 15000, seed: int = 0, t: float | None = None) -> np.ndarray:
    """Pontos (mm) da borda do que passa do limiar dos dentes; perto da arcada, se ela existe."""
    data = np.asarray(vol.data)
    t = limiar_dos_dentes(data) if t is None else t
    m = data >= t
    borda = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1)
                  & np.roll(m, 1, 2) & np.roll(m, -1, 2))
    kji = np.argwhere(borda)
    if len(kji) == 0:
        raise ValueError("Não achei a superfície dos dentes na CBCT.")
    P = vol.origin + kji[:, ::-1].astype(float) @ vol.matrix().T
    if arco is not None:
        rel = P[:, None, :] - arco.path[None, ::8, :]
        horiz = rel - (rel @ arco.up)[..., None] * arco.up
        d = np.sqrt((horiz ** 2).sum(-1)).min(axis=1)
        P = P[d < 12.0]
        if len(P) == 0:
            raise ValueError("Não achei dentes perto da arcada.")
    rng = np.random.default_rng(seed)
    if len(P) > n:
        P = P[rng.choice(len(P), n, replace=False)]
    return P


# ---------------------------------------------------------------- ICP
def _vizinhos(A: np.ndarray, B: np.ndarray, bloco: int = 2048) -> tuple[np.ndarray, np.ndarray]:
    """Para cada ponto de A, o índice e a distância do mais próximo em B (força bruta em blocos)."""
    idx = np.empty(len(A), int)
    dist = np.empty(len(A))
    b2 = (B ** 2).sum(1)
    for i in range(0, len(A), bloco):
        a = A[i:i + bloco]
        d2 = (a ** 2).sum(1)[:, None] + b2[None, :] - 2 * a @ B.T
        j = d2.argmin(1)
        idx[i:i + bloco] = j
        dist[i:i + bloco] = np.sqrt(np.maximum(d2[np.arange(len(a)), j], 0))
    return idx, dist


def kabsch(A: np.ndarray, B: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """R, t que levam A a B (mínimos quadrados, rotação própria)."""
    ca, cb = A.mean(0), B.mean(0)
    H = (A - ca).T @ (B - cb)
    U, _S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1, 1, d])
    R = Vt.T @ D @ U.T
    return R, cb - R @ ca


def icp(fonte: np.ndarray, alvo: np.ndarray, R0=None, t0=None, iteracoes: int = 40, manter: float = 0.8):
    R = np.eye(3) if R0 is None else np.asarray(R0, float)
    t = np.zeros(3) if t0 is None else np.asarray(t0, float)
    rms = np.inf
    for _ in range(iteracoes):
        P = fonte @ R.T + t
        j, d = _vizinhos(P, alvo)
        corte = np.quantile(d, manter)
        ok = d <= corte
        dR, dt = kabsch(P[ok], alvo[j[ok]])
        R, t = dR @ R, dR @ t + dt
        novo = float(np.sqrt(np.mean(d[ok] ** 2)))
        if abs(rms - novo) < 1e-4:
            rms = novo
            break
        rms = novo
    P = fonte @ R.T + t
    _j, d = _vizinhos(P, alvo)
    return R, t, rms, float((d < 0.5).mean())


def _eixos(P):
    c = P.mean(0)
    _u, _s, vt = np.linalg.svd(P - c, full_matrices=False)
    return c, vt                                         # linhas = eixos, do mais comprido ao mais curto


def registrar(scan_pts: np.ndarray, dentes_pts: np.ndarray, n_fonte: int = 2500, seed: int = 0) -> dict:
    """Encaixa o escaneamento nos dentes da CBCT. {"R", "t", "rms_mm", "fracao_05mm", "partida"}."""
    rng = np.random.default_rng(seed)
    fonte = scan_pts if len(scan_pts) <= n_fonte else scan_pts[rng.choice(len(scan_pts), n_fonte, replace=False)]
    alvo = dentes_pts
    cs, es = _eixos(fonte)
    ca, ea = _eixos(alvo)
    partidas = [("identidade", np.eye(3), np.zeros(3))]
    for sx in (1, -1):
        for sy in (1, -1):
            S = np.diag([sx, sy, sx * sy])               # rotação própria (det = +1)
            R = ea.T @ S @ es
            if np.linalg.det(R) < 0:
                continue
            partidas.append((f"eixos {sx:+d}{sy:+d}", R, ca - R @ cs))
    melhor = None
    for nome, R0, t0 in partidas:
        R, t, rms, frac = icp(fonte, alvo, R0, t0)
        if melhor is None or (frac, -rms) > (melhor["fracao_05mm"], -melhor["rms_mm"]):
            melhor = {"R": R, "t": t, "rms_mm": rms, "fracao_05mm": frac, "partida": nome}
    return melhor


def transformar(verts, R, t) -> np.ndarray:
    return np.asarray(verts, float) @ np.asarray(R, float).T + np.asarray(t, float)


# ---------------------------------------------------------------- máscara para os cortes e o 3D
def mascara_da_malha(verts, faces, passo: float = 0.3, rotulo: str = "Escaneamento intraoral") -> MaskVolume:
    """A casca da malha numa grade de `passo` mm (para aparecer nos cortes e no 3D)."""
    P = amostrar_malha(verts, faces, n=int(min(400000, max(20000, len(faces) * 4))))
    lo = np.floor(P.min(0) / passo) * passo - 2 * passo
    n = np.ceil((P.max(0) - lo) / passo).astype(int) + 3
    ijk = np.round((P - lo) / passo).astype(int)
    m = np.zeros((n[2], n[1], n[0]), bool)
    m[ijk[:, 2], ijk[:, 1], ijk[:, 0]] = True
    m = m | np.roll(m, 1, 0) | np.roll(m, 1, 1) | np.roll(m, 1, 2)
    return MaskVolume(m, lo, np.eye(3) * passo, COR_SCAN, rotulo)
