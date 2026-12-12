"""Painel "Angio por vaso" (0.100.184): a lista de vasos e, para o escolhido, três quadros ligados — o **axial**
(com os nomes dos vasos e a cruz no ponto do vaso), os **cortes transversais** (perpendiculares à linha central;
rolar anda pelo vaso) e o **MPR curvo** esticado (rolar gira o corte em volta da linha; uma faixa marca onde está o
corte transversal). A conta está em `imaging/vaso.py`; os vasos vêm da IA "Vasos" (`ai/vasos.py`) ou de um
**caminho marcado à mão** (coronárias e qualquer outro vaso), com a ferramenta Curvo.

Medidas no corte transversal: a luz contrastada que contém o centro (diâmetros máximo e mínimo, pela área, área e
HU). "Usar como referência" guarda o corte atual; os outros cortes mostram a estenose contra ele (por diâmetro e
por área). Sem veredito: os números são para conferir.
"""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QSlider, QVBoxLayout)

from ipe.core.i18n import tr
from ipe.imaging import vaso as V

log = logging.getLogger(__name__)

NOMES_A_MAO = ("DA (descendente anterior)", "Cx (circunflexa)", "CD (coronária direita)", "TCE (tronco da coronária "
               "esquerda)", "Diagonal", "Marginal", "Outro vaso")


def _cor(nome: str):
    from ipe.ai import vasos as VS
    for c, n, _s, cor, _r in VS.VASOS:
        if n == nome:
            return QColor(*cor)
    return QColor(255, 210, 60)


