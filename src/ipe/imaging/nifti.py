"""NIfTI-1 (.nii e .nii.gz) sem dependências: gravar e ler volumes e mapas de rótulos (0.100.179).

Para que serve:
- **exportar para treinar IA** (formato do nnU-Net: `caso_0000.nii.gz` + `caso.nii.gz`);
- **modelos externos**: o Ipê entrega a série em NIfTI e lê de volta a máscara que o modelo devolve.

O NIfTI guarda o paciente em **RAS**; o DICOM (e o `Volume` do Ipê) em **LPS**: a troca é só o sinal de x e y.
Os dados vão na ordem do NIfTI (i mais rápido, depois j, depois k), que é exatamente a ordem em memória de um
array NumPy `(k, j, i)` em ordem C — por isso não há transposição nenhuma ao gravar nem ao ler.

Sem Qt e sem nibabel (o nibabel só existe no ambiente das segmentações).
"""
from __future__ import annotations

import gzip
import math
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

#: código do NIfTI -> tipo NumPy
_TIPOS = {2: np.uint8, 4: np.int16, 8: np.int32, 16: np.float32, 64: np.float64, 256: np.int8, 512: np.uint16,
          768: np.uint32, 1024: np.int64, 1280: np.uint64}
_CODIGOS = {np.dtype(v).str[1:]: k for k, v in _TIPOS.items()}
LPS_RAS = np.diag([-1.0, -1.0, 1.0, 1.0])
#: maior arquivo que o Ipê aceita ler (descompactado), para não travar com um arquivo errado
MAX_BYTES = 4 * 1024 ** 3


class NiftiError(ValueError):
    """O arquivo não é um NIfTI-1 que o Ipê saiba ler."""


@dataclass
class Imagem:
    dados: np.ndarray          # (k, j, i)
    afim: np.ndarray           # 4x4, RAS (como no arquivo)

    @property
    def origem_lps(self) -> np.ndarray:
        return (LPS_RAS @ self.afim)[:3, 3]

    @property
    def matriz_lps(self) -> np.ndarray:
        """3x3: colunas = passo em i, j, k (mm, LPS)."""
        return (LPS_RAS @ self.afim)[:3, :3]


# ------------------------------------------------------------------ geometria
def afim_do_volume(vol) -> np.ndarray:
    """Matriz afim RAS de um `Volume` do Ipê (o mesmo que `totalseg.afim_ras`)."""
    m = np.eye(4)
    m[:3, 0] = np.asarray(vol.row_dir, float) * float(vol.dx)
    m[:3, 1] = np.asarray(vol.col_dir, float) * float(vol.dy)
    m[:3, 2] = np.asarray(vol.slice_vec, float)
    m[:3, 3] = np.asarray(vol.origin, float)
    return LPS_RAS @ m


def afim_2d(posicao, orientacao, espacamento) -> np.ndarray:
    """Afim de uma imagem só (um corte): posição do pixel (0,0), orientação (6) e (linha, coluna) mm."""
    m = np.eye(4)
    if orientacao is None or posicao is None:
        rs, cs = espacamento or (1.0, 1.0)
        m[0, 0], m[1, 1] = float(cs), float(rs)
        return LPS_RAS @ m
    o = np.asarray(orientacao, float)
    rs, cs = (float(x) for x in (espacamento or (1.0, 1.0)))
    n = np.cross(o[:3], o[3:])
    m[:3, 0], m[:3, 1], m[:3, 2] = o[:3] * cs, o[3:] * rs, n * max(rs, cs)
    m[:3, 3] = np.asarray(posicao, float)
    return LPS_RAS @ m


def _quaternio(afim: np.ndarray) -> tuple[float, float, float, float, np.ndarray]:
    """(b, c, d, qfac, passos) da parte de rotação (algoritmo do nifti1_io, mat44_to_quatern)."""
    r = np.array(afim[:3, :3], float)
    passos = np.linalg.norm(r, axis=0)
    passos[passos == 0] = 1.0
    r = r / passos
    qfac = 1.0
    if np.linalg.det(r) < 0:
        qfac = -1.0
        r[:, 2] = -r[:, 2]
    # ortonormaliza (um volume com cortes oblíquos pode ter um leve cisalhamento: a sform guarda o exato)
    u, _s, vt = np.linalg.svd(r)
    r = u @ vt
    a = 1.0 + r[0, 0] + r[1, 1] + r[2, 2]
    if a > 0.5:
        a = 0.5 * math.sqrt(a)
        b = 0.25 * (r[2, 1] - r[1, 2]) / a
        c = 0.25 * (r[0, 2] - r[2, 0]) / a
        d = 0.25 * (r[1, 0] - r[0, 1]) / a
    else:
        xd, yd, zd = 1.0 + r[0, 0] - (r[1, 1] + r[2, 2]), 1.0 + r[1, 1] - (r[0, 0] + r[2, 2]), \
            1.0 + r[2, 2] - (r[0, 0] + r[1, 1])
        if xd > 1.0:
            b = 0.5 * math.sqrt(xd)
            c = 0.25 * (r[0, 1] + r[1, 0]) / b
            d = 0.25 * (r[0, 2] + r[2, 0]) / b
            a = 0.25 * (r[2, 1] - r[1, 2]) / b
        elif yd > 1.0:
            c = 0.5 * math.sqrt(yd)
            b = 0.25 * (r[0, 1] + r[1, 0]) / c
            d = 0.25 * (r[1, 2] + r[2, 1]) / c
            a = 0.25 * (r[0, 2] - r[2, 0]) / c
        else:
            d = 0.5 * math.sqrt(max(zd, 0.0))
            d = d or 1e-12
            b = 0.25 * (r[0, 2] + r[2, 0]) / d
            c = 0.25 * (r[1, 2] + r[2, 1]) / d
            a = 0.25 * (r[1, 0] - r[0, 1]) / d
        if a < 0:
            b, c, d = -b, -c, -d
    return float(b), float(c), float(d), qfac, passos


