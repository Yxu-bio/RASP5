"""Presentation-only overrides, shared by the live tree and image exports."""
from copy import deepcopy
import math

from PyQt5.QtCore import QPointF, QRectF
from infrastructure.tree.tree_canvas_legend import default_legend_layout, apply_canvas_legend
from infrastructure.tree.tree_label_fonts import label_key, validate_label_fonts


def default_tree_layout():
    return {"pie_scale": 1.0, "tip_scale": 1.0, "node_pie_scales": {}, "labels": {"r": {}, "c": {}},
            "group_offsets": {"r": {}, "c": {}}, "label_fonts": {}, "node_label_fonts": {},
            "legend": default_legend_layout()}


def validate_tree_layout(value):
    def number(value, low, high):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError("Invalid tree layout value.")

    if not isinstance(value, dict):
        raise ValueError("Invalid tree layout.")
    validate_label_fonts(value.get("label_fonts", {}), value.get("node_label_fonts", {}))
    legend = value.get("legend", default_legend_layout())
    if not isinstance(legend, dict) or not isinstance(legend.get("visible"), bool):
        raise ValueError("Invalid tree legend settings.")
    for key, low, high in (("font_size", 6, 48), ("columns", 1, 12)):
        number(legend.get(key), low, high)
        if not isinstance(legend[key], int):
            raise ValueError("Invalid tree legend size or column count.")
    positions = legend.get("positions")
    if not isinstance(positions, dict) or set(positions) - {"r", "c"}:
        raise ValueError("Invalid tree legend positions.")
    for offset in positions.values():
        if not isinstance(offset, (list, tuple)) or len(offset) != 2:
            raise ValueError("Invalid tree legend position.")
        for coordinate in offset:
            number(coordinate, -10000000, 10000000)
    number(value["pie_scale"], 0.03125, 3.0)
    if not isinstance(value.get("automatic_pie_size", False), bool):
        raise ValueError("Invalid automatic node size.")
    number(value.get("tip_scale", 1.0), 0.25, 3.0)
    for key, scale in value["node_pie_scales"].items():
        if not isinstance(key, str):
            raise ValueError("Invalid tree layout node.")
        number(scale, 0.03125, 3.0)
    for mode in ("r", "c"):
        for key, labels in value["labels"][mode].items():
            if not isinstance(key, str):
                raise ValueError("Invalid tree layout node.")
            for kind, offset in labels.items():
                if kind not in ("names", "lengths", "support") or len(offset) != 2:
                    raise ValueError("Invalid tree label offset.")
                for coordinate in offset:
                    number(coordinate, -10000, 10000)
    groups = value.get("group_offsets", {})
    if not isinstance(groups, dict) or set(groups) - {"r", "c"}:
        raise ValueError("Invalid tree text groups.")
    for offsets in groups.values():
        if not isinstance(offsets, dict):
            raise ValueError("Invalid tree text group offsets.")
        for kind, offset in offsets.items():
            if kind not in ("names", "lengths", "support") or not isinstance(offset, (list, tuple)) or len(offset) != 2:
                raise ValueError("Invalid tree text group offset.")
            for coordinate in offset:
                number(coordinate, -10000, 10000)


def set_label_offset(item, offset):
    root = item._rasp_layout_root
    parent = item.parentItem()
    combined = QPointF(*offset) + item._rasp_group_delta
    delta = parent.mapFromItem(root, combined) - parent.mapFromItem(root, QPointF())
    item.setPos(item._rasp_base_label_pos + delta)


def apply_tree_layout(root, state, mode):
    bounds = QRectF()
    groups = state.get("group_offsets", {}).get(mode, {})
    for item in root._rasp_layout_labels:
        first, second = groups.get(item._rasp_label_kind, [0.0, 0.0])
        # Individual edits remain canvas X/Y deltas. A circular group uses
        # each branch's unflipped radial/tangential basis, including left tips.
        item._rasp_group_delta = (item._rasp_radial_unit * first + item._rasp_tangential_unit * second
                                  if mode == "c" else QPointF(first, second))
        offsets = state["labels"][mode].get(item._rasp_layout_key, {})
        set_label_offset(item, offsets.get(item._rasp_label_kind, [0.0, 0.0]))
        bounds = bounds.united(item.mapRectToItem(root, item.boundingRect()))
    for item, key in root._rasp_layout_pies:
        item.setScale(state["node_pie_scales"].get(key, state["pie_scale"]))
        bounds = bounds.united(item.mapRectToItem(root, item.boundingRect()))
    for item in root._rasp_layout_tips:
        item.setScale(state.get("tip_scale", 1.0))
        bounds = bounds.united(item.mapRectToItem(root, item.boundingRect()))
    if hasattr(root, "_rasp_canvas_legend_item"):
        bounds = bounds.united(apply_canvas_legend(root, state.get("legend", default_legend_layout())))
    return bounds


