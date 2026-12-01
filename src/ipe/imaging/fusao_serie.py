"""0.100.148: a fusão (ex.: PET na TC) e o giro 3D como **séries prontas** (capturas RGB).

Num caso exportado (casos/pacote.py) o navegador não precisa fundir dois volumes — o que estoura a memória —,
só mostrar imagens já compostas, que vão comprimidas como as demais."""

from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger(__name__)

MAX_LADO = 512          # a imagem da série de fusão sai com no máximo este lado (a fusão já é suave)


def _janela(ds):
    def um(v):
        try:
            return float(v[0] if hasattr(v, "__len__") and not isinstance(v, str) else v)
        except Exception:  # noqa: BLE001
            return None
    c, w = um(ds.get("WindowCenter")), um(ds.get("WindowWidth"))
    if c is not None and w:
        return c, w
    return (40.0, 400.0) if str(ds.get("Modality", "")).upper() == "CT" else None


def compor_serie(fu, instancias: list[dict], janela: tuple[float, float] | None = None,
                 progresso=None) -> list[tuple[np.ndarray, str]]:
    """[(RGB H×W×3 uint8, caminho)] — cada corte da série de base com `fu` (imaging.fusion.Fusion) por cima.
    `instancias`: as do banco (path, instance_number), de uma série de um corte por arquivo; `janela`:
    (centro, largura) da base — sem ela, a do arquivo (TC sem janela: partes moles)."""
    import pydicom
    itens: list[tuple[np.ndarray, str]] = []
    n = len(instancias)
    for k, inst in enumerate(sorted(instancias, key=lambda i: (i.get("instance_number") or 0)), 1):
        if progresso is not None and progresso(k, n) is False:
            raise InterruptedError("cancelado")
        try:
            ds = pydicom.dcmread(inst["path"], force=True)
            if int(getattr(ds, "NumberOfFrames", 1) or 1) > 1 or "ImagePositionPatient" not in ds:
                continue
            arr = ds.pixel_array.astype(np.float32)
            if arr.ndim != 2:
                continue
            arr = arr * float(ds.get("RescaleSlope", 1) or 1) + float(ds.get("RescaleIntercept", 0) or 0)
            c, w = janela or _janela(ds) or (float(np.percentile(arr, 50)), float(np.ptp(arr)) or 1.0)
            g = np.clip((arr - (c - w / 2)) / max(w, 1e-6), 0, 1)
            if str(ds.get("PhotometricInterpretation", "")).upper() == "MONOCHROME1":
                g = 1 - g
            base = np.repeat((g * 255).astype(np.uint8)[..., None], 3, 2)
            h, wd = base.shape[:2]
            ori = [float(x) for x in ds.ImageOrientationPatient]
            ps = [float(x) for x in (ds.get("PixelSpacing") or (1.0, 1.0))]
            pos = np.array([float(x) for x in ds.ImagePositionPatient])
            vals, stride = fu.values(pos, np.asarray(ori[:3]), np.asarray(ori[3:]), ps[0], ps[1], h, wd,
                                     max_side=MAX_LADO)
            rgba = fu.rgba(vals).astype(np.float32)
            rgba = np.repeat(np.repeat(rgba, stride, 0), stride, 1)[:h, :wd]
            if rgba.shape[0] < h or rgba.shape[1] < wd:             # borda que o passo não cobriu
                rgba = np.pad(rgba, ((0, h - rgba.shape[0]), (0, wd - rgba.shape[1]), (0, 0)))
            a = rgba[..., 3:4] / 255.0
            rgb = (base.astype(np.float32) * (1 - a) + rgba[..., :3] * a).astype(np.uint8)
            if max(h, wd) > MAX_LADO:
                f = MAX_LADO / max(h, wd)
                ri = (np.arange(int(h * f)) / f).astype(int)
                ci = (np.arange(int(wd * f)) / f).astype(int)
                rgb = rgb[np.ix_(ri, ci)]
            itens.append((np.ascontiguousarray(rgb), inst["path"]))
        except InterruptedError:
            raise
        except Exception:  # noqa: BLE001
            log.warning("fusão em série: pulei %s", inst.get("path"), exc_info=True)
    return itens
