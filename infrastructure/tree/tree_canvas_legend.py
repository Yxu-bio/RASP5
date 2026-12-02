"""Vector legend shared by the interactive tree scene and all figure exports."""
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPen
from PyQt5.QtWidgets import QGraphicsItem


class TreeCanvasLegend(QGraphicsItem):
    def __init__(self, parent):
        super().__init__(parent)
        self._rasp_canvas_legend = True
        self.entries = []
        self.title = ""
        self._rect = QRectF()
        self.setZValue(1000000)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Drag to move the legend. Escape cancels the move.")

    def configure(self, entries, title, settings):
        self.prepareGeometryChange()
        self.entries, self.title = entries, title
        self.font = QFont("Segoe UI")
        self.font.setPixelSize(settings["font_size"])
        metrics = QFontMetricsF(self.font)
        self.row_height = metrics.height() + 8
        columns = min(settings["columns"], max(1, len(entries)))
        self.rows = max(1, (len(entries) + columns - 1) // columns)
        self.swatch_width = settings["font_size"] * 1.8
        self.column_width = max([metrics.horizontalAdvance(str(label)) for label, _ in entries] or [0]) + self.swatch_width + 28
        width = max(columns * self.column_width, metrics.horizontalAdvance(title)) + 24
        self._rect = QRectF(0, 0, width, (self.rows + 1) * self.row_height + 24)
        self.setVisible(settings["visible"] and bool(entries))
        self.update()

    def boundingRect(self):
        return self._rect

    def paint(self, painter, option, widget=None):
        painter.fillRect(self._rect, Qt.white)
        painter.setBrush(Qt.NoBrush)
        painter.setFont(self.font)
        painter.setPen(QColor("#202124"))
        painter.drawText(QRectF(12, 10, self._rect.width() - 24, self.row_height), Qt.AlignVCenter, self.title)
        for index, (label, colors) in enumerate(self.entries):
            col, row = divmod(index, self.rows)
            x, y = 12 + col * self.column_width, 14 + (row + 1) * self.row_height
            colors = colors or ["#808080"]
            swatch = QRectF(x, y + 3, self.swatch_width, self.row_height - 8)
            for part, color in enumerate(colors):
                painter.fillRect(QRectF(x + part * swatch.width() / len(colors), swatch.y(),
                                        swatch.width() / len(colors), swatch.height()), QColor(color))
            painter.setPen(QPen(QColor("#767676"), .6))
            painter.drawRect(swatch)
            painter.setPen(QColor("#202124"))
            painter.drawText(QRectF(x + self.swatch_width + 8, y, self.column_width - self.swatch_width - 12,
                                   self.row_height - 2), Qt.AlignVCenter, str(label))


def default_legend_layout():
    return {"visible": False, "font_size": 12, "columns": 1, "positions": {}}


def apply_canvas_legend(root, settings):
    item = root._rasp_canvas_legend_item
    item.configure(root._rasp_legend_entries, root._rasp_legend_title, settings)
    position = settings["positions"].get(root._rasp_legend_mode)
    if position is None:
        position = [root._rasp_unedited_bounds.right() + 24, root._rasp_unedited_bounds.top()]
    item.setPos(*position)
    return item.mapRectToParent(item.boundingRect()) if item.isVisible() else QRectF()
