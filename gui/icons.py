"""Duotone Lucide controls and the approved RASP5 application identity."""
from functools import lru_cache
from pathlib import Path
import xml.etree.ElementTree as ET
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QIcon, QIconEngine, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer

from gui._lucide_data import SVG
from gui._operation_icon_data import NODES
from gui.presentation import COLORS


_ALIASES = {"Scan": "Focus", "SlidersHorizontal": "Settings2"}
_ACCENTS = {
    "FolderOpen": "#f4c85d", "FolderPlus": "#f4c85d", "FolderTree": "#f4c85d",
    "Save": "#58a5d9", "Pencil": "#f4c85d", "Play": "#61b345", "Pause": "#61b345",
    "Square": "#dc6558", "Trash2": "#c34c42", "Download": "#278848", "Upload": "#278848",
    "ZoomIn": "#278848", "ZoomOut": "#278848", "Focus": "#278848", "Settings2": "#61b345",
}
# Color selected existing Lucide elements, leaving the familiar outlines intact.
_FILLS = {"FolderOpen": (0,), "FolderPlus": (2,), "FolderTree": (0, 1),
          "Save": (1,), "Play": (0,), "Square": (0,), "Pause": (0, 1),
          "Pencil": (0,), "Focus": (0,), "Settings2": (2, 3),
          "Network": (0, 1, 2), "ChartNetwork": (4, 5, 6), "ChartPie": (0,),
          "GitFork": (0, 1, 2), "Workflow": (0, 2), "Route": (0, 2)}
_STROKES = {"Download": (0, 2), "Upload": (0, 1), "ZoomIn": (2, 3), "ZoomOut": (2,),
            "Check": (0,), "CircleCheck": (1,),
            "CircleAlert": (1, 2), "Clock": (1,), "Info": (1, 2),
            "TableProperties": (0,), "ChartColumn": (1, 2, 3), "ChartLine": (1,),
            "ChartNoAxesCombined": (3,), "MapPinned": (0, 1), "MapPinCheck": (2,)}


@lru_cache(maxsize=256)
def _svg_bytes(name, tone, disabled):
    name = _ALIASES.get(name, name)
    if name in NODES:
        root = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "viewBox": "0 0 24 24",
                                 "fill": "none", "stroke-linecap": "round", "stroke-linejoin": "round"})
        for tag, attrs in NODES[name]:
            ET.SubElement(root, tag, attrs)
    else:
        root = ET.fromstring(SVG[name])
    outline = "#959da1" if disabled else ("#ffffff" if tone == "white" else "#30383b")
    accent = COLORS[tone] if tone not in ("muted", "accent", "white") else _ACCENTS.get(name, COLORS["accent"])
    if disabled:
        accent = "#b5bdc1"
    elif tone == "white":
        accent = "#ffffff"
    root.set("stroke", outline)
    root.set("stroke-width", "2")
    elements = list(root)
    for index in _FILLS.get(name, ()):
        elements[index].set("fill", accent)
    for index in _STROKES.get(name, ()):
        elements[index].set("stroke", accent)
    if name == "FolderPlus":
        # Paint the filled folder behind its contrasting plus sign.
        root.remove(elements[2])
        root.insert(0, elements[2])
        if tone == "white" and not disabled:
            elements[2].set("fill", "none")
    # Roles without a filled detail still retain a restrained semantic accent.
    if name not in _FILLS and name not in _STROKES and tone not in ("muted", "white"):
        root.set("stroke", accent)
    return ET.tostring(root, encoding="utf-8")


def application_icon():
    folder = Path(__file__).resolve().parents[1] / "resources" / "branding"
    result = QIcon(str(folder / "rasp5.ico"))
    if result.isNull():
        result = QIcon(str(folder / "rasp5-source.png"))
    if result.isNull():
        raise FileNotFoundError("RASP5 application icon is missing from resources/branding")
    return result


class _SvgIconEngine(QIconEngine):
    def __init__(self, name, tone):
        super().__init__()
        self.name = name
        self.tone = tone
        self.renderers = {}

    def clone(self):
        return _SvgIconEngine(self.name, self.tone)

    def paint(self, painter, rect, mode, state):
        disabled = mode == QIcon.Disabled
        if disabled not in self.renderers:
            self.renderers[disabled] = QSvgRenderer(_svg_bytes(self.name, self.tone, disabled))
        self.renderers[disabled].render(painter, QRectF(rect))

    def pixmap(self, size, mode, state):
        pixmap = QPixmap(size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        self.paint(painter, pixmap.rect(), mode, state)
        painter.end()
        return pixmap


def icon(name, tone="muted"):
    if name not in SVG and name not in NODES:
        raise KeyError(name)
    if tone != "white" and tone not in COLORS:
        raise KeyError(tone)
    return QIcon(_SvgIconEngine(name, tone))


def object_icon(object_type, *, result_kind=None):
    if object_type == "trait_result" and result_kind == "trait_model_statistics":
        return icon("FileChartColumn", "trait")
    name, tone = {
        "tree": ("Network", "tree"), "tree_set": ("FileStack", "tree"),
        "range_matrix": ("Table2", "matrix"), "trait_dataset": ("TableProperties", "trait"),
        "occurrence": ("MapPin", "spatial"), "area_definition": ("Map", "spatial"),
        "spatial_assignment": ("MapPinCheck", "spatial"),
        "reconstruction_result": ("ChartPie", "accent"), "trait_result": ("GitFork", "trait"),
        "dtt_result": ("ChartLine", "trait"),
        "regional_assembly_result": ("MapPinned", "spatial"),
        "regional_study_result": ("MapPinned", "spatial"),
        "trait_history_set": ("Workflow", "trait"),
        "corhmm_history_set": ("Workflow", "trait"),
        "bsm_event_set": ("Route", "accent"),
        "biogeo_rs_bsm": ("Route", "accent"),
        "biogeo_rs_sources": ("Signpost", "accent"),
        "model_comparison": ("ChartColumn", "matrix"),
        "analysis_link": ("Link2", "muted"),
        "weave_state_state_result": ("Layers2", "accent"),
        "tree_figure": ("FileImage", "muted"), "bsm_network_layout": ("ChartNetwork", "accent"),
    }.get(object_type, ("FileText", "muted"))
    return icon(name, tone)


def status_icon(status):
    name, tone = {
        "running": ("Play", "accent"), "completed": ("CircleCheck", "success"),
        "failed": ("CircleAlert", "error"), "cancelled": ("X", "muted"),
        "interrupted": ("CircleAlert", "warning"),
    }.get(str(status).lower(), ("Clock", "muted"))
    return icon(name, tone)
