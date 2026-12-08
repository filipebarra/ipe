"""Ferramentas de apresentação (0.100.178): laser, traço e seta que somem sozinhos.

Pedido dele (08/12/2026), a partir do manual do MedDream ("Presenter tools"): para reunião, aula e caso de ensino.
Nada disso vira medida nem vai para o banco: o desenho vive alguns segundos na tela e some.

- **laser**: enquanto o botão está apertado, um ponto vermelho brilhante segue o mouse, com um rastro curto;
- **traço**: desenho livre que fica alguns segundos e depois desbota;
- **seta**: arraste da cauda até a ponta; também desbota.

Os pontos ficam em pixels da imagem, então acompanham o zoom e o pan. A cor (5 opções) é uma preferência.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QRadialGradient

FERRAMENTAS = ("laser", "traco", "seta_temp")
CORES = {"vermelho": (255, 50, 50), "amarelo": (255, 225, 40), "verde": (60, 230, 90),
         "azul": (70, 170, 255), "branco": (255, 255, 255)}
NOMES_COR = {"vermelho": "Vermelho", "amarelo": "Amarelo", "verde": "Verde", "azul": "Azul", "branco": "Branco"}
COR_PADRAO = "vermelho"
FICA_S = 3.0          # quanto tempo o traço e a seta ficam inteiros depois de soltar
DESBOTA_S = 1.0       # e quanto tempo levam para sumir
RASTRO_S = 0.35       # comprimento do rastro do laser, em segundos


def cor_atual(settings) -> str:
    c = settings.get("apresentacao.cor", COR_PADRAO) if settings is not None else COR_PADRAO
    return c if c in CORES else COR_PADRAO


def opacidade(item: dict, agora: float) -> float:
    """1 enquanto desenha e nos primeiros segundos; depois cai até 0."""
    fim = item.get("fim")
    if fim is None:
        return 1.0
    dura = RASTRO_S if item["tipo"] == "laser" else FICA_S
    t = agora - fim - dura
    if t <= 0:
        return 1.0
    return max(0.0, 1.0 - t / (DESBOTA_S if item["tipo"] != "laser" else 0.25))


class ApresentacaoMixin:
    """Mistura no Viewport. Estado: `self._efemeros` (lista de dicts) e um QTimer que repinta enquanto há algo."""

    def _ap_iniciar(self) -> None:
        if not hasattr(self, "_efemeros"):
            self._efemeros: list[dict] = []
            self._ap_timer = QTimer(self)
            self._ap_timer.setInterval(33)
            self._ap_timer.timeout.connect(self._ap_tique)

    def _ap_tique(self) -> None:
        agora = time.monotonic()
        self._efemeros = [i for i in self._efemeros if opacidade(i, agora) > 0 or i.get("fim") is None]
        if not self._efemeros:
            self._ap_timer.stop()
        self.update()

    def ap_press(self, tool: str, pos: QPointF) -> None:
        self._ap_iniciar()
        ip = self.widget_to_image(pos)
        item = {"tipo": {"laser": "laser", "traco": "traco", "seta_temp": "seta"}[tool],
                "pts": [(ip.x(), ip.y(), time.monotonic())], "cor": cor_atual(self.settings), "fim": None}
        self._efemeros.append(item)
        if tool == "laser":
            self.setCursor(Qt.BlankCursor)
        self._ap_timer.start()
        self.update()

    def ap_move(self, pos: QPointF) -> None:
        if not getattr(self, "_efemeros", None):
            return
        item = self._efemeros[-1]
        if item.get("fim") is not None:
            return
        ip = self.widget_to_image(pos)
        ponto = (ip.x(), ip.y(), time.monotonic())
        if item["tipo"] == "seta":
            item["pts"] = [item["pts"][0], ponto]
        else:
            item["pts"].append(ponto)
        self.update()

    def ap_release(self, pos: QPointF) -> None:
        if not getattr(self, "_efemeros", None):
            return
        self.ap_move(pos)
        item = self._efemeros[-1]
        item["fim"] = time.monotonic()
        if item["tipo"] == "laser":
            self.setCursor(Qt.ArrowCursor)
        self.update()

    def ap_limpar(self) -> None:
        if getattr(self, "_efemeros", None):
            self._efemeros.clear()
            self.update()

    def _draw_apresentacao(self, p: QPainter) -> None:
        itens = getattr(self, "_efemeros", None)
        if not itens:
            return
        agora = time.monotonic()
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        for it in itens:
            a = opacidade(it, agora)
            if a <= 0:
                continue
            r, g, b = CORES.get(it["cor"], CORES[COR_PADRAO])
            pts = it["pts"]
            if it["tipo"] == "laser":
                # rastro: só os pontos dos últimos RASTRO_S segundos, afinando
                ref = agora if it.get("fim") is None else it["fim"]
                rastro = [q for q in pts if ref - q[2] <= RASTRO_S]
                w = [self.image_to_widget(QPointF(x, y)) for x, y, _t in rastro]
                for k in range(1, len(w)):
                    f = k / len(w)
                    p.setPen(QPen(QColor(r, g, b, int(160 * f * a)), 2 + 5 * f, Qt.SolidLine, Qt.RoundCap))
                    p.drawLine(w[k - 1], w[k])
                if w:
                    c = w[-1]
                    grad = QRadialGradient(c, 16)
                    grad.setColorAt(0.0, QColor(255, 255, 255, int(255 * a)))
                    grad.setColorAt(0.25, QColor(r, g, b, int(240 * a)))
                    grad.setColorAt(1.0, QColor(r, g, b, 0))
                    p.setPen(Qt.NoPen)
                    p.setBrush(grad)
                    p.drawEllipse(c, 16, 16)
                continue
            w = [self.image_to_widget(QPointF(x, y)) for x, y, _t in pts]
            p.setPen(QPen(QColor(r, g, b, int(255 * a)), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            if it["tipo"] == "traco" and len(w) > 1:
                p.drawPolyline(QPolygonF(w))
            elif it["tipo"] == "seta" and len(w) == 2 and (w[1] - w[0]).manhattanLength() > 3:
                cauda, ponta = w
                p.drawLine(cauda, ponta)
                d = ponta - cauda
                n = max((d.x() ** 2 + d.y() ** 2) ** 0.5, 1e-6)
                ux, uy = d.x() / n, d.y() / n
                tam = 18
                esq = QPointF(ponta.x() - tam * ux + tam * 0.5 * uy, ponta.y() - tam * uy - tam * 0.5 * ux)
                dir_ = QPointF(ponta.x() - tam * ux - tam * 0.5 * uy, ponta.y() - tam * uy + tam * 0.5 * ux)
                p.setBrush(QColor(r, g, b, int(255 * a)))
                p.drawPolygon(QPolygonF([ponta, esq, dir_]))
        p.restore()