def _de_quaternio(b, c, d, qfac, pixdim, offset) -> np.ndarray:
    a = 1.0 - (b * b + c * c + d * d)
    a = math.sqrt(a) if a > 1e-7 else 0.0
    r = np.array([[a * a + b * b - c * c - d * d, 2 * (b * c - a * d), 2 * (b * d + a * c)],
                  [2 * (b * c + a * d), a * a + c * c - b * b - d * d, 2 * (c * d - a * b)],
                  [2 * (b * d - a * c), 2 * (c * d + a * b), a * a + d * d - c * c - b * b]])
    z = np.array([pixdim[1] or 1.0, pixdim[2] or 1.0, (pixdim[3] or 1.0) * (qfac if qfac in (-1.0, 1.0) else 1.0)])
    m = np.eye(4)
    m[:3, :3] = r * z
    m[:3, 3] = offset
    return m


# ------------------------------------------------------------------ gravar
def gravar(caminho, dados: np.ndarray, afim: np.ndarray, descricao: str = "Ipe") -> Path:
    """Grava `dados` (k, j, i) — ou (j, i) para uma imagem só — com a afim RAS. `.gz` no fim comprime."""
    caminho = Path(caminho)
    arr = np.asarray(dados)
    if arr.dtype == bool:
        arr = arr.astype(np.uint8)
    if arr.dtype.str[1:] not in _CODIGOS:
        arr = arr.astype(np.float32)
    arr = np.ascontiguousarray(arr.astype(arr.dtype.newbyteorder("<"), copy=False))
    forma = arr.shape[::-1]                      # (i, j, k)
    if len(forma) > 7 or not forma:
        raise NiftiError("dimensões demais")
    afim = np.asarray(afim, float)
    b, c, d, qfac, passos = _quaternio(afim)
    dim = [len(forma), *forma] + [1] * (7 - len(forma))
    pixdim = [qfac, *[float(x) for x in passos], *[1.0] * 4]
    if len(forma) == 2:
        pixdim[3] = 1.0
    codigo = _CODIGOS[arr.dtype.str[1:]]
    cab = bytearray(352)
    struct.pack_into("<i", cab, 0, 348)
    cab[38] = ord("r")
    struct.pack_into("<8h", cab, 40, *dim)
    struct.pack_into("<hhh", cab, 70, codigo, arr.dtype.itemsize * 8, 0)
    struct.pack_into("<8f", cab, 76, *pixdim)
    struct.pack_into("<fff", cab, 108, 352.0, 1.0, 0.0)
    cab[123] = 2 | 8                             # mm e segundos
    if np.issubdtype(arr.dtype, np.integer) and arr.size:
        struct.pack_into("<ff", cab, 124, float(arr.max()), float(arr.min()))
    desc = descricao.encode("ascii", "replace")[:79]
    cab[148:148 + len(desc)] = desc
    struct.pack_into("<hh", cab, 252, 1, 1)      # qform e sform: coordenadas do scanner
    struct.pack_into("<6f", cab, 256, b, c, d, *(float(x) for x in afim[:3, 3]))
    for n in range(3):
        struct.pack_into("<4f", cab, 280 + 16 * n, *(float(x) for x in afim[n]))
    cab[344:348] = b"n+1\0"
    caminho.parent.mkdir(parents=True, exist_ok=True)
    abrir = gzip.open if caminho.name.lower().endswith(".gz") else open
    with abrir(caminho, "wb") as f:
        f.write(bytes(cab))
        f.write(arr.tobytes(order="C"))
    return caminho


def gravar_volume(caminho, vol, dados: np.ndarray | None = None, descricao: str = "Ipe") -> Path:
    """O volume (ou um mapa de rótulos na mesma grade) de um `Volume` do Ipê."""
    return gravar(caminho, vol.data if dados is None else dados, afim_do_volume(vol), descricao)


