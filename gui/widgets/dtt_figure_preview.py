import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

from PyQt5.QtCore import QByteArray, QMarginsF, QPointF, QRectF, QSizeF, Qt, QTimer
from PyQt5.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPdfWriter, QPen, QPixmap, QPolygonF
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import QCheckBox, QGraphicsItemGroup, QHBoxLayout, QLabel, QSlider, QWidget

from application.services.dtt_display_service import DTTDisplayService
from gui.widgets.figure_preview import FigurePreview
from gui.icons import icon


class DTTFigurePreview(FigurePreview):
    ESTIMATE_RADIUS = 5.4
    ESTIMATE_STROKE = 0.8

    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.view.setRenderHint(QPainter.Antialiasing)
        self.data = DTTDisplayService(result)
        self.mode = "total"
        self.comparison_baseline = None
        self.comparison_enabled = False
        self.comparison_preference = False
        self.comparison_geometry = None
        self._comparison_cache = None
        self.overlay = None
        self.visible_estimates = []
        self.error_label = QLabel()
        self.error_label.hide()
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #a52c2c;")
        toolbar = self.layout().itemAt(0).layout()
        for index, name in enumerate(("ZoomIn", "ZoomOut", "Scan")):
            button = toolbar.itemAt(index).widget()
            button.setText("")
            button.setIcon(icon(name))
        controls = QWidget()
        bar = QHBoxLayout(controls)
        bar.setContentsMargins(0, 0, 0, 0)
        self.historical_check = QCheckBox("Historical estimates")
        self.historical_check.setToolTip("Filled diamonds: branch-interpolated point estimates, colored by group. Observed taxa remain circles. Display only; variance is unchanged.")
        self.slice_slider = QSlider(Qt.Horizontal)
        self.slice_slider.setRange(2, 30)
        self.slice_slider.setValue(10)
        self.slice_slider.setMinimumWidth(110)
        self.slice_slider.setToolTip("Number of display slices; independent of the analysis interval.")
        self.slice_label = QLabel("10 slices")
        self.slice_label.setMinimumWidth(self.slice_label.fontMetrics().horizontalAdvance("30 slices") + 4)
        bar.addWidget(self.historical_check)
        bar.addWidget(self.slice_slider, 1)
        bar.addWidget(self.slice_label)
        self.layout().insertWidget(1, controls)
        self.layout().insertWidget(2, self.error_label)
        self.redraw_timer = QTimer(self)
        self.redraw_timer.setSingleShot(True)
        self.redraw_timer.setInterval(20)
        self.redraw_timer.timeout.connect(self._redraw)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(250)
        self.save_timer.timeout.connect(self.save_view)
        try:
            state = self.data.load_view()
            self.mode = state["mode"]
            self.comparison_preference = state.get("compare_whole_tree", False)
            self.historical_check.setChecked(state["historical_estimates"])
            self.slice_slider.setValue(state["slice_count"])
        except (OSError, ValueError, KeyError) as exc:
            self.error_label.setText(str(exc))
            self.error_label.show()
        self.historical_check.toggled.connect(self._schedule)
        self.slice_slider.valueChanged.connect(self._schedule)
        self.slice_label.setText("%s slices" % self.slice_slider.value())

    def _schedule(self, *args):
        self.slice_label.setText("%s slices" % self.slice_slider.value())
        self.slice_slider.setEnabled(self.historical_check.isChecked() and self.mode != "fractions")
        self.redraw_timer.start()
        self.save_timer.start()

    def set_mode(self, mode):
        self.mode = mode
        self.comparison_geometry = None
        if self.comparison_enabled and self.comparison_baseline is not None and mode == "total":
            from gui.widgets.dtt_comparison_plot import render_comparison
            key = self.comparison_baseline.run_directory
            if self._comparison_cache is None or self._comparison_cache[0] != key:
                svg, geometry = render_comparison(self.data, self.comparison_baseline)
                self._comparison_cache = (key, svg, geometry)
            _, self.svg, self.comparison_geometry = self._comparison_cache
        else:
            record = self.data.result.method["figures"][mode]["svg"]
            source = self.data.checked_path(record["path"], record["sha256"])
            self.svg = source.read_bytes()
        renderer = QSvgRenderer(QByteArray(self.svg))
        if not renderer.isValid():
            raise ValueError("Cannot display the saved DTT SVG.")
        self.svg_bounds = renderer.viewBoxF()
        image = QImage(1400, 900, QImage.Format_ARGB32)
        image.fill(Qt.white)
        painter = QPainter(image)
        renderer.render(painter, QRectF(0, 0, 1400, 900))
        painter.end()
        self.overlay = None
        self.setPixmap(QPixmap.fromImage(image))
        self.historical_check.setEnabled(mode != "fractions")
        self.slice_slider.setEnabled(self.historical_check.isChecked() and mode != "fractions")
        self._redraw()
        self.save_timer.start()

    def set_comparison(self, baseline, enabled):
        self.comparison_baseline = baseline
        self.comparison_enabled = bool(enabled and baseline is not None)
        self.comparison_preference = bool(enabled)

    def geometry(self):
        return self.comparison_geometry or self.data.geometry(self.mode)

    def _position(self, point, width, height):
        rect, bounds = self.geometry()
        x = rect[0] + (point["time"] - bounds[0]) / (bounds[1] - bounds[0]) * (rect[1] - rect[0])
        y = rect[2] + (point["log10_value"] - bounds[2]) / (bounds[3] - bounds[2]) * (rect[3] - rect[2])
        return x * width, (1 - y) * height

    def _redraw(self):
        scene = self.view.scene()
        if self.overlay is not None:
            scene.removeItem(self.overlay)
        self.overlay = QGraphicsItemGroup()
        scene.addItem(self.overlay)
        self.visible_estimates = (self.data.estimates(self.slice_slider.value())
            if self.historical_check.isChecked() and self.mode != "fractions" else [])
        for point in self.visible_estimates:
            x, y = self._position(point, 1400, 900)
            vertices = self._estimate_vertices(x, y, 1400, 900)
            pen = QPen(Qt.white, self.ESTIMATE_STROKE)
            pen.setJoinStyle(Qt.RoundJoin)
            item = scene.addPolygon(QPolygonF([QPointF(px, py) for px, py in vertices]),
                pen, QBrush(QColor(self._estimate_color(point))))
            item.setToolTip("Age: %.7g %s\nBranch: %s | %s\nInterpolated: %.7g\nlog10: %.7g" % (
                point["time"], self.data.result.config.time_unit, point["branch_id"],
                self.data.result.method["groups"][point["group_id"]]["name"],
                point["analysis_value"], point["log10_value"]))
            self.overlay.addToGroup(item)
        if self.historical_check.isChecked() and self.mode != "fractions":
            rect, _ = self.geometry()
            text = scene.addText(self._estimate_caption(), QFont("Arial", 10))
            text.setDefaultTextColor(QColor("#52616b"))
            text.setPos(rect[0] * 1400, (1 - rect[3]) * 900 - 28)
            self.overlay.addToGroup(text)

    def _estimate_caption(self):
        omitted = getattr(self.data, "omitted_estimates", 0)
        return "Diamonds: historical estimates" + (" | %s non-positive estimates omitted" % omitted if omitted else "")

    def _estimate_color(self, point):
        return self.data.PALETTE[point["group_id"] % len(self.data.PALETTE)]

    def _estimate_vertices(self, x, y, width, height):
        # Scale from preview coordinates so SVG/PNG/PDF retain the same marker.
        rx = self.ESTIMATE_RADIUS * width / 1400
        ry = self.ESTIMATE_RADIUS * height / 900
        return ((x, y - ry), (x + rx, y), (x, y + ry), (x - rx, y))

    def save_view(self):
        try:
            self.data.save_view(self.mode, self.historical_check.isChecked(), self.slice_slider.value(), self.comparison_preference)
        except (OSError, ValueError) as exc:
            self.error_label.setText("Display settings not saved: " + str(exc))
            self.error_label.show()

    def composite_svg(self):
        self._redraw()
        tree = ET.fromstring(self.svg)
        namespace = "http://www.w3.org/2000/svg"
        ET.register_namespace("", namespace)
        ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
        width, height = self.svg_bounds.width(), self.svg_bounds.height()
        if self.historical_check.isChecked() and self.mode != "fractions":
            group = ET.SubElement(tree, "{%s}g" % namespace, {"id": "rasp5-historical-estimates",
                "data-interpolation": "linear-analysis-scale-display-only"})
            for point in self.visible_estimates:
                x, y = self._position(point, width, height)
                ET.SubElement(group, "{%s}polygon" % namespace, {
                    "points": " ".join("%.17g,%.17g" % vertex
                        for vertex in self._estimate_vertices(x, y, width, height)),
                    "fill": self._estimate_color(point), "stroke": "#ffffff",
                    "stroke-width": "%.17g" % (self.ESTIMATE_STROKE * width / 1400),
                    "stroke-linejoin": "round", "data-group": str(point["group_id"]),
                    "data-branch": str(point["branch_id"]), "data-age": "%.17g" % point["time"]})
            rect, _ = self.geometry()
            label = ET.SubElement(group, "{%s}text" % namespace, {
                "x": "%.17g" % (rect[0] * width), "y": "%.17g" % ((1 - rect[3]) * height - 10 * height / 900),
                "font-family": "Arial", "font-size": "%.17g" % (14 * width / 1400), "fill": "#52616b"})
            label.text = self._estimate_caption()
        output = BytesIO()
        ET.ElementTree(tree).write(output, encoding="utf-8", xml_declaration=True)
        return output.getvalue()

    def export_to(self, path, extension):
        target = Path(path).resolve()
        if target == self.data.root or self.data.root in target.parents:
            raise ValueError("DTT exports cannot overwrite the saved analysis.")
        if self.comparison_baseline is not None:
            baseline_root = Path(self.comparison_baseline.run_directory).resolve()
            if target == baseline_root or baseline_root in target.parents:
                raise ValueError("DTT exports cannot overwrite the whole-tree analysis.")
        svg = self.composite_svg()
        if extension == "svg":
            target.write_bytes(svg)
            return
        renderer = QSvgRenderer(QByteArray(svg))
        if not renderer.isValid():
            raise ValueError("Cannot render the displayed DTT SVG.")
        if extension == "png":
            device = QImage(1400, 900, QImage.Format_ARGB32)
            device.fill(Qt.white)
        elif extension == "pdf":
            device = QPdfWriter(str(target))
            device.setResolution(150)
            device.setPageSizeMM(QSizeF(self.svg_bounds.width() / 72 * 25.4, self.svg_bounds.height() / 72 * 25.4))
            device.setPageMargins(QMarginsF(0, 0, 0, 0))
        else:
            raise ValueError("Unsupported DTT figure export.")
        painter = QPainter(device)
        if not painter.isActive():
            raise ValueError("Cannot write the DTT figure.")
        renderer.render(painter, QRectF(0, 0, device.width(), device.height()))
        painter.end()
        if extension == "png" and not device.save(str(target)):
            raise ValueError("Cannot write the DTT PNG.")

    def closeEvent(self, event):
        self.save_timer.stop()
        self.save_view()
        super().closeEvent(event)
