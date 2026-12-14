"""Custom smooth line chart (drawn with QPainter so no extra Qt modules are needed)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget


def nice_max(value: float) -> int:
    if value <= 4:
        return 4
    step = 10 ** math.floor(math.log10(value))
    for mult in (1, 2, 2.5, 5, 10):
        if value <= mult * step:
            return int(math.ceil(mult * step))
    return int(10 * step)


class LineChart(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.labels: list[str] = []
        self.values: list[int] = []
        self.setMinimumHeight(170)
        self.setMouseTracking(True)
        self._points: list[QPointF] = []

    def set_data(self, labels: list[str], values: list[int]) -> None:
        self.labels, self.values = labels, values
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left, right, top, bottom = 34, 14, 10, 26
        plot = QRectF(left, top, max(10, w - left - right), max(10, h - top - bottom))
        top_val = nice_max(max(self.values) if self.values else 0)
        font = QFont(self.font())
        font.setPointSizeF(max(7.5, font.pointSizeF() - 1))
        p.setFont(font)

        grid = QPen(QColor("#E8E1D9"))
        grid.setWidthF(1)
        for i in range(5):
            y = plot.bottom() - plot.height() * i / 4
            p.setPen(grid)
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor("#857B72"))
            p.drawText(QRectF(0, y - 9, left - 6, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(round(top_val * i / 4)))

        n = len(self.values)
        if n == 0:
            return
        step = plot.width() / max(1, n - 1)
        self._points = [QPointF(plot.left() + i * step if n > 1 else plot.center().x(), plot.bottom() - plot.height() * v / top_val)
                        for i, v in enumerate(self.values)]
        p.setPen(QColor("#857B72"))
        skip = max(1, math.ceil(n / 10))
        for i, lab in enumerate(self.labels):
            if i % skip == 0 or i == n - 1:
                p.drawText(QRectF(self._points[i].x() - 28, plot.bottom() + 6, 56, 16), Qt.AlignmentFlag.AlignCenter, lab)

        path = QPainterPath(self._points[0])
        for i in range(n - 1):  # Catmull-Rom -> cubic Bezier
            p0 = self._points[max(i - 1, 0)]
            p1, p2 = self._points[i], self._points[i + 1]
            p3 = self._points[min(i + 2, n - 1)]
            c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6, p1.y() + (p2.y() - p0.y()) / 6)
            c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6, p2.y() - (p3.y() - p1.y()) / 6)
            c1.setY(min(max(c1.y(), plot.top()), plot.bottom()))
            c2.setY(min(max(c2.y(), plot.top()), plot.bottom()))
            path.cubicTo(c1, c2, p2)

        area = QPainterPath(path)
        area.lineTo(self._points[-1].x(), plot.bottom())
        area.lineTo(self._points[0].x(), plot.bottom())
        area.closeSubpath()
        grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
        grad.setColorAt(0, QColor(112, 93, 80, 70))
        grad.setColorAt(1, QColor(112, 93, 80, 5))
        p.fillPath(area, grad)
        pen = QPen(QColor("#705D50"))
        pen.setWidthF(2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        if n <= 31:
            p.setBrush(QColor("#FFFFFF"))
            for pt in self._points:
                p.drawEllipse(pt, 3.6, 3.6)
        if not any(self.values):
            p.setPen(QColor("#857B72"))
            p.drawText(plot, Qt.AlignmentFlag.AlignCenter, "No activity recorded in this period yet")
        p.end()

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        for i, pt in enumerate(self._points):
            if abs(pt.x() - pos.x()) < 14 and abs(pt.y() - pos.y()) < 18 and i < len(self.values):
                QToolTip.showText(event.globalPosition().toPoint(), f"{self.labels[i]}: {self.values[i]} task(s)", self)
                return
        QToolTip.hideText()
