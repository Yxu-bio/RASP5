"""Resolution-independent Lucide icons, bundled with no runtime file lookup."""
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QIcon, QIconEngine, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer

from gui._lucide_data import SVG
from gui.presentation import COLORS


class _SvgIconEngine(QIconEngine):
    def __init__(self, name, tone):
        super().__init__()
        self.name = name
        self.tone = tone
        self.renderers = {}

    def clone(self):
        return _SvgIconEngine(self.name, self.tone)

    def paint(self, painter, rect, mode, state):
        color = (COLORS["disabled"] if mode == QIcon.Disabled else
                 "#ffffff" if self.tone == "white" else COLORS[self.tone])
        if color not in self.renderers:
            self.renderers[color] = QSvgRenderer(SVG[self.name].replace("currentColor", color).encode("utf-8"))
        self.renderers[color].render(painter, QRectF(rect))

    def pixmap(self, size, mode, state):
        pixmap = QPixmap(size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        self.paint(painter, pixmap.rect(), mode, state)
        painter.end()
        return pixmap


def icon(name, tone="muted"):
    if name not in SVG:
        raise KeyError(name)
    return QIcon(_SvgIconEngine(name, tone))


def object_icon(object_type):
    name, tone = {
        "tree": ("Network", "tree"), "tree_set": ("FileStack", "tree"),
        "range_matrix": ("Table2", "matrix"), "trait_dataset": ("Dna", "trait"),
        "occurrence": ("MapPin", "spatial"), "area_definition": ("Map", "spatial"),
        "spatial_assignment": ("Map", "spatial"),
        "reconstruction_result": ("Network", "accent"), "trait_result": ("Dna", "trait"),
        "bsm_event_set": ("ChartNetwork", "accent"), "model_comparison": ("SlidersHorizontal", "accent"),
        "tree_figure": ("FileImage", "muted"), "bsm_network_layout": ("FileImage", "muted"),
    }.get(object_type, ("FileText", "muted"))
    return icon(name, tone)


def status_icon(status):
    name, tone = {
        "running": ("Play", "accent"), "completed": ("CircleCheck", "success"),
        "failed": ("CircleAlert", "error"), "cancelled": ("X", "muted"),
        "interrupted": ("CircleAlert", "warning"),
    }.get(str(status).lower(), ("Clock", "muted"))
    return icon(name, tone)
