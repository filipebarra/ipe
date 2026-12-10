"""Janela "DTI e tratografia" (0.100.183). A conta está em imaging/dti.py."""
from __future__ import annotations

import logging
import math

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QMessageBox, QProgressDialog, QPushButton, QSlider,
                               QSpinBox, QVBoxLayout)

from ipe.imaging import dti as D

log = logging.getLogger(__name__)


def candidatos(tab) -> list[tuple[str, str]]:
    from ipe.imaging.difusao import parece_difusao
    from ipe.ui.viewer.aplicacoes import TIPOS, casa, termos
    dti = termos(TIPOS["dti"][1])
    out = []
    for s in tab.series:
        if s.study_uid != tab.study_uid or (s.modality or "").upper() != "MR" or (s.num_images or 0) < 14:
            continue
        d = s.description or ""
        if casa(d, dti) or parece_difusao(d):
            out.append((s.series_uid, f"{s.series_number or ''} {d} ({s.num_images} im)".strip()))
    return out


class Vista3D(QLabel):
    """Os tratos em 3D (projeção ortográfica), girados com o mouse."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 360)
        self.setStyleSheet("background:#000")
        self.linhas: list[np.ndarray] = []
        self.cores: list[tuple] = []
        self.esc = np.ones(3)
        self.az, self.el = 30.0, 20.0
        self._ultimo = None

    def definir(self, linhas, cores, esc) -> None:
        self.linhas, self.cores, self.esc = linhas, cores, np.asarray(esc, float)
        self.redesenhar()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self._ultimo = e.position()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._ultimo is None:
            return
        d = e.position() - self._ultimo
        self._ultimo = e.position()
        self.az = (self.az + d.x() * 0.6) % 360
        self.el = max(-89.0, min(89.0, self.el - d.y() * 0.6))
        self.redesenhar()

    def mouseReleaseEvent(self, _e) -> None:  # noqa: N802
        self._ultimo = None

    def imagem(self) -> QImage:
        w, h = max(self.width(), 360), max(self.height(), 360)
        img = QImage(w, h, QImage.Format_RGB32)
        img.fill(QColor(0, 0, 0))
        if not self.linhas:
            return img
        a, e = math.radians(self.az), math.radians(self.el)
        Rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        Rx = np.array([[1, 0, 0], [0, math.cos(e), -math.sin(e)], [0, math.sin(e), math.cos(e)]])
        R = Rx @ Rz
        todos = np.vstack(self.linhas) * self.esc
        centro = todos.mean(0)
        raio = float(np.max(np.linalg.norm(todos - centro, axis=1))) or 1.0
        k = 0.45 * min(w, h) / raio
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        proj = []
        for pts, cor in zip(self.linhas, self.cores):
            q = ((pts * self.esc - centro) @ R.T)
            proj.append((float(q[:, 2].mean()), q, cor))
        proj.sort(key=lambda x: x[0])
        for _z, q, cor in proj:
            p.setPen(QPen(QColor(*cor), 1.2))
            xy = [QPointF(w / 2 + x * k, h / 2 - y * k) for x, y in q[:, :2]]
            for u, v in zip(xy, xy[1:]):
                p.drawLine(u, v)
        p.end()
        return img

    def redesenhar(self) -> None:
        self.setPixmap(QPixmap.fromImage(self.imagem()))


class DtiDialog(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent or tab)
        self.tab = tab
        self.aq: D.Aquisicao | None = None
        self.t: D.Tensor | None = None
        self.linhas: list[np.ndarray] = []
        self.cor = None
        self.setWindowTitle("DTI — FA, MD e tratografia")
        self.resize(1000, 700)
        lay = QHBoxLayout(self)
        esq = QVBoxLayout()
        form = QFormLayout()
        self.c_serie = QComboBox()
        for uid, rot in candidatos(tab):
            self.c_serie.addItem(rot, uid)
        form.addRow("Série de difusão:", self.c_serie)
        inv = QHBoxLayout()
        self.inv = [QCheckBox(f"inverter {e}") for e in "xyz"]
        for c in self.inv:
            inv.addWidget(c)
        form.addRow("Gradientes:", inv)
        esq.addLayout(form)
        b = QPushButton("Calcular o tensor (FA, MD)")
        b.clicked.connect(self.calcular)
        esq.addWidget(b)
        self.previa = QLabel()
        self.previa.setMinimumSize(300, 300)
        self.previa.setAlignment(Qt.AlignCenter)
        self.previa.setStyleSheet("background:#000")
        esq.addWidget(self.previa, 1)
        self.corte = QSlider(Qt.Horizontal)
        self.corte.valueChanged.connect(lambda _v: self._mostrar_corte())
        esq.addWidget(self.corte)
        f2 = QFormLayout()
        self.semente = QComboBox()
        self.semente.addItem("ROI selecionada no quadro ativo", "roi")
        self.semente.addItem("Cérebro inteiro (FA ≥ 0,3)", "cerebro")
        f2.addRow("Sementes:", self.semente)
        self.fa_min = QDoubleSpinBox()
        self.fa_min.setRange(0.05, 0.6)
        self.fa_min.setSingleStep(0.05)
        self.fa_min.setValue(0.2)
        f2.addRow("FA mínimo:", self.fa_min)
        self.ang = QSpinBox()
        self.ang.setRange(10, 90)
        self.ang.setValue(45)
        self.ang.setSuffix("°")
        f2.addRow("Curva máxima:", self.ang)
        self.comp = QSpinBox()
        self.comp.setRange(5, 200)
        self.comp.setValue(20)
        self.comp.setSuffix(" mm")
        f2.addRow("Comprimento mínimo:", self.comp)
        esq.addLayout(f2)
        b2 = QPushButton("Tratografia")
        b2.clicked.connect(self.tratos)
        esq.addWidget(b2)
        lay.addLayout(esq, 1)
        dir_ = QVBoxLayout()
        self.v3d = Vista3D()
        dir_.addWidget(self.v3d, 1)
        self.info = QLabel("Arraste na vista para girar os tratos.")
        self.info.setWordWrap(True)
        dir_.addWidget(self.info)
        h = QHBoxLayout()
        self.b_quadro = QCheckBox("Tratos nos quadros")
        self.b_quadro.toggled.connect(self.mostrar_nos_quadros)
        h.addWidget(self.b_quadro)
        b3 = QPushButton("Salvar FA e FA colorido")
        b3.clicked.connect(self.salvar_mapas)
        h.addWidget(b3)
        b4 = QPushButton("Exportar .trk")
        b4.clicked.connect(self.exportar_trk)
        h.addWidget(b4)
        dir_.addLayout(h)
        lay.addLayout(dir_, 1)

    # ------------------------------------------------------------------ tensor
    def calcular(self) -> bool:
        uid = self.c_serie.currentData()
        if not uid:
            QMessageBox.information(self, "DTI", "Este exame não tem série de difusão com direções.")
            return False
        dlg = QProgressDialog("Lendo a difusão…", "Cancelar", 0, 100, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)

        def prog(k, n):
            dlg.setMaximum(n)
            dlg.setValue(k)
            QApplication.processEvents()
            return not dlg.wasCanceled()
        from ipe.imaging.series import Frame, read_frame

        def ler(caminho):
            return np.asarray(read_frame(Frame(caminho, 0, "", 0)).pixels, np.float32)
        try:
            self.aq = D.montar_da_serie(self.tab.repo, uid, ler, tuple(c.isChecked() for c in self.inv), prog)
            dlg.setLabelText("Ajustando o tensor…")
            self.t = D.ajustar(self.aq, progresso=prog)
        except (D.DtiErro, InterruptedError) as e:
            dlg.close()
            QMessageBox.information(self, "DTI", f"Não deu: {e}.")
            return False
        except Exception as e:  # noqa: BLE001
            dlg.close()
            log.exception("DTI")
            QMessageBox.warning(self, "DTI", f"Não deu:\n{e}")
            return False
        dlg.close()
        self.cor = D.fa_colorido(self.t, self.aq.orientacao)
        self.corte.setRange(0, self.t.fa.shape[0] - 1)
        self.corte.setValue(self.t.fa.shape[0] // 2)
        self._mostrar_corte()
        n_dir = int((self.aq.bs > 50).sum())
        self.info.setText(f"{n_dir} direções, b = {int(self.aq.bs.max())}; FA mediano na substância branca "
                          f"(FA > 0,2): {np.median(self.t.fa[self.t.fa > 0.2]) if (self.t.fa > 0.2).any() else 0:.2f}")
        return True

    def _mostrar_corte(self) -> None:
        if self.cor is None:
            return
        z = self.corte.value()
        a = np.ascontiguousarray(self.cor[z])
        q = QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888).copy()
        self.previa.setPixmap(QPixmap.fromImage(q).scaled(self.previa.size(), Qt.KeepAspectRatio,
                                                          Qt.SmoothTransformation))

    # ------------------------------------------------------------------ tratos
    def _voxel_do_paciente(self, p: np.ndarray) -> np.ndarray:
        o = self.aq.orientacao
        dx, dy, dz = self.aq.pixel_mm
        M = np.column_stack([o[:3] * dx, o[3:] * dy, self.aq.passo if np.linalg.norm(self.aq.passo) > 0
                             else np.cross(o[:3], o[3:]) * dz])
        return np.linalg.solve(M, (np.asarray(p, float) - self.aq.origem).T).T

    def _paciente_do_voxel(self, v: np.ndarray) -> np.ndarray:
        o = self.aq.orientacao
        dx, dy, dz = self.aq.pixel_mm
        M = np.column_stack([o[:3] * dx, o[3:] * dy, self.aq.passo if np.linalg.norm(self.aq.passo) > 0
                             else np.cross(o[:3], o[3:]) * dz])
        return self.aq.origem + np.asarray(v, float) @ M.T

    def _sementes_da_roi(self) -> np.ndarray | None:
        from ipe.imaging import measure as M
        vp = getattr(self.tab, "active", None)
        a = getattr(vp, "selected", None) if vp is not None else None
        if a is None or a.kind not in ("ellipse", "rect", "polygon") or vp._img is None:
            return None
        r = M.roi_mask(a.kind, a.points, vp._img.pixels.shape[:2])
        if r is None:
            return None
        (sy, sx), m = r
        jj, ii = np.nonzero(m)
        pts = [vp.pixel_to_patient(float(i + sx.start) + 0.5, float(j + sy.start) + 0.5) for i, j in zip(ii, jj)]
        pts = np.array([p for p in pts if p is not None])
        if not len(pts):
            return None
        return self._voxel_do_paciente(pts)

    def tratos(self) -> int:
        if self.t is None and not self.calcular():
            return 0
        if self.semente.currentData() == "roi":
            sem = self._sementes_da_roi()
            if sem is None:
                QMessageBox.information(self, "DTI", "Selecione uma ROI (elipse, retângulo ou polígono) num quadro "
                                        "com a cabeça (a difusão, o FA ou outra série do exame).")
                return 0
        else:
            sem = D.sementes_do_cerebro(self.t, cada=3)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.linhas = D.tratografia(self.t, sem, self.aq.pixel_mm, self.fa_min.value(), float(self.ang.value()),
                                        comp_min_mm=float(self.comp.value()))
        finally:
            QApplication.restoreOverrideCursor()
        cores = [D.cor_da_linha(l, self.aq.orientacao) for l in self.linhas]
        self.v3d.definir(self.linhas, cores, self.aq.pixel_mm)
        self.info.setText(f"{len(self.linhas)} tratos de {len(sem)} sementes. Arraste na vista para girar.")
        if self.b_quadro.isChecked():
            self.mostrar_nos_quadros(True)
        return len(self.linhas)

    def mostrar_nos_quadros(self, ligado: bool) -> None:
        tratos = [(self._paciente_do_voxel(l), D.cor_da_linha(l, self.aq.orientacao)) for l in self.linhas] \
            if (ligado and self.linhas and self.aq is not None) else []

        def pintor(vp, p, tratos=tratos):
            esp = 3.0
            for pts, cor in tratos:
                prev = None
                for q in pts[::2]:
                    r = vp.patient_to_pixel(q)
                    if r is None or abs(r[2]) > esp:
                        prev = None
                        continue
                    w = vp.image_to_widget(QPointF(r[0], r[1]))
                    if prev is not None:
                        p.setPen(QPen(QColor(*cor), 1.5))
                        p.drawLine(prev, w)
                    prev = w
        for vp in getattr(self.tab, "viewports", []):
            lst = [f for f in (getattr(vp, "pintores_extras", None) or []) if getattr(f, "_dti", False) is False]
            if tratos:
                pintor._dti = True
                lst.append(pintor)
            vp.pintores_extras = lst
            vp.update()

    # ------------------------------------------------------------------ saídas
    def salvar_mapas(self) -> list[str]:
        from ipe.imaging import derived as D2
        from ipe.imaging.volume import MPRPlane, Volume
        if self.t is None:
            return []
        storage = getattr(self.tab, "storage_root", None)
        if storage is None:
            return []
        o = self.aq.orientacao
        uids = []
        src = (self.aq.fontes[0] if self.aq.fontes else
               self.tab.repo.instances_for_series(self.c_serie.currentData())[0]["path"])
        for nome, dados, janela in (("FA", self.t.fa, (1.0, 0.5)), ("MD", self.t.md, (2.0, 1.0))):
            vol = Volume(data=dados.astype(np.float32), origin=self.aq.origem, row_dir=o[:3], col_dir=o[3:],
                         slice_vec=self.aq.passo, dx=self.aq.pixel_mm[0], dy=self.aq.pixel_mm[1], window=janela,
                         source_path=src)
            pl = MPRPlane(vol, 0)
            pl.image_type = ["DERIVED", "SECONDARY", "DTI", nome]
            pl.parametros = lambda n=nome: f"DTI: {n}; tensor por mínimos quadrados; {int((self.aq.bs > 50).sum())} " \
                                           f"direções"
            uid, _s = D2.save_plane_series(pl, self.tab.repo.db, storage, description=f"DTI {nome} · Ipê",
                                           series_number=D.SERIE_DTI)
            uids.append(uid)
        # FA colorido: Secondary Capture em RGB, um por corte
        fontes = self.aq.fontes or [src] * self.cor.shape[0]
        itens = [(self.cor[z], fontes[z]) for z in range(self.cor.shape[0])]
        try:
            from ipe.imaging.derived import save_secondary_capture_stack
            r = save_secondary_capture_stack(itens, self.tab.repo.db, storage, "DTI FA colorido · Ipê",
                                             series_number=D.SERIE_DTI)
            uids.append(r[0] if isinstance(r, tuple) else r)
        except Exception:  # noqa: BLE001
            log.exception("FA colorido")
        self.tab.recarregar_series()
        self.tab.status_message.emit("FA, MD e FA colorido salvos como séries.")
        return uids

    def exportar_trk(self, caminho: str | None = None) -> str | None:
        if not self.linhas:
            QMessageBox.information(self, "DTI", "Faça a tratografia antes.")
            return None
        if caminho is None:
            caminho, _ = QFileDialog.getSaveFileName(self, "Exportar tratos", "tratos.trk", "TrackVis (*.trk)")
            if not caminho:
                return None
        D.salvar_trk(caminho, self.linhas, self.t.fa.shape, self.aq.pixel_mm)
        self.info.setText(f"{len(self.linhas)} tratos exportados para {caminho}.")
        return caminho

    def closeEvent(self, e) -> None:  # noqa: N802
        self.b_quadro.setChecked(False)
        super().closeEvent(e)


def abrir_dti(tab) -> DtiDialog:
    dlg = DtiDialog(tab)
    dlg.show()
    tab._dti_dialog = dlg
    return dlg
