"""Janela "Endoscopia virtual" (0.100.183). A conta está em imaging/endoscopia.py.

Como começa: clicar (cursor 3D) num ponto dentro da luz — do cólon, da traqueia, de um vaso — e abrir a janela;
a câmera nasce ali e olha para o lado mais fundo. Teclas: W/S (ou ↑/↓) andam, A/D (←/→) viram, Q/E sobem e
descem a cabeça; arrastar com o mouse vira; a roda anda. "Piloto" segue sozinho pela luz. Os quadros 2D do exame
acompanham a câmera (a cruz e o corte vão junto).
"""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from ipe.imaging import endoscopia as EN

log = logging.getLogger(__name__)

MODOS = {"ar": ("Ar (cólon, brônquios, seios da face)", -500.0),
         "contraste": ("Contraste (vaso por dentro)", 150.0)}


class Tela(QLabel):
    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self.setMinimumSize(420, 420)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background:#000")
        self.setFocusPolicy(Qt.StrongFocus)
        self._ultimo = None

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self._ultimo = e.position()
        self.setFocus()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._ultimo is None:
            return
        d = e.position() - self._ultimo
        self._ultimo = e.position()
        self.dlg.cam.girar(-d.x() * 0.3, -d.y() * 0.3)
        self.dlg.atualizar(rapido=True)

    def mouseReleaseEvent(self, _e) -> None:  # noqa: N802
        self._ultimo = None
        self.dlg.atualizar()

    def wheelEvent(self, e) -> None:  # noqa: N802
        self.dlg.andar(2.0 if e.angleDelta().y() > 0 else -2.0)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        k = e.key()
        c = self.dlg.cam
        if k in (Qt.Key_W, Qt.Key_Up):
            self.dlg.andar(2.0)
        elif k in (Qt.Key_S, Qt.Key_Down):
            self.dlg.andar(-2.0)
        elif k in (Qt.Key_A, Qt.Key_Left):
            c.girar(5, 0)
            self.dlg.atualizar()
        elif k in (Qt.Key_D, Qt.Key_Right):
            c.girar(-5, 0)
            self.dlg.atualizar()
        elif k == Qt.Key_Q:
            c.girar(0, 5)
            self.dlg.atualizar()
        elif k == Qt.Key_E:
            c.girar(0, -5)
            self.dlg.atualizar()
        elif k == Qt.Key_Space:
            self.dlg.b_piloto.toggle()
        else:
            super().keyPressEvent(e)


