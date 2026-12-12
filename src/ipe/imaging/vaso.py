"""Angio-TC por vaso (0.100.184): a linha central de um vaso, o MPR curvo esticado ao longo dela e os cortes
transversais (perpendiculares à linha), com a medida da luz em cada corte.

Pedido do Filipe (12/12/2026), a partir de uma tela de angio-TC de coronária: navegação por vaso, axial com
rótulos, corte transversal do vaso e reconstrução curva. Plano em `claude/plano-angio-tc-vasos.md`.

- **Linha central** (`linha_do_vaso`): a mesma ideia da aorta (`ai/aorta.py`) — grade de 2 mm, profundidade
  por erosões, caminho de menor custo longe da parede —, mas sem supor que a ponta de baixo é a distal: as duas
  pontas são as mais distantes entre si por dentro do vaso (duas buscas), e a **proximal** é a que fica mais
  perto de um ponto dado (a aorta, para os ramos) ou, sem ele, a de cima.
- **Referencial que não gira** (transporte paralelo): em cada ponto, a tangente e duas direções laterais que
  mudam o mínimo de um ponto ao outro — o corte transversal não "torce" ao andar pelo vaso.
- **MPR curvo esticado** (`CurvoDoVaso`): linhas da imagem = ao longo do vaso (proximal em cima), colunas =
  afastamento lateral; a rolagem gira o corte em volta da linha (0–180°).
- **Cortes transversais** (`CortesDoVaso`): um a cada 1 mm; a rolagem anda pelo vaso. `medir` acha a luz
  contrastada no corte (região do centro acima de um limiar de HU) e dá os diâmetros máximo e mínimo, a área e o
  diâmetro pela área; `estenose` compara com um corte de referência (por diâmetro e por área).
- **Caminho à mão** (`Vaso.de_pontos`): para as coronárias (a tarefa de coronárias do TotalSegmentator é paga),
  os pontos marcados com a ferramenta Curvo viram um vaso como os outros.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np

from ipe.imaging.series import Frame, FrameImage
from ipe.imaging.volume import Volume, VolumeError, sample_trilinear

PASSO_MM = 0.5                 # passo da linha central reamostrada (e das linhas do MPR curvo)
CORTE_MM = 1.0                 # um corte transversal a cada 1 mm
LIMIAR_LUZ_HU = 150.0          # luz contrastada: acima disto (ou da metade do HU do centro, o que for maior)


# ------------------------------------------------------------------ linha central a partir da máscara
def linha_do_vaso(mascara: np.ndarray, vol: Volume, perto_de=None) -> tuple[np.ndarray, np.ndarray]:
    """Linha central (pontos em mm do paciente, a cada 2 mm) de uma máscara (k, j, i) de vaso. A primeira
    ponta é a proximal: a mais perto de `perto_de` (pontos N×3 em mm, ex.: a aorta) ou, sem ele, a mais alta.
    Devolve (pontos, distância ao longo); vazio se não deu."""
    from ipe.ai.aorta import (GRADE_MM, _dijkstra, _grafo, _profundidade, _reamostrar, _suavizar)
    M = np.asarray(vol.matrix(), float)
    esp = np.linalg.norm(M, axis=0)
    idx = np.argwhere(mascara)
    if len(idx) < 10:
        return np.zeros((0, 3)), np.zeros(0)
    mm = idx[:, ::-1] * esp
    cel = np.floor(mm / GRADE_MM).astype(np.int64)
    cel -= cel.min(axis=0)
    forma = tuple(int(x) + 3 for x in cel.max(axis=0))
    cel += 1
    oc = np.zeros(forma, bool)
    oc[tuple(cel.T)] = True
    pts = np.argwhere(oc)
    if len(pts) < 3:
        return np.zeros((0, 3)), np.zeros(0)
    prof = _profundidade(oc)[tuple(pts.T)].astype(float)
    viz, comp = _grafo(pts, forma)
    base = np.floor(mm.min(axis=0) / GRADE_MM) * GRADE_MM - GRADE_MM
    centro_mm = base + (pts + 0.5) * GRADE_MM
    pac = vol.origin + (centro_mm / esp) @ M.T
    um = np.ones(len(pts))
    # o maior pedaço conexo, a partir do ponto mais fundo
    d0, _ = _dijkstra(viz, comp, um, int(np.argmax(prof)))
    vivos = np.isfinite(d0)
    a = int(np.argmax(np.where(vivos, d0, -1)))                  # uma ponta: a mais longe do meio
    d1, _ = _dijkstra(viz, comp, um, a)
    b = int(np.argmax(np.where(np.isfinite(d1), d1, -1)))        # a outra: a mais longe dela
    if perto_de is not None and len(perto_de):
        ref = np.asarray(perto_de, float)
        ref = ref[:: max(1, len(ref) // 3000)]

        def dist(p):
            return float(np.sqrt(((ref - p) ** 2).sum(1)).min())
        proximal, distal = (a, b) if dist(pac[a]) <= dist(pac[b]) else (b, a)
    else:
        proximal, distal = (a, b) if pac[a][2] >= pac[b][2] else (b, a)
    peso = 1.0 / (prof + 0.5) ** 2
    _d, pai = _dijkstra(viz, comp, peso, proximal)
    cam = [distal]
    while cam[-1] != proximal and pai[cam[-1]] >= 0:
        cam.append(int(pai[cam[-1]]))
    cam = cam[::-1]
    if len(cam) < 3:
        return np.zeros((0, 3)), np.zeros(0)
    return _reamostrar(_suavizar(pac[cam], 5), 2.0)


def pontos_mm(mascara: np.ndarray, vol: Volume) -> np.ndarray:
    if mascara is None or not mascara.any():
        return np.zeros((0, 3))
    idx = np.argwhere(mascara)[:, ::-1].astype(float)
    return vol.origin + idx @ np.asarray(vol.matrix(), float).T


# ------------------------------------------------------------------ o vaso (caminho + referencial)
def _reamostrar(p: np.ndarray, passo: float) -> np.ndarray:
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    if s[-1] <= 0:
        return p[:1]
    alvo = np.arange(0.0, s[-1] + 1e-6, passo)
    return np.column_stack([np.interp(alvo, s, p[:, d]) for d in range(3)])


def _suave(p: np.ndarray, janela: int = 9) -> np.ndarray:
    if len(p) <= janela:
        return p
    h = janela // 2
    q = p.copy()
    for i in range(h, len(p) - h):
        q[i] = p[i - h:i + h + 1].mean(axis=0)
    return q


@dataclass
class Vaso:
    """Um vaso: o caminho (mm do paciente, proximal → distal, a cada PASSO_MM) e o referencial em cada ponto."""
    nome: str
    path: np.ndarray
    origem: str = "IA"                                   # "IA" ou "à mão"
    tang: np.ndarray = field(init=False, repr=False)
    n1: np.ndarray = field(init=False, repr=False)       # lateral 1 (transporte paralelo)
    n2: np.ndarray = field(init=False, repr=False)       # lateral 2 = tang × n1
    s: np.ndarray = field(init=False, repr=False)

    def __post_init__(self) -> None:
        p = np.asarray(self.path, float)
        if len(p) < 2:
            raise VolumeError("O caminho do vaso precisa de pelo menos 2 pontos diferentes.")
        p = _reamostrar(_suave(_reamostrar(p, PASSO_MM), 9), PASSO_MM)
        if len(p) < 3:
            raise VolumeError("O caminho do vaso é curto demais.")
        self.path = p
        t = np.gradient(p, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
        self.tang = t
        # primeira lateral: perpendicular à tangente, de preferência "para a frente" do paciente (−y)
        ref = np.array([0.0, -1.0, 0.0]) if abs(t[0] @ [0, -1.0, 0]) < 0.9 else np.array([1.0, 0, 0])
        n = ref - (ref @ t[0]) * t[0]
        n /= np.linalg.norm(n)
        n1 = [n]
        for i in range(1, len(p)):                        # transporte paralelo: gira o mínimo
            v = n1[-1] - (n1[-1] @ t[i]) * t[i]
            nv = np.linalg.norm(v)
            if nv < 1e-6:
                v = np.cross(t[i], [1.0, 0, 0])
                nv = np.linalg.norm(v)
            n1.append(v / nv)
        self.n1 = np.array(n1)
        self.n2 = np.cross(self.tang, self.n1)
        self.s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])

    @classmethod
    def de_pontos(cls, nome: str, pontos, origem: str = "à mão") -> "Vaso":
        """Caminho marcado à mão (Catmull-Rom pelos pontos, como o MPR curvo)."""
        from ipe.imaging.curved import smooth_path
        return cls(nome, smooth_path(np.asarray(pontos, float), PASSO_MM), origem)

    @property
    def comprimento(self) -> float:
        return float(self.s[-1])

    def indice_em_mm(self, s_mm: float) -> int:
        return int(np.clip(np.searchsorted(self.s, s_mm), 0, len(self.s) - 1))

    def mais_perto(self, P) -> tuple[int, float]:
        """(índice do ponto do caminho mais perto de P, distância em mm)."""
        d = np.linalg.norm(self.path - np.asarray(P, float), axis=1)
        i = int(np.argmin(d))
        return i, float(d[i])

    def para_dict(self) -> dict:
        return {"nome": self.nome, "origem": self.origem, "pts": self.path[::4].round(2).tolist()}

    @classmethod
    def de_dict(cls, d: dict) -> "Vaso":
        return cls(d["nome"], np.asarray(d["pts"], float), d.get("origem", "IA"))


# ------------------------------------------------------------------ amostragem
class _Amostrador:
    def __init__(self, vol: Volume):
        self.vol = vol
        self.minv = np.linalg.inv(vol.matrix())
        self.vmin = float(vol.data.min())

    def __call__(self, P: np.ndarray) -> np.ndarray:
        ijk = ((P - self.vol.origin) @ self.minv.T).astype(np.float32)
        f = sample_trilinear(self.vol.data, ijk)
        return np.where(np.isnan(f), self.vmin, f).astype(np.float32)


def _combinar(folhas, modo: str) -> np.ndarray:
    if len(folhas) == 1:
        return folhas[0]
    a = np.stack(folhas)
    if modo == "mip":
        return a.max(0)
    if modo == "minip":
        return a.min(0)
    return a.mean(0)


class _PlanoDoVaso:
    supports_slab = True
    image_type = ["DERIVED", "SECONDARY", "MPR", "CURVED"]

    def _inicio(self, vaso: Vaso, vol: Volume, cache: int = 16) -> None:
        self.vaso, self.vol = vaso, vol
        self.step = PASSO_MM
        self.row_spacing = self.col_spacing = PASSO_MM
        self.slab_mm, self.mode = 0.0, "avg"
        self._cache: OrderedDict[int, FrameImage] = OrderedDict()
        self._cache_n = cache
        self._amostrar = _Amostrador(vol)
        self.orientation = np.concatenate([vaso.n1[0], vaso.tang[0]])

    def set_slab(self, slab_mm: float, mode: str = "avg") -> None:
        if (float(slab_mm), mode) != (self.slab_mm, self.mode):
            self.slab_mm, self.mode = float(slab_mm), mode
            self._cache.clear()

    def _offsets(self) -> np.ndarray:
        if self.slab_mm <= 0:
            return np.array([0.0])
        m = int(min(40, max(2, round(self.slab_mm / self.step) + 1)))
        return np.linspace(-self.slab_mm / 2, self.slab_mm / 2, m)

    def _guardar(self, idx: int, px: np.ndarray) -> FrameImage:
        h = {"SliceThickness": f"{max(self.slab_mm, self.step):.2f}"}
        if self.vol.monochrome1:
            h["_monochrome1"] = "1"
        img = FrameImage(px, False, self.vol.window, (self.step, self.step), "PixelSpacing", "MONOCHROME2", h)
        self._cache[idx] = img
        while len(self._cache) > self._cache_n:
            self._cache.popitem(last=False)
        return img

    def _no_cache(self, idx: int):
        if idx in self._cache:
            self._cache.move_to_end(idx)
            return self._cache[idx]
        return None

    def index_for_point(self, _p) -> int:
        return getattr(self, "idx0", 0)

    def frames(self) -> list[Frame]:
        return [Frame(path=self.vol.source_path, frame_index=k, sop_uid="", instance_number=k + 1,
                      provider=self.image) for k in range(self.n)]


class CurvoDoVaso(_PlanoDoVaso):
    """MPR curvo esticado: linha r da imagem = ponto r do caminho (proximal em cima); coluna = afastamento lateral.
    Rolar gira o corte em volta da linha central (0–180°, 36 posições)."""

    def __init__(self, vaso: Vaso, vol: Volume, largura_mm: float = 50.0, angulos: int = 36):
        self._inicio(vaso, vol)
        self.n = angulos
        self.idx0 = 0
        self.angulos = np.arange(angulos) * 180.0 / angulos
        self.step_mm = 180.0 / angulos
        self.cols = int(largura_mm / PASSO_MM) | 1
        self.rows = len(vaso.path)
        self.name = self.label = f"Curvo: {vaso.nome}"
        self.axis = f"vcurvo-{abs(hash(np.round(vaso.path[::10], 1).tobytes())) % 1_000_000}"
        self.length_mm = vaso.comprimento

    def lateral(self, idx: int) -> np.ndarray:
        a = np.radians(self.angulos[idx % self.n])
        return np.cos(a) * self.vaso.n1 + np.sin(a) * self.vaso.n2          # (N, 3)

    def image(self, idx: int) -> FrameImage:
        hit = self._no_cache(idx)
        if hit is not None:
            return hit
        lat = self.lateral(idx)
        prof = np.cross(self.vaso.tang, lat)
        offs = (self.cols // 2 - np.arange(self.cols)) * PASSO_MM
        base = self.vaso.path[:, None, :] + offs[None, :, None] * lat[:, None, :]
        folhas = [self._amostrar(base + o * prof[:, None, :]) for o in self._offsets()]
        return self._guardar(idx, _combinar(folhas, self.mode))

    def linha_do_indice(self, i_caminho: int) -> int:
        return int(np.clip(i_caminho, 0, self.rows - 1))

    def ponto3d(self, idx: int, u: float, v: float) -> np.ndarray:
        r = int(np.clip(round(v), 0, self.rows - 1))
        return self.vaso.path[r] + (self.cols // 2 - u) * PASSO_MM * self.lateral(idx)[r]

    def position(self, idx: int) -> np.ndarray:
        return self.vaso.path[0]


class CortesDoVaso(_PlanoDoVaso):
    """Cortes perpendiculares à linha central, um a cada CORTE_MM; rolar anda do proximal ao distal."""

    def __init__(self, vaso: Vaso, vol: Volume, campo_mm: float = 40.0):
        self._inicio(vaso, vol, cache=24)
        self.passo_corte = max(1, int(round(CORTE_MM / PASSO_MM)))
        self.n = max(1, (len(vaso.path) - 1) // self.passo_corte + 1)
        self.idx0 = 0
        self.step_mm = CORTE_MM
        self.cols = self.rows = int(campo_mm / PASSO_MM) | 1
        self.name = self.label = f"Transversal: {vaso.nome}"
        self.axis = f"vcortes-{abs(hash(np.round(vaso.path[::10], 1).tobytes())) % 1_000_000}"
        self.length_mm = vaso.comprimento

    def indice_no_caminho(self, idx: int) -> int:
        return int(np.clip(idx * self.passo_corte, 0, len(self.vaso.path) - 1))

    def indice_do_caminho(self, i_caminho: int) -> int:
        return int(np.clip(round(i_caminho / self.passo_corte), 0, self.n - 1))

    def distancia_mm(self, idx: int) -> float:
        return float(self.vaso.s[self.indice_no_caminho(idx)])

    def centro(self, idx: int) -> np.ndarray:
        return self.vaso.path[self.indice_no_caminho(idx)]

    def _eixos(self, idx: int):
        i = self.indice_no_caminho(idx)
        return self.vaso.path[i], self.vaso.n1[i], self.vaso.n2[i], self.vaso.tang[i]

    def ponto3d(self, idx: int, u: float, v: float) -> np.ndarray:
        c, a, b, _t = self._eixos(idx)
        return c + (u - self.cols // 2) * PASSO_MM * a + (v - self.rows // 2) * PASSO_MM * b

    def projetar(self, idx: int, P) -> tuple[float, float, float]:
        c, a, b, t = self._eixos(idx)
        rel = np.asarray(P, float) - c
        return (self.cols // 2 + float(rel @ a) / PASSO_MM, self.rows // 2 + float(rel @ b) / PASSO_MM,
                float(rel @ t))

    def _grade(self, idx: int, desloc: float = 0.0) -> np.ndarray:
        c, a, b, t = self._eixos(idx)
        u = (np.arange(self.cols) - self.cols // 2) * PASSO_MM
        v = (np.arange(self.rows) - self.rows // 2) * PASSO_MM
        return (c + desloc * t)[None, None, :] + u[None, :, None] * a + v[:, None, None] * b

    def image(self, idx: int) -> FrameImage:
        hit = self._no_cache(idx)
        if hit is not None:
            return hit
        folhas = [self._amostrar(self._grade(idx, o)) for o in self._offsets()]
        return self._guardar(idx, _combinar(folhas, self.mode))

    def position(self, idx: int) -> np.ndarray:
        return self.centro(idx)

    # ---------------------------------------------------------- a luz no corte
    def medir(self, idx: int, limiar: float | None = None) -> dict | None:
        """A luz contrastada que contém o centro do corte: diâmetros (máximo, mínimo, pela área) e área.
        None se o centro não está numa luz (fora do vaso, vaso sem contraste)."""
        from ipe.imaging.estruturas import rotular
        px = self._amostrar(self._grade(idx))
        h, w = px.shape
        cy, cx = h // 2, w // 2
        r = max(2, int(1.5 / PASSO_MM))
        hu_c = float(np.median(px[cy - r:cy + r + 1, cx - r:cx + r + 1]))
        lim = float(limiar) if limiar is not None else max(LIMIAR_LUZ_HU, 0.5 * hu_c)
        m = px >= lim
        if not m.any():
            return None
        rot, _n = rotular(m)
        c = rot[cy, cx]
        if c == 0:
            jan = rot[cy - r:cy + r + 1, cx - r:cx + r + 1]
            vals = jan[jan > 0]
            if not len(vals):
                return None
            c = int(np.bincount(vals).argmax())
        luz = rot == c
        if luz[0, :].any() or luz[-1, :].any() or luz[:, 0].any() or luz[:, -1].any():
            borda = True
        else:
            borda = False
        yy, xx = np.nonzero(luz)
        xa, xb = (xx - cx) * PASSO_MM, (yy - cy) * PASSO_MM
        larg = []
        for th in np.radians(np.arange(0, 180, 5)):
            pr = xa * np.cos(th) + xb * np.sin(th)
            larg.append(float(pr.max() - pr.min() + PASSO_MM))
        larg = np.array(larg)
        area = float(luz.sum() * PASSO_MM ** 2)
        return {"dmax": float(larg.max()), "dmin": float(larg.min()), "deq": float(2 * np.sqrt(area / np.pi)),
                "area": area, "hu": float(px[luz].mean()), "limiar": lim, "borda": borda,
                "s_mm": self.distancia_mm(idx), "mascara": luz}


def estenose(no_ponto: dict, referencia: dict) -> dict | None:
    """Estenose do ponto contra a referência: por diâmetro (mínimo e pela área) e por área, em %."""
    if not no_ponto or not referencia or referencia["deq"] <= 0:
        return None
    return {"diametro": 100.0 * (1 - no_ponto["dmin"] / max(referencia["dmin"], 1e-6)),
            "diametro_eq": 100.0 * (1 - no_ponto["deq"] / referencia["deq"]),
            "area": 100.0 * (1 - no_ponto["area"] / max(referencia["area"], 1e-6))}


def perfil(cortes: CortesDoVaso, a_cada: int = 1) -> list[tuple[float, float | None]]:
    """(distância em mm, diâmetro pela área) ao longo do vaso — None onde não achou a luz."""
    out = []
    for k in range(0, cortes.n, a_cada):
        m = cortes.medir(k)
        out.append((cortes.distancia_mm(k), None if m is None or m["borda"] else m["deq"]))
    return out


def recentrar_na_luz(vaso: Vaso, vol: Volume, voltas: int = 2, passo_mm: float = 2.0) -> Vaso:
    """Leva a linha ao centro da luz contrastada em cada corte (a linha da máscara foge do meio nas pontas e nas
    curvas). Onde o corte não acha luz, o ponto fica onde estava."""
    v = vaso
    for _ in range(voltas):
        ct = CortesDoVaso(v, vol, campo_mm=30.0)
        a_cada = max(1, int(round(passo_mm / CORTE_MM)))
        novos = []
        for k in range(0, ct.n, a_cada):
            c = ct.centro(k)
            m = ct.medir(k)
            if m is not None and not m["borda"]:
                yy, xx = np.nonzero(m["mascara"])
                novos.append(ct.ponto3d(k, float(xx.mean()), float(yy.mean())))
            else:
                novos.append(c)
        if ct.n - 1 not in range(0, ct.n, a_cada):
            novos.append(ct.centro(ct.n - 1))
        if len(novos) < 3:
            return v
        v = Vaso(v.nome, np.array(novos), v.origem)
    return v
