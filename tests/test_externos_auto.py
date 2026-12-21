"""0.100.192: IAs importadas (modelos externos) automáticas na chegada e no botão direito da lista de exames."""
import pytest

from ipe.importer.scanner import Importer
from test_modelos_externos import _Cfg, _ct, _mg, _modelo_local, _objetos


class _Linha:
    def __init__(self, uid, mod, n, desc, num=1):
        self.series_uid, self.modality, self.num_images, self.description, self.series_number = uid, mod, n, desc, num


class _Repo:
    def __init__(self, series):
        self.series = series

    def series_for_study(self, _uid, ocultas=False):
        return self.series


def test_escolher_serie_e_ja_feita():
    from ipe.ai import externos as X
    m = X.de_dict({"id": "sil", "nome": "Implant Volume MR", "comando": ["x"], "modalidades": ["MR"],
                   "min_imagens": 10})
    repo = _Repo([_Linha("a", "MR", 40, "Ax T1"), _Linha("b", "MR", 60, "Sag STIR bilat"),
                  _Linha("c", "MR", 5, "STIR localizador"), _Linha("d", "SEG", 60, "Implant Volume MR · externo"),
                  _Linha("e", "CT", 300, "TC")])
    assert X.escolher_serie(repo, "u", m) == ("b", "")                      # a de mais imagens, só RM
    assert X.escolher_serie(repo, "u", m, "t1, axial")[0] == "a"          # termos: qualquer um
    assert X.escolher_serie(repo, "u", m, "stír")[0] == "b"               # sem acento; a de 5 imagens não serve
    assert "DWI" in X.escolher_serie(repo, "u", m, "DWI")[1]
    assert X.escolher_serie(_Repo([_Linha("e", "CT", 300, "TC")]), "u", m) == (None, "o modelo é para MR")
    assert X.ja_feita(repo, "u", m)
    assert not X.ja_feita(_Repo(repo.series[:3]), "u", m)


def test_config_automatico_e_tipos(tmp_path, monkeypatch):
    from ipe.ai import externos as X
    monkeypatch.setattr(X, "pasta_padrao", lambda: tmp_path / "nada")
    cfg = _Cfg()
    m = _modelo_local(tmp_path)
    X.adicionar(cfg, m)
    remoto = X.de_dict({"id": "fora", "nome": "Fora", "tipo": "remoto", "url": "https://exemplo.com/x"})
    X.adicionar(cfg, remoto)
    X.definir_auto(cfg, m.id, True, " STIR ")
    X.definir_auto(cfg, remoto.id, True)
    assert X.auto_config(cfg, m.id) == {"ligado": True, "serie": "STIR"}
    assert X.automaticos(cfg) == []                                         # desligados e não aceitos
    cfg[X.CHAVE_LIGADO] = True
    X.confiar(cfg, m)
    X.confiar(cfg, remoto)
    assert [x.id for x in X.automaticos(cfg)] == ["teste"]                 # o remoto nunca roda sozinho
    assert [x.id for x in X.na_fila(cfg)] == ["teste"]                     # remotos desligados
    cfg[X.CHAVE_REMOTOS] = True
    assert {x.id for x in X.na_fila(cfg)} == {"teste", "fora"}
    assert X.do_tipo(cfg, "ext:teste").nome == "Teste local" and X.do_tipo(cfg, "abdome") is None


