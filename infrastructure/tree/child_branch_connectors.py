"""Paint the existing split connector in stretches matching its child branches."""
from PyQt5.QtGui import QColor, QPainterPath, QPen


def color_connectors(n2i, circular):
    for node, item in n2i.items():
        children = [c for c in node.children if c in n2i]
        connector = getattr(item, "vt_line", None)
        if len(children) < 2 or connector is None:
            continue
        if circular:
            radius = item.radius - node.img_style["vt_line_width"] / 2.
            if radius <= 0:
                continue
            positions = [n2i[c].rotation for c in children]
            first, last, center = positions[0], positions[-1], item.rotation
        else:
            line = connector.line()
            positions = [n2i[c].start_y + n2i[c].center for c in children]
            first, last, center = line.y1(), line.y2(), item.center
        # A bifurcation meets at the parent. At a multifurcation each child
        # colors its nearest stretch, without overdrawing a shared trunk.
        splits = ([max(first, min(last, center))] if len(children) == 2 else
                  [(a+b)/2. for a, b in zip(positions, positions[1:])])
        strokes = []
        for child, a, b in zip(children, [first] + splits, splits + [last]):
            path = QPainterPath()
            if circular:
                path.arcMoveTo(-radius, -radius, 2*radius, 2*radius, -b)
                path.arcTo(-radius, -radius, 2*radius, 2*radius, -b, b-a)
            else:
                path.moveTo(line.x1(), a)
                path.lineTo(line.x1(), b)
            pen = QPen(connector.pen())
            pen.setColor(QColor(child.img_style["hz_line_color"]))
            strokes.append((pen, path))
        connector._rasp_child_strokes = strokes
