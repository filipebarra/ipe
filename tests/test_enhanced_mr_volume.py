"""0.100.189: Enhanced MR multiframe (Philips Ingenia R5.7) — a posição de cada corte está na Per-Frame Functional
Groups. O volume (MPR e as IAs) dizia "A série não tem informação de posição (ImagePositionPatient)"."""
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

from ipe.imaging import series as S
from ipe.imaging.volume import build_volume


def _enhanced(path, n=12, passo=4.0, ori_no_quadro=False, espacamento_no_quadro=True, fases=1, tempo=False,
              rescale=None, classe="1.2.840.10008.5.1.4.1.1.4.1"):
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.MediaStorageSOPClassUID = classe                              # Enhanced MR Image Storage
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
    if rescale == "compartilhado":                   # como no Enhanced CT: o −1024 só no grupo compartilhado
        pvt = Dataset(); pvt.RescaleSlope, pvt.RescaleIntercept, pvt.RescaleType = 1, -1024, "HU"
        sh.PixelValueTransformationSequence = [pvt]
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
        if tempo:
            fc = Dataset(); fc.FrameAcquisitionDateTime = f"20261227120{f}00.000000"; fc.TemporalPositionIndex = f + 1
            fr.FrameContentSequence = [fc]
        if rescale == "por_quadro":                  # Philips: inclinação diferente em cada quadro
            pvt = Dataset(); pvt.RescaleSlope, pvt.RescaleIntercept = 0.5 * (f + 1), 0
            fr.PixelValueTransformationSequence = [pvt]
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


# ------------------------------------------------------------------ 0.100.198
def test_rescale_so_no_grupo_compartilhado(tmp_path):
    p = tmp_path / "ct.dcm"
    _enhanced(p, n=4, rescale="compartilhado", classe="1.2.840.10008.5.1.4.1.1.2.1")
    fr = _quadros_do_banco(p, 4)
    im = S.read_frame(fr[0])
    assert float(im.pixels.min()) == 100 - 1024           # antes: 100 (o −1024 era ignorado)
    v = build_volume(fr, S.FrameCache(64))
    assert float(v.data.min()) == 100 - 1024


def test_rescale_por_quadro_continua(tmp_path):
    p = tmp_path / "pq.dcm"
    _enhanced(p, n=4, fases=2, tempo=True, rescale="por_quadro")
    fr = _quadros_do_banco(p, 8)
    valores = sorted({float(S.read_frame(f).pixels[0, 0]) for f in fr})
    assert 50.0 in valores and 1100.0 in valores          # 100×0.5 (fase 1) e (100+1000)×1.0 (fase 2)


def test_fases_no_mesmo_arquivo_pelo_tempo(tmp_path):
    from ipe.imaging import cardiac
    p = tmp_path / "dce.dcm"
    _enhanced(p, n=10, fases=3, tempo=True)             # o arquivo grava a última fase primeiro
    fr = _quadros_do_banco(p, 30)
    assert all(f.position is not None for f in fr)      # já ao montar a série, não só no MPR
    info = cardiac.detect(fr)
    assert info is not None and (info.n_slices, info.n_phases) == (10, 3)
    v0 = build_volume(fr, S.FrameCache(64))
    assert int(v0.data[0, 0, 0]) == 100                 # a primeira fase de verdade (antes: a última, 2100)
    v2 = build_volume(fr, S.FrameCache(64), phase=2)
    assert int(v2.data[0, 0, 0]) == 2100 and int(v2.data[9, 0, 0]) == 3000


def test_tomossintese_nao_e_reordenada(tmp_path):
    p = tmp_path / "bto.dcm"
    _enhanced(p, n=6, classe="1.2.840.10008.5.1.4.1.1.13.1.3")   # Breast Tomosynthesis: a ordem é a do arquivo
    fr = _quadros_do_banco(p, 6)
    assert [f.frame_index for f in fr] == list(range(6)) and all(f.position is None for f in fr)
