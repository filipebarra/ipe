"""Telas do “O que mudou?” (0.100.194): escolher o anterior, rodar, mostrar o mapa ao lado do anterior registrado.

A conta é de `imaging/mudanca.py`. Fluxo: a série do quadro ativo é o atual; a janela sugere o exame anterior e a série
mais parecida (dá para trocar), o modo (rígido; por partes na coluna/joelho) e a sensibilidade. Depois de rodar, o
quadro fica 1 × 2 — atual com o mapa (SEG “Aumentou / Diminuiu / Nova”) e o anterior registrado ao lado, rolando
juntos — e a janela de resultado lista as regiões (duplo clique leva até a região).
"""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QLabel, QMessageBox, QProgressDialog, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from ipe.core.i18n import tr
from ipe.imaging import mudanca as MU

log = logging.getLogger(__name__)


class EscolhaDialog(QDialog):
    """O par e as opções."""

    def __init__(self, repo, study_a: str, serie_a: str, parent=None):
        super().__init__(parent)
        self.repo, self.study_a, self.serie_a = repo, study_a, serie_a
        self.setWindowTitle(tr("O que mudou?"))
        self.resize(620, 300)
        lay = QVBoxLayout(self)
        meta = repo.series_meta(serie_a) or {}
        lay.addWidget(QLabel(tr("Atual: <b>{}</b>").format(meta.get("description") or "—")))
        f = QFormLayout()
        self.c_exame = QComboBox()
        self.c_serie = QComboBox()
        self.anteriores = MU.anteriores(repo, study_a)
        for r in self.anteriores:
            self.c_exame.addItem(f"{MU._data(r.study_date)} · {r.description or ''} ({r.modalities or ''})", r.study_uid)
        self.c_exame.currentIndexChanged.connect(self._series)
        f.addRow(tr("Comparar com:"), self.c_exame)
        f.addRow(tr("Série do anterior:"), self.c_serie)
        self.c_modo = QComboBox()
        for k, v in MU.MODOS.items():
            self.c_modo.addItem(tr(v), k)
        info = repo.study_info(study_a) or {}
        sug = MU.modo_sugerido(f"{meta.get('description') or ''} {info.get('description') or ''}")
        self.c_modo.setCurrentIndex(list(MU.MODOS).index(sug))
        f.addRow(tr("Alinhamento:"), self.c_modo)
        self.s_lim = QDoubleSpinBox()
        self.s_lim.setRange(2.0, 8.0)
        self.s_lim.setSingleStep(0.5)
        self.s_lim.setValue(MU.LIMIAR_Z)
        self.s_lim.setToolTip(tr("Quantos desvios acima do ruído do próprio par contam como mudança. Menor = mais "
                                 "sensível (e mais falsos positivos)."))
        f.addRow(tr("Limiar (z):"), self.s_lim)
        self.s_min = QDoubleSpinBox()
        self.s_min.setRange(0.01, 50.0)
        self.s_min.setDecimals(2)
        self.s_min.setValue(MU.MIN_ML)
        self.s_min.setSuffix(" mL")
        f.addRow(tr("Menor região:"), self.s_min)
        lay.addLayout(f)
        self.avisos = QLabel()
        self.avisos.setWordWrap(True)
        self.avisos.setStyleSheet("color: #e3b341")
        lay.addWidget(self.avisos)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr("Comparar"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.ok = bb.button(QDialogButtonBox.Ok)
        self.em_lote = False
        b_lote = bb.addButton(tr("Em lote…"), QDialogButtonBox.ActionRole)      # 0.100.197
        b_lote.setToolTip(tr("Várias séries de vários exames de uma vez"))
        b_lote.clicked.connect(self._lote)
        lay.addWidget(bb)
        self.c_serie.currentIndexChanged.connect(self._avisos)
        par = MU.escolher_par(repo, study_a, serie_a)
        if par is not None:
            i = self.c_exame.findData(par.study_b)
            if i >= 0:
                self.c_exame.setCurrentIndex(i)
        self._series()

    def _lote(self) -> None:
        self.em_lote = True
        self.reject()

    def _series(self, *_a) -> None:
        self.c_serie.blockSignals(True)
        self.c_serie.clear()
        self._lista = []
        sb = self.c_exame.currentData()
        if sb:
            self._lista = MU.series_parecidas(self.repo, self.serie_a, sb)
            for pts, uid, _av in self._lista:
                meta = self.repo.series_meta(uid) or {}
                self.c_serie.addItem(f"{meta.get('description') or uid}  ({pts:.1f})", uid)
        self.c_serie.blockSignals(False)
        self._avisos()

    def _avisos(self, *_a) -> None:
        i = self.c_serie.currentIndex()
        if not self.anteriores:
            self.avisos.setText(tr("Este paciente não tem exame anterior com a mesma modalidade no banco."))
        elif i < 0:
            self.avisos.setText(tr("Nenhuma série parecida neste exame."))
        else:
            av = self._lista[i][2]
            self.avisos.setText(tr("Atenção: {}").format("; ".join(tr(a) for a in av)) if av else "")
        self.ok.setEnabled(i >= 0)

    def par(self) -> MU.Par | None:
        i = self.c_serie.currentIndex()
        if i < 0:
            return None
        pts, uid, av = self._lista[i]
        info = self.repo.study_info(self.c_exame.currentData()) or {}
        meta = self.repo.series_meta(uid) or {}
        return MU.Par(self.serie_a, uid, self.c_exame.currentData(), str(info.get("study_date") or ""),
                      meta.get("description") or "", pts, list(av))


class ResultadoDialog(QDialog):
    """As regiões que mudaram; duplo clique leva até a região nos quadros."""

    def __init__(self, tab, res: MU.Resultado, par: MU.Par, parent=None):
        super().__init__(parent)
        self.tab, self.res, self.par = tab, res, par
        self.setWindowTitle(tr("O que mudou?"))
        self.resize(760, 460)
        lay = QVBoxLayout(self)
        topo = QLabel("<b>" + tr(MU.frase(res, par.data_b)) + "</b><br><small>" + tr(
            "Qualidade do alinhamento {} ({} {:.2f}); {}; {:.0%} da região com sinal mudou; {:.0f} s.").format(
            tr(res.qualidade), tr("correlação") if res.metrica == "ncc" else tr("informação mútua"), res.valor,
            tr(MU.MODOS.get(res.modo, res.modo)).split(" (")[0].lower(), res.fracao, res.segundos) + "</small>")
        topo.setWordWrap(True)
        lay.addWidget(topo)
        av = list(par.avisos) + list(res.avisos)
        if av:
            a = QLabel(tr("Atenção: {}").format("; ".join(tr(x) for x in av)))
            a.setWordWrap(True)
            a.setStyleSheet("color: #e3b341")
            lay.addWidget(a)
        self.t = QTableWidget(0, 6)
        self.t.setHorizontalHeaderLabels([tr("Região"), tr("Tipo"), tr("Volume (mL)"), tr("z médio"),
                                          tr("Variação do sinal (%)"), tr("Onde")])
        self.t.horizontalHeader().setStretchLastSection(True)
        self.t.setEditTriggers(QTableWidget.NoEditTriggers)
        self.t.setSelectionBehavior(QTableWidget.SelectRows)
        for i, rg in enumerate(res.regioes[:MU.MAX_REGIOES], start=1):
            r = self.t.rowCount()
            self.t.insertRow(r)
            vals = [f"M{i}", tr(MU.NOMES[rg["tipo"]]), f"{rg['ml']:.2f}", f"{rg['z']:+.1f}", f"{rg['variacao']:+.0f}",
                    tr("{} · corte {}").format(tr(rg["lugar"]), rg["corte"])]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setForeground(QColor(*MU.CORES[rg["tipo"]]))
                self.t.setItem(r, c, it)
        self.t.cellDoubleClicked.connect(lambda r, _c: self.ir(r))
        lay.addWidget(self.t, 1)
        if len(res.regioes) > MU.MAX_REGIOES:
            lay.addWidget(QLabel(tr("Mostrando as {} maiores de {} regiões.").format(MU.MAX_REGIOES, len(res.regioes))))
        bt = QHBoxLayout()
        cp = QPushButton(tr("Copiar a frase"))
        cp.clicked.connect(lambda: QApplication.clipboard().setText(tr(MU.frase(res, par.data_b))))
        fe = QPushButton(tr("Fechar"))
        fe.clicked.connect(self.close)
        bt.addWidget(cp)
        bt.addStretch(1)
        bt.addWidget(fe)
        lay.addLayout(bt)

    def ir(self, row: int) -> None:
        if not (0 <= row < len(self.res.regioes)):
            return
        p = np.asarray(self.res.regioes[row]["posicao"], float)
        for vp in list(getattr(self.tab, "viewports", [])):
            try:
                if vp.go_to_point(p):
                    vp.cursor_point = p
                    vp.update()
            except Exception:  # noqa: BLE001
                log.debug("ir até a região", exc_info=True)


def executar(tab, perguntar=True, par: MU.Par | None = None, modo: str | None = None,
             limiar: float | None = None, min_ml: float | None = None):
    """Roda o “O que mudou?” na série do quadro ativo. Devolve (Resultado, gravados) ou None."""
    vp = getattr(tab, "active", None)
    serie_a = tab._source_series(vp) if vp is not None else None
    if not serie_a:
        QMessageBox.information(tab, tr("O que mudou?"), tr("Deixe ativo um quadro com uma série do exame atual."))
        return None
    study_a = (tab.repo.series_meta(serie_a) or {}).get("study_uid") or vp.study_uid
    if perguntar:
        dlg = EscolhaDialog(tab.repo, study_a, serie_a, tab)
        if dlg.exec() != QDialog.Accepted:
            if dlg.em_lote:
                from ipe.ui.viewer import mudanca_lote_ui as ML
                return ML.executar_lote(tab)
            return None
        par = dlg.par()
        modo, limiar, min_ml = dlg.c_modo.currentData(), dlg.s_lim.value(), dlg.s_min.value()
    else:
        par = par or MU.escolher_par(tab.repo, study_a, serie_a)
    if par is None:
        QMessageBox.information(tab, tr("O que mudou?"), tr("Não achei exame anterior com uma série parecida com esta."))
        return None
    modo = modo or MU.modo_sugerido(par.desc_b)
    prog = QProgressDialog(tr("Comparando com o exame anterior…"), tr("Parar"), 0, 6, tab)
    prog.setWindowTitle(tr("O que mudou?"))
    prog.setWindowModality(Qt.WindowModal)
    prog.setMinimumDuration(200)

    def andar(feito, total, texto):
        prog.setMaximum(total)
        prog.setValue(feito)
        prog.setLabelText(tr("O que mudou?") + " — " + tr(texto) + "…")
        QApplication.processEvents()
        return not prog.wasCanceled()
    try:
        A, frames_a, res = _calcular_par(tab, serie_a, par, modo, limiar, min_ml, andar)
    except InterruptedError:
        prog.close()
        tab.status_message.emit(tr("Comparação interrompida."))
        return None
    except Exception as e:  # noqa: BLE001
        prog.close()
        log.exception("O que mudou?")
        QMessageBox.warning(tab, tr("O que mudou?"), tr("Não consegui comparar: {}").format(tr(str(e))))
        return None
    prog.close()
    try:
        gravados = _gravar_par(tab, res, A, frames_a, study_a, serie_a, par)
    except Exception:  # noqa: BLE001
        log.exception("gravar o O que mudou?")
        gravados = {}
        QMessageBox.warning(tab, tr("O que mudou?"), tr("Comparei, mas não consegui gravar as séries e os "
                                                       "achados; o registro do erro está no log."))
    _mostrar(tab, serie_a, gravados)
    if hasattr(tab, "achados_mudaram"):
        tab.achados_mudaram()
    try:
        from ipe.central.client_repo import upload_if_client
        upload_if_client(tab.repo, study_a)
    except Exception:  # noqa: BLE001
        pass
    dlg = ResultadoDialog(tab, res, par, tab)
    dlg.setAttribute(Qt.WA_DeleteOnClose, True)
    dlg.show()
    tab._mudanca_dialogo = dlg
    tab.status_message.emit(tr(MU.frase(res, par.data_b)))
    return res, gravados


def _calcular_par(tab, serie_a: str, par: MU.Par, modo, limiar, min_ml, progresso):
    A, frames_a = MU.volume_da_serie(tab.repo, serie_a, getattr(tab, "cache", None))
    B, _fb = MU.volume_da_serie(tab.repo, par.serie_b, getattr(tab, "cache", None))
    from ipe.imaging import registro_rigido as RR
    sa, sb = tab.repo.series_meta(serie_a) or {}, tab.repo.series_meta(par.serie_b) or {}
    metrica = RR.metrica_para(sa.get("modality", ""), sb.get("modality", ""), sa.get("description", ""),
                              sb.get("description", ""))
    res = MU.calcular(A, B, modo or MU.modo_sugerido(f"{sa.get('description') or ''} {par.desc_b}"),
                      limiar or MU.LIMIAR_Z, min_ml or MU.MIN_ML, metrica, progresso=progresso)
    return A, frames_a, res


def _gravar_par(tab, res, A, frames_a, study_a: str, serie_a: str, par: MU.Par) -> dict:
    db, storage = getattr(tab.repo, "db", None), getattr(tab, "storage_root", None)
    if db is None or storage is None:
        return {}
    from ipe import __version__
    return MU.gravar(res, A, frames_a, tab.repo, db, storage, study_a, serie_a, par, __version__)


def _mostrar(tab, serie_a: str, gravados: dict) -> None:
    """Atual (com o mapa) e o anterior registrado lado a lado, rolando juntos."""
    try:
        if hasattr(tab, "recarregar_series"):
            tab.recarregar_series()
        uid_ant = gravados.get("anterior")
        if uid_ant:
            tab.set_layout(1, 2)
            QApplication.processEvents()
            vps = list(tab.viewports)
            tab.load_series_into(vps[0], serie_a)
            tab.load_series_into(vps[1], uid_ant, como_serie=True)
        if hasattr(tab, "_reload_overlays"):
            tab._reload_overlays()
        if hasattr(tab, "update_reference_lines"):
            tab.update_reference_lines()
    except Exception:  # noqa: BLE001
        log.exception("mostrar o resultado do O que mudou?")
