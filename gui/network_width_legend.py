"""Scene item shared by the editor canvas and figure exporters."""
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPen
from PyQt5.QtWidgets import QGraphicsItem


class NetworkWidthLegend(QGraphicsItem):
    POSITION_LIMIT = 100000.0

    def __init__(self, title, samples, position, scale, on_move, on_drop):
        super().__init__()
        self.title = title
        self.samples = samples
        self.on_move = on_move
        self.on_drop = on_drop
        self.title_font = QFont("Arial")
        self.title_font.setPixelSize(17)
        self.title_font.setBold(True)
        self.value_font = QFont("Arial")
        self.value_font.setPixelSize(15)
        title_width = QFontMetricsF(self.title_font).width(title)
        number_width = max(QFontMetricsF(self.value_font).width(label) for label, _ in samples)
        self.row_height = max(28, max(width for _, width in samples) / scale + 8)
        self._bounds = QRectF(0, 0, max(title_width, 76 + number_width) + 30, 38 + len(samples) * self.row_height)
        self.setScale(scale)
        self.setPos(position)
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsFocusable |
                      QGraphicsItem.ItemSendsGeometryChanges)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Move the legend by dragging it or using the arrow keys when focused.")
        self.setZValue(90)

    def boundingRect(self):
        return self._bounds

    def paint(self, painter, option, widget=None):
        painter.setPen(QPen(QColor("#cdd8dd"), 1))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(self._bounds.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        painter.setPen(QColor("#263338"))
        painter.setFont(self.title_font)
        painter.drawText(QPointF(15, 25), self.title)
        painter.setFont(self.value_font)
        for i, (label, width) in enumerate(self.samples):
            y = 32 + (i + 0.5) * self.row_height
            pen = QPen(QColor("#53646c"), width / self.scale())
            pen.setCapStyle(Qt.FlatCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(15, y), QPointF(76, y))
            painter.setPen(QColor("#263338"))
            painter.drawText(QPointF(91, y + 5), label)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange:
            limit = self.POSITION_LIMIT
            return QPointF(max(-limit, min(limit, value.x())), max(-limit, min(limit, value.y())))
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.on_move(value)
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self.setCursor(Qt.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.setCursor(Qt.OpenHandCursor)
        self.on_drop(self.sceneBoundingRect())

    def keyPressEvent(self, event):
        movement = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
        if event.key() in movement:
            dx, dy = movement[event.key()]
            self.moveBy(dx * 5, dy * 5)
            self.on_drop(self.sceneBoundingRect())
            event.accept()
        else:
            super().keyPressEvent(event)
