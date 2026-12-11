"""Janela "Fluxo (contraste de fase)" (0.100.183). A conta está em imaging/fluxo.py.

Uso: abra a série de fase (ou a de magnitude) do contraste de fase, desenhe uma ROI no vaso (elipse ou polígono)
e clique em Fluxo. A ROI vale em todas as fases do ciclo; o Ipê acha as imagens de fase do mesmo corte (na mesma
série ou na série irmã), lê o VENC e calcula as curvas.
"""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QVBoxLayout)

from ipe.imaging import fluxo as FX
from ipe.imaging import measure as M

log = logging.getLogger(__name__)

ROIS = ("ellipse", "rect", "polygon")


def _cabecalhos(frames):
    import pydicom
    out = []
    for f in frames:
        try:
            out.append(pydicom.dcmread(f.path, stop_before_pixels=True, force=True))
        except Exception:  # noqa: BLE001
            out.append(pydicom.Dataset())
    return out


def imagens_de_fase(tab, vp):
    """(quadros de fase do corte da ROI em ordem de TriggerTime, cabeçalhos, tempos ms) — da série do quadro ou de
    uma série irmã do mesmo corte."""
    from ipe.imaging.series import build_frames
    f0 = vp.current_frame()
    if f0 is None or f0.position is None:
        raise FX.FluxoErro("o quadro não tem posição (abra a série de fase do contraste de fase)")
    pos0 = np.asarray(f0.position, float)

    def do_corte(frames):
        return [f for f in frames if f.position is not None and np.linalg.norm(np.asarray(f.position) - pos0) < 1.0]

    candidatas = [vp.frames]
    for s in tab.series:
        if s.study_uid == tab.study_uid and s.series_uid != f0.series_uid and (s.modality or "").upper() == "MR":
            candidatas.append(build_frames(tab.repo.instances_for_series(s.series_uid), s.series_uid))
    for frames in candidatas:
        fr = do_corte(frames)
        if len(fr) < 2:
            continue
        cab = _cabecalhos(fr)
        _mag, fase = FX.separar_magnitude_fase(cab)
        if len(fase) >= 2:
            fr = [fr[i] for i in fase]
            cab = [cab[i] for i in fase]
            tempos = [float(c.get("TriggerTime", k) or k) for k, c in enumerate(cab)]
            ordem = np.argsort(tempos)
            return [fr[i] for i in ordem], [cab[i] for i in ordem], [tempos[i] for i in ordem]
    raise FX.FluxoErro("não achei as imagens de fase deste corte (ImageType P/PHASE/VELOCITY)")


