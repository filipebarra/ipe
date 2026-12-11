"""Janela "Perfusão (CBV, CBF, MTT, Tmax)" (0.100.183). A conta está em imaging/perfusao.py."""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout,
                               QGridLayout, QHBoxLayout, QLabel, QMessageBox, QProgressDialog, QPushButton,
                               QVBoxLayout)

from ipe.imaging import perfusao as PF

log = logging.getLogger(__name__)


def candidatos(tab) -> list[tuple[str, str, int, int]]:
    """(uid, rótulo, fases, cortes) das séries do exame com os mesmos cortes repetidos no tempo (≥ 8 vezes)."""
    from ipe.imaging.dynamic import split_single_series
    from ipe.imaging.series import build_frames
    out = []
    for s in tab.series:
        if s.study_uid != tab.study_uid or (s.modality or "").upper() not in ("CT", "MR"):
            continue
        if (s.num_images or 0) < 16:
            continue
        fr = build_frames(tab.repo.instances_for_series(s.series_uid), s.series_uid)
        fases = split_single_series(fr)
        if fases and len(fases) >= 8:
            out.append((s.series_uid, f"{s.series_number or ''} {s.description}".strip(), len(fases), len(fases[0])))
    out.sort(key=lambda c: -c[2])
    return out


def carregar(tab, uid: str, progresso=None):
    """(sinal (T,Z,Y,X), tempos, tipo, TE ms, quadros da 1ª fase em ordem de posição, pixel (dy, dx))."""
    import pydicom
    from ipe.imaging.dynamic import split_single_series
    from ipe.imaging.phases import phase_time
    from ipe.imaging.series import build_frames
    fr = build_frames(tab.repo.instances_for_series(uid), uid)
    fases = split_single_series(fr)
    if not fases:
        raise PF.PerfusaoErro("a série não tem os mesmos cortes repetidos no tempo")
    n = fases[0][0].normal
    ordem = sorted(range(len(fases[0])), key=lambda k: float(np.dot(fases[0][k].position, n)))
    fases = [[ph[k] for k in ordem] for ph in fases]
    ds = pydicom.dcmread(fases[0][0].path, stop_before_pixels=True, force=True)
    tipo = "CT" if str(ds.get("Modality", "")).upper() == "CT" else "MR"
    te = float(ds.get("EchoTime", 30) or 30)
    ts = [phase_time(ph) for ph in fases]
    if all(t is not None for t in ts) and len(set(ts)) == len(ts) and all(b > a for a, b in zip(ts, ts[1:])):
        tempos = np.array(ts, float)
    else:
        tr = float(ds.get("RepetitionTime", 0) or 0) / 1000.0
        dt = tr if 0.3 <= tr <= 5 else 1.0
        tempos = np.arange(len(fases)) * dt
    total = len(fases) * len(fases[0])
    primeiro = tab.cache.get(fases[0][0])
    h, w = primeiro.pixels.shape[:2]
    sinal = np.empty((len(fases), len(fases[0]), h, w), np.float32)
    k = 0
    for t, ph in enumerate(fases):
        for z, f in enumerate(ph):
            sinal[t, z] = tab.cache.get(f).pixels
            k += 1
            if progresso is not None and k % 20 == 0 and progresso(k, total) is False:
                raise InterruptedError("cancelado")
    return sinal, tempos - tempos[0], tipo, te, fases[0], tuple(primeiro.pixel_spacing or (1.0, 1.0))


def _mapa_colorido(a: np.ndarray, janela: tuple[float, float]) -> QImage:
    from ipe.imaging import colormaps as CM
    w, c = janela
    lo = c - w / 2
    g = np.clip((np.nan_to_num(a, nan=lo) - lo) / max(w, 1e-6), 0, 1)
    lut = CM.lut("cardiac") if hasattr(CM, "lut") else None
    if lut is not None:
        rgb = np.asarray(lut)[(g * 255).astype(np.uint8)][..., :3].astype(np.uint8)
    else:
        v = (g * 255).astype(np.uint8)
        rgb = np.stack([v, v, v], -1)
    rgb[~np.isfinite(a)] = 0
    rgb = np.ascontiguousarray(rgb)
    return QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format_RGB888).copy()


