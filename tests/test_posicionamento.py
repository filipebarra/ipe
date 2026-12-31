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


def test_repetida_escolher_e_ampliar(env, tmp_path):
    """A técnica repetiu a MLO direita (a segunda com o peitoral curto): o médico escolhe qual imagem vale; a nota do
    exame e a regra dos 10 mm seguem a escolhida. Duplo clique abre a imagem grande, onde também se corrige."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    pasta = tmp_path / "mg"
    pasta.mkdir()
    estudo = _exame(pasta)
    img, _ = fantoma("MLO", lado="R", b=1500, h=1200, w=950, a=210, prof=650)
    _dicom(pasta, "RMLO2.dcm", img, "MLO", "R", estudo)
    Importer(db, paths.storage).import_paths([pasta])
    m = P.medir_exame(repo, estudo)
    ims = P.da_incidencia(m["imagens"], "R-MLO")
    assert len(ims) == 2 and m["escolhidas"]["R-MLO"] == ims[-1]["sop"]
    assert P.avaliada(m, "R-MLO") is ims[-1]
    # estraga a 1ª (peitoral curto) e escolhe ela: a nota do exame piora; volta para a 2ª: melhora
    x1, y1, x2, y2 = ims[0]["det"]["peitoral"]
    m = P.mover_ponto(m, ims[0]["sop"], "", "peitoral_base", (x1 + 0.3 * (x2 - x1), y1 + 0.3 * (y2 - y1)))
    boa = m["pgmi"]
    m1 = P.escolher(m, "R-MLO", ims[0]["sop"])
    assert m1["escolhidas"]["R-MLO"] == ims[0]["sop"]
    assert P.PGMI.index(m1["pgmi"]) > P.PGMI.index(boa)
    assert m1["falhas"].get("Peitoral até a altura da PNL") == 1
    m2 = P.escolher(m1, "R-MLO", ims[1]["sop"])
    assert m2["pgmi"] == boa
    # escolha que não existe mais volta para a última
    assert P.escolhidas_padrao(m["imagens"], {"R-MLO": "x"})["R-MLO"] == ims[-1]["sop"]
    P.guardar(repo, estudo, m1)

    from ipe.ui import posicionamento_exame as J

    class Aba:
        pass
    aba = Aba()
    aba.repo, aba.study_uid, aba.active = repo, estudo, None
    d = J.PosicionamentoJanela(aba)
    try:
        q = d.quadros["R-MLO"]
        assert q.bt_prox.isVisibleTo(d) and "1" in q.lb_qual.text() and q.im["sop"] == ims[0]["sop"]
        assert not d.quadros["L-MLO"].bt_prox.isVisibleTo(d)
        d._trocar("R-MLO", 1)
        assert d.medida["escolhidas"]["R-MLO"] == ims[1]["sop"] and q.im["sop"] == ims[1]["sop"]
        assert d.medida["pgmi"] == boa
        assert d.conferir() and P.guardada(repo, estudo)["escolhidas"]["R-MLO"] == ims[1]["sop"]
        q.cb_incluir.setChecked(False)                     # fora da análise
        assert d.medida["excluidas"] == [ims[1]["sop"]] and "fora da análise" in q.titulo.text()
        q.cb_incluir.setChecked(True)
        assert d.medida["excluidas"] == []
        # duplo clique → imagem grande; corrigir lá muda a medida
        d._ampliar("R-MLO")
        g = d.ampliadas[ims[1]["sop"]]
        assert {"mamilo", "peitoral_topo", "peitoral_base"} <= set(g.botoes) and g.visor.w == 950
        g.usar("mamilo")                       # 0.100.198: marca tudo na imagem grande, sem voltar ao 2×2
        g.visor.evento.emit("mamilo", "aperta", 400.0, 500.0)
        g.visor.evento.emit("mamilo", "solta", 400.0, 500.0)
        assert P.avaliada(d.medida, "R-MLO")["det"]["mamilo"] == [400.0, 500.0]
        g.usar("peitoral_base")
        g.visor.evento.emit("peitoral_base", "aperta", 100.0, 900.0)
        g.visor.evento.emit("peitoral_base", "arrasta", 110.0, 950.0)
        g.visor.evento.emit("peitoral_base", "solta", 110.0, 950.0)
        assert P.avaliada(d.medida, "R-MLO")["det"]["peitoral"][2:] == [110.0, 950.0]
        g.grab()
        g.voltar()
    finally:
        d.close()


def test_visor_zoom_mover_janela_lupa():
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ipe.ui import imagem_ampliada as A
    dados = np.tile(np.linspace(0, 1, 400, dtype=np.float32), (300, 1))
    pintou = []
    eventos = []
    d = A.ImagemAmpliada(dados, "t", lambda p, px: pintou.append(px), [("marcar", "Marcar", "")],
                         lambda f, t, x, y: eventos.append((f, t, x, y)))
    try:
        d.resize(800, 700)
        d.show()
        v = d.visor
        v.ajustar()
        z0 = v.zoom
        v.zoom_em(2.0, QPointF(v.width() / 2, v.height() / 2))
        assert abs(v.zoom - 2 * z0) < 1e-6
        meio = QPointF(v.meio)
        d.usar("mover")
        QTest.mouseMove(v, QPoint(200, 200))
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, QPoint(200, 200))
        QTest.mouseMove(v, QPoint(260, 200))
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, QPoint(260, 200))
        assert v.meio.x() < meio.x()
        d.usar("janela")
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, QPoint(200, 200))
        QTest.mouseMove(v, QPoint(100, 250))
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, QPoint(100, 250))
        assert v.largura_j < 1.0 and v.centro_j < 0.5
        v.janela_original()
        assert (v.centro_j, v.largura_j) == (0.5, 1.0)
        d.usar("lupa")
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, QPoint(300, 300))
        assert v._lupa is not None
        v.grab()
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, QPoint(300, 300))
        assert v._lupa is None and pintou
        d.usar("marcar")
        c = QPoint(v.width() // 2, v.height() // 2)
        QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, c)
        f, t, x, y = next(e for e in eventos if e[1] == "aperta")
        assert f == "marcar" and abs(x - v.meio.x()) < 1 and abs(y - v.meio.y()) < 1
        assert any(e[1] == "solta" for e in eventos)
        assert A.na_janela(np.array([0.0, 0.5, 1.0], np.float32), 0.5, 0.5).tolist() == [0, 127, 255]
    finally:
        d.close()


def test_excluir_imagem_da_analise():
    """0.100.198: uma imagem fora da análise sai da nota do exame e das falhas (relatório das técnicas), mas segue
    medida; pôr de volta restaura."""
    def im(chave, ok):
        lado, inc = chave.split("-")
        crit = [{"id": "x", "nome": "Critério", "ok": ok, "valor": "", "regra": "", "gravidade": "maior"}]
        return {"chave": chave, "lado": lado, "incidencia": inc, "sop": chave, "passo_mm": [0.1, 0.1],
                "det": {"mamilo": [1, 1]}, "criterios": crit}
    import unittest.mock as um
    ims = [im("R-CC", True), im("R-MLO", False)]
    with um.patch.object(P, "criterios", lambda view, m, det, pnl=None, vis=None: [
            {"id": "x", "nome": "Critério", "ok": view == "CC", "valor": "", "regra": "", "gravidade": "maior"}]):
        m = {"imagens": ims}
        m = P.refazer(m)
        assert m["pgmi"] == "M" and m["falhas"] == {"Critério": 1}
        m = P.excluir(m, "R-MLO")
        assert m["excluidas"] == ["R-MLO"] and m["pgmi"] == "P" and m["falhas"] == {}
        assert next(i for i in m["imagens"] if i["sop"] == "R-MLO")["excluida"] is True
        m = P.excluir(m, "R-MLO", False)
        assert m["excluidas"] == [] and m["pgmi"] == "M"


def test_fase2_visuais_nota_validacao_achado(env, tmp_path):
    """Fase 2: critérios visuais (sim/não) entram na nota; a nota do médico × a do Ipê sozinho; o erro dos pontos;
    a validação na concordância das IAs; o achado no painel, fora do laudo; Conferido refaz a tela."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ipe.ai import achados as AC
    from ipe.importer.scanner import Importer
    paths, db, repo = env
    pasta = tmp_path / "mg"
    pasta.mkdir()
    estudo = _exame(pasta)
    Importer(db, paths.storage).import_paths([pasta])
    m = P.medir_exame(repo, estudo)
    assert all(i.get("det_auto") == i["det"] for i in m["imagens"])
    mlo = P.avaliada(m, "R-MLO")
    assert any(c.get("visual") and c["ok"] is None for c in mlo["criterios"])
    antes = m["pgmi"]
    m = P.marcar_visual(m, mlo["sop"], "movimento", False)            # borramento: falha maior
    assert P.PGMI.index(m["pgmi"]) >= P.PGMI.index(antes) and m["falhas"].get("Sem borramento por movimento") == 1
    m = P.marcar_visual(m, mlo["sop"], "movimento", None)
    assert m["pgmi"] == antes
    x1, y1, x2, y2 = mlo["det"]["peitoral"]
    m = P.mover_ponto(m, mlo["sop"], "", "mamilo", (mlo["det"]["mamilo"][0] - 30, mlo["det"]["mamilo"][1]))
    c = P.para_conferir(m, "I")
    assert c["nota_medico"] == "I" and c["pgmi_auto"] == antes
    assert c["erros_pontos"][mlo["sop"]]["mamilo"] == 3.0 and c["erros_pontos"][mlo["sop"]]["peitoral_base"] == 0
    v = P.validacao([c])
    assert v["exames"] == 1 and v["pgmi"]["n"] == 1 and v["pontos"]["mamilo"]["n"] == 4
    assert "Validação: 1" in P.texto_da_validacao(v)

    from ipe.ui import posicionamento_exame as J

    class Aba:
        pass
    aba = Aba()
    aba.repo, aba.study_uid, aba.active = repo, estudo, None
    P.guardar(repo, estudo, P.medir_exame(repo, estudo))
    d = J.PosicionamentoJanela(aba)
    try:
        q = d.quadros["R-MLO"]
        assert set(q.botoes_visuais) == {"sulco", "peitoral_formato", "mamilo_perfil", "dobras", "movimento", "peitoral_menor"}
        assert set(d.quadros["R-CC"].botoes_visuais) == {"mamilo_perfil", "dobras", "movimento", "gordura_posterior", "peitoral_cc"}
        assert d.nota_medico() == d.medida["pgmi"]
        sim, nao = q.botoes_visuais["sulco"]
        nao.click()
        assert P.avaliada(d.medida, "R-MLO")["visuais"] == {"sulco": False} and nao.isChecked()
        nao.click()                                                      # desmarca: volta a "a marcar"
        assert P.avaliada(d.medida, "R-MLO")["visuais"] == {}
        sim.click()
        d.radios_nota["I"].click()
        assert d.conferir()
        g = P.guardada(repo, estudo)
        assert g["estado"] == "editado" and g["nota_medico"] == "I" and g["pgmi_auto"] in P.PGMI
        assert d.radios_nota["I"].isChecked() and "Conferido" in d.lb_estado.text()
        assert "Validação: 1" in d.lb_validacao.text()
        ach = repo.achados(estudo, P.MODULO)
        assert len(ach) == 1 and ach[0]["estado"] == "confirmado" and ach[0]["rotulo"] == "PGMI I"
        assert AC.texto_do_laudo(ach) == ""                              # não vai ao laudo
        assert d.conferir() and len(repo.achados(estudo, P.MODULO)) == 1  # conferir de novo não duplica
        conc = repo.concordancia_ia()
        assert any(c["modulo"] == "posicionamento" for c in conc["classificacoes"])
        assert conc["posicionamento"]["exames"] == 1
        assert "Mamilo" in J.texto_validacao(conc["posicionamento"])
        import os
        if os.environ.get("IPE_FOTO_POS2"):
            d.show()
            d.grab().save(os.environ["IPE_FOTO_POS2"])
    finally:
        d.close()