class EndoscopiaDialog(QDialog):
    def __init__(self, tab, grade: EN.Grade, inicio: np.ndarray, modo: str = "ar", parent=None):
        super().__init__(parent or tab)
        self.tab = tab
        self.g = grade
        self.setWindowTitle("Endoscopia virtual")
        self.resize(640, 720)
        self.modo = modo
        self.cam = EN.Camera(np.asarray(inicio, float), [0, 0, 1.0], [0, -1.0, 0])
        lay = QVBoxLayout(self)
        topo = QHBoxLayout()
        self.c_modo = QComboBox()
        for k, (rot, _l) in MODOS.items():
            self.c_modo.addItem(rot, k)
        self.c_modo.setCurrentIndex(list(MODOS).index(modo))
        self.c_modo.currentIndexChanged.connect(self._mudou_modo)
        topo.addWidget(QLabel("Luz com:"))
        topo.addWidget(self.c_modo)
        self.limiar = QSpinBox()
        self.limiar.setRange(-1000, 3000)
        self.limiar.setValue(int(MODOS[modo][1]))
        self.limiar.setPrefix("limiar ")
        self.limiar.valueChanged.connect(lambda _v: self.atualizar())
        topo.addWidget(self.limiar)
        self.fov = QSpinBox()
        self.fov.setRange(40, 140)
        self.fov.setValue(90)
        self.fov.setSuffix("°")
        self.fov.valueChanged.connect(self._mudou_fov)
        topo.addWidget(self.fov)
        topo.addStretch(1)
        lay.addLayout(topo)
        self.tela = Tela(self)
        lay.addWidget(self.tela, 1)
        baixo = QHBoxLayout()
        self.b_piloto = QPushButton("Piloto")
        self.b_piloto.setCheckable(True)
        self.b_piloto.toggled.connect(self._piloto)
        baixo.addWidget(self.b_piloto)
        b = QPushButton("Virar para trás")
        b.clicked.connect(lambda: (self.cam.girar(180, 0), self.atualizar()))
        baixo.addWidget(b)
        self.b_sinc = QCheckBox("Quadros acompanham")
        self.b_sinc.setChecked(True)
        baixo.addWidget(self.b_sinc)
        b2 = QPushButton("Salvar imagem…")
        b2.clicked.connect(self.salvar_png)
        baixo.addWidget(b2)
        baixo.addStretch(1)
        self.info = QLabel()
        baixo.addWidget(self.info)
        lay.addLayout(baixo)
        lay.addWidget(QLabel("W/S ou ↑/↓ andam · A/D ou ←/→ viram · Q/E olham para cima/baixo · arrastar vira · "
                             "roda anda · espaço liga o piloto"))
        self.quadro: EN.Quadro | None = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._passo_do_piloto)
        self.olhar_para_o_fundo()
        self.atualizar()

    # ------------------------------------------------------------------
    def _mudou_modo(self) -> None:
        self.modo = self.c_modo.currentData()
        self.limiar.blockSignals(True)
        self.limiar.setValue(int(MODOS[self.modo][1]))
        self.limiar.blockSignals(False)
        self.atualizar()

    def _mudou_fov(self, v: int) -> None:
        self.cam.fov = float(v)
        self.atualizar()

    def olhar_para_o_fundo(self) -> None:
        """Começa olhando para a direção mais livre (das 26 em volta)."""
        dirs = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
                         if (x, y, z) != (0, 0, 0)], float)
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        d = EN.distancias(self.g, self.cam.pos, dirs, float(self.limiar.value()), self.modo, 150.0)
        d = np.where(np.isfinite(d), d, 1e6)
        if d.max() > 0:
            self.cam.frente = dirs[int(np.argmax(d))]
            self.cam.__post_init__()

    def renderizar(self, rapido: bool = False) -> EN.Quadro:
        n = 128 if rapido else 320
        return EN.renderizar(self.g, self.cam, n, n, float(self.limiar.value()), self.modo)

    def atualizar(self, rapido: bool = False) -> None:
        self.quadro = self.renderizar(rapido)
        a = np.ascontiguousarray(self.quadro.rgb)
        img = QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888).copy()
        self.tela.setPixmap(QPixmap.fromImage(img).scaled(self.tela.size(), Qt.KeepAspectRatio,
                                                          Qt.SmoothTransformation))
        p = self.quadro.profundidade
        c = p[p.shape[0] // 2, p.shape[1] // 2]
        self.info.setText(f"à frente: {c:.0f} mm" if np.isfinite(c) else "à frente: livre")
        if not rapido:
            self.sincronizar()

    def andar(self, mm: float) -> None:
        self.cam.andar(mm)
        v = self.g.valor(self.cam.pos[None])[0]
        dentro_da_parede = np.isnan(v) or ((v > self.limiar.value()) if self.modo == "ar"
                                           else (v < self.limiar.value()))
        if dentro_da_parede:
            self.cam.andar(-mm)              # não atravessa a parede
        self.atualizar()

    def sincronizar(self) -> None:
        if not self.b_sinc.isChecked():
            return
        for vp in getattr(self.tab, "viewports", []):
            if getattr(vp, "_img", None) is None or getattr(vp, "render3d", None) is not None:
                continue
            try:
                vp.go_to_point(self.cam.pos)
                vp.cursor_point = self.cam.pos.copy()
                vp.update()
            except Exception:  # noqa: BLE001
                log.debug("endoscopia: quadro sem geometria", exc_info=True)

    # ------------------------------------------------------------------ piloto
    def _piloto(self, ligado: bool) -> None:
        if ligado:
            self._timer.start(60)
        else:
            self._timer.stop()
            self.atualizar()

    def _passo_do_piloto(self) -> None:
        q = self.renderizar(rapido=True)
        if not EN.piloto(self.cam, q, self.g, float(self.limiar.value()), self.modo):
            self.b_piloto.setChecked(False)
            return
        self.atualizar(rapido=True)
        self.sincronizar()

    # ------------------------------------------------------------------
    def salvar_png(self, caminho: str | None = None) -> str | None:
        if caminho is None:
            caminho, _ = QFileDialog.getSaveFileName(self, "Salvar imagem", "endoscopia.png", "PNG (*.png)")
            if not caminho:
                return None
        q = self.renderizar()
        a = np.ascontiguousarray(q.rgb)
        QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888).copy().save(caminho)
        return caminho

    def closeEvent(self, e) -> None:  # noqa: N802
        self._timer.stop()
        super().closeEvent(e)


def abrir_endoscopia(tab) -> EndoscopiaDialog | None:
    from ipe.imaging.render3d import Renderer3D
    vp = getattr(tab, "active", None)
    if vp is None or getattr(vp, "_img", None) is None or not getattr(vp, "series_uid", ""):
        QMessageBox.information(tab, "Endoscopia virtual", "Abra uma série de TC ou RM num quadro.")
        return None
    inicio = getattr(vp, "cursor_point", None)
    if inicio is None:
        QMessageBox.information(tab, "Endoscopia virtual",
                                "Marque primeiro, com a ferramenta cursor 3D (tecla X), um ponto dentro da luz — "
                                "do cólon, da traqueia, de um vaso — e abra de novo.")
        return None
    vol = tab._volume_for(vp, vp.series_uid)
    if vol is None:
        return None
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        r = Renderer3D(vol, max_dim=int(tab.settings.get("viewer.render3d_size", 256)))
    finally:
        QApplication.restoreOverrideCursor()
    g = EN.Grade.do_renderizador(r)
    v = g.valor(np.asarray(inicio, float)[None])[0]
    modo = "ar" if (not np.isnan(v) and v < -300) else "contraste"
    dlg = EndoscopiaDialog(tab, g, np.asarray(inicio, float), modo)
    dlg.show()
    tab._endoscopia_dialog = dlg
    return dlg