# ------------------------------------------------------------------ ler
def ler(caminho) -> Imagem:
    caminho = Path(caminho)
    try:
        with open(caminho, "rb") as f:
            inicio = f.read(2)
        abrir = gzip.open if inicio == b"\x1f\x8b" else open
        with abrir(caminho, "rb") as f:
            cab = f.read(348)
            if len(cab) < 348:
                raise NiftiError("arquivo curto demais para ser NIfTI")
            fim = "<" if struct.unpack_from("<i", cab, 0)[0] == 348 else ">"
            if struct.unpack_from(fim + "i", cab, 0)[0] != 348:
                if struct.unpack_from("<i", cab, 0)[0] == 540 or struct.unpack_from(">i", cab, 0)[0] == 540:
                    raise NiftiError("NIfTI-2 ainda não é aceito: grave como NIfTI-1")
                raise NiftiError("não é um arquivo NIfTI-1")
            dim = struct.unpack_from(fim + "8h", cab, 40)
            codigo = struct.unpack_from(fim + "h", cab, 70)[0]
            pixdim = struct.unpack_from(fim + "8f", cab, 76)
            vox_offset, slope, inter = struct.unpack_from(fim + "fff", cab, 108)
            qform, sform = struct.unpack_from(fim + "hh", cab, 252)
            qb, qc, qd, ox, oy, oz = struct.unpack_from(fim + "6f", cab, 256)
            srow = [struct.unpack_from(fim + "4f", cab, 280 + 16 * n) for n in range(3)]
            tipo = _TIPOS.get(int(codigo))
            if tipo is None:
                raise NiftiError(f"tipo de dado {codigo} não aceito")
            nd = int(dim[0])
            if nd < 1 or nd > 7:
                raise NiftiError("dimensões inválidas")
            forma = [max(1, int(x)) for x in dim[1:nd + 1]]
            dt = np.dtype(tipo).newbyteorder(fim)
            n = int(np.prod(forma)) * dt.itemsize
            if n > MAX_BYTES:
                raise NiftiError("volume grande demais")
            pular = int(vox_offset) - 348
            if pular < 0:
                raise NiftiError("cabeçalho NIfTI inválido (vox_offset)")
            if pular:
                f.read(pular)
            bruto = f.read(n)
    except (OSError, EOFError, struct.error) as e:
        raise NiftiError(f"não consegui ler o NIfTI: {e}") from e
    if len(bruto) < n:
        raise NiftiError("o arquivo NIfTI está incompleto")
    arr = np.frombuffer(bruto[:n], dt).reshape(forma[::-1])
    # 4D ou mais: o primeiro volume
    while arr.ndim > 3:
        arr = arr[0]
    if arr.ndim == 2:
        arr = arr[None]
    elif arr.ndim == 1:
        arr = arr[None, None]
    arr = arr.astype(dt.newbyteorder("="))
    if slope not in (0.0, 1.0) or inter not in (0.0,):
        if slope and math.isfinite(slope):
            arr = arr.astype(np.float32) * float(slope) + float(inter or 0.0)
    if sform > 0:
        afim = np.eye(4)
        afim[:3] = np.array(srow, float)
    elif qform > 0:
        afim = _de_quaternio(qb, qc, qd, pixdim[0], pixdim, (ox, oy, oz))
    else:
        afim = np.diag([pixdim[1] or 1.0, pixdim[2] or 1.0, pixdim[3] or 1.0, 1.0])
    return Imagem(np.ascontiguousarray(arr), afim)


# ------------------------------------------------------------------ levar para a grade de uma série
def mesma_grade(img: Imagem, vol, tol_mm: float = 0.05) -> bool:
    if tuple(img.dados.shape) != tuple(vol.data.shape):
        return False
    a, b = img.afim, afim_do_volume(vol)
    return bool(np.allclose(a[:3, :3], b[:3, :3], atol=1e-3) and np.allclose(a[:3, 3], b[:3, 3], atol=tol_mm))


def na_grade(img: Imagem, vol, progresso=None) -> np.ndarray:
    """O mapa de rótulos `img` na grade do `Volume` (vizinho mais próximo), como inteiros (k, j, i).
    Na mesma grade, devolve os dados como estão."""
    if mesma_grade(img, vol):
        return np.asarray(img.dados)
    src = np.asarray(img.dados)
    o_s, m_s = img.origem_lps, img.matriz_lps
    inv = np.linalg.inv(m_s)
    nz, ny, nx = vol.data.shape
    mz, my, mx = src.shape
    out = np.zeros((nz, ny, nx), src.dtype if np.issubdtype(src.dtype, np.integer) else np.int32)
    J, I = np.meshgrid(np.arange(ny, dtype=float), np.arange(nx, dtype=float), indexing="ij")
    M = vol.matrix()
    for k in range(nz):
        pts = vol.origin + np.stack([I.ravel(), J.ravel(), np.full(I.size, float(k))], axis=1) @ M.T
        q = np.rint((pts - o_s) @ inv.T).astype(np.int64)
        ok = (q[:, 0] >= 0) & (q[:, 0] < mx) & (q[:, 1] >= 0) & (q[:, 1] < my) & (q[:, 2] >= 0) & (q[:, 2] < mz)
        v = np.zeros(len(q), out.dtype)
        v[ok] = np.rint(src[q[ok, 2], q[ok, 1], q[ok, 0]]).astype(out.dtype)
        out[k] = v.reshape(I.shape)
        if progresso is not None:
            progresso(k + 1, nz)
    return out
