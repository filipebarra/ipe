"""MPR, volumes e planos no visualizador (mixin do ViewerTab, separado do `viewer_tab.py` na 0.100.41).

Aqui ficam: o modo MPR, o volume de cada série (com a mesa tirada), os mapas da dinâmica como quadro, o plano de cada
quadro (axial, coronal, sagital, oblíquo, curvo, espessura) e a reconstrução da etapa em 3D.

Os métodos continuam sendo do ViewerTab (mesmos nomes): o resto do programa e os testes não mudam.
"""

from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication, QInputDialog, QMenu, QMessageBox, QProgressDialog,
)

from ipe.core.sysinfo import auto_volume_mb
from ipe.imaging.series import build_frames
from ipe.imaging.curved import CurvedPlane
from ipe.imaging.dental import Arcada, CortesTransversais, PanoramicaArcada
from ipe.imaging.volume import SLAB_MODES, MPRPlane, ObliquePlane, VolumeError, build_volume
from ipe.ui.viewer.viewport import Viewport
# LAYOUTS e as tabelas de ferramentas moram na barra (0.100.39); outros módulos ainda os importam daqui
from ipe.ui.viewer.barra import BarraMixin, LAYOUTS, MEASURE_TOOLS, SLAB_CHOICES, TOOL_ICONS, TOOL_SHORT  # noqa: F401

log = logging.getLogger("ipe.ui.viewer.viewer_tab")      # o mesmo registro de antes da separação


