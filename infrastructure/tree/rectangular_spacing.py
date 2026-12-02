"""Add clearance only where ink overlaps in a detailed rectangular tree."""
from math import floor


def space_result_symbols(tree, items, faces, node_key, *, pie_scale, tip_scale, node_pie_scales):
    x, top, original, ink = {}, {}, {}, {}
    for node in tree.traverse("preorder"):
        item = items[node]
        x[node] = x.get(node.up, 0.) + item.branch_length
        top[node] = top.get(node.up, 0.) + (item.start_y if node.up in items else 0.)
        original[node] = top[node] + item.center
        pie = faces[node]["float"]
        scale = node_pie_scales.get(node_key(node), pie_scale) if pie.w and node_pie_scales else pie_scale
        marker = node.img_style["size"]
        diameter = max((marker + 1) * (tip_scale if node.is_leaf() else 1) if marker else 0, pie.w * scale)
        blocks = []
        if diameter:
            blocks.append((x[node] - diameter / 2, x[node] + diameter / 2, diameter / 2))
        label = faces[node]["branch-right"]
        if label.w and label.h:
            start = x[node] + marker / 2
            blocks.append((start, start + label.w, label.h / 2))
        # In each narrow x strip keep just the half-height of ink at this node.
        strips = ink[node] = {}
        for left, right, half in blocks:
            for col in range(floor(left / 8), floor(right / 8) + 1):
                strips[col] = max(strips.get(col, 0.), half)

    # Sweep down the original layout. A collision inserts at most one symbol
    # diameter of space, even on a ladder of thousands of short branches.
    order = sorted(original, key=original.get)
    y, previous, neighbors = {}, {}, {}
    shift = 0.
    for node in order:
        slots = neighbors[node] = {}
        for col, half in ink[node].items():
            before = previous.get(col)
            slots[col] = [before, None]
            if before is not None:
                shift = max(shift, y[before] + ink[before][col] + half + 2 - original[node])
                neighbors[before][col][1] = node
            previous[col] = node
        y[node] = original[node] + shift

    # Restore conventional centered forks wherever the neighboring marks
    # leave room. Preserve the drawing order, including ties at polytomies.
    ranks = {node: i for i, node in enumerate(order)}
    subtree_bottom = {}
    for node in tree.traverse("postorder"):
        item = items[node]
        if node.children:
            i = ranks[node]
            lo = y[order[i - 1]] if i else -float("inf")
            hi = y[order[i + 1]] if i + 1 < len(order) else float("inf")
            for col, (before, after) in neighbors[node].items():
                half = ink[node][col]
                if before is not None:
                    lo = max(lo, y[before] + ink[before][col] + half + 2)
                if after is not None:
                    hi = min(hi, y[after] - ink[after][col] - half - 2)
            target = (y[node.children[0]] + y[node.children[-1]]) / 2
            y[node] = min(hi, max(lo, target))
        half = max(item.nodeRegion.height() / 2, max(ink[node].values(), default=0.))
        top[node] = min([y[node] - half] + [top[c] for c in node.children])
        bottom = subtree_bottom[node] = max([y[node] + half] + [subtree_bottom[c] for c in node.children])
        item.center = y[node] - top[node]
        item.fullRegion.setHeight(bottom - top[node])
        for child in node.children:
            items[child].start_y = top[child] - top[node]
            items[child].setY(items[child].start_y)
