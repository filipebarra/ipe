"""Arcada dentária (0.100.164): panorâmica e cortes transversais ao longo da arcada, como no i-CAT Vision.

A arcada é traçada sobre um corte axial (poucos pontos). Daí saem:
- a **panorâmica**: folha vertical que segue a arcada; rolar move a folha para vestibular/lingual (±20 mm);
- os **cortes transversais**: um a cada 1 mm ao longo da arcada, perpendiculares a ela. O corte 0 é a linha
  média (o ápice da arcada, os incisivos); lado direito do paciente = números
  negativos, lado esquerdo = positivos (como o i-CAT). Vestibular fica à esquerda da imagem.

Tudo em coordenadas do paciente (mm, LPS: +x esquerda, +y posterior, +z superior). Os dois planos têm o mesmo
"contrato" do `CurvedPlane` (n, image, frames, set_slab…), então entram nos quadros como o MPR curvo.
"""
from __future__ import annotations

from collections import OrderedDict

import numpy as np

from ipe.imaging.curved import smooth_path
from ipe.imaging.series import Frame, FrameImage
from ipe.imaging.volume import Volume, VolumeError, sample_trilinear


class Arcada:
    """Geometria da arcada: caminho fino, tangentes horizontais, normais para vestibular, linha média."""

    CS_STEP = 1.0                     # mm entre cortes transversais
    RAIO_CANAL = 1.5                  # mm, tubo do canal mandibular quando o usuário não mexeu

    def __init__(self, vol: Volume, points, up=(0.0, 0.0, 1.0), pitch: float = 0.0, roll: float = 0.0):
        self.vol = vol
        self.step = max(min(vol.dx, vol.dy, vol.dz), 0.25)
        pts = np.asarray(points, float)
        if len(pts) < 3:
            raise VolumeError("Marque pelo menos 3 pontos para a arcada (do último molar de um lado ao do outro).")
        up = np.asarray(up, float)
        up = up / (np.linalg.norm(up) + 1e-12)
        if up[2] < 0:
            up = -up
        # reorientação (plano oclusal): inclina o "para cima" em torno do eixo direita–esquerda (pitch) e do
        # antero-posterior (roll), em graus; o volume não é reamostrado — só os cortes seguem a nova vertical
        if pitch or roll:
            a, b = np.radians(pitch), np.radians(roll)
            rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
            ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
            up = ry @ rx @ up
            up /= np.linalg.norm(up)
        self.pitch, self.roll = float(pitch), float(roll)
        self.up = up
        path = smooth_path(pts, self.step)
        if path[-1, 0] < path[0, 0]:      # sempre da direita do paciente (x−) para a esquerda (x+)
            path = path[::-1].copy()
        self.path = path
        tang = np.gradient(path, axis=0)
        tang -= (tang @ up)[:, None] * up[None, :]        # tangente horizontal
        tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-9
        out = np.cross(tang, up)
        out /= np.linalg.norm(out, axis=1, keepdims=True) + 1e-9
        centro = path.mean(axis=0)
        if float(np.mean(np.einsum("ij,ij->i", out, path - centro))) < 0:
            out = -out                                    # para fora da arcada = vestibular
        self.tang, self.out = tang, out
        # linha média = o ápice da arcada em relação à corda (do último molar de um lado ao do outro): os incisivos
        corda = path[-1] - path[0]
        corda -= (corda @ up) * up
        corda /= np.linalg.norm(corda) + 1e-9
        rel = path - path[0]
        rel -= (rel @ up)[:, None] * up[None, :]
        d = np.linalg.norm(rel - (rel @ corda)[:, None] * corda[None, :], axis=1)
        self.i_med = int(np.argmax(d))                    # 
        self.seg = np.linalg.norm(np.diff(path, axis=0), axis=1)
        self.s = np.concatenate([[0.0], np.cumsum(self.seg)])
        self.length_mm = float(self.s[-1])
        self.s_med = float(self.s[self.i_med])
        # cortes transversais: de −k_min a +k_max milímetros em volta da linha média
        self.k_min = int(np.floor(self.s_med / self.CS_STEP))
        self.k_max = int(np.floor((self.length_mm - self.s_med) / self.CS_STEP))
        self.minv = np.linalg.inv(vol.matrix())
        self.canais: dict[str, np.ndarray] = {}      # "D" / "E": caminho 3D do canal mandibular (mm)
        self.canal_raio: dict[str, float] = {}       # raio do tubo (mm) por lado; padrão RAIO_CANAL
        self.canais_visiveis: dict[str, bool] = {"D": True, "E": True}
        self.implantes: list = []                    # `dental_canal.Implante`
        self.riscos: list = []                       # 0.100.170: [{"nome", "pt" (mm), "raio"}] — forame mentual, alça, canal incisivo, assoalho do seio
        self.dentes: dict = {}                       # 0.100.174: FDI numerado pela arcada {número: {"s": mm}}
        self.pan_altura_mm = 70.0                    # altura da panorâmica
        self.pan_alcance_mm = 20                     # a folha anda ±alcance mm para vestibular/lingual

    def herdar(self, outro: "Arcada") -> None:
        """Leva canais, implantes e ajustes de uma arcada para esta (reorientar não os perde: são 3D)."""
        self.canais = dict(outro.canais)
        self.canal_raio = dict(outro.canal_raio)
        self.canais_visiveis = dict(outro.canais_visiveis)
        self.implantes = list(outro.implantes)
        self.riscos = [dict(r) for r in outro.riscos]
        self.pan_altura_mm, self.pan_alcance_mm = outro.pan_altura_mm, outro.pan_alcance_mm
        self.dentes = dict(getattr(outro, "dentes", {}) or {})

    def extras_dict(self) -> dict:
        """O que se grava além dos pontos: canais, tubos, implantes e tamanho da panorâmica."""
        return {"canais": {k: np.asarray(v, float).round(3).tolist() for k, v in self.canais.items()},
                "raio": dict(self.canal_raio), "visiveis": dict(self.canais_visiveis),
                "implantes": [i.como_dict() for i in self.implantes],
                "riscos": [{"nome": r["nome"], "pt": np.asarray(r["pt"], float).round(3).tolist(), "raio": float(r["raio"])}
                           for r in self.riscos],
                "pan_altura": self.pan_altura_mm, "pan_alcance": self.pan_alcance_mm,
                "dentes": {k: {"s": round(float(v["s"]), 2)} for k, v in (getattr(self, "dentes", {}) or {}).items()}}

    def aplicar_extras(self, d: dict) -> None:
        from ipe.imaging.dental_canal import Implante
        if d.get("canais"):
            self.canais = {k: np.asarray(v, float) for k, v in d["canais"].items()}
        self.canal_raio = {k: float(v) for k, v in (d.get("raio") or {}).items()}
        self.canais_visiveis.update({k: bool(v) for k, v in (d.get("visiveis") or {}).items()})
        self.implantes = [Implante.de_dict(x) for x in (d.get("implantes") or [])]
        self.riscos = [{"nome": r["nome"], "pt": np.asarray(r["pt"], float), "raio": float(r.get("raio", 0.0))}
                       for r in (d.get("riscos") or [])]
        self.pan_altura_mm = float(d.get("pan_altura", self.pan_altura_mm))
        self.pan_alcance_mm = int(d.get("pan_alcance", self.pan_alcance_mm))
        self.dentes = {str(k): {"s": float(v["s"])} for k, v in (d.get("dentes") or {}).items()}

    def raio_do_canal(self, lado: str) -> float:
        return float(self.canal_raio.get(lado, self.RAIO_CANAL))

    def indice_no_caminho(self, k: int) -> int:
        """Posição no caminho fino do corte transversal número k (0 = linha média)."""
        alvo = self.s_med + k * self.CS_STEP
        return int(np.clip(np.searchsorted(self.s, alvo), 0, len(self.path) - 1))

    def lado_do_ponto(self, P) -> str:
        """\"D\" (direita do paciente) ou \"E\": de que lado da linha média está o ponto."""
        return "D" if float(np.asarray(P, float)[0]) < float(self.path[self.i_med][0]) else "E"

    def amostrar(self, P: np.ndarray) -> np.ndarray:
        vmin = float(self.vol.data.min())
        f = sample_trilinear(self.vol.data, ((P - self.vol.origin) @ self.minv.T).astype(np.float32))
        return np.where(np.isnan(f), vmin, f).astype(np.float32)

    def combinar(self, folhas, mode: str) -> np.ndarray:
        acc, n = None, 0
        for f in folhas:
            n += 1
            if acc is None:
                acc = f
            elif mode == "mip":
                np.maximum(acc, f, out=acc)
            elif mode == "minip":
                np.minimum(acc, f, out=acc)
            else:
                acc += f
        return acc if mode in ("mip", "minip") or n <= 1 else acc / n

    def coluna_mais_proxima(self, P: np.ndarray) -> int:
        """Ponto do caminho (coluna da panorâmica) mais perto de P, medido na horizontal."""
        rel = self.path - np.asarray(P, float)
        rel -= (rel @ self.up)[:, None] * self.up[None, :]
        return int(np.argmin(np.einsum("ij,ij->i", rel, rel)))

    def cabecalho(self, slab_mm: float) -> dict:
        h = {"SliceThickness": f"{max(slab_mm, self.step):.2f}"}
        if self.vol.monochrome1:
            h["_monochrome1"] = "1"
        return h


