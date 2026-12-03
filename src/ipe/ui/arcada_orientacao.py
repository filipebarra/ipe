"""Janela para reorientar a arcada dentária: inclinação (frente–trás) e rotação (direita–esquerda) em graus."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QDoubleSpinBox, QFormLayout, QLabel, QPushButton, QVBoxLayout

from ipe.core.i18n import tr


class ArcadaOrientacaoDialog(QDialog):
    mudou = Signal(float, float)           # pitch, roll (graus)

    def __init__(self, pitch: float = 0.0, roll: float = 0.0, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Orientação da arcada"))
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("Incline a vertical até ficar perpendicular ao plano oclusal.\n"
                                "A panorâmica e os cortes transversais acompanham.")))
        form = QFormLayout()
        self.s_pitch = self._spin(pitch)
        self.s_roll = self._spin(roll)
        form.addRow(tr("Frente–trás (°)"), self.s_pitch)
        form.addRow(tr("Direita–esquerda (°)"), self.s_roll)
        lay.addLayout(form)
        b = QPushButton(tr("Zerar"))
        b.clicked.connect(lambda: (self.s_pitch.setValue(0), self.s_roll.setValue(0)))
        lay.addWidget(b)

    def _spin(self, v: float) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(-45.0, 45.0)
        s.setSingleStep(1.0)
        s.setValue(v)
        s.setKeyboardTracking(False)
        s.valueChanged.connect(lambda _=0: self.mudou.emit(self.s_pitch.value(), self.s_roll.value()))
        return s