def register_tree_layout(root, n2i, n2f, style, key_for_node, has_pies, state, selected_key=""):
    from ete3.treeview.qt4_face_render import _TextFaceItem

    labels = list(root._rasp_annotations)
    if style.mode == "r":
        for node in n2i:
            if node.is_leaf():
                for item in n2f[node]["branch-right"].childItems():
                    if isinstance(item, _TextFaceItem):
                        item.kind = "names"
                        labels.append(item)
    for item in labels:
        item._rasp_layout_root = root
        item._rasp_layout_key = key_for_node(item.node)
        item._rasp_font_key = label_key(item.node, item._rasp_layout_key)
        item._rasp_label_kind = item.kind
        item._rasp_base_label_pos = QPointF(item.pos())
        angle = math.radians(n2i[item.node].rotation) if style.mode == "c" else 0.0
        item._rasp_radial_unit = QPointF(math.cos(angle), math.sin(angle))
        item._rasp_tangential_unit = QPointF(-math.sin(angle), math.cos(angle))
        item._rasp_group_delta = QPointF()
    root._rasp_layout_labels = labels
    root._rasp_layout_pies = []
    root._rasp_layout_tips = []
    for node, branch in n2i.items():
        if node.is_leaf() and not getattr(node, "_rasp_dummy", False):
            marker = branch.mapped_items[0]
            if marker is not None:
                marker.setTransformOriginPoint(marker.boundingRect().center())
                root._rasp_layout_tips.append(marker)
    if has_pies:
        for node, branch in n2i.items():
            if node.is_leaf() or getattr(node, "_rasp_dummy", False):
                continue
            face = n2f[node]["float"]
            # Unpinned selection targets are not pies and must not grow with pie size.
            item = face if face.w and face.h else None
            if item is not None:
                item.setTransformOriginPoint(item.boundingRect().center())
                item._rasp_symbol_node = node
                root._rasp_layout_pies.append((item, key_for_node(node)))
        floating = [(item, key) for item, key in root._rasp_layout_pies
                    if item.parentItem() is not None and hasattr(item, "w")]
        if floating:
            front = max(item.zValue() for item, _ in floating) + 1.0
            for item, key in floating:
                if key == selected_key:
                    item.setZValue(front)
    root._rasp_unedited_bounds = root.childrenBoundingRect()
    return apply_tree_layout(root, state, style.mode)


def copy_tree_layout(value):
    validate_tree_layout(value)
    result = deepcopy(value)
    result.setdefault("legend", default_legend_layout())
    result.setdefault("tip_scale", 1.0)
    result.setdefault("label_fonts", {})
    result.setdefault("node_label_fonts", {})
    groups = result.setdefault("group_offsets", {})
    for mode in ("r", "c"):
        groups.setdefault(mode, {})
    return result


def convert_legacy_overview_sizes(state, controls, selected, result):
    dots = "node_symbol_mode" not in controls and "auto_overview_from" not in controls
    base = 3. if dots and controls["range_color_mode"] != "biogeobears" else 6.
    scale, overrides = state["pie_scale"], state["node_pie_scales"]
    converted = {}
    for key, node in result.node_results.items():
        diameter = 16. if key == selected else base
        if dots and key != selected and controls["range_color_mode"] == "composition" and node.pie_percents:
            labels = node.pie_labels or []
            index = max(range(len(node.pie_percents)), key=node.pie_percents.__getitem__)
            members = (getattr(result, "state_area_members", {}) or {}).get(labels[index], []) if index < len(labels) else []
            if sum(a in (getattr(result, "area_colors", {}) or {}) for a in members) > 1:
                diameter = 6.
        if key in overrides or diameter != base:
            converted[key] = overrides.get(key, scale) * diameter / 24.
    state.update(pie_scale=scale*base/24., node_pie_scales=converted, automatic_pie_size=False)
