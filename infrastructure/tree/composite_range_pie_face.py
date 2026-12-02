from math import atan2, degrees

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QBrush, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtWidgets import QGraphicsRectItem

from ete3 import faces


def _paint_outline(painter, rect, color, selected):
    width = 1.8 if selected else 0.7
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor("#222222" if selected else color), width))
    # Keep the outline inside the symbol bounds so selection never shifts or clips it.
    painter.drawEllipse(rect.adjusted(width / 2, width / 2, -width / 2, -width / 2))


class _ProbabilityPieItem(faces._PieChartItem):
    def __init__(self, percents, width, height, colors, selected=False):
        super().__init__(percents, width, height, colors, line_color=None)
        self.selected = selected

    def paint(self, painter, option, widget):
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(self.rect())
        super().paint(painter, option, widget)
        _paint_outline(painter, self.rect(), "#666666", self.selected)


class ProbabilityPieFace(faces.PieChartFace):
    """Opaque probability sectors with an outer outline, not radial border lines."""
    def __init__(self, percents, width, height, colors, selected=False):
        super().__init__(percents, width, height, colors, line_color=None)
        self.selected = selected

    def update_items(self):
        self.item = _ProbabilityPieItem(
            self.percents, self.width, self.height, self.colors, self.selected)


class _CompositeRangePieItem(QGraphicsRectItem):
    background_color = "#ffffff"

    def __init__(self, percents, width, height, color_patterns, line_color=None, separator_color="#ffffff", selected=False):
        super().__init__(0, 0, width, height)
        self.percents = [float(value or 0.0) for value in list(percents or [])]
        self.color_patterns = [list(colors or []) for colors in list(color_patterns or [])]
        self.line_color = line_color
        self.separator_color = separator_color
        self.selected = selected

    def paint(self, painter, option, widget):
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self.background_color))
        painter.drawEllipse(self.rect())
        angle_start = 0.0
        for index, percent in enumerate(self.percents):
            angle_span = max(0.0, percent) * 3.6
            if angle_span <= 0.0:
                continue
            path = self._wedge_path(angle_start, angle_span)
            colors = self.color_patterns[index] if index < len(self.color_patterns) else []
            colors = [color for color in colors if QColor(str(color)).isValid()] or ["#808080"]
            if len(colors) == 1:
                painter.fillPath(path, QBrush(QColor(colors[0])))
            else:
                self._paint_stripes(painter, path, colors)
            if self.separator_color:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(self.separator_color), 0.6))
                painter.drawPath(path)
            angle_start += angle_span

        if self.line_color:
            _paint_outline(painter, self.rect(), self.line_color, self.selected)

    def _wedge_path(self, start_degrees, span_degrees):
        rect = self.rect()
        center = rect.center()
        path = QPainterPath(center)
        path.arcTo(rect, start_degrees, span_degrees)
        path.closeSubpath()
        return path

    def _paint_stripes(self, painter, path, colors):
        rect = self.rect()
        stripe_width = max(2.0, min(rect.width(), rect.height()) / 6.0)
        painter.save()
        painter.setClipPath(path)
        painter.setPen(Qt.NoPen)
        position = -rect.height()
        stripe_index = 0
        while position < rect.width():
            polygon = QPolygonF(
                [
                    QPointF(position, rect.top()),
                    QPointF(position + stripe_width, rect.top()),
                    QPointF(position + stripe_width + rect.height(), rect.bottom()),
                    QPointF(position + rect.height(), rect.bottom()),
                ]
            )
            painter.setBrush(QBrush(QColor(colors[stripe_index % len(colors)])))
            painter.drawPolygon(polygon)
            position += stripe_width
            stripe_index += 1
        painter.restore()


class CompositeRangePieFace(faces.StaticItemFace):
    def __init__(self, percents, width, height, color_patterns, line_color=None, selected=False):
        total = sum(float(value or 0.0) for value in list(percents or []))
        if round(total) > 100:
            raise ValueError("CompositeRangePieFace: percentage values > 100")
        item = _CompositeRangePieItem(
            percents=percents,
            width=width,
            height=height,
            color_patterns=color_patterns,
            line_color=line_color,
            selected=selected,
        )
        super().__init__(item)


class _ClassicRangeRingItem(_CompositeRangePieItem):
    background_color = "#e4e4e4"

    def __init__(self, percents, width, height, color_patterns, center_label, line_color=None, selected=False):
        super().__init__(percents, width, height, color_patterns, line_color, separator_color=None, selected=selected)
        self.center_label = str(center_label or "")

    def paint(self, painter, option, widget):
        super().paint(painter, option, widget)

        rect = self.rect()
        diameter = min(rect.width(), rect.height()) * 0.56
        inner = rect.adjusted(
            (rect.width() - diameter) / 2, (rect.height() - diameter) / 2,
            -(rect.width() - diameter) / 2, -(rect.height() - diameter) / 2,
        )
        painter.setBrush(QColor("#fff8ed"))
        painter.setPen(QPen(QColor("#5d5b57"), 0.7))
        painter.drawEllipse(inner)
        if self.center_label:
            font = QFont("Segoe UI")
            font.setPixelSize(max(5, round(diameter * 0.57)))
            while font.pixelSize() > 5 and QFontMetricsF(font).horizontalAdvance(self.center_label) > diameter - 2:
                font.setPixelSize(font.pixelSize() - 1)
            painter.setFont(font)
            painter.setPen(QColor("#202124"))
            transform = painter.worldTransform()
            rotation = degrees(atan2(transform.m12(), transform.m11()))
            painter.save()
            painter.translate(inner.center())
            painter.rotate(-rotation)
            painter.drawText(QRectF(-diameter / 2, -diameter / 2, diameter, diameter),
                             Qt.AlignCenter, self.center_label)
            painter.restore()


class ClassicRangeRingFace(faces.StaticItemFace):
    def __init__(self, percents, width, height, color_patterns, center_label="", line_color=None, selected=False):
        item = _ClassicRangeRingItem(
            percents, width, height, color_patterns, center_label, line_color, selected,
        )
        super().__init__(item)