class PerfusaoDialog(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent or tab)
        self.tab = tab
        self.res: PF.Resultado | None = None
        self.geo = None
        self.setWindowTitle("Perfusão — CBF, CBV, MTT, Tmax e TTP")
        self.resize(1100, 760)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.c_serie = QComboBox()
        self.cands = candidatos(tab)
        for uid, rot, nf, nz in self.cands:
            self.c_serie.addItem(f"{rot} — {nf} tempos × {nz} cortes", uid)
        form.addRow("Série dinâmica:", self.c_serie)
        self.c_svd = QComboBox()
        self.c_svd.addItem("Adaptativo por voxel (oSVD)", None)
        for v in (0.1, 0.15, 0.2):
            self.c_svd.addItem(f"Fixo em {int(v * 100)}% do maior valor singular", v)
        form.addRow("Deconvolução:", self.c_svd)
        self.c_red = QCheckBox("Reduzir a resolução pela metade (TC de 512: bem mais rápido)")
        form.addRow("", self.c_red)
        self.e_te = QDoubleSpinBox()
        self.e_te.setRange(1, 200)
        self.e_te.setSuffix(" ms")
        self.e_te.setValue(30)
        form.addRow("TE (só RM):", self.e_te)
        lay.addLayout(form)
        b = QPushButton("Calcular")
        b.clicked.connect(self.calcular)
        lay.addWidget(b)
        self.grade = QGridLayout()
        self.lbls = {}
        for k, (chave, nome, uni) in enumerate(PF.MAPAS):
            t = QLabel(f"{nome} ({uni})")
            t.setAlignment(Qt.AlignCenter)
            im = QLabel()
            im.setMinimumSize(200, 200)
            im.setAlignment(Qt.AlignCenter)
            im.setStyleSheet("background:#000")
            self.grade.addWidget(t, 0 if k < 3 else 2, k % 3)
            self.grade.addWidget(im, 1 if k < 3 else 3, k % 3)
            self.lbls[chave] = im
        self.curva = QLabel()
        self.curva.setAlignment(Qt.AlignCenter)
        self.grade.addWidget(self.curva, 2, 2, 2, 1)
        lay.addLayout(self.grade, 1)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        bot = QHBoxLayout()
        self.b_salvar = QPushButton("Salvar os mapas como séries e mostrar")
        self.b_salvar.setEnabled(False)
        self.b_salvar.clicked.connect(self.salvar_e_mostrar)
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.reject)
        bot.addWidget(self.b_salvar)
        bot.addStretch(1)
        bot.addWidget(fechar)
        lay.addLayout(bot)
        if not self.cands:
            self.info.setText("Este exame não tem série de perfusão (os mesmos cortes repetidos no tempo, 8 vezes ou "
                              "mais).")

    def calcular(self) -> bool:
        uid = self.c_serie.currentData()
        if not uid:
            return False
        dlg = QProgressDialog("Lendo a série…", "Cancelar", 0, 100, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)

        def prog(k, n):
            dlg.setMaximum(n)
            dlg.setValue(k)
            QApplication.processEvents()
            return not dlg.wasCanceled()
        try:
            sinal, tempos, tipo, te, fase0, px = carregar(self.tab, uid, prog)
            if tipo == "MR" and abs(self.e_te.value() - 30) < 1e-6:
                self.e_te.setValue(te)
            red = 2 if (self.c_red.isChecked() and sinal.shape[-1] >= 256) else 1
            dlg.setLabelText("Calculando os mapas…")
            self.res = PF.calcular(sinal, tempos, tipo, self.e_te.value(), self.c_svd.currentData(),
                                   reducao=red, progresso=prog)
        except (PF.PerfusaoErro, InterruptedError) as e:
            dlg.close()
            QMessageBox.information(self, "Perfusão", f"Não deu para calcular: {e}.")
            return False
        except Exception as e:  # noqa: BLE001
            dlg.close()
            log.exception("perfusão")
            QMessageBox.warning(self, "Perfusão", f"Não deu para calcular:\n{e}")
            return False
        dlg.close()
        self.geo = (fase0, px, red)
        self._mostrar()
        self.b_salvar.setEnabled(True)
        return True

    def _mostrar(self) -> None:
        r = self.res
        z = r.mapas["cbf"].shape[0] // 2
        for chave, _n, _u in PF.MAPAS:
            img = _mapa_colorido(r.mapas[chave][z], PF.janela_do_mapa(r.mapas[chave]))
            lb = self.lbls[chave]
            lb.setPixmap(QPixmap.fromImage(img).scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        from ipe.ui.viewer.grafico_simples import desenhar
        curvas = [("artéria (AIF)", r.tempos, r.aif, QColor(230, 70, 70))]
        if r.vof is not None:
            curvas.append(("veia (VOF)", r.tempos, r.vof, QColor(80, 150, 240)))
        img = desenhar(curvas, 360, 220, "tempo (s)", "ΔHU" if r.tipo == "CT" else "ΔR2* (1/s)")
        self.curva.setPixmap(QPixmap.fromImage(img))
        med = PF.resumo(r)
        from ipe.core.i18n import tr
        # cada frase traduzida por si (0.100.183: o texto inteiro, montado na hora, saía em português)
        rel = tr(" (relativos: RM)") if r.relativo else ""
        self.info.setText(
            tr("Medianas no encéfalo") + rel
            + f": CBF {med['cbf']:.1f} · CBV {med['cbv']:.2f} · MTT {med['mtt']:.1f} s · Tmax {med['tmax']:.1f} s · "
              f"TTP {med['ttp']:.1f} s. "
            + tr(f"Chegada do contraste na fase {r.chegada + 1}; linha de base nas fases {r.base[0] + 1}–{r.base[1]}.")
            + " " + tr("Ferramenta de pesquisa: os limiares de penumbra não são aplicados."))

    def salvar_e_mostrar(self) -> list[str]:
        from ipe.imaging import derived as D
        from ipe.imaging.volume import MPRPlane, Volume
        r = self.res
        fase0, px, red = self.geo
        storage = getattr(self.tab, "storage_root", None)
        if r is None or storage is None:
            return []
        ori = np.asarray(fase0[0].orientation, float)
        p0 = np.asarray(fase0[0].position, float)
        passo = (np.asarray(fase0[-1].position, float) - p0) / max(len(fase0) - 1, 1)
        uids = []
        for chave, nome, uni in PF.MAPAS:
            a = r.mapas[chave]
            dados = np.nan_to_num(a, nan=0.0).astype(np.float32)
            vol = Volume(data=dados, origin=p0, row_dir=ori[:3], col_dir=ori[3:], slice_vec=passo,
                         dx=float(px[1]) * red, dy=float(px[0]) * red, window=PF.janela_do_mapa(a),
                         source_path=fase0[0].path)
            pl = MPRPlane(vol, 0)
            pl.image_type = ["DERIVED", "SECONDARY", "PERFUSION", nome.upper()]
            pl.parametros = (lambda n=nome, u=uni: f"perfusão {r.tipo}: {n} ({u}{', relativo' if r.relativo else ''}); "
                             f"deconvolução SVD em bloco circulante; chegada na fase {r.chegada + 1}")
            desc = f"Perfusão {nome} ({uni})" + (" rel." if r.relativo else "")
            try:
                uid, _sops = D.save_plane_series(pl, self.tab.repo.db, storage, description=desc,
                                                 series_number=PF.SERIE_PERFUSAO)
            except Exception as e:  # noqa: BLE001
                log.exception("salvar perfusão")
                QMessageBox.warning(self, "Perfusão", f"Não foi possível salvar {nome}:\n{e}")
                return uids
            uids.append(uid)
        from ipe.central.client_repo import upload_if_client
        upload_if_client(self.tab.repo, self.tab.study_uid)
        self.tab.recarregar_series()
        self.tab.show_series(uids)
        for vp in self.tab.viewports[:len(uids)]:
            try:
                vp.set_colormap("cardiac")
            except Exception:  # noqa: BLE001
                log.debug("cor do mapa", exc_info=True)
        self.tab.status_message.emit("Mapas de perfusão salvos como séries (CBF, CBV, MTT, Tmax, TTP).")
        return uids


def abrir_perfusao(tab) -> PerfusaoDialog:
    dlg = PerfusaoDialog(tab)
    dlg.show()
    tab._perfusao_dialog = dlg
    return dlg