def test_cc_mamilo_centrado_e_criterios_novos():
    """31/12/2026: CC — mamilo centrado (medido), gordura retroglandular, peitoral visível na CC e peitoral menor na
    MLO (visuais, falha menor)."""
    img, _ = fantoma("CC", h=1200, w=950, prof=650)
    det = P.detectar(img, "CC")
    assert det.get("base") and det["base"][0] < 600 < det["base"][1]
    m = P.medir_pontos(det, "CC", (0.1, 0.1))
    assert m["desvio_mamilo_pct"] <= 5
    crit = {c["id"]: c for c in P.criterios("CC", m, det, None, {"peitoral_cc": False})}
    assert crit["mamilo_centrado"]["ok"] is True and crit["peitoral_cc"]["gravidade"] == "menor"
    assert {"gordura_posterior", "peitoral_cc"} <= set(crit)
    assert P.nota_pgmi(list(crit.values())) == "G"                       # peitoral ausente na CC: falha menor
    crit["peitoral_cc"]["gravidade"] = "info"
    assert P.nota_pgmi(list(crit.values())) == "P"                       # "info" não conta
    meia = (det["base"][1] - det["base"][0]) / 2
    det2 = dict(det, mamilo=[det["mamilo"][0], det["mamilo"][1] - 0.5 * meia])
    m2 = P.medir_pontos(det2, "CC", (0.1, 0.1))
    c2 = {c["id"]: c for c in P.criterios("CC", m2, det2, None, {"gordura_posterior": False})}
    assert c2["mamilo_centrado"]["ok"] is False and 45 <= m2["desvio_mamilo_pct"] <= 55
    assert P.nota_pgmi(list(c2.values())) == "M"                         # duas menores
    mlo = {v["id"] for v in P.visuais_da("MLO")}
    assert "peitoral_menor" in mlo and "gordura_posterior" not in mlo
    antigo = {k: v for k, v in det.items() if k != "base"}               # medida de antes: "medir de novo"
    c3 = {c["id"]: c for c in P.criterios("CC", P.medir_pontos(antigo, "CC", (0.1, 0.1)), antigo)}
    assert c3["mamilo_centrado"]["ok"] is None
