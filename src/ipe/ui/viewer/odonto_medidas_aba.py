"""Odontologia, etapa 2 do pacote (0.100.173): medidas da ATM (espaço articular D × E), cistos do seio,
panorâmica sintética e ceph lateral. O cálculo mora em `imaging/dental_medidas.py` e
`imaging/dental_projecoes.py`; aqui só o que é da tela."""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from ipe.imaging import dental_medidas as DM
from ipe.imaging import dental_projecoes as DP

log = logging.getLogger(__name__)

MODOS_MEDIDAS = {
    "atm_medir": "ATM: no corte perpendicular ao côndilo, clique no meio da cabeça do côndilo",
    "cisto": "Cisto do seio: clique dentro da lesão (tecido mole dentro do seio)",
}
COR_ATM = (90, 230, 255)
COR_CISTO = (255, 110, 170)


class OdontoMedidasMixin:
    # ------------------------------------------------------------------ ATM
    def atm_medir(self, vp, pt) -> bool:
        """Espaço articular anterior, superior e posterior e largura AP do côndilo, no corte do clique."""
        pl = vp.plane()
        uid = self._source_series(vp)
        vol = self._volume_for(vp, uid) if uid else None
        if pl is None or vol is None:
            QMessageBox.information(self, "ATM", "Clique num corte de uma série de cortes (o corte perpendicular "
                                                 "da ATM ou um sagital).")
            return False
        _pos, row, col, _n = pl
        try:
            out = DM.medir_atm(vol.data, vol.matrix(), vol.origin, pt, row, col)
        except ValueError as e:
            QMessageBox.information(self, "ATM", str(e))
            return False
        meio = vol.origin + vol.matrix() @ (np.array(vol.data.shape[::-1], float) / 2)
        lado = "esquerda" if float(np.asarray(pt)[0]) > float(meio[0]) else "direita"
        medidas = self.__dict__.setdefault("_atm_medidas", {})
        medidas[lado] = out
        self._marcas_atm(vp, out)
        self._guardar_relatorio(DM.texto_atm(medidas))
        return True

    def _marcas_atm(self, vp, out) -> None:
        marcas = [m for m in getattr(vp, "marcas_img", []) if m.get("rotulo") != "atm"]
        for nome, (a, b) in out["segmentos"].items():
            pa, pb = vp.patient_to_pixel(np.asarray(a)), vp.patient_to_pixel(np.asarray(b))
            if pa is None or pb is None:
                continue
            marcas.append({"tipo": "linha", "pts": [(pa[0], pa[1]), (pb[0], pb[1])], "cor": COR_ATM, "larg": 2,
                           "rotulo": "atm", "texto": f"{nome[:3]}. {out['espacos'][nome]:.1f} mm"})
        vp.marcas_img = marcas
        vp.update()

    def limpar_atm(self) -> None:
        self.__dict__["_atm_medidas"] = {}
        for v in getattr(self, "viewports", []):
            if getattr(v, "marcas_img", None):
                v.marcas_img = [m for m in v.marcas_img if m.get("rotulo") != "atm"]
                v.update()

    # ------------------------------------------------------------------ cisto do seio
    def cisto_do_seio(self, vp, pt) -> bool:
        r = self._volume_da_regiao(vp)
        if r is None:
            return False
        src, vol, grade = r
        dx, dy, dz = grade.espacamento
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = DM.cisto_do_seio(vol.data, (dz, dy, dx), self._ponto_ijk(grade, pt))
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Cisto do seio", str(e))
            return False
        except Exception:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            log.exception("cisto do seio")
            QMessageBox.information(self, "Cisto do seio", "Não consegui delimitar a lesão neste ponto.")
            return False
        QApplication.restoreOverrideCursor()
        painel = self.abrir_estruturas(src)
        n = 1 + sum(1 for e in (getattr(painel, "estruturas", None) or []) if str(e.nome).startswith("Cisto do seio"))
        self._estrutura_no_painel(src, grade, f"Cisto do seio {n}", out["mascara"], out["offset"], COR_CISTO, "lesão")
        a, b, c = out["diametros_mm"]
        txt = (f"Lesão no seio maxilar (aspecto de cisto de retenção/pseudocisto): {out['volume_ml']:.2f} mL, "
               f"{a:.0f} × {b:.0f} × {c:.0f} mm.")
        if out["vazou"]:
            txt += " CUIDADO: a delimitação encostou na borda da caixa; confira e corrija no painel Estruturas."
        txt += " Estimativa: confira nos cortes."
        self._guardar_relatorio(txt)
        return True

    # ------------------------------------------------------------------ projeções
    def _gravar_projecao(self, src, vol, img: np.ndarray, espac, descricao: str, numero: int):
        from ipe.central.client_repo import upload_if_client
        from ipe.imaging.derived import save_secondary_capture
        storage = getattr(self, "storage_root", None)
        if storage is None:
            return None
        rgb = np.repeat(np.asarray(img, np.uint8)[..., None], 3, axis=2)
        extra = {"PixelSpacing": [f"{espac[0]:.4f}", f"{espac[1]:.4f}"]}
        s_uid, _sops = save_secondary_capture(rgb, vol.source_path, self.repo.db, storage, descricao,
                                              series_number=numero, extra=extra)
        study = getattr(src, "study_uid", "") or getattr(self, "study_uid", "")
        upload_if_client(self.repo, study)
        try:
            self.recarregar_series()
        except Exception:  # noqa: BLE001
            log.exception("recarregar séries")
        return s_uid

    def _mostrar_em_quadro_livre(self, src, s_uid: str) -> None:
        ocupados = {id(src), *(id(v) for v in (getattr(src, "_arcada_alvos", None) or ()))}
        livre = next((v for v in self._shown() if id(v) not in ocupados and getattr(v, "render3d", None) is None), None)
        if livre is None:
            livre = next((v for v in self._shown() if id(v) not in ocupados), None)
        if livre is None:
            self.set_layout(2, 2)
            livre = next((v for v in self._shown() if id(v) not in ocupados), None)
        if livre is not None:
            self.load_series_into(livre, s_uid)

    def panoramica_sintetica(self) -> str | None:
        """A panorâmica que imita a radiografia, pela faixa focal da arcada, gravada no exame."""
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Odontologia", "Trace ou abra a arcada primeiro (ferramenta Arcada).")
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = DP.panoramica_sintetica(arco)
            s_uid = self._gravar_projecao(src, arco.vol, out["img"], out["espacamento"],
                                          "Panorâmica sintética (Ipê)", 975)
        finally:
            QApplication.restoreOverrideCursor()
        if s_uid:
            self._mostrar_em_quadro_livre(src, s_uid)
            self.status_message.emit(f"Panorâmica sintética gravada no exame (faixa focal de {out['faixa_mm']:.0f} mm). "
                                     "Na horizontal, a régua mede ao longo da arcada.")
        return s_uid

    def ceph_lateral(self, vp=None) -> str | None:
        """Telerradiografia lateral sintética (projeção paralela, sem a ampliação da radiografia), gravada no exame."""
        src, arco = self._arcada_de()
        vp = vp or src or self.active
        uid = self._source_series(vp) if vp is not None else None
        vol = arco.vol if arco is not None else (self._volume_for(vp, uid) if uid else None)
        if vol is None:
            QMessageBox.information(self, "Ceph lateral", "Abra a série de cortes da cabeça (CBCT ou TC de face).")
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = DP.ceph_lateral(vol)
            s_uid = self._gravar_projecao(src or vp, vol, out["img"], out["espacamento"], "Ceph lateral sintética (Ipê)", 976)
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Ceph lateral", str(e))
            return None
        QApplication.restoreOverrideCursor()
        if s_uid:
            self._mostrar_em_quadro_livre(src or vp, s_uid)
            self.status_message.emit("Ceph lateral sintética gravada no exame: projeção paralela, sem a ampliação de "
                                     "~10% da telerradiografia convencional; o campo é o do exame.")
        return s_uid
