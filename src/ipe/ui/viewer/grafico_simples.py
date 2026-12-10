"""Gráfico de linhas simples desenhado com QPainter (0.100.183): curvas da perfusão, do fluxo e do ECG resumido.
Sem dependência nova; o gráfico grande da dinâmica continua o dele."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen


def desenhar(curvas: list[tuple[str, np.ndarray, np.ndarray, QColor]], largura: int = 520, altura: int = 260,
             titulo_x: str = "", titulo_y: str = "", fundo: QColor = QColor(20, 20, 20)) -> QImage:
    """`curvas`: (rótulo, x, y, cor). Devolve a imagem do gráfico com eixos, grade e legenda."""
    img = QImage(largura, altura, QImage.Format_RGB32)
    img.fill(fundo)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    try:
        f = QFont()
        f.setPointSizeF(8.5)
        p.setFont(f)
        m_esq, m_dir, m_cima, m_baixo = 52, 12, 22, 34
        area = QRectF(m_esq, m_cima, largura - m_esq - m_dir, altura - m_cima - m_baixo)
        xs = [np.asarray(x, float) for _r, x, _y, _c in curvas if len(x)]
        ys = [np.asarray(y, float)[np.isfinite(y)] for _r, _x, y, _c in curvas if len(y)]
        if not xs or not any(len(y) for y in ys):
            p.setPen(QColor(150, 150, 150))
            p.drawText(area, Qt.AlignCenter, "sem dados")
            return img
        x0, x1 = min(float(x.min()) for x in xs), max(float(x.max()) for x in xs)
        y0 = min(float(y.min()) for y in ys if len(y))
        y1 = max(float(y.max()) for y in ys if len(y))
        if y0 > 0:
            y0 = 0.0
        if x1 <= x0:
            x1 = x0 + 1
        if y1 <= y0:
            y1 = y0 + 1
        pad = (y1 - y0) * 0.06
        y0, y1 = y0 - pad * (y0 < 0), y1 + pad

        def P(x, y):
            return QPointF(area.left() + (x - x0) / (x1 - x0) * area.width(),
                           area.bottom() - (y - y0) / (y1 - y0) * area.height())
        p.setPen(QPen(QColor(60, 60, 60), 1))
        for k in range(5):
            yy = y0 + (y1 - y0) * k / 4
            p.drawLine(P(x0, yy), P(x1, yy))
            p.setPen(QColor(150, 150, 150))
            p.drawText(QRectF(0, P(x0, yy).y() - 8, m_esq - 4, 16), Qt.AlignRight | Qt.AlignVCenter, f"{yy:.3g}")
            p.setPen(QPen(QColor(60, 60, 60), 1))
        for k in range(6):
            xx = x0 + (x1 - x0) * k / 5
            p.setPen(QColor(150, 150, 150))
            p.drawText(QRectF(P(xx, y0).x() - 30, area.bottom() + 2, 60, 14), Qt.AlignHCenter, f"{xx:.3g}")
        p.setPen(QPen(QColor(120, 120, 120), 1))
        p.drawRect(area)
        if titulo_x:
            p.drawText(QRectF(m_esq, altura - 16, area.width(), 14), Qt.AlignHCenter, titulo_x)
        if titulo_y:
            p.drawText(QRectF(4, 2, largura - 8, 16), Qt.AlignLeft, titulo_y)
        leg_x = area.right() - 8
        for k, (rot, x, y, cor) in enumerate(curvas):
            x, y = np.asarray(x, float), np.asarray(y, float)
            p.setPen(QPen(cor, 2))
            ultimo = None
            for a, b in zip(x, y):
                if not np.isfinite(b):
                    ultimo = None
                    continue
                q = P(a, b)
                if ultimo is not None:
                    p.drawLine(ultimo, q)
                ultimo = q
            if rot:
                w = p.fontMetrics().horizontalAdvance(rot)
                p.drawText(QPointF(leg_x - w, m_cima + 14 + 13 * k), rot)
    finally:
        p.end()
    return img
