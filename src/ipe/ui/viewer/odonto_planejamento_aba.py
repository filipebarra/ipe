"""Odontologia, etapa 1 do pacote (0.100.172): o planejamento no 3D, o mapa de cores da via aérea, exportar a
vista (panorâmica e cortes) e exportar o planejamento em 3D (STL, OBJ, 3MF…). O cálculo mora em
`imaging/dental_3d.py`; aqui só o que é da tela."""
from __future__ import annotations

import json
import logging

import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QLabel, QMessageBox, QSpinBox, QVBoxLayout)

from ipe.imaging import dental_3d as D3

log = logging.getLogger(__name__)

FONTE_MAPA = "Odontologia"
DESTINOS_VISTA = [("png", "Arquivos PNG"), ("jpg", "Arquivos JPEG"), ("dicom", "No exame (DICOM, vai ao PACS como os outros)")]
FORMATOS_3D = [("stl", "STL (um arquivo por peça)"), ("3mf", "3MF (um arquivo, com cor)"),
               ("obj", "OBJ + MTL (Blender, MeshLab)"), ("ply", "PLY com cor"), ("glb", "glTF/GLB")]


class ExportarVistaDialog(QDialog):
    def __init__(self, parent=None, tem_cortes: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Exportar a vista odontológica")
        self.destino = QComboBox()
        for k, t in DESTINOS_VISTA:
            self.destino.addItem(t, k)
        self.c_pan = QCheckBox("Panorâmica (como está na tela, com canal e implantes)")
        self.c_pan.setChecked(True)
        self.c_corte = QCheckBox("Corte transversal atual")
        self.c_corte.setChecked(True)
        self.c_lamina = QCheckBox("Lâmina de cortes transversais em volta do atual")
        self.c_lamina.setChecked(tem_cortes)
        self.n = QSpinBox()
        self.n.setRange(3, 40)
        self.n.setValue(12)
        self.passo = QSpinBox()
        self.passo.setRange(1, 10)
        self.passo.setValue(1)
        self.passo.setSuffix(" mm")
        f = QFormLayout()
        f.addRow("Destino:", self.destino)
        f.addRow(self.c_pan)
        f.addRow(self.c_corte)
        f.addRow(self.c_lamina)
        f.addRow("Cortes na lâmina:", self.n)
        f.addRow("Entre um corte e outro:", self.passo)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(f)
        lay.addWidget(bb)

    def escolha(self) -> dict:
        return {"destino": self.destino.currentData(), "pan": self.c_pan.isChecked(),
                "corte": self.c_corte.isChecked(), "lamina": self.c_lamina.isChecked(),
                "n": int(self.n.value()), "passo": int(self.passo.value())}


class ExportarModeloDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Exportar o planejamento em 3D")
        self.formato = QComboBox()
        for k, t in FORMATOS_3D:
            self.formato.addItem(t, k)
        self.c_osso = QCheckBox("Osso (mandíbula e maxila, pelo limiar do próprio exame)")
        self.c_osso.setChecked(True)
        self.c_plan = QCheckBox("Canais, implantes e estruturas de risco")
        self.c_plan.setChecked(True)
        aviso = QLabel("O osso sai pelo limiar do exame (na CBCT o cinza não é HU calibrado): confira o modelo antes "
                       "de usar. Coordenadas em milímetros do paciente.")
        aviso.setWordWrap(True)
        f = QFormLayout()
        f.addRow("Formato:", self.formato)
        f.addRow(self.c_osso)
        f.addRow(self.c_plan)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(f)
        lay.addWidget(aviso)
        lay.addWidget(bb)

    def escolha(self) -> dict:
        return {"formato": self.formato.currentData(), "osso": self.c_osso.isChecked(), "plan": self.c_plan.isChecked()}


class OdontoPlanejamentoMixin:
    # ------------------------------------------------------------------ o planejamento no 3D
    def _dados_da_arcada(self, series_uid: str) -> dict | None:
        """Os dados da arcada da série: a aberta na tela (o que está agora) ou a gravada no banco."""
        for v in getattr(self, "viewports", []):
            arco = getattr(v, "_arcada", None)
            if arco is not None and getattr(v, "_arcada_uid", "") == series_uid:
                return arco.extras_dict()
        try:
            d = self.repo.get_app_setting(f"arcada.{series_uid}", None)
        except Exception:  # noqa: BLE001
            d = None
        return d if isinstance(d, dict) else None

    def volumes_3d_extras(self, series_uid: str) -> list:
        """O que o 3D da série mostra além das estruturas do exame: canal, implantes e riscos da arcada."""
        if not series_uid:
            return []
        dados = self._dados_da_arcada(series_uid)
        if not dados:
            return []
        chave = json.dumps({k: dados.get(k) for k in ("canais", "raio", "visiveis", "implantes", "riscos")},
                           sort_keys=True, default=str)
        cache = self.__dict__.setdefault("_odonto_3d_cache", {})
        hit = cache.get(series_uid)
        if hit is not None and hit[0] == chave:
            return hit[1]
        try:
            vols = D3.planejamento_volumes(dados)
        except Exception:  # noqa: BLE001
            log.exception("planejamento no 3D")
            vols = []
        cache[series_uid] = (chave, vols)
        return vols

    def planejamento_no_3d(self) -> bool:
        """Abre o 3D da série da arcada num quadro livre, com o canal, os implantes e os riscos ligados."""
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Odontologia", "Trace ou abra a arcada primeiro (ferramenta Arcada).")
            return False
        uid = getattr(src, "_arcada_uid", "")
        self._salvar_arcada(src)
        if not self.volumes_3d_extras(uid):
            QMessageBox.information(self, "Odontologia", "A arcada ainda não tem canal, implante nem estrutura de risco "
                                                         "para mostrar no 3D.")
            return False
        ocupados = {id(src), *(id(v) for v in (getattr(src, "_arcada_alvos", None) or ()))}
        livre = next((v for v in self._shown() if id(v) not in ocupados), None)
        if livre is None:
            self.set_layout(2, 2)
            livre = next((v for v in self._shown() if id(v) not in ocupados), None)
        if livre is None:
            return False
        v3 = self.abrir_3d_no_quadro(livre, uid, "vr", perguntar=False)
        if v3 is None:
            return False
        recado = v3.mostrar_estruturas(True)
        if recado:
            self.status_message.emit(recado)
            return False
        self.status_message.emit("Planejamento no 3D: canal em amarelo, implantes na cor da distância ao canal "
                                 "(verde, laranja, vermelho) e estruturas de risco em lilás.")
        return True

    # ------------------------------------------------------------------ mapa de cores da via aérea
    def mapa_da_via_aerea(self, src, vol, mascara, offset, espac_zyx) -> str:
        """Põe o mapa de cores (faixas de área) como um objeto do exame: aparece nos cortes e no 3D."""
        from ipe.imaging import overlays as O
        faixas = D3.mapa_de_area(mascara, espac_zyx)
        if not faixas:
            return ""
        chave = f"odonto:via_aerea:{getattr(vol, 'source_path', '')}"
        self.overlay_objects[:] = [o for o in self.overlay_objects if o.key != chave]
        obj = O.OverlayObject(chave, FONTE_MAPA, "Via aérea: mapa de área", (240, 120, 60))
        obj.study_uid = getattr(src, "study_uid", "") or getattr(self, "study_uid", "")
        for fx in faixas:
            obj.volumes.append(O.MaskVolume.do_volume(vol, fx["mascara"], offset, fx["cor"],
                                                      f"Via aérea {fx['lo']:.0f}–{fx['hi']:.0f} mm²"))
        self.overlay_objects.append(obj)
        try:
            self._apply_overlays()
        except Exception:  # noqa: BLE001
            log.exception("mapa da via aérea")
        return D3.legenda_do_mapa(faixas)

    # ------------------------------------------------------------------ exportar a vista
    def _grab_rgb(self, vp) -> QImage:
        QApplication.processEvents()
        return vp.grab().toImage().convertToFormat(QImage.Format_RGB888)

    def _lamina(self, cts_vp, n: int, passo: int, colunas: int = 6) -> QImage:
        """Os cortes transversais em volta do atual, numa imagem só, com o número de cada corte."""
        cts = cts_vp.mpr_plane
        atual = cts_vp.index
        idxs = [atual + (k - n // 2) * passo for k in range(n)]
        idxs = [i for i in idxs if 0 <= i < len(cts_vp.frames)]
        imgs = []
        try:
            for i in idxs:
                cts_vp.go_to(i)
                imgs.append((cts.numero(i), self._grab_rgb(cts_vp)))
        finally:
            cts_vp.go_to(atual)
        if not imgs:
            return QImage()
        w, h = imgs[0][1].width(), imgs[0][1].height()
        cols = min(colunas, len(imgs))
        linhas = (len(imgs) + cols - 1) // cols
        out = QImage(w * cols, h * linhas, QImage.Format_RGB888)
        out.fill(QColor(0, 0, 0))
        p = QPainter(out)
        f = QFont()
        f.setPointSize(12)
        f.setBold(True)
        p.setFont(f)
        for k, (num, im) in enumerate(imgs):
            x, y = (k % cols) * w, (k // cols) * h
            p.drawImage(x, y, im)
            p.setPen(QColor(255, 210, 60))
            p.drawText(QRectF(x + 6, y + h - 26, w - 12, 22), int(Qt.AlignLeft | Qt.AlignVCenter), f"Corte {num:+d}")
            p.setPen(QColor(70, 70, 70))
            p.drawRect(x, y, w - 1, h - 1)
        p.end()
        return out

    def exportar_vista_odonto(self, escolha: dict | None = None, pasta: str | None = None) -> list:
        """Panorâmica, corte atual e lâmina de cortes, como estão na tela: arquivos PNG/JPEG ou séries no exame."""
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Odontologia", "Trace ou abra a arcada primeiro (ferramenta Arcada).")
            return []
        pan_vp, cts_vp = src._arcada_alvos
        if escolha is None:
            dlg = ExportarVistaDialog(self)
            if dlg.exec() != QDialog.Accepted:
                return []
            escolha = dlg.escolha()
        itens = []
        if escolha.get("pan"):
            itens.append(("Panorâmica", self._grab_rgb(pan_vp)))
        if escolha.get("corte"):
            itens.append((f"Corte transversal {cts_vp.mpr_plane.numero(cts_vp.index):+d}", self._grab_rgb(cts_vp)))
        if escolha.get("lamina"):
            itens.append(("Lâmina de cortes transversais", self._lamina(cts_vp, escolha.get("n", 12),
                                                                        escolha.get("passo", 1))))
        itens = [(t, im) for t, im in itens if not im.isNull()]
        if not itens:
            return []
        destino = escolha.get("destino", "png")
        if destino == "dicom":
            return self._vista_no_exame(src, itens)
        if pasta is None:
            pasta = QFileDialog.getExistingDirectory(self, "Pasta para as imagens")
            if not pasta:
                return []
        from pathlib import Path
        from ipe.imaging.mesh_fmt import limpa_nome
        saida = []
        for t, im in itens:
            alvo = Path(pasta) / f"{limpa_nome(t)}.{destino}"
            im.save(str(alvo), "JPG" if destino == "jpg" else "PNG", 92 if destino == "jpg" else -1)
            saida.append(str(alvo))
        self.status_message.emit(f"{len(saida)} imagem(ns) salva(s) em {pasta}.")
        return saida

    def _vista_no_exame(self, src, itens) -> list:
        from ipe.central.client_repo import upload_if_client
        from ipe.imaging.derived import qimage_to_rgb, save_secondary_capture
        uid = getattr(src, "_arcada_uid", "")
        vol = self._volume_for(src, uid, perguntar=False) if uid else None
        storage = getattr(self, "storage_root", None)
        if vol is None or storage is None:
            QMessageBox.information(self, "Odontologia", "Não consegui achar a série de origem para gravar no exame.")
            return []
        saida = []
        for n, (t, im) in enumerate(itens):
            s_uid, _sops = save_secondary_capture(qimage_to_rgb(im), vol.source_path, self.repo.db, storage,
                                                  f"Odontologia: {t}", series_number=970 + n)
            saida.append(s_uid)
        study = getattr(src, "study_uid", "") or getattr(self, "study_uid", "")
        upload_if_client(self.repo, study)
        self.status_message.emit(f"{len(saida)} imagem(ns) gravada(s) no exame (séries “Odontologia: …”).")
        return saida

    # ------------------------------------------------------------------ exportar o modelo 3D
    def exportar_modelo_odonto(self, escolha: dict | None = None, caminho: str | None = None) -> list:
        """Osso (pelo limiar) + canais, implantes e riscos, em mm do paciente: STL, 3MF, OBJ, PLY ou GLB."""
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Odontologia", "Trace ou abra a arcada primeiro (ferramenta Arcada).")
            return []
        if escolha is None:
            dlg = ExportarModeloDialog(self)
            if dlg.exec() != QDialog.Accepted:
                return []
            escolha = dlg.escolha()
        fmt = escolha.get("formato", "stl")
        from ipe.imaging import mesh_io as MI
        if caminho is None:
            caminho, _f = QFileDialog.getSaveFileName(self, "Exportar o planejamento", f"planejamento{MI.EXTENSAO[fmt]}",
                                                      f"{fmt.upper()} (*{MI.EXTENSAO[fmt]})")
            if not caminho:
                return []
        partes = []
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if escolha.get("osso"):
                partes += self._malha_do_osso(arco)
            if escolha.get("plan"):
                partes += D3.planejamento_malhas(arco.extras_dict())
                partes += self.malhas_intraorais(getattr(src, "_arcada_uid", ""))      # 0.100.175
            if not partes:
                QApplication.restoreOverrideCursor()
                QMessageBox.information(self, "Odontologia", "Não há nada para exportar (sem osso e sem planejamento).")
                return []
            arquivos = [str(p) for p in MI.save(caminho, partes, fmt, "Ipê — odontologia")]
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            log.exception("exportar o planejamento")
            QMessageBox.warning(self, "Odontologia", f"Não consegui exportar: {e}")
            return []
        QApplication.restoreOverrideCursor()
        self.status_message.emit(f"Planejamento exportado: {len(partes)} peça(s), {len(arquivos)} arquivo(s).")
        return arquivos

    def _malha_do_osso(self, arco) -> list:
        from ipe.imaging import dental_regioes as R
        from ipe.imaging.mesh_io import Part
        from ipe.imaging.surface import mesh_in_patient
        vol = arco.vol
        _ar, t_osso = R.limiares_globais(vol.data)
        mascara = np.asarray(vol.data) >= t_osso
        if not mascara.any():
            return []
        passo = D3.passo_para_malha(mascara.shape)
        v, f = mesh_in_patient(vol, mascara, step=passo, smooth=2)
        return [Part("Osso", v, f, (230, 225, 210))] if len(f) else []
