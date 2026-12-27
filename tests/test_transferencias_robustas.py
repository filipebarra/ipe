"""0.100.198: transferências — novas tentativas, retomada, conferência da chegada e reconexão no envio."""
import threading
import types

import pytest
from PySide6.QtWidgets import QApplication

from ipe.network import client as C
from ipe.network import service as SV
from ipe.network.client import DicomError


@pytest.fixture
def net(env, monkeypatch):
    QApplication.instance() or QApplication([])
    from ipe.core.config import Settings
    paths, db, repo = env
    monkeypatch.setattr(SV, "ESPERAS", (0.01, 0.01))
    n = SV.NetworkService(db, repo, paths.storage, Settings(paths.settings_file))
    yield n
    n.shutdown()


def test_com_tentativas_repete_e_desiste():
    chamadas = []

    def falha_duas():
        chamadas.append(1)
        if len(chamadas) < 3:
            raise DicomError("PACS parou de responder (tempo esgotado).")
        return 7
    assert SV.com_tentativas(falha_duas, esperas=(0, 0)) == 7 and len(chamadas) == 3
    chamadas.clear()
    with pytest.raises(DicomError):
        SV.com_tentativas(lambda: (chamadas.append(1), (_ for _ in ()).throw(DicomError("caiu")))[1],
                          esperas=(0, 0))
    assert len(chamadas) == 3
    # erro de configuração e cancelamento não se repetem
    chamadas.clear()

    def destino():
        chamadas.append(1)
        raise DicomError("PACS não conhece o destino IPE. Peça à TI…")
    with pytest.raises(DicomError):
        SV.com_tentativas(destino, esperas=(0, 0))
    assert len(chamadas) == 1
    cancel = threading.Event()
    cancel.set()
    chamadas.clear()
    with pytest.raises(DicomError):
        SV.com_tentativas(lambda: (chamadas.append(1), (_ for _ in ()).throw(DicomError("x")))[1], cancel, esperas=(0,))
    assert len(chamadas) == 1


def test_serie_que_falha_fica_marcada_e_a_mensagem_diz(net):
    job = SV.Job("retrieve", "Exame", {"name": "PACS"}, None, ["1.2.3"])
    plano = [{"series_uid": f"s{i}", "series_number": i, "description": f"S{i}", "num_images": 10} for i in (1, 2, 3)]
    tentativas = {"s2": 0, "s3": 0}

    def baixar(series, prog):
        uid = series[0]
        if uid == "s2":                                 # cai sempre
            tentativas["s2"] += 1
            raise DicomError("rede caiu")
        if uid == "s3":                                 # cai uma vez, depois vem
            tentativas["s3"] += 1
            if tentativas["s3"] == 1:
                raise DicomError("tempo esgotado")
        return 10
    n = net._retrieve_by_series(job, plano, baixar, lambda *a: None)
    assert n == 20 and tentativas == {"s2": 3, "s3": 2}
    assert list(job.faltando) == ["s2"] and job.incompleto
    msg = net._mensagem_do_download(job, n)
    assert msg.startswith("Incompleto: faltam 1 série(s)") and "2 S2" in msg


def test_retoma_e_confere_pelo_banco(net, monkeypatch):
    job = SV.Job("retrieve", "Exame", {"name": "PACS"}, None, ["1.2.3"])
    plano = [{"series_uid": "a", "series_number": 1, "num_images": 5},
             {"series_uid": "b", "series_number": 2, "num_images": 5},
             {"series_uid": "c", "series_number": 3, "num_images": 0}]       # sem contagem: vem sempre
    no_banco = {"a": 5, "b": 2, "c": 0}
    monkeypatch.setattr(net, "_contagem_local", lambda uid: no_banco[uid])
    falta = net._so_o_que_falta(job, plano)
    assert [s["series_uid"] for s in falta] == ["b", "c"] and job.ja_completas == 1
    no_banco["b"] = 4                                    # o C-MOVE "enviou" tudo, mas chegaram 4 de 5
    net._conferir_chegada(job, falta)
    assert job.faltando == {"b": "2: chegaram 4 de 5 imagens"}
    assert "1 série(s) já estavam completas" in net._mensagem_do_download(job, 7)
    # "Baixar o que faltou" pede só a série b
    pedidos = []
    monkeypatch.setattr(net, "retrieve", lambda node, ident, st, label, series, **kw: pedidos.append(series) or "job")
    job.status = "done"
    assert net.baixar_o_que_faltou(job) == "job" and pedidos == [["b"]]


class _Assoc:
    """Associação falsa: cai depois de `cai_em` imagens."""

    def __init__(self, registro, cai_em=None):
        self.registro, self.cai_em, self.is_established = registro, cai_em, True

    def send_c_store(self, ds):
        if self.cai_em is not None and len(self.registro) >= self.cai_em:
            self.is_established = False
            raise RuntimeError("Association aborted")
        self.registro.append(ds.SOPInstanceUID)
        return types.SimpleNamespace(Status=0x0000)

    def release(self):
        self.is_established = False


def _arquivos(tmp_path, n):
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid
    out = []
    for i in range(n):
        ds = Dataset()
        ds.file_meta = FileMetaDataset()
        ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.file_meta.MediaStorageSOPClassUID = ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.7"
        ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID = generate_uid()
        p = tmp_path / f"{i}.dcm"
        ds.save_as(p, enforce_file_format=True)
        out.append(str(p))
    return out


def test_envio_reconecta_quando_a_conexao_cai(tmp_path, monkeypatch):
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    registro = []
    assocs = [_Assoc(registro, cai_em=3), _Assoc(registro)]
    cli = C.DicomClient()
    monkeypatch.setattr(cli, "_associate", lambda ae, t, **kw: assocs.pop(0))
    t = types.SimpleNamespace(name="PACS", calling_ae="IPE")
    enviados, falhas = cli.store(t, _arquivos(tmp_path, 6))
    assert (enviados, falhas) == (6, 0) and len(registro) == 6          # antes: 3 enviadas, 3 com falha


def test_envio_desiste_depois_de_reconectar_demais(tmp_path, monkeypatch):
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    registro = []
    cli = C.DicomClient()
    monkeypatch.setattr(cli, "_associate", lambda ae, t, **kw: _Assoc(registro, cai_em=len(registro) + 1)
                        if registro else _Assoc(registro, cai_em=1))
    t = types.SimpleNamespace(name="PACS", calling_ae="IPE")
    enviados, falhas = cli.store(t, _arquivos(tmp_path, 8))
    assert enviados + falhas == 8 and falhas > 0 and enviados <= C.MAX_RECONEXOES + 1
