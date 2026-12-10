"""Fusão e leitura PET no visualizador (mixin do ViewerTab, separado do `viewer_tab.py` na 0.100.41).

Aqui ficam: a fusão de duas séries, o layout de leitura PET (fusão, PET e MIP girando) e a fusão por arrastar uma série
sobre outra.

Os métodos continuam sendo do ViewerTab (mesmos nomes): o resto do programa e os testes não mudam.
"""

from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication, QMessageBox, QProgressDialog,
)

from ipe.imaging.series import build_frames
from ipe.imaging.volume import VolumeError, build_volume
from ipe.ui.viewer.viewport import Viewport
# LAYOUTS e as tabelas de ferramentas moram na barra (0.100.39); outros módulos ainda os importam daqui
from ipe.ui.viewer.barra import BarraMixin, LAYOUTS, MEASURE_TOOLS, SLAB_CHOICES, TOOL_ICONS, TOOL_SHORT  # noqa: F401

log = logging.getLogger("ipe.ui.viewer.viewer_tab")      # o mesmo registro de antes da separação


class FusaoMixin:
    """FusaoMixin: métodos do ViewerTab separados (mesmos nomes)."""

    # ================================================================ fusão
    def _fill_fusion_menu(self) -> None:
        m = self.fusion_menu
        m.clear()
        vp = self.active
        src = self._source_series(vp) if vp is not None else None
        head = QAction("Sobrepor ao quadro ativo:", m)
        head.setEnabled(False)
        m.addAction(head)
        rows = [s for s in self.series if s.series_uid != src and s.num_images >= 3]
        rows.sort(key=lambda s: (s.modality not in ("PT", "NM"), s.study_uid != self.study_uid, s.series_number))
        for s in rows:
            a = QAction(f"{s.modality}  Se {s.series_number}  {s.description}  ({s.num_images} im)", m)
            a.triggered.connect(lambda _=False, u=s.series_uid: self.set_fusion(self.active, u))
            m.addAction(a)
        m.addSeparator()
        if any((x.modality or "").upper() == "PT" for x in self.series):     # 0.99.88
            a = QAction("Leitura PET: fusão, PET e MIP girando (clique no MIP leva aos cortes)", m)
            a.triggered.connect(self.leitura_pet)
            m.addAction(a)
            a = QAction("Escolher várias fusões (TCs × PETs)…", m)
            a.triggered.connect(self.escolher_fusoes)
            m.addAction(a)
            a = self._act("pet.maximo", "Ir ao SUV máximo perto do cursor (3 cm)", self.ir_ao_maximo)
            m.addAction(a)
            m.addAction(self.tool_actions["suvesfera"])
            a = self._act("suv.esfera_raio", "Esfera de SUV: escolher o raio…", self.escolher_raio_esfera)
            m.addAction(a)
            m.addSeparator()
        for text, fn, ok in (("Salvar a fusão do quadro ativo como série (para os casos)…", self.salvar_fusao_serie,
                              vp is not None and vp.fusion is not None),
                             ("Salvar o giro 3D do quadro ativo como série (para os casos)…", self.salvar_giro_serie,
                              vp is not None and getattr(vp, "render3d", None) is not None),
                             ("Gravar vídeo do giro 3D (MP4)…", self.gravar_video,
                              vp is not None and getattr(vp, "render3d", None) is not None),
                             ("Aplicar a fusão do quadro ativo a todos os quadros", self.fusion_to_all,
                              vp is not None and vp.fusion is not None),
                             ("Remover a fusão do quadro ativo", lambda: self.remove_fusion(self.active),
                              vp is not None and vp.fusion is not None)):
            a = QAction(text, m)
            a.setEnabled(ok)
            a.triggered.connect(fn)
            m.addAction(a)

    # ------------------------------------------------------------ escolha da fusão no quadro (0.100.156)
    def acoes_de_fusao_no_menu(self, menu, vp: Viewport) -> None:
        """No menu de séries do canto do quadro: "Fundir com…" — a série que se sobrepõe a este quadro, escolhida do
        mesmo jeito que se troca a série (PET e medicina nuclear primeiro), e "Escolher várias fusões…"."""
        if vp is None or not vp.frames or getattr(vp, "render3d", None) is not None or vp.plane() is None:
            return
        src = self._source_series(vp)
        atual = getattr(vp.fusion, "series_uid", "") if vp.fusion is not None else ""
        sub = menu.addMenu("Fundir com…")
        linhas = [s for s in self.series if s.series_uid != src and (s.num_images or 0) >= 3]
        linhas.sort(key=lambda s: (s.modality not in ("PT", "NM"), s.study_uid != self.study_uid, s.series_number))
        a = QAction("Sem fusão", sub, checkable=True, checked=vp.fusion is None)
        a.triggered.connect(lambda _=False: self.remove_fusion(vp))
        sub.addAction(a)
        sub.addSeparator()
        for s in linhas:
            a = QAction(f"{s.modality:<3} Se {s.series_number}  {s.description}  ({s.num_images} im)", sub,
                        checkable=True, checked=(s.series_uid == atual))
            a.triggered.connect(lambda _=False, u=s.series_uid: self.fundir_e_lembrar(vp, u))
            sub.addAction(a)
        if not linhas:
            a = QAction("Este exame não tem outra série para fundir", sub)
            a.setEnabled(False)
            sub.addAction(a)
        a = menu.addAction("Escolher várias fusões (TCs × PETs)…", self.escolher_fusoes)
        a.setEnabled(any((x.modality or "").upper() in ("PT", "NM") for x in self.series))
        menu.addSeparator()

    def fundir_e_lembrar(self, vp: Viewport, uid: str, manter: bool = False):
        """Sobrepõe `uid` ao quadro e guarda o PAR (série de base ↔ série sobreposta): as etapas do protocolo passam a
        usar este par nos quadros daquela série (0.100.156 — a fusão deixou de ser automática)."""
        base = self._source_series(vp)
        fu = self.set_fusion(vp, uid)
        if fu is not None and base:
            pares = self.__dict__.setdefault("_pares_fusao", {})
            if manter:
                pares.setdefault(base, uid)           # a mesma base em vários pares: vale o primeiro
            else:
                pares[base] = uid
            self._pares_ordem = list(pares.items())
        return fu

    def perguntar_pares_fusao(self) -> bool:
        """0.100.157: ao abrir o PET/CT pelo protocolo: o usuário escolhe os pares (TC ↔ PET); o Ipê só funde com o que
        foi escolhido — nunca escolhe a série sozinho. Devolve True se escolheu."""
        from ipe.ui.viewer.fusao_escolha import FusoesDialog
        self._pares_perguntados = True
        dlg = FusoesDialog(self, [s for s in self.series if (s.num_images or 0) >= 3 and s.study_uid == self.study_uid],
                           titulo="Fusão do PET/CT: escolha as séries")
        if not dlg.exec():
            return False
        ordem = dlg.pares()
        if not ordem:
            return False
        self._pares_ordem = ordem
        self._pares_fusao = {}
        for base, pet in ordem:
            self._pares_fusao.setdefault(base, pet)
        return True

    def escolher_fusoes(self) -> None:
        """Janela em que se marcam as TCs/RMs e os PETs a fundir; monta um quadro para cada combinação."""
        from ipe.ui.viewer.fusao_escolha import FusoesDialog
        dlg = FusoesDialog(self, [s for s in self.series if (s.num_images or 0) >= 3 and s.study_uid == self.study_uid])
        if not dlg.exec():
            return
        pares = dlg.pares()
        if not pares:
            return
        self.montar_fusoes(pares)

    def montar_fusoes(self, pares: list[tuple[str, str]]) -> None:
        """Um quadro para cada par (série de base, série a sobrepor), todos andando juntos."""
        n = len(pares)
        lin, col = (1, n) if n <= 2 else (2, 2) if n <= 4 else (2, 3) if n <= 6 else (3, 3)
        pares = pares[:lin * col]
        try:
            self.hub.unlink(list(self.viewports))
        except Exception:  # noqa: BLE001
            pass
        self.set_layout(lin, col)
        self._pares_fusao = {}
        usados = []
        for vp, (base, sobre) in zip(self.viewports, pares):
            vp.fusion = None
            vp._fusion_cache = None
            self.load_series_into(vp, base)
            fu = self.fundir_e_lembrar(vp, sobre, manter=True)
            if fu is not None and (fu.unit or "").upper().startswith("SUV"):
                fu.cmap, fu.alpha = "hot", 0.55
                try:
                    fu.set_janela(0.0, 8.0)
                except Exception:  # noqa: BLE001
                    pass
                fu.changed()
            usados.append(vp)
        self._pares_ordem = list(pares)
        for vp in self.viewports[len(pares):]:
            vp.clear()
        try:
            self.hub.link_all(usados, mesmo_espaco=True)
        except Exception:  # noqa: BLE001
            log.debug("sincronia das fusões", exc_info=True)
        if usados:
            self._activate(usados[0])
        self.update_reference_lines()
        self._sync_fusion_bar()
        self.status_message.emit(f"{len(usados)} fusão(ões) montada(s). Troque a série fundida no menu do canto do "
                                 "quadro (Fundir com…).")

    # ------------------------------------------------------------ séries prontas (0.100.148)
    def _gravar_serie_pronta(self, itens: list, descricao: str, numero: int, parametros: str) -> bool:
        from ipe.imaging.derived import save_secondary_capture_stack
        storage = getattr(self, "storage_root", None)
        if storage is None or not itens:
            return False
        save_secondary_capture_stack(itens, self.repo.db, storage, descricao, series_number=numero,
                                     parametros=parametros)
        from ipe.central.client_repo import upload_if_client
        upload_if_client(self.repo, self.study_uid)
        from ipe.ui.viewer.viewer_tab import _image_series
        self.series = _image_series(self.repo.series_for_study(self.study_uid) + [
            s for u in self.study_order[1:] for s in self.repo.series_for_study(u)])
        self._fill_strip()
        return True

    def salvar_fusao_serie(self) -> None:
        """A fusão do quadro ativo (base + sobreposição, com a janela da base) vira uma série de imagens RGB."""
        vp = self.active
        fu = getattr(vp, "fusion", None) if vp is not None else None
        if fu is None:
            return
        uid = self._source_series(vp)
        insts = self.repo.instances_for_series(uid) if uid else []
        if not insts:
            return
        dlg = QProgressDialog("Compondo a fusão corte a corte…", "Cancelar", 0, len(insts), self)
        dlg.setWindowTitle("Salvar fusão como série")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(200)
        from ipe.imaging.fusao_serie import compor_serie

        def prog(k: int, n: int) -> bool:
            dlg.setValue(k)
            QApplication.processEvents()
            return not dlg.wasCanceled()
        janela = (vp.state.level, vp.state.width) if vp.state.window_set else None
        try:
            itens = compor_serie(fu, insts, janela, prog)
        except InterruptedError:
            dlg.close()
            self.status_message.emit("Gravação cancelada: nada foi salvo.")
            return
        dlg.close()
        info = self.repo.series_info(uid) or {}
        desc = f"Fusão {fu.label or ''} · {(info.get('description') or '')}".strip(" ·")[:60]
        if self._gravar_serie_pronta(itens, desc, 992, f"fusão de {fu.label} sobre {info.get('description', '')}"):
            self.status_message.emit(f"Fusão salva como série ({len(itens)} imagens) — já aparece na tira e "
                                     "entra nos casos sem precisar fundir no navegador.")

    def salvar_giro_serie(self, n: int = 36) -> None:
        """Uma volta do 3D do quadro ativo (36 imagens, de 10 em 10 graus) vira uma série — roda como cine no caso."""
        vp = self.active
        v3 = getattr(vp, "render3d", None) if vp is not None else None
        if v3 is None:
            return
        dlg = QProgressDialog("Desenhando o giro do 3D…", "Cancelar", 0, n, self)
        dlg.setWindowTitle("Salvar giro 3D como série")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(200)

        def prog(k: int, total: int) -> bool:
            dlg.setValue(k)
            QApplication.processEvents()
            return not dlg.wasCanceled()
        try:
            quadros = v3.quadros_giro(n, prog)
        except InterruptedError:
            dlg.close()
            self.status_message.emit("Gravação cancelada: nada foi salvo.")
            return
        dlg.close()
        uid = v3.src_uid
        insts = self.repo.instances_for_series(uid) if uid else []
        if not insts:
            return
        ref = insts[len(insts) // 2]["path"]
        info = self.repo.series_info(uid) or {}
        from ipe.ui.viewer.render3d_view import MODES
        desc = f"Giro 3D {dict(MODES).get(v3.mode, v3.mode)} · {(info.get('description') or '')}".strip(" ·")[:60]
        if self._gravar_serie_pronta([(q, ref) for q in quadros], desc, 993, "giro 3D de 360° em 36 imagens"):
            self.status_message.emit("Giro 3D salvo como série — já aparece na tira e entra nos casos.")

    # ------------------------------------------------------------ leitura PET (0.99.88)
    def series_da_leitura_pet(self) -> tuple[str | None, str | None]:
        """(TC, PET corrigido) do exame: a TC de mais cortes (sem topograma) e o PET AC (não o NAC)."""
        pts = [x for x in self.series if (x.modality or "").upper() == "PT" and x.study_uid == self.study_uid
               and (x.num_images or 0) >= 10]
        cts = [x for x in self.series if (x.modality or "").upper() == "CT" and x.study_uid == self.study_uid
               and (x.num_images or 0) >= 10]

        def nac(x):
            d = (x.description or "").upper()
            return "NAC" in d.split() or "NAC" in d.replace("-", " ").split() or "NON AC" in d or "UNCORR" in d
        pts.sort(key=lambda x: (nac(x), -(x.num_images or 0)))
        cts.sort(key=lambda x: -(x.num_images or 0))
        return (cts[0].series_uid if cts else None), (pts[0].series_uid if pts else None)

    def leitura_pet(self) -> bool:
        """Três quadros: TC com o PET fundido, o PET e o MIP do PET girando. Clicar num foco do MIP leva os
        outros dois ao voxel mais quente daquela linha (o 3D já faz isso pelo mapa de profundidade do MIP)."""
        ct, pt = self.series_da_leitura_pet()
        if pt is None:
            self.status_message.emit("Este exame não tem série PET para a leitura.")
            return False
        uids = [u for u in (ct, pt, pt) if u]
        self.show_series(uids)
        QApplication.processEvents()
        vps = [v for v in self._shown() if v.frames]
        if ct and len(vps) >= 3:
            self.set_fusion(vps[0], pt)
        alvo = vps[-1] if vps else None
        if alvo is None:
            return False
        v3 = self.abrir_3d_no_quadro(alvo, pt, "mip", perguntar=False)
        if v3 is not None:
            try:
                alvo.state.invert = True       # MIP do PET como se lê: captação escura em fundo claro
                v3.cine(True)
            except Exception:  # noqa: BLE001
                log.debug("cine do MIP", exc_info=True)
        self.status_message.emit("Leitura PET: clique num foco do MIP para levar os cortes até ele; "
                                 "Fusão ▸ Ir ao SUV máximo procura o máximo perto do cursor.")
        return True

    def abrir_sessao_preparada(self) -> bool:
        """0.100.33: o PET/CT com a carga tumoral feita (a sessão preparada) abre direto na Leitura PET — se foi ele
        que montou o exame (sem protocolo de exibição, escolha de séries ou divisão entre monitores)."""
        from ipe.ai import pet_preparo as PP
        if not PP.config(self.settings, PP.CHAVE_ABRIR) or not self.estado_pode():
            return False
        if getattr(self, "_arranjo_de_protocolo", False):
            return False
        mods = {(s.modality or "").upper() for s in self.series}
        if "PT" not in mods or not PP.preparado(self.repo, self.study_uid):
            return False
        QTimer.singleShot(0, self.leitura_pet)
        return True

    def ir_ao_maximo(self, raio_mm: float = 15.0) -> np.ndarray | None:
        """Leva o cursor 3D e os cortes ao voxel de maior SUV numa esfera em volta do cursor (ou do centro do
        corte do quadro PET, sem cursor). É o "K" da AW — sem atalho de fábrica; o atalho fica a critério dele."""
        vp = next((v for v in [self.active] + self._shown()
                   if v is not None and v.frames and getattr(v, "suv_factor", None)
                   and getattr(v, "render3d", None) is None), None)
        if vp is None:
            self.status_message.emit("Abra o PET num quadro para procurar o máximo.")
            return None
        uid = self._source_series(vp)
        vol = self._volume_for(vp, uid, perguntar=False) if uid else None
        if vol is None:
            return None
        centro = next((w.cursor_point for w in self._shown() if getattr(w, "cursor_point", None) is not None), None)
        if centro is None:
            img = vp._img
            if img is None:
                return None
            centro = vol.voxel_to_patient(vol.shape[2] / 2, vol.shape[1] / 2, vp.index)
        from ipe.imaging import pet_onco as PO
        p = PO.maximo_perto(vol, np.asarray(centro, float), raio_mm)
        if p is None:
            return None
        vp.cursor_point = p
        self.cursor_from_3d(vp, p)
        vp.go_to_point(p)
        vp.update()
        i, j, k = (int(round(v)) for v in vol.patient_to_voxel(p))
        suv = float(vol.data[k, j, i]) * float(vp.suv_factor)
        self.status_message.emit(f"SUV máximo perto do cursor: {suv:.2f}.")
        return p

    RAIOS_ESFERA = (5.0, 7.5, 10.0, 12.5, 15.0, 20.0, 25.0, 30.0)

    def raio_esfera_mm(self) -> float:
        try:
            return max(1.0, min(60.0, float(self.settings.get("viewer.suv_esfera_raio_mm", 10.0))))
        except (TypeError, ValueError, AttributeError):
            return 10.0

    def escolher_raio_esfera(self) -> None:
        """Raio da esfera de SUV (mm). O diâmetro aparece junto: o médico pensa em "esfera de 2 cm"."""
        from PySide6.QtWidgets import QInputDialog
        atual = self.raio_esfera_mm()
        r, ok = QInputDialog.getDouble(self, "Esfera de SUV", "Raio da esfera (mm) — o diâmetro é o dobro:",
                                       atual, 1.0, 60.0, 1)
        if ok:
            self.settings.set("viewer.suv_esfera_raio_mm", float(r))
            self.status_message.emit(f"Esfera de SUV: raio {r:g} mm (diâmetro {2 * r:g} mm).")

    def suv_esfera_at(self, vp, u: float, v: float) -> None:
        """Clique da ferramenta "Esfera de SUV": mede uma esfera no ponto e deixa uma medida (círculo + SUVmáx, médio e
        peak) na imagem. É 3D: o círculo é o corte da esfera no plano clicado; os números vêm da esfera inteira."""
        fator = getattr(vp, "suv_factor", None)
        if not fator:
            self.status_message.emit("A esfera de SUV é para o PET (o quadro precisa ter o fator de SUV).")
            return
        if vp.mpr_plane is not None or not vp.frames or vp.frames[0].is_virtual:
            self.status_message.emit("Use a série original do PET (não a reconstrução) para a esfera de SUV.")
            return
        uid = self._source_series(vp)
        vol = self._volume_for(vp, uid) if uid else None
        if vol is None:
            return
        p = vp.pixel_to_patient(u - 0.5, v - 0.5)
        if p is None:
            return
        from ipe.imaging import pet_onco as PO
        raio = self.raio_esfera_mm()
        r = PO.esfera_suv(vol, p, raio, float(fator))
        if r is None:
            self.status_message.emit("O ponto clicado caiu fora do volume do PET.")
            return
        r["unidade"] = "SUV"
        # o círculo no plano do clique: raio em pixels da imagem do quadro (pixel_spacing: linha, coluna)
        sp = vp.measure_spacing(None) if hasattr(vp, "measure_spacing") else None
        rs, cs = (sp or (vol.dy, vol.dx))
        rx, ry = raio / max(cs, 1e-6), raio / max(rs, 1e-6)
        ann = vp._new_annotation("ellipse", [(u - rx, v - ry), (u + rx, v + ry)])
        ann.meta = dict(ann.meta or {})
        ann.meta["suv_esfera"] = r
        vp._finish(ann)
        self.status_message.emit(f"Esfera de SUV (Ø {2 * raio:g} mm): SUVmáx {r['suvmax']:.2f}, "
                                 f"SUVmédio {r['suvmean']:.2f}"
                                 + (f", SUVpeak {r['suvpeak']:.2f}" if r.get("suvpeak") is not None else "") + ".")

    def _fusion_volume(self, uid: str):
        cache = self.__dict__.setdefault("_fusion_vols", {})
        if uid in cache:
            return cache[uid]
        ja = getattr(self, "_volumes", {}).get(uid)      # 0.100.155: o volume que o MPR já montou serve (não monta 2×)
        if ja is not None:
            cache[uid] = ja
            return ja
        frames = build_frames(self.repo.instances_for_series(uid), uid)
        dlg = QProgressDialog("Montando o volume da fusão…", "Cancelar", 0, len(frames), self)
        dlg.setWindowTitle("Fusão")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)

        def progress(done: int, total: int) -> bool:
            if done % 8 == 0 or done == total:
                dlg.setValue(done)
                QApplication.processEvents()
            return not dlg.wasCanceled()
        try:
            vol = build_volume(frames, self.cache, progress)
        except VolumeError as e:
            dlg.close()
            QMessageBox.information(self, "Fusão", str(e))
            return None
        dlg.close()
        while len(cache) >= 2:
            cache.pop(next(iter(cache)))
        cache[uid] = vol
        return vol

    def set_fusion(self, vp: Viewport | None, uid: str):
        """Sobrepõe a série `uid` (ex.: PET) ao quadro, colorida e com transparência."""
        from ipe.imaging.fusion import Fusion
        if vp is None or not vp.frames:
            return None
        vol = self._fusion_volume(uid)
        if vol is None:
            return None
        s = self._series_row(uid)
        suv = None
        if s is not None and s.modality == "PT":
            from ipe.imaging.suv import suv_factor_for_file
            suv = suv_factor_for_file(vol.source_path)[0]
        label = f"{s.modality} Se {s.series_number}" if s else "fusão"
        fu = Fusion(vol, label, suv, cmap="hot" if (s and s.modality in ("PT", "NM")) else "rainbow",
                    series_uid=uid)
        vp.fusion = fu
        vp._fusion_cache = None
        vp.update()
        meta = self.repo.series_meta(uid) or {}
        if vp.for_uid and meta.get("frame_of_reference") and meta["frame_of_reference"] != vp.for_uid:
            self.status_message.emit("Atenção: as séries têm referenciais espaciais diferentes — a fusão usa "
                                     "as coordenadas do paciente; confira o alinhamento.")
        else:
            self.status_message.emit(f"Fusão: {label} sobre o quadro. Ajuste opacidade, cor e janela na barra.")
        self._sync_fusion_bar()
        return fu

    # ------------------------------------------------------------ fusão por arrastar (0.99.64, plano AW M6)
    def fundir_por_arrastar(self, vp: Viewport, uid: str):
        """Série solta no canto "Fundir por cima": vai por cima do quadro, em cores."""
        if not uid or uid.startswith(("key:", "group:", "mg:", "mpr:", "dyn")):
            self.status_message.emit("Para fundir um mapa ou uma reconstrução, use o botão direito no quadro dele ▸ "
                                     "Fundir este quadro sobre…")
            return None
        return self.set_fusion(vp, uid)

    def fundir_quadro(self, origem: Viewport, alvo: Viewport):
        """O que o quadro `origem` mostra (série, ou mapa da dinâmica: ADC, SER, cinético…) por cima do `alvo`."""
        from ipe.imaging.fusion import Fusion
        dq = self._dyn_do_quadro(origem)
        if dq is not None:
            from ipe.imaging.dynamic import COMPOSTOS
            from ipe.imaging.dynamic import TODOS_OS_MAPAS as MAPS
            sess, chave = dq
            if chave in COMPOSTOS:
                self.status_message.emit("O mapa em cor já é colorido: funda um mapa de valores (SER, realce, "
                                         "cinético…).")
                return None
            if chave.startswith("ph:") or chave.startswith("ph"):
                try:
                    vol = self._volume_da_fase_dyn(sess, int(chave.split(":")[-1].lstrip("ph")))
                except ValueError:
                    vol = None
                rotulo, cmap = f"fase {chave}", "rainbow"
            else:
                vol = self._volume_do_mapa(sess, chave)
                rotulo, cmap = MAPS.get(chave, (chave,) * 5)[0], (MAPS.get(chave, ("",) * 5)[4] or "rainbow")
            if vol is None:
                return None
            fu = Fusion(vol, rotulo, None, cmap=cmap)
            alvo.fusion = fu
            alvo._fusion_cache = None
            alvo.update()
            self._activate(alvo)
            self.status_message.emit(f"Fusão: {rotulo} sobre o quadro. Ajuste opacidade, cor e janela na barra.")
            self._sync_fusion_bar()
            return fu
        uid = self._source_series(origem)
        if uid is None or uid.startswith(("key:", "group:", "mg:")):
            self.status_message.emit("Este quadro não tem uma série que dê para fundir.")
            return None
        self._activate(alvo)
        return self.set_fusion(alvo, uid)

    def remove_fusion(self, vp: Viewport | None) -> None:
        if vp is None:
            return
        if vp.fusion is not None and vp.frames:
            pares = self.__dict__.get("_pares_fusao", {})
            pares.pop(self._source_series(vp), None)
            self._pares_ordem = list(pares.items())
        vp.fusion = None
        vp._fusion_cache = None
        vp.fusion_value = None
        vp.update()
        self._sync_fusion_bar()

    def fusion_to_all(self) -> None:
        vp = self.active
        if vp is None or vp.fusion is None:
            return
        for v in self._shown():
            if v is not vp and v.frames:
                v.fusion = vp.fusion
                v._fusion_cache = None
                v.update()

    def _sync_fusion_bar(self) -> None:
        if not hasattr(self, "fusion_bar"):
            return
        vp = self.active
        fu = vp.fusion if vp is not None else None
        self.fusion_bar.setVisible(fu is not None or any(v.fusion is not None for v in self._shown()))
        if fu is None:
            self.fusion_label.setText("  Fusão (quadro ativo sem fusão)")
            return
        widgets = (self.fusion_alpha, self.fusion_cmap, self.fusion_lo, self.fusion_hi, self.fusion_hide)
        for wdg in widgets:
            wdg.blockSignals(True)
        self.fusion_label.setText(f"  Fusão: {fu.label}" + (f" ({fu.unit})" if fu.unit else ""))
        self.fusion_alpha.setValue(int(round(fu.alpha * 100)))
        i = self.fusion_cmap.findData(fu.cmap)
        if i >= 0:
            self.fusion_cmap.setCurrentIndex(i)
        self.fusion_lo.setValue(fu.lo)
        self.fusion_hi.setValue(fu.hi)
        self.fusion_hide.setChecked(fu.hide_below)
        for wdg in widgets:
            wdg.blockSignals(False)

    def _fusion_set(self, **kw) -> None:
        vp = self.active
        fu = vp.fusion if vp is not None else None
        if fu is None:
            return
        for k, v in kw.items():
            setattr(fu, k, v)
        if fu.hi <= fu.lo:
            fu.hi = fu.lo + 1e-3
        fu.changed()
        for v in self.viewports:
            if v.fusion is fu:
                v.update()