class FluxoDialog(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent or tab)
        self.tab = tab
        self.res: FX.Resultado | None = None
        self.setWindowTitle("Fluxo — contraste de fase")
        self.resize(720, 640)
        lay = QVBoxLayout(self)
        dica = QLabel("Desenhe uma ROI no vaso (elipse ou polígono) na série do contraste de fase, selecione-a e "
                      "clique em Calcular. A ROI vale em todas as fases do ciclo.")
        dica.setWordWrap(True)
        lay.addWidget(dica)
        form = QFormLayout()
        self.venc = QDoubleSpinBox()
        self.venc.setRange(1, 1000)
        self.venc.setSuffix(" cm/s")
        self.venc.setValue(150)
        form.addRow("VENC:", self.venc)
        self.rr = QDoubleSpinBox()
        self.rr.setRange(0, 3000)
        self.rr.setSuffix(" ms")
        self.rr.setSpecialValueText("do arquivo")
        form.addRow("Intervalo RR:", self.rr)
        self.c_fundo = QCheckBox("Corrigir o fundo com a outra ROI do quadro (tecido parado)")
        form.addRow("", self.c_fundo)
        lay.addLayout(form)
        b = QPushButton("Calcular")
        b.clicked.connect(self.calcular)
        lay.addWidget(b)
        self.grafico = QLabel()
        self.grafico.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.grafico, 1)
        self.texto = QLabel("")
        self.texto.setWordWrap(True)
        self.texto.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.texto)
        h = QHBoxLayout()
        self.b_copiar = QPushButton("Copiar os valores")
        self.b_copiar.setEnabled(False)
        self.b_copiar.clicked.connect(self.copiar)
        h.addWidget(self.b_copiar)
        h.addStretch(1)
        f = QPushButton("Fechar")
        f.clicked.connect(self.reject)
        h.addWidget(f)
        lay.addLayout(h)
        self._venc_lido = False

    def _rois(self, vp):
        chave = vp.frame_key()
        sel = getattr(vp, "selected", None)
        rois = [a for a in vp.annotations if a.kind in ROIS and a.frame_key == chave and a.done]
        if sel is not None and sel in rois:
            rois.remove(sel)
            rois.insert(0, sel)
        return rois

    def calcular(self) -> bool:
        vp = getattr(self.tab, "active", None)
        if vp is None or not vp.frames:
            return False
        rois = self._rois(vp)
        if not rois:
            QMessageBox.information(self, "Fluxo", "Desenhe uma ROI no vaso, neste quadro, e selecione-a.")
            return False
        try:
            frames, cab, tempos = imagens_de_fase(self.tab, vp)
        except FX.FluxoErro as e:
            QMessageBox.information(self, "Fluxo", f"Não deu: {e}.")
            return False
        if not self._venc_lido:
            v = FX.venc_do_cabecalho(cab[0])
            if v:
                self.venc.setValue(v)
            self._venc_lido = True
        rr = self.rr.value() or float(cab[0].get("NominalInterval", 0) or 0) or None
        if not rr and cab[0].get("HeartRate"):
            rr = 60000.0 / float(cab[0].HeartRate)
        faixa = FX.faixa_do_pixel(cab[0])
        direto = FX.ja_em_velocidade(cab[0])
        imgs = [self.tab.cache.get(f).pixels for f in frames]
        vel = [FX.velocidade_da_imagem(p, self.venc.value(), faixa, direto) for p in imgs]
        forma = imgs[0].shape[:2]

        def mascara(a):
            r = M.roi_mask(a.kind, a.points, forma)
            m = np.zeros(forma, bool)
            if r is not None:
                (sy, sx), mm = r
                m[sy, sx] = mm
            return m
        fundo = mascara(rois[1]) if (self.c_fundo.isChecked() and len(rois) > 1) else None
        px = self.tab.cache.get(frames[0]).pixel_spacing or (1.0, 1.0)
        try:
            self.res = FX.analisar(vel, mascara(rois[0]), tuple(px), tempos, rr, fundo, self.venc.value())
        except FX.FluxoErro as e:
            QMessageBox.information(self, "Fluxo", f"Não deu: {e}.")
            return False
        self._mostrar()
        self.b_copiar.setEnabled(True)
        return True

    def _mostrar(self) -> None:
        from ipe.ui.viewer.grafico_simples import desenhar
        r = self.res
        img = desenhar([("vazão (mL/s)", r.tempos_ms, r.vazao, QColor(230, 80, 80)),
                        ("velocidade média (cm/s)", r.tempos_ms, r.v_media, QColor(80, 160, 240))],
                       640, 300, "tempo no ciclo (ms)", "")
        self.grafico.setPixmap(QPixmap.fromImage(img))
        self.texto.setText(self.resumo())

    def resumo(self) -> str:
        r = self.res
        linhas = [f"Área da ROI: {r.area_cm2:.2f} cm² · RR {r.rr_ms:.0f} ms · {len(r.tempos_ms)} fases",
                  f"Velocidade de pico: {np.max(np.abs(r.v_pico)):.1f} cm/s · média no ciclo: {np.mean(r.v_media):.1f} cm/s",
                  f"Volume anterógrado: {r.anterogrado_ml:.1f} mL · retrógrado: {r.retrogrado_ml:.1f} mL · "
                  f"líquido: {r.liquido_ml:.1f} mL/batimento",
                  f"Fração regurgitante: {100 * r.fracao_regurgitante:.0f}%"]
        if r.debito_l_min is not None:
            linhas.append(f"Débito: {r.debito_l_min:.2f} L/min")
        if r.fundo_cm_s:
            linhas.append(f"Fundo subtraído: {r.fundo_cm_s:.2f} cm/s")
        from ipe.core.i18n import tr
        linhas += [tr("Atenção: {}.").replace("{}", tr(a)) for a in r.avisos]
        return "\n".join(tr(x) for x in linhas)              # uma linha por vez: o texto inteiro não casa

    def copiar(self) -> None:
        r = self.res
        tab = "tempo_ms\tv_media_cm_s\tv_pico_cm_s\tvazao_ml_s\n" + "\n".join(
            f"{t:.1f}\t{a:.2f}\t{b:.2f}\t{c:.3f}" for t, a, b, c in zip(r.tempos_ms, r.v_media, r.v_pico, r.vazao))
        QApplication.clipboard().setText(self.resumo() + "\n\n" + tab)


def abrir_fluxo(tab) -> FluxoDialog:
    dlg = FluxoDialog(tab)
    dlg.show()
    tab._fluxo_dialog = dlg
    return dlg
