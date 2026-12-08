"""0.100.179: a barra do protocolo de exibição em todo exame — o nome é um botão para escolher outro protocolo, sem
protocolo a barra aparece para escolher ou criar um, e o protocolo novo vem com a regra sugerida pelo exame."""
import pytest
from PySide6.QtWidgets import QApplication

from ipe.core.config import Settings
from ipe.importer.scanner import Importer


@pytest.fixture()
def janela(env, sample_dir):
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    app = QApplication.instance() or QApplication([])
    from ipe.ui.main_window import MainWindow
    st = Settings(paths.settings_file)
    w = MainWindow(paths, st)
    st.set("hanging_protocols", [
        {"name": "TC de tórax 2x", "modality": "CT", "description": "TÓRAX", "enabled": True,
         "steps": [{"name": "Axial", "rows": 1, "cols": 1, "cells": [{"series": "Axial"}]}]},
        {"name": "RM simples", "modality": "MR", "description": "", "enabled": True, "layout": [1, 1],
         "cells": ["mod:MR"]},
    ])
    w.resize(1400, 850)
    w.show()
    yield app, w
    w._really_quit = True
    w.settings.set("ui.confirmar_sair", False)
    w.close()


def _abrir(w, acc):
    w.handle_external({"accession": acc})
    QApplication.processEvents()
    return w.all_viewer_tabs()[-1]


def _textos(menu):
    out = []
    for a in menu.actions():
        out.append(a.text())
        if a.menu() is not None:
            out += ["> " + x for x in _textos(a.menu())]
    return out


def test_barra_com_e_sem_protocolo(janela):
    from ipe.ui.viewer import etapas as E
    app, w = janela
    tab = _abrir(w, "ACC1001")                       # TC TÓRAX: combina com o protocolo
    b = tab.etapas_bar
    assert b.isVisibleTo(tab) and tab.exib is not None and "TC de tórax 2x" in b.b_proto.text()
    assert not b.a_lembrar.isVisible()               # já abre sozinho
    b._encher_menu()
    t = _textos(b.m_proto)
    assert any(x.startswith("TC de tórax 2x") for x in t) and "> RM simples" in t
    assert "Nenhum (sair do protocolo)" in t
    # sair: a barra continua, com "nenhum"
    E.encerrar(tab)
    assert b.isVisibleTo(tab) and "nenhum" in b.b_proto.text() and not b.a_sair.isVisible()
    # escolher de novo pelo menu
    b._encher_menu()
    a = next(x for x in b.m_proto.actions() if x.text().startswith("TC de tórax 2x"))
    a.trigger()
    assert tab.exib is not None and tab.exib.nome == "TC de tórax 2x"


def test_exame_sem_protocolo_escolhe_e_lembra(janela):
    from ipe.ui.viewer import etapas as E
    from ipe.ui.viewer import hanging as H
    app, w = janela
    tab = _abrir(w, "ACC2001")                       # RM de mama: "RM simples" (sem descrição) combina
    tab2 = tab
    assert tab2.exib is not None and tab2.exib.nome == "RM simples"     # protocolo antigo também vai à barra
    E.encerrar(tab2)
    # o protocolo de TC escolhido à mão numa RM e "usar sempre em exames como este"
    p = next(x for x in H.protocols(w.settings) if x["name"] == "TC de tórax 2x")
    E.escolher(tab2, dict(p, modality="MR"))
    w.settings.set("hanging_protocols", [dict(p, name="Mama", modality="MR", description="")] +
                   [x for x in H.protocols(w.settings)])
    assert E.padrao_sugerido(tab2)                   # a descrição do exame
    novo = E.lembrar_para_exames_iguais(tab2, "TC de tórax 2x")
    assert novo["modality"] == "MR" and H.protocols(w.settings)[0]["name"] == "TC de tórax 2x"
    assert E.padrao_sugerido(tab2).split("|")[0] in novo["description"]
    assert H.find_protocol(w.settings, {"MR"}, tab2.study_info.get("description", ""))["name"] == "TC de tórax 2x"


def test_sem_protocolo_a_barra_aparece_e_esconde(janela):
    from ipe.ui.viewer import etapas as E
    app, w = janela
    w.settings.set("hanging_protocols", [{"name": "Só PET", "modality": "PT", "enabled": True, "layout": [1, 1],
                                          "cells": [""]}])
    tab = _abrir(w, "ACC1001")
    b = tab.etapas_bar
    assert tab.exib is None and b.isVisibleTo(tab) and "nenhum" in b.b_proto.text()
    b._encher_menu()
    t = _textos(b.m_proto)
    assert "Nenhum protocolo desta modalidade" in t and "Novo protocolo a partir da tela…" in t
    b._esconder()
    assert not b.isVisibleTo(tab) and w.settings.get(E.CHAVE_BARRA) is False


def test_novo_protocolo_com_regra_sugerida(janela, monkeypatch):
    from PySide6.QtWidgets import QDialog
    from ipe.ui.viewer import hanging as H
    app, w = janela
    tab = _abrir(w, "ACC1001")
    monkeypatch.setattr(QDialog, "exec", lambda self: 1)
    tab.gravar_tela_como_etapa(novo=True)
    p = H.protocols(w.settings)[0]
    assert p["modality"] == "CT" and "TC" in p["description"] and p["name"] != "TC de tórax 2x"
    assert tab.exib.nome == p["name"]
