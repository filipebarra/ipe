"""0.100.192: Informações DICOM não falham por uma tag privada com tamanho errado (GE PET, (0009,109D))."""
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ImplicitVRLittleEndian, generate_uid


def _arquivo(tmp_path):
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
    ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.128"
    ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    ds.PatientName = "TESTE^PET"
    ds.Modality = "PT"
    ds.add_new(0x00090010, "LO", "GEMS_PETD_01")
    ds.add_new(0x0009109D, "OB", b"\x00\x00")         # no dicionário privado da GE é SL (4 bytes): 2 bytes quebram
    rf = Dataset()
    rf.Radiopharmaceutical = "PSMA-1007"
    ds.RadiopharmaceuticalInformationSequence = [rf]
    p = tmp_path / "pet.dcm"
    ds.save_as(p, implicit_vr=True, little_endian=True)
    return p


def test_tags_aparecem_mesmo_com_privada_quebrada(tmp_path):
    from ipe.ui.dialogs import linhas_das_tags
    p = _arquivo(tmp_path)
    linhas = linhas_das_tags(p)
    texto = "\n".join(linhas)
    assert "Erro ao ler" not in texto
    assert "PSMA-1007" in texto and "TESTE^PET" in texto
    assert pydicom.config.convert_wrong_length_to_UN is False         # não mexe no resto do programa
