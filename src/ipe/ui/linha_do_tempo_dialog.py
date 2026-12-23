"""Janela da linha do tempo do paciente (0.100.194): os números das IAs de todos os exames, num gráfico por biomarcador.

A conta fica em `ai/linha_do_tempo.py`. Aqui: a lista dos biomarcadores (os que mudaram primeiro, com ⚠), o gráfico
(datas na proporção do tempo; ponto vermelho = mudança relevante; ponto vazio = não comparável) e a tabela dos pontos.
Clique num ponto ou duplo clique na tabela abre aquele exame.
"""
from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QToolTip,
                               QVBoxLayout, QWidget)

from ipe.ai import linha_do_tempo as LT
from ipe.core.i18n import tr

log = logging.getLogger(__name__)


def _dt(d: str):
    try:
        return datetime.strptime(str(d), "%Y%m%d")
    except (TypeError, ValueError):
        return None


def _num(v: float) -> str:
    a = abs(v)
    casas = 0 if a >= 100 else (1 if a >= 10 else 2)
    return f"{v:.{casas}f}"


class Grafico(QWidget):
    """Um biomarcador ao longo do tempo."""
    abrir = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(220)
        self.setMouseTracking(True)
        self.bio: LT.Biomarcador | None = None
        self.exames: list[dict] = []
        self._alvos: list[tuple[QPointF, LT.Ponto]] = []

    def mostrar(self, bio, exames) -> None:
        self.bio, self.exames = bio, exames
        self.update()

    def _escala(self, r: QRectF):
        datas = [d for d in (_dt(e["data"]) for e in self.exames) if d] or [datetime.now()]
        t0, t1 = min(datas), max(datas)
        span = max((t1 - t0).total_seconds(), 1.0)
        vals = [p.valor for p in (self.bio.pontos if self.bio else [])] or [0.0, 1.0]
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            lo, hi = lo - (abs(lo) * 0.1 + 1), hi + (abs(hi) * 0.1 + 1)
        lo = min(lo, 0.0) if lo >= 0 and lo < 0.3 * hi else lo - 0.08 * (hi - lo)
        hi = hi + 0.12 * (hi - lo)

        def x(d):
            dd = _dt(d)
            f = 0.5 if dd is None or len(datas) == 1 else (dd - t0).total_seconds() / span
            return r.left() + f * r.width()

        def y(v):
            return r.bottom() - (v - lo) / (hi - lo) * r.height()
        return x, y, lo, hi

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        fg = pal.color(self.foregroundRole())
        p.fillRect(self.rect(), pal.color(self.backgroundRole()))
        r = QRectF(64, 26, max(self.width() - 90, 50), max(self.height() - 70, 50))
        self._alvos = []
        if self.bio is None or not self.bio.pontos:
            p.setPen(fg)
            p.drawText(self.rect(), Qt.AlignCenter, tr("Escolha um biomarcador à esquerda."))
            return
        x, y, lo, hi = self._escala(r)
        fraco = QColor(fg)
        fraco.setAlpha(60)
        p.setPen(QPen(fraco, 1))
        f = QFont(self.font())
        f.setPointSizeF(max(f.pointSizeF() - 1, 7))
        p.setFont(f)
        for i in range(5):
            v = lo + (hi - lo) * i / 4
            yy = y(v)
            p.setPen(QPen(fraco, 1))
            p.drawLine(QPointF(r.left(), yy), QPointF(r.right(), yy))
            p.setPen(fg)
            p.drawText(QRectF(0, yy - 8, 58, 16), Qt.AlignRight | Qt.AlignVCenter, _num(v))
        for e in self.exames:                       # todos os exames do paciente, com ou sem número
            xx = x(e["data"])
            p.setPen(QPen(fraco, 1, Qt.DotLine))
            p.drawLine(QPointF(xx, r.top()), QPointF(xx, r.bottom()))
            p.setPen(fg)
            p.drawText(QRectF(xx - 40, r.bottom() + 4, 80, 16), Qt.AlignCenter, LT._fmt_data(e["data"]))
        titulo = f"{tr(self.bio.ferramenta)} · {tr(self.bio.nome)}" + (f" ({self.bio.unidade})" if self.bio.unidade else "")
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(r.left(), 2, r.width(), 20), Qt.AlignLeft | Qt.AlignVCenter, titulo)
        pts = [(QPointF(x(q.data), y(q.valor)), q) for q in self.bio.pontos]
        linha = QPainterPath()
        for i, (pt, _q) in enumerate(pts):
            linha.moveTo(pt) if i == 0 else linha.lineTo(pt)
        azul = QColor(79, 179, 255)
        p.setPen(QPen(azul, 2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(linha)
        for pt, q in pts:
            cor = QColor(230, 70, 70) if q.relevante else azul
            if not q.comparavel:
                p.setPen(QPen(QColor(150, 150, 150), 2))
                p.setBrush(Qt.NoBrush)
            else:
                p.setPen(QPen(cor, 2))
                p.setBrush(cor)
            p.drawEllipse(pt, 5.5, 5.5)
            p.setPen(fg)
            p.drawText(QRectF(pt.x() - 40, pt.y() - 22, 80, 14), Qt.AlignCenter, _num(q.valor))
            self._alvos.append((pt, q))

    def _perto(self, pos) -> LT.Ponto | None:
        for pt, q in self._alvos:
            if (pt - QPointF(pos)).manhattanLength() < 12:
                return q
        return None

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        q = self._perto(e.position())
        if q is None:
            QToolTip.hideText()
            return
        partes = [f"{LT._fmt_data(q.data)}: {_num(q.valor)} {self.bio.unidade}".strip()]
        if q.variacao_ant is not None:
            partes.append(tr("do anterior: {}%").format(f"{q.variacao_ant:+.1f}"))
        if q.nota:
            partes.append(tr(q.nota))
        partes.append(tr("clique para abrir o exame"))
        QToolTip.showText(e.globalPosition().toPoint(), "\n".join(partes), self)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        q = self._perto(e.position())
        if q is not None:
            self.abrir.emit(q.study_uid)


class LinhaDoTempoDialog(QDialog):
    def __init__(self, repo, study_uid: str, abrir_exame=None, titulos: dict | None = None, parent=None):
        super().__init__(parent)
        self.repo, self.study_uid, self.abrir_exame, self.titulos = repo, study_uid, abrir_exame, titulos or {}
        self.setWindowTitle(tr("Linha do tempo do paciente"))
        self.resize(1000, 640)
        lay = QVBoxLayout(self)
        self.cab = QLabel()
        self.cab.setWordWrap(True)
        lay.addWidget(self.cab)
        sp = QSplitter(Qt.Horizontal)
        esq = QWidget()
        le = QVBoxLayout(esq)
        le.setContentsMargins(0, 0, 0, 0)
        self.so_mudou = QCheckBox(tr("Só os que mudaram"))
        self.so_mudou.toggled.connect(self._encher_lista)
        le.addWidget(self.so_mudou)
        self.lista = QListWidget()
        self.lista.currentRowChanged.connect(self._escolher)
        le.addWidget(self.lista)
        sp.addWidget(esq)
        dir_ = QWidget()
        ld = QVBoxLayout(dir_)
        ld.setContentsMargins(0, 0, 0, 0)
        self.grafico = Grafico()
        self.grafico.abrir.connect(self._abrir)
        ld.addWidget(self.grafico, 3)
        self.tabela = QTableWidget(0, 6)
        self.tabela.setHorizontalHeaderLabels([tr("Data"), tr("Valor"), tr("Do anterior (%)"), tr("Da base (%)"),
                                               tr("Exame"), tr("Nota")])
        self.tabela.horizontalHeader().setStretchLastSection(True)
        self.tabela.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabela.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabela.cellDoubleClicked.connect(lambda r, _c: self._abrir(self.tabela.item(r, 0).data(Qt.UserRole)))
        ld.addWidget(self.tabela, 2)
        sp.addWidget(dir_)
        sp.setSizes([300, 700])
        lay.addWidget(sp, 1)
        bt = QHBoxLayout()
        self.b_exp = QPushButton(tr("Exportar planilha…"))
        self.b_exp.clicked.connect(self.exportar)
        b_atu = QPushButton(tr("Atualizar"))
        b_atu.clicked.connect(self.atualizar)
        b_fec = QPushButton(tr("Fechar"))
        b_fec.clicked.connect(self.close)
        bt.addWidget(self.b_exp)
        bt.addWidget(b_atu)
        bt.addStretch(1)
        bt.addWidget(b_fec)
        lay.addLayout(bt)
        self.linha: LT.Linha | None = None
        self.atualizar()

    def atualizar(self) -> None:
        try:
            self.linha = LT.coletar(self.repo, self.study_uid, self.titulos)
        except Exception:  # noqa: BLE001
            log.exception("linha do tempo")
            self.linha = LT.Linha("", [], [])
        lin = self.linha
        n_mudou = sum(1 for b in lin.biomarcadores if b.mudou)
        self.cab.setText(tr("<b>{}</b> · {} exame(s) · {} número(s) de IA · {} com mudança a conferir").format(
            lin.paciente or "—", len(lin.exames), len(lin.biomarcadores), n_mudou)
            + ("" if lin.biomarcadores else "<br>" + tr("Nenhuma IA gravou números nos exames deste paciente ainda: "
                                                       "rode as IAs (ou o “O que mudou?”) e atualize.")))
        self.b_exp.setEnabled(bool(lin.biomarcadores))
        self._encher_lista()

    def _visiveis(self) -> list:
        bs = self.linha.biomarcadores if self.linha else []
        return [b for b in bs if b.mudou] if self.so_mudou.isChecked() else list(bs)

    def _encher_lista(self, *_a) -> None:
        self.lista.blockSignals(True)
        self.lista.clear()
        for b in self._visiveis():
            txt = ("⚠ " if b.mudou else "") + f"{tr(b.ferramenta)} · {tr(b.nome)}" + (f" ({b.unidade})" if b.unidade
                                                                                       else "")
            it = QListWidgetItem(txt + f"  [{len(b.pontos)}]")
            if b.mudou:
                it.setForeground(QColor(230, 90, 90))
            self.lista.addItem(it)
        self.lista.blockSignals(False)
        if self.lista.count():
            self.lista.setCurrentRow(0)
        else:
            self._escolher(-1)

    def _escolher(self, row: int) -> None:
        vis = self._visiveis()
        b = vis[row] if 0 <= row < len(vis) else None
        self.grafico.mostrar(b, self.linha.exames if self.linha else [])
        self.tabela.setRowCount(0)
        if b is None:
            return
        for p in b.pontos:
            r = self.tabela.rowCount()
            self.tabela.insertRow(r)
            vals = [LT._fmt_data(p.data), f"{_num(p.valor)} {b.unidade}".strip(),
                    "" if p.variacao_ant is None else f"{p.variacao_ant:+.1f}",
                    "" if p.variacao_base is None else f"{p.variacao_base:+.1f}", p.descricao,
                    tr(p.nota) if p.nota else ("" if p.comparavel else tr("não comparável"))]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 0:
                    it.setData(Qt.UserRole, p.study_uid)
                if p.relevante:
                    it.setForeground(QColor(230, 90, 90))
                self.tabela.setItem(r, c, it)

    def _abrir(self, study_uid: str) -> None:
        if study_uid and self.abrir_exame is not None:
            try:
                self.abrir_exame(study_uid)
            except Exception:  # noqa: BLE001
                log.exception("abrir o exame da linha do tempo")

    def exportar(self) -> str | None:
        if not self.linha or not self.linha.biomarcadores:
            return None
        caminho, _f = QFileDialog.getSaveFileName(self, tr("Exportar planilha…"), "linha_do_tempo.xlsx",
                                                  "Excel (*.xlsx)")
        if not caminho:
            return None
        try:
            LT.exportar(self.linha, caminho)
        except Exception as e:  # noqa: BLE001
            log.exception("exportar a linha do tempo")
            QMessageBox.warning(self, tr("Linha do tempo do paciente"), tr("Não consegui gravar: {}").format(e))
            return None
        return caminho


def abrir(parent, repo, study_uid: str, abrir_exame=None, titulos=None) -> LinhaDoTempoDialog:
    dlg = LinhaDoTempoDialog(repo, study_uid, abrir_exame, titulos, parent)
    dlg.setAttribute(Qt.WA_DeleteOnClose, True)
    dlg.show()
    return dlg
