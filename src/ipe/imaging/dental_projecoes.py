"""Odontologia, etapa 2 do pacote (0.100.173): panorâmica sintética e telerradiografia (ceph) lateral a partir
do volume. Cálculo puro, sem Qt.

Ambas são projeções que imitam a radiografia: o que atenua mais (osso, dente, metal) fica claro. Soma-se, ao
longo de cada raio, o quanto cada amostra passa do ar (valor − limiar do ar, só a parte positiva) e mapeia-se a
soma em cinza com uma curva de exposição (1 − e^(−s/s₀)), com s₀ tirado do próprio exame.

- **Panorâmica sintética:** os raios atravessam a faixa focal da arcada (perpendiculares a ela, do lingual ao
  vestibular), como na panorâmica convencional. Faixa padrão de 20 mm (10 mm para cada lado).
- **Ceph lateral:** os raios atravessam a cabeça da direita para a esquerda do paciente; a imagem fica com o
  perfil olhando para a direita da tela (convenção da telerradiografia), superior em cima, pixels quadrados.
  Aceita por ele em 04/12/2026, mesmo sendo a técnica do DRR (que estava fora).
"""
from __future__ import annotations

import numpy as np

from ipe.imaging.dental_regioes import limiares_globais
from ipe.imaging.volume import sample_trilinear

FAIXA_PAN_MM = 20.0


def _exposicao(soma: np.ndarray) -> np.ndarray:
    """Soma de atenuação → cinza 0–255 (radiografia: atenua mais, mais claro)."""
    s = np.asarray(soma, np.float64)
    pos = s[s > 0]
    if pos.size == 0:
        return np.zeros(s.shape, np.uint8)
    s0 = float(np.percentile(pos, 75)) or float(pos.mean()) or 1.0
    img = 1.0 - np.exp(-s / s0)
    hi = float(np.percentile(img, 99.7)) or 1.0
    return (np.clip(img / hi, 0, 1) * 255).astype(np.uint8)


def panoramica_sintetica(arco, faixa_mm: float = FAIXA_PAN_MM, t_ar: float | None = None) -> dict:
    """A panorâmica que imita a radiografia: soma pela faixa focal da arcada. {"img" uint8 (linhas, colunas),
    "espacamento" (mm/pixel, linhas e colunas iguais ao passo da arcada)}."""
    if t_ar is None:
        t_ar, _ = limiares_globais(arco.vol.data)
    passo = arco.step
    altura = arco.pan_altura_mm
    rows = int(altura / passo) | 1
    z = (rows // 2 - np.arange(rows)) * passo
    offs = np.arange(-faixa_mm / 2, faixa_mm / 2 + 1e-9, passo)
    soma = np.zeros((rows, len(arco.path)), np.float64)
    for o in offs:
        P = (arco.path + o * arco.out)[None, :, :] + z[:, None, None] * arco.up[None, None, :]
        v = arco.amostrar(P)
        soma += np.clip(v - t_ar, 0, None) * passo
    return {"img": _exposicao(soma), "espacamento": (passo, passo), "faixa_mm": faixa_mm}


def _redimensionar(img: np.ndarray, fy: float, fx: float) -> np.ndarray:
    """Bilinear simples (sem SciPy) para deixar o pixel quadrado."""
    h, w = img.shape
    nh, nw = max(1, int(round(h * fy))), max(1, int(round(w * fx)))
    ys = np.linspace(0, h - 1, nh)
    xs = np.linspace(0, w - 1, nw)
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    y1, x1 = np.minimum(y0 + 1, h - 1), np.minimum(x0 + 1, w - 1)
    wy, wx = (ys - y0)[:, None], (xs - x0)[None, :]
    a = img[y0][:, x0] * (1 - wx) + img[y0][:, x1] * wx
    b = img[y1][:, x0] * (1 - wx) + img[y1][:, x1] * wx
    return a * (1 - wy) + b * wy


def ceph_lateral(vol, t_ar: float | None = None) -> dict:
    """Telerradiografia lateral sintética: soma do volume da direita para a esquerda do paciente.

    Usa o eixo do volume mais alinhado com o x do paciente (CBCT e TC de face vêm em axial); a imagem sai com
    superior em cima, a face à direita da tela e pixels quadrados. {"img", "espacamento", "eixo"}."""
    data = np.asarray(vol.data)
    if t_ar is None:
        t_ar, _ = limiares_globais(data)
    M = vol.matrix()                                     # colunas: passo em i, j, k (mm)
    dirs = M / (np.linalg.norm(M, axis=0, keepdims=True) + 1e-12)
    # eixos do array: data[k, j, i] → eixo 2 = i, 1 = j, 0 = k
    eixo_vol = int(np.argmax(np.abs(dirs[0])))           # 0 = i, 1 = j, 2 = k: o mais alinhado com x
    if abs(dirs[0, eixo_vol]) < 0.7:
        raise ValueError("O volume não está alinhado com a cabeça (corte axial, coronal ou sagital) para a "
                         "projeção lateral.")
    eixo_arr = 2 - eixo_vol
    passo_x = float(np.linalg.norm(M[:, eixo_vol]))
    soma = None                                         # fatia a fatia: um CBCT de 600³ não cabe inteiro em float
    for n in range(data.shape[eixo_arr]):
        f = np.clip(np.take(data, n, axis=eixo_arr).astype(np.float32) - t_ar, 0, None)
        soma = f if soma is None else soma + f
    soma = soma * passo_x
    restantes = [e for e in (0, 1, 2) if e != eixo_vol]   # eixos do volume que sobraram (i/j/k)
    # qual dos dois é o vertical (z do paciente) e qual o AP (y)?
    vz = [abs(dirs[2, e]) for e in restantes]
    e_vert = restantes[int(np.argmax(vz))]
    e_ap = restantes[1 - int(np.argmax(vz))]
    # `soma` ficou com os eixos do array que sobraram; o eixo a do array é o eixo 2 − a do volume
    sobra = [a for a in (0, 1, 2) if a != eixo_arr]
    img = soma if 2 - sobra[0] == e_vert else soma.T                 # linhas = vertical, colunas = AP
    # superior em cima: as linhas devem descer em z
    if dirs[2, e_vert] > 0:
        img = img[::-1, :]
    # face (anterior = −y) à direita: as colunas devem ir de posterior (+y) para anterior (−y)
    if dirs[1, e_ap] > 0:
        img = img[:, ::-1]
    sv = float(np.linalg.norm(M[:, e_vert]))
    sa = float(np.linalg.norm(M[:, e_ap]))
    alvo = min(sv, sa)
    img = _redimensionar(img, sv / alvo, sa / alvo)
    return {"img": _exposicao(img), "espacamento": (alvo, alvo), "eixo": "ijk"[eixo_vol]}
