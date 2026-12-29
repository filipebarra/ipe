"""Uma imagem só, grande, nas janelas de conferência das IAs da mama (0.100.198): densidade, calcificação vascular e
posicionamento. Duplo clique na prévia abre aqui.

Ferramentas (botões em cima; também sem trocar de ferramenta): zoom (rodinha), mover (botão do meio), janela
(botão direito), lupa e, no posicionamento, corrigir o ponto. Duplo clique ajusta a imagem na tela. As marcas da IA
podem ser escondidas.

A janela trabalha nos valores da imagem como a tela do Ipê mostra (LUT/janela do arquivo), em ponto flutuante: a
janela de saída é a do arquivo; "Janela do arquivo" volta a ela.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ipe.core.i18n import tr

log = logging.getLogger(__name__)

LUPA_RAIO = 120          # pixels da tela
LUPA_AUMENTO = 3.0
ZOOM_MIN, ZOOM_MAX = 0.02, 16.0
GRANDE = 4_000_000       # acima disso, a janela se recalcula numa cópia reduzida enquanto arrasta


# ------------------------------------------------------------------ dados
def valores_de_tela(ds, tipo: str = "2D") -> np.ndarray:
    """A imagem em 0–1 (float32), como a tela mostra: janela/LUT do arquivo, tecido claro. Tomossíntese: MIP de
    alguns cortes do terço central, como no posicionamento."""
    from ipe.imaging import density as D
    from ipe.imaging.mammo import display_values
    if tipo == "tomo" or int(getattr(ds, "NumberOfFrames", 1) or 1) > 1:
        from pydicom.pixels import pixel_array
        n = int(getattr(ds, "NumberOfFrames", 1) or 1)
        idx = sorted({int(round(n * f)) for f in np.linspace(0.35, 0.65, 5)} & set(range(n))) or [0]
        bruto = None
        for i in idx:
            q = pixel_array(ds, index=i).astype(np.float32)
            bruto = q if bruto is None else np.maximum(bruto, q)
    else:
        bruto = ds.pixel_array
    if getattr(bruto, "ndim", 0) != 2:
        raise ValueError(tr("só imagem 2D"))
    mono1 = str(getattr(ds, "PhotometricInterpretation", "")) == "MONOCHROME1"
    try:
        a = display_values(D._na_janela(ds, bruto), mono1).astype(np.float32)
    except Exception:  # noqa: BLE001 - sem janela no arquivo: estica entre os percentis
        a = bruto.astype(np.float32)
        lo, hi = np.percentile(a, (1, 99.5))
        a = np.clip((a - lo) / max(float(hi - lo), 1e-6), 0, 1)
        if mono1:
            a = 1 - a
    lo, hi = float(np.min(a)), float(np.max(a))
    if hi <= lo:
        return np.zeros(a.shape, np.float32)
    a -= lo
    a *= 1.0 / (hi - lo)
    return a


def ler(caminho: str, tipo: str = "2D") -> np.ndarray:
    import pydicom
    return valores_de_tela(pydicom.dcmread(caminho, force=True), tipo)


def na_janela(a: np.ndarray, centro: float, largura: float) -> np.ndarray:
    largura = max(largura, 1e-4)
    lo = centro - largura / 2
    out = (a - lo) * (255.0 / largura)
    np.clip(out, 0, 255, out=out)
    return out.astype(np.uint8)


# ------------------------------------------------------------------ o visor
class VisorImagem(QWidget):
    """Mostra um array 0–1 com zoom, mover, janela, lupa e (opcional) marcar um ponto."""

    evento = Signal(str, str, float, float)   # ferramenta da janela que chamou, "aperta"/"arrasta"/"solta"/"passa", x, y
    mudou = Signal()                        # zoom ou janela: para a legenda

    PROPRIAS = ("zoom", "mover", "janela", "lupa")

    def __init__(self, dados: np.ndarray, marcas: Callable | None = None, parent=None) -> None:
        super().__init__(parent)
        self.dados = np.asarray(dados, np.float32)
        self.h, self.w = self.dados.shape
        self.marcas = marcas                      # marcas(painter, px): painter nas coordenadas da imagem
        self.com_marcas = True
        self.ferramenta = "mover"
        self.centro_j, self.largura_j = 0.5, 1.0
        self.zoom = 1.0
        self.meio = QPointF(self.w / 2, self.h / 2)       # o ponto da imagem no meio da tela
        self._img: QImage | None = None
        self._buf = None
        self._reduzida = self.dados[::2, ::2] if self.dados.size > GRANDE else None
        self._arrasto: tuple | None = None
        self._lupa: QPointF | None = None
        self._ajustado = False
        self.setMouseTracking(True)
        self.setMinimumSize(320, 320)
        self.setStyleSheet("background:black")
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self._refazer_imagem()

    # ---- janela
    def _refazer_imagem(self, rapida: bool = False) -> None:
        a = self._reduzida if (rapida and self._reduzida is not None) else self.dados
        self._buf = np.ascontiguousarray(na_janela(a, self.centro_j, self.largura_j))
        h, w = self._buf.shape
        self._img = QImage(self._buf.data, w, h, w, QImage.Format_Grayscale8)
        self._img_escala = self.w / w
        self.update()
        self.mudou.emit()

    def janela_original(self) -> None:
        self.centro_j, self.largura_j = 0.5, 1.0
        self._refazer_imagem()

    # ---- geometria
    def ajustar(self) -> None:
        if self.width() < 10 or self.height() < 10:
            return
        self.zoom = min(self.width() / self.w, self.height() / self.h) * 0.98
        self.meio = QPointF(self.w / 2, self.h / 2)
        self._ajustado = True
        self.update()
        self.mudou.emit()

    def para_imagem(self, p: QPointF) -> QPointF:
        return QPointF(self.meio.x() + (p.x() - self.width() / 2) / self.zoom,
                       self.meio.y() + (p.y() - self.height() / 2) / self.zoom)

    def _transformar(self, p: QPainter, zoom: float, meio: QPointF, tela: QPointF) -> None:
        p.translate(tela)
        p.scale(zoom, zoom)
        p.translate(-meio.x(), -meio.y())

    def zoom_em(self, fator: float, tela: QPointF | None = None) -> None:
        tela = tela if tela is not None else QPointF(self.width() / 2, self.height() / 2)
        antes = self.para_imagem(tela)
        self.zoom = float(min(ZOOM_MAX, max(ZOOM_MIN, self.zoom * fator)))
        depois = self.para_imagem(tela)
        self.meio += antes - depois
        self.update()
        self.mudou.emit()

    def resizeEvent(self, ev) -> None:  # noqa: D102, N802
        super().resizeEvent(ev)
        if not self._ajustado:
            self.ajustar()

    # ---- desenho
    def _pintar(self, p: QPainter, zoom: float, meio: QPointF, tela: QPointF) -> None:
        p.save()
        self._transformar(p, zoom, meio, tela)
        p.setRenderHint(QPainter.SmoothPixmapTransform, zoom < 2)
        if self._img is not None:
            p.drawImage(QRectF(0, 0, self.w, self.h), self._img)
        if self.marcas is not None and self.com_marcas:
            p.setRenderHint(QPainter.Antialiasing)
            try:
                self.marcas(p, 1.0 / zoom)
            except Exception:  # noqa: BLE001
                log.debug("marcas da imagem ampliada", exc_info=True)
        p.restore()

    def paintEvent(self, ev) -> None:  # noqa: D102, N802
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.black)
        meio_tela = QPointF(self.width() / 2, self.height() / 2)
        self._pintar(p, self.zoom, self.meio, meio_tela)
        if self._lupa is not None:
            c = self._lupa
            caminho = QPainterPath()
            caminho.addEllipse(c, LUPA_RAIO, LUPA_RAIO)
            p.save()
            p.setClipPath(caminho)
            p.fillRect(QRectF(c.x() - LUPA_RAIO, c.y() - LUPA_RAIO, 2 * LUPA_RAIO, 2 * LUPA_RAIO), Qt.black)
            self._pintar(p, self.zoom * LUPA_AUMENTO, self.para_imagem(c), c)
            p.restore()
            pe = QPen(QColor("#ffd400"))
            pe.setWidthF(2)
            p.setPen(pe)
            p.setRenderHint(QPainter.Antialiasing)
            p.drawEllipse(c, LUPA_RAIO, LUPA_RAIO)
        p.end()

    # ---- mouse
    def _ferramenta_do_botao(self, botao) -> str:
        if botao == Qt.MiddleButton:
            return "mover"
        if botao == Qt.RightButton:
            return "janela"
        return self.ferramenta

    def mousePressEvent(self, ev) -> None:  # noqa: D102, N802
        pos = ev.position()
        f = self._ferramenta_do_botao(ev.button())
        if f not in self.PROPRIAS:
            q = self.para_imagem(pos)
            self._arrasto = (f, pos, QPointF(self.meio), self.zoom, self.centro_j, self.largura_j)
            if 0 <= q.x() < self.w and 0 <= q.y() < self.h:
                self.evento.emit(f, "aperta", float(q.x()), float(q.y()))
            self.update()
            return
        if f == "lupa":
            self._lupa = pos
            self.setCursor(Qt.BlankCursor)
            self.update()
        self._arrasto = (f, pos, QPointF(self.meio), self.zoom, self.centro_j, self.largura_j)

    def mouseMoveEvent(self, ev) -> None:  # noqa: D102, N802
        pos = ev.position()
        if self._arrasto is None:
            if self.ferramenta not in self.PROPRIAS:
                q = self.para_imagem(pos)
                self.evento.emit(self.ferramenta, "passa", float(q.x()), float(q.y()))
                self.update()
            return
        f, p0, meio0, zoom0, c0, l0 = self._arrasto
        d = pos - p0
        if f not in self.PROPRIAS:
            q = self.para_imagem(pos)
            self.evento.emit(f, "arrasta", float(q.x()), float(q.y()))
            self.update()
        elif f == "mover":
            self.meio = meio0 - d / self.zoom
            self.update()
        elif f == "zoom":
            self.zoom = float(min(ZOOM_MAX, max(ZOOM_MIN, zoom0 * (1.01 ** (-d.y())))))
            self.update()
            self.mudou.emit()
        elif f == "janela":
            self.largura_j = float(max(0.002, l0 * (1.005 ** d.x())))
            self.centro_j = float(c0 - d.y() * 0.002)
            self._refazer_imagem(rapida=True)
        elif f == "lupa":
            self._lupa = pos
            self.update()

    def mouseReleaseEvent(self, ev) -> None:  # noqa: D102, N802
        if self._arrasto is not None and self._arrasto[0] not in self.PROPRIAS:
            q = self.para_imagem(ev.position())
            self.evento.emit(self._arrasto[0], "solta", float(q.x()), float(q.y()))
            self.update()
        if self._arrasto is not None and self._arrasto[0] == "janela" and self._reduzida is not None:
            self._refazer_imagem()
        self._arrasto = None
        if self._lupa is not None:
            self._lupa = None
            self.unsetCursor()
            self.update()

    def mouseDoubleClickEvent(self, ev) -> None:  # noqa: D102, N802
        if self.ferramenta in self.PROPRIAS:
            self.ajustar()
        else:                                   # nas ferramentas da janela, o 2º clique é um clique
            self.mousePressEvent(ev)

    def wheelEvent(self, ev) -> None:  # noqa: D102, N802
        dy = ev.angleDelta().y()
        if dy:
            self.zoom_em(1.15 if dy > 0 else 1 / 1.15, ev.position())
        ev.accept()

    def keyPressEvent(self, ev) -> None:  # noqa: D102, N802
        k = ev.key()
        if k in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom_em(1.25)
        elif k == Qt.Key_Minus:
            self.zoom_em(0.8)
        elif k == Qt.Key_0:
            self.ajustar()
        else:
            super().keyPressEvent(ev)


# ------------------------------------------------------------------ a janela
class ImagemAmpliada(QDialog):
    """`marcas(painter, px)` desenha por cima, nas coordenadas da imagem (px = pixels da imagem por pixel da tela,
    para tamanhos de traço e de letra). `ferramentas` = [(chave, nome, dica), ...] da janela que chamou (corrigir
    pontos, editar marcações); `ao_mouse(ferramenta, "aperta"/"arrasta"/"solta"/"passa", x, y)` recebe o mouse
    delas, em pixels da imagem."""

    def __init__(self, dados: np.ndarray, titulo: str = "", marcas: Callable | None = None,
                 ferramentas: list | None = None, ao_mouse: Callable | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo or tr("Imagem"))
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.aviso = ""
        self.visor = VisorImagem(dados, marcas, self)
        lay = QVBoxLayout(self)
        barra = QHBoxLayout()
        voltar = QPushButton("⊞ " + tr("Voltar às 4 imagens"))
        voltar.setToolTip(tr("Fecha a imagem grande e volta à janela com as quatro incidências"))
        voltar.clicked.connect(self.voltar)
        barra.addWidget(voltar)
        barra.addSpacing(12)
        self.grupo = QButtonGroup(self)
        self.botoes: dict[str, QToolButton] = {}
        nomes = [("mover", "Mover imagem", "Arrastar com o botão esquerdo (também com o botão do meio, em qualquer ferramenta)"),
                 ("zoom", "Zoom", "Arrastar para cima e para baixo (também com a rodinha; +, − e 0 no teclado)"),
                 ("janela", "Janela", "Arrastar: para os lados muda a largura, para cima e para baixo o centro "
                                      "(também com o botão direito, em qualquer ferramenta)"),
                 ("lupa", "Lupa", "Segure o botão esquerdo sobre a região")]
        for n, (chave, nome, dica) in enumerate(nomes + list(ferramentas or [])):
            if n == len(nomes):
                barra.addSpacing(12)
            b = QToolButton()
            b.setText(tr(nome))
            b.setToolTip(tr(dica))
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            self.grupo.addButton(b)
            barra.addWidget(b)
            b.toggled.connect(lambda sim, k=chave: sim and self.usar(k))
            self.botoes[chave] = b
        self.barra = barra
        barra.addSpacing(12)
        ajustar = QPushButton(tr("Ajustar"))
        ajustar.setToolTip(tr("A imagem inteira na tela (ou duplo clique)"))
        ajustar.clicked.connect(self.visor.ajustar)
        barra.addWidget(ajustar)
        orig = QPushButton(tr("Janela do arquivo"))
        orig.clicked.connect(self.visor.janela_original)
        barra.addWidget(orig)
        if marcas is not None:
            self.cb_marcas = QCheckBox(tr("Marcas da IA"))
            self.cb_marcas.setChecked(True)
            self.cb_marcas.toggled.connect(self._marcas)
            barra.addWidget(self.cb_marcas)
        self._fim_da_barra = barra.count()
        barra.addStretch(1)
        lay.addLayout(barra)
        lay.addWidget(self.visor, 1)
        self.legenda = QLabel("")
        self.legenda.setStyleSheet("color:gray")
        self.legenda.setWordWrap(True)
        lay.addWidget(self.legenda)
        if ao_mouse is not None:
            self.visor.evento.connect(ao_mouse)
        self.visor.mudou.connect(self._legenda)
        self.botoes["mover"].setChecked(True)
        tela = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        self.resize(int(tela.width() * 0.6), int(tela.height() * 0.9))
        self.visor.setFocus()

    def acrescentar(self, w: QWidget) -> None:
        """Um botão da janela que chamou (desfazer…), antes do espaço do fim."""
        self.barra.insertWidget(self._fim_da_barra, w)
        self._fim_da_barra += 1

    def voltar(self) -> None:
        pai = self.parent()
        self.close()
        if pai is not None:
            pai.raise_()
            pai.activateWindow()

    def usar(self, ferramenta: str) -> None:
        self.visor.ferramenta = ferramenta
        cursor = {"mover": Qt.OpenHandCursor, "zoom": Qt.SizeVerCursor, "janela": Qt.SizeAllCursor,
                  "lupa": Qt.CrossCursor}.get(ferramenta, Qt.CrossCursor)
        self.visor.setCursor(QCursor(cursor))
        self.botoes[ferramenta].setChecked(True)
        self._legenda()

    def _marcas(self, sim: bool) -> None:
        self.visor.com_marcas = sim
        self.visor.update()

    def _legenda(self) -> None:
        v = self.visor
        b = self.botoes.get(v.ferramenta)
        dica = b.toolTip() if b is not None and v.ferramenta not in VisorImagem.PROPRIAS else ""
        self.legenda.setText(" · ".join(x for x in (
            self.aviso, dica,
            tr("Zoom {}% · janela: centro {}, largura {}").format(
                round(v.zoom * 100), f"{v.centro_j:.2f}", f"{v.largura_j:.2f}"),
            tr("rodinha: zoom · botão do meio: mover · botão direito: janela · duplo clique: ajustar")) if x))

    def avisar(self, texto: str) -> None:
        self.aviso = texto
        self._legenda()

    def atualizar(self) -> None:
        self.visor.update()


def abrir(parent, caminho: str, tipo: str = "2D", titulo: str = "", marcas: Callable | None = None,
          ferramentas: list | None = None, ao_mouse: Callable | None = None, dados: np.ndarray | None = None):
    """Lê o arquivo e abre a janela (não modal). Devolve a janela, ou None com o erro já no log."""
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        if dados is None:
            dados = ler(caminho, tipo)
    except Exception:  # noqa: BLE001
        log.warning("imagem ampliada: %s", caminho, exc_info=True)
        return None
    finally:
        QApplication.restoreOverrideCursor()
    d = ImagemAmpliada(dados, titulo, marcas, ferramentas, ao_mouse, parent)
    d.show()
    return d


def caneta(cor: str, largura: float, px: float) -> QPen:
    """Traço com a mesma largura na tela em qualquer zoom (px = pixels da imagem por pixel da tela)."""
    pe = QPen(QColor(cor))
    pe.setWidthF(largura * px)
    return pe
