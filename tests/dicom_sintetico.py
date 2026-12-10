"""Escritor de séries DICOM sintéticas para os testes das funções de 0.100.183 (emenda, perfusão, fluxo, DTI…)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

MR = "1.2.840.10008.5.1.4.1.1.4"
CT = "1.2.840.10008.5.1.4.1.1.2"
DX = "1.2.840.10008.5.1.4.1.1.1.1"


def gravar_serie(pasta: Path, fatias: list[np.ndarray], *, study: str, modality: str = "MR",
                 descricao: str = "SERIE", numero: int = 1, posicoes: list | None = None,
                 orientacao=(1, 0, 0, 0, 1, 0), pixel=(1.0, 1.0), espessura: float = 1.0,
                 sop_class: str | None = None, extra=None, patient=("SINT^TESTE", "SINT01"),
                 accession: str = "SINT001", study_desc: str = "EXAME SINTETICO", forr: str | None = None,
                 por_fatia=None) -> str:
    """Grava uma série (uma imagem por fatia). `extra(ds, k)` / `por_fatia[k]` (dict) acrescentam atributos."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    serie = generate_uid()
    forr = forr or generate_uid()
    cls = sop_class or {"MR": MR, "CT": CT, "DX": DX, "CR": DX}.get(modality, MR)
    for k, a in enumerate(fatias):
        ds = Dataset()
        meta = FileMetaDataset()
        meta.MediaStorageSOPClassUID = cls
        meta.MediaStorageSOPInstanceUID = generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.file_meta = meta
        ds.SOPClassUID, ds.SOPInstanceUID = cls, meta.MediaStorageSOPInstanceUID
        ds.PatientName, ds.PatientID, ds.PatientBirthDate, ds.PatientSex = patient[0], patient[1], "19700101", "F"
        ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = study, serie, forr
        ds.StudyDate, ds.StudyTime, ds.SeriesDate = "20261210", "100000", "20261210"
        ds.AccessionNumber, ds.StudyDescription, ds.SeriesDescription = accession, study_desc, descricao
        ds.Modality, ds.SeriesNumber, ds.InstanceNumber = modality, numero, k + 1
        if posicoes is not None:
            ds.ImagePositionPatient = [float(x) for x in posicoes[k]]
            ds.ImageOrientationPatient = [float(x) for x in orientacao]
            ds.SliceThickness = espessura
        ds.PixelSpacing = [float(pixel[0]), float(pixel[1])]
        a = np.asarray(a)
        ds.Rows, ds.Columns = a.shape
        ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit = 15
        if a.min() < 0:
            ds.PixelRepresentation = 1
            raw = np.clip(a, -32768, 32767).astype(np.int16)
        else:
            ds.PixelRepresentation = 0
            raw = np.clip(a, 0, 65535).astype(np.uint16)
        ds.RescaleSlope, ds.RescaleIntercept = 1.0, 0.0
        if modality == "CT":
            ds.RescaleIntercept = 0.0
        if por_fatia is not None:
            for kw, v in por_fatia[k].items():
                setattr(ds, kw, v)
        if extra is not None:
            extra(ds, k)
        ds.PixelData = raw.tobytes()
        ds.save_as(pasta / f"{numero:03d}_{k:04d}.dcm", enforce_file_format=True)
    return serie


def ler(p) -> pydicom.Dataset:
    return pydicom.dcmread(str(p), force=True)
