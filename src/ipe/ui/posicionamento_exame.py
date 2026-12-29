"""Janela do posicionamento da mamografia (0.100.198) — `ai/posicionamento.py`.

Um quadro por incidência (CC e MLO de cada lado), com o que a detecção achou desenhado por cima:
peitoral (amarelo), PNL (ciano), mamilo (magenta), borda com tecido cortado (vermelho). Embaixo de cada imagem, os
critérios (✓ / ✗ / –) com a medida, a regra (no balão) e a nota PGMI da imagem; em cima, a nota do exame, a regra da
nota, o técnico e o aparelho.

Corrigir: escolha o ponto (Mamilo, Peitoral — topo, Peitoral — base) e clique na imagem; as medidas se refazem na hora.
"Conferido" guarda o que está na tela (corrigido ou não) como avaliação do médico — é o começo da validação (fase 2).
**Não vai ao laudo.**
"""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QPointF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from ipe.ai import posicionamento as P
from ipe.core.i18n import tr

log = logging.getLogger(__name__)

ORDEM = ("R-CC", "L-CC", "R-MLO", "L-MLO")
ROTULO = {"R-CC": "CC direita", "L-CC": "CC esquerda", "R-MLO": "MLO direita", "L-MLO": "MLO esquerda"}
CORES_PGMI = {"P": "#2e9d4f", "G": "#7cb342", "M": "#e0a000", "I": "#d84343"}
LARGURA = 380
ALTURA = 400
TIPOS = {"2D": "2D", "sintetica": "2D sintetizada", "tomo": "tomossíntese (cortes centrais)"}


class Medidor(QThread):
    pronto = Signal(str, object, str)

    def __init__(self, repo, study_uid: str, parent=None) -> None:
        super().__init__(parent)
        self.repo, self.uid = repo, study_uid
        self.stop = threading.Event()

    def run(self) -> None:  # noqa: D102
        try:
            m = P.medir_exame(self.repo, self.uid, self.stop.is_set)
            try:
                P.guardar(self.repo, self.uid, m)
            except Exception as e:  # noqa: BLE001
                log.info("posicionamento: não guardei: %s", e)
            self.pronto.emit(self.uid, m, "")
        except Exception as e:  # noqa: BLE001
            log.debug("posicionamento do exame", exc_info=True)
            self.pronto.emit(self.uid, None, str(e))


def imagem_8bits(caminho: str, tipo: str):
    import pydicom

    from ipe.ai import calc_vascular as C
    ds = pydicom.dcmread(caminho, force=True)
    return P._oito_bits_tomo(ds) if tipo == "tomo" else C.oito_bits(ds)


def marcas(p: QPainter, im: dict, px: float, w: int, h: int) -> None:
    """O que a detecção achou, com o painter nas coordenadas da imagem original (w × h); px = pixels da imagem por
    pixel da tela (traços e letras do mesmo tamanho em qualquer zoom). Serve à prévia e à imagem ampliada."""
    from PySide6.QtGui import QFont

    from ipe.ui.imagem_ampliada import caneta
    det, med = im.get("det") or {}, im.get("medidas") or {}
    if det.get("peitoral"):
        x1, y1, x2, y2 = det["peitoral"]
        p.setPen(caneta("#ffd400", 2, px))
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        for (x, y) in ((x1, y1), (x2, y2)):
            p.drawEllipse(QPointF(x, y), 4 * px, 4 * px)
    if det.get("mamilo") and med.get("pe_pnl"):
        (nx, ny), (fx, fy) = det["mamilo"], med["pe_pnl"]
        p.setPen(caneta("#00e5ff", 2, px))
        p.drawLine(QPointF(nx, ny), QPointF(fx, fy))
        if "pnl_mm" in med:
            f = QFont(p.font())
            f.setPointSizeF(max(0.5, 10 * px))
            p.setFont(f)
            p.drawText(QPointF((nx + fx) / 2 + 4 * px, (ny + fy) / 2 - 4 * px), f"PNL {med['pnl_mm']:.0f} mm")
    if det.get("mamilo"):
        nx, ny = det["mamilo"]
        p.setPen(caneta("#ff40ff", 2.5, px))
        p.drawEllipse(QPointF(nx, ny), 6 * px, 6 * px)
    corte = det.get("corte") or {}
    p.setPen(caneta("#ff3030", 4, px))
    if corte.get("cima", 0) > P.CORTE_FRACAO:
        p.drawLine(QPointF(0, 2 * px), QPointF(w, 2 * px))
    if corte.get("baixo", 0) > P.CORTE_FRACAO:
        p.drawLine(QPointF(0, h - 2 * px), QPointF(w, h - 2 * px))