class MPRMixin:
    """MPRMixin: métodos do ViewerTab separados (mesmos nomes)."""

    # ================================================================ MPR
    def toggle_mpr(self, on: bool) -> None:
        if on:
            ok = self._enter_mpr()
            if not ok:
                self.mpr_action.blockSignals(True)
                self.mpr_action.setChecked(False)
                self.mpr_action.blockSignals(False)
        else:
            self._exit_mpr()

    def _source_series(self, vp: Viewport | None) -> str | None:
        """Série original do quadro (também quando ele já mostra uma reconstrução)."""
        if vp is None:
            return None
        if vp.mpr_plane is not None and vp.series_uid.startswith("mpr:"):
            return vp.series_uid.split(":")[1]
        if getattr(vp, "render3d", None) is not None:
            return vp.render3d.src_uid or None
        if vp.series_uid.startswith("group:"):
            # Dinâmica: a série da fase que está na tela. Sem isso, abrir sempre como dinâmica
            # (0.69) tiraria o MPR, o oblíquo e a segmentação de toda série que é fase.
            try:
                g = self.groups.get(int(vp.series_uid.split(":")[1]))
            except ValueError:
                g = None
            if g is None or g.get("fases") or not g.get("series_uids"):
                return None
            return g["series_uids"][min(max(int(vp.phase or 0), 0), len(g["series_uids"]) - 1)]
        if not vp.frames or vp.frames[0].is_virtual or vp.series_uid.startswith(("key:", "mg:")):
            return None
        return vp.series_uid

    def _volume_for(self, src: Viewport, uid: str, perguntar: bool = True,
                    frames: list | None = None, chave: str | None = None):
        """Volume da série `uid` (do cache, se já montado). `frames`/`chave`: monta destes quadros
        — a fase de uma dinâmica que o protocolo pede (0.90)."""
        # em série 4D cada fase tem o seu volume: a chave do cache leva a fase junto
        fase4d = src.cardiac_where()[1] if getattr(src, "is_4d", None) and src.is_4d() else 0
        if chave is None:
            chave = uid if not fase4d else f"{uid}#fase{fase4d}"
        vol = self._volumes.get(chave)
        if vol is not None:
            self._volumes[chave] = self._volumes.pop(chave)       # o mais recente fica por último
            return vol
        if frames is None:
            frames = src.frames
            if src.mpr_plane is not None or src.series_uid != uid:
                frames = build_frames(self.repo.instances_for_series(uid), uid)
        else:
            fase4d = 0
        limit = int(self.settings.get("performance.max_volume_mb", 0) or auto_volume_mb())
        h, w = src._img.pixels.shape[:2] if src._img is not None and src.mpr_plane is None else (512, 512)
        est = len(frames) * h * w * 2 / 1024 / 1024
        if est > limit and not perguntar:
            return None
        if est > limit and QMessageBox.question(
                self, "MPR", f"O volume vai ocupar cerca de {est:,.0f} MB de memória, acima do "
                f"limite de {limit:,.0f} MB (Preferências → Desempenho).\n\nMontar mesmo assim?"
                .replace(",", ".")) != QMessageBox.Yes:
            return None
        if not perguntar:
            # pedido do protocolo ao abrir o exame: sem janela de progresso — ela aparecia e
            # fechava e levava o foco do teclado junto (as setas das etapas paravam de responder)
            class _SemJanela:
                def close(self):
                    pass
            dlg = _SemJanela()

            def progress(done: int, total: int) -> bool:
                # 0.100.155: montar o volume de uma TC grande leva segundos; sem isto a janela ficava congelada
                # (e o Windows a marcava "Não está respondendo"). Mostra o andamento na barra de baixo e deixa a
                # tela repintar — sem eventos de teclado/mouse, que mexeriam no protocolo no meio da montagem.
                if done % 6 == 0 or done == total:
                    try:
                        from PySide6.QtCore import QEventLoop
                        from ipe.core.i18n import tr
                        jan = self.window()
                        if hasattr(jan, "statusBar"):
                            jan.statusBar().showMessage(
                                tr("Montando o volume 3D… {a}/{b} cortes").format(a=done, b=total)
                                if done < total else "", 0)
                        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 15)
                    except Exception:  # noqa: BLE001
                        pass
                return True
        else:
            dlg = QProgressDialog("Montando volume…", "Cancelar", 0, len(frames), self)
            dlg.setWindowTitle("MPR")
            dlg.setWindowModality(Qt.WindowModal)
            dlg.setMinimumDuration(300)

            def progress(done: int, total: int) -> bool:
                if done % 8 == 0 or done == total:
                    dlg.setValue(done)
                    QApplication.processEvents()
                return not dlg.wasCanceled()
        fase = fase4d
        try:
            vol = build_volume(frames, self.cache, progress, phase=fase)
        except VolumeError as e:
            dlg.close()
            if perguntar:
                QMessageBox.information(self, "MPR", str(e))
            return None
        dlg.close()
        if bool(self.settings.get("viewer.tirar_mesa", False)) and (src.modality or "").upper() == "CT":
            vol = self.tirar_a_mesa(vol)                    # 0.99.31 (onda A5)
        # 0.100.156: guarda os volumes mais recentes enquanto couberem no limite de memória (antes só o último): trocar
        # de etapa do protocolo (TC coronal ↔ MIP do PET ↔ TC axial) remontava a TC inteira a cada passo.
        self._volumes.pop(chave, None)
        self._volumes[chave] = vol
        total = 0.0
        manter: dict = {}
        for k, v in reversed(list(self._volumes.items())):
            total += float(getattr(v, "nbytes_mb", 0) or 0)
            if manter and total > limit:
                break
            manter[k] = v
        self._volumes = dict(reversed(list(manter.items())))
        return vol

    def tirar_a_mesa(self, vol):
        """O volume do MPR/3D sem a mesa da TC (imaging/mesa.py). A série original não muda."""
        from ipe.imaging import mesa
        try:
            dados, mexeu = mesa.tirar_a_mesa(vol.data, vol.dx, vol.dy, vol.dz)
        except Exception:  # noqa: BLE001
            log.exception("tirar a mesa")
            return vol
        if mexeu:
            vol.data = dados
            vol.warnings.append("mesa da TC retirada (só no MPR e no 3D)")
        return vol

    def apagar_imagem(self, vp) -> bool:
        """0.99.31 (onda A7): apaga só a imagem do quadro (botão direito ▸ Apagar esta imagem…)."""
        from ipe.auth import session as S
        if vp is None or not vp.frames or vp.frames[0].is_virtual:
            return False
        if not S.require("delete", self, "apagar imagens"):
            return False
        f = vp.frames[vp.index]
        n_mesmo = sum(1 for x in vp.frames if x.sop_uid == f.sop_uid)
        extra = f" (o arquivo tem {n_mesmo} quadros; todos saem)" if n_mesmo > 1 else ""
        if self.perguntar_apagar_imagem(f"Apagar esta imagem (nº {f.instance_number}){extra}?\n\n"
                                        "Medidas e imagem-chave dela saem junto. O arquivo só é apagado se "
                                        "estiver no armazenamento do programa; fica no registro de acesso.") is False:
            return False
        repo, storage, study_uid = self.repo, getattr(self, "storage_root", None), vp.study_uid

        def apagar():                                          # 0.100.144: fora da tela (no cliente é pela rede)
            repo.delete_instance(f.sop_uid, storage)
            S.audit(repo, "apagou_imagem", f"imagem nº {f.instance_number} — {f.sop_uid}", study_uid=study_uid)

        def fim(_res, erro):
            if erro is not None:
                e = erro
                QMessageBox.information(self, "Apagar imagem",
                                        str(e).split(": ", 1)[-1] if "Error:" in str(e) else str(e))
                return
            i = vp.index
            restantes = [x for x in vp.frames if x.sop_uid != f.sop_uid]
            vp.frames[:] = restantes
            vp.index = min(i, len(restantes) - 1)
            vp.go_to(vp.index)
            self.status_message.emit(f"Imagem nº {f.instance_number} apagada.")

        from ipe.ui.segundo_plano import rodar
        return rodar(self, "Apagando a imagem", apagar, fim)

    def perguntar_apagar_imagem(self, texto: str) -> bool:
        return QMessageBox.question(self, "Apagar imagem", texto) == QMessageBox.Yes

    def alternar_mesa(self, on: bool) -> None:
        """Liga/desliga "Tirar a mesa da TC" e remonta os volumes na próxima vez."""
        self.settings.set("viewer.tirar_mesa", bool(on))
        self.settings.save()
        self._volumes = {}
        self.status_message.emit(("Mesa da TC: retirada" if on else "Mesa da TC: mostrada")
                                 + " nos próximos volumes montados — feche e abra o MPR/3D para valer agora.")

    # ------------------------------------------------------------ mapas da dinâmica
    def _mapa_do_quadro(self, vp) -> tuple | None:
        """(sessão, chave do mapa) se o quadro mostra um mapa paramétrico da dinâmica."""
        sess = getattr(self, "dyn", None)
        if sess is None or vp is None:
            return None
        from ipe.imaging.dynamic import TODOS_OS_MAPAS as MAPS
        chave = getattr(vp, "dyn_key", None)
        if chave not in MAPS:
            return None
        pref = (f"dyn:{id(sess.maps)}:", f"dynmpr:{id(sess.maps)}:")
        return (sess, chave) if vp.series_uid.startswith(pref) else None

    def _volume_do_mapa(self, sess, kind: str):
        """Volume 3D do mapa, para reconstruir em outro plano. Monta uma vez por mapa.

        O mapa é calculado corte a corte, sob demanda. Virar axial/coronal/sagital obriga a
        calcular **todos** os cortes: é demorado, então tem barra e botão de parar.
        """
        from ipe.imaging.dynamic import COMPOSTOS
        if kind in COMPOSTOS:                    # 0.99.64: o mapa em cor fica no plano da aquisição
            self.status_message.emit("O mapa em cor é só no plano da aquisição: reformate um mapa de valores.")
            return None
        cache = getattr(self, "_vol_mapas", None)
        if cache is None:
            cache = self._vol_mapas = {}
        chave = f"{id(sess.maps)}:{kind}"
        if chave in cache:
            return cache[chave]
        from ipe.imaging.dynamic import TODOS_OS_MAPAS as MAPS
        from ipe.imaging.volume import VolumeError
        # Um mapa de RM de mama do acervo dele dá ~105 MB (100 cortes de 512²) e leva uns 7 s.
        # Com quatro mapas reorientados isso passa de 400 MB, então o cache guarda só os dois
        # últimos e o limite de memória do MPR também vale aqui.
        est = sess.maps.n * sess.maps.shape[0] * sess.maps.shape[1] * 4 / 1024 / 1024
        limite = int(self.settings.get("performance.max_volume_mb", 0) or auto_volume_mb())
        if est > limite and QMessageBox.question(
                self, "Reconstrução do mapa",
                f"O volume do mapa vai ocupar cerca de {est:,.0f} MB, acima do limite de "
                f"{limite:,.0f} MB (Preferências → Desempenho).\n\nMontar mesmo assim?"
                .replace(",", ".")) != QMessageBox.Yes:
            return None
        dlg = QProgressDialog(f"Montando o volume do mapa {MAPS[kind][0]}…", "Cancelar",
                              0, sess.maps.n, self)
        dlg.setWindowTitle("Reconstrução do mapa")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)

        def progresso(feitos: int, total: int) -> bool:
            if feitos % 4 == 0 or feitos == total:
                dlg.setValue(feitos)
                QApplication.processEvents()
            return not dlg.wasCanceled()

        try:
            vol = sess.maps.volume_do_mapa(kind, progresso)
        except VolumeError as e:
            dlg.close()
            QMessageBox.information(self, "Reconstrução do mapa", str(e))
            return None
        finally:
            dlg.close()
        cache[chave] = vol
        while len(cache) > 2:                   # guarda só os dois mapas mais recentes
            cache.pop(next(iter(cache)))
        return vol

    def _dyn_do_quadro(self, vp) -> tuple | None:
        """(sessão, chave) se o quadro é da dinâmica: mapa, subtração ou fase — no plano da
        aquisição ou já reconstruído."""
        sess = getattr(self, "dyn", None)
        if sess is None or vp is None:
            return None
        chave = str(getattr(vp, "dyn_key", "") or "")
        if not chave:
            return None
        mid = id(sess.maps)
        pref = (f"dyn:{mid}:", f"dynph:{mid}:", f"dynmpr:{mid}:")
        return (sess, chave) if vp.series_uid.startswith(pref) else None

    def _volume_da_fase_dyn(self, sess, i: int):
        """Volume de uma fase da dinâmica, para reconstruir o quadro de fase em outro plano."""
        cache = getattr(self, "_vol_mapas", None)
        if cache is None:
            cache = self._vol_mapas = {}
        chave = f"{id(sess.maps)}:ph{i}"
        if chave in cache:
            return cache[chave]
        from ipe.imaging.volume import VolumeError
        dlg = QProgressDialog(f"Montando a fase {i + 1} em 3D…", "Cancelar", 0, sess.maps.n, self)
        dlg.setWindowTitle("Reconstrução da fase")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)

        def progresso(feito, total):
            if feito % 8 == 0 or feito == total:
                dlg.setValue(feito)
                QApplication.processEvents()
            return not dlg.wasCanceled()
        try:
            vol = sess.maps.volume_da_fase(i, progresso)
        except VolumeError as e:
            QMessageBox.information(self, "Reconstrução da fase", str(e))
            return None
        finally:
            dlg.close()
        cache[chave] = vol
        while len(cache) > 2:
            cache.pop(next(iter(cache)))
        return vol

    def reformatar_mapa(self, vp, sess, kind: str, nome: str) -> bool:
        """Põe um quadro da dinâmica em axial, coronal, sagital ou oblíquo — ou de volta ao plano
        gravado. Vale para mapa, subtração **e fase** (0.68: pedido dele, *"no dinâmico, permita
        que eu possa mudar o eixo (sagital, axial, coronal e oblíquo)"* — antes só o mapa virava,
        e nunca em oblíquo).

        O quadro reorientado **não entra nas curvas**: ROI e ponto são medidos na grade em que a
        dinâmica foi adquirida, e uma ROI desenhada num corte reconstruído atravessaria vários
        cortes originais. Em vez de devolver número errado, o quadro sai da conta e diz por quê.
        A segmentação da lesão, ao contrário, funciona em qualquer plano: a semente é um ponto do
        paciente.
        """
        from ipe.imaging.dynamic import TODOS_OS_MAPAS as MAPS
        e_fase = kind.startswith("ph:")
        if nome == "Original":
            # Volta no corte que ele está olhando, não no que o índice do plano novo calhar de ser:
            # o índice de um sagital não quer dizer nada no plano da aquisição.
            idx = None
            centro = vp.ponto_central()
            if centro is not None:
                try:
                    idx = sess.maps.plane("ei" if e_fase else kind).index_for_point(np.asarray(centro, float))
                except Exception:  # noqa: BLE001
                    idx = None
            sess.show_view(vp, kind, index=idx)
            self._update_mpr_bar()
            self.update_reference_lines()
            sess.refresh()
            alvo = f"fase {int(kind[3:]) + 1}" if e_fase else MAPS[kind][0]
            self.status_message.emit(f"De volta ao plano da aquisição: {alvo}.")
            return True
        vol = self._volume_da_fase_dyn(sess, int(kind[3:])) if e_fase else self._volume_do_mapa(sess, kind)
        if vol is None:
            return False
        centro = vp.ponto_central()
        if centro is None:
            centro = vol.voxel_to_patient(vol.shape[2] / 2, vol.shape[1] / 2, vol.shape[0] / 2)
        if nome == "Oblíquo":
            pl = vp.plane()
            if pl is None:
                QMessageBox.information(self, "Oblíquo", "Este quadro não tem geometria para virar oblíquo.")
                return False
            try:
                plano = ObliquePlane.do_plano(vol, pl[1], pl[2], centro)
            except VolumeError as e:
                QMessageBox.information(self, "Oblíquo", str(e))
                return False
        else:
            plano = next((MPRPlane(vol, ax) for ax in (0, 1, 2) if MPRPlane(vol, ax).name == nome), None)
        if plano is None:
            QMessageBox.information(self, "Reconstrução da dinâmica",
                                    f"Não dá para montar o plano {nome} com a geometria desta dinâmica.")
            return False
        self._mostrar_plano_dyn(vp, sess, kind, plano, centro)
        return True

    def _mostrar_plano_dyn(self, vp, sess, kind: str, plano, centro) -> None:
        """Põe no quadro um plano reconstruído da dinâmica (mapa, subtração ou fase)."""
        from ipe.imaging.dynamic import TODOS_OS_MAPAS as MAPS
        info = self.study_infos.get(getattr(sess, "study_uid", self.study_uid), self.study_info)
        largura, nivel, janela_ok = vp.state.width, vp.state.level, vp.state.window_set
        vp.mpr_plane = plano
        vp.key_frames = self.key_set
        if kind.startswith("ph:"):
            i = int(kind[3:])
            vp.modality = "MR"
            rotulo = f"Fase {i + 1} — {sess.maps.dset.labels[i]} — {plano.name}"
        else:
            nome_mapa, _desc, u_rel, u_abs, _cmap = MAPS[kind]
            unidade = u_rel if sess.maps.relative else u_abs
            vp.modality = f"MAP {kind}"
            rotulo = (f"Mapa {nome_mapa} ({unidade}) — {plano.name}" if unidade
                      else f"Mapa {nome_mapa} — {plano.name}")
        vp.set_series(f"dynmpr:{id(sess.maps)}:{kind}:{plano.axis}", plano.frames(), rotulo, info,
                      start_index=plano.index_for_point(centro))
        vp.dyn_key = kind
        if kind.startswith("ph:"):
            if janela_ok:
                vp.set_window(largura, nivel, emit=False)
            vp.set_colormap("")
        else:
            w, l = sess.maps.window(kind)
            vp.set_window(w, l, emit=False)
            vp.set_colormap(vp.cor_padrao() or MAPS[kind][4])
        vp.ghosts = []
        vp.anonymize = self.anonymize
        self._update_mpr_bar()
        self._sync_slab_controls(vp)
        self.update_reference_lines()
        sess.refresh()
        self.status_message.emit(f"Reconstrução da dinâmica em {plano.name} ({plano.n} cortes). "
                                 "As curvas saem do plano da aquisição: volte ao original para "
                                 "medir ROI.")

    def reconstruct_plane(self, name: str) -> bool:
        """Reconstrução num único plano (axial, coronal ou sagital) no quadro ativo; os outros
        quadros continuam como estão (dá para comparar com a série original ao lado)."""
        src = self.active
        mapa = self._mapa_do_quadro(src)
        if mapa is not None:
            return self.reformatar_mapa(src, mapa[0], mapa[1], name)
        uid = self._source_series(src)
        if uid is None:
            QMessageBox.information(self, "Reconstrução", "Selecione um quadro com uma série (TC, RM, PET…).")
            return False
        vol = self._volume_for(src, uid)
        if vol is None:
            return False
        plane = next((MPRPlane(vol, ax) for ax in (0, 1, 2) if MPRPlane(vol, ax).name == name), None)
        if plane is None:
            QMessageBox.information(self, "Reconstrução", f"Não foi possível montar o plano {name} desta série.")
            return False
        width, level, win_set = src.state.width, src.state.level, src.state.window_set
        center = None
        if src._img is not None:
            h, w = src._img.pixels.shape[:2]
            center = src.pixel_to_patient(w / 2, h / 2)
        if center is None:
            center = vol.voxel_to_patient(vol.shape[2] / 2, vol.shape[1] / 2, vol.shape[0] / 2)
        s = self._series_row(uid)
        study_uid = s.study_uid if s else self.study_uid
        for_uid = src.for_uid
        vp = src
        vp.mpr_plane = plane
        vp.for_uid = for_uid
        vp.study_uid = study_uid
        vp.modality = s.modality if s else ""
        vp.key_frames = self.key_set
        vp.set_series(f"mpr:{uid}:{plane.axis}", plane.frames(), f"{plane.name} (reconstrução)",
                      self.study_infos.get(study_uid, self.study_info), start_index=plane.index_for_point(center))
        if win_set:
            vp.set_window(width, level, emit=False)
        vp.anonymize = self.anonymize
        self._update_mpr_bar()
        self._sync_slab_controls(vp)
        self.update_reference_lines()
        self.status_message.emit(f"{plane.name} reconstruído no quadro ativo ({plane.n} cortes). "
                                 "Espessura (slab) na barra MPR.")
        return True

    # --------------------------------------------------------------- plano do quadro
    PLANOS = ("Axial", "Coronal", "Sagital", "Oblíquo")

    def menu_de_plano(self, vp: Viewport, global_pos) -> None:
        """Menu da linha de orientação, no canto do quadro."""
        atual = vp.plano_nome()
        m = QMenu(self)
        cab = QAction("Plano do quadro", m)
        cab.setEnabled(False)
        m.addAction(cab)
        for nome in self.PLANOS:
            a = QAction(nome, m, checkable=True, checked=(nome == atual))
            a.triggered.connect(lambda _=False, n=nome, q=vp: self.reformatar(q, n))
            m.addAction(a)
        if isinstance(getattr(vp, "mpr_plane", None), ObliquePlane):
            m.addSeparator()
            g = QAction("Girar plano (arrastar)", m, checkable=True,
                        checked=(self.left_tool == "rotplane"))
            g.triggered.connect(lambda: self.set_left_tool("rotplane"))
            m.addAction(g)
        ehmapa = self._dyn_do_quadro(vp) is not None
        if getattr(vp, "mpr_plane", None) is not None:
            m.addSeparator()
            back = QAction("Voltar ao plano da aquisição" if ehmapa else "Voltar à série original", m)
            back.triggered.connect(lambda _=False, q=vp: self.reformatar(q, "Original"))
            m.addAction(back)
        m.exec(global_pos)

    def reformatar(self, vp: Viewport, nome: str) -> bool:
        """Troca o plano do quadro: axial, coronal, sagital, oblíquo — ou volta à série original."""
        anterior, self.active = self.active, vp
        try:
            dyn = self._dyn_do_quadro(vp)
            if dyn is not None:
                return self.reformatar_mapa(vp, dyn[0], dyn[1], nome)
            if nome == "Original":
                self._plane_back()
                return True
            if nome == "Oblíquo":
                return self.obliquo_do_plano_atual(vp)
            return self.reconstruct_plane(nome)
        finally:
            if anterior is not None and anterior is not vp:
                self.active = anterior

    def obliquo_do_plano_atual(self, vp: Viewport) -> bool:
        """Vira o quadro para oblíquo **sem mudar a imagem**: mesmo plano, agora girável.

        Era o pedido: "se estiver em axial, mude para oblíquo mantendo a mesma posição e imagem,
        e agora permita que eu possa girar". O oblíquo que já existia nascia de uma linha
        desenhada, e por isso saía sempre perpendicular ao que estava na tela.
        """
        uid = self._source_series(vp)
        pl = vp.plane()
        if uid is None or pl is None:
            QMessageBox.information(self, "Oblíquo", "Escolha um quadro com uma série de cortes "
                                    "(TC, RM, PET…).")
            return False
        vol = self._volume_for(vp, uid)
        if vol is None:
            return False
        _pos, row, col, _n = pl
        centro = vp.ponto_central()
        if centro is None:
            centro = vol.voxel_to_patient(vol.shape[2] / 2, vol.shape[1] / 2, vol.shape[0] / 2)
        try:
            plano = ObliquePlane.do_plano(vol, row, col, centro)
        except VolumeError as e:
            QMessageBox.information(self, "Oblíquo", str(e))
            return False
        antigo = vp.mpr_plane
        if antigo is not None:
            plano.set_slab(antigo.slab_mm, antigo.mode)
        self._mostrar_plano(vp, uid, plano, centro)
        self.status_message.emit("Oblíquo a partir do plano atual: a imagem é a mesma. Use "
                                 "“Girar plano” na barra de MPR para inclinar.")
        return True

    def girar_plano(self, vp: Viewport, graus_h: float, graus_v: float) -> bool:
        """Gira o plano oblíquo do quadro em torno dos eixos da tela."""
        plano = getattr(vp, "mpr_plane", None)
        if not isinstance(plano, ObliquePlane):
            return False
        dyn = self._dyn_do_quadro(vp)
        if dyn is not None:
            try:
                novo = plano.girar(graus_h, graus_v, vp.ponto_central())
            except VolumeError:
                return False
            self._mostrar_plano_dyn(vp, dyn[0], dyn[1], novo, vp.ponto_central())
            return True
        uid = self._source_series(vp)
        if uid is None:
            return False
        centro = vp.ponto_central()
        try:
            novo = plano.girar(graus_h, graus_v, centro)
        except VolumeError:
            return False
        novo.set_slab(plano.slab_mm, plano.mode)
        self._mostrar_plano(vp, uid, novo, centro)
        return True

    def _mostrar_plano(self, vp: Viewport, uid: str, plano, centro) -> None:
        """Põe o plano reconstruído no quadro, mantendo janela, cor e o ponto que estava à vista."""
        width, level, win_set = vp.state.width, vp.state.level, vp.state.window_set
        zoom, pan, cmap = vp.state.zoom, vp.state.pan, vp.state.cmap
        s = self._series_row(uid)
        study_uid = s.study_uid if s else self.study_uid
        vp.mpr_plane = plano
        vp.study_uid = study_uid
        vp.modality = s.modality if s else ""
        vp.key_frames = self.key_set
        idx = plano.index_for_point(centro) if centro is not None else plano.idx0
        sufixo = f"  {SLAB_MODES[plano.mode]} {plano.slab_mm:.0f} mm" if plano.slab_mm else ""
        rotulo = f"{plano.name} (reconstrução)" + sufixo
        vp.set_series(f"mpr:{uid}:{plano.axis}", plano.frames(), rotulo,
                      self.study_infos.get(study_uid, self.study_info), start_index=idx)
        if win_set:
            vp.set_window(width, level, emit=False)
        vp.state.zoom, vp.state.pan, vp.state.cmap = zoom, pan, cmap
        vp.anonymize = self.anonymize
        self._update_mpr_bar()
        self._sync_slab_controls(vp)
        self.update_reference_lines()

    def _oblique_target(self, src: Viewport) -> Viewport:
        """Quadro que vai mostrar o oblíquo: o mesmo de antes; senão, no layout 1×1 abre 1×2;
        senão o quadro seguinte ao de origem."""
        if self._maximized is not None:
            self.toggle_maximize(self._maximized)
        shown = self._shown()
        for t in src.oblique_targets:
            if t in shown and t is not src:
                return t
        if len(shown) == 1:
            self.set_layout(1, 2)
            shown = self._shown()
        i = shown.index(src) if src in shown else 0
        return shown[(i + 1) % len(shown)]

    def create_oblique(self, src: Viewport, p0, p1) -> bool:
        """MPR oblíquo: plano que contém a linha desenhada em `src` e a normal de `src`."""
        uid = self._source_series(src)
        pl = src.plane()
        if uid is None or pl is None:
            QMessageBox.information(self, "MPR oblíquo",
                                    "Desenhe a linha num quadro com uma série de cortes (TC, RM, PET…).")
            return False
        vol = self._volume_for(src, uid)
        if vol is None:
            return False
        try:
            plane = ObliquePlane(vol, p0, p1, pl[3])
        except VolumeError as e:
            QMessageBox.information(self, "MPR oblíquo", str(e))
            return False
        target = self._oblique_target(src)
        if target is src:
            QMessageBox.information(self, "MPR oblíquo", "Não há outro quadro para mostrar o oblíquo.")
            return False
        old = target.mpr_plane
        if old is not None:
            plane.set_slab(old.slab_mm, old.mode)
        width, level, win_set = src.state.width, src.state.level, src.state.window_set
        s = self._series_row(uid)
        study_uid = s.study_uid if s else self.study_uid
        target.mpr_plane = plane
        target.for_uid = src.for_uid
        target.study_uid = study_uid
        target.modality = s.modality if s else ""
        target.key_frames = self.key_set
        suffix = f"  {SLAB_MODES[plane.mode]} {plane.slab_mm:.0f} mm" if plane.slab_mm else ""
        target.set_series(f"mpr:{uid}:{plane.axis}", plane.frames(), f"MPR Oblíquo{suffix}",
                          self.study_infos.get(study_uid, self.study_info), start_index=plane.idx0)
        if win_set:
            target.set_window(width, level, emit=False)
        target.anonymize = self.anonymize
        target.state.cmap = src.state.cmap
        for v in self.viewports:
            if target in v.oblique_targets and v is not src:
                v.oblique_targets.remove(target)
        src.oblique_targets = [target]
        self._update_mpr_bar()
        self._sync_slab_controls(target)
        self.update_reference_lines()
        src.update()
        self.status_message.emit("Oblíquo criado: role no quadro para mover o plano; desenhe outra linha "
                                 "para mudar o ângulo. Espessura (MIP) na barra MPR.")
        return True

    def create_curved(self, src: Viewport, pts) -> bool:
        """MPR curvo pelo caminho marcado em `src` (pontos 3D); gira com a rolagem."""
        painel = getattr(self, "_vasos_painel", None)          # 0.100.184: caminho à mão do Angio por vaso
        if painel is not None and getattr(painel, "capturando", False):
            return painel.caminho_marcado(src, pts)
        uid = self._source_series(src)
        pl = src.plane()
        if uid is None or pl is None:
            QMessageBox.information(self, "MPR curvo", "Marque os pontos num quadro com uma série de cortes.")
            return False
        vol = self._volume_for(src, uid)
        if vol is None:
            return False
        try:
            plane = CurvedPlane(vol, pts, pl[3])
        except VolumeError as e:
            QMessageBox.information(self, "MPR curvo", str(e))
            return False
        target = self._oblique_target(src)
        if target is src:
            QMessageBox.information(self, "MPR curvo", "Não há outro quadro para mostrar o MPR curvo.")
            return False
        s = self._series_row(uid)
        study_uid = s.study_uid if s else self.study_uid
        target.mpr_plane = plane
        target.for_uid = ""
        target.study_uid = study_uid
        target.modality = s.modality if s else ""
        target.key_frames = self.key_set
        target.set_series(f"mpr:{uid}:{plane.axis}", plane.frames(), f"MPR curvo ({plane.length_mm:.0f} mm)",
                          self.study_infos.get(study_uid, self.study_info), start_index=0)
        if src.state.window_set:
            target.set_window(src.state.width, src.state.level, emit=False)
        target.state.cmap = src.state.cmap
        target.anonymize = self.anonymize
        src.oblique_targets = [target]
        self._update_mpr_bar()
        self.update_reference_lines()
        self.status_message.emit(f"MPR curvo: {plane.length_mm:.0f} mm de caminho; role no quadro para girar "
                                 "o corte em volta do caminho (0–180°).")
        return True

    def create_arch(self, src: Viewport, pts, pitch: float = 0.0, roll: float = 0.0, canais=None, extras=None) -> bool:
        """Arcada dentária (0.100.164): panorâmica e cortes transversais numerados, a partir da arcada
        traçada no corte axial de `src`. O corte 0 é a linha média; a direita do paciente é negativa.
        `pitch`/`roll` (graus) reorientam a vertical (plano oclusal) sem reamostrar o volume."""
        uid = self._source_series(src)
        pl = src.plane()
        if uid is None or pl is None:
            QMessageBox.information(self, "Arcada dentária", "Trace a arcada num corte axial da série (TC, CBCT).")
            return False
        vol = self._volume_for(src, uid)
        if vol is None:
            return False
        try:
            arco = Arcada(vol, pts, up=pl[3], pitch=pitch, roll=roll)
        except VolumeError as e:
            QMessageBox.information(self, "Arcada dentária", str(e))
            return False
        if self._maximized is not None:
            self.toggle_maximize(self._maximized)
        shown = self._shown()
        antigos = [t for t in getattr(src, "oblique_targets", []) if t in shown and t is not src
                   and isinstance(getattr(t, "mpr_plane", None), (PanoramicaArcada, CortesTransversais))]
        if len(antigos) == 2:
            alvo_pan = next(t for t in antigos if isinstance(t.mpr_plane, PanoramicaArcada))
            alvo_cts = next(t for t in antigos if isinstance(t.mpr_plane, CortesTransversais))
            idx_cts, idx_pan = alvo_cts.index, alvo_pan.index
        else:
            if len(shown) < 3:
                self.set_layout(1, 3)
                shown = self._shown()
            i = shown.index(src) if src in shown else 0
            alvo_pan, alvo_cts = shown[(i + 1) % len(shown)], shown[(i + 2) % len(shown)]
            idx_cts = idx_pan = None
        anterior = getattr(src, "_arcada", None)
        if extras is not None:
            arco.aplicar_extras(extras)
        elif canais is not None:
            arco.canais = {k: np.asarray(v, float) for k, v in canais.items()}
        elif anterior is not None and anterior.vol is vol:
            arco.herdar(anterior)                          # canais e implantes são 3D: sobrevivem à reorientação
        pan, cts = PanoramicaArcada(arco), CortesTransversais(arco)
        s = self._series_row(uid)
        study_uid = s.study_uid if s else self.study_uid
        for alvo, plano, nome, ini in ((alvo_pan, pan, f"Panorâmica ({arco.length_mm:.0f} mm)", idx_pan),
                                       (alvo_cts, cts, "Cortes transversais", idx_cts)):
            alvo.mpr_plane = plano
            alvo.for_uid = ""
            alvo.study_uid = study_uid
            alvo.modality = s.modality if s else ""
            alvo.key_frames = self.key_set
            alvo.set_series(f"mpr:{uid}:{plano.axis}", plano.frames(), nome,
                            self.study_infos.get(study_uid, self.study_info),
                            start_index=min(plano.idx0 if ini is None else ini, plano.n - 1))
            if src.state.window_set:
                alvo.set_window(src.state.width, src.state.level, emit=False)
            alvo.state.cmap = src.state.cmap
            alvo.anonymize = self.anonymize
        src.oblique_targets = [alvo_pan, alvo_cts]
        src._arcada, src._arcada_pts = arco, np.asarray(pts, float)
        src.alcas_arcada = np.asarray(pts, float).copy()          # os pontos aparecem no axial e se arrastam
        src._arcada_alvos = (alvo_pan, alvo_cts)
        src._arcada_uid = uid

        def _marca(vp=None):
            """Número do corte no quadro dos cortes e a posição dele no axial."""
            a_cts = alvo_cts.mpr_plane
            if not isinstance(a_cts, CortesTransversais) or (vp is not None and vp is not alvo_cts):
                return
            n = a_cts.numero(alvo_cts.index)
            alvo_cts.series_label = f"Corte {n:+d}" if n else "Corte 0 (linha média)"
            src.curve_paths = [a_cts.arco.path, a_cts.segmento(alvo_cts.index)]
            self._marcas_da_arcada(src)
            alvo_cts.update()
            src.update()

        if not getattr(alvo_cts, "_arcada_ligada", False):
            alvo_cts.sig.frame_changed.connect(_marca)
            alvo_cts._arcada_ligada = True
        _marca()
        self._salvar_arcada(src)
        self._update_mpr_bar()
        self.update_reference_lines()
        self.status_message.emit(
            f"Arcada: {arco.length_mm:.0f} mm. Panorâmica: role para mover a folha (vestibular/lingual). "
            "Cortes transversais: role para andar na arcada (0 = linha média; direita do paciente negativa).")
        self._aviso_hu(src, uid, vol)           # 0.100.170: CBCT não tem HU calibrado
        return True

    # ------------------------------------------------------------ canal, implante e arcada salva (0.100.165/167)
    def _arcada_de(self, vp=None):
        """(quadro de origem, Arcada) da arcada aberta; `vp` = panorâmica/cortes (ou o próprio quadro de origem)."""
        for v in self.viewports:
            if getattr(v, "_arcada", None) is None:
                continue
            if vp is None or vp is v or vp in (getattr(v, "_arcada_alvos", None) or ()):
                return v, v._arcada
        return None, None

    def _distancia_implante_canal(self, arco, imp):
        """(distância à parede do canal do mesmo lado em mm, lado) ou (None, lado) se esse lado não tem canal."""
        lado = arco.lado_do_ponto(imp.topo)
        cam = arco.canais.get(lado)
        if cam is None:
            return None, lado
        return imp.distancia_ao_caminho(cam, arco.raio_do_canal(lado)), lado

    def _marcas_da_arcada(self, src: Viewport) -> None:
        """Linha do corte atual, canais (tubos) e implantes na panorâmica; canais e implantes no corte transversal."""
        alvos = getattr(src, "_arcada_alvos", None)
        arco = getattr(src, "_arcada", None)
        if not alvos or arco is None:
            return
        from ipe.imaging.dental_canal import estado_da_distancia
        alvo_pan, alvo_cts = alvos
        pan, cts = alvo_pan.mpr_plane, alvo_cts.mpr_plane
        if not (isinstance(pan, PanoramicaArcada) and isinstance(cts, CortesTransversais)):
            return
        cor_estado = {"ok": (70, 220, 100), "alerta": (255, 170, 40), "invade": (255, 70, 70)}
        marcas_pan = []
        col = arco.indice_no_caminho(cts.numero(alvo_cts.index))
        marcas_pan.append({"tipo": "linha", "pts": [(col, 0), (col, pan.rows)], "cor": (255, 160, 40), "larg": 1})
        marcas_cts = []
        for lado, caminho in arco.canais.items():
            if not arco.canais_visiveis.get(lado, True):
                continue
            raio = arco.raio_do_canal(lado)
            q = [pan.projetar(P) for P in caminho]
            marcas_pan.append({"tipo": "tubo", "pts": [(c, r) for c, r, _d in q], "larg_img": 2 * raio / arco.step,
                               "cor": (255, 230, 60)})
            onde = cts.no_corte(alvo_cts.index, caminho)
            if onde is not None:
                marcas_cts.append({"tipo": "circulo", "c": onde, "r": raio / arco.step, "cor": (255, 230, 60),
                                   "texto": f"Canal {lado}"})
        for r in arco.riscos:
            c, l, prof = pan.projetar(r["pt"])
            marcas_pan.append({"tipo": "circulo", "c": (c, l), "r": max(r["raio"], 1.0) / arco.step,
                               "cor": (255, 120, 255), "texto": r["nome"]})
            cc, cl, cp = cts.projetar(alvo_cts.index, r["pt"])
            if abs(cp) <= max(r["raio"], 1.0) + 1.5:
                marcas_cts.append({"tipo": "circulo", "c": (cc, cl), "r": max(r["raio"], 1.0) / arco.step,
                                   "cor": (255, 120, 255), "texto": r["nome"]})
        for imp in arco.implantes:
            d, _lado = self._distancia_implante_canal(arco, imp)
            est = estado_da_distancia(d) if d is not None else "ok"
            risco = self._risco_do_implante(arco, imp)
            if risco is not None:
                est_r = estado_da_distancia(risco[1], risco[2])
                est = max((est, est_r), key=("ok", "alerta", "invade").index)
            cor = cor_estado[est]
            topo, ponta = pan.projetar(imp.topo), pan.projetar(imp.ponta)
            marcas_pan.append({"tipo": "tubo", "pts": [(topo[0], topo[1]), (ponta[0], ponta[1])],
                               "larg_img": imp.diametro / arco.step, "cor": cor, "alpha": 150})
            t, f = cts.projetar(alvo_cts.index, imp.topo), cts.projetar(alvo_cts.index, imp.ponta)
            if abs(t[2]) <= imp.diametro / 2 + 0.5 and abs(f[2]) <= imp.diametro / 2 + 0.5:
                v = np.array([f[0] - t[0], f[1] - t[1]])
                n = np.linalg.norm(v)
                if n > 1e-6:
                    u = v / n
                    nr = np.array([-u[1], u[0]]) * (imp.diametro / 2 / arco.step)
                    A, B = np.array(t[:2]), np.array(f[:2])
                    texto = (f"{imp.modelo} " if imp.modelo else "") + f"Ø{imp.diametro:g}×{imp.comprimento:g}"
                    if d is not None:
                        texto += f" · canal {d:.1f} mm" if d >= 0 else " · INVADE O CANAL"
                    if risco is not None:
                        texto += (f" · {risco[0].lower()} {risco[1]:.1f} mm" if risco[1] >= 0
                                  else f" · INVADE: {risco[0].lower()}")
                    marcas_cts.append({"tipo": "poligono", "pts": [tuple(A + nr), tuple(B + nr), tuple(B - nr), tuple(A - nr)],
                                       "cor": cor, "texto": texto, "ancora": tuple(B + nr * 1.2)})
        for num, d in (getattr(arco, "dentes", None) or {}).items():        # 0.100.174: FDI numerado
            c_ = int(np.clip(np.searchsorted(arco.s, float(d["s"])), 0, len(arco.s) - 1))
            sup = num[0] in "12"
            marcas_pan.append({"tipo": "texto", "c": (c_, pan.rows * (0.06 if sup else 0.94)), "texto": num,
                               "cor": (120, 220, 255)})
        alvo_pan.marcas_img = marcas_pan
        alvo_cts.marcas_img = marcas_cts
        alvo_pan.update()
        alvo_cts.update()

    def adicionar_canal(self, vp: Viewport, pts) -> bool:
        """Canal mandibular marcado na panorâmica: fica no lado (D/E) dos pontos e aparece nos cortes."""
        src, arco = self._arcada_de(vp)
        if src is None:
            QMessageBox.information(self, "Canal mandibular", "Trace a arcada primeiro (ferramenta Arcada).")
            return False
        pts = np.asarray(pts, float)
        if len(pts) < 2:
            return False
        lado = arco.lado_do_ponto(pts.mean(axis=0))
        from ipe.imaging.curved import smooth_path
        arco.canais[lado] = smooth_path(pts, 0.5)
        arco.canais_visiveis[lado] = True
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)
        self.status_message.emit(
            f"Canal {'direito' if lado == 'D' else 'esquerdo'} marcado ({len(pts)} pontos). "
            "Role os cortes transversais: o círculo amarelo mostra onde o canal passa.")
        return True

    def canal_automatico(self, vp: Viewport, ponto) -> bool:
        """Canal em 1 clique (0.100.167): rastreia o canal a partir do ponto clicado, nos dois sentidos."""
        src, arco = self._arcada_de(vp)
        if src is None:
            QMessageBox.information(self, "Canal mandibular", "Trace a arcada primeiro (ferramenta Arcada).")
            return False
        from ipe.imaging.dental_canal import tracar_canal
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            cam = tracar_canal(arco, ponto)
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, "Canal mandibular", str(e))
            return False
        except Exception:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            log.exception("rastrear o canal")
            QMessageBox.information(self, "Canal mandibular", "Não consegui rastrear o canal aqui. Use o canal manual.")
            return False
        QApplication.restoreOverrideCursor()
        lado = arco.lado_do_ponto(ponto)
        arco.canais[lado] = cam
        arco.canais_visiveis[lado] = True
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)
        self.status_message.emit(
            f"Canal {'direito' if lado == 'D' else 'esquerdo'} rastreado ({len(cam)} pontos, "
            f"{float(np.linalg.norm(np.diff(cam, axis=0), axis=1).sum()):.0f} mm). Confira nos cortes; "
            "se saiu do canal, clique de novo dentro dele ou use o canal manual.")
        return True

    def editar_arcada(self, vp: Viewport, pts) -> bool:
        """Pontos da arcada movidos, acrescentados ou tirados no axial: refaz a panorâmica e os cortes na hora.
        Canais, implantes, inclinação e tamanho da panorâmica ficam como estavam."""
        src, arco = self._arcada_de(vp)
        if src is None:
            return False
        pts = np.asarray(pts, float)
        if len(pts) < 3:
            return False
        ok = self.create_arch(src, pts, arco.pitch, arco.roll)
        if ok:
            self.status_message.emit(f"Arcada com {len(pts)} pontos. Arraste os pontos para corrigir; clique na linha "
                                     "para acrescentar um; duplo clique num ponto o tira.")
        return ok

    def corrigir_canal(self, vp: Viewport, fase: str, P) -> None:
        """Corrige o canal arrastando-o no corte transversal (ou na panorâmica): o trecho em volta do ponto
        acompanha o cursor, com peso que cai com a distância ao longo do canal (gaussiana de ~4 mm)."""
        src, arco = self._arcada_de(vp)
        if src is None:
            return
        est = getattr(self, "_canal_edicao", None)
        if fase == "ini":
            self._canal_edicao = None
            P = np.asarray(P, float)
            melhor = None
            for lado, cam in arco.canais.items():
                if not arco.canais_visiveis.get(lado, True):
                    continue
                d = np.linalg.norm(cam - P, axis=1)
                k = int(np.argmin(d))
                if d[k] <= arco.raio_do_canal(lado) + 6.0 and (melhor is None or d[k] < melhor[0]):
                    melhor = (float(d[k]), lado, k)
            if melhor is None:
                self.status_message.emit("Clique perto do canal (o círculo amarelo) para arrastá-lo.")
                return
            _d, lado, k = melhor
            cam = arco.canais[lado].copy()
            s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(cam, axis=0), axis=1))])
            peso = np.exp(-0.5 * ((s - s[k]) / 4.0) ** 2)
            self._canal_edicao = {"lado": lado, "orig": cam, "P0": P, "peso": peso}
            return
        if est is None:
            return
        if P is not None:
            delta = np.asarray(P, float) - est["P0"]
            arco.canais[est["lado"]] = est["orig"] + est["peso"][:, None] * delta[None, :]
            self._marcas_da_arcada(src)
        if fase == "fim":
            self._canal_edicao = None
            self._salvar_arcada(src)
            self.status_message.emit("Canal corrigido. Role os cortes para conferir; arraste de novo onde precisar.")

    def alternar_canal(self, lado: str) -> None:
        src, arco = self._arcada_de()
        if arco is None:
            return
        arco.canais_visiveis[lado] = not arco.canais_visiveis.get(lado, True)
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)

    def apagar_canal(self, lado: str) -> None:
        src, arco = self._arcada_de()
        if arco is None or lado not in arco.canais:
            return
        arco.canais.pop(lado)
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)

    def diametro_do_canal(self) -> bool:
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Canal mandibular", "Trace a arcada primeiro (ferramenta Arcada).")
            return False
        atual = 2 * arco.raio_do_canal("D" if "D" in arco.canais else "E")
        d, ok = QInputDialog.getDouble(self, "Diâmetro do canal", "Diâmetro do tubo (mm):", atual, 1.0, 8.0, 1)
        if not ok:
            return False
        for lado in ("D", "E"):
            arco.canal_raio[lado] = d / 2
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)
        return True

    # implante virtual (0.100.167)
    def colocar_implante(self, vp: Viewport, topo, fim) -> bool:
        """Implante com a plataforma em `topo`; arrastar até `fim` inclina o eixo (no plano do corte)."""
        src, arco = self._arcada_de(vp)
        if src is None:
            QMessageBox.information(self, "Implante", "Trace a arcada primeiro (ferramenta Arcada).")
            return False
        from ipe.imaging.dental_canal import Implante, estado_da_distancia
        topo = np.asarray(topo, float)
        i = arco.coluna_mais_proxima(topo)
        if fim is not None:
            eixo = np.asarray(fim, float) - topo
        else:        # clique sem arrastar: vertical, para dentro do osso (abaixo do plano oclusal = mandíbula)
            eixo = -arco.up if float((topo - arco.path[i]) @ arco.up) <= 0 else arco.up.copy()
        eixo = eixo - float(eixo @ arco.tang[i]) * arco.tang[i]          # fica no plano do corte
        if float(np.linalg.norm(eixo)) < 1e-6:
            eixo = -arco.up
        diam, comp = getattr(self, "_impl_dim", (4.0, 10.0))
        arco.implantes = [x for x in arco.implantes if float(np.linalg.norm(x.topo - topo)) > 3.0]
        imp = Implante(topo, eixo, diam, comp, getattr(self, "_impl_modelo", ""))
        arco.implantes.append(imp)
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)
        d, lado = self._distancia_implante_canal(arco, imp)
        if d is None:
            msg = f"Implante Ø{diam:g}×{comp:g} mm colocado (sem canal marcado desse lado)."
        elif estado_da_distancia(d) == "invade":
            msg = f"ATENÇÃO: o implante invade o canal {lado} ({-d:.1f} mm dentro)."
        elif estado_da_distancia(d) == "alerta":
            msg = f"Cuidado: o implante está a {d:.1f} mm do canal {lado} (margem de segurança: 2 mm)."
        else:
            msg = f"Implante Ø{diam:g}×{comp:g} mm: {d:.1f} mm do canal {lado}."
        risco = self._risco_do_implante(arco, imp)
        if risco is not None:
            er = estado_da_distancia(risco[1], risco[2])
            if er == "invade":
                msg += f" ATENÇÃO: invade {risco[0].lower()} ({-risco[1]:.1f} mm dentro)."
            elif er == "alerta":
                msg += f" Cuidado: {risco[1]:.1f} mm de {risco[0].lower()} (margem {risco[2]:g} mm)."
            else:
                msg += f" {risco[0]}: {risco[1]:.1f} mm."
        self.status_message.emit(msg)
        return True

    def dimensoes_do_implante(self) -> bool:
        """Diâmetro e comprimento do implante (vale para os próximos e para o último colocado)."""
        diam, comp = getattr(self, "_impl_dim", (4.0, 10.0))
        d, ok = QInputDialog.getDouble(self, "Implante", "Diâmetro (mm):", diam, 2.0, 8.0, 1)
        if not ok:
            return False
        c, ok = QInputDialog.getDouble(self, "Implante", "Comprimento (mm):", comp, 4.0, 22.0, 1)
        if not ok:
            return False
        self._impl_dim = (d, c)
        src, arco = self._arcada_de()
        if arco is not None and arco.implantes:
            arco.implantes[-1].diametro, arco.implantes[-1].comprimento = d, c
            self._marcas_da_arcada(src)
            self._salvar_arcada(src)
        return True

    def girar_implante(self, graus: float) -> bool:
        """Inclina o último implante em torno da plataforma, no plano do corte."""
        src, arco = self._arcada_de()
        if arco is None or not arco.implantes:
            return False
        imp = arco.implantes[-1]
        i = arco.coluna_mais_proxima(imp.topo)
        tg = arco.tang[i]
        a = np.radians(graus)
        e = imp.eixo
        r = e * np.cos(a) + np.cross(tg, e) * np.sin(a) + tg * float(tg @ e) * (1 - np.cos(a))
        imp.eixo = r / np.linalg.norm(r)
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)
        return True

    def remover_implantes(self, todos: bool = False) -> None:
        src, arco = self._arcada_de()
        if arco is None or not arco.implantes:
            return
        if todos:
            arco.implantes = []
        else:
            arco.implantes.pop()
        self._marcas_da_arcada(src)
        self._salvar_arcada(src)

    # presets, arcada automática, ir ao dente, tamanho da panorâmica
    def preset_de_janela_odonto(self, nome: str) -> None:
        from ipe.imaging.dental_canal import PRESETS_JANELA
        w, lv = PRESETS_JANELA[nome]
        src, arco = self._arcada_de()
        alvos = list(src._arcada_alvos) + [src] if src is not None else [self.active] if self.active else []
        for v in alvos:
            v.set_window(w, lv, emit=False)
            v.update()
        self.status_message.emit(f"Janela: {nome}.")

    def arcada_automatica(self) -> bool:
        """Acha a arcada no corte axial ativo (que passe pelos dentes) e abre a panorâmica e os cortes."""
        src = self.active or (self.viewports[0] if self.viewports else None)
        origem, _ = self._arcada_de(src)
        if origem is not None:
            src = origem
        if src is None or src._img is None or src.plane() is None:
            QMessageBox.information(self, "Arcada dentária", "Selecione um corte axial da série (CBCT, TC) que passe pelos dentes.")
            return False
        from ipe.imaging.dental_canal import detectar_arcada
        rs, cs = src._spacing()
        pts_pix = detectar_arcada(src._img.pixels, float((rs + cs) / 2))
        if not pts_pix:
            QMessageBox.information(self, "Arcada dentária", "Não achei a arcada neste corte. Role até a altura dos dentes "
                                    "(ou do osso alveolar) ou trace a arcada com a ferramenta Arcada.")
            return False
        pts = np.array([src.pixel_to_patient(u, v) for u, v in pts_pix])
        ok = self.create_arch(src, pts)
        if ok:
            self.set_left_tool("arcada_editar")
            self.status_message.emit("Arcada detectada sozinha. Arraste os pontos laranja no axial para corrigir (clique na linha "
                                     "para acrescentar um; duplo clique num ponto o tira).")
        return ok

    def ir_ao_dente(self, numero: str | None = None) -> bool:
        """Leva os cortes transversais ao dente (número FDI) e a linha laranja da panorâmica junto."""
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Dente", "Trace a arcada primeiro (ferramenta Arcada).")
            return False
        if numero is None:
            numero, ok = QInputDialog.getText(self, "Ir ao dente", "Número FDI (ex.: 36, 11, 48):")
            if not ok:
                return False
        from ipe.imaging.fdi import lado_e_arcada, posicao_do_dente
        pos = posicao_do_dente(numero.strip())
        if pos is None:
            QMessageBox.information(self, "Dente", "Número FDI inválido (11–48 ou 51–85).")
            return False
        dist, direita, _sup = pos
        k = -dist if direita else dist
        alvo_cts = src._arcada_alvos[1]
        cts = alvo_cts.mpr_plane
        achado = (getattr(arco, "dentes", None) or {}).get(numero.strip())     # 0.100.174: numerado pela arcada
        if achado is not None:
            k = (float(achado["s"]) - arco.s_med) / arco.CS_STEP
        alvo_cts.go_to(int(np.clip(round(cts.idx0 + k), 0, cts.n - 1)))
        self.status_message.emit(f"Dente {numero.strip()} ({lado_e_arcada(numero.strip())}): corte {cts.numero(alvo_cts.index):+d}.")
        return True

    def tamanho_da_panoramica(self) -> bool:
        src, arco = self._arcada_de()
        if arco is None:
            QMessageBox.information(self, "Panorâmica", "Trace a arcada primeiro (ferramenta Arcada).")
            return False
        alt, ok = QInputDialog.getInt(self, "Panorâmica", "Altura da panorâmica (mm):", int(arco.pan_altura_mm), 30, 140, 5)
        if not ok:
            return False
        alc, ok = QInputDialog.getInt(self, "Panorâmica", "Alcance da folha para vestibular/lingual (±mm):",
                                      int(arco.pan_alcance_mm), 5, 40, 1)
        if not ok:
            return False
        arco.pan_altura_mm, arco.pan_alcance_mm = float(alt), int(alc)
        return self.create_arch(src, src._arcada_pts, arco.pitch, arco.roll)

    def _chave_arcada(self, src: Viewport) -> str:
        return f"arcada.{getattr(src, '_arcada_uid', '')}"

    def _salvar_arcada(self, src: Viewport) -> None:
        """Grava a arcada (pontos, inclinação, canais, implantes) para reabrir depois."""
        arco = getattr(src, "_arcada", None)
        if arco is None or not getattr(src, "_arcada_uid", ""):
            return
        dados = {"pts": np.asarray(src._arcada_pts, float).round(3).tolist(), "pitch": arco.pitch, "roll": arco.roll,
                 **arco.extras_dict()}
        try:
            self.repo.set_app_setting(self._chave_arcada(src), dados)
        except Exception:  # noqa: BLE001
            log.exception("gravar a arcada")

    def abrir_arcada_salva(self) -> bool:
        """Reabre a arcada gravada para a série do quadro ativo (panorâmica, cortes, canais e implantes)."""
        src = self.active or (self.viewports[0] if self.viewports else None)
        # se o quadro ativo é a panorâmica ou os cortes da arcada, volta ao quadro de origem
        origem, _ = self._arcada_de(src)
        if origem is not None:
            src = origem
        uid = self._source_series(src) if src is not None else None
        if uid is None or src.plane() is None:
            QMessageBox.information(self, "Arcada dentária", "Selecione um quadro com a série de cortes (CBCT, TC).")
            return False
        dados = self.repo.get_app_setting(f"arcada.{uid}", None)
        if not isinstance(dados, dict) or not dados.get("pts"):
            QMessageBox.information(self, "Arcada dentária", "Não há arcada salva para esta série.")
            return False
        src._arcada_uid = uid
        return self.create_arch(src, np.asarray(dados["pts"], float), float(dados.get("pitch", 0.0)),
                                float(dados.get("roll", 0.0)), extras=dados)

    def orientar_arcada(self) -> bool:
        """Janela para inclinar a vertical da arcada (plano oclusal) e ver a panorâmica e os cortes mudarem."""
        src = next((v for v in self.viewports if getattr(v, "_arcada", None) is not None), None)
        if src is None:
            QMessageBox.information(self, "Arcada dentária", "Trace a arcada primeiro (ferramenta Arcada).")
            return False
        from ipe.ui.arcada_orientacao import ArcadaOrientacaoDialog
        dlg = ArcadaOrientacaoDialog(src._arcada.pitch, src._arcada.roll, self)
        dlg.mudou.connect(lambda p, r: self.create_arch(src, src._arcada_pts, p, r))
        dlg.show()
        self._dlg_arcada = dlg
        return True

    def compare_phases(self, fase_a: int = 0, fase_b: int | None = None) -> bool:
        """Mesma série em dois quadros, em duas fases do ciclo, rolando os cortes juntos."""
        vp = self.active or (self.viewports[0] if self.viewports else None)
        if vp is None or not vp.is_4d():
            QMessageBox.information(self, "Cardíaco 4D",
                                    "Abra uma série com fases (cine, cardíaca 4D) antes.")
            return False
        uid, info = vp.series_uid, vp.cardiac
        fase_b = info.n_phases // 2 if fase_b is None else fase_b
        self.set_layout(1, 2)
        for alvo, fase in zip(self.viewports[:2], (fase_a, fase_b)):
            self.load_series_into(alvo, uid)
            alvo.set_cardiac_phase(fase, wrap=False)
        self.hub.sync_scroll = True
        self.status_message.emit(
            f"Comparando a fase {fase_a + 1} com a fase {fase_b + 1} — a rolagem anda nos dois.")
        if self.viewports:
            self._activate(self.viewports[0])
        return True

    def open_surface(self):
        """Superfície por faixa de densidade (osso, pele, metal) e arquivo STL."""
        src = self.active
        uid = self._source_series(src)
        if uid is None:
            QMessageBox.information(self, "Superfície",
                                    "Selecione um quadro com uma série de cortes (TC, RM…).")
            return None
        vol = self._volume_for(src, uid)
        if vol is None:
            return None
        s = self._series_row(uid)
        from ipe.ui.surface_dialog import SurfaceDialog
        dlg = SurfaceDialog(vol, None, (0, 0, 0),
                            f"Se {s.series_number} {s.description}" if s else "Superfície", self)
        dlg.exec()
        return dlg

    def open_3d(self, mode: str = "vr"):
        """Põe o volume da série do quadro ativo em 3D, no próprio quadro."""
        src = self.active
        uid = self._source_series(src)
        if uid is None:
            QMessageBox.information(self, "3D", "Selecione um quadro com uma série de cortes (TC, RM, PET…).")
            return None
        return self.abrir_3d_no_quadro(src, uid, mode, perguntar=True)

    def abrir_3d_no_quadro(self, src: Viewport, uid: str, mode: str = "vr", perguntar: bool = False,
                           frames: list | None = None, chave: str | None = None):
        """3D da série `uid` no quadro `src` — o mesmo do botão 3D, com todas as ferramentas da barra.
        Sem `perguntar` (o protocolo de exibição, 0.91) não abre janela nenhuma; `frames`/`chave`:
        de uma fase da dinâmica."""
        from ipe.imaging.render3d import Renderer3D
        from ipe.ui.viewer.render3d_view import View3D
        vol = self._volume_for(src, uid, perguntar=perguntar, frames=frames, chave=chave)
        if vol is None:
            return None
        if perguntar:
            dlg = QProgressDialog("Preparando o volume 3D…", "Cancelar", 0, 100, self)
            dlg.setWindowTitle("3D")
            dlg.setWindowModality(Qt.WindowModal)
            dlg.setMinimumDuration(300)

            def progress(done: int, total: int) -> bool:
                dlg.setValue(int(done * 100 / max(total, 1)))
                QApplication.processEvents()
                return not dlg.wasCanceled()
        else:
            dlg = None

            def progress(done: int, total: int) -> bool:
                return True
        try:
            r = Renderer3D(vol, max_dim=int(self.settings.get("viewer.render3d_size", 256)), progress=progress)
        except InterruptedError:
            if dlg is not None:
                dlg.close()
            return None
        if dlg is not None:
            dlg.close()
        s = self._series_row(uid)
        window = (src.state.width, src.state.level) if src.state.window_set else vol.window
        title = f"Se {s.series_number} {s.description}" if s else ""
        v = View3D(self, r, title, s.modality if s else "", mode, window, src_uid=uid,
                   study_uid=s.study_uid if s else self.study_uid, source_path=vol.source_path)
        src.mpr_plane = None
        v.attach(src, self.study_infos.get(s.study_uid, self.study_info) if s else self.study_info)
        self._activate(src)
        self.update_render3d_bar()
        self._update_mpr_bar()
        self.status_message.emit(
            "3D no quadro: esquerdo gira, roda aproxima, clique leva os cortes ao ponto.")
        return v

    # ------------------------------------------------------------ reconstrução da etapa como 3D (0.93)
    def registrar_recon(self, vp: Viewport, uid: str, frames: list | None, chave: str | None) -> None:
        """O protocolo montou uma reconstrução neste quadro: guarda de onde ela veio, para a barra do
        3D poder transformá-la num volume 3D."""
        if not hasattr(self, "_recon_etapa"):
            self._recon_etapa = {}
        self._recon_etapa[id(vp)] = {"series_uid": vp.series_uid, "uid": uid, "frames": frames, "chave": chave}

    def recon_da_etapa(self, vp: Viewport | None) -> dict | None:
        """{modo, cmap, texto, …} se o quadro mostra uma reconstrução que o protocolo montou."""
        reg = getattr(self, "_recon_etapa", {}).get(id(vp)) if vp is not None else None
        pl = getattr(vp, "mpr_plane", None)
        if reg is None or pl is None or not isinstance(pl, MPRPlane) or reg["series_uid"] != vp.series_uid:
            return None
        mm = float(pl.slab_mm or 0)
        modo = pl.mode if mm > 0 else "mip"
        texto = (f"Corte {pl.name}, {SLAB_MODES[pl.mode]} {mm:.0f} mm — mexa na barra e o quadro vira 3D"
                 if mm > 0 else f"Corte {pl.name} — mexa na barra e o quadro vira 3D")
        return dict(reg, modo=modo, cmap=vp.state.cmap, texto=texto)

    def recon_para_3d(self, vp: Viewport):
        """Transforma a reconstrução da etapa num 3D, como o botão 3D: mesmo volume (a fase da
        dinâmica, se for o caso), a espessura vira a caixa do corte e a câmera olha do mesmo lado
        de onde o corte era visto."""
        from ipe.ui.viewer.render3d_view import VISTAS
        rec = self.recon_da_etapa(vp)
        if rec is None:
            return None
        pl = vp.mpr_plane
        mm = float(pl.slab_mm or 0)
        centro = np.asarray(pl.position(vp.index), float)
        tela = vp.display_orientation()
        cmap, rotulo, janela_feita = vp.state.cmap, vp.series_label, vp.state.window_set
        v = self.abrir_3d_no_quadro(vp, rec["uid"], rec["modo"], frames=rec["frames"], chave=rec["chave"])
        if v is None:
            self.status_message.emit("Não deu para montar o 3D desta reconstrução: memória ou volume.")
            return None
        n = np.asarray(pl.normal, float)
        eixo = int(np.argmax(np.abs(n)))
        if mm > 0:
            # a caixa do corte no eixo da espessura: do começo ao fim da fatia
            un = np.zeros(3)
            un[eixo] = 1.0
            menor, maior = centro - un * mm / 2, centro + un * mm / 2
            lado_min, lado_max = {0: ("left", "right"), 1: ("posterior", "anterior"), 2: ("head", "feet")}[eixo]
            v.r.cut_at(menor, lado_min)
            v.r.cut_at(maior, lado_max)
        if tela is not None:
            from ipe.imaging.render3d import rotation
            t = np.asarray(tela, float)

            def nota(az, el):
                u, w, _d = rotation(az, el)
                return float(np.dot(u, t[:3]) + np.dot(w, t[3:]))
            _n, az, el = max(VISTAS, key=lambda x: nota(x[1], x[2]))
            v.az, v.el = az, el
        if cmap and v.mode not in ("vr", "surf"):
            vp.set_colormap(cmap)
        if v.mode == "mip" and not janela_feita:
            from ipe.ui.viewer.etapas import _janela_do_mip
            _janela_do_mip(v)
        v.title = rotulo
        vp.series_label = rotulo.replace("MPR ", "3D ")
        v.refresh(fast=False)
        return v

    def close_3d(self, vp: Viewport | None = None) -> None:
        """Desfaz o 3D do quadro e volta a mostrar a série de cortes."""
        vp = vp or self.active
        v = getattr(vp, "render3d", None)
        if vp is None or v is None:
            return
        uid = v.src_uid
        v.cine(False)
        vp.render3d = None
        if uid:
            self.load_series_into(vp, uid)
        else:
            vp.clear()
        self.update_render3d_bar()

    def update_render3d_bar(self) -> None:
        if getattr(self, "render3d_bar", None) is not None:
            self.render3d_bar.sync()

    def cursor_from_3d(self, origem: Viewport, ponto: np.ndarray) -> None:
        """Clique no 3D: leva o cursor e os cortes dos outros quadros até o ponto."""
        for w in self._shown():
            if w is origem or not w.frames:
                continue
            if getattr(w, "render3d", None) is not None:
                w.cursor_point = ponto
                w.update()
                continue
            w.cursor_point = ponto
            w.go_to_point(ponto)
            w.update()
        self.update_reference_lines()

    def _plane_back(self) -> None:
        vp = self.active
        uid = self._source_series(vp)
        if vp is None or vp.mpr_plane is None or uid is None:
            return
        self.load_series_into(vp, uid)
        self._update_mpr_bar()

    def _update_mpr_bar(self) -> None:
        if not hasattr(self, "mpr_bar"):
            return
        self.mpr_bar.setVisible(self.mpr_active or any(
            v.mpr_plane is not None and getattr(v.mpr_plane, "supports_slab", True) for v in self._shown()))

    def _enter_mpr(self) -> bool:
        src = self.active
        uid = self._source_series(src)
        if uid is None:
            QMessageBox.information(self, "MPR", "Selecione um quadro com uma série (TC, RM, PET…).")
            return False
        vol = self._volume_for(src, uid)
        if vol is None:
            return False
        planes = [MPRPlane(vol, ax) for ax in (0, 1, 2)]
        order = {"Axial": 0, "Coronal": 1, "Sagital": 2}
        if len({p.name for p in planes}) == 3:
            planes.sort(key=lambda p: order[p.name])
        # guarda o estado para voltar
        self._mpr_saved = (self._layout, [(v.series_uid, v.index) for v in self.viewports])
        width, level, cmap = src.state.width, src.state.level, src.state.cmap
        s = self._series_row(uid)
        study_uid = s.study_uid if s else self.study_uid
        for_uid = src.for_uid
        center = vol.voxel_to_patient(vol.shape[2] / 2, vol.shape[1] / 2, vol.shape[0] / 2)
        center = src.pixel_to_patient(*[x / 2 for x in src._img.pixels.shape[:2][::-1]]) \
            if src._img is not None else center
        # só desfaz os grupos: desligar a sincronização aqui gravaria a automática da modalidade desligada
        self.hub.unlink(self.viewports)
        self.set_layout(1, 3)
        for vp, plane in zip(self.viewports[:3], planes):
            vp.mpr_plane = plane
            vp.for_uid = for_uid
            vp.study_uid = study_uid
            vp.modality = s.modality if s else ""
            vp.key_frames = self.key_set
            vp.set_series(f"mpr:{uid}:{plane.axis}", plane.frames(), f"MPR {plane.name}",
                          self.study_infos.get(study_uid, self.study_info),
                          start_index=plane.index_for_point(center))
            vp.set_window(width, level, emit=False)
            vp.state.cmap = cmap
            vp.cursor_point = center
            vp.anonymize = self.anonymize
        self.mpr_active = True
        # Os três planos do MPR andam juntos sozinhos (sync._sempre_juntos): ligar aqui a automática
        # gravava a escolha para a modalidade inteira — abrir um MPR religava a RM toda (0.99.9).
        self.refs_action.setChecked(True)
        self.set_left_tool("cross")
        self.mpr_bar.setVisible(True)
        self._activate(self.viewports[0])
        self._sync_slab_controls(self.viewports[0])
        self.mpr_info.setText(f"   volume {vol.shape[2]}×{vol.shape[1]}×{vol.shape[0]}, "
                              f"{vol.nbytes_mb:.0f} MB" + ("   ⚠ " + " ".join(vol.warnings) if vol.warnings else ""))
        self.update_reference_lines()
        return True

    def _exit_mpr(self) -> None:
        self.mpr_active = False
        saved = self._mpr_saved
        self._mpr_saved = None
        for v in self.viewports:
            v.mpr_plane = None
            v.cursor_point = None
        if saved:
            layout, contents = saved
            for vp, (uid, idx) in zip(self.viewports, contents):
                if uid and not uid.startswith("mpr:"):
                    self.load_series_into(vp, uid)
                    vp.set_index_silently(idx)
                else:
                    vp.clear()
            self.set_layout(*layout)
        self.set_left_tool("wl")
        self._update_mpr_bar()
        self.update_reference_lines()

    def _sync_slab_controls(self, vp: Viewport) -> None:
        pl = vp.mpr_plane
        if pl is None:
            return
        for combo, value in ((self.slab_combo, pl.slab_mm), (self.mode_combo, pl.mode)):
            combo.blockSignals(True)
            i = combo.findData(value)
            if i < 0 and combo is self.slab_combo and value:
                # espessura fora da lista (a da etapa: 62 mm, 165 mm): entra na lista, para a barra
                # dizer o que está na tela em vez de "fino"
                combo.addItem(f"{float(value):.0f} mm", value)
                i = combo.count() - 1
            if i >= 0:
                combo.setCurrentIndex(i)
            combo.blockSignals(False)

    def _apply_slab(self) -> None:
        mm = float(self.slab_combo.currentData())
        mode = self.mode_combo.currentData()
        targets = [v for v in self._shown() if v.mpr_plane is not None] if self.slab_all.isChecked() \
            else [self.active] if self.active is not None and self.active.mpr_plane is not None else []
        targets = [v for v in targets if getattr(v.mpr_plane, "supports_slab", True)]
        for v in targets:
            v.mpr_plane.set_slab(mm, mode)
            suffix = f"  {SLAB_MODES[mode]} {mm:.0f} mm" if mm else ""
            v.series_label = f"MPR {v.mpr_plane.name}{suffix}"
            v._qimage_key = None
            v._load_current()
            v.update()