class VasosPainel(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent or tab)
        self.tab = tab
        self.setWindowTitle("Angio por vaso")
        self.setWindowFlag(Qt.Tool, True)
        self.resize(380, 620)
        self.src = None
        self.uid = ""
        self.vasos: list[V.Vaso] = []
        self.atual: V.Vaso | None = None
        self.cortes: V.CortesDoVaso | None = None
        self.curvo: V.CurvoDoVaso | None = None
        self.alvos = (None, None)
        self.medida: dict | None = None
        self.ref: dict | None = None
        self.capturando = False
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("<b>Vasos</b> — clique para abrir o axial, os cortes transversais e o MPR curvo."))
        self.lista = QListWidget()
        self.lista.itemClicked.connect(lambda it: self.abrir(it.data(Qt.UserRole)))
        lay.addWidget(self.lista, 1)
        h = QHBoxLayout()
        self.b_ia = QPushButton("Traçar os vasos (IA)")
        self.b_ia.setToolTip("TotalSegmentator (tarefa aberta): aorta, tronco braquiocefálico, carótidas comuns, "
                             "subclávias, ilíacas e veias grandes")
        self.b_ia.clicked.connect(self.tracar_ia)
        h.addWidget(self.b_ia)
        b = QPushButton("Atualizar")
        b.clicked.connect(self.carregar)
        h.addWidget(b)
        lay.addLayout(h)
        h2 = QHBoxLayout()
        self.b_mao = QPushButton("Novo caminho à mão…")
        self.b_mao.setToolTip("Para as coronárias e qualquer vaso: clique ao longo do vaso no axial (role entre os "
                              "cliques); duplo clique termina")
        self.b_mao.clicked.connect(self.comecar_caminho)
        h2.addWidget(self.b_mao)
        self.b_tirar = QPushButton("Apagar caminho")
        self.b_tirar.clicked.connect(self.apagar_caminho)
        h2.addWidget(self.b_tirar)
        lay.addLayout(h2)
        lay.addWidget(QLabel("Posição no vaso:"))
        self.pos = QSlider(Qt.Horizontal)
        self.pos.setEnabled(False)
        self.pos.valueChanged.connect(self._slider)
        lay.addWidget(self.pos)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)
        lay.addWidget(self.info)
        h3 = QHBoxLayout()
        self.b_ref = QPushButton("Usar como referência")
        self.b_ref.setToolTip("Guarda a luz deste corte (um trecho normal do vaso) para calcular a estenose nos outros")
        self.b_ref.clicked.connect(self.usar_referencia)
        h3.addWidget(self.b_ref)
        self.b_estreito = QPushButton("Ir ao mais estreito")
        self.b_estreito.clicked.connect(self.ir_ao_mais_estreito)
        h3.addWidget(self.b_estreito)
        lay.addLayout(h3)
        self.aviso = QLabel("Medidas para conferir: a luz é a região contrastada do centro do corte, acima de "
                            "150 HU (ou da metade do HU do centro). Não é laudo.")
        self.aviso.setWordWrap(True)
        self.aviso.setStyleSheet("color: gray")
        from ipe.ai import validacao as VAL                 # 0.100.184
        if VAL.nao_validada("vasos"):
            self.aviso.setText(self.aviso.text() + " " + VAL.aviso())
        lay.addWidget(self.aviso)
        self.carregar()

    # ------------------------------------------------------------------ vasos
    def _quadro_de_origem(self):
        tab = self.tab
        if self.src is not None and self.src in tab.viewports and self.src.frames and self.src.mpr_plane is None:
            return self.src
        vp = tab.active
        if vp is not None and vp.frames and getattr(vp, "mpr_plane", None) is None:
            return vp
        return next((v for v in tab.viewports if v.frames and getattr(v, "mpr_plane", None) is None), None)

    def carregar(self) -> None:
        from ipe.ai import vasos as VS
        self.src = self._quadro_de_origem()
        self.uid = getattr(self.src, "series_uid", "") if self.src is not None else ""
        self.vasos = []
        repo = self.tab.repo
        dados = repo.get_app_setting(VS.chave_linhas(self.uid), None) if self.uid else None
        if not dados and self.src is not None:                    # traçados em outra série do mesmo exame
            for se in repo.series_for_study(self.src.study_uid or self.tab.study_uid):
                d = repo.get_app_setting(VS.chave_linhas(se.series_uid), None)
                if d:
                    dados = d
                    break
        for d in (dados or {}).get("vasos", []):
            try:
                self.vasos.append(V.Vaso.de_dict(d))
            except Exception:  # noqa: BLE001
                log.exception("vaso %s", d.get("nome"))
        for d in (repo.get_app_setting(self._chave_mao(), None) or {}).get("vasos", []):
            try:
                self.vasos.append(V.Vaso.de_dict(d))
            except Exception:  # noqa: BLE001
                log.exception("caminho à mão %s", d.get("nome"))
        self.lista.clear()
        for v in self.vasos:
            it = QListWidgetItem(f"{tr(v.nome)}  ({v.comprimento:.0f} mm{tr(', à mão') if v.origem != 'IA' else ''})")
            it.setData(Qt.UserRole, v)
            it.setForeground(_cor(v.nome))
            self.lista.addItem(it)
        if not self.vasos:
            self.info.setText("Nenhum vaso ainda. <b>Traçar os vasos (IA)</b> acha os vasos grandes desta angio-TC; "
                              "<b>Novo caminho à mão</b> serve para as coronárias e qualquer outro vaso.")
        self._ligar_rotulos()

    def _chave_mao(self) -> str:
        return f"vasos.manual.{self.uid}"

    def tracar_ia(self) -> None:
        src = self._quadro_de_origem()
        if src is None:
            QMessageBox.information(self, "Angio por vaso", "Abra a série da angio-TC num quadro.")
            return
        self.tab.ferramenta_ia("vasos", src, na_serie_do_quadro=True)
        self.info.setText("A IA está traçando os vasos (veja Tarefas de IA). Quando terminar, clique em "
                          "<b>Atualizar</b>.")

    # ------------------------------------------------------------------ caminho à mão
    def comecar_caminho(self) -> None:
        src = self._quadro_de_origem()
        if src is None:
            QMessageBox.information(self, "Angio por vaso", "Abra a série da angio-TC num quadro.")
            return
        self.src = src
        self.uid = src.series_uid
        self.capturando = True
        self.tab._activate(src)
        self.tab.set_left_tool("curve")
        self.info.setText("Clique ao longo do vaso no quadro da angio-TC, do começo (óstio) ao fim, rolando os cortes "
                          "entre os cliques; <b>duplo clique</b> termina.")

    def caminho_marcado(self, src, pts) -> bool:
        """Chamado pelo MPR curvo quando o painel espera um caminho: vira um vaso da lista."""
        self.capturando = False
        nome, ok = QInputDialog.getItem(self, tr("Novo caminho"), tr("Nome do vaso:"), [tr(n) for n in NOMES_A_MAO],
                                        0, True)
        if not ok or not nome.strip():
            return True
        try:
            v = V.Vaso.de_pontos(nome.strip(), pts)
        except Exception as e:  # noqa: BLE001
            QMessageBox.information(self, "Angio por vaso", str(e))
            return True
        self.src, self.uid = src, src.series_uid
        dados = self.tab.repo.get_app_setting(self._chave_mao(), None) or {"vasos": []}
        dados["vasos"] = [d for d in dados.get("vasos", []) if d.get("nome") != v.nome] + [v.para_dict()]
        self.tab.repo.set_app_setting(self._chave_mao(), dados)
        self.tab.set_left_tool("scroll")
        self.carregar()
        alvo = next((x for x in self.vasos if x.nome == v.nome and x.origem != "IA"), None)
        if alvo is not None:
            self.abrir(alvo)
        return True

    def apagar_caminho(self) -> None:
        it = self.lista.currentItem()
        v = it.data(Qt.UserRole) if it is not None else None
        if v is None or v.origem == "IA":
            QMessageBox.information(self, "Angio por vaso", "Escolha na lista um caminho marcado à mão.")
            return
        dados = self.tab.repo.get_app_setting(self._chave_mao(), None) or {"vasos": []}
        dados["vasos"] = [d for d in dados.get("vasos", []) if d.get("nome") != v.nome]
        self.tab.repo.set_app_setting(self._chave_mao(), dados)
        self.carregar()

    # ------------------------------------------------------------------ abrir um vaso
    def abrir(self, vaso: V.Vaso) -> bool:
        tab = self.tab
        src = self._quadro_de_origem()
        if src is None or vaso is None:
            return False
        uid = tab._source_series(src)
        vol = tab._volume_for(src, uid) if uid else None
        if vol is None:
            return False
        self.src, self.uid, self.atual, self.ref = src, src.series_uid, vaso, None
        self.cortes = V.CortesDoVaso(vaso, vol, campo_mm=max(30.0, min(70.0, 4.0 * self._diametro_previsto(vaso))))
        self.curvo = V.CurvoDoVaso(vaso, vol, largura_mm=max(40.0, min(90.0, 5.0 * self._diametro_previsto(vaso))))
        if tab._maximized is not None:
            tab.toggle_maximize(tab._maximized)
        shown = tab._shown()
        if len(shown) < 3:
            tab.set_layout(1, 3)
            shown = tab._shown()
        i = shown.index(src) if src in shown else 0
        a_cortes, a_curvo = shown[(i + 1) % len(shown)], shown[(i + 2) % len(shown)]
        self._desligar_alvos()
        s = tab._series_row(uid)
        study_uid = s.study_uid if s else tab.study_uid
        for alvo, plano, nome in ((a_cortes, self.cortes, tr(f"Transversal: {tr(vaso.nome)}")),
                                  (a_curvo, self.curvo, tr(f"Curvo: {tr(vaso.nome)} ({vaso.comprimento:.0f} mm)"))):
            alvo.mpr_plane = plano
            alvo.for_uid = ""
            alvo.study_uid = study_uid
            alvo.modality = s.modality if s else ""
            alvo.key_frames = tab.key_set
            alvo.set_series(f"mpr:{uid}:{plano.axis}", plano.frames(), nome,
                            tab.study_infos.get(study_uid, tab.study_info), start_index=0)
            if src.state.window_set:
                alvo.set_window(src.state.width, src.state.level, emit=False)
            alvo.anonymize = tab.anonymize
        self.alvos = (a_cortes, a_curvo)
        a_cortes.sig.frame_changed.connect(self._mudou_corte)
        a_cortes.pintores_extras = [f for f in (a_cortes.pintores_extras or []) if not getattr(f, "_vasos", False)] \
            + [self._pintor_corte]
        a_curvo.pintores_extras = [f for f in (a_curvo.pintores_extras or []) if not getattr(f, "_vasos", False)] \
            + [self._pintor_curvo]
        src.oblique_targets = [a_cortes, a_curvo]
        self._ligar_rotulos()
        self.pos.blockSignals(True)
        self.pos.setRange(0, self.cortes.n - 1)
        self.pos.setValue(0)
        self.pos.blockSignals(False)
        self.pos.setEnabled(True)
        for k in range(self.lista.count()):
            if self.lista.item(k).data(Qt.UserRole) is vaso:
                self.lista.setCurrentRow(k)
        tab._update_mpr_bar()
        self._mudou_corte(a_cortes)
        return True

    def _diametro_previsto(self, vaso: V.Vaso) -> float:
        from ipe.ai import vasos as VS
        grandes = {"Aorta": 25.0, "Veia cava inferior": 22.0, "Veia cava superior": 18.0}
        return grandes.get(vaso.nome, 10.0 if vaso.nome in VS.NOMES.values() else 6.0)

    def _desligar_alvos(self) -> None:
        a_cortes, a_curvo = self.alvos
        if a_cortes is not None:
            try:
                a_cortes.sig.frame_changed.disconnect(self._mudou_corte)
            except (RuntimeError, TypeError):
                pass
        for a in (a_cortes, a_curvo):
            if a is not None:
                a.pintores_extras = [f for f in (a.pintores_extras or []) if not getattr(f, "_vasos", False)]
        self.alvos = (None, None)

    # ------------------------------------------------------------------ andar pelo vaso
    def _slider(self, v: int) -> None:
        a_cortes = self.alvos[0]
        if a_cortes is not None and a_cortes.index != v:
            a_cortes.index = v
            a_cortes._load_current()
            a_cortes.update()
            self._mudou_corte(a_cortes)

    def ir_para(self, idx: int) -> None:
        self._slider(int(np.clip(idx, 0, (self.cortes.n - 1) if self.cortes else 0)))

    def _mudou_corte(self, vp=None, *_a) -> None:
        a_cortes, a_curvo = self.alvos
        if self.cortes is None or a_cortes is None or (vp is not None and vp is not a_cortes):
            return
        idx = a_cortes.index
        P = self.cortes.centro(idx)
        if self.src is not None:
            try:
                self.src.go_to_point(P)
                self.src.cursor_point = np.asarray(P, float).copy()
                self.src.update()
            except Exception:  # noqa: BLE001
                log.debug("vaso: axial sem geometria", exc_info=True)
        self.pos.blockSignals(True)
        self.pos.setValue(idx)
        self.pos.blockSignals(False)
        self.medida = self.cortes.medir(idx)
        self._mostrar_medida(idx)
        for a in (a_cortes, a_curvo):
            if a is not None:
                a.update()

    def _mostrar_medida(self, idx: int) -> None:
        s = self.cortes.distancia_mm(idx)
        cab = tr(f"<b>{tr(self.atual.nome)}</b> — {s:.0f} de {self.atual.comprimento:.0f} mm")
        m = self.medida
        if m is None:
            self.info.setText(cab + "<br>" + tr("Sem luz contrastada no centro deste corte."))
            return
        txt = cab + "<br>" + tr(f"Luz: D máx {m['dmax']:.1f} · D mín {m['dmin']:.1f} · D pela área {m['deq']:.1f} mm; "
                                f"área {m['area']:.1f} mm²; {m['hu']:.0f} HU")
        if m["borda"]:
            txt += "<br>" + tr("A luz encosta na borda do corte: a medida está cortada.")
        if self.ref is not None:
            e = V.estenose(m, self.ref)
            if e is not None:
                txt += "<br>" + tr(f"Contra a referência ({self.ref['s_mm']:.0f} mm): estenose {e['diametro_eq']:.0f}% "
                                   f"pelo diâmetro, {e['area']:.0f}% pela área")
        self.info.setText(txt)

    def usar_referencia(self) -> None:
        if self.medida is None:
            QMessageBox.information(self, "Angio por vaso", "Este corte não tem luz medida: escolha um trecho normal "
                                    "do vaso.")
            return
        self.ref = dict(self.medida)
        self._mostrar_medida(self.alvos[0].index if self.alvos[0] is not None else 0)

    def ir_ao_mais_estreito(self) -> None:
        if self.cortes is None:
            return
        pf = V.perfil(self.cortes, 1)
        validos = [(d, k) for k, (_s, d) in enumerate(pf) if d is not None]
        n = len(pf)
        validos = [(d, k) for d, k in validos if 3 <= k <= n - 4] or validos       # sem as pontas
        if not validos:
            return
        self.ir_para(min(validos)[1])

    # ------------------------------------------------------------------ desenho
    def _ligar_rotulos(self) -> None:
        src = self.src
        for vp in self.tab.viewports:
            if getattr(vp, "pintores_extras", None):
                vp.pintores_extras = [f for f in vp.pintores_extras if not getattr(f, "_vasos_rotulos", False)]
        if src is not None and self.vasos:
            src.pintores_extras = list(src.pintores_extras or []) + [self._pintor_axial]
            src.update()

    def _pintor_axial(self, vp, p) -> None:
        tol = 1.5                                   # mm do plano do corte: o rótulo vai onde o vaso cruza
        f = QFont()
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        for v in self.vasos:
            pts = v.path[::4]
            for P in pts:
                r = vp.patient_to_pixel(P)
                if r is None or abs(r[2]) > tol:
                    continue
                w = vp.image_to_widget(QPointF(r[0], r[1]))
                cor = _cor(v.nome)
                if v is self.atual:
                    p.setPen(QPen(cor, 2))
                    p.drawEllipse(w, 6, 6)
                nome = tr(v.nome)
                larg = p.fontMetrics().horizontalAdvance(nome)
                x = min(max(4.0, w.x() - larg / 2), vp.width() - larg - 4.0)      # acima do vaso, dentro do quadro
                y = max(16.0, w.y() - 12)
                p.setPen(QPen(QColor(0, 0, 0, 200), 3))
                p.drawText(QPointF(x, y), nome)
                p.setPen(QPen(cor, 1))
                p.drawText(QPointF(x, y), nome)
                break
    _pintor_axial._vasos_rotulos = True

    def _pintor_corte(self, vp, p) -> None:
        m = self.medida
        if m is None or vp._img is None:
            return
        luz = m["mascara"]
        borda = luz & ~(np.roll(luz, 1, 0) & np.roll(luz, -1, 0) & np.roll(luz, 1, 1) & np.roll(luz, -1, 1))
        yy, xx = np.nonzero(borda)
        p.setPen(QPen(QColor(255, 210, 60), 2))
        for y, x in zip(yy[::1], xx[::1]):
            p.drawPoint(vp.image_to_widget(QPointF(x + 0.5, y + 0.5)))
    _pintor_corte._vasos = True

    def _pintor_curvo(self, vp, p) -> None:
        a_cortes = self.alvos[0]
        if self.cortes is None or a_cortes is None or self.curvo is None:
            return
        r = self.cortes.indice_no_caminho(a_cortes.index)
        a = vp.image_to_widget(QPointF(0, r + 0.5))
        b = vp.image_to_widget(QPointF(self.curvo.cols, r + 0.5))
        p.setPen(QPen(QColor(255, 210, 60, 220), 1, Qt.DashLine))
        p.drawLine(a, b)
        if self.ref is not None:
            rr = self.cortes.indice_no_caminho(int(round(self.ref["s_mm"] / V.CORTE_MM)))
            p.setPen(QPen(QColor(80, 200, 120, 220), 1, Qt.DashLine))
            p.drawLine(vp.image_to_widget(QPointF(0, rr + 0.5)), vp.image_to_widget(QPointF(self.curvo.cols, rr + 0.5)))
    _pintor_curvo._vasos = True

    def closeEvent(self, e) -> None:  # noqa: N802
        self.capturando = False
        self._desligar_alvos()
        for vp in self.tab.viewports:
            if getattr(vp, "pintores_extras", None):
                vp.pintores_extras = [f for f in vp.pintores_extras if not getattr(f, "_vasos_rotulos", False)]
                vp.update()
        if getattr(self.tab, "_vasos_painel", None) is self:
            self.tab._vasos_painel = None
        super().closeEvent(e)


def abrir_vasos(tab) -> VasosPainel:
    p = getattr(tab, "_vasos_painel", None)
    if p is None:
        p = VasosPainel(tab)
        tab._vasos_painel = p
    else:
        p.carregar()
    p.show()
    p.raise_()
    return p
