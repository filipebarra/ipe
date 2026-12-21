"""0.100.189: Enhanced MR multiframe (Philips Ingenia R5.7) — a posição de cada corte está na Per-Frame Functional
Groups. O volume (MPR e as IAs) dizia "A série não tem informação de posição (ImagePositionPatient)"."""
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

from ipe.imaging import series as S
from ipe.imaging.volume import build_volume


def _enhanced(path, n=12, passo=4.0, ori_no_quadro=False, espacamento_no_quadro=True, fases=1):
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.4.1"      # Enhanced MR Image Storage
    ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.SOPClassUID = ds.file_meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID
    ds.Modality, ds.Manufacturer = "MR", "Philips"
    ds.Rows = ds.Columns = 32
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
    total = n * fases
    ds.NumberOfFrames = total
    sh = Dataset()
    ori = Dataset(); ori.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
    med = Dataset(); med.PixelSpacing = [0.8, 0.8]; med.SliceThickness = 3.0
    if not ori_no_quadro:
        sh.PlaneOrientationSequence = [ori]
    if not espacamento_no_quadro:
        sh.PixelMeasuresSequence = [med]
    ds.SharedFunctionalGroupsSequence = [sh]
    quadros = []
    ordem = [(f, k) for f in range(fases) for k in range(n)]
    ordem = ordem[::-1]                 # a Philips não grava de baixo para cima: a ordem tem de vir da posição
    for f, k in ordem:
        fr = Dataset()
        pp = Dataset(); pp.ImagePositionPatient = [-12.8, -12.8, 10.0 + k * passo]
        fr.PlanePositionSequence = [pp]
        if ori_no_quadro:
            fr.PlaneOrientationSequence = [ori]
        if espacamento_no_quadro:
            fr.PixelMeasuresSequence = [med]
        quadros.append(fr)
    ds.PerFrameFunctionalGroupsSequence = quadros
    px = np.zeros((total, 32, 32), np.uint16)
    for i, (f, k) in enumerate(ordem):
        px[i] = 100 * (k + 1) + 1000 * f
    ds.PixelData = px.tobytes()
    ds.save_as(str(path), enforce_file_format=True)
    return ds


def _quadros_do_banco(path, n):
    """Como vêm do banco: sem posição nem orientação no topo do arquivo."""
    return S.build_frames([{"path": str(path), "sop_uid": "1", "instance_number": 1, "position": "",
                            "orientation": "", "frames": n}])


def test_volume_de_enhanced_mr_philips(tmp_path):
    p = tmp_path / "mr.dcm"
    _enhanced(p, ori_no_quadro=True, espacamento_no_quadro=True)
    v = build_volume(_quadros_do_banco(p, 12), S.FrameCache(64))
    assert v.data.shape == (12, 32, 32)
    assert abs(v.dz - 4.0) < 1e-6 and (v.dx, v.dy) == (0.8, 0.8)
    # ordenado pela posição, não pela ordem do arquivo
    assert [int(v.data[k, 0, 0]) for k in (0, 11)] == [100, 1200]


def test_orientacao_no_grupo_compartilhado(tmp_path):
    p = tmp_path / "mr2.dcm"
    _enhanced(p, ori_no_quadro=False, espacamento_no_quadro=False)
    v = build_volume(_quadros_do_banco(p, 12), S.FrameCache(64))
    assert v.data.shape[0] == 12 and (v.dx, v.dy) == (0.8, 0.8)


def test_varias_fases_no_mesmo_arquivo_usa_a_primeira(tmp_path):
    p = tmp_path / "dce.dcm"
    _enhanced(p, n=10, fases=3)
    v = build_volume(_quadros_do_banco(p, 30), S.FrameCache(64))
    assert v.data.shape[0] == 10 and any("fases" in w for w in v.warnings)


def test_geometria_por_quadro_le_os_grupos(tmp_path):
    p = tmp_path / "g.dcm"
    _enhanced(p, n=5)
    g = S.geometria_por_quadro(str(p))
    assert len(g) == 5 and all(pos is not None and ori is not None for pos, ori in g)
