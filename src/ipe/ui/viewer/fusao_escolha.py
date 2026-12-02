"""0.100.156: janela "Escolher fusões" — marca as séries de base (TC, RM…) e as séries a sobrepor (PET…); cada
combinação vira um quadro. Serve para fundir várias TCs (corpo todo, neuro, pulmão) com um ou mais PETs."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QVBoxLayout)

MAX_QUADROS = 9


def _texto(s) -> str:
    return f"{s.modality}  Se {s.series_number}  {s.description}  ({s.num_images} im)"


class FusoesDialog(QDialog):
    def __init__(self, parent, series: list):
        super().__init__(parent)
        self.setWindowTitle("Escolher fusões")
        self.setMinimumSize(760, 420)
        sobre = [s for s in series if (s.modality or "").upper() in ("PT", "NM")]
        base = [s for s in series if (s.modality or "").upper() not in ("PT", "NM")]
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Marque as séries de base e as que vão sobrepor a elas. Cada combinação vira um "
                             "quadro (até 9), todos andando juntos."))
        cols = QHBoxLayout()
        self.lista_base = self._lista("Base (TC, RM…)", base, cols)
        self.lista_sobre = self._lista("Sobrepor (PET, medicina nuclear…)", sobre, cols)
        lay.addLayout(cols)
        self.resumo = QLabel("")
        lay.addWidget(self.resumo)
        self.botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botoes.button(QDialogButtonBox.Ok).setText("Montar")
        self.botoes.accepted.connect(self.accept)
        self.botoes.rejected.connect(self.reject)
        lay.addWidget(self.botoes)
        self._sugerir()
        for lst in (self.lista_base, self.lista_sobre):
            lst.itemChanged.connect(self._atualizar)
        self._atualizar()

    def _lista(self, titulo: str, series: list, onde) -> QListWidget:
        col = QVBoxLayout()
        col.addWidget(QLabel(titulo))
        lst = QListWidget()
        for s in sorted(series, key=lambda x: x.series_number):
            it = QListWidgetItem(_texto(s))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            it.setData(Qt.UserRole, s.series_uid)
            lst.addItem(it)
        col.addWidget(lst)
        onde.addLayout(col)
        return lst

    def _sugerir(self) -> None:
        """Pré-marca só o óbvio: a TC com mais cortes e o PET corrigido (AC) — o resto é escolha dele."""
        for lst, series_n in ((self.lista_base, None), (self.lista_sobre, None)):
            melhor, n_melhor = None, -1
            for i in range(lst.count()):
                it = lst.item(i)
                txt = it.text().upper()
                n = int(txt.rsplit("(", 1)[-1].split(" ")[0]) if "(" in txt else 0
                n += 100000 if ("NAC" not in txt and "NON" not in txt and "UNCORR" not in txt) else 0
                if n > n_melhor:
                    melhor, n_melhor = it, n
            if melhor is not None:
                melhor.setCheckState(Qt.Checked)

    @staticmethod
    def _marcadas(lst: QListWidget) -> list[str]:
        return [lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked]

    def pares(self) -> list[tuple[str, str]]:
        return [(b, s) for b in self._marcadas(self.lista_base) for s in self._marcadas(self.lista_sobre)][:MAX_QUADROS]

    def _atualizar(self, *_a) -> None:
        n = len(self._marcadas(self.lista_base)) * len(self._marcadas(self.lista_sobre))
        extra = f" (só os {MAX_QUADROS} primeiros cabem)" if n > MAX_QUADROS else ""
        self.resumo.setText(f"{n} quadro(s) de fusão{extra}" if n else "Marque pelo menos uma de cada lado.")
        self.botoes.button(QDialogButtonBox.Ok).setEnabled(n > 0)
