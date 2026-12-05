"""Odontologia, etapa 1 do pacote (0.100.172): o planejamento no 3D, o mapa de cores da via aérea e as malhas
para exportar (STL, OBJ, 3MF…). Cálculo puro, sem Qt.

- **No 3D:** o canal mandibular (tubo), os implantes (cilindros, na cor do estado em relação ao canal) e as
  estruturas de risco (esferas) viram `MaskVolume`, as mesmas máscaras em milímetros que o 3D já pinta como
  "Estruturas segmentadas". Saem dos dados gravados da arcada (`arcada.<série>`), então o 3D não precisa da
  panorâmica aberta.
- **Malhas analíticas** (tubo, cilindro com tampas, esfera): para o STL sair liso, sem o degrau do voxel.
- **Mapa de cores da via aérea:** a área de cada corte axial vira uma faixa de cor contínua, do vermelho (mais
  estreito) ao azul (mais largo), em `N_FAIXAS` faixas iguais entre a menor e a maior área.
"""
from __future__ import annotations

import numpy as np

from ipe.imaging.overlays import MaskVolume

COR_CANAL = (255, 230, 60)
COR_RISCO = (220, 90, 220)
COR_ESTADO = {"ok": (70, 220, 100), "alerta": (255, 170, 40), "invade": (255, 70, 70), "": (200, 200, 210)}
RAIO_RISCO_MIN = 1.5            # mm: o assoalho do seio é um ponto; no 3D vira uma esfera visível
PASSO_3D = 0.4                  # mm da grade das máscaras do planejamento

#: do mais estreito ao mais largo (vermelho → laranja → amarelo → verde → ciano → azul)
CORES_MAPA = [(230, 40, 40), (245, 130, 30), (240, 220, 50), (80, 200, 80), (60, 200, 220), (50, 100, 230)]
N_FAIXAS = len(CORES_MAPA)


# ---------------------------------------------------------------- máscaras (para o 3D)
def _grade(lo, hi, passo):
    lo = np.floor(np.asarray(lo, float) / passo) * passo
    n = np.maximum(np.ceil((np.asarray(hi, float) - lo) / passo).astype(int) + 1, 1)
    return lo, n                      # n = (nx, ny, nz)


def _volume(lo, n, passo, mascara, cor, rotulo) -> MaskVolume:
    return MaskVolume(mascara, lo, np.eye(3) * passo, tuple(cor), rotulo)


