"""0.100.154: a barra inferior da janela principal. À esquerda o sinal da rede (ou a mensagem do momento), no meio
o usuário, à direita só um ⓘ: com o mouse em cima, sobe uma lista empilhada com o resto (nó DICOM, servidor,
impressora, API, memória, cache e o aviso de uso não diagnóstico). O selo das tarefas de IA e o aviso de
administrador do Windows, que pedem atenção, ficam na barra."""
from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ipe.core.i18n import tr

SEP_REDE = "  ·  "
SEP_MEMORIA = "   ·   "


def _par(pedaco: str) -> tuple[str, str]:
    """Um pedaço do texto da barra antiga -> (rótulo, valor)."""
    p = pedaco.strip()
    if p.startswith("cliente de "):
        return "Servidor", p[len("cliente de "):]
    m = re.match(r"^(servidor central|API)\s+(:\d+)$", p, re.I)
    if m:
        return ("Servidor central" if m.group(1).lower().startswith("servidor") else "API"), m.group(2)
    m = re.match(r"^(\d+) transferência\(s\)$", p)
    if m:
        return "Transferências", m.group(1)
    if ": " in p:
        a, b = p.split(": ", 1)
        return a.strip(), b.strip()
    return p, ""


def montar_itens(net_texto: str, memoria_texto: str, aviso: str = "") -> list[list[tuple[str, str]]]:
    """As seções da lista: [rede], [memória], [aviso]. Cada linha é (rótulo, valor)."""
    rede = [_par(x) for x in (net_texto or "").split(SEP_REDE) if x.strip()]
    mem = [_par(x) for x in (memoria_texto or "").split(SEP_MEMORIA) if x.strip()]
    secoes = [s for s in (rede, mem) if s]
    if aviso:
        secoes.append([(aviso, "")])
    return secoes


class _Lista(QFrame):
    """A lista flutuante (não rouba o foco nem o mouse)."""

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet("QFrame { background:#2a3038; border:1px solid #4a5460; border-radius:6px; }"
                           "QLabel { border:none; background:transparent; color:#d7dce2; }")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(14, 8, 14, 8)
        self._lay.setSpacing(2)

    def encher(self, secoes: list[list[tuple[str, str]]]) -> None:
        while self._lay.count():
            it = self._lay.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        for n, sec in enumerate(secoes):
            if n:
                linha = QFrame()
                linha.setFixedHeight(1)
                linha.setStyleSheet("background:#424a55; border:none;")
                self._lay.addWidget(linha)
            for rot, val in sec:
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 1, 0, 1)
                a = QLabel(tr(rot))
                if val:
                    a.setStyleSheet("color:#f0a028; font-weight:600;")
                    a.setMinimumWidth(150)
                    h.addWidget(a)
                    b = QLabel(val)
                    b.setTextInteractionFlags(Qt.NoTextInteraction)
                    h.addWidget(b, 1)
                else:
                    a.setStyleSheet("font-style:italic;")
                    h.addWidget(a)
                self._lay.addWidget(w)
        self.adjustSize()


class _Selo(QLabel):
    """O ⓘ da direita: o mouse em cima abre a lista."""

    def __init__(self, barra: "BarraInferior"):
        super().__init__("ⓘ ▴")
        self.barra = barra
        self.setCursor(Qt.PointingHandCursor)
        self.setContentsMargins(6, 0, 6, 0)
        self.setToolTip("")

    def enterEvent(self, e) -> None:  # noqa: N802
        self.barra.abrir_lista()

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.barra.fechar_lista()


class BarraInferior(QWidget):
    def __init__(self, janela, user_label: QLabel, ia_label: QWidget, extras: list[QWidget] | None = None):
        super().__init__()
        self.janela = janela
        self.aviso = ""
        self._lista: _Lista | None = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        # esquerda: o sinal da rede; a mensagem passageira (statusBar().showMessage) toma o lugar dele
        self.esq = QWidget()
        el = QHBoxLayout(self.esq)
        el.setContentsMargins(0, 0, 0, 0)
        self.slot_sinal = QHBoxLayout()
        self.slot_sinal.setContentsMargins(0, 0, 0, 0)
        el.addLayout(self.slot_sinal)
        self.msg = QLabel()
        self.msg.setVisible(False)
        self.msg.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)     # texto longo não alarga a janela
        el.addWidget(self.msg, 1)
        el.addStretch(1)
        lay.addWidget(self.esq, 1)
        lay.addWidget(user_label, 0, Qt.AlignCenter)
        self.dir = QWidget()
        dl = QHBoxLayout(self.dir)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addStretch(1)
        dl.addWidget(ia_label)
        for w in extras or []:
            dl.addWidget(w)
        self.selo = _Selo(self)
        dl.addWidget(self.selo)
        lay.addWidget(self.dir, 1)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._renovar)

    # ------------------------------------------------------------------ esquerda
    def colocar_sinal(self, sinal: QWidget) -> None:
        self.slot_sinal.addWidget(sinal)

    def mensagem(self, texto: str) -> None:
        """Ligada ao messageChanged da barra: o texto passageiro esconde o sinal; vazio, o sinal volta."""
        self.msg.setText(texto or "")
        self.msg.setVisible(bool(texto))
        for i in range(self.slot_sinal.count()):
            w = self.slot_sinal.itemAt(i).widget()
            if w is not None:
                w.setVisible(not texto)

    # ------------------------------------------------------------------ lista
    def _secoes(self) -> list[list[tuple[str, str]]]:
        j = self.janela
        return montar_itens(j.net_label.text(), j.cache_label.text(), self.aviso)

    def _renovar(self) -> None:
        if self._lista is not None and self._lista.isVisible():
            self._lista.encher(self._secoes())
            self._posicionar()

    def _posicionar(self) -> None:
        l = self._lista
        if l is None:
            return
        canto = self.selo.mapToGlobal(QPoint(self.selo.width(), 0))
        l.move(canto.x() - l.width(), canto.y() - l.height() - 4)

    def abrir_lista(self) -> None:
        if self._lista is None:
            self._lista = _Lista()
        self._lista.encher(self._secoes())
        self._posicionar()
        self._lista.show()
        self.selo.setText("ⓘ ▾")
        self._timer.start()

    def fechar_lista(self) -> None:
        try:
            self._timer.stop()
            if self._lista is not None:
                self._lista.hide()
            self.selo.setText("ⓘ ▴")
        except RuntimeError:            # a janela já está sendo destruída
            pass

    def event(self, e) -> bool:  # noqa: A003
        if e.type() in (QEvent.Hide, QEvent.Close):
            self.fechar_lista()
        return super().event(e)
