from typing import Callable, Optional

from infrastructure.tree.selected_node_info import SelectedNodeInfo


class _DummyPropTable:
    def update_properties(self, node) -> None:
        pass


class ETEAdapter:
    LARGE_TREE_THRESHOLD = 150

    def __init__(self) -> None:
        # 当前树对象
        self.tree = None
        self.tree_style = None

        # 当前图形场景 / 视图
        self._scene = None
        self._view = None
        self._leaf_count = 0

        # 最近一次载入的 Newick 文本
        self._last_newick = ""

        # 树显示模式
        self._tree_mode = "r"
        self._arc_start = 0
        self._arc_span = 359

        # 视图显示开关
        self._show_leaf_name = True
        self._show_branch_length = False
        self._show_branch_support = False
        self.branch_mode = "phylogram"
        self.branch_unit = "unknown"
        self.branch_length_span = 0.0
        self.display_root_age = None
        self._legend_entries = []
        self._legend_title = "State legend"
        self._branch_vertical_margin = 2
        self._display_profile = "auto"
        self.rectangular_spacing_sizes = None
        self.pinned_pies = set()
        self.branch_occupancy = None
        self._range_color_mode = "independent"
        self._node_symbol_mode = "pie"

        # 当前被外部选中的内部节点（用 clade_key 标识）
        self._selected_clade_key = ""
        self._picker_nodes = None
        self._picker_target = None

        # 结果与叶节点状态
        self._diva_result = None
        self._continuous_result = None
        self._leaf_state_map = {}
        self._leaf_state_colors = {}
        self._clade_signature_cache = {}

        # 点击回调
        self._click_callback = None

        # 饼图与叶节点样式
        self._pie_size = 24
        from infrastructure.tree.tree_figure_layout import default_tree_layout
        self._manual_layout = default_tree_layout()
        self._layout_explicit = False
        self._pie_shift_x = 6
        self._leaf_node_size = 10
        self._continuous_leaf_node_size = 14
        self._continuous_internal_node_size = 11
        self._continuous_selection_ring_size = 28
        self._continuous_selection_ring_width = 3
        self._continuous_branch_width = 5

    def load_newick(self, newick_text: str) -> None:
        from ete3 import Tree

        self._last_newick = newick_text
        if any(char in newick_text for char in ("'", '"', "[")):
            # Native engine trees use quoted names, including escaped apostrophes.
            from infrastructure.biogeo_rs.input_settings import parse_engine_tree
            self.tree = parse_engine_tree(newick_text, preserve_annotations=True)
        else:
            self.tree = Tree(newick_text, format=1)
        self.set_tree(self.tree)

    def set_tree(self, tree) -> None:
        from domain.services.tree_branch_scale import TIME_UNITS, branch_length_span
        self.tree = tree
        self.rectangular_spacing_sizes = None
        self.branch_length_span = branch_length_span(tree) if tree is not None else 0.0
        self.branch_unit = getattr(tree, "_rasp_branch_unit", "unknown")
        self.branch_mode = ("cladogram" if not self.branch_length_span else
                            "chronogram" if self.branch_unit in TIME_UNITS else "phylogram")
        self.display_root_age = None
        if self.tree is not None:
            self._leaf_count = sum(1 for _node in self.tree.iter_leaves())
            self._assign_node_ids()
        else:
            self._leaf_count = 0
        if not self._layout_explicit:
            self._manual_layout = self.default_tree_layout()
        self.tree_style = self._build_tree_style()

    def _assign_node_ids(self) -> None:
        if self.tree is None:
            return

        self._clade_signature_cache = {}
        counter = 1
        for node in self.tree.traverse():
            node._rasp_id = f"N{counter:04d}"
            counter += 1

    def _build_tree_style(self):
        from ete3 import TreeStyle

        overview = self._use_overview_profile()
        ts = TreeStyle()
        # Leaf labels are added explicitly in the layout callback so the tip
        # state marker always stays inside the label in both tree modes.
        ts.show_leaf_name = False
        ts.show_branch_length = False
        ts.show_branch_support = False
        ts.rasp_annotation_layout = self._add_annotations
        ts.show_scale = False
        ts.force_topology = self.branch_mode == "cladogram"
        ts.rasp_metric_rectangular = self._tree_mode == 'r'
        span = self.branch_length_span
        if ts.force_topology and self.tree is not None:
            from domain.services.tree_branch_scale import aligned_cladogram_lengths
            span, ts.rasp_cladogram_lengths = aligned_cladogram_lengths(self.tree)
        ts.complete_branch_lines_when_necessary = bool(self._continuous_result is not None)
        ts.extra_branch_line_type = 1
        ts.extra_branch_line_color = "#b8b8b8"
        ts.draw_guiding_lines = False
        ts.layout_fn = self._layout_node

        ts.mode = self._tree_mode
        ts.arc_start = self._arc_start
        ts.arc_span = self._arc_span

        ts.min_leaf_separation = 1 if overview else 6
        ts.branch_vertical_margin = 0 if overview else self._branch_vertical_margin
        if self._tree_mode == "r":
            ts.tree_width = 600
            if not overview:
                from PyQt5.QtGui import QFont, QFontMetricsF, QGuiApplication
                # Reserve one line for branch values even with tip names off;
                # showing support later must not shrink it or shift the tree.
                if isinstance(QGuiApplication.instance(), QGuiApplication):
                    ts.min_leaf_separation = QFontMetricsF(QFont("Arial", 8)).height()
                if self._diva_result is not None:
                    ts.rasp_rectangular_spacing = self._space_rectangular_symbols
            if span:
                ts.scale = 600.0 / span
        ts.allow_face_overlap = bool(overview)
        ts.root_opening_factor = 0.04 if overview else 0.25
        if self._tree_mode == "c" and self.tree is not None:
            # A stable tree radius independent of name/number dimensions.
            ts.scale = (550.0 if self.is_large_tree() else 360.0) / span if span > 0 else 1.0
            ts.allow_face_overlap = True
        ts.margin_left = 10
        ts.margin_right = 10
        ts.margin_top = 10
        ts.margin_bottom = 10

        return ts

    def get_leaf_count(self) -> int:
        return int(self._leaf_count)

    def is_large_tree(self) -> bool:
        return self.get_leaf_count() >= self.LARGE_TREE_THRESHOLD

    def set_display_profile(self, profile: str) -> None:
        profile = str(profile or "auto").strip().lower()
        if profile not in ("auto", "overview", "detailed", "selected", "occupancy"):
            raise ValueError("Unsupported tree display profile: %s" % profile)
        if profile == "occupancy" and self.branch_occupancy is None:
            raise ValueError("Branch occupancy requires matching stochastic histories.")
        if profile != self._display_profile:
            self.rectangular_spacing_sizes = None
        self._display_profile = profile
        if self._manual_layout.get("automatic_pie_size"):
            self._manual_layout["pie_scale"] = self.default_tree_layout()["pie_scale"]
        self.tree_style = self._build_tree_style()

    def set_range_color_mode(self, mode: str) -> None:
        normalized = str(mode or "independent").strip().lower()
        if normalized not in ("independent", "biogeobears", "composition"):
            raise ValueError("Unsupported range color mode: %s" % mode)
        self._range_color_mode = normalized
        self.tree_style = self._build_tree_style()

    def set_node_symbol_mode(self, mode: str) -> None:
        normalized = str(mode or "pie").strip().lower()
        if normalized not in ("pie", "ring"):
            raise ValueError("Unsupported node symbol mode: %s" % mode)
        self._node_symbol_mode = normalized

    def get_display_profile(self) -> str:
        return self._display_profile

    def _use_overview_profile(self) -> bool:
        if self._display_profile in ("overview", "selected", "occupancy"):
            return True
        if self._display_profile == "detailed":
            return False
        return self.is_large_tree()

    def set_show_leaf_name(self, flag: bool) -> None:
        self._show_leaf_name = bool(flag)

    def set_show_branch_length(self, flag: bool) -> None:
        self._show_branch_length = bool(flag)

    def set_show_branch_support(self, flag: bool) -> None:
        self._show_branch_support = bool(flag)

    def set_topology_only(self, enabled: bool) -> None:
        self.set_branch_mode("cladogram" if enabled else "phylogram")

    def set_branch_mode(self, mode):
        from domain.services.tree_branch_scale import TREE_MODES, TIME_UNITS
        if mode not in TREE_MODES or (mode != "cladogram" and not self.branch_length_span):
            raise ValueError("This view requires complete branch lengths with a positive span.")
        if mode == "chronogram" and self.branch_unit not in TIME_UNITS:
            raise ValueError("A chronogram requires time-calibrated input branch lengths.")
        self.branch_mode = mode
        self.tree_style = self._build_tree_style()

    def set_legend_data(self, entries, title):
        self._legend_entries = [(str(label), list(colors)) for label, colors in entries]
        self._legend_title = str(title)
        root = self.layout_root()
        if root is not None:
            root._rasp_legend_entries = self._legend_entries
            root._rasp_legend_title = self._legend_title
            explicit = self._layout_explicit
            self.set_tree_layout(self._manual_layout)
            self._layout_explicit = explicit

    def set_branch_vertical_margin(self, value: int) -> None:
        self._branch_vertical_margin = int(value)
        self.tree_style = self._build_tree_style()

    def set_tree_mode(self, mode: str) -> None:
        mode = (mode or "r").strip().lower()
        if mode not in ("r", "c"):
            raise ValueError(f"Unsupported tree mode: {mode}")
        self._tree_mode = mode
        self.tree_style = self._build_tree_style()

    def set_circular_enabled(self, enabled: bool) -> None:
        self._tree_mode = "c" if enabled else "r"
        self.tree_style = self._build_tree_style()

    def set_circular_arc(self, arc_start: int = 0, arc_span: int = 359) -> None:
        self._arc_start = int(arc_start)
        self._arc_span = int(arc_span)
        self.tree_style = self._build_tree_style()

    def apply_diva_result(self, diva_result) -> None:
        if self._diva_result is not diva_result:
            self.rectangular_spacing_sizes = None
        self._diva_result = diva_result
        self._continuous_result = None
        if not self._layout_explicit:
            self._manual_layout = self.default_tree_layout()
        self.tree_style = self._build_tree_style()

    def apply_continuous_result(self, continuous_result) -> None:
        self._continuous_result = continuous_result
        self._diva_result = None
        if not self._layout_explicit:
            self._manual_layout = self.default_tree_layout()
        self.tree_style = self._build_tree_style()

    def apply_leaf_states(self, leaf_state_map: dict, state_colors: dict) -> None:
        self._leaf_state_map = dict(leaf_state_map or {})
        self._leaf_state_colors = dict(state_colors or {})
        self.tree_style = self._build_tree_style()

    def tip_state_legend(self) -> list:
        if self.tree is None or self._continuous_result is not None:
            return []
        states = {self._leaf_state_map.get(str(leaf.name), "") for leaf in self.tree.iter_leaves()}
        return [(state, [self._leaf_state_colors.get(state, "#808080")])
                for state in sorted(states) if state]

    def _build_clade_signature(self, node) -> str:
        cache_key = id(node)
        cached = self._clade_signature_cache.get(cache_key)
        if cached is not None:
            return str(cached)
        leaf_names = sorted(
            str(leaf.name).strip()
            for leaf in node.iter_leaves()
            if str(getattr(leaf, "name", "")).strip()
        )
        signature = "|".join(leaf_names)
        self._clade_signature_cache[cache_key] = signature
        return signature

    def _base_branch_color(self) -> str:
        return "#5e6b77" if self._use_overview_profile() else "#000000"

    def _annotation_flags(self):
        return {"names": self._show_leaf_name, "lengths": self._show_branch_length,
                "support": self._show_branch_support}

    def _add_annotations(self, parent, n2i, n2f, style):
        if self._display_profile == "occupancy" or self._continuous_result is not None:
            from infrastructure.tree.child_branch_connectors import color_connectors
            color_connectors(n2i, style.mode == "c")
        from infrastructure.tree.tree_annotations import add_tree_annotations
        from infrastructure.tree.tree_figure_layout import register_tree_layout
        bounds = add_tree_annotations(parent, n2i, n2f, style, self._annotation_flags(), self._font_for_node)
        bounds = bounds.united(register_tree_layout(
            parent, n2i, n2f, style, self._build_clade_signature,
            self._diva_result is not None, self._manual_layout,
            selected_key=self._selected_clade_key,
        ))
        if self.branch_mode != "cladogram" and self.branch_length_span:
            from infrastructure.tree.tree_distance_axis import TreeDistanceAxis
            root = n2i[self.tree]
            left = root.content.mapToItem(parent, root.branch_length, root.center).x()
            circular = style.mode == "c"
            span = self.branch_length_span
            if circular:
                import math
                span = 10.0 ** math.floor(math.log10(span)) or span
                left = parent._rasp_unedited_bounds.center().x() - span * style._scale / 2
            parent._rasp_distance_axis = TreeDistanceAxis(
                left, left + span * style._scale,
                parent._rasp_unedited_bounds.bottom() + 14,
                span, self.display_root_age, parent,
                unit=self.branch_unit if self.branch_mode == "chronogram" else None, duration_bar=circular)
            axis = parent._rasp_distance_axis
            axis_bounds = axis.mapRectToParent(axis.boundingRect())
            parent._rasp_unedited_bounds = parent._rasp_unedited_bounds.united(axis_bounds)
            bounds = bounds.united(axis_bounds)
        from infrastructure.tree.tree_canvas_legend import TreeCanvasLegend, apply_canvas_legend
        parent._rasp_legend_entries = self._legend_entries
        parent._rasp_legend_title = self._legend_title
        parent._rasp_legend_mode = style.mode
        parent._rasp_canvas_legend_item = TreeCanvasLegend(parent)
        return bounds.united(apply_canvas_legend(parent, self._manual_layout["legend"]))

    def set_display_root_age(self, value):
        self.display_root_age = value
        axis = getattr(self.layout_root(), '_rasp_distance_axis', None)
        if axis is not None:
            axis.set_root_age(value)

    def tree_layout(self):
        from infrastructure.tree.tree_figure_layout import copy_tree_layout
        return copy_tree_layout(self._manual_layout)

    def _space_rectangular_symbols(self, tree, items, faces):
        from infrastructure.tree.rectangular_spacing import space_result_symbols
        if self.rectangular_spacing_sizes is None:
            state = self._manual_layout
            self.rectangular_spacing_sizes = dict(pie_scale=state["pie_scale"], tip_scale=state["tip_scale"],
                                                  node_pie_scales=dict(state["node_pie_scales"]))
        space_result_symbols(tree, items, faces, self._build_clade_signature, **self.rectangular_spacing_sizes)

    def default_tree_layout(self):
        from infrastructure.tree.tree_figure_layout import default_tree_layout
        state = default_tree_layout()
        # Keep dense-tree overview markers compact, and leave saved scales unchanged.
        if self._diva_result is not None:
            overview = self._display_profile == "overview" or (self._display_profile == "auto" and self.is_large_tree())
            if overview:
                state["pie_scale"] = 0.25
            elif self._display_profile in ("selected", "occupancy") or self.get_leaf_count() <= 20:
                state["pie_scale"] = 1.0
            else:
                state["pie_scale"] = 0.8
            state["tip_scale"] = 1.2
            state["automatic_pie_size"] = True
        return state

    def reset_tree_layout(self):
        self.set_tree_layout(self.default_tree_layout())
        self._layout_explicit = False

    def layout_root(self):
        if self._scene is not None:
            items = list(self._scene.master_item.childItems())
            while items:
                item = items.pop()
                if hasattr(item, "_rasp_layout_labels"):
                    return item
                items.extend(item.childItems())
        return None

    def set_tree_layout(self, state, apply_to_scene=True):
        from infrastructure.tree.tree_figure_layout import apply_tree_layout, copy_tree_layout
        self._manual_layout = copy_tree_layout(state)
        self._layout_explicit = True
        root = self.layout_root() if apply_to_scene else None
        if root is not None:
            bounds = apply_tree_layout(root, self._manual_layout, self._tree_mode)
            # Recompute the edit envelope, so undo/reset removes empty canvas
            # left by distant labels without rebuilding branch geometry.
            center = self._view.mapToScene(self._view.viewport().rect().center())
            scene_bounds = root.mapRectToScene(root._rasp_unedited_bounds.united(bounds))
            scene_bounds.adjust(-self.tree_style.margin_left, -self.tree_style.margin_top,
                                self.tree_style.margin_right, self.tree_style.margin_bottom)
            for item in root.parentItem().childItems():
                if item is not root:
                    scene_bounds = scene_bounds.united(item.sceneBoundingRect())
            self._scene.setSceneRect(scene_bounds)
            self._view.centerOn(center)
            self._view.viewport().update()

    def update_annotation_visibility(self, kind):
        if self._scene is None or (kind == "names" and self._tree_mode != "c"):
            return False
        flags = self._annotation_flags()
        for item in self._scene.items():
            if hasattr(item, "_rasp_annotations"):
                for label in item._rasp_annotations:
                    label.setVisible(flags[label.kind])
                self._view.viewport().update()
                return True
        return False

    def resolved_label_font(self, kind, key=None):
        from infrastructure.tree.tree_label_fonts import label_font
        return label_font(self._manual_layout, kind, key, self._tree_mode == "c", self._use_overview_profile())

    def _font_for_node(self, kind, node):
        from infrastructure.tree.tree_label_fonts import label_key
        key = label_key(node, self._build_clade_signature(node)) if self._manual_layout.get("node_label_fonts") else None
        return self.resolved_label_font(kind, key)

    def _add_leaf_name_face(self, node, taxon_name: str) -> None:
        if self._tree_mode == "c" or not self._show_leaf_name or not taxon_name:
            return
        from ete3 import TextFace, faces

        overview = self._use_overview_profile()
        font = self._font_for_node("names", node)
        label = TextFace(taxon_name, ftype=font.family(), fsize=font.pointSize(),
                         bold=font.bold(), fstyle="italic" if font.italic() else "normal", fgcolor="#222222")
        label.margin_left = 3 if overview else 5
        faces.add_face_to_node(label, node, column=1, position="branch-right")

    def _reset_leaf_node_style(self, node) -> None:
        overview = self._use_overview_profile()
        node.img_style["size"] = 2 if overview else 3
        node.img_style["shape"] = "circle"
        node.img_style["fgcolor"] = "#6f7780" if overview else "black"
        node.img_style["hz_line_color"] = self._base_branch_color()
        node.img_style["vt_line_color"] = self._base_branch_color()
        node.img_style["hz_line_width"] = 1
        node.img_style["vt_line_width"] = 1

    def occupancy_palette(self):
        from domain.services.range_state_color_mapper import RangeStateColorMapper
        areas = self.branch_occupancy["areas"]
        colors = getattr(self._diva_result, "area_colors", {}) or {}
        return {a: colors.get(a) or RangeStateColorMapper.AREA_PALETTE[i % len(RangeStateColorMapper.AREA_PALETTE)]
                for i, a in enumerate(areas)}

    def _occupancy_branch(self, node):
        from PyQt5.QtGui import QColor
        if self._display_profile != "occupancy" or node.is_root():
            return
        weights = self.branch_occupancy["edges"][self._build_clade_signature(node)]
        color = "#aab2b6"
        if weights and any(weights):
            palette = self.occupancy_palette()
            channels = [QColor(palette[a]).getRgb() for a in self.branch_occupancy["areas"]]
            total, strength = sum(weights), max(weights)
            rgb = [255.*(1.-strength) + strength*sum(w*c[i] for w, c in zip(weights, channels))/total
                   for i in range(3)]
            color = "#%02x%02x%02x" % tuple(int(round(v)) for v in rgb)
        node.img_style["hz_line_color"] = color
        node.img_style["hz_line_width"] = 2

    def _layout_leaf_node(self, node) -> None:
        self._reset_leaf_node_style(node)
        overview = self._use_overview_profile()
        taxon_name = str(getattr(node, "name", "")).strip()

        continuous_value = self._continuous_value_for_node(node)
        if continuous_value is not None:
            color = self._continuous_color(continuous_value)
            node.img_style["size"] = 3 if overview else self._continuous_leaf_node_size
            node.img_style["shape"] = "circle"
            node.img_style["fgcolor"] = color
            node.img_style["hz_line_color"] = color
            node.img_style["vt_line_color"] = color
            node.img_style["hz_line_width"] = 1 if overview else self._continuous_branch_width
            node.img_style["vt_line_width"] = 1 if overview else self._continuous_branch_width
            self._add_leaf_name_face(node, taxon_name)
            return

        state = self._leaf_state_map.get(taxon_name, "")
        self._occupancy_branch(node)

        if state:
            color = self._leaf_state_colors.get(state, "#808080")
            node.img_style["size"] = 4 if overview else self._leaf_node_size
            node.img_style["shape"] = "circle"
            node.img_style["fgcolor"] = color
        self._add_leaf_name_face(node, taxon_name)

    def _layout_continuous_node(self, node) -> None:
        from ete3 import TextFace, faces

        overview = self._use_overview_profile()
        value = self._continuous_value_for_node(node)
        color = self._continuous_color(value) if value is not None else "#777777"
        is_dummy = bool(getattr(node, "_rasp_dummy", False))
        clade_key = "" if is_dummy else self._build_clade_signature(node)
        is_selected = (
            self._selected_clade_key
            and not is_dummy
            and clade_key == self._selected_clade_key
        )

        node.img_style["shape"] = "circle"
        node.img_style["fgcolor"] = color
        node.img_style["bgcolor"] = "transparent"
        node.img_style["size"] = 0 if is_dummy else (3 if overview else self._continuous_internal_node_size)
        node.img_style["hz_line_color"] = color
        node.img_style["vt_line_color"] = color
        node.img_style["hz_line_width"] = 1 if overview else self._continuous_branch_width
        node.img_style["vt_line_width"] = 1 if overview else self._continuous_branch_width
        node._rasp_selection_ring = bool(is_selected)
        node._rasp_selection_ring_size = int(self._continuous_selection_ring_size)
        node._rasp_selection_ring_width = int(self._continuous_selection_ring_width)
        node._rasp_selection_ring_color = "#e02020"

        if is_dummy:
            return
        marker_groups = [] if overview else self._continuous_marker_groups(clade_key)
        for index, group in enumerate(marker_groups):
            label = str(group.get("short_label", "") or group.get("name", "") or "").strip()
            if not label:
                continue
            face_color = str(group.get("color", "") or "#222222").strip()
            text_color = self._contrasting_text_color(face_color)
            face = TextFace(" %s " % label, fsize=8, fgcolor=text_color)
            face.inner_background.color = face_color
            face.margin_left = 3
            face.margin_right = 3
            face.margin_top = 1
            face.margin_bottom = 1
            faces.add_face_to_node(face, node, column=index, position="branch-top")

    def _continuous_value_for_node(self, node):
        if self._continuous_result is None:
            return None
        if hasattr(node, "_rasp_continuous_value"):
            try:
                return float(getattr(node, "_rasp_continuous_value"))
            except Exception:
                return None
        if node.is_leaf():
            name = str(getattr(node, "name", "") or "").strip()
            values = dict(getattr(self._continuous_result, "plot_tip_values", {}) or {}) or dict(getattr(self._continuous_result, "tip_values", {}) or {})
            if name not in values:
                return None
            try:
                return float(values[name])
            except Exception:
                return None
        clade_key = self._build_clade_signature(node)
        plot_node_values = dict(getattr(self._continuous_result, "plot_node_values", {}) or {})
        if clade_key in plot_node_values:
            try:
                return float(plot_node_values[clade_key])
            except Exception:
                return None
        node_result = self._continuous_result.get_node_result(clade_key)
        if node_result is None:
            return None
        try:
            return float(getattr(node_result, "mean", 0.0) or 0.0)
        except Exception:
            return None

    def _continuous_color(self, value) -> str:
        try:
            value = float(value)
        except Exception:
            return "#777777"
        if self._continuous_result is None:
            return "#777777"
        vmin = float(getattr(self._continuous_result, "color_scale_min", 0.0) or 0.0)
        vmax = float(getattr(self._continuous_result, "color_scale_max", vmin + 1.0) or (vmin + 1.0))
        if vmax <= vmin:
            vmax = vmin + 1.0
        t = max(0.0, min(1.0, (value - vmin) / (vmax - vmin)))
        palette = self._continuous_palette()
        if len(palette) <= 1:
            return palette[0] if palette else "#777777"
        scaled = t * float(len(palette) - 1)
        left_index = int(scaled)
        if left_index >= len(palette) - 1:
            return palette[-1]
        local_t = scaled - float(left_index)
        return self._interpolate_hex(palette[left_index], palette[left_index + 1], local_t)

    def _continuous_palette(self):
        if self._continuous_result is None:
            return ["#440154", "#414487", "#2A788E", "#22A884", "#7AD151", "#FDE725"]
        order = list(getattr(self._continuous_result, "state_order", []) or [])
        colors = dict(getattr(self._continuous_result, "state_colors", {}) or {})
        palette = [
            str(colors.get(label, "") or "").strip()
            for label in order
            if str(colors.get(label, "") or "").strip()
        ]
        return palette or ["#440154", "#414487", "#2A788E", "#22A884", "#7AD151", "#FDE725"]

    def _interpolate_hex(self, left: str, right: str, t: float) -> str:
        t = max(0.0, min(1.0, float(t)))
        left = str(left or "#000000").lstrip("#")
        right = str(right or "#ffffff").lstrip("#")
        lr, lg, lb = int(left[0:2], 16), int(left[2:4], 16), int(left[4:6], 16)
        rr, rg, rb = int(right[0:2], 16), int(right[2:4], 16), int(right[4:6], 16)
        r = int(round(lr + (rr - lr) * t))
        g = int(round(lg + (rg - lg) * t))
        b = int(round(lb + (rb - lb) * t))
        return "#%02x%02x%02x" % (r, g, b)

    def _continuous_marker_groups(self, clade_key: str):
        if self._continuous_result is None or not clade_key:
            return []
        stats = dict(getattr(self._continuous_result, "model_statistics", {}) or {})
        groups = getattr(self._continuous_result, "figure_groups", None) or stats.get("figure_groups")
        if not isinstance(groups, (list, tuple)):
            return []
        output = []
        for group in groups:
            if not isinstance(group, dict):
                continue
            if group.get("show_marker_on_tree") is False:
                continue
            if str(group.get("clade_key", "") or "").strip() != clade_key:
                continue
            output.append(group)
        return output

    def _contrasting_text_color(self, color: str) -> str:
        try:
            raw = str(color or "").strip().lstrip("#")
            if len(raw) != 6:
                return "#ffffff"
            red = int(raw[0:2], 16)
            green = int(raw[2:4], 16)
            blue = int(raw[4:6], 16)
            luminance = (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0
            return "#111111" if luminance > 0.62 else "#ffffff"
        except Exception:
            return "#ffffff"

    def _layout_internal_node(self, node, node_result) -> None:
        from ete3 import faces

        from infrastructure.tree.composite_range_pie_face import CompositeRangePieFace, ClassicRangeRingFace, ProbabilityPieFace

        overview = self._use_overview_profile()
        is_selected = (
            self._selected_clade_key
            and self._build_clade_signature(node) == self._selected_clade_key
        )

        # 内部节点不显示默认圆点；分支线始终保持普通样式
        node.img_style["size"] = 0
        node.img_style["hz_line_color"] = self._base_branch_color()
        node.img_style["vt_line_color"] = self._base_branch_color()
        node.img_style["hz_line_width"] = 1
        node.img_style["vt_line_width"] = 1

        if self._display_profile in ("selected", "occupancy"):
            self._occupancy_branch(node)
            if self._build_clade_signature(node) not in self.pinned_pies:
                node.img_style["size"] = 4 if is_selected else 2
                node.img_style["fgcolor"] = "#08767b" if is_selected else node.img_style["hz_line_color"]
                return
            overview = False
        if overview and not is_selected:
            percents = list(getattr(node_result, "pie_percents", []) or [])
            colors = self._display_pie_colors(node_result)
            if percents:
                top_index = max(range(len(percents)), key=lambda index: float(percents[index] or 0.0))
                dominant = max(0.0, min(100.0, float(percents[top_index] or 0.0)))
                marker_values = [dominant, 100.0 - dominant]
                labels = list(getattr(node_result, "pie_labels", []) or [])
                label = labels[top_index] if top_index < len(labels) else ""
                area_colors = dict(getattr(self._diva_result, "area_colors", {}) or {})
                state_members = dict(getattr(self._diva_result, "state_area_members", {}) or {})
                member_colors = [
                    area_colors[area]
                    for area in list(state_members.get(label, []) or [])
                    if area in area_colors
                ]
                if self._range_color_mode == "composition" and len(member_colors) > 1:
                    marker = CompositeRangePieFace(
                        marker_values,
                        width=self._pie_size,
                        height=self._pie_size,
                        color_patterns=[member_colors, ['#ffffff']],
                        line_color="#666666",
                    )
                    faces.add_face_to_node(marker, node, column=0, position="float")
                    return
                color = colors[top_index] if top_index < len(colors) else "#808080"
                marker = ProbabilityPieFace(marker_values, width=self._pie_size, height=self._pie_size, colors=[color, '#ffffff'])
                faces.add_face_to_node(marker, node, column=0, position="float")
            return

        # Selection changes only the outer outline, never sector colors or size.
        labels = list(getattr(node_result, "pie_labels", []) or [])
        area_colors = dict(getattr(self._diva_result, "area_colors", {}) or {})
        state_members = dict(getattr(self._diva_result, "state_area_members", {}) or {})
        fallback_colors = self._display_pie_colors(node_result)
        color_patterns = None
        if self._range_color_mode == "composition" and area_colors and state_members:
            color_patterns = []
            for index, label in enumerate(labels):
                member_colors = [
                    area_colors[area]
                    for area in list(state_members.get(label, []) or [])
                    if area in area_colors
                ]
                if not member_colors:
                    fallback = fallback_colors[index] if index < len(fallback_colors) else "#808080"
                    member_colors = [fallback]
                color_patterns.append(member_colors)
        if self._node_symbol_mode == "ring":
            pie = ClassicRangeRingFace(
                node_result.pie_percents,
                width=self._pie_size,
                height=self._pie_size,
                color_patterns=color_patterns or [[color] for color in fallback_colors],
                center_label=self._result_node_label(node, node_result),
                line_color="#666666",
                selected=bool(is_selected),
            )
        elif color_patterns is not None:
            pie = CompositeRangePieFace(
                node_result.pie_percents,
                width=self._pie_size,
                height=self._pie_size,
                color_patterns=color_patterns,
                line_color="#666666",
                selected=bool(is_selected),
            )
        else:
            pie = ProbabilityPieFace(
                node_result.pie_percents,
                width=self._pie_size,
                height=self._pie_size,
                colors=fallback_colors,
                selected=bool(is_selected),
            )
        pie.opacity = 1.0
        pie.margin_left = 0

        faces.add_face_to_node(pie, node, column=0, position="float")

    def _result_node_label(self, node, node_result) -> str:
        label = getattr(node_result, "display_node_id", None) or getattr(node_result, "diva_node_id", None)
        if not label:
            key = self._build_clade_signature(node)
            for name in ("reference_node_ids", "reference_diva_node_ids"):
                label = dict(getattr(self._diva_result, name, {}) or {}).get(key)
                if label:
                    break
        text = str(label or "").strip()
        return text[5:].strip() if text.lower().startswith("node ") else text

    def _display_pie_colors(self, node_result) -> list:
        labels = list(getattr(node_result, "pie_labels", []) or [])
        if self._range_color_mode == "independent" and self._diva_result is not None:
            independent = dict(
                getattr(self._diva_result, "independent_state_colors", {}) or {}
            )
            if independent:
                return [independent.get(label, "#808080") for label in labels]
        if self._range_color_mode == "biogeobears" and self._diva_result is not None:
            mixed = dict(
                getattr(self._diva_result, "biogeobears_state_colors", {}) or {}
            )
            if mixed:
                return [mixed.get(label, "#808080") for label in labels]
        return list(getattr(node_result, "pie_colors", []) or [])

    def set_picker_clade(self, tips):
        self._picker_target = self.tree.get_common_ancestor(tips) if tips else None
        self._picker_nodes = set(self._picker_target.traverse()) if self._picker_target else set()

    def _style_picker_node(self, node):
        if self._picker_nodes is None:
            return
        if not node.is_leaf():
            node.img_style["size"] = 8 if node is self._picker_target else 5
            node.img_style["fgcolor"] = "#176c73" if node in self._picker_nodes else "#52676e"
        if node in self._picker_nodes:
            for key in ("hz", "vt"):
                node.img_style[key + "_line_color"] = "#176c73"
                node.img_style[key + "_line_width"] = 2

    def _layout_node(self, node) -> None:
        # ETE3 moves crowded circular-layout items outwards to avoid overlap.
        # Labels may move, but a node marker must remain on the actual branch end.
        node._rasp_anchor_marker_at_branch_end = self._tree_mode == "c"

        if node.is_leaf():
            self._layout_leaf_node(node)
            self._style_picker_node(node)
            return

        if self._continuous_result is not None:
            self._layout_continuous_node(node)
            return

        node.img_style["size"] = 0
        node.img_style["shape"] = "circle"
        node.img_style["fgcolor"] = "black"
        node.img_style["hz_line_color"] = self._base_branch_color()
        node.img_style["vt_line_color"] = self._base_branch_color()
        node.img_style["hz_line_width"] = 1
        node.img_style["vt_line_width"] = 1

        if self._diva_result is None:
            self._style_picker_node(node)
            return

        clade_key = self._build_clade_signature(node)
        node_result = self._diva_result.get_node_result(clade_key)
        if node_result is None:
            self._occupancy_branch(node)
            return
        if not node_result.pie_percents and (
            self._node_symbol_mode != "ring" or not self._result_node_label(node, node_result)
        ):
            self._occupancy_branch(node)
            return

        self._layout_internal_node(node, node_result)

    def get_tree_summary(self) -> str:
        if self.tree is None:
            return "No tree loaded"

        leaf_names = self.tree.get_leaf_names()
        return f"Tree loaded: tips={len(leaf_names)}, taxa={leaf_names}"

    def show_tree_window(self) -> None:
        if self.tree is None:
            raise ValueError("No tree is available to display.")
        self.tree.show(tree_style=self.tree_style)

    def build_embedded_view(self):
        if self.tree is None:
            raise ValueError("No tree is available to display.")

        from ete3.treeview.qt4_gui import _TreeView
        from ete3.treeview.qt4_render import _TreeScene

        scene = _TreeScene()
        scene.init_values(self.tree, self.tree_style, {}, {})
        scene.draw()

        view = _TreeView(scene)
        scene.view = view
        view.prop_table = _DummyPropTable()

        self._scene = scene
        self._view = view
        return view

    def fit_to_view(self) -> None:
        if self._view is None or self._view.scene() is None:
            return

        from PyQt5.QtCore import Qt

        view = self._view
        rect = view.scene().sceneRect()
        if rect.isEmpty():
            return

        view.resetTransform()
        if self.is_large_tree() and self._tree_mode == "r":
            viewport_width = max(1.0, float(view.viewport().width()) - 24.0)
            scale = viewport_width / max(1.0, float(rect.width()))
            scale = max(0.05, min(8.0, scale))
            view.scale(scale, scale)
            visible_height = max(1.0, float(view.viewport().height()) / scale)
            center_y = float(rect.top()) + min(float(rect.height()), visible_height) / 2.0
            view.centerOn(float(rect.center().x()), center_y)
        else:
            view.fitInView(rect, Qt.KeepAspectRatio)

    def _redraw_in_place(self) -> None:
        if self.tree is None or self._scene is None or self._view is None:
            return

        view = self._view
        transform = view.transform()
        h_value = view.horizontalScrollBar().value()
        v_value = view.verticalScrollBar().value()

        self.tree_style = self._build_tree_style()
        self._scene.init_values(self.tree, self.tree_style, {}, {})
        self._scene.draw()

        view.setTransform(transform)
        view.horizontalScrollBar().setValue(h_value)
        view.verticalScrollBar().setValue(v_value)
        view.viewport().update()

    def extract_node_from_item(self, item) -> Optional[object]:
        visited = set()
        current = item

        candidate_attrs = [
            "node",
            "n",
            "_node",
            "item_node",
            "tree_node",
            "face_node",
        ]

        while current is not None and id(current) not in visited:
            visited.add(id(current))

            for attr in candidate_attrs:
                if hasattr(current, attr):
                    value = getattr(current, attr)
                    if value is not None:
                        return value

            for attr in ["obj", "_obj", "face", "_face"]:
                if hasattr(current, attr):
                    holder = getattr(current, attr)
                    if holder is not None:
                        for node_attr in candidate_attrs:
                            if hasattr(holder, node_attr):
                                value = getattr(holder, node_attr)
                                if value is not None:
                                    return value

            parent_method = getattr(current, "parentItem", None)
            if callable(parent_method):
                current = parent_method()
            else:
                current = None

        return None

    def node_at_view_position(self, view, position):
        # Overlapping basal pies must be picked by their centers, not draw order.
        hits = view.items(position)
        if hits and hasattr(hits[0], "_rasp_label_kind"):
            return self.extract_node_from_item(hits[0])
        candidates = []
        seen = set()
        for hit in hits:
            current = hit
            while current is not None:
                node = getattr(current, "_rasp_symbol_node", None)
                if node is not None:
                    if id(current) not in seen:
                        seen.add(id(current))
                        center = view.mapFromScene(current.mapToScene(current.boundingRect().center()))
                        delta = center - position
                        candidates.append((delta.x() ** 2 + delta.y() ** 2, node))
                    break
                current = current.parentItem()
        if candidates:
            return min(candidates, key=lambda entry: entry[0])[1]
        return self.extract_node_from_item(hits[0]) if hits else None

    def build_selected_node_info(self, node: object) -> SelectedNodeInfo:
        name = getattr(node, "name", "") or "<internal node>"
        node_id = getattr(node, "_rasp_id", "") or "<unassigned ID>"
        clade_signature = self._build_clade_signature(node)

        is_leaf = False
        children_count = 0

        is_leaf_method = getattr(node, "is_leaf", None)
        if callable(is_leaf_method):
            try:
                is_leaf = bool(is_leaf_method())
            except Exception:
                is_leaf = False

        children = getattr(node, "children", None)
        if children is not None:
            try:
                children_count = len(children)
            except Exception:
                children_count = 0

        return SelectedNodeInfo(
            node_id=node_id,
            name=name,
            is_leaf=is_leaf,
            children_count=children_count,
            clade_signature=clade_signature,
        )

    def bind_click_callback(self, callback: Callable[[dict], None]) -> None:
        self._click_callback = callback

        if self._view is None:
            raise ValueError("The tree view has not been built; click events cannot be bound.")

        view = self._view
        original_mouse_release = view.mouseReleaseEvent
        adapter = self

        def patched_mouse_release(event):
            original_mouse_release(event)

            try:
                item = view.itemAt(event.pos())
                if item is None:
                    callback({"error": "No recognizable node was clicked."})
                    return

                node = adapter.node_at_view_position(view, event.pos())
                if node is None:
                    callback({"error": "A graphic item was clicked, but no corresponding node was identified."})
                    return

                if bool(getattr(node, "_rasp_dummy", False)):
                    callback({"error": "Clicked a rendered gradient segment, not an analysis node."})
                    return

                info = adapter.build_selected_node_info(node)
                payload = info.to_dict()
                if adapter._picker_nodes is not None:
                    payload["tip_names"] = node.get_leaf_names()
                callback(payload)
            except Exception as exc:
                callback({"error": f"Node identification failed: {exc}"})

        view.mouseReleaseEvent = patched_mouse_release

    def get_leaf_names(self):
        if self.tree is None:
            return []
        return self.tree.get_leaf_names()

    def get_tree(self):
        return self.tree

    def export_png(self, file_path: str) -> None:
        if self.tree is None:
            raise ValueError("No tree is available to export.")
        self.tree.render(file_path, tree_style=self.tree_style, w=2000, units="px")

    def export_svg(self, file_path: str) -> None:
        if self.tree is None:
            raise ValueError("No tree is available to export.")
        self.tree.render(file_path, tree_style=self.tree_style)

    def export_pdf(self, file_path: str) -> None:
        if self.tree is None:
            raise ValueError("No tree is available to export.")
        self.tree.render(file_path, tree_style=self.tree_style)

    def select_node_by_clade_key(self, clade_key: str) -> Optional[dict]:
        self._selected_clade_key = str(clade_key or "").strip()

        if self.tree is None:
            return None

        if not self._selected_clade_key:
            return None

        matched_node = None
        for node in self.tree.traverse():
            if bool(getattr(node, "_rasp_dummy", False)):
                continue
            if node.is_leaf():
                continue
            sig = self._build_clade_signature(node)
            if sig == self._selected_clade_key:
                matched_node = node
                break

        if matched_node is None:
            return None

        info = self.build_selected_node_info(matched_node)
        return info.to_dict()