def tubo(caminho, raio: float, cor=COR_CANAL, rotulo: str = "Canal", passo: float = PASSO_3D) -> MaskVolume | None:
    """O tubo de raio `raio` em volta do caminho (pontos em mm): uma esfera em cada ponto, reamostrado fino."""
    c = np.asarray(caminho, float).reshape(-1, 3)
    if len(c) < 2:
        return None
    seg = np.linalg.norm(np.diff(c, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    if s[-1] <= 0:
        return None
    ss = np.arange(0.0, s[-1] + 1e-9, max(passo / 2, 0.1))
    pts = np.stack([np.interp(ss, s, c[:, a]) for a in range(3)], axis=1)
    lo, n = _grade(pts.min(0) - raio - passo, pts.max(0) + raio + passo, passo)
    m = np.zeros((n[2], n[1], n[0]), bool)
    r_vox = int(np.ceil(raio / passo))
    d = np.arange(-r_vox, r_vox + 1)
    dz, dy, dx = np.meshgrid(d, d, d, indexing="ij")
    for p in pts:
        ijk = (p - lo) / passo
        ci, cj, ck = (int(round(v)) for v in ijk)
        cx, cy, cz = ci + dx, cj + dy, ck + dz
        dist2 = ((cx - ijk[0]) ** 2 + (cy - ijk[1]) ** 2 + (cz - ijk[2]) ** 2) * passo * passo
        ok = (dist2 <= raio * raio) & (cx >= 0) & (cx < n[0]) & (cy >= 0) & (cy < n[1]) & (cz >= 0) & (cz < n[2])
        m[cz[ok], cy[ok], cx[ok]] = True
    return _volume(lo, n, passo, m, cor, rotulo)


def cilindro(topo, eixo, diametro: float, comprimento: float, cor, rotulo: str = "Implante",
             passo: float = PASSO_3D) -> MaskVolume:
    """O implante: cilindro do topo, ao longo do eixo (unitário), com o diâmetro e o comprimento."""
    topo = np.asarray(topo, float)
    eixo = np.asarray(eixo, float)
    eixo = eixo / (np.linalg.norm(eixo) + 1e-12)
    ponta = topo + eixo * comprimento
    r = diametro / 2
    lo, n = _grade(np.minimum(topo, ponta) - r - passo, np.maximum(topo, ponta) + r + passo, passo)
    k, j, i = np.mgrid[0:n[2], 0:n[1], 0:n[0]]
    P = np.stack([i, j, k], axis=-1) * passo + lo
    rel = P - topo
    t = rel @ eixo
    radial = np.linalg.norm(rel - t[..., None] * eixo, axis=-1)
    m = (t >= 0) & (t <= comprimento) & (radial <= r)
    return _volume(lo, n, passo, m, cor, rotulo)


def esfera(centro, raio: float, cor=COR_RISCO, rotulo: str = "Risco", passo: float = PASSO_3D) -> MaskVolume:
    c = np.asarray(centro, float)
    lo, n = _grade(c - raio - passo, c + raio + passo, passo)
    k, j, i = np.mgrid[0:n[2], 0:n[1], 0:n[0]]
    P = np.stack([i, j, k], axis=-1) * passo + lo
    m = np.linalg.norm(P - c, axis=-1) <= raio
    return _volume(lo, n, passo, m, cor, rotulo)


def estado_do_implante(imp, canais: dict, raios: dict) -> tuple[str, float | None]:
    """O estado (ok / alerta / invade) pelo canal mais próximo; ("", None) sem canal."""
    from ipe.imaging.dental_canal import estado_da_distancia
    melhor = None
    for lado, cam in (canais or {}).items():
        d = imp.distancia_ao_caminho(np.asarray(cam, float), float((raios or {}).get(lado, 1.5)))
        melhor = d if melhor is None else min(melhor, d)
    if melhor is None:
        return "", None
    return estado_da_distancia(melhor), melhor


def planejamento_volumes(dados: dict, passo: float = PASSO_3D) -> list[MaskVolume]:
    """Canais visíveis, implantes e estruturas de risco gravados com a arcada, como máscaras 3D."""
    from ipe.imaging.dental_canal import Implante
    from ipe.imaging.dental_regioes import RISCO_RAIO
    dados = dados or {}
    out: list[MaskVolume] = []
    canais = {k: np.asarray(v, float) for k, v in (dados.get("canais") or {}).items()}
    raios = {k: float(v) for k, v in (dados.get("raio") or {}).items()}
    vis = dados.get("visiveis") or {}
    for lado, cam in canais.items():
        if not vis.get(lado, True):
            continue
        v = tubo(cam, raios.get(lado, 1.5), COR_CANAL, f"Canal mandibular {lado}", passo)
        if v is not None:
            out.append(v)
    for n, d in enumerate(dados.get("implantes") or [], start=1):
        imp = Implante.de_dict(d)
        estado, _dist = estado_do_implante(imp, canais, raios)
        out.append(cilindro(imp.topo, imp.eixo, imp.diametro, imp.comprimento, COR_ESTADO[estado],
                            f"Implante {n} (Ø{imp.diametro:g}×{imp.comprimento:g} mm)", passo))
    for r in dados.get("riscos") or []:
        raio = max(float(r.get("raio") or RISCO_RAIO.get(r.get("nome", ""), 0.0)), RAIO_RISCO_MIN)
        out.append(esfera(r["pt"], raio, COR_RISCO, str(r.get("nome", "Risco")), passo))
    return out


# ---------------------------------------------------------------- malhas (para exportar)
def _base_ortogonal(eixo):
    e = np.asarray(eixo, float)
    e = e / (np.linalg.norm(e) + 1e-12)
    a = np.array([1.0, 0, 0]) if abs(e[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(e, a)
    u /= np.linalg.norm(u)
    return u, np.cross(e, u)


def malha_cilindro(topo, eixo, diametro: float, comprimento: float, lados: int = 32):
    """Cilindro fechado (com as duas tampas), em mm. (vértices float32, faces int32)."""
    topo = np.asarray(topo, float)
    e = np.asarray(eixo, float)
    e = e / (np.linalg.norm(e) + 1e-12)
    u, v = _base_ortogonal(e)
    r = diametro / 2
    ang = np.linspace(0, 2 * np.pi, lados, endpoint=False)
    anel = np.cos(ang)[:, None] * u + np.sin(ang)[:, None] * v
    a0 = topo + r * anel
    a1 = topo + e * comprimento + r * anel
    verts = np.vstack([a0, a1, topo, topo + e * comprimento])
    c0, c1 = 2 * lados, 2 * lados + 1
    faces = []
    for k in range(lados):
        k2 = (k + 1) % lados
        faces += [(k, k2, lados + k2), (k, lados + k2, lados + k), (c0, k2, k), (c1, lados + k, lados + k2)]
    return verts.astype(np.float32), np.asarray(faces, np.int32)


def malha_tubo(caminho, raio: float, lados: int = 16):
    """Tubo ao longo do caminho, com as pontas fechadas, em mm."""
    c = np.asarray(caminho, float).reshape(-1, 3)
    keep = np.concatenate([[True], np.linalg.norm(np.diff(c, axis=0), axis=1) > 1e-6])
    c = c[keep]
    if len(c) < 2:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int32)
    tang = np.gradient(c, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-12
    u, _v = _base_ortogonal(tang[0])
    ang = np.linspace(0, 2 * np.pi, lados, endpoint=False)
    aneis = []
    for p, t in zip(c, tang):
        u = u - (u @ t) * t                      # transporte paralelo: o anel não torce
        u /= np.linalg.norm(u) + 1e-12
        v = np.cross(t, u)
        aneis.append(p + raio * (np.cos(ang)[:, None] * u + np.sin(ang)[:, None] * v))
    verts = np.vstack(aneis + [c[:1], c[-1:]])
    n = len(c)
    ini, fim = n * lados, n * lados + 1
    faces = []
    for a in range(n - 1):
        for k in range(lados):
            k2 = (k + 1) % lados
            p0, p1, q0, q1 = a * lados + k, a * lados + k2, (a + 1) * lados + k, (a + 1) * lados + k2
            faces += [(p0, p1, q1), (p0, q1, q0)]
    for k in range(lados):
        k2 = (k + 1) % lados
        faces += [(ini, k2, k), (fim, (n - 1) * lados + k, (n - 1) * lados + k2)]
    return verts.astype(np.float32), np.asarray(faces, np.int32)


def malha_esfera(centro, raio: float, n_lat: int = 12, n_lon: int = 24):
    c = np.asarray(centro, float)
    verts = [c + [0, 0, raio]]
    for i in range(1, n_lat):
        th = np.pi * i / n_lat
        for j in range(n_lon):
            ph = 2 * np.pi * j / n_lon
            verts.append(c + raio * np.array([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)]))
    verts.append(c - [0, 0, raio])
    sul = len(verts) - 1
    faces = []
    for j in range(n_lon):
        j2 = (j + 1) % n_lon
        faces.append((0, 1 + j, 1 + j2))
    for i in range(n_lat - 2):
        for j in range(n_lon):
            j2 = (j + 1) % n_lon
            a, b = 1 + i * n_lon + j, 1 + i * n_lon + j2
            c_, d = a + n_lon, b + n_lon
            faces += [(a, c_, d), (a, d, b)]
    base = 1 + (n_lat - 2) * n_lon
    for j in range(n_lon):
        j2 = (j + 1) % n_lon
        faces.append((sul, base + j2, base + j))
    return np.asarray(verts, np.float32), np.asarray(faces, np.int32)


def planejamento_malhas(dados: dict) -> list:
    """As peças (`mesh_io.Part`) do planejamento: canais, implantes e estruturas de risco."""
    from ipe.imaging.dental_canal import Implante
    from ipe.imaging.dental_regioes import RISCO_RAIO
    from ipe.imaging.mesh_io import Part
    dados = dados or {}
    canais = {k: np.asarray(v, float) for k, v in (dados.get("canais") or {}).items()}
    raios = {k: float(v) for k, v in (dados.get("raio") or {}).items()}
    partes = []
    for lado, cam in canais.items():
        v, f = malha_tubo(cam, raios.get(lado, 1.5))
        if len(f):
            partes.append(Part(f"Canal mandibular {lado}", v, f, COR_CANAL))
    for n, d in enumerate(dados.get("implantes") or [], start=1):
        imp = Implante.de_dict(d)
        estado, _ = estado_do_implante(imp, canais, raios)
        v, f = malha_cilindro(imp.topo, imp.eixo, imp.diametro, imp.comprimento)
        partes.append(Part(f"Implante {n} D{imp.diametro:g}x{imp.comprimento:g}mm", v, f, COR_ESTADO[estado]))
    for r in dados.get("riscos") or []:
        raio = max(float(r.get("raio") or RISCO_RAIO.get(r.get("nome", ""), 0.0)), RAIO_RISCO_MIN)
        v, f = malha_esfera(r["pt"], raio)
        partes.append(Part(str(r.get("nome", "Risco")), v, f, COR_RISCO))
    return partes


def passo_para_malha(forma, alvo_vox: float = 220.0 ** 3) -> int:
    """Quanto reduzir a máscara do osso antes da malha (CBCT de 0,1–0,3 mm passa de 500³ voxels)."""
    n = float(np.prod(forma))
    return max(1, int(np.ceil((n / alvo_vox) ** (1 / 3))))


# ---------------------------------------------------------------- mapa de cores da via aérea
def mapa_de_area(mascara: np.ndarray, espac_zyx) -> list[dict]:
    """A via aérea em faixas de cor pela área de cada corte axial: [{"mascara", "lo", "hi", "cor"}], da mais
    estreita (vermelho) à mais larga (azul). Faixas vazias ficam de fora."""
    from ipe.imaging.dental_regioes import curva_de_area
    m = np.asarray(mascara, bool)
    area = curva_de_area(m, espac_zyx)
    com = area > 0
    if not com.any():
        return []
    a_min, a_max = float(area[com].min()), float(area[com].max())
    if a_max - a_min < 1e-6:
        return [{"mascara": m, "lo": a_min, "hi": a_max, "cor": CORES_MAPA[0]}]
    bordas = np.linspace(a_min, a_max, N_FAIXAS + 1)
    faixa = np.clip(np.searchsorted(bordas, area, side="right") - 1, 0, N_FAIXAS - 1)
    out = []
    for b in range(N_FAIXAS):
        cortes = com & (faixa == b)
        if not cortes.any():
            continue
        sub = np.zeros_like(m)
        sub[cortes] = m[cortes]
        out.append({"mascara": sub, "lo": float(bordas[b]), "hi": float(bordas[b + 1]), "cor": CORES_MAPA[b]})
    return out


def legenda_do_mapa(faixas: list[dict]) -> str:
    if not faixas:
        return ""
    return (f"Mapa de cores da via aérea: vermelho = mais estreito ({faixas[0]['lo']:.0f}–{faixas[0]['hi']:.0f} mm²), "
            f"azul = mais largo ({faixas[-1]['lo']:.0f}–{faixas[-1]['hi']:.0f} mm²).")