def desenhar(img8, im: dict, largura: int = LARGURA, altura: int = ALTURA) -> tuple[QPixmap, float]:
    """A imagem reduzida (inteira dentro de largura × altura) com as marcas; devolve também a escala (pixels da
    prévia por pixel da imagem)."""
    import math

    import numpy as np
    k = max(1, math.ceil(img8.shape[1] / largura), math.ceil(img8.shape[0] / altura))
    peq = np.ascontiguousarray(img8[::k, ::k])
    h, w = peq.shape
    qi = QImage(peq.tobytes(), w, h, w, QImage.Format_Grayscale8).convertToFormat(QImage.Format_RGB32)
    s = 1.0 / k
    p = QPainter(qi)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(s, s)
    marcas(p, im, k, img8.shape[1], img8.shape[0])
    p.end()
    return QPixmap.fromImage(qi), s


def texto_criterios(im: dict) -> tuple[str, str]:
    """(HTML curto dos critérios, texto do balão com as regras)."""
    import html
    linhas, regras = [], []
    for c in im.get("criterios") or []:
        sinal = {True: "<span style='color:#2e9d4f'>✓</span>", False: "<span style='color:#d84343'>✗</span>",
                 None: "<span style='color:gray'>–</span>"}[c["ok"]]
        grav = "" if c["gravidade"] == "maior" else " <span style='color:gray'>(" + tr("menor") + ")</span>"
        linhas.append(f"{sinal} {html.escape(tr(c['nome']))}: {html.escape(tr(c['valor']))}{grav}")
        regras.append(f"{tr(c['nome'])}: {tr(c['regra'])}")
    return "<br>".join(linhas), "\n".join(regras)


