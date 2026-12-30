from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _draw(name: str, p: QPainter) -> None:
    # All icons are drawn on a 24x24 logical canvas.
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = p.pen()
    w = max(1.5, pen.widthF())
    pen.setWidthF(1.8 if w <= 2.2 else w)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "logo":
        path = QPainterPath()
        for i in range(6):
            angle = math.radians(60 * i - 30)
            x, y = 12 + 9.2 * math.cos(angle), 12 + 9.2 * math.sin(angle)
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
        for cx, cy in ((12, 8), (8, 14.6), (16, 14.6)):
            p.drawEllipse(QPointF(cx, cy), 1.3, 1.3)
    elif name == "network":
        p.drawLine(QPointF(11, 7), QPointF(6.5, 15))
        p.drawLine(QPointF(13, 7), QPointF(17.5, 15))
        p.drawLine(QPointF(7.5, 17), QPointF(16.5, 17))
        for cx, cy in ((12, 5.5), (5.5, 16.5), (18.5, 16.5)):
            p.drawEllipse(QPointF(cx, cy), 2.2, 2.2)
    elif name == "peers":
        p.drawEllipse(QPointF(9, 8), 3, 3)
        p.drawArc(QRectF(3.5, 13, 11, 8), 15 * 16, 150 * 16)
        p.drawEllipse(QPointF(16.5, 9), 2.4, 2.4)
        p.drawArc(QRectF(12.5, 14, 8.5, 6.5), 10 * 16, 155 * 16)
    elif name == "refresh":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 40 * 16, 280 * 16)
        p.drawLine(QPointF(18.5, 3.8), QPointF(19.3, 8.2))
        p.drawLine(QPointF(15, 7.3), QPointF(19.3, 8.2))
    elif name == "plus":
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == "search":
        p.drawEllipse(QPointF(10.5, 10.5), 6, 6)
        p.drawLine(QPointF(15.2, 15.2), QPointF(20, 20))
    elif name == "copy":
        p.drawRoundedRect(QRectF(8.5, 8.5, 11, 12), 2, 2)
        path = QPainterPath()
        path.moveTo(15.5, 8.5)
        path.lineTo(15.5, 6)
        path.quadTo(15.5, 4.5, 14, 4.5)
        path.lineTo(5.5, 4.5)
        path.quadTo(4, 4.5, 4, 6)
        path.lineTo(4, 15)
        path.quadTo(4, 16.5, 5.5, 16.5)
        path.lineTo(8.5, 16.5)
        p.drawPath(path)
    elif name == "check":
        path = QPainterPath()
        path.moveTo(5, 12.5)
        path.lineTo(10, 17.5)
        path.lineTo(19, 6.5)
        p.drawPath(path)
    elif name == "close":
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    elif name == "external":
        path = QPainterPath()
        path.moveTo(14, 4.5)
        path.lineTo(19.5, 4.5)
        path.lineTo(19.5, 10)
        path.moveTo(19.5, 4.5)
        path.lineTo(11, 13)
        p.drawPath(path)
        box = QPainterPath()
        box.moveTo(10, 5.5)
        box.lineTo(6, 5.5)
        box.quadTo(4.5, 5.5, 4.5, 7)
        box.lineTo(4.5, 18)
        box.quadTo(4.5, 19.5, 6, 19.5)
        box.lineTo(17, 19.5)
        box.quadTo(18.5, 19.5, 18.5, 18)
        box.lineTo(18.5, 14)
        p.drawPath(box)
    elif name == "sun":
        p.drawEllipse(QPointF(12, 12), 4, 4)
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(
                QPointF(12 + 6.8 * math.cos(a), 12 + 6.8 * math.sin(a)),
                QPointF(12 + 9.3 * math.cos(a), 12 + 9.3 * math.sin(a)),
            )
    elif name == "moon":
        outer = QPainterPath()
        outer.addEllipse(QRectF(3.5, 3.5, 17, 17))
        cut = QPainterPath()
        cut.addEllipse(QRectF(8.5, 1.5, 15, 15))
        crescent = outer.subtracted(cut)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(p.pen().color()))
        p.drawPath(crescent)
        p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "power":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 120 * 16, 300 * 16)
        p.drawLine(QPointF(12, 3.5), QPointF(12, 11.5))
    elif name == "chevron":
        path = QPainterPath()
        path.moveTo(9.5, 6)
        path.lineTo(15.5, 12)
        path.lineTo(9.5, 18)
        p.drawPath(path)
    elif name == "more":
        p.setBrush(QBrush(p.pen().color()))
        for x in (5.5, 12, 18.5):
            p.drawEllipse(QPointF(x, 12), 1.6, 1.6)
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12, 3.5)
        path.lineTo(19, 6)
        path.lineTo(19, 11.5)
        path.cubicTo(19, 16, 16, 18.8, 12, 20.5)
        path.cubicTo(8, 18.8, 5, 16, 5, 11.5)
        path.lineTo(5, 6)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "globe":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawEllipse(QPointF(12, 12), 4, 8.5)
        p.drawLine(QPointF(3.8, 12), QPointF(20.2, 12))
    elif name == "leave":
        path = QPainterPath()
        path.moveTo(13, 4.5)
        path.lineTo(6, 4.5)
        path.quadTo(4.5, 4.5, 4.5, 6)
        path.lineTo(4.5, 18)
        path.quadTo(4.5, 19.5, 6, 19.5)
        path.lineTo(13, 19.5)
        p.drawPath(path)
        p.drawLine(QPointF(10, 12), QPointF(20, 12))
        p.drawLine(QPointF(16.5, 8.5), QPointF(20, 12))
        p.drawLine(QPointF(16.5, 15.5), QPointF(20, 12))
    elif name == "cloud":
        path = QPainterPath()
        path.moveTo(7, 18.5)
        path.cubicTo(4, 18.5, 2.8, 15.5, 4.8, 14)
        path.cubicTo(4.5, 10.8, 7.5, 8.8, 10, 9.8)
        path.cubicTo(11.5, 6.5, 17.5, 7, 18, 11)
        path.cubicTo(21, 11.5, 21.2, 16.5, 17.5, 18.5)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "info":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawLine(QPointF(12, 11), QPointF(12, 16))
        p.setBrush(QBrush(p.pen().color()))
        p.drawEllipse(QPointF(12, 7.8), 1.1, 1.1)
    elif name == "alert":
        path = QPainterPath()
        path.moveTo(12, 4)
        path.lineTo(21, 19.5)
        path.lineTo(3, 19.5)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(12, 9.5), QPointF(12, 13.5))
    elif name == "spark":
        for x, y in ((12, 12),):
            p.drawEllipse(QPointF(x, y), 3, 3)
        for a_deg in (0, 90, 180, 270):
            a = math.radians(a_deg)
            p.drawLine(
                QPointF(12 + 5.5 * math.cos(a), 12 + 5.5 * math.sin(a)),
                QPointF(12 + 9 * math.cos(a), 12 + 9 * math.sin(a)),
            )


def icon_pixmap(name: str, color: str, size: int = 20) -> QPixmap:
    dpr = 2.0
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setPen(QPen(QColor(color), max(1.6, size * 0.09)))
    painter.scale(size / 24.0, size / 24.0)
    _draw(name, painter)
    painter.end()
    return pm


def make_icon(name: str, color: str, size: int = 20) -> QIcon:
    return QIcon(icon_pixmap(name, color, size))
