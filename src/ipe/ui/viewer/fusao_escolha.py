"""0.100.156: janela "Escolher fusões" — cada linha é UM par: a série de base (TC, RM…) e a série que se sobrepõe a
ela (PET…). Serve para fundir a TC do corpo todo com um PET e a TC de pulmão com outro, por exemplo."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

MAX_QUADROS = 9


def _texto(s) -> str:
    return f"{s.modality}  Se {s.series_number}  {s.description}  ({s.num_images} im)"


def _tamanho(s) -> int:
    t = (s.description or "").upper()
    ruim = any(x in t for x in ("NAC", "NON", "UNCORR"))
    return int(s.num_images or 0) + (0 if ruim else 100000)


class FusoesDialog(QDialog):
    def __init__(self, parent, series: list, titulo: str = "Escolher fusões"):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setMinimumSize(820, 380)
        self.sobre = [s for s in series if (s.modality or "").upper() in ("PT", "NM")]
        self.base = [s for s in series if (s.modality or "").upper() not in ("PT", "NM")]
        self.linhas: list[tuple[QWidget, QComboBox, QComboBox]] = []
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Cada linha é uma fusão: escolha a série de base (TC, RM…) e a série que se sobrepõe a "
                             "ela (PET…). Até 9 fusões, todas andando juntas."))
        cab = QHBoxLayout()
        cab.addWidget(QLabel("Base (TC, RM…)"), 1)
        cab.addWidget(QLabel("Sobrepor (PET, medicina nuclear…)"), 1)
        cab.addSpacing(70)
        lay.addLayout(cab)
        self.corpo = QVBoxLayout()
        miolo = QWidget()
        miolo.setLayout(self.corpo)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(miolo)
        lay.addWidget(rolagem, 1)
        self.corpo.addStretch(1)
        self.mais = QPushButton("＋ Outra fusão")
        self.mais.clicked.connect(lambda: self._nova())
        lay.addWidget(self.mais, 0, Qt.AlignLeft)
        self.botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botoes.button(QDialogButtonBox.Ok).setText("Montar")
        self.botoes.accepted.connect(self.accept)
        self.botoes.rejected.connect(self.reject)
        lay.addWidget(self.botoes)
        self._nova(sugerir=True)
        self._atualizar()

    def _combo(self, series: list, escolhida=None) -> QComboBox:
        c = QComboBox()
        for s in sorted(series, key=lambda x: x.series_number):
            c.addItem(_texto(s), s.series_uid)
        if escolhida is not None:
            i = c.findData(escolhida.series_uid)
            if i >= 0:
                c.setCurrentIndex(i)
        return c

    def _nova(self, sugerir: bool = False) -> None:
        if len(self.linhas) >= MAX_QUADROS:
            return
        melhor_b = max(self.base, key=lambda s: int(s.num_images or 0), default=None) if sugerir else None
        melhor_s = max(self.sobre, key=_tamanho, default=None) if sugerir else None
        if not sugerir and self.linhas:                       # a linha nova começa igual à anterior (só troca o que quiser)
            ant_b, ant_s = self.linhas[-1][1], self.linhas[-1][2]
            melhor_b = next((s for s in self.base if s.series_uid == ant_b.currentData()), None)
            melhor_s = next((s for s in self.sobre if s.series_uid == ant_s.currentData()), None)
        linha = QWidget()
        h = QHBoxLayout(linha)
        h.setContentsMargins(0, 0, 0, 0)
        cb, cs = self._combo(self.base, melhor_b), self._combo(self.sobre, melhor_s)
        h.addWidget(cb, 1)
        h.addWidget(QLabel("＋"))
        h.addWidget(cs, 1)
        tira = QPushButton("Tirar")
        tira.clicked.connect(lambda _=False, w=linha: self._tirar(w))
        h.addWidget(tira)
        self.linhas.append((linha, cb, cs))
        self.corpo.insertWidget(self.corpo.count() - 1, linha)
        self._atualizar()

    def _tirar(self, w: QWidget) -> None:
        self.linhas = [x for x in self.linhas if x[0] is not w]
        w.setParent(None)
        w.deleteLater()
        self._atualizar()

    def pares(self) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for _w, cb, cs in self.linhas:
            par = (cb.currentData(), cs.currentData())
            if par[0] and par[1] and par not in out:
                out.append(par)
        return out

    def _atualizar(self) -> None:
        self.mais.setEnabled(len(self.linhas) < MAX_QUADROS)
        self.botoes.button(QDialogButtonBox.Ok).setEnabled(bool(self.base and self.sobre and self.linhas))
