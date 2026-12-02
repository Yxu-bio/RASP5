"""Qt vector display of saved summaries; no fitting, resampling or extra runtime."""
import csv
import json
import math
import sys
from io import BytesIO
from pathlib import Path
import xml.etree.ElementTree as ET

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtSvg import QSvgGenerator
from application.services.dtt_analysis_service import DTTAnalysisService
from application.services.dtt_workspace_service import DTTWorkspaceService as Workspace


def _step(span):
    raw = span / 5
    unit = 10 ** math.floor(math.log10(raw))
    return next(scale * unit for scale in (1, 2, 2.5, 5, 10) if scale * unit >= raw)


def _ticks(low, high):
    step = _step(high - low)
    start, end = math.ceil(low / step), math.floor(high / step)
    return [i * step for i in range(start, end + 1)]


def render_comparison(data, baseline):
    selected = data.result
    if not Workspace.comparison_compatible(selected, baseline):
        raise ValueError("Whole-tree comparison requires the same source, time reference and sampling settings.")
    for result in (selected, baseline):
        DTTAnalysisService.read(Path(result.run_directory) / "dtt_result.json")
    width, height = 1400, 900
    rect = [0.13, 0.87, 0.14, 0.86]
    oldest = max(selected.config.oldest_slice, baseline.config.oldest_slice)
    youngest = min(selected.config.youngest_slice, baseline.config.youngest_slice)
    margin = (oldest - youngest) * 0.04
    _, bounds = data.geometry("total")
    bounds = [oldest + margin, youngest - margin, bounds[2], bounds[3]]
    values = [row[key] for result, keys in ((baseline, ("total_mean",)),
              (selected, ("total_mean", "total_upper"))) for row in result.rows for key in keys if row[key] is not None]
    high = max(values or [1.0]) * 1.15
    step = _step(high) if high > 0 else 0.2
    high = math.ceil(high / step) * step if high > 0 else 1.0
    plot = QRectF(rect[0] * width, (1 - rect[3]) * height,
                  (rect[1] - rect[0]) * width, (rect[3] - rect[2]) * height)
    x = lambda age: plot.left() + (age - bounds[0]) / (bounds[1] - bounds[0]) * plot.width()
    y = lambda value: plot.bottom() - (value - bounds[2]) / (bounds[3] - bounds[2]) * plot.height()
    v = lambda value: plot.bottom() - value / high * plot.height()
    encoded = QByteArray()
    buffer = QBuffer(encoded)
    buffer.open(QIODevice.WriteOnly)
    generator = QSvgGenerator()
    generator.setOutputDevice(buffer)
    generator.setSize(QSize(width, height))
    generator.setViewBox(QRectF(0, 0, width, height))
    generator.setTitle("DTT: whole tree and selected lineage")
    painter = QPainter(generator)
    if not painter.isActive():
        raise ValueError("Cannot create the DTT comparison figure.")
    painter.setRenderHint(QPainter.Antialiasing)
    painter.fillRect(QRectF(0, 0, width, height), Qt.white)
    def font(size, bold=False):
        result = QFont("Arial")
        result.setPixelSize(size)
        result.setBold(bold)
        painter.setFont(result)
    def text(box, label, size=20, align=Qt.AlignCenter, bold=False):
        font(size, bold)
        metrics = QFontMetricsF(painter.font())
        if metrics.horizontalAdvance(label) > box.width():
            font(max(12, int(size * box.width() / metrics.horizontalAdvance(label))), bold)
        painter.setPen(QColor("#202426"))
        painter.drawText(box, align, label)
    text(QRectF(plot.left(), 35, plot.width(), 45), "Disparity Through Time", 28, bold=True)
    for tick in _ticks(bounds[2], bounds[3]):
        painter.setPen(QPen(QColor("#e8ebed"), 1))
        painter.drawLine(QPointF(plot.left(), y(tick)), QPointF(plot.right(), y(tick)))
        text(QRectF(plot.left() - 93, y(tick) - 15, 75, 30), "%.4g" % tick, align=Qt.AlignRight | Qt.AlignVCenter)
    for tick in _ticks(bounds[1], bounds[0]):
        painter.setPen(QPen(QColor("#202426"), 1.2))
        painter.drawLine(QPointF(x(tick), plot.bottom()), QPointF(x(tick), plot.bottom() + 10))
        text(QRectF(x(tick) - 50, plot.bottom() + 15, 100, 30), "%.4g" % tick)
    for tick in _ticks(0, high):
        painter.setPen(QPen(QColor("#202426"), 1.2))
        painter.drawLine(QPointF(plot.right(), v(tick)), QPointF(plot.right() + 10, v(tick)))
        text(QRectF(plot.right() + 18, v(tick) - 15, 75, 30), "%.4g" % tick, align=Qt.AlignLeft | Qt.AlignVCenter)
    painter.setPen(QPen(QColor("#202426"), 1.2))
    for a, b in ((plot.topLeft(), plot.bottomLeft()), (plot.bottomLeft(), plot.bottomRight()),
                 (plot.topRight(), plot.bottomRight())):
        painter.drawLine(a, b)
    text(QRectF(plot.left(), 836, plot.width(), 35), "Age (%s)" % selected.config.time_unit, 22)
    for center, label in ((QPointF(50, plot.center().y()), "log10(%s)" % selected.config.trait_column),
                          (QPointF(1350, plot.center().y()), "Variance (%s)" % {
                              "none": "original trait", "log": "ln trait", "log10": "log10 trait"}[selected.config.transform])):
        painter.save()
        painter.translate(center)
        painter.rotate(-90)
        text(QRectF(-plot.height() / 2, -22, plot.height(), 44), label, 22)
        painter.restore()
    painter.save()
    painter.setClipRect(plot)
    for result, color in ((baseline, "#81878b"), (selected, "#b95870")):
        segments, current = [], []
        for row in result.rows + [dict(total_mean=None)]:
            if row["total_mean"] is None:
                if current:
                    segments.append(current)
                    current = []
            else:
                current.append(row)
        for segment in segments:
            if result is selected:
                polygon = [QPointF(x(r["time"]), v(r["total_lower"])) for r in segment]
                polygon += [QPointF(x(r["time"]), v(r["total_upper"])) for r in reversed(segment)]
                shade = QColor(color)
                shade.setAlphaF(0.14)
                painter.setPen(Qt.NoPen)
                painter.setBrush(shade)
                painter.drawPolygon(QPolygonF(polygon))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(color), 3.2))
            curve = QPainterPath(QPointF(x(segment[0]["time"]), v(segment[0]["total_mean"])))
            for row in segment[1:]:
                curve.lineTo(QPointF(x(row["time"]), v(row["total_mean"])))
            painter.drawPath(curve)
            if len(segment) == 1:
                row = segment[0]
                if result is selected:
                    painter.drawLine(QPointF(x(row["time"]), v(row["total_lower"])), QPointF(x(row["time"]), v(row["total_upper"])))
                painter.drawEllipse(QPointF(x(row["time"]), v(row["total_mean"])), 4, 4)
    metadata = selected.method["observed_points"]
    plotted_observations = omitted_observations = 0
    with data.checked_path(metadata["path"], metadata["sha256"]).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            age, value = float(row["age"]), float(row["analysis_value"])
            tolerance = 8 * sys.float_info.epsilon * max(abs(age), selected.config.oldest_slice)
            if not selected.config.youngest_slice - tolerance <= age <= selected.config.oldest_slice + tolerance:
                continue
            if selected.config.transform == "none" and value <= 0:
                omitted_observations += 1
                continue
            value = value if selected.config.transform == "log10" else value / math.log(10) if selected.config.transform == "log" else math.log10(value)
            color = QColor(data.PALETTE[int(row["group_id"]) % len(data.PALETTE)])
            color.setAlphaF(0.72)
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(x(age), y(value)), 3.6, 3.6)
            plotted_observations += 1
    painter.restore()
    observation_label = ("Observed taxa (selected)" if plotted_observations else
                         "No positive observed taxa" if omitted_observations else "No observed taxa in this time window")
    text(QRectF(plot.left() + 10, plot.top() + 10, 390, 27), observation_label, 17, align=Qt.AlignLeft | Qt.AlignVCenter)
    if omitted_observations:
        text(QRectF(plot.left(), 878, plot.width(), 20),
             "%s non-positive observations omitted from log10 axis; variance unchanged." % omitted_observations,
             14, align=Qt.AlignLeft | Qt.AlignVCenter)
    for index, (label, color) in enumerate((("Whole tree", "#81878b"), (Workspace.title(selected), "#b95870"))):
        point = QPointF(plot.right() - 270, plot.top() + 23 + index * 29)
        painter.setPen(QPen(QColor(color), 3.2))
        painter.drawLine(point, QPointF(point.x() + 34, point.y()))
        text(QRectF(point.x() + 45, point.y() - 14, 215, 28), label, 17, align=Qt.AlignLeft | Qt.AlignVCenter)
    painter.end()
    buffer.close()
    tree = ET.fromstring(bytes(encoded))
    meta = ET.SubElement(tree, "{http://www.w3.org/2000/svg}metadata", {
        "id": "rasp5-dtt-comparison", "data-source-sha256": selected.method["reconstruction"]["sha256"],
        "data-selected-run": Path(selected.run_directory).name, "data-baseline-run": Path(baseline.run_directory).name,
        "data-age-basis": "absolute-reference-tree", "data-band": "selected-only", "data-curve-count": "2"})
    meta.text = json.dumps({"curves": [{"name": Workspace.title(r), "rows": r.rows} for r in (baseline, selected)],
                           "trait_bounds": bounds, "variance_bounds": [0, high]}, sort_keys=True)
    output = BytesIO()
    ET.ElementTree(tree).write(output, encoding="utf-8", xml_declaration=True)
    return output.getvalue(), (rect, bounds)


def export_comparison_csv(selected, baseline, path):
    if not Workspace.comparison_compatible(selected, baseline):
        raise ValueError("No compatible whole-tree result.")
    target = Path(path).resolve()
    for result in (selected, baseline):
        root = Path(result.run_directory).resolve()
        if target == root or root in target.parents:
            raise ValueError("DTT exports cannot overwrite either saved analysis.")
    fields = ["analysis", "run", "time", "total_mean", "total_lower", "total_upper", "tree_count", "replicate_count"]
    with target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        for result in (baseline, selected):
            for row in result.rows:
                values = {key: row[key] for key in fields[2:]}
                writer.writerow(dict(values, analysis=Workspace.title(result), run=Path(result.run_directory).name))