class Quadro(QWidget):
    clicado = Signal(str, float, float)            # sop, x, y (pixels da imagem original)
    trocar = Signal(str, int)                      # incidência, passo (◀ −1, ▶ +1)
    ampliar = Signal(str)                          # incidência (duplo clique)
    incluir = Signal(str, bool)                    # incidência, entra na análise

    def __init__(self, chave: str, parent=None) -> None:
        super().__init__(parent)
        self.chave, self.im, self.img8, self.escala = chave, None, None, 1.0
        self._sop_img8 = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        topo = QHBoxLayout()
        self.titulo = QLabel(tr(ROTULO.get(chave, chave)))
        self.titulo.setTextFormat(Qt.RichText)
        topo.addWidget(self.titulo, 1)
        self.bt_ant = QPushButton("◀")
        self.bt_prox = QPushButton("▶")
        for b, passo in ((self.bt_ant, -1), (self.bt_prox, 1)):
            b.setFixedWidth(28)
            b.setToolTip(tr("Outra imagem desta incidência (a técnica repetiu): a que está na tela é a avaliada"))
            b.clicked.connect(lambda _=False, k=passo: self.trocar.emit(self.chave, k))
        self.lb_qual = QLabel("")
        self.lb_qual.setStyleSheet("color:#e0a000")
        topo.addWidget(self.bt_ant)
        topo.addWidget(self.lb_qual)
        topo.addWidget(self.bt_prox)
        lay.addLayout(topo)
        self.imagem = QLabel()
        self.imagem.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.imagem.setMinimumSize(200, 240)
        self.imagem.setStyleSheet("background:black; color:gray")
        self.imagem.setCursor(Qt.CrossCursor)
        self.imagem.setToolTip(tr("Clique: corrige o ponto escolhido em cima · duplo clique: abre a imagem grande "
                                  "(zoom, mover, janela e lupa)"))
        self.imagem.mousePressEvent = self._clique
        self.imagem.mouseDoubleClickEvent = self._duplo
        lay.addWidget(self.imagem, 1)
        from PySide6.QtWidgets import QCheckBox
        self.cb_incluir = QCheckBox(tr("Entra na análise"))
        self.cb_incluir.setToolTip(tr("Desmarque para tirar esta imagem da nota do exame e do relatório de "
                                      "posicionamento das técnicas. Ela continua medida e à mostra."))
        self.cb_incluir.toggled.connect(lambda sim: self.im is not None and self.incluir.emit(self.chave, sim))
        lay.addWidget(self.cb_incluir)
        self.crit = QLabel("")
        self.crit.setTextFormat(Qt.RichText)
        self.crit.setWordWrap(True)
        lay.addWidget(self.crit)
        from PySide6.QtCore import QTimer
        self._espera = QTimer(self)                 # o clique só corrige se não vier o segundo (duplo clique)
        self._espera.setSingleShot(True)
        self._espera.timeout.connect(self._clique_simples)
        self._pendente: tuple | None = None

    def mostrar(self, im: dict | None, caminho: str | None, n: int = 1, total: int = 1) -> None:
        self.im = im
        varias = total > 1
        self.bt_ant.setVisible(varias)
        self.bt_prox.setVisible(varias)
        self.lb_qual.setText(tr("imagem {} de {} · avaliada").format(n, total) if varias else "")
        self.cb_incluir.setVisible(im is not None)
        if im is None:
            self.imagem.setPixmap(QPixmap())
            self.imagem.setText(tr("sem esta incidência"))
            self.crit.setText("")
            return
        self.cb_incluir.blockSignals(True)
        self.cb_incluir.setChecked(not im.get("excluida"))
        self.cb_incluir.blockSignals(False)
        nota = im.get("pgmi") or ""
        cor = CORES_PGMI.get(nota, "gray")
        tipo = tr(TIPOS.get(im.get("tipo", "2D"), im.get("tipo", "")))
        fora = (" · <span style='color:#d84343'>" + tr("fora da análise") + "</span>") if im.get("excluida") else ""
        self.titulo.setText(f"<b>{tr(ROTULO.get(self.chave, self.chave))}</b> · {tipo} · "
                            f"<b style='color:{cor}'>{nota or '?'}</b>{fora}")
        try:
            if self.img8 is None or self._sop_img8 != im.get("sop", ""):
                self.img8 = None
                if not caminho:
                    raise FileNotFoundError(tr("imagem não encontrada"))
                self.img8 = imagem_8bits(caminho, im.get("tipo", "2D"))
                self._sop_img8 = im.get("sop", "")
            pm, self.escala = desenhar(self.img8, im)
            self.imagem.setPixmap(pm)
        except Exception as e:  # noqa: BLE001
            log.debug("prévia do posicionamento", exc_info=True)
            self.imagem.setPixmap(QPixmap())
            self.imagem.setText(str(e))
        html, regras = texto_criterios(im)
        if im.get("erro"):
            html = tr("Não consegui medir: {}").format(im["erro"])
        self.crit.setText(html)
        self.crit.setToolTip(regras)

    def _clique(self, ev) -> None:
        if self.im is None or self.img8 is None or ev.button() != Qt.LeftButton:
            return
        pos = ev.position() if hasattr(ev, "position") else ev.pos()
        self._pendente = (pos.x() / self.escala, pos.y() / self.escala)
        from PySide6.QtWidgets import QApplication
        self._espera.start(QApplication.doubleClickInterval())

    def _clique_simples(self) -> None:
        if self._pendente is None or self.im is None:
            return
        x, y = self._pendente
        self._pendente = None
        self.clicado.emit(self.im.get("sop") or self.chave, float(x), float(y))

    def _duplo(self, ev) -> None:
        self._espera.stop()
        self._pendente = None
        if self.im is not None:
            self.ampliar.emit(self.chave)


