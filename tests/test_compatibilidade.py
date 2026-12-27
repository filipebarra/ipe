"""0.100.198: bateria de compatibilidade — DICOM públicos de vários fabricantes e formatos, abertos e desenhados.

Cada arquivo passa pelo caminho de verdade do Ipê: monta os quadros como vêm do banco (sem posição no topo), decodifica
o primeiro, o do meio e o último quadro e converte para 8 bits com a janela do arquivo (o que vai para a tela). Os
multiframes com geometria viram volume (MPR). No fim, a pasta inteira é importada para o banco.

Fontes, por ordem:
- os arquivos de teste que vêm com o pydicom (sempre presentes);
- o pacote ``pydicom-data`` (``pip install pydicom-data``): mais fabricantes, Enhanced CT/MR, JPEG 2000, RLE…;
- ``IPE_COMPAT_PASTA``: uma pasta sua, com exames anonimizados de outros aparelhos (não vai para o repositório).

``python tools/compat/rodar.py`` mostra a mesma bateria como tabela.
"""
from __future__ import annotations

import os
import warnings
from pathlib import Path

import numpy as np
import pydicom
import pytest

# arquivos que o próprio pydicom grava com defeito, de propósito — o certo é o Ipê recusar sem cair
DEFEITUOSOS = {
    "JPEG-lossy.dcm": "fluxo JPEG com marcador fora do lugar (nenhum decodificador aberto lê, nem o GDCM)",
    "JPEG2000-embedded-sequence-delimiter.dcm": "fragmento JPEG 2000 com delimitador no meio",
    "MR_truncated.dcm": "dados de pixel cortados",
    "badVR.dcm": "NumberOfFrames inválido ('1A')",
    "meta_missing_tsyntax.dcm": "sem Bits Allocated",
    "nested_priv_SQ.dcm": "sem Bits Allocated",
}
_IGNORAR_SUFIXOS = (".py", ".txt", ".json", ".gz", ".bz2", ".zip", ".md", ".xml", ".pkl")


def arquivos() -> list[Path]:
    from pydicom.data import get_testdata_files
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fs = {Path(f) for f in get_testdata_files("*")}
    extra = os.environ.get("IPE_COMPAT_PASTA")
    if extra and Path(extra).is_dir():
        fs |= {p for p in Path(extra).rglob("*") if p.is_file()}
    return sorted(p for p in fs if p.is_file() and not p.name.endswith(_IGNORAR_SUFIXOS))


def tem_imagem(p: Path):
    try:
        ds = pydicom.dcmread(p, force=True, defer_size="1 KB")
    except Exception:  # noqa: BLE001
        return None
    if not any(k in ds for k in ("PixelData", "FloatPixelData", "DoubleFloatPixelData")):
        return None
    return ds


def conferir(p: Path) -> dict:
    """Abre e desenha um arquivo como o Ipê faz. Devolve o que viu; levanta erro se algo falhar."""
    from ipe.imaging import series as S
    from ipe.imaging.windowing import auto_window, to_display
    ds = pydicom.dcmread(p, force=True, stop_before_pixels=True)
    n = int(ds.get("NumberOfFrames", 1) or 1)
    fr = S.build_frames([{"path": str(p), "sop_uid": "x", "instance_number": 1, "position": "", "orientation": "",
                          "frames": n if n > 1 else None}])
    assert len(fr) == n
    rows, cols = int(ds.Rows), int(ds.Columns)
    for i in sorted({0, len(fr) // 2, len(fr) - 1}):
        im = S.read_frame(fr[i])
        assert im.pixels.shape[:2] == (rows, cols)
        if not im.is_color:
            assert np.isfinite(im.pixels).all()
        w, c = im.window or auto_window(im.pixels)
        tela = to_display(im, w, c)
        assert tela.dtype == np.uint8 and tela.shape[:2] == (rows, cols)
    volume = None
    if n >= 3 and all(f.position is not None for f in fr):
        from ipe.imaging.volume import VolumeError, build_volume
        try:
            volume = build_volume(fr, S.FrameCache(256)).data.shape
        except VolumeError:
            volume = "sem volume"          # cortes não paralelos etc.: recusa explicada, não erro
    ts = getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", None)
    return {"quadros": n, "sintaxe": getattr(ts, "name", str(ts or "?")), "fabricante": str(ds.get("Manufacturer", "")),
            "modalidade": str(ds.get("Modality", "")), "volume": volume}


ARQUIVOS = [p for p in arquivos() if tem_imagem(p) is not None or p.name in DEFEITUOSOS]


@pytest.mark.parametrize("p", ARQUIVOS, ids=[p.name for p in ARQUIVOS])
def test_abre_e_desenha(p):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if p.name in DEFEITUOSOS:
            with pytest.raises(Exception):       # recusa, mas não derruba o programa
                conferir(p)
            return
        conferir(p)


def test_a_bateria_tem_variedade():
    """Se o pydicom mudar e a bateria encolher, o teste avisa (em vez de passar com poucos arquivos)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sintaxes = set()
        for p in ARQUIVOS:
            ds = tem_imagem(p)
            ts = getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", None) if ds is not None else None
            if ts:
                sintaxes.add(str(ts))
    assert len(ARQUIVOS) >= 40
    for uid in ("1.2.840.10008.1.2.1", "1.2.840.10008.1.2.4.50", "1.2.840.10008.1.2.5"):   # nativo, JPEG, RLE
        assert uid in sintaxes


def test_importa_a_bateria_inteira(env, tmp_path):
    """A pasta toda (inclusive os defeituosos) entra no banco sem derrubar a importação."""
    import shutil

    from ipe.importer.scanner import Importer
    paths, db, repo = env
    pasta = tmp_path / "bateria"
    pasta.mkdir()
    for i, p in enumerate(ARQUIVOS):
        shutil.copy(p, pasta / f"{i:03d}_{p.name}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = Importer(db, paths.storage).import_paths([pasta])
    # variações do mesmo exame (mesmo SOP Instance UID) entram como duplicadas — o importante é nada dar erro
    assert r.errors == 0 and r.added + r.duplicates + r.not_dicom == len(ARQUIVOS)
    assert r.added >= 20 and len(r.new_studies) >= 5
