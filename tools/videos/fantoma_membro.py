"""Panorâmica dos membros inferiores em carga, sintética (0.100.179): um desenho, não é paciente.

Fêmur e tíbia dos dois lados, cabeça femoral, côndilos, platô e tálus, em pixels de 0,6 mm. O lado direito do
paciente (à esquerda da imagem) tem um leve varo, para o HKA dar um número que não é zero.

Uso: python tools/videos/fantoma_membro.py PASTA
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

LINHAS, COLUNAS, PX = 1600, 760, 0.6
#: pontos de cada perna (x, y) em pixels — usados também pelo gravador para clicar
PERNAS = {
    "D": {"quadril": (212, 150), "joelho": (238, 790), "tornozelo": (214, 1460)},
    "E": {"quadril": (548, 150), "joelho": (522, 790), "tornozelo": (540, 1460)},
}


def _osso(img, p0, p1, larg, valor):
    """Uma diáfise: o segmento p0–p1 com largura `larg` (px)."""
    yy, xx = np.mgrid[0:LINHAS, 0:COLUNAS].astype(np.float32)
    a, b = np.array(p0, float), np.array(p1, float)
    d = b - a
    t = np.clip(((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / float(d @ d), 0, 1)
    dist = np.hypot(xx - (a[0] + t * d[0]), yy - (a[1] + t * d[1]))
    img[dist < larg / 2] = np.maximum(img[dist < larg / 2], valor)
    cort = (dist < larg / 2) & (dist > larg / 2 - 6)
    img[cort] = np.maximum(img[cort], valor + 500)


def _elipse(img, c, rx, ry, valor):
    yy, xx = np.mgrid[0:LINHAS, 0:COLUNAS].astype(np.float32)
    m = ((xx - c[0]) / rx) ** 2 + ((yy - c[1]) / ry) ** 2 < 1
    img[m] = np.maximum(img[m], valor)


def imagem() -> np.ndarray:
    img = np.full((LINHAS, COLUNAS), 80.0, np.float32)
    yy, xx = np.mgrid[0:LINHAS, 0:COLUNAS].astype(np.float32)
    # partes moles das coxas e pernas
    for lado, p in PERNAS.items():
        for a, b, r in ((p["quadril"], p["joelho"], 95), (p["joelho"], p["tornozelo"], 70)):
            d = np.array(b, float) - np.array(a, float)
            t = np.clip(((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / float(d @ d), 0, 1)
            dist = np.hypot(xx - (a[0] + t * d[0]), yy - (a[1] + t * d[1]))
            img[dist < r] = np.maximum(img[dist < r], 600)
    # pelve
    _elipse(img, (380, 110), 300, 90, 700)
    _elipse(img, (380, 120), 120, 50, 80)
    for lado, p in PERNAS.items():
        q, j, t = p["quadril"], p["joelho"], p["tornozelo"]
        s = 1 if lado == "D" else -1
        _elipse(img, q, 30, 30, 1600)                                          # cabeça femoral
        colo = (q[0] + s * 45, q[1] + 45)
        _osso(img, q, colo, 34, 1500)                                          # colo
        _osso(img, colo, (j[0], j[1] - 30), 34, 1500)                          # diáfise do fêmur
        _elipse(img, (j[0] - 26, j[1] - 26), 30, 26, 1550)                     # côndilos
        _elipse(img, (j[0] + 26, j[1] - 26), 30, 26, 1550)
        _elipse(img, (j[0], j[1] + 22), 58, 16, 1500)                          # platô tibial
        _osso(img, (j[0], j[1] + 30), (t[0], t[1] - 20), 32, 1500)             # diáfise da tíbia
        _osso(img, (j[0] + s * -40, j[1] + 40), (t[0] + s * -36, t[1] - 10), 14, 1350)   # fíbula
        _elipse(img, (t[0], t[1] + 8), 34, 18, 1550)                           # tálus
    rng = np.random.default_rng(1)
    img += rng.normal(0, 25, img.shape).astype(np.float32)
    return np.clip(img, 0, 4095)


def gravar(pasta) -> Path:
    from pydicom.uid import generate_uid

    from ipe.core.sample_data import _base, _mono, _save
    pac = {"name": "EXEMPLO^Membros", "id": "EXMEMBRO1", "birth": "19800101", "sex": "M"}
    st = {"uid": generate_uid(), "date": "20261208", "accession": "EXORTO1",
          "description": "RX PANORAMICA DOS MEMBROS INFERIORES", "for": generate_uid()}
    se = {"uid": generate_uid(), "number": 1, "description": "AP em carga"}
    ds = _base("1.2.840.10008.5.1.4.1.1.1.1", pac, st, se, "DX")
    ds.PixelSpacing = [PX, PX]
    ds.ImagerPixelSpacing = [PX, PX]
    ds.WindowCenter, ds.WindowWidth = 1000, 2000
    ds.ViewPosition = "AP"
    ds.PatientOrientation = ["R", "F"]
    ds.InstanceNumber = 1
    _mono(ds, imagem().astype(np.uint16), signed=False)
    return _save(ds, Path(pasta))


if __name__ == "__main__":
    print(gravar(sys.argv[1]))