class _PlanoBase:
    supports_slab = True
    image_type = ["DERIVED", "SECONDARY", "MPR", "CURVED"]

    def _inicio(self, arco: Arcada, cache_slices: int = 12) -> None:
        self.arco, self.vol = arco, arco.vol
        self.step = arco.step
        self.row_spacing = self.col_spacing = arco.step
        self.slab_mm, self.mode = 0.0, "avg"
        self._cache: OrderedDict[int, FrameImage] = OrderedDict()
        self._cache_n = cache_slices
        self.orientation = np.concatenate([arco.tang[0], arco.up])

    def set_slab(self, slab_mm: float, mode: str = "avg") -> None:
        if (float(slab_mm), mode) != (self.slab_mm, self.mode):
            self.slab_mm, self.mode = float(slab_mm), mode
            self._cache.clear()

    def _guardar(self, idx: int, px: np.ndarray) -> FrameImage:
        img = FrameImage(px, False, self.vol.window, (self.step, self.step), "PixelSpacing", "MONOCHROME2",
                         self.arco.cabecalho(self.slab_mm))
        self._cache[idx] = img
        while len(self._cache) > self._cache_n:
            self._cache.popitem(last=False)
        return img

    def _no_cache(self, idx: int):
        if idx in self._cache:
            self._cache.move_to_end(idx)
            return self._cache[idx]
        return None

    def position(self, idx: int) -> np.ndarray:
        return self.arco.path[0]

    def index_for_point(self, _p) -> int:
        return getattr(self, "idx0", 0)

    def frames(self) -> list[Frame]:
        # sem posição/orientação: o corte não é plano (sem linhas de referência nem sincronização automática)
        return [Frame(path=self.vol.source_path, frame_index=k, sop_uid="", instance_number=k + 1,
                      provider=self.image) for k in range(self.n)]

    def _offsets_da_espessura(self) -> np.ndarray:
        if self.slab_mm <= 0:
            return np.array([0.0])
        m = int(min(60, max(2, round(self.slab_mm / self.step) + 1)))
        return np.linspace(-self.slab_mm / 2, self.slab_mm / 2, m)


