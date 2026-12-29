"""0.100.198: posicionamento da mamografia — detecção clássica, medidas, PGMI, janela. Imagens fabricadas."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

sys.path.insert(0, str(Path(__file__).parent))
from fantoma_posicionamento import fantoma  # noqa: E402

from ipe.ai import posicionamento as P  # noqa: E402

FFDM = "1.2.840.10008.5.1.4.1.1.1.2"


def _dicom(pasta, nome, img, vista, lado, estudo, tecnico="ANA^TEC"):
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.file_meta.MediaStorageSOPClassUID = ds.SOPClassUID = FFDM
    ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID = generate_uid()
    ds.StudyInstanceUID, ds.SeriesInstanceUID = estudo, generate_uid()
    ds.PatientID, ds.PatientName, ds.StudyDate = "POS1", "TESTE^POS", "20261229"
    ds.Modality, ds.SeriesDescription = "MG", "MAMOGRAFIA DIGITAL"
    ds.ImageLaterality, ds.ViewPosition = lado, vista
    ds.ImagerPixelSpacing = [0.1, 0.1]
    ds.OperatorsName = tecnico
    ds.Manufacturer, ds.ManufacturerModelName = "FANTOMA", "M1"
    ds.PresentationIntentType = "FOR PRESENTATION"
    ds.Rows, ds.Columns = img.shape
    ds.BitsAllocated = ds.BitsStored = 8
    ds.HighBit, ds.PixelRepresentation, ds.SamplesPerPixel = 7, 0, 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.PixelData = img.astype(np.uint8).tobytes()
    p = Path(pasta) / nome
    ds.save_as(p, enforce_file_format=True)
    return p


def _exame(pasta, b_mlo=1500, prof_cc=1300):
    estudo = generate_uid()
    for lado in ("R", "L"):
        img, _ = fantoma("MLO", lado=lado, b=b_mlo, h=1200, w=950, a=210, prof=650)
        _dicom(pasta, f"{lado}MLO.dcm", img, "MLO", lado, estudo)
        img, _ = fantoma("CC", lado=lado, h=1000, w=950, prof=prof_cc // 2)
        _dicom(pasta, f"{lado}CC.dcm", img, "CC", lado, estudo)
    return estudo


@pytest.mark.parametrize("view,lado,kw", [("MLO", "R", {}), ("MLO", "L", {}), ("MLO", "R", {"b": 900}),
                                          ("CC", "R", {}), ("CC", "L", {})])
def test_deteccao_no_fantoma(view, lado, kw):
    img, (xn, yn) = fantoma(view, lado=lado, **kw)
    det = P.detectar(img, view)
    assert math.hypot(det["mamilo"][0] - xn, det["mamilo"][1] - yn) * 0.1 < 4.0      # mamilo a menos de 4 mm
    if view == "MLO":
        a, b = kw.get("a", 420), kw.get("b", 1500)
        x1, y1, x2, y2 = det["peitoral"]
        topo_x = x1 if lado == "R" else img.shape[1] - 1 - x1
        assert abs(topo_x - a) < 0.08 * a and abs(y2 - b) < 0.08 * b


def test_medidas_criterios_e_nota():
    det = {"mamilo": [1300.0, 1100.0], "peitoral": [420.0, 0.0, 0.0, 1500.0], "corte": {"baixo": 0.0},
           "parede": "left", "anterior": [1300.0, 1150.0]}
    m = P.medir_pontos(det, "MLO", (0.1, 0.1))
    assert m["peitoral_ate_pnl"] and 15 < m["angulo_peitoral"] < 16 and m["largura_peitoral_mm"] == 42.0
    c = P.criterios("MLO", m, det)
    ang = next(x for x in c if x["id"] == "angulo")
    assert ang["ok"] is True and P.nota_pgmi(c) == "P"
    # peitoral na mesma reta, mas terminando a 40% do caminho (antes da PNL): topo (420, 0) → (252, 600)
    det_curto = dict(det, peitoral=[420.0, 0.0, 252.0, 600.0])
    m2 = P.medir_pontos(det_curto, "MLO", (0.1, 0.1))
    c2 = P.criterios("MLO", m2, det_curto)
    assert not m2["peitoral_ate_pnl"] and P.nota_pgmi(c2) in ("M", "I")
    # CC: regra dos 10 mm cruzando com a MLO do mesmo lado
    cc = {"mamilo": [1000.0, 500.0], "parede": "left", "corte": {"cima": 0.0, "baixo": 0.0}}
    mc = P.medir_pontos(cc, "CC", (0.1, 0.1))
    assert mc["pnl_mm"] == 100.0
    regra = next(x for x in P.criterios("CC", mc, cc, pnl_mlo=115.0) if x["id"] == "regra_10mm")
    assert regra["ok"] is False and "CC 100 mm" in regra["valor"]
    assert next(x for x in P.criterios("CC", mc, cc, pnl_mlo=108.0) if x["id"] == "regra_10mm")["ok"] is True
    assert P.nota_pgmi([{"ok": False, "gravidade": "maior"}] * 2) == "I"
    assert P.nota_pgmi([{"ok": False, "gravidade": "menor"}]) == "G"
    assert P.pior(["P", "M", "G"]) == "M"


def test_exame_guardar_corrigir_e_janela(env, tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    pasta = tmp_path / "mg"
    pasta.mkdir()
    estudo = _exame(pasta)
    Importer(db, paths.storage).import_paths([pasta])
    m = P.medir_exame(repo, estudo)
    assert {i["chave"] for i in m["imagens"]} == {"R-CC", "L-CC", "R-MLO", "L-MLO"}
    assert m["tecnicos"] == ["ANA^TEC"] and m["aparelhos"] == ["FANTOMA M1"]
    assert all(i["det"].get("mamilo") for i in m["imagens"])
    assert all(i["det"].get("peitoral") for i in m["imagens"] if i["incidencia"] == "MLO")
    assert m["pgmi"] in P.PGMI and all(i["criterios"] for i in m["imagens"])
    P.guardar(repo, estudo, m)
    g = P.guardada(repo, estudo)
    assert g["estado"] == "auto" and g["pgmi"] == m["pgmi"]
    # corrigir o peitoral da MLO direita: base mais alta → peitoral não chega à PNL
    mlo = next(i for i in g["imagens"] if i["chave"] == "R-MLO")
    x1, y1, x2, y2 = mlo["det"]["peitoral"]                    # base a 30% do caminho, na mesma reta
    g2 = P.mover_ponto(g, mlo["sop"], "", "peitoral_base", (x1 + 0.3 * (x2 - x1), y1 + 0.3 * (y2 - y1)))
    mlo2 = next(i for i in g2["imagens"] if i["chave"] == "R-MLO")
    assert mlo2["medidas"]["peitoral_ate_pnl"] is False and mlo2["det"]["corrigidos"] == ["peitoral_base"]
    assert next(c for c in mlo2["criterios"] if c["id"] == "peitoral_pnl")["ok"] is False
    P.guardar(repo, estudo, g2, "editado", "dr")
    assert P.guardada(repo, estudo)["estado"] == "editado"
    assert "PGMI" in P.resumo_curto(g2)

    from ipe.ui import posicionamento_exame as J

    class Aba:
        pass
    aba = Aba()
    aba.repo, aba.study_uid, aba.active = repo, estudo, None
    d = J.PosicionamentoJanela(aba)
    try:
        assert all(d.quadros[k].im is not None for k in J.ORDEM)
        assert "ANA^TEC" in d.lb_exame.text()
        q = d.quadros["L-MLO"]
        assert not q.imagem.pixmap().isNull() and "✓" in q.crit.text() or "✗" in q.crit.text()
        d.pontos["mamilo"].setChecked(True)
        d._corrigir(q.im["sop"], 500.0, 600.0)
        assert next(i for i in d.medida["imagens"] if i["chave"] == "L-MLO")["det"]["mamilo"] == [500.0, 600.0]
        assert d.conferir() and P.guardada(repo, estudo)["estado"] == "editado"
        import os
        if os.environ.get("IPE_FOTO_POS"):
            d.resize(860, 980)
            d.grab().save(os.environ["IPE_FOTO_POS"])
    finally:
        d.close()


def test_aplicacao_e_aviso():
    from ipe.ai import validacao
    from ipe.ui.viewer.aplicacoes import APLICACOES
    assert "MG" in APLICACOES["posicionamento"].modalidades
    assert validacao.nao_validada("posicionamento")
