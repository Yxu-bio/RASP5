"""Coordinate axis for a length-preserving rectangular phylogram."""
import math

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPen
from PyQt5.QtWidgets import QGraphicsItem


from domain.services.tree_branch_scale import branch_length_span


class TreeDistanceAxis(QGraphicsItem):
    def __init__(self, left, right, top, span, root_age, parent, *, unit=None, duration_bar=False):
        super().__init__(parent)
        self.span = span
        self.unit = unit
        self.duration_bar = duration_bar
        self.width = right - left
        self.font = QFont('Arial', 9)
        self.metrics = QFontMetricsF(self.font)
        self.margin = self.metrics.horizontalAdvance('0.00000e+000') / 2 + 4
        self.setPos(left, top)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.set_root_age(root_age)

    def boundingRect(self):
        return QRectF(-self.margin, -1, self.width + 2 * self.margin, 12 + 2 * self.metrics.height())

    def set_root_age(self, value):
        self.root_age = value
        self.update()

    def ticks(self):
        end = self.span
        # Choose round steps, keeping the actual root and zero as endpoints.
        decade = 10.0 ** math.floor(math.log10(end))
        values = []
        if decade > 0:
            step = next((decade * f for f in (.1, .2, .5, 1., 2.) if decade * f >= end / 6), end)
            if step > 0:
                values = [step * i for i in range(1, 7) if step * i < end]
        ticks = [0., *values, end]
        origin = self.root_age if self.root_age is not None else end
        return [(self.width * x / end, origin - x if self.unit and not self.duration_bar else x) for x in ticks]

    def paint(self, painter, option, widget=None):
        painter.setFont(self.font)
        painter.setPen(QPen(QColor('#4c5963'), 1))
        painter.drawLine(QPointF(), QPointF(self.width, 0))
        ticks = self.ticks()
        last_right = -float('inf')
        zero_left = self.width - self.metrics.horizontalAdvance('0') / 2
        for index, (x, value) in enumerate(ticks):
            text = '%.6g' % value
            half_width = self.metrics.horizontalAdvance(text) / 2
            if 0 < index < len(ticks) - 1 and (x - half_width < last_right + 8 or x + half_width > zero_left - 8):
                continue
            painter.drawLine(QPointF(x, 0), QPointF(x, 5))
            painter.drawText(QPointF(x - half_width, 7 + self.metrics.ascent()), text)
            last_right = x + half_width
        title = (('Duration (%s)' if self.duration_bar else 'Age (%s)') % self.unit if self.unit else
                 'Branch length' if self.duration_bar else 'Distance from root (branch-length units)')
        painter.drawText(QRectF(0, 11 + self.metrics.height(), self.width, self.metrics.height()), Qt.AlignHCenter, title)
