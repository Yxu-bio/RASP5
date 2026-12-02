"""Tree labels drawn after layout, without changing branch geometry."""
import math
from statistics import median

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPaintEngine, QPainterPath, QTransform
from PyQt5.QtWidgets import QGraphicsSimpleTextItem


def input_support(node):
    if node.is_leaf() or node.is_root():
        return None
    value = getattr(node, "_rasp_input_support", None)
    if value is None:
        # Restored project trees keep numeric internal Newick labels. Named
        # clades and ETE's implicit support=1 are not support observations.
        try:
            value = float(node.name)
        except (TypeError, ValueError):
            value = node.support if node.support != 1.0 else None
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) and 0 <= value <= 100 else None


class TreeLabel(QGraphicsSimpleTextItem):
    def __init__(self, text, node, kind, parent, font):
        super().__init__(text, parent)
        self.node = node
        self.kind = kind
        self.always_render = False
        self.setFont(font)
        self._baseline = QFontMetricsF(self.font()).ascent()
        self._text_path = None
        self.setBrush(QColor("#222222" if kind != "support" else "#8b3030"))
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setToolTip(text)
        self.setZValue(4)

    def readable_at(self, scale):
        return self.always_render or self.boundingRect().height() * scale >= 7.0

    def shape(self):
        scene = self.scene()
        if scene is not None and scene.views():
            transform = self.deviceTransform(scene.views()[0].viewportTransform())
            if not self.readable_at(math.hypot(transform.m11(), transform.m12())):
                return QPainterPath()
        return super().shape()

    def paint(self, painter, option, widget=None):
        transform = painter.worldTransform()
        scale = math.hypot(transform.m11(), transform.m12())
        # Vector output retains the fine text so it can be inspected at any
        # magnification. Circular labels honor explicit visibility at all zooms;
        # rectangular overviews retain their existing fine-text cutoff.
        vector = painter.paintEngine().type() in (QPaintEngine.SVG, QPaintEngine.Pdf)
        if vector or self.readable_at(scale):
            if vector:
                painter.setFont(self.font())
                painter.setPen(self.brush().color())
                painter.drawText(QPointF(0, self._baseline), self.text())
            else:
                # Cache untransformed glyph outlines. Windows text drawing at
                # thousands of distinct rotations can stall the GUI for seconds.
                if self._text_path is None:
                    self._text_path = QPainterPath()
                    self._text_path.addText(QPointF(0, self._baseline), self.font(), self.text())
                painter.fillPath(self._text_path, self.brush())


def add_tree_annotations(parent, n2i, n2f, style, flags, font_for_node):
    labels = []
    bounds = QRectF()
    circular = style.mode == "c"
    number_height = QFontMetricsF(QFont("Arial", 8)).height()
    circular_scale = 1.0
    if circular:
        spacing = [max(1.0, item.radius) * math.radians(item.angle_span)
                   for node, item in n2i.items() if node.is_leaf() and item.angle_span > 0]
        if spacing:
            # One scale for the entire circle, not a different font on every
            # branch. Match tip density without changing the branch geometry.
            circular_scale = min(1.0, 0.8 * median(spacing) / QFontMetricsF(QFont("Arial", 9)).height())

    def add(text, node, kind, point, rotation, font, scale=1.0, outward=False):
        nonlocal bounds
        label = TreeLabel(text, node, kind, parent, font)
        label.always_render = circular
        width, height = label.boundingRect().width(), label.boundingRect().height()
        flipped = 90 < rotation % 360 < 270
        transform = QTransform().translate(point.x(), point.y()).rotate(rotation)
        if flipped:
            transform.rotate(180)
        transform.scale(scale, scale)
        x = (-width if flipped else 0) if outward else -width / 2
        transform.translate(x, -height / 2)
        label.setTransform(transform)
        label.setVisible(flags[kind])
        labels.append(label)
        bounds = bounds.united(label.mapRectToParent(label.boundingRect()))
        return label

    def marker_radius(node):
        if node not in n2i:
            return 0.0
        face = n2f[node]["float"]
        return max(node.img_style["size"], face.w, face.h) / 2.0

    for node, item in n2i.items():
        if bool(getattr(node, "_rasp_dummy", False)):
            continue
        # Continuous-trait gradients subdivide a display edge. Label the
        # original edge once, not each artificial colored segment.
        branch_nodes = [node]
        ancestor = node.up
        while ancestor is not None and bool(getattr(ancestor, "_rasp_dummy", False)):
            branch_nodes.append(ancestor)
            ancestor = ancestor.up
        branch_length = sum(part.dist for part in branch_nodes)
        branch_span = sum(n2i[part].branch_length for part in branch_nodes)
        rotation = item.rotation if circular else 0
        support = input_support(node)
        tooltip = str(node.name or "Internal node")
        if not node.is_root():
            tooltip += "\nBranch length: %s" % branch_length
        if support is not None:
            tooltip += "\nBranch support (input): %s" % support
        for part in branch_nodes:
            for graphic in (n2i[part], n2i[part].content, getattr(n2i[part], "vt_line", None), n2f[part]["float"]):
                if graphic is not None:
                    graphic.setToolTip(tooltip)

        if circular and node.is_leaf() and node.name:
            # Explicitly enabled labels keep one font size. Per-tip shrinking
            # made dense-tree labels effectively invisible even after zooming.
            point = item.content.mapToItem(parent, item.branch_length + marker_radius(node) + 5, item.center)
            add(str(node.name), node, "names", point, rotation, font_for_node("names", node), circular_scale, outward=True)

        if node.is_root():
            continue
        if not circular:
            # Rectangular labels belong to the node's incoming edge. Short
            # (including zero-length) edges must not suppress their values or
            # shrink them to fit between glyphs, as in a dense circular tree.
            # Use the actual subtree's vertical space, not nodeRegion (which
            # can be only the tiny node dot). Dense overviews reveal their
            # terminal numbers on zoom without piling full-size text together.
            scale = min(1.0, item.fullRegion.height() / (4 * number_height))
            for kind, value, side in (("lengths", branch_length, -1), ("support", support, 1)):
                if value is None:
                    continue
                text = "%.3g" % value
                font = font_for_node(kind, node)
                number_metrics = QFontMetricsF(font)
                x = item.branch_length - marker_radius(node) - 3 - number_metrics.width(text) * scale / 2
                y = item.center + side * (number_metrics.height() / 2 + 3) * scale
                point = item.content.mapToItem(parent, x, y)
                add(text, node, kind, point, 0, font, scale)
            continue
        start = item.branch_length - branch_span + marker_radius(ancestor) + 3
        end = item.branch_length - marker_radius(node) - 3
        available = end - start
        midpoint = (start + end) / 2
        for kind, value, side in (("lengths", branch_length, -1), ("support", support, 1)):
            if value is None:
                continue
            text = "%.3g" % value
            font = font_for_node(kind, node)
            offset = (QFontMetricsF(font).height() / 2 + 3) * circular_scale
            if available <= 0:
                offset += max(marker_radius(node), marker_radius(ancestor))
            point = item.content.mapToItem(parent, midpoint, item.center + side * offset)
            add(text, node, kind, point, rotation, font, circular_scale)

    parent._rasp_annotations = labels
    return bounds
