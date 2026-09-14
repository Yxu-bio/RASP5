"""Presentation-only overrides, shared by the live tree and image exports."""
from copy import deepcopy
import math

from PyQt5.QtCore import QPointF, QRectF


def default_tree_layout():
    return {"pie_scale": 1.0, "node_pie_scales": {}, "labels": {"r": {}, "c": {}},
            "group_offsets": {"r": {}, "c": {}}}


def validate_tree_layout(value):
    def number(value, low, high):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError("Invalid tree layout value.")

    if not isinstance(value, dict):
        raise ValueError("Invalid tree layout.")
    number(value["pie_scale"], 0.25, 3.0)
    for key, scale in value["node_pie_scales"].items():
        if not isinstance(key, str):
            raise ValueError("Invalid tree layout node.")
        number(scale, 0.25, 3.0)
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
    return bounds


def register_tree_layout(root, n2i, n2f, style, key_for_node, has_pies, state):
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
        item._rasp_label_kind = item.kind
        item._rasp_base_label_pos = QPointF(item.pos())
        angle = math.radians(n2i[item.node].rotation) if style.mode == "c" else 0.0
        item._rasp_radial_unit = QPointF(math.cos(angle), math.sin(angle))
        item._rasp_tangential_unit = QPointF(-math.sin(angle), math.cos(angle))
        item._rasp_group_delta = QPointF()
    root._rasp_layout_labels = labels
    root._rasp_layout_pies = []
    if has_pies:
        for node, branch in n2i.items():
            if node.is_leaf() or getattr(node, "_rasp_dummy", False):
                continue
            face = n2f[node]["float"]
            # Overview can use a dominant-state dot instead of a full pie.
            item = face if face.w and face.h else branch.mapped_items[0]
            if item is not None:
                item.setTransformOriginPoint(item.boundingRect().center())
                root._rasp_layout_pies.append((item, key_for_node(node)))
    root._rasp_unedited_bounds = root.childrenBoundingRect()
    return apply_tree_layout(root, state, style.mode)


def copy_tree_layout(value):
    validate_tree_layout(value)
    result = deepcopy(value)
    groups = result.setdefault("group_offsets", {})
    for mode in ("r", "c"):
        groups.setdefault(mode, {})
    return result