def _motor(env, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from ipe.ai import externos as X
    from ipe.automation.engine import AutomationEngine
    from ipe.core.config import Settings
    from test_cefalometria import _Rede
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(X, "pasta_padrao", lambda: tmp_path / "nada")
    paths, db, repo = env
    st = Settings(paths.settings_file)
    m = _modelo_local(tmp_path)
    X.adicionar(st, m)
    st.set(X.CHAVE_LIGADO, True)
    X.confiar(st, m)
    return AutomationEngine(repo, db, _Rede(), st, paths), st, m


def test_automatico_na_chegada(env, sample_dir, tmp_path, monkeypatch):
    from ipe.ai import externos as X
    from ipe.ai import tarefas as TA
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    eng, st, m = _motor(env, tmp_path, monkeypatch)
    uid, _se = _ct(repo)
    assert eng.modelos_externos(uid) == []                                 # não está no automático
    assert X.tipo_da_fila(m) in eng.tipos_manuais()                        # mas aparece na fila (menu, lote)
    X.definir_auto(st, m.id, True)
    mg_uid, _mg_se = _mg(repo)
    assert eng.modelos_externos(mg_uid) == []                              # mamografia: o modelo é de TC
    eng.study_arrived(uid, "received")
    assert X.ja_feita(repo, uid, m)
    (_s, _ds, seg), = _objetos(repo, uid, "SEG")
    assert seg.findings == ["osso"]
    assert any(r["name"] == m.nome and r["status"] == "ok" for r in repo.job_runs())
    assert any(t.ferramenta == m.nome and t.estado == TA.PRONTO and t.origem == "automática"
               for t in TA.REGISTRO.tarefas())
    assert eng.modelos_externos(uid) == []                                 # já feito: não refaz
    f = next(x for x in eng.ferramentas_do_exame(uid) if x["tipo"] == X.tipo_da_fila(m))
    assert f["titulo"] == m.nome and f["ja_feita"] and f["serie"]


def test_pedir_pelo_botao_direito(env, sample_dir, tmp_path, monkeypatch):
    from ipe.ai import externos as X
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    eng, st, m = _motor(env, tmp_path, monkeypatch)
    uid, se = _ct(repo)
    eng.pedir(uid, X.tipo_da_fila(m), se.series_uid, "filipe")
    assert X.ja_feita(repo, uid, m)
    with pytest.raises(KeyError):
        eng.pedir(uid, "ext:nao-existe")
    st.set(X.CHAVE_LIGADO, False)
    with pytest.raises(RuntimeError, match="desligados"):
        eng.pedir(uid, X.tipo_da_fila(m), se.series_uid)


def test_menu_da_lista_tem_a_ia_importada(env, sample_dir, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMenu

    from ipe.ai import externos as X
    from ipe.ui.browser import Browser
    paths, db, repo = env
    Importer(db, paths.storage).import_paths([sample_dir])
    eng, st, m = _motor(env, tmp_path, monkeypatch)
    uid, se = _ct(repo)
    b = Browser(repo, paths.storage, settings=st)
    b.motor_ia = eng
    menu = QMenu()
    b._encher_menu_ia_serie(menu, uid, se.series_uid)
    textos = [a.text() for a in menu.actions()] + [a.text() for sub in menu.findChildren(QMenu)
                                                    for a in sub.actions()]
    assert any(t.startswith(m.nome) for t in textos)
    monkeypatch.setattr("ipe.ui.browser.QMessageBox.information", lambda *a, **k: None)
    b.rodar_ia(uid, X.tipo_da_fila(m), se.series_uid)
    assert X.ja_feita(repo, uid, m)


def test_janela_automatico(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from ipe.ai import externos as X
    from ipe.ui import modelos_externos as UI
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(X, "pasta_padrao", lambda: tmp_path / "nada")
    monkeypatch.setattr(UI, "_pode_configurar", lambda: True)
    monkeypatch.setattr(UI.QMessageBox, "information", lambda *a, **k: None)
    cfg = _Cfg({X.CHAVE_LIGADO: True})
    m = _modelo_local(tmp_path)
    X.adicionar(cfg, m)
    X.confiar(cfg, m)
    assert UI._texto_auto(cfg, m) == "Não"
    d = UI.AutomaticoDialog(cfg, m)
    d.c_auto.setChecked(True)
    d.e_serie.setText("STIR")
    d._ok()
    assert X.auto_config(cfg, m.id) == {"ligado": True, "serie": "STIR"}
    assert UI._texto_auto(cfg, m) == "Sim · STIR"
    lista = UI.ModelosExternosDialog(cfg)
    assert lista.tabela.item(0, UI.ModelosExternosDialog.COLUNAS.index("Automático")).text() == "Sim · STIR"
    lista.tabela.selectRow(0)
    assert lista.b_auto.isEnabled()
