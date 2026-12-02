"""Native vector chart for saved regional statistics, with explicit missing gaps."""
import math
from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtSvg import QSvgGenerator


PALETTE = ("#167b8b", "#bd536b", "#598645", "#7e65aa", "#a67723", "#3276b2", "#8b5d49", "#62686c")
LABELS = {
    "in_situ": "In situ lineage gain", "immigration": "Immigration", "emigration": "Known emigration contribution",
    "local_loss": "Regional loss", "unresolved": "Undetermined outgoing events", "residents_start": "Residents at bin start",
    "residents_end": "Residents at bin end", "initial_residents": "Initial root residents", "sample_termination": "Older-tip termination",
    "in_situ_fraction": "In situ fraction of accumulation", "in_situ_per_lineage_ma": "In situ gain / resident / Ma",
    "emigration_per_source_lineage_ma": "Emigration / source resident / Ma",
    "immigration_per_resident_ma": "Immigration / resident / Ma",
}
for _key in ("in_situ", "immigration", "emigration", "local_loss", "unresolved"):
    LABELS["cumulative_"+_key] = "Cumulative " + LABELS[_key].lower()
    LABELS["interval_support_"+_key] = "Interval support: " + LABELS[_key].lower()


def render_regional_series(series, title, ylabel, note, xlabel="Age (Ma)", xy=False,
                           focus=None, legend_hits=None, color_order=None):
    width = 1280
    legend_rows = max(1, math.ceil(len(series)/3))
    height = 740 + legend_rows*30
    plot = QRectF(120, 100, 1090, 510)
    points = [r for _, values in series for r in values]
    oldest = max((r["x"] if xy else r["older_ma"] for r in points), default=1.)
    youngest = min((r["x"] if xy else r["younger_ma"] for r in points), default=0.)
    if oldest <= youngest:
        oldest = youngest+1
    numeric_values = [r[k] for r in points for k in ("median", "high") if r[k] is not None]
    maximum = max(numeric_values or [1.])
    minimum = min([r[k] for r in points for k in ("median", "low") if r[k] is not None] or [0.]) if xy else 0.
    raw = max((maximum-minimum)*1.08, 1e-6) / 5
    unit = 10**math.floor(math.log10(raw))
    step = next(x*unit for x in (1, 2, 2.5, 5, 10) if x*unit >= raw)
    minimum = math.floor(minimum/step)*step
    maximum = max(minimum+step, math.ceil(maximum/step)*step)
    x = lambda t: plot.left() + ((t-youngest) if xy else (oldest-t))/(oldest-youngest)*plot.width()
    y = lambda v: plot.bottom() - (v-minimum)/(maximum-minimum)*plot.height()
    encoded = QByteArray()
    buffer = QBuffer(encoded)
    buffer.open(QIODevice.WriteOnly)
    generator = QSvgGenerator()
    generator.setOutputDevice(buffer)
    generator.setSize(QSize(width, height))
    generator.setViewBox(QRectF(0, 0, width, height))
    generator.setTitle(title)
    generator.setDescription(note)
    painter = QPainter(generator)
    if not painter.isActive():
        raise ValueError("Cannot render regional assembly chart.")
    painter.setRenderHint(QPainter.Antialiasing)
    painter.fillRect(QRectF(0, 0, width, height), Qt.white)
    def text(box, value, size=18, bold=False, align=Qt.AlignCenter):
        font = QFont("Arial")
        font.setPixelSize(size)
        font.setBold(bold)
        painter.setFont(font)
        measured = QFontMetricsF(font).horizontalAdvance(value)
        if measured > box.width():
            font.setPixelSize(max(10, int(size*box.width()/measured)))
            painter.setFont(font)
        painter.setPen(QColor("#252a2c"))
        painter.drawText(box, align, value)
    text(QRectF(100, 20, 1110, 40), title, 26, True)
    for i in range(int(round((maximum-minimum)/step))+1):
        tick = minimum+step*i
        painter.setPen(QPen(QColor("#e4e9ec"), 1))
        painter.drawLine(QPointF(plot.left(), y(tick)), QPointF(plot.right(), y(tick)))
        text(QRectF(20, y(tick)-14, 85, 28), "%.4g" % tick, align=Qt.AlignRight | Qt.AlignVCenter)
    for i in range(7):
        age = youngest+(oldest-youngest)*i/6
        text(QRectF(x(age)-45, plot.bottom()+14, 90, 30), "%.4g" % age)
    painter.setPen(QPen(QColor("#454b50"), 1.5))
    painter.drawLine(plot.topLeft(), plot.bottomLeft())
    painter.drawLine(plot.bottomLeft(), plot.bottomRight())
    text(QRectF(plot.left(), plot.bottom()+50, plot.width(), 30), xlabel, 20)
    painter.save()
    painter.translate(35, plot.center().y())
    painter.rotate(-90)
    text(QRectF(-250, -22, 500, 35), ylabel, 18)
    painter.restore()
    painter.save()
    painter.setClipRect(plot.adjusted(-2, -2, 2, 2))
    for index, (name, values) in sorted(enumerate(series), key=lambda item: item[1][0] == focus):
        color = QColor(PALETTE[(color_order.index(name) if color_order else index) % len(PALETTE)])
        if focus and name != focus:
            color = QColor("#bdc8ca")
        chunks, current = [], []
        for row in sorted(values, key=lambda r: r["x"] if xy else -r["younger_ma"]) + [dict(median=None)]:
            if row["median"] is None:
                if current:
                    chunks.append(current)
                current = []
            else:
                current.append(row)
        for chunk in chunks:
            cx = lambda r: x(r["x"] if xy else r["younger_ma"] if r["metric"].startswith(("interval_support_", "cumulative_")) or r["metric"] in ("residents_end", "in_situ_fraction") else (r["younger_ma"]+r["older_ma"])/2)
            if all(r["low"] is not None and r["high"] is not None for r in chunk):
                shade = QColor(color)
                shade.setAlphaF(.13)
                painter.setPen(Qt.NoPen)
                painter.setBrush(shade)
                painter.drawPolygon(QPolygonF([QPointF(cx(r), y(r["low"])) for r in chunk] + [QPointF(cx(r), y(r["high"])) for r in reversed(chunk)]))
            painter.setPen(QPen(color, 4.2 if name == focus else 2.8))
            painter.setBrush(Qt.NoBrush)
            path = QPainterPath(QPointF(cx(chunk[0]), y(chunk[0]["median"])))
            for row in chunk[1:]:
                path.lineTo(QPointF(cx(row), y(row["median"])))
            painter.drawPath(path)
            if len(chunk) == 1:
                painter.drawEllipse(QPointF(cx(chunk[0]), y(chunk[0]["median"])), 3, 3)
    painter.restore()
    if not numeric_values:
        text(plot, "No available values in this selection")
    for index, (label, _) in enumerate(series):
        left, top = 120+(index % 3)*365, 690+(index//3)*30
        if legend_hits is not None:
            legend_hits.append((label, QRectF(left, top, 348, 26)))
        painter.setPen(QPen(QColor(PALETTE[(color_order.index(label) if color_order else index) % len(PALETTE)]), 3))
        painter.drawLine(QPointF(left, top+12), QPointF(left+28, top+12))
        text(QRectF(left+38, top, 310, 26), label, 17, label == focus, align=Qt.AlignLeft | Qt.AlignVCenter)
    text(QRectF(110, height-38, 1100, 25), note, 14)
    painter.end()
    buffer.close()
    return bytes(encoded), QSize(width, height)


def render_regional_panels(panels, title, ylabel, note, oldest, log_y=False, shared_y=True,
                          canvas_size=None, focus=None, legend_hits=None, color_order=None, footer=None, group_label=None):
    """Faceted histories; series colors are stable across panels, weak cells never join lines."""
    from application.services.regional_plot_data import RegionalPlotData
    width = max(540, canvas_size.width()) if canvas_size else 1280
    columns = 2 if len(panels) > 1 and width >= 650 else 1
    rows = max(1, math.ceil(len(panels)/columns))
    cell_width = (width-36)/columns
    colors = ('#bd536b', '#167b8b', '#7e65aa', '#598645', '#a67723', '#3276b2')
    names = list(dict.fromkeys(name for _, series in panels for name, _ in series))
    legend_cols = min(4, max(1, int((width-70)/220)))
    subtitle_height = 23 if group_label else 0
    header = 51 + subtitle_height + math.ceil(len(names)/legend_cols)*29
    footer_height = 44 if footer else 105
    height = max(header + rows*192 + footer_height,
                 canvas_size.height() if canvas_size else header + rows*330 + footer_height)
    cell_height = (height-header-footer_height)/rows
    def ink(name):
        return QColor(colors[(color_order or names).index(name) % len(colors)])
    def axis(series):
        values = []
        for _, items in series:
            for r in items:
                for k in (('median',) if r['low_support'] else ('median', 'low', 'high')):
                    value = r[k]
                    if value is not None and (not log_y or value > 0):
                        values.append(value)
        if log_y:
            bottom = math.floor(math.log10(min(values))) if values else -2
            top = max(bottom+1, math.ceil(math.log10(max(values)))) if values else 1
            stride = max(1, math.ceil((top-bottom)/5))
            ticks = list(range(bottom, top+1, stride))
            if ticks[-1] != top:
                ticks.append(top)
            return bottom, top, ticks
        maximum = max(values or [1.]) or 1.
        raw = max(maximum*1.05, 1e-6)/4
        unit = 10**math.floor(math.log10(raw))
        step = next(n*unit for n in (1, 2, 2.5, 5, 10) if n*unit >= raw)
        top = max(step, math.ceil(maximum/step)*step)
        return 0., top, [i*step for i in range(round(top/step)+1)]
    common = axis([(n, v) for _, series in panels for n, v in series])
    encoded = QByteArray()
    buffer = QBuffer(encoded)
    buffer.open(QIODevice.WriteOnly)
    generator = QSvgGenerator()
    generator.setOutputDevice(buffer)
    generator.setSize(QSize(width, height))
    generator.setViewBox(QRectF(0, 0, width, height))
    generator.setTitle(title)
    generator.setDescription(note)
    p = QPainter(generator)
    if not p.isActive():
        raise ValueError('Cannot render regional panels.')
    p.setRenderHint(QPainter.Antialiasing)
    p.fillRect(QRectF(0, 0, width, height), Qt.white)
    def text(rect, value, size=17, bold=False, align=Qt.AlignLeft | Qt.AlignVCenter):
        font = QFont('Arial')
        font.setPixelSize(size)
        font.setBold(bold)
        p.setFont(font)
        p.setPen(QColor('#252a2c'))
        p.drawText(rect, align | Qt.TextWordWrap, value)
    text(QRectF(25, 8, width-50, 34), ylabel, 21, True)
    if group_label:
        text(QRectF(25, 40, width-50, 22), 'Group: ' + group_label, 15)
    for index, name in enumerate(names):
        # One legend per figure; never merge a region-wide aggregate into its subregions.
        slot = (width-50)/legend_cols
        x0, y0 = 25+(index % legend_cols)*slot, 42+subtitle_height+(index//legend_cols)*29
        if legend_hits is not None:
            legend_hits.append((name, QRectF(x0, y0-2, slot-6, 26)))
        p.setPen(QPen(ink(name), 4 if name == focus else 3))
        p.drawLine(QPointF(x0, y0+10), QPointF(x0+28, y0+10))
        font = QFont('Arial')
        font.setPixelSize(15)
        font.setBold(name == focus)
        label = QFontMetricsF(font).elidedText(name, Qt.ElideRight, int(slot-48))
        text(QRectF(x0+37, y0-3, slot-42, 25), label, 15, name == focus)
    if not panels:
        text(QRectF(20, height/2-30, width-40, 60), 'No time-bin values in this window.', 20, align=Qt.AlignCenter)
    for index, (label, series) in enumerate(panels):
        left = 12+(index % columns)*cell_width
        top = header+(index//columns)*cell_height
        plot = QRectF(left+56, top+32, cell_width-79, cell_height-99)
        text(QRectF(plot.left(), top-2, plot.width(), 29), label, 17, True)
        low, high, ticks = common if shared_y else axis(series)
        x = lambda age: plot.left() + (oldest-age)/oldest*plot.width()
        y = lambda v: plot.bottom()-((math.log10(v) if log_y else v)-low)/(high-low)*plot.height()
        for tick in ticks:
            ty = plot.bottom()-(tick-low)/(high-low)*plot.height()
            p.setPen(QPen(QColor('#e5e9eb'), 1))
            p.drawLine(QPointF(plot.left(), ty), QPointF(plot.right(), ty))
            text(QRectF(left, ty-13, 48, 26), '%.4g' % (10**tick if log_y else tick), 14, align=Qt.AlignRight | Qt.AlignVCenter)
        for i in range(5):
            age = oldest*(4-i)/4
            text(QRectF(x(age)-33, plot.bottom()+7, 66, 25), '%.4g' % age, 15, align=Qt.AlignCenter)
        p.setPen(QPen(QColor('#697277'), 1))
        p.drawLine(plot.topLeft(), plot.bottomLeft())
        p.drawLine(plot.bottomLeft(), plot.bottomRight())
        text(QRectF(plot.left(), plot.bottom()+34, plot.width(), 25), 'Age (Ma)', 16, align=Qt.AlignCenter)
        p.save()
        p.setClipRect(plot.adjusted(-4, -4, 4, 4))
        if not any(r['median'] is not None and (not log_y or r['median'] > 0) for _, values in series for r in values):
            text(plot, 'No positive values' if log_y else 'No available values', 18, align=Qt.AlignCenter)
        for name, values in sorted(series, key=lambda pair: pair[0] == focus):
            color = ink(name) if not focus or name == focus else QColor('#bdc8ca')
            values = sorted(values, key=lambda r: -RegionalPlotData.coordinate(r))
            def chunks(band):
                part = []
                for row in values + [None]:
                    valid = row is not None and not row['low_support'] and row['median'] is not None
                    keys = ('low', 'high', 'median') if band else ('median',)
                    valid = valid and all(row[k] is not None and (not log_y or row[k] > 0) for k in keys)
                    if not valid:
                        if part:
                            yield part
                        part = []
                    else:
                        part.append(row)
            for part in chunks(True):
                shade = QColor(color)
                shade.setAlphaF(.05 if focus and focus != name else .13)
                p.setBrush(shade)
                p.setPen(Qt.NoPen)
                p.drawPolygon(QPolygonF([QPointF(x(RegionalPlotData.coordinate(r)), y(r['low'])) for r in part] +
                                       [QPointF(x(RegionalPlotData.coordinate(r)), y(r['high'])) for r in reversed(part)]))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color, 3.8 if name == focus else 2.5))
            for part in chunks(False):
                line = QPainterPath(QPointF(x(RegionalPlotData.coordinate(part[0])), y(part[0]['median'])))
                for r in part[1:]:
                    line.lineTo(x(RegionalPlotData.coordinate(r)), y(r['median']))
                p.drawPath(line)
                if len(part) == 1:
                    p.drawEllipse(QPointF(x(RegionalPlotData.coordinate(part[0])), y(part[0]['median'])), 2.5, 2.5)
            for r in values:
                if r['low_support'] and r['median'] is not None and (not log_y or r['median'] > 0):
                    p.setBrush(Qt.white)
                    p.drawEllipse(QPointF(x(RegionalPlotData.coordinate(r)), y(r['median'])), 3.5, 3.5)
        p.restore()
    text(QRectF(25, height-footer_height, width-50, footer_height-2), footer or note, 14)
    p.end()
    buffer.close()
    return bytes(encoded), QSize(width, height)
