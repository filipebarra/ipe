"""Tarja manual (0.100.178): retângulos pretos que escondem o texto gravado na imagem.

Pedido dele (08/12/2026), a partir do manual do MedDream ("Mask"). A tarja é uma anotação do banco
(`kind = "tarja"`, dois cantos em pixels da imagem). Na tela ela cobre a imagem; ao **sair** do programa
anonimizado (exportação anonimizada, pacote de casos, lista de casos) os pixels debaixo dela viram preto de verdade.

Escopo (`meta["escopo"]`): "serie" (padrão — o nome gravado costuma ficar no mesmo lugar em todas as imagens da série;
vale nas imagens do mesmo tamanho, `meta["tam"]` = (linhas, colunas)) ou "imagem" (só aquela imagem/quadro).

A anonimização não conhece o banco: o programa registra a fonte uma vez (`definir_fonte(repo)`), e `aplicar(ds)`
pergunta as tarjas da série do arquivo. Sem fonte (testes, ferramentas de linha de comando), não faz nada.

Sem Qt.
"""
from __future__ import annotations

import json
import logging
import time

log = logging.getLogger(__name__)

_FONTE = None
_CACHE: dict[str, tuple[float, list]] = {}
_VALIDADE_S = 20.0


def definir_fonte(repo) -> None:
    global _FONTE
    _FONTE = repo
    _CACHE.clear()


def _tarjas_da_serie(series_uid: str) -> list[dict]:
    if _FONTE is None or not series_uid:
        return []
    agora = time.monotonic()
    c = _CACHE.get(series_uid)
    if c is not None and agora - c[0] < _VALIDADE_S:
        return c[1]
    try:
        out = de_registros(_FONTE.annotations_for_series([series_uid]))
    except Exception:  # noqa: BLE001 — sem banco, sai sem tarja (e diz no registro)
        log.warning("não consegui ler as tarjas da série %s", series_uid, exc_info=True)
        return []
    _CACHE[series_uid] = (agora, out)
    return out


def de_registros(registros) -> list[dict]:
    """As tarjas de uma lista de registros de anotação do banco (as outras anotações são ignoradas)."""
    out = []
    for r in registros or []:
        if r.get("kind") != "tarja":
            continue
        try:
            d = json.loads(r.get("data") or "{}")
        except ValueError:
            continue
        pts = d.get("points") or []
        if len(pts) < 2:
            continue
        meta = d.get("meta") or {}
        out.append({"sop": r.get("sop_uid", ""), "frame": int(r.get("frame_index", 0) or 0),
                    "pts": [tuple(map(float, p[:2])) for p in pts[:2]],
                    "escopo": meta.get("escopo", "serie"), "tam": tuple(meta.get("tam") or ())})
    return out


def retangulos(tarjas: list[dict], sop: str, rows: int, cols: int, n_quadros: int) -> dict[int, list]:
    """{quadro: [(x0, y0, x1, y1) inteiros, dentro da imagem]} das tarjas que valem para este arquivo."""
    out: dict[int, list] = {}
    for t in tarjas:
        if t["escopo"] == "imagem":
            if t["sop"] != sop:
                continue
            quadros = [t["frame"]] if 0 <= t["frame"] < n_quadros else []
        else:
            if t["tam"] and tuple(t["tam"]) != (rows, cols):
                continue
            quadros = list(range(n_quadros))
        (xa, ya), (xb, yb) = t["pts"]
        x0, x1 = sorted((xa, xb))
        y0, y1 = sorted((ya, yb))
        r = (max(0, int(x0)), max(0, int(y0)), min(cols, int(round(x1)) + 1), min(rows, int(round(y1)) + 1))
        if r[2] <= r[0] or r[3] <= r[1]:
            continue
        for q in quadros:
            out.setdefault(q, []).append(r)
    return out


def aplicar(ds, tarjas: list[dict] | None = None) -> bool:
    """Pinta de preto, nos pixels de `ds`, as tarjas da série dele. Chame **antes** de trocar os UIDs.
    Devolve True se mexeu."""
    if "PixelData" not in ds:
        return False
    if tarjas is None:
        tarjas = _tarjas_da_serie(str(ds.get("SeriesInstanceUID", "") or ""))
    if not tarjas:
        return False
    import numpy as np
    from pydicom.uid import ExplicitVRLittleEndian
    rows, cols = int(ds.Rows), int(ds.Columns)
    frames = int(ds.get("NumberOfFrames", 1) or 1)
    por_quadro = retangulos(tarjas, str(ds.get("SOPInstanceUID", "") or ""), rows, cols, frames)
    if not por_quadro:
        return False
    arr = ds.pixel_array.copy()
    spp = int(ds.get("SamplesPerPixel", 1) or 1)
    photometric = str(ds.get("PhotometricInterpretation", "")).upper()
    black = (2 ** int(ds.BitsStored) - 1) if photometric == "MONOCHROME1" else 0
    if frames == 1:
        arr = arr[None]
    if spp == 1 and arr.ndim == 3:
        arr = arr[..., None]
    for q, rs in por_quadro.items():
        for x0, y0, x1, y1 in rs:
            arr[q, y0:y1, x0:x1, :] = black
    if spp == 1:
        arr = arr[..., 0]
    if frames == 1:
        arr = arr[0]
    ds.PixelData = np.ascontiguousarray(arr).tobytes()
    if spp == 3:
        ds.PhotometricInterpretation = "RGB"
        ds.PlanarConfiguration = 0
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    if "BitsAllocated" in ds and arr.dtype.itemsize * 8 != int(ds.BitsAllocated):
        ds.BitsAllocated = arr.dtype.itemsize * 8
    return True
