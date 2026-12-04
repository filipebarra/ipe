"""Odontologia, regiões (0.100.170): via aérea, seio maxilar, altura óssea residual, ATM e estruturas de
risco do implante. O cálculo mora em `imaging/dental_regioes.py`; aqui só o que é da tela."""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from ipe.imaging import dental_regioes as R
from ipe.imaging.estruturas import Grade

log = logging.getLogger(__name__)

MODOS = {
    "via": "Via aérea: clique dentro da via aérea (corte axial, na faixa da faringe)",
    "seio": "Seio maxilar: clique no ar do seio",
    "altura": "Altura óssea residual: clique na crista do rebordo (corte transversal ou coronal)",
}


class OdontoRegioesMixin:
    _regiao_modo = "via"
    _via_len_mm = 80.0

    # ------------------------------------------------------------------ escolha da ferramenta
    def escolher_regiao(self, modo: str) -> None:
        """Deixa o botão esquerdo pronto para o próximo clique (via aérea, seio, altura, risco:<nome>)."""
        self._regiao_modo = modo
        from ipe.ui.viewer.odonto_medidas_aba import MODOS_MEDIDAS          # 0.100.173
        texto = MODOS.get(modo) or MODOS_MEDIDAS.get(modo) or f"{modo.split(':', 1)[-1]}: clique no local"
        self.set_left_tool("regiao")
        self.status_message.emit(texto)

    def comprimento_da_via_aerea(self) -> bool:
        v, ok = QInputDialog.getDouble(self, "Via aérea", "Comprimento a analisar em volta do clique (mm):",
                                       self._via_len_mm, 30.0, 200.0, 0)
        if ok:
            self._via_len_mm = float(v)
        return ok

    def regiao_clicada(self, vp, pt) -> bool:
        modo = self._regiao_modo
        if modo == "via":
            return self.via_aerea(vp, pt)
        if modo == "seio":
            return self.seio_maxilar(vp, pt)
        if modo == "altura":
            return self.altura_residual(vp, pt)
        if modo.startswith("fdi:"):                                       # 0.100.174
            return self.fdi_clicado(vp, pt, modo.split(":", 1)[1])
        if modo == "atm_medir":                                          # 0.100.173
            return self.atm_medir(vp, pt)
        if modo == "cisto":
            return self.cisto_do_seio(vp, pt)
        if modo.startswith("risco:"):
            return self.marcar_risco(vp, pt, modo.split(":", 1)[1])
        return False

    # ------------------------------------------------------------------ volume e painel
    def _volume_da_regiao(self, vp):
        """(quadro de origem, volume, grade) do exame onde se clicou; None se o quadro não tem série de cortes."""
        origem, _ = self._arcada_de(vp)
        src = origem or vp
        uid = self._source_series(src)
        if uid is None:
            QMessageBox.information(self, "Odontologia", "Clique num quadro com uma série de cortes (CBCT, TC).")
            return None
        vol = self._volume_for(src, uid)
        if vol is None:
            return None
        self._aviso_hu(src, uid, vol)
        return src, vol, Grade.do_volume(vol)

    def _aviso_hu(self, src, uid, vol) -> None:
        """Uma vez por série: lembra que o cinza da CBCT não é HU."""
        vistos = self.__dict__.setdefault("_hu_avisados", set())
        if uid in vistos:
            return
        s = self._series_row(uid)
        desc = getattr(s, "description", "") or ""
        dz, dy, dx = float(vol.dz), float(vol.dy), float(vol.dx)
        ext = (vol.data.shape[0] * dz, vol.data.shape[1] * dy, vol.data.shape[2] * dx)
        if R.parece_cbct((dz, dy, dx), ext, desc, getattr(s, "modality", "CT") if s else "CT"):
            vistos.add(uid)
            self.status_message.emit(R.AVISO_HU)

    def _estrutura_no_painel(self, src, grade, nome, mascara, offset, cor, tipo="órgão"):
        """Põe a máscara como estrutura editável no painel Estruturas (a mesma grade do volume)."""
        painel = self.abrir_estruturas(src)
        if painel.grade is None or tuple(painel.grade.forma) != tuple(grade.forma):
            self.status_message.emit("O painel Estruturas está com outra série; feche-o e tente de novo.")
            return None
        from ipe.imaging import estruturas as ES
        e = ES.nova(painel.estruturas, nome, tipo)
        e.cor = tuple(int(c) for c in cor)
        e.fonte = "Odontologia"
        e.definir(mascara, offset)
        e.alterada = True
        painel.estruturas.append(e)
        painel._gravado = False
        painel._encher(e)
        painel._redesenhar()
        return e

    def _ponto_ijk(self, grade, pt):
        i, j, k = (float(x) for x in grade.para_ijk(pt)[0])
        return i, j, k

    def _guardar_relatorio(self, texto: str) -> None:
        if self.__dict__.get("_hu_avisados"):
            texto += " (CBCT: o cinza não é HU calibrado.)"
        self.ultimo_relatorio_odonto = texto
        self.status_message.emit(texto.replace("\n", "  "))

    def copiar_relatorio_odonto(self) -> bool:
        t = getattr(self, "ultimo_relatorio_odonto", "")
        if not t:
            self.status_message.emit("Ainda não há resultado para copiar (meça a via aérea, o seio ou a altura óssea).")
            return False
        QApplication.clipboard().setText(t)
        self.status_message.emit("Resultado copiado para a área de transferência.")
        return True

    def tamanho_de_implante(self, diametro: float, comprimento: float) -> None:
        """Tamanho pronto (os mais usados): vale para os próximos e para o último implante colocado."""
        self._impl_dim = (float(diametro), float(comprimento))
        src, arco = self._arcada_de()
        if arco is not None and arco.implantes:
            arco.implantes[-1].diametro, arco.implantes[-1].comprimento = self._impl_dim
            self._marcas_da_arcada(src)
            self._salvar_arcada(src)
        self.status_message.emit(f"Implante Ø{diametro:g}×{comprimento:g} mm.")

    # ------------------------------------------------------------------ via aérea
    def via_aerea(self, vp, pt) -> bool:
        r = self._volume_da_regiao(vp)
        if r is None:
            return False
        src, vol, grade = r
        dx, dy, dz = grade.espacamento
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            seg = R.segmentar_cavidade(vol.data, (dz, dy, dx), self._ponto_ijk(grade, pt),
                                       (35.0, 35.0, self._via_len_mm / 2))
            res = R.resumo_via_aerea(seg["mascara"], (dz, dy, dx), seg["offset"])
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Via aérea", str(e))
            return False
        except Exception:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            log.exception("via aérea")
            QMessageBox.information(self, "Via aérea", "Não consegui medir a via aérea neste ponto.")
            return False
        QApplication.restoreOverrideCursor()
        self._estrutura_no_painel(src, grade, "Via aérea", seg["mascara"], seg["offset"], (90, 200, 255))
        k0 = seg["offset"][0]
        est = R.faixa_estreita_mascara(seg["mascara"], res["estreita"])
        if est.any():
            self._estrutura_no_painel(src, grade, "Via aérea: faixa estreita", est, seg["offset"], (255, 70, 70), "lesão")
        z_min = float(grade.para_mm([[0, 0, res["k_min"]]])[0][2])
        txt = (f"Via aérea: volume {res['volume_ml']:.1f} mL; área mínima {res['area_min_mm2']:.0f} mm² "
               f"(corte {res['k_min'] + 1}, z = {z_min:.1f} mm); área média {res['area_media_mm2']:.0f} mm²; "
               f"{res['extensao_mm']:.0f} mm analisados.")
        if seg["vazou"]:
            txt += " CUIDADO: a segmentação vazou para fora da via aérea; reduza o comprimento ou corrija a estrutura."
        legenda = self.mapa_da_via_aerea(src, vol, seg["mascara"], seg["offset"], (dz, dy, dx))   # 0.100.172
        if legenda:
            txt += " " + legenda
        self._guardar_relatorio(txt)
        return True

    # ------------------------------------------------------------------ seio maxilar
    def seio_maxilar(self, vp, pt) -> bool:
        r = self._volume_da_regiao(vp)
        if r is None:
            return False
        src, vol, grade = r
        dx, dy, dz = grade.espacamento
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = R.analisar_seio(vol.data, (dz, dy, dx), self._ponto_ijk(grade, pt))
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Seio maxilar", str(e))
            return False
        except Exception:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            log.exception("seio maxilar")
            QMessageBox.information(self, "Seio maxilar", "Não consegui medir o seio neste ponto.")
            return False
        QApplication.restoreOverrideCursor()
        self._estrutura_no_painel(src, grade, "Seio maxilar (ar)", out["ar"], out["offset"], (120, 220, 255))
        if out["mucosa"].any():
            self._estrutura_no_painel(src, grade, "Seio: espessamento / velamento", out["mucosa"], out["offset"],
                                      (255, 150, 60), "lesão")
        txt = (f"Seio maxilar: ar {out['volume_ar_ml']:.1f} mL; espessamento mucoso/velamento "
               f"{out['volume_mucosa_ml']:.1f} mL ({out['velamento_pct']:.0f} % do seio); espessura máxima "
               f"estimada {out['espessamento_max_mm']:.0f} mm.")
        if out["vazou"]:
            txt += " CUIDADO: a delimitação pode ter vazado pelo óstio ou pela parede; confira e corrija no painel Estruturas."
        txt += " Estimativa: confira nos cortes."
        self._guardar_relatorio(txt)
        return True

    # ------------------------------------------------------------------ altura óssea residual
    def altura_residual(self, vp, pt) -> bool:
        r = self._volume_da_regiao(vp)
        if r is None:
            return False
        src, vol, grade = r
        try:
            out = R.altura_ossea_residual(vol.data, grade, pt)
        except ValueError as e:
            QMessageBox.information(self, "Altura óssea", str(e))
            return False
        pt = np.asarray(pt, float)
        fim = np.asarray(out["ponto_fim"], float)
        self._marca_de_altura(src, pt, fim, out["altura_mm"])
        txt = (f"Altura óssea residual: {out['altura_mm']:.1f} mm da crista até o ar do seio (na vertical). "
               "Em CBCT use como medida de distância, não de densidade.")
        self._guardar_relatorio(txt)
        return True

    def _marca_de_altura(self, src, a, b, h) -> None:
        """Linha com a medida nos cortes transversais e na panorâmica, se a arcada está aberta."""
        alvos = getattr(src, "_arcada_alvos", None)
        if not alvos:
            return
        pan, cts = alvos[0].mpr_plane, alvos[1].mpr_plane
        try:
            ap, bp = pan.projetar(a), pan.projetar(b)
            alvos[0].marcas_img = [m for m in alvos[0].marcas_img if m.get("rotulo") != "altura"] + [
                {"tipo": "linha", "pts": [(ap[0], ap[1]), (bp[0], bp[1])], "cor": (255, 90, 255), "larg": 2,
                 "rotulo": "altura", "texto": f"{h:.1f} mm"}]
            ac, bc = cts.projetar(alvos[1].index, a), cts.projetar(alvos[1].index, b)
            alvos[1].marcas_img = [m for m in alvos[1].marcas_img if m.get("rotulo") != "altura"] + [
                {"tipo": "linha", "pts": [(ac[0], ac[1]), (bc[0], bc[1])], "cor": (255, 90, 255), "larg": 2,
                 "rotulo": "altura", "texto": f"{h:.1f} mm"}]
            alvos[0].update()
            alvos[1].update()
        except Exception:  # noqa: BLE001
            log.exception("marca da altura óssea")

    # ------------------------------------------------------------------ ATM
    def atm_linha(self, vp, p0, p1) -> bool:
        """ATM: a linha desenhada no axial ao longo do côndilo vira cortes perpendiculares a ele."""
        pl = vp.plane()
        if pl is None or abs(float(pl[3][2])) < 0.9:
            QMessageBox.information(self, "ATM", "Desenhe a linha num corte axial, ao longo do côndilo "
                                    "(do polo medial ao lateral).")
            return False
        try:
            info = R.plano_da_atm(p0, p1)
        except ValueError as e:
            QMessageBox.information(self, "ATM", str(e))
            return False
        L = max(info["comprimento_mm"], 20.0)
        a = info["centro"] - info["h"] * L / 2
        b = info["centro"] + info["h"] * L / 2
        ok = self.create_oblique(vp, a, b)
        if ok:
            uid = self._source_series(vp)
            vol = self._volume_for(vp, uid) if uid else None
            lado = ""
            if vol is not None:
                meio = vol.origin + vol.matrix() @ (np.array(vol.data.shape[::-1], float) / 2)
                lado = "esquerda" if float(info["centro"][0]) > float(meio[0]) else "direita"
            self.status_message.emit(
                f"ATM {lado}: cortes perpendiculares ao côndilo ({info['comprimento_mm']:.0f} mm de eixo). "
                "Role o quadro para percorrer o côndilo do polo medial ao lateral; repita do outro lado.")
        return ok

    # ------------------------------------------------------------------ estruturas de risco do implante
    def marcar_risco(self, vp, pt, nome: str) -> bool:
        src, arco = self._arcada_de(vp)
        if src is None:
            QMessageBox.information(self, "Estruturas de risco", "Trace a arcada primeiro (ferramenta Arcada).")
            return False
        pt = np.asarray(pt, float)
        raio = R.RISCO_RAIO.get(nome, 1.0)
        arco.riscos = [r for r in arco.riscos if not (r["nome"] == nome and float(np.linalg.norm(r["pt"] - pt)) < 1.5)]
        arco.riscos.append({"nome": nome, "pt": pt, "raio": raio})
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)
        self.status_message.emit(f"{nome} marcado ({len([r for r in arco.riscos if r['nome'] == nome])} ponto(s)). "
                                 "O implante passa a avisar a distância até ele.")
        return True

    def limpar_riscos(self) -> None:
        src, arco = self._arcada_de()
        if arco is None or not arco.riscos:
            return
        arco.riscos = []
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)

    def _risco_do_implante(self, arco, imp):
        """(nome, distância mm, margem mm) da estrutura de risco mais apertada, ou None se não há nenhuma."""
        melhor = None
        for nome in {r["nome"] for r in arco.riscos}:
            pts = [r["pt"] for r in arco.riscos if r["nome"] == nome]
            raio = max(r["raio"] for r in arco.riscos if r["nome"] == nome)
            d = R.distancia_ao_risco(imp, pts, raio)
            margem = R.RISCOS.get(nome, 2.0)
            if melhor is None or d - margem < melhor[1] - melhor[2]:
                melhor = (nome, d, margem)
        return melhor

