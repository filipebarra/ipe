"""Endoscopia virtual (0.100.183): a câmera dentro do volume, em perspectiva.

Pedido dele (10/12/2026), depois de ver o Inobitec ("Virtual Endoscopy").

- Volume: a grade isotrópica do 3D (Renderer3D: `data` em (z, y, x), `lo` e `step` em mm, eixos do paciente).
- Raios em perspectiva (campo de visão de 90°) andando em passos de meio voxel até achar a **parede**: no modo
  "ar" (cólon, brônquios, seios da face) a parede é onde o valor sobe acima do limiar (ar → tecido, −500 HU na TC);
  no modo "contraste" (vaso, interior claro) é onde desce abaixo dele.
- Sombreado pela normal da parede (gradiente) com luz na câmera e escurecendo com a distância.
- Piloto automático: a câmera vira, aos poucos, para o raio mais comprido (a luz do órgão) e anda.
Só numpy; resolução baixa enquanto mexe e maior parada.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Camera:
    pos: np.ndarray                       # mm (paciente)
    frente: np.ndarray                    # unitário
    cima: np.ndarray                      # unitário, ⟂ frente
    fov: float = 90.0

    def __post_init__(self) -> None:
        self.pos = np.asarray(self.pos, float)
        self.frente = _u(np.asarray(self.frente, float))
        c = np.asarray(self.cima, float)
        c = c - np.dot(c, self.frente) * self.frente
        if np.linalg.norm(c) < 1e-6:
            c = np.cross(self.frente, [1.0, 0, 0])
            if np.linalg.norm(c) < 1e-6:
                c = np.cross(self.frente, [0, 1.0, 0])
        self.cima = _u(c)

    @property
    def direita(self) -> np.ndarray:
        return np.cross(self.frente, self.cima)

    def andar(self, mm: float) -> None:
        self.pos = self.pos + self.frente * mm

    def girar(self, graus_h: float, graus_v: float) -> None:
        """Gira em volta do eixo "cima" (horizontal) e do eixo "direita" (vertical)."""
        if graus_h:
            self.frente = _rot(self.frente, self.cima, np.radians(graus_h))
        if graus_v:
            d = self.direita
            self.frente = _rot(self.frente, d, np.radians(graus_v))
            self.cima = _rot(self.cima, d, np.radians(graus_v))
        self.__post_init__()


def _u(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


def _rot(v: np.ndarray, eixo: np.ndarray, ang: float) -> np.ndarray:
    eixo = _u(eixo)
    return v * np.cos(ang) + np.cross(eixo, v) * np.sin(ang) + eixo * np.dot(eixo, v) * (1 - np.cos(ang))


@dataclass
class Grade:
    data: np.ndarray                      # (z, y, x) float32
    lo: np.ndarray                        # mm do voxel (0,0,0) — x, y, z do paciente
    step: float

    @staticmethod
    def do_renderizador(r) -> "Grade":
        return Grade(r.data, np.asarray(r.lo, float), float(r.step))

    def valor(self, p_mm: np.ndarray) -> np.ndarray:
        """Trilinear; NaN fora da grade."""
        q = (p_mm - self.lo) / self.step
        gz, gy, gx = self.data.shape
        dentro = ((q[:, 0] >= 0) & (q[:, 0] <= gx - 1) & (q[:, 1] >= 0) & (q[:, 1] <= gy - 1)
                  & (q[:, 2] >= 0) & (q[:, 2] <= gz - 1))
        out = np.full(len(p_mm), np.nan, np.float32)
        if not dentro.any():
            return out
        q = q[dentro]
        i0 = np.minimum(np.floor(q).astype(np.int64), [gx - 2, gy - 2, gz - 2])
        i0 = np.maximum(i0, 0)
        f = (q - i0).astype(np.float32)
        x0, y0, z0 = i0[:, 0], i0[:, 1], i0[:, 2]
        d = self.data
        fx, fy, fz = f[:, 0], f[:, 1], f[:, 2]
        c00 = d[z0, y0, x0] * (1 - fx) + d[z0, y0, x0 + 1] * fx
        c01 = d[z0, y0 + 1, x0] * (1 - fx) + d[z0, y0 + 1, x0 + 1] * fx
        c10 = d[z0 + 1, y0, x0] * (1 - fx) + d[z0 + 1, y0, x0 + 1] * fx
        c11 = d[z0 + 1, y0 + 1, x0] * (1 - fx) + d[z0 + 1, y0 + 1, x0 + 1] * fx
        out[dentro] = (c00 * (1 - fy) + c01 * fy) * (1 - fz) + (c10 * (1 - fy) + c11 * fy) * fz
        return out

    def gradiente(self, p_mm: np.ndarray) -> np.ndarray:
        h = self.step * 1.5                                  # um pouco mais largo: normais mais lisas
        g = np.empty((len(p_mm), 3))
        for k in range(3):
            d = np.zeros(3)
            d[k] = h
            a, b = self.valor(p_mm + d), self.valor(p_mm - d)
            g[:, k] = np.nan_to_num(a - b)
        return g


@dataclass
class Quadro:
    rgb: np.ndarray                       # (h, w, 3) uint8
    profundidade: np.ndarray              # (h, w) mm (inf = não bateu)
    raios: np.ndarray = field(repr=False, default=None)
    saida: np.ndarray = field(repr=False, default=None)   # (h, w) mm em que o raio saiu do volume (inf = não saiu)


def raios(cam: Camera, w: int, h: int) -> np.ndarray:
    t = np.tan(np.radians(cam.fov) / 2)
    xs = (np.arange(w) + 0.5) / w * 2 - 1
    ys = (np.arange(h) + 0.5) / h * 2 - 1
    X, Y = np.meshgrid(xs * t * (w / h), -ys * t)
    d = cam.frente[None, None] + X[..., None] * cam.direita[None, None] + Y[..., None] * cam.cima[None, None]
    return (d / np.linalg.norm(d, axis=-1, keepdims=True)).reshape(-1, 3)


def renderizar(g: Grade, cam: Camera, w: int = 256, h: int = 256, limiar: float = -500.0, modo: str = "ar",
               dist_max: float = 150.0) -> Quadro:
    d = raios(cam, w, h)
    n = len(d)
    passo = g.step * 0.5
    prof = np.full(n, np.inf)
    vivo = np.ones(n, bool)
    t = passo
    saida = np.full(n, np.inf)
    v_ant = np.full(n, np.nan, np.float32)
    while t < dist_max and vivo.any():
        idx = np.nonzero(vivo)[0]
        p = cam.pos[None] + d[idx] * t
        v = g.valor(p)
        fora = np.isnan(v)
        bateu = (v > limiar) if modo == "ar" else (v < limiar)
        bateu &= ~fora
        # refina entre o passo anterior e este (interpolação linear do valor)
        va = v_ant[idx[bateu]]
        vb = v[bateu]
        frac = np.where(np.isfinite(va) & (vb != va), (limiar - va) / (vb - va + 1e-9), 1.0)
        prof[idx[bateu]] = t - passo * (1 - np.clip(frac, 0, 1))
        v_ant[idx] = v
        saida[idx[fora]] = t
        vivo[idx[bateu | fora]] = False
        t += passo
    hit = np.isfinite(prof)
    rgb = np.zeros((n, 3), np.float32)
    if hit.any():
        p = cam.pos[None] + d[hit] * prof[hit, None]
        nrm = g.gradiente(p)
        nrm = nrm / (np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-6)
        lamb = np.clip(np.abs(np.sum(nrm * d[hit], 1)), 0, 1)   # a luz vem da câmera (a parede olha para ela)
        atn = 1.0 / (1.0 + (prof[hit] / (dist_max * 0.25)) ** 2)
        base = np.array([240, 165, 145], np.float32) if modo == "ar" else np.array([225, 85, 80], np.float32)
        i = (0.25 + 0.75 * np.sqrt(lamb)) * (0.15 + 0.85 * atn)
        rgb[hit] = base[None] * i[:, None] + 45 * lamb[:, None] ** 30 * atn[:, None]
    img = np.clip(rgb, 0, 255).astype(np.uint8).reshape(h, w, 3)
    return Quadro(img, prof.reshape(h, w), d, saida.reshape(h, w))


def distancias(g: Grade, pos: np.ndarray, dirs: np.ndarray, limiar: float, modo: str = "ar",
               dist_max: float = 60.0) -> np.ndarray:
    """Distância (mm) da posição até a parede (ou até a borda do volume) em cada direção; inf se livre até
    `dist_max`."""
    passo = g.step * 0.5
    out = np.full(len(dirs), np.inf)
    vivo = np.ones(len(dirs), bool)
    t = passo
    while t < dist_max and vivo.any():
        idx = np.nonzero(vivo)[0]
        v = g.valor(pos[None] + dirs[idx] * t)
        bateu = ((v > limiar) if modo == "ar" else (v < limiar)) & ~np.isnan(v)
        out[idx[bateu | np.isnan(v)]] = t                 # sair do volume também conta como parede
        vivo[idx[bateu | np.isnan(v)]] = False
        t += passo
    return out


def centralizar(g: Grade, cam: Camera, limiar: float, modo: str = "ar", forca: float = 0.5) -> None:
    """Empurra a câmera para o meio da luz (16 raios no plano ⟂ à direção de visão)."""
    ang = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    dirs = np.cos(ang)[:, None] * cam.direita[None] + np.sin(ang)[:, None] * cam.cima[None]
    dist = distancias(g, cam.pos, dirs, limiar, modo)
    if not np.isfinite(dist).any():
        return
    d = np.where(np.isfinite(dist), dist, np.nanmax(np.where(np.isfinite(dist), dist, np.nan)))
    # cada par oposto puxa para o lado mais largo
    desloc = (dirs * (d - d.mean())[:, None]).sum(0) / len(d)
    cam.pos = cam.pos + forca * desloc


def piloto(cam: Camera, q: Quadro, g: Grade | None = None, limiar: float = -500.0, modo: str = "ar",
           suavidade: float = 0.25, anda_mm: float = 2.0) -> bool:
    """Vira para o lado mais fundo da luz, anda e (com a grade) volta para o meio. False se não há para onde ir."""
    p = np.where(np.isfinite(q.profundidade), q.profundidade, 0)
    h, w = p.shape
    # o "buraco" escuro (a luz que segue além do alcance) é o mais fundo; o raio que saiu pela borda do volume
    # não é caminho: vale a distância até a borda
    longe = p.max() * 1.5 + 1
    sai = q.saida if q.saida is not None else np.full_like(p, np.inf)
    p = np.where(np.isfinite(q.profundidade), q.profundidade, np.where(np.isfinite(sai), sai, longe))
    if p.max() < anda_mm * 2:
        return False
    m = np.zeros_like(p, bool)
    m[h // 8: h - h // 8, w // 8: w - w // 8] = True
    lim = np.percentile(p[m], 98)
    sel = (p >= lim) & m
    alvo = _u((q.raios.reshape(h, w, 3)[sel] * p[sel][:, None]).sum(0))
    cam.frente = _u((1 - suavidade) * cam.frente + suavidade * alvo)
    cam.__post_init__()
    livre = float(p[h // 2 - 2:h // 2 + 3, w // 2 - 2:w // 2 + 3].mean())
    cam.andar(min(anda_mm, livre * 0.3))
    if g is not None:
        centralizar(g, cam, limiar, modo)
    return True
