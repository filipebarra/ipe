"""0.100.183: protocolos de exibição em arquivo (exportar e importar) — ideia do Inobitec."""
import json

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from ipe.core import protocolos_arquivo as PA
from ipe.core.config import Settings


def _protos():
    return [{"name": "RM de mama", "modality": "MR", "description": "MAMA", "enabled": True,
             "steps": [{"name": "1", "rows": 1, "cols": 2,
                        "cells": [{"series": "T2", "window": "2"}, {"series": "SUB", "window": "350/50"}]}]}]


def test_montar_ler_e_juntar(tmp_path):
    s = {"viewer.wl_presets": {"2": ["Mediastino", 400, 40], "9": ["Outra", 1, 1]}}

    class S(dict):
        def get(self, k, d=None):
            return dict.get(self, k, d)
    dados = PA.montar(S(s), _protos(), [{"name": "Mamo 4", "steps": []}], programa="Ipê teste")
    assert dados["wl_presets"] == {"2": ["Mediastino", 400, 40]}, "só as janelas que os quadros usam"
    p = PA.salvar(tmp_path / "meus", dados)
    assert p.name.endswith(PA.EXTENSAO)
    lido = PA.ler(p)
    assert lido["hanging_protocols"][0]["name"] == "RM de mama" and lido["mg_protocols"][0]["name"] == "Mamo 4"
    # na casa de quem importa, Mediastino é a tecla 5; uma janela sem par vira número
    ajust = PA.ajustar_janelas(lido["hanging_protocols"], lido["wl_presets"], {"5": ["Mediastino", 400, 40]})
    assert ajust[0]["steps"][0]["cells"][0]["window"] == "5"
    ajust = PA.ajustar_janelas(lido["hanging_protocols"], lido["wl_presets"], {"1": ["Pulmão", 1500, -600]})
    assert ajust[0]["steps"][0]["cells"][0]["window"] == "400/40"
    assert ajust[0]["steps"][0]["cells"][1]["window"] == "350/50"
    lista, nomes = PA.juntar(_protos(), _protos())
    assert nomes == ["RM de mama (importado)"] and len(lista) == 2
    lista, nomes = PA.juntar(lista, _protos())
    assert nomes == ["RM de mama (importado 2)"]
    lista2, nomes = PA.juntar(_protos(), [dict(_protos()[0], description="OUTRA")], substituir=True)
    assert len(lista2) == 1 and lista2[0]["description"] == "OUTRA"


def test_arquivo_invalido(tmp_path):
    f = tmp_path / "x.json"
    f.write_text("{}")
    with pytest.raises(PA.ArquivoInvalido):
        PA.ler(f)
    f.write_text(json.dumps({"formato": PA.FORMATO, "versao": 99}))
    with pytest.raises(PA.ArquivoInvalido, match="mais nova"):
        PA.ler(f)
    f.write_text("não é json")
    with pytest.raises(PA.ArquivoInvalido):
        PA.ler(f)


def test_editores_exportam_e_importam(env, tmp_path, monkeypatch):
    from ipe.ui import protocolos_arquivo_ui as PU
    from ipe.ui.preferences import PreferencesDialog
    paths, db, repo = env
    app = QApplication.instance() or QApplication([])
    st = Settings(paths.settings_file)
    dlg = PreferencesDialog(st)
    hp = dlg.hp_editor if getattr(dlg, "hp_editor", None) is not None else dlg._hanging_tab()
    mg = dlg.mg_editor
    arquivo = tmp_path / "todos"
    monkeypatch.setattr(PU.EscolherProtocolos, "exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(arquivo), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(arquivo) + PA.EXTENSAO, ""))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    n_g, n_m = len(hp.protocolos()), len(mg.protos)
    assert n_g and n_m
    hp.exportar()
    dados = PA.ler(str(arquivo) + PA.EXTENSAO)
    assert len(dados["hanging_protocols"]) == n_g and len(dados["mg_protocols"]) == n_m
    hp.importar()                         # tudo entra de novo, como "(importado)", nos dois editores
    assert len(hp.protocolos()) == 2 * n_g and len(mg.protos) == 2 * n_m
    assert all(p["name"].endswith("(importado)") for p in hp.protocolos()[n_g:])
    mg.importar()                         # pelo editor da mamografia também
    assert len(mg.protos) == 3 * n_m and len(hp.protocolos()) == 3 * n_g
    dlg.close()
