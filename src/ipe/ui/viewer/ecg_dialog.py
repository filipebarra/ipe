"""Janela do ECG (0.100.183): velocidade, ganho, filtro e a frequência pelo DII. O desenho está em imaging/ecg.py."""
from __future__ import annotations

import logging

import pydicom
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout)

from ipe.imaging import ecg as E

log = logging.getLogger(__name__)


def quadro_de_ecg(vp) -> str | None:
    f = vp.current_frame() if vp is not None else None
    if f is None or f.is_virtual:
        return None
    try:
        ds = pydicom.dcmread(f.path, stop_before_pixels=False, force=True)
    except Exception:  # noqa: BLE001
        return None
    return f.path if E.tem_ecg(ds) else None


class EcgDialog(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent or tab)
        self.tab = tab
        self.setWindowTitle("ECG")
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.vel = QComboBox()
        for v in (12.5, 25.0, 50.0):
            self.vel.addItem(f"{v:g} mm/s", v)
        self.vel.setCurrentIndex(self.vel.findData(E.PARAMETROS["velocidade"]))
        self.ganho = QComboBox()
        for g in (5.0, 10.0, 20.0):
            self.ganho.addItem(f"{g:g} mm/mV", g)
        self.ganho.setCurrentIndex(self.ganho.findData(E.PARAMETROS["ganho"]))
        self.filtro = QCheckBox("Filtro (linha de base 0,5 Hz e ruído 40 Hz)")
        self.filtro.setChecked(bool(E.PARAMETROS["filtro"]))
        form.addRow("Velocidade:", self.vel)
        form.addRow("Ganho:", self.ganho)
        form.addRow("", self.filtro)
        lay.addLayout(form)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        dica = QLabel("A régua mede em mm no papel: a 25 mm/s, 1 mm = 40 ms; a 10 mm/mV, 1 mm = 0,1 mV. "
                      "O Ipê não interpreta o ECG.")
        dica.setWordWrap(True)
        dica.setStyleSheet("color:#999")
        lay.addWidget(dica)
        h = QHBoxLayout()
        b = QPushButton("Aplicar")
        b.clicked.connect(self.aplicar)
        h.addWidget(b)
        f = QPushButton("Fechar")
        f.clicked.connect(self.accept)
        h.addWidget(f)
        lay.addLayout(h)
        self._medir()

    def _medir(self) -> None:
        vp = getattr(self.tab, "active", None)
        caminho = quadro_de_ecg(vp)
        if caminho is None:
            self.info.setText("O quadro ativo não mostra um ECG (DICOM Waveform).")
            return
        e = E.ler(pydicom.dcmread(caminho, force=True))
        fc, rr = E.frequencia(e)
        canais = ", ".join(c.nome for c in e.canais)
        dur = max((len(c.mv) / c.fs for c in e.canais), default=0)
        from ipe.core.i18n import tr
        txt = tr(f"{len(e.canais)} canais ({canais}) · {dur:.1f} s · {e.canais[0].fs:g} Hz") if e.canais \
            else tr("Sem canais")
        if fc:
            txt += tr(f"<br><b>FC {fc:.0f} bpm</b> · RR {rr:.0f} ms (picos R em DII, para conferência)")
        self.info.setText(txt)

    def aplicar(self) -> None:
        E.PARAMETROS.update(velocidade=self.vel.currentData(), ganho=self.ganho.currentData(),
                            filtro=self.filtro.isChecked())
        for vp in getattr(self.tab, "viewports", []):
            f = vp.current_frame() if vp.frames else None
            if f is None or quadro_de_ecg(vp) is None:
                continue
            try:
                for fr in vp.frames:
                    self.tab.cache.discard(fr) if hasattr(self.tab.cache, "discard") else None
                vp._qimage_key = None
                vp._load_current()
                vp.update()
            except Exception:  # noqa: BLE001
                log.debug("redesenhar o ECG", exc_info=True)


def abrir_ecg(tab) -> EcgDialog:
    dlg = EcgDialog(tab)
    dlg.show()
    tab._ecg_dialog = dlg
    return dlg
