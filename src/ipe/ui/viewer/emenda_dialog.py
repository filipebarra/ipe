"""Janela "Emendar séries…" (0.100.183). A conta está em imaging/emenda.py.

Volumes (estações de RM/TC com posição no espaço) ou imagens (radiografias em partes). Mostra a prévia antes de
gravar; nas imagens, cada junção pode ser corrigida à mão (linha e deslocamento horizontal, em pixels).
"""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox, QProgressDialog, QPushButton,
                               QSpinBox, QTableWidget, QVBoxLayout, QWidget)

from ipe.imaging import emenda as E

log = logging.getLogger(__name__)


def _para_qimage(a: np.ndarray, lo: float | None = None, hi: float | None = None) -> QImage:
    a = np.asarray(a, np.float32)
    if lo is None or hi is None:
        lo, hi = np.percentile(a, 1), np.percentile(a, 99.5)
    g = np.clip((a - lo) / max(hi - lo, 1e-6) * 255, 0, 255).astype(np.uint8)
    g = np.ascontiguousarray(g)
    return QImage(g.data, g.shape[1], g.shape[0], g.strides[0], QImage.Format_Grayscale8).copy()


class EmendaDialog(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent or tab)
        self.tab = tab
        self.setWindowTitle("Emendar séries")
        self.resize(980, 720)
        self.resultado = None          # Volume (modo volumes) ou np.ndarray (modo imagens)
        self.modo = ""
        self.imagens: list[np.ndarray] = []
        self.juncoes: list[E.Juncao] = []
        self.fonte_paths: list[str] = []
        self.espaco = (1.0, 1.0)

        lay = QHBoxLayout(self)
        esq = QVBoxLayout()
        dica = QLabel("Marque as séries na ordem de cima para baixo (▲▼ mudam a ordem):<br>"
                      "• <b>estações</b> de RM ou TC (coluna total, corpo inteiro) — emendadas pela posição no "
                      "espaço;<br>• <b>radiografias</b> em partes (coluna ou membro inteiro) — emendadas pela "
                      "região em comum.")
        dica.setWordWrap(True)
        esq.addWidget(dica)
        self.lista = QListWidget()
        self.lista.setDragDropMode(QAbstractItemView.InternalMove)
        for s in tab.series:
            if s.study_uid != tab.study_uid:
                continue
            it = QListWidgetItem(f"{s.series_number or ''}  {s.modality}  {s.description}  ({s.num_images} im)")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            it.setData(Qt.UserRole, s.series_uid)
            self.lista.addItem(it)
        esq.addWidget(self.lista, 1)
        mv = QHBoxLayout()
        for t, d in (("▲", -1), ("▼", 1)):
            b = QPushButton(t)
            b.clicked.connect(lambda _=False, d=d: self._mover(d))
            mv.addWidget(b)
        esq.addLayout(mv)
        self.c_ganho = QCheckBox("Acertar o brilho entre as partes (bobina, exposição)")
        self.c_ganho.setChecked(True)
        esq.addWidget(self.c_ganho)
        b = QPushButton("Emendar (prévia)")
        b.clicked.connect(self.calcular)
        esq.addWidget(b)
        self.tab_j = QTableWidget(0, 3)
        self.tab_j.setHorizontalHeaderLabels(["Linha", "Desloc. horizontal", "Encaixe"])
        self.tab_j.setVisible(False)
        esq.addWidget(self.tab_j)
        self.b_refazer = QPushButton("Refazer com estes valores")
        self.b_refazer.clicked.connect(self._refazer_manual)
        self.b_refazer.setVisible(False)
        esq.addWidget(self.b_refazer)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        esq.addWidget(self.info)
        botoes = QHBoxLayout()
        self.b_salvar = QPushButton("Salvar como série")
        self.b_salvar.setEnabled(False)
        self.b_salvar.clicked.connect(self.salvar)
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.reject)
        botoes.addWidget(self.b_salvar)
        botoes.addWidget(fechar)
        esq.addLayout(botoes)
        w = QWidget()
        w.setLayout(esq)
        w.setMaximumWidth(420)
        lay.addWidget(w)
        self.previa = QLabel("A prévia aparece aqui.")
        self.previa.setAlignment(Qt.AlignCenter)
        self.previa.setMinimumWidth(480)
        self.previa.setStyleSheet("background:#000; color:#888")
        lay.addWidget(self.previa, 1)

    # ------------------------------------------------------------------ escolha
    def _mover(self, d: int) -> None:
        r = self.lista.currentRow()
        if 0 <= r + d < self.lista.count() and r >= 0:
            it = self.lista.takeItem(r)
            self.lista.insertItem(r + d, it)
            self.lista.setCurrentRow(r + d)

    def marcar(self, uids: list[str]) -> None:
        """Para testes e para quem abre a janela com séries já escolhidas."""
        for k in range(self.lista.count()):
            it = self.lista.item(k)
            it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in uids else Qt.Unchecked)
        # na ordem pedida
        for alvo, uid in enumerate(uids):
            for k in range(self.lista.count()):
                if self.lista.item(k).data(Qt.UserRole) == uid:
                    it = self.lista.takeItem(k)
                    self.lista.insertItem(alvo, it)
                    break

    def escolhidas(self) -> list[str]:
        return [self.lista.item(k).data(Qt.UserRole) for k in range(self.lista.count())
                if self.lista.item(k).checkState() == Qt.Checked]

    # ------------------------------------------------------------------ cálculo
    def _frames(self, uid: str):
        from ipe.imaging.series import build_frames
        return build_frames(self.tab.repo.instances_for_series(uid), uid)

    def calcular(self) -> None:
        uids = self.escolhidas()
        if not uids:
            QMessageBox.information(self, "Emendar", "Marque as séries a emendar.")
            return
        frames = {u: self._frames(u) for u in uids}
        volumes = len(uids) >= 2 and all(len(f) >= 3 and all(x.position is not None for x in f)
                                         for f in frames.values())
        try:
            if volumes:
                self._calcular_volumes(uids, frames)
            else:
                self._calcular_imagens(uids, frames)
        except (E.EmendaErro, InterruptedError) as e:
            QMessageBox.information(self, "Emendar", f"Não deu para emendar: {e}.")
            return
        except Exception as e:  # noqa: BLE001
            log.exception("emenda")
            QMessageBox.warning(self, "Emendar", f"Não deu para emendar:\n{e}")
            return
        self.b_salvar.setEnabled(self.resultado is not None)

    def _calcular_volumes(self, uids, frames) -> None:
        from ipe.imaging.volume import build_volume
        vols = [build_volume(frames[u], self.tab.cache) for u in uids]
        dlg = QProgressDialog("Emendando as estações…", "Cancelar", 0, 100, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)

        def prog(k, n):
            dlg.setMaximum(n)
            dlg.setValue(k)
            QApplication.processEvents()
            return not dlg.wasCanceled()
        vol, info = E.emendar_volumes(vols, self.c_ganho.isChecked(), progresso=prog)
        dlg.close()
        self.modo, self.resultado = "volumes", vol
        self.tab_j.setVisible(False)
        self.b_refazer.setVisible(False)
        # prévia: o corte do meio, e um corte no plano perpendicular se a emenda for ao longo dele
        nz, ny, nx = vol.shape
        self._mostrar(vol.data[nz // 2])
        from ipe.core.i18n import tr
        # o texto montado na hora casa com o padrão traduzido só sem os números do fim (0.100.183)
        self.info.setText(tr(f"{len(vols)} estações → volume de {nz} cortes de {ny} × {nx} px. Ganhos: ")
                          + ", ".join(f"{g:.2f}" for g in info["ganhos"]))

    def _calcular_imagens(self, uids, frames) -> None:
        from ipe.imaging.series import read_frame
        imgs, esp, paths = [], [], []
        for u in uids:
            for f in frames[u]:
                img = read_frame(f)
                if img.is_color:
                    raise E.EmendaErro("imagem colorida")
                imgs.append(np.asarray(img.pixels, np.float32))
                esp.append(tuple(img.pixel_spacing or (1.0, 1.0)))
                paths.append(f.path)
        if len(imgs) < 2:
            raise E.EmendaErro("são precisas pelo menos duas imagens")
        self.imagens = E.igualar_pixel(imgs, esp)
        self.espaco = esp[0]
        self.fonte_paths = paths
        self.juncoes = []
        for a in range(1, len(self.imagens)):
            dy, dx, c = E.achar_juncao(self.imagens[a - 1], self.imagens[a])
            self.juncoes.append(E.Juncao(dy, dx, c))
        self._encher_juncoes()
        self._montar_imagens()

    def _encher_juncoes(self) -> None:
        self.tab_j.setRowCount(len(self.juncoes))
        for r, jn in enumerate(self.juncoes):
            for c, (v, lo, hi) in enumerate(((jn.dy, 0, 100000), (jn.dx, -100000, 100000))):
                sp = QSpinBox()
                sp.setRange(lo, hi)
                sp.setValue(int(v))
                self.tab_j.setCellWidget(r, c, sp)
            enc = QLabel(f"{jn.ncc:.2f}" + (" (baixo: confira)" if jn.ncc < 0.5 and not jn.manual else ""))
            self.tab_j.setCellWidget(r, 2, enc)
        self.tab_j.setVisible(True)
        self.b_refazer.setVisible(True)

    def _refazer_manual(self) -> None:
        for r, jn in enumerate(self.juncoes):
            dy, dx = self.tab_j.cellWidget(r, 0).value(), self.tab_j.cellWidget(r, 1).value()
            if (dy, dx) != (jn.dy, jn.dx):
                jn.dy, jn.dx, jn.manual = dy, dx, True
        self._montar_imagens()

    def _montar_imagens(self) -> None:
        img = E.montar_imagens(self.imagens, self.juncoes, self.c_ganho.isChecked())
        self.modo, self.resultado = "imagens", img
        self._mostrar(img)
        self.info.setText(f"{len(self.imagens)} imagens → {img.shape[1]} × {img.shape[0]} px. Confira as junções na "
                          "prévia; se precisar, corrija a linha e o deslocamento e clique em Refazer.")
        self.b_salvar.setEnabled(True)

    def _mostrar(self, a: np.ndarray) -> None:
        pm = QPixmap.fromImage(_para_qimage(a))
        self.previa.setPixmap(pm.scaled(self.previa.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    # ------------------------------------------------------------------ gravar
    def salvar(self) -> tuple[str, list[str]] | None:
        from ipe.imaging import derived as D
        from ipe.imaging.volume import MPRPlane, Volume
        storage = getattr(self.tab, "storage_root", None)
        if self.resultado is None or storage is None:
            return None
        n_partes = len(self.escolhidas()) if self.modo == "volumes" else len(self.imagens)
        if self.modo == "volumes":
            vol = self.resultado
            desc = "Emenda de " + str(n_partes) + " estações"
        else:
            a = self.resultado
            ry, rx = self.espaco
            vol = Volume(data=a[None].astype(np.float32), origin=np.zeros(3), row_dir=np.array([1.0, 0, 0]),
                         col_dir=np.array([0, 1.0, 0]), slice_vec=np.array([0, 0, 1.0]), dx=float(rx), dy=float(ry),
                         window=None, source_path=self.fonte_paths[0])
            desc = "Emenda de " + str(n_partes) + " imagens"
        pl = MPRPlane(vol, 0)
        pl.image_type = ["DERIVED", "SECONDARY", "STITCHED"]
        pl.parametros = lambda: (f"emenda de {n_partes} partes; " + (
            "pela posição no espaço" if self.modo == "volumes" else
            "junções (linha, desloc.): " + "; ".join(f"{j.dy},{j.dx}{' manual' if j.manual else ''}"
                                                     for j in self.juncoes)))
        try:
            res = D.save_plane_series(pl, self.tab.repo.db, storage, description=desc, series_number=E.SERIE_EMENDA)
        except Exception as e:  # noqa: BLE001
            log.exception("salvar emenda")
            QMessageBox.warning(self, "Emendar", f"Não foi possível salvar:\n{e}")
            return None
        from ipe.central.client_repo import upload_if_client
        upload_if_client(self.tab.repo, self.tab.study_uid)
        if hasattr(self.tab, "recarregar_series"):
            try:
                self.tab.recarregar_series()
            except Exception:  # noqa: BLE001
                log.debug("recarregar séries", exc_info=True)
        self.tab.status_message.emit(f"{desc} salva como série nova — já aparece na tira.")
        return res


def abrir_emenda(tab) -> EmendaDialog:
    dlg = EmendaDialog(tab)
    dlg.show()
    tab._emenda_dialog = dlg
    return dlg
