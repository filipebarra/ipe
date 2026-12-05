"""Odontologia, etapa 4 do pacote (0.100.175): redução de artefato metálico (série nova "MAR do Ipê") e
sobreposição do escaneamento intraoral (STL). O cálculo mora em `imaging/dental_mar.py` e
`imaging/dental_intraoral.py`."""
from __future__ import annotations

import dataclasses
import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QProgressDialog

from ipe.imaging import dental_intraoral as DI
from ipe.imaging import dental_mar as DMAR

log = logging.getLogger(__name__)

DESC_MAR = "MAR do Ipê (NMAR)"
FONTE_SCAN = "Odontologia"


class OdontoMarMixin:
    def _serie_odonto(self):
        """(quadro de origem, uid da série, volume, arcada ou None)."""
        src, arco = self._arcada_de()
        vp = src or self.active or (self.viewports[0] if self.viewports else None)
        uid = getattr(vp, "_arcada_uid", "") if arco is not None else (self._source_series(vp) if vp is not None else None)
        vol = arco.vol if arco is not None else (self._volume_for(vp, uid) if uid else None)
        return vp, uid, vol, arco

    # ------------------------------------------------------------------ MAR
    def reduzir_artefato_metalico(self, mostrar: bool = True) -> str | None:
        vp, uid, vol, _arco = self._serie_odonto()
        if vol is None:
            QMessageBox.information(self, "Artefato metálico", "Abra a série de cortes (CBCT ou TC) no quadro.")
            return None
        prog = QProgressDialog("Reduzindo o artefato metálico…", "Interromper", 0, 100, self)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(300)

        def andar(feitos, total, *_a):
            prog.setMaximum(max(1, total))
            prog.setValue(feitos)
            QApplication.processEvents()
            return not prog.wasCanceled()

        try:
            out = DMAR.mar_volume(vol.data, progresso=andar)
        except (ValueError, InterruptedError) as e:
            prog.close()
            QMessageBox.information(self, "Artefato metálico", str(e))
            return None
        prog.setLabelText("Gravando a série corrigida…")
        from ipe.central.client_repo import upload_if_client
        from ipe.imaging.derived import Cancelado, save_plane_series
        from ipe.imaging.volume import MPRPlane
        nova = dataclasses.replace(vol, data=out["data"])
        try:
            s_uid, _sops = save_plane_series(MPRPlane(nova, 0), self.repo.db, self.storage_root,
                                             description=DESC_MAR, progresso=andar)
        except Cancelado:
            prog.close()
            return None
        prog.close()
        study = getattr(vp, "study_uid", "") or getattr(self, "study_uid", "")
        upload_if_client(self.repo, study)
        try:
            self.recarregar_series()
        except Exception:  # noqa: BLE001
            log.exception("recarregar séries")
        if mostrar:
            self._mostrar_em_quadro_livre(vp, s_uid)
        self.status_message.emit(f"Artefato metálico reduzido em {out['cortes']} corte(s) com metal: série nova "
                                 f"“{DESC_MAR}”. Compare com a original; a original não muda.")
        return s_uid

    # ------------------------------------------------------------------ escaneamento intraoral
    def abrir_escaneamento_intraoral(self, caminho: str | None = None) -> dict | None:
        vp, uid, vol, arco = self._serie_odonto()
        if vol is None:
            QMessageBox.information(self, "Escaneamento intraoral", "Abra a série de cortes (CBCT) no quadro.")
            return None
        if caminho is None:
            caminho, _f = QFileDialog.getOpenFileName(self, "Escaneamento intraoral (STL)", "", "STL (*.stl *.STL)")
            if not caminho:
                return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            verts, faces = DI.ler_stl(caminho)
            scan = DI.amostrar_malha(verts, faces)
            dentes = DI.pontos_dos_dentes(vol, arco)
            reg = DI.registrar(scan, dentes)
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Escaneamento intraoral", str(e))
            return None
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            log.exception("escaneamento intraoral")
            QMessageBox.warning(self, "Escaneamento intraoral", f"Não consegui encaixar o escaneamento: {e}")
            return None
        v2 = DI.transformar(verts, reg["R"], reg["t"])
        self.__dict__.setdefault("_intraoral", {})[uid] = (v2, faces)
        from ipe.imaging import overlays as O
        chave = f"odonto:intraoral:{uid}"
        self.overlay_objects[:] = [o for o in self.overlay_objects if o.key != chave]
        obj = O.OverlayObject(chave, FONTE_SCAN, "Escaneamento intraoral", DI.COR_SCAN)
        obj.study_uid = getattr(vp, "study_uid", "") or getattr(self, "study_uid", "")
        obj.volumes.append(DI.mascara_da_malha(v2, faces))
        self.overlay_objects.append(obj)
        try:
            self._apply_overlays()
        except Exception:  # noqa: BLE001
            log.exception("sobrepor o escaneamento")
        try:
            self.repo.set_app_setting(f"intraoral.{uid}", {"arquivo": str(caminho), "R": np.asarray(reg["R"]).round(6).tolist(),
                                                           "t": np.asarray(reg["t"]).round(4).tolist(),
                                                           "rms_mm": reg["rms_mm"], "fracao_05mm": reg["fracao_05mm"]})
        except Exception:  # noqa: BLE001
            log.exception("gravar o registro do escaneamento")
        QApplication.restoreOverrideCursor()
        pct = 100 * reg["fracao_05mm"]
        txt = (f"Escaneamento intraoral sobreposto: erro {reg['rms_mm']:.2f} mm (RMS), {pct:.0f}% dos pontos a menos "
               "de 0,5 mm dos dentes da CBCT.")
        if reg["rms_mm"] > 0.5 or pct < 50:
            txt += " CUIDADO: o encaixe não está bom; confira nos cortes antes de usar."
        self._guardar_relatorio(txt)
        return reg

    def malhas_intraorais(self, uid: str) -> list:
        """A malha do escaneamento já encaixada (para exportar junto com o planejamento)."""
        from ipe.imaging.mesh_io import Part
        m = (self.__dict__.get("_intraoral") or {}).get(uid)
        if not m:
            return []
        v, f = m
        return [Part("Escaneamento intraoral", np.asarray(v, np.float32), np.asarray(f, np.int32), DI.COR_SCAN)]