class PanoramicaArcada(_PlanoBase):
    """Panorâmica: colunas = ao longo da arcada (direita do paciente à esquerda da tela), linhas = altura.
    Rolar move a folha para vestibular (+) ou lingual (−)."""

    DEPTH = 20                       # mm para cada lado

    def __init__(self, arco: Arcada, height_mm: float | None = None):
        self._inicio(arco)
        self.DEPTH = int(arco.pan_alcance_mm)
        height_mm = arco.pan_altura_mm if height_mm is None else height_mm
        self.n = 2 * self.DEPTH + 1
        self.idx0 = self.DEPTH
        self.step_mm = 1.0
        self.rows = int(height_mm / arco.step) | 1
        self.cols = len(arco.path)
        self.name = "Panorâmica"
        self.label = "Panorâmica"
        self.axis = f"pan-{abs(hash(np.round(arco.path[::8], 1).tobytes())) % 1_000_000}"

    @property
    def length_mm(self) -> float:
        return self.arco.length_mm

    def profundidade(self, idx: int) -> int:
        return idx - self.DEPTH

    def ponto3d(self, idx: int, u: float, v: float) -> np.ndarray:
        """Ponto do paciente (mm) sob o pixel (u = coluna, v = linha) da folha `idx`."""
        a = self.arco
        col = int(max(0, min(len(a.path) - 1, round(u))))
        z = (self.rows // 2 - v) * a.step
        return a.path[col] + self.profundidade(idx) * a.out[col] + z * a.up

    def projetar(self, P) -> tuple[float, float, float]:
        """(coluna, linha, profundidade em mm) de um ponto do paciente na panorâmica."""
        a = self.arco
        col = a.coluna_mais_proxima(P)
        rel = np.asarray(P, float) - a.path[col]
        return float(col), self.rows // 2 - float(rel @ a.up) / a.step, float(rel @ a.out[col])

    def image(self, idx: int) -> FrameImage:
        hit = self._no_cache(idx)
        if hit is not None:
            return hit
        a = self.arco
        d = self.profundidade(idx)
        base = a.path + d * a.out                                   # (cols, 3): a folha deslocada
        z = (self.rows // 2 - np.arange(self.rows)) * a.step         # topo = superior
        offs = self._offsets_da_espessura()
        folhas = []
        for o in offs:
            P = (base + o * a.out)[None, :, :] + z[:, None, None] * a.up[None, None, :]
            folhas.append(self.arco.amostrar(P))
        return self._guardar(idx, a.combinar(folhas, self.mode))


class CortesTransversais(_PlanoBase):
    """Cortes perpendiculares à arcada, um a cada 1 mm. O corte 0 é a linha média; direita do paciente = negativo."""

    def __init__(self, arco: Arcada, width_mm: float = 50.0, height_mm: float = 70.0):
        self._inicio(arco)
        self.n = arco.k_max + arco.k_min + 1
        self.idx0 = arco.k_min                       # índice do corte 0
        self.step_mm = 1.0
        self.rows = int(height_mm / arco.step) | 1
        self.cols = int(width_mm / arco.step) | 1
        self.name = "Corte transversal"
        self.label = "Cortes transversais"
        self.axis = f"cts-{abs(hash(np.round(arco.path[::8], 1).tobytes())) % 1_000_000}"
        self.length_mm = arco.length_mm

    def numero(self, idx: int) -> int:
        """Número do corte (0 = linha média; direita do paciente negativo)."""
        return idx - self.arco.k_min

    def centro(self, idx: int) -> np.ndarray:
        return self.arco.path[self.arco.indice_no_caminho(self.numero(idx))]

    def projetar(self, idx: int, P) -> tuple[float, float, float]:
        """(coluna, linha, distância ao plano em mm) de um ponto do paciente no corte `idx`."""
        a = self.arco
        i = a.indice_no_caminho(self.numero(idx))
        rel = np.asarray(P, float) - a.path[i]
        return (self.cols // 2 - float(rel @ a.out[i]) / a.step, self.rows // 2 - float(rel @ a.up) / a.step,
                float(rel @ a.tang[i]))

    def ponto3d(self, idx: int, u: float, v: float) -> np.ndarray:
        """Ponto do paciente (mm) sob o pixel (u = coluna, v = linha) do corte `idx`."""
        a = self.arco
        i = a.indice_no_caminho(self.numero(idx))
        return a.path[i] + (self.cols // 2 - u) * a.step * a.out[i] + (self.rows // 2 - v) * a.step * a.up

    def no_corte(self, idx: int, caminho, tol_mm: float = 1.5):
        """Onde o caminho (N,3) cruza o corte `idx`: (coluna, linha) ou None se passa longe (> tol_mm)."""
        caminho = np.asarray(caminho, float)
        pts = [self.projetar(idx, P) for P in caminho]
        along = np.array([q[2] for q in pts])
        for k in range(len(pts) - 1):
            if along[k] == 0 or along[k] * along[k + 1] < 0:
                t = 0.0 if along[k] == 0 else along[k] / (along[k] - along[k + 1])
                return (pts[k][0] + t * (pts[k + 1][0] - pts[k][0]), pts[k][1] + t * (pts[k + 1][1] - pts[k][1]))
        k = int(np.argmin(np.abs(along)))
        return (pts[k][0], pts[k][1]) if abs(along[k]) <= tol_mm else None

    def segmento(self, idx: int, meio_mm: float = 25.0) -> np.ndarray:
        """Os dois extremos do corte no plano axial (para desenhar no axial da arcada)."""
        i = self.arco.indice_no_caminho(self.numero(idx))
        c, o = self.arco.path[i], self.arco.out[i]
        return np.array([c + meio_mm * o, c - meio_mm * o])

    def image(self, idx: int) -> FrameImage:
        hit = self._no_cache(idx)
        if hit is not None:
            return hit
        a = self.arco
        i = a.indice_no_caminho(self.numero(idx))
        c, out, tg = a.path[i], a.out[i], a.tang[i]
        lat = (self.cols // 2 - np.arange(self.cols)) * a.step      # esquerda da imagem = vestibular
        z = (self.rows // 2 - np.arange(self.rows)) * a.step
        offs = self._offsets_da_espessura()
        folhas = []
        for o in offs:
            P = (c + o * tg)[None, None, :] + lat[None, :, None] * out[None, None, :] \
                + z[:, None, None] * a.up[None, None, :]
            folhas.append(self.arco.amostrar(P))
        return self._guardar(idx, a.combinar(folhas, self.mode))

    def position(self, idx: int) -> np.ndarray:
        return self.centro(idx)