class PosicionamentoJanela(QDialog):
    def __init__(self, tab, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Posicionamento da mamografia"))
        self.tab, self.repo = tab, tab.repo
        vp = getattr(tab, "active", None)
        self.uid = (vp.study_uid if vp is not None and getattr(vp, "study_uid", "") else "") or tab.study_uid
        from ipe.ui.viewer.estado_analise import usuario_atual
        self.usuario = usuario_atual()
        self.medida: dict | None = None
        self.medidor: Medidor | None = None
        self.caminhos: dict[str, str] = {}
        self.ampliadas: dict[str, object] = {}

        lay = QVBoxLayout(self)
        from ipe.ai import validacao as VAL
        if VAL.nao_validada(P.MODULO):
            lay.addWidget(VAL.rotulo(P.MODULO, self))
        self.lb_exame = QLabel("")
        self.lb_exame.setTextFormat(Qt.RichText)
        self.lb_exame.setWordWrap(True)
        lay.addWidget(self.lb_exame)
        self.barra = QProgressBar()
        self.barra.setRange(0, 0)
        self.barra.setVisible(False)
        lay.addWidget(self.barra)

        corrigir = QHBoxLayout()
        corrigir.addWidget(QLabel(tr("Corrigir (clique na imagem):")))
        self.grupo = QButtonGroup(self)
        self.pontos: dict[str, QRadioButton] = {}
        for k, nome in (("mamilo", "Mamilo"), ("peitoral_topo", "Peitoral — topo"),
                        ("peitoral_base", "Peitoral — base")):
            rb = QRadioButton(tr(nome))
            self.grupo.addButton(rb)
            corrigir.addWidget(rb)
            self.pontos[k] = rb
        self.pontos["mamilo"].setChecked(True)
        corrigir.addStretch(1)
        lay.addLayout(corrigir)

        grade = QGridLayout()
        self.quadros: dict[str, Quadro] = {}
        for n, k in enumerate(ORDEM):
            q = Quadro(k, self)
            q.clicado.connect(self._corrigir)
            q.trocar.connect(self._trocar)
            q.ampliar.connect(self._ampliar)
            q.incluir.connect(self._incluir)
            grade.addWidget(q, n // 2, n % 2)
            self.quadros[k] = q
        lay.addLayout(grade, 1)

        self.lb_regra = QLabel("")
        self.lb_regra.setWordWrap(True)
        self.lb_regra.setStyleSheet("color:gray")
        lay.addWidget(self.lb_regra)
        self.lb_estado = QLabel("")
        self.lb_estado.setStyleSheet("color:gray")
        lay.addWidget(self.lb_estado)

        botoes = QHBoxLayout()
        self.bt_medir = QPushButton(tr("Medir de novo"))
        self.bt_medir.clicked.connect(self.medir)
        self.bt_ok = QPushButton(tr("Conferido"))
        self.bt_ok.setToolTip(tr("Guarda o que está na tela (com as correções) como avaliação do médico. "
                                 "Não vai ao laudo."))
        self.bt_ok.clicked.connect(self.conferir)
        fechar = QPushButton(tr("Fechar"))
        fechar.clicked.connect(self.close)
        botoes.addWidget(self.bt_medir)
        botoes.addStretch(1)
        botoes.addWidget(self.bt_ok)
        botoes.addWidget(fechar)
        lay.addLayout(botoes)
        self.resize(860, 980)

        self.medida = P.guardada(self.repo, self.uid)
        if self.medida is None or self.medida.get("versao") != P.VERSAO:
            self.medir()
        else:
            self.mostrar()

    def medir(self) -> None:
        if self.medidor is not None and self.medidor.isRunning():
            return
        self.lb_estado.setText(tr("Procurando o peitoral e o mamilo nas incidências…"))
        self.barra.setVisible(True)
        self.bt_medir.setEnabled(False)
        self.bt_ok.setEnabled(False)
        self.medidor = Medidor(self.repo, self.uid, self)
        self.medidor.pronto.connect(self._medido)
        self.medidor.start()

    def _medido(self, uid: str, m, erro: str) -> None:
        self.barra.setVisible(False)
        self.bt_medir.setEnabled(True)
        self.bt_ok.setEnabled(True)
        if m is None:
            self.lb_estado.setText(tr("Não consegui medir: {}").format(erro))
            return
        self.medida = m
        self.mostrar()

    def _imagem(self, chave: str) -> dict | None:
        return P.avaliada(self.medida or {}, chave)

    def _trocar(self, chave: str, passo: int) -> None:
        if not self.medida:
            return
        ims = P.da_incidencia(self.medida.get("imagens") or [], chave)
        atual = self._imagem(chave)
        if len(ims) < 2 or atual is None:
            return
        i = next((n for n, im in enumerate(ims) if im is atual), len(ims) - 1)
        estado = self.medida.get("estado")
        self.medida = P.escolher(self.medida, chave, ims[(i + passo) % len(ims)].get("sop", ""))
        if estado:
            self.medida["estado"] = estado
        self.mostrar()

    def _incluir(self, chave: str, sim: bool) -> None:
        im = self._imagem(chave)
        if not self.medida or im is None:
            return
        estado = self.medida.get("estado")
        self.medida = P.excluir(self.medida, im.get("sop", ""), not sim)
        if estado:
            self.medida["estado"] = estado
        self.mostrar()

    def _ampliar(self, chave: str) -> None:
        im = self._imagem(chave)
        if im is None:
            return
        caminho = self.caminhos.get(im.get("sop", ""))
        if not caminho:
            return
        sop = im.get("sop", "")
        from ipe.ui import imagem_ampliada as A

        def atual() -> dict | None:
            return next((x for x in (self.medida or {}).get("imagens", []) if x.get("sop") == sop), None)

        def pintar(p, px) -> None:
            x = atual()
            if x is not None:
                marcas(p, x, px, d.visor.w, d.visor.h)

        def mouse(ferramenta, tipo, x, y) -> None:
            if ferramenta not in ("mamilo", "peitoral_topo", "peitoral_base") or tipo == "passa":
                return
            if tipo in ("aperta", "arrasta"):
                self._corrigir(sop, x, y, ferramenta, redesenhar=False)
            if tipo == "solta":
                self.mostrar()
                resumo()

        def resumo() -> None:
            x = atual()
            if x is None or d is None:
                return
            sinais = {True: "✓", False: "✗", None: "–"}
            d.avisar(f"PGMI {x.get('pgmi') or '?'} — " + "; ".join(
                f"{sinais[c['ok']]} {tr(c['nome'])}: {tr(c['valor'])}" for c in x.get("criterios") or []))
        d = None
        ferramentas = [("mamilo", "Mamilo", "Clique (ou arraste) onde está o mamilo"),
                       ("peitoral_topo", "Peitoral — topo", "Clique (ou arraste) no topo da borda do peitoral"),
                       ("peitoral_base", "Peitoral — base", "Clique (ou arraste) na base da borda do peitoral")]
        if im.get("incidencia") == "CC":
            ferramentas = ferramentas[:1]
        d = A.abrir(self, caminho, im.get("tipo", "2D"),
                    f"{tr(ROTULO.get(chave, chave))} — {tr('Posicionamento da mamografia')}", pintar, ferramentas,
                    mouse)
        if d is not None:
            resumo()
            self.ampliadas[sop] = d
            d.destroyed.connect(lambda *_: self.ampliadas.pop(sop, None))

    def mostrar(self) -> None:
        m = self.medida or {}
        if not self.caminhos:
            try:
                self.caminhos = {x["sop"]: x["caminho"] for x in P.imagens_do_exame(self.repo, self.uid)}
            except Exception:  # noqa: BLE001
                self.caminhos = {}
        for k, q in self.quadros.items():
            im = self._imagem(k)
            ims = P.da_incidencia(m.get("imagens") or [], k)
            n = next((i + 1 for i, x in enumerate(ims) if x is im), 1)
            q.mostrar(im, self.caminhos.get((im or {}).get("sop", "")), n, len(ims))
        for d in list(self.ampliadas.values()):
            try:
                d.atualizar()
            except RuntimeError:
                pass
        nota = m.get("pgmi") or ""
        cor = CORES_PGMI.get(nota, "gray")
        partes = [f"<b>{tr('Exame')}:</b> <b style='color:{cor}'>{nota or '?'}</b>"
                  + (f" ({tr(P.NOMES_PGMI[nota])})" if nota in P.NOMES_PGMI else "")]
        if m.get("tecnicos"):
            partes.append(f"<b>{tr('Técnico')}:</b> " + ", ".join(m["tecnicos"]))
        if m.get("aparelhos"):
            partes.append(f"<b>{tr('Aparelho')}:</b> " + ", ".join(m["aparelhos"]))
        if not m.get("imagens"):
            partes.append(tr("sem imagens MLO/CC"))
        self.lb_exame.setText(" · ".join(partes))
        self.lb_regra.setText(tr(m.get("regra") or P.REGRA_PGMI) + " " + tr(
            "Critérios provisórios (detecção clássica) até a validação. Não vai ao laudo."))
        est = m.get("estado") or "auto"
        self.lb_estado.setText({"auto": tr("Detecção automática, ainda não conferida."),
                                "aceito": tr("Conferido por {} sem correções.").format(m.get("revisor", "")),
                                "editado": tr("Conferido por {} com correções.").format(m.get("revisor", ""))
                                }.get(est, ""))

    def ponto(self) -> str:
        return next((k for k, rb in self.pontos.items() if rb.isChecked()), "mamilo")

    def _corrigir(self, sop: str, x: float, y: float, ponto: str = "", redesenhar: bool = True) -> None:
        if not self.medida:
            return
        chave = sop if sop in ORDEM else ""
        self.medida = P.mover_ponto(self.medida, "" if chave else sop, chave, ponto or self.ponto(), (x, y))
        self.medida["estado"] = "editado"
        if redesenhar:
            self.mostrar()
        else:
            for d in list(self.ampliadas.values()):
                try:
                    d.atualizar()
                except RuntimeError:
                    pass

    def conferir(self) -> bool:
        if not self.medida:
            return False
        corrigido = any((i.get("det") or {}).get("corrigidos") for i in self.medida.get("imagens", []))
        estado = "editado" if corrigido else "aceito"
        try:
            P.guardar(self.repo, self.uid, self.medida, estado, self.usuario)
        except Exception as e:  # noqa: BLE001
            self.lb_estado.setText(tr("Não gravei: {}").format(e))
            return False
        self.medida = P.guardada(self.repo, self.uid) or self.medida
        self.mostrar()
        return True

    def closeEvent(self, event) -> None:  # noqa: D102, N802
        if self.medidor is not None and self.medidor.isRunning():
            self.medidor.stop.set()
            self.medidor.wait(5000)
        super().closeEvent(event)


def abrir(tab, parent=None):
    d = PosicionamentoJanela(tab, parent or tab)
    tab._posicionamento = d
    d.show()
    return d
