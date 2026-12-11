"""0.100.183: anotação para treinar IA — árvore de classes e resultados em JSON (ideia do Inobitec)."""
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from ipe.core import anotacao_ia as AI
from test_pet_onco import janela  # noqa: F401


def test_arvore_normalizada_e_arquivo(tmp_path):
    arv = {"grupos": [{"nome": "Mama", "classes": [{"nome": "nódulo"}, {"nome": "calcificação", "rotulo": 1},
                                                   {"nome": ""}]}]}
    n = AI.normalizar(arv)
    cs = AI.classes(n)
    assert [c["nome"] for c in cs] == ["nódulo", "calcificação"]
    assert len({c["rotulo"] for c in cs}) == 2 and all(c["cor"].startswith("#") for c in cs)
    n = AI.nova_classe(n, "Pulmão", "nódulo")
    assert len({c["id"] for c in AI.classes(n)}) == 3, "ids únicos mesmo com nome repetido"
    p = AI.salvar_arvore(tmp_path / "x", n)
    assert AI.ler_arvore(p) == AI.normalizar(n)
    (tmp_path / "ruim.json").write_text("{}")
    with pytest.raises(AI.FormatoInvalido):
        AI.ler_arvore(tmp_path / "ruim.json")


def test_painel_anota_exporta_e_importa(janela, tmp_path, monkeypatch):  # noqa: F811
    from ipe.imaging.measure import Annotation
    from ipe.ui.viewer import aplicacoes as AP
    from ipe.ui.viewer.anotacao_painel import AnotacaoPainel
    app, w, repo, st = janela
    assert AP.modo(None, "anotacao") == ("nunca", ""), "o botão não aparece sozinho em todo exame"
    w.handle_external({"accession": "PET001"})
    tab = w.tabs.currentWidget()
    tab.set_layout(1, 1)
    app.processEvents()
    vp = tab.viewports[0]
    pn = AnotacaoPainel(tab)
    pn.novo_grupo("Oncologia")
    pn.nova_classe("lesão hipercaptante", "Oncologia")
    c = pn.classe_escolhida()
    assert c and vp.classe_anotacao["id"] == c["id"]
    # uma ROI desenhada recebe a classe
    ann = Annotation("ellipse", vp.frame_key(), [(10.0, 10.0), (20.0, 18.0)], study_uid=vp.study_uid,
                     series_uid=vp.series_uid)
    vp.annotations.append(ann)
    vp._store("save", ann)
    assert ann.text == "lesão hipercaptante" and ann.meta["classe"] == c["id"] and ann.db_id
    vp.sig.annotations_changed.emit(vp)
    item = pn.arvore.topLevelItem(0).child(0)
    assert item.text(2) == "1", "a coluna No exame acompanha a ROI desenhada"
    # uma régua não recebe
    reg = Annotation("line", vp.frame_key(), [(1.0, 1.0), (5.0, 5.0)], study_uid=vp.study_uid,
                     series_uid=vp.series_uid)
    vp._store("save", reg)
    assert "classe" not in (reg.meta or {})
    # ROI sem classe recebe depois, selecionando
    pn.c_ativa.setChecked(False)
    assert vp.classe_anotacao is None
    outra = Annotation("rect", vp.frame_key(), [(30.0, 30.0), (36.0, 38.0)], study_uid=vp.study_uid,
                       series_uid=vp.series_uid)
    vp.annotations.append(outra)
    vp._store("save", outra)
    assert not AI.da_classe(outra)
    tab.active = vp
    vp.selected = outra
    assert pn.aplicar_na_selecionada() and AI.da_classe(outra)
    arq = pn.exportar_resultados(str(tmp_path / "res"))
    d = AI.ler_resultados(arq)
    assert len(d["casos"][0]["contornos"]) == 2 and d["casos"][0]["contornos"][0]["classe"] == c["id"]
    assert "paciente" not in d["casos"][0], "anônimo por padrão"
    # apagar e importar de volta
    for a in (ann, outra):
        repo.delete_annotation(a.db_id)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    criados, faltou = pn.importar_resultados(str(arq))
    assert (criados, faltou) == (2, 0)
    regs = [r for r in repo.annotations_for_studies([st]) if '"classe"' in (r["data"] or "")]
    assert len(regs) == 2
    pn.close()
    assert vp.classe_anotacao is None


def test_rotulos_fixos_das_classes():
    from ipe.exporter.dataset_ia import Rotulos
    r = Rotulos({"Nódulo": 5, "calcificação": 2})
    assert r.id("nódulo") == 5 and r.id("outra coisa") == 1 and r.id("Calcificação") == 2 and r.id("mais") == 3
