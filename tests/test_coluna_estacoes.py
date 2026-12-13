"""0.100.187: coluna em estações (cervical, torácica, lombar) — emendadas numa série só e contadas de uma vez.

Fantoma: uma coluna de 10 vértebras (faixas de osso 300, discos 150) cortada em 3 estações axiais de TC que se
sobrepõem 10 mm, como a RM de coluna total em 3 sagitais. Uma 4ª série (coronal) não entra.
"""
import time

import numpy as np
import pytest
from pydicom.uid import generate_uid

from ipe.ai import coluna as COL
from ipe.core.sample_data import _base, _mono, _save
from ipe.importer.scanner import Importer

DZ = 2.0
NY, NX = 40, 48
Z0 = 300.0                       # mm do primeiro corte (o de cima)


def _coluna_inteira():
    blocos = []
    for n in range(10):
        b = np.zeros((10, NY, NX), np.int16)
        b[0:7, 10:30, 14:34] = 300
        if n < 9:
            b[7:10, 12:28, 16:32] = 150
        blocos.append(b)
    return np.concatenate([np.zeros((2, NY, NX), np.int16)] + blocos + [np.zeros((2, NY, NX), np.int16)])


def _serie(pasta, pat, study, desc, vol, k0, k1, numero, orient=(1, 0, 0, 0, 1, 0)):
    series = {"uid": generate_uid(), "number": numero, "description": desc}
    for n, k in enumerate(range(k0, k1)):
        ds = _base("1.2.840.10008.5.1.4.1.1.2", pat, study, series, "CT")
        ds.InstanceNumber = n + 1
        ds.ImagePositionPatient = [-24.0, -20.0, Z0 - k * DZ]
        ds.ImageOrientationPatient = list(orient)
        ds.PixelSpacing = [1.0, 1.0]
        ds.SliceThickness = DZ
        ds.RescaleSlope, ds.RescaleIntercept = 1, 0
        _mono(ds, vol[k], signed=True)
        _save(ds, pasta / series["uid"])
    return series["uid"]


@pytest.fixture
def exame(env, tmp_path):
    paths, db, repo = env
    vol = _coluna_inteira()                       # 104 cortes = 208 mm
    pat = {"name": "ESTACOES^Teste", "id": "EST1", "birth": "19700101", "sex": "F"}
    study = {"uid": generate_uid(), "date": "20261213", "accession": "EST01", "description": "TC COLUNA TOTAL",
             "for": generate_uid()}
    pasta = tmp_path / "est"
    c = _serie(pasta, pat, study, "AX COLUNA CERVICAL", vol, 0, 40, 2)
    t = _serie(pasta, pat, study, "AX COLUNA TORACICA", vol, 35, 75, 3)
    lo = _serie(pasta, pat, study, "AX COLUNA LOMBAR", vol, 70, 104, 4)
    outra = _serie(pasta, pat, study, "COR LOCALIZADOR", vol, 40, 50, 5, orient=(1, 0, 0, 0, 0, -1))
    Importer(db, paths.storage).import_paths([pasta])
    return study["uid"], (c, t, lo), outra


def test_acha_as_estacoes_e_emenda(env, exame):
    paths, db, repo = env
    uid, (c, t, lo), outra = exame
    for escolhida in (c, t, lo):
        assert COL.estacoes(repo, uid, escolhida) == [c, t, lo]          # de cima para baixo, sem a coronal
    novo = COL.emendar_estacoes(repo, paths.storage, uid, [c, t, lo])
    inst = repo.instances_for_series(novo)
    assert len(inst) == 104 and (repo.series_meta(novo) or {})["description"] == COL.DESC_EMENDA
    # de novo: a emendada anterior sai, não ficam duas
    COL.emendar_estacoes(repo, paths.storage, uid, [c, t, lo])
    assert sum(1 for s in repo.series_for_study(uid) if s.description == COL.DESC_EMENDA) == 1
    # a emendada não vira estação de outra emenda
    assert COL.estacoes(repo, uid, c) == [c, t, lo]


def test_desligado_ou_sem_par(env, exame):
    paths, db, repo = env
    uid, (c, t, lo), outra = exame

    class S(dict):
        def get(self, k, d=None):
            return super().get(k, d)
    assert COL.estacoes(repo, uid, c, S({COL.CHAVE_ESTACOES: False})) == [c]
    assert COL.estacoes(repo, uid, outra) == [outra]


def test_tela_conta_a_coluna_inteira(env, exame, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox

    from ipe.core.config import Settings
    from ipe.ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    paths, db, repo = env
    uid, (c, t, lo), _o = exame
    avisos = []
    orig = COL.tarefas                         # 10 vértebras: o simulador conta de T8 a L5 (o padrão é a partir de L1)
    monkeypatch.setattr(COL, "tarefas", lambda *a, **k: [dict(x, _sim_inicio="T8") for x in orig(*a, **k)])
    monkeypatch.setattr(QMessageBox, "information", lambda _p, _t, msg, *a, **k: avisos.append(msg))
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, msg, *a, **k: avisos.append("ERRO " + msg))
    w = MainWindow(paths, Settings(paths.settings_file), repo=repo, db=db)
    w.resize(1200, 800)
    w.show()
    try:
        assert w.handle_external({"accession": "EST01"}) == "aberto"
        tab = w.tabs.currentWidget()
        app.processEvents()
        vp = next(v for v in tab.viewports if v.frames and v.series_uid == t) if any(
            v.series_uid == t for v in tab.viewports) else next(v for v in tab.viewports if v.frames)
        tab.segmentar_orgaos(vp, simular=True, tipo="coluna")
        fim = time.time() + 120
        while not avisos and time.time() < fim:
            app.processEvents()
            time.sleep(0.05)
        assert avisos and "Níveis identificados" in avisos[-1], avisos
        assert "3 estações" in avisos[-1] and "série 940" in avisos[-1]
        col = [o for o in tab.overlay_objects if o.source == "Coluna"]
        nomes = [mv.label for mv in col[0].volumes]
        assert sum(1 for n in nomes if "-" not in n) == 10, nomes       # as 10 vértebras das 3 estações
        assert "T8" in nomes and "L5" in nomes
    finally:
        w.close()
