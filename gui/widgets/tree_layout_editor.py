"""Tree-label dragging and probability-marker sizing."""
from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtGui import QColor, QKeySequence, QPen
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFontComboBox, QFormLayout, QGraphicsRectItem, QHBoxLayout, QLabel, QSpinBox,
    QPushButton, QScrollArea, QToolButton, QUndoCommand, QUndoStack, QVBoxLayout, QWidget,
)

from infrastructure.tree.tree_figure_layout import default_tree_layout, set_label_offset
from gui.icons import icon


class _LayoutCommand(QUndoCommand):
    def __init__(self, editor, before, after, text):
        super().__init__(text)
        self.editor, self.before, self.after = editor, before, after
        self.remeasure_text = any(before[k] != after[k] for k in ("label_fonts", "node_label_fonts"))

    def undo(self):
        self.editor.apply_state(self.before, self.remeasure_text)

    def redo(self):
        self.editor.apply_state(self.after, self.remeasure_text)


class TreeLayoutEditor(QScrollArea):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.panel = window.tree_panel
        self.editing = False
        self.view = self._viewport = None
        self.label = None
        self.label_id = None
        self.outline = None
        self.drag = None
        self.legend_drag = None
        self._consume_release = False
        window.installEventFilter(self)
        self.undo_stack = QUndoStack(self)
        self.undo_stack.setUndoLimit(100)
        controls = QWidget()
        self.setWidget(controls)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setMinimumHeight(64)
        self.setMaximumHeight(220)
        layout = QVBoxLayout(controls)
        layout.setContentsMargins(6, 6, 6, 6)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.size_controls = QWidget()
        size_form = QFormLayout(self.size_controls)
        size_form.setContentsMargins(0, 0, 0, 0)
        size_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.default_size = self._spin(3.125, 300, 10, "%")
        self.node_size = self._spin(3.125, 300, 10, "%")
        for spin in (self.default_size, self.node_size):
            spin.setDecimals(3)
            spin.setMinimum(3.125)
        self.tip_size = self._spin(25, 300, 10, "%")
        self.default_size.setToolTip("100% = 24 drawing units in every view. Individual node sizes take precedence.")
        self.node_size.setToolTip("Override this node only. 100% = 24 drawing units in every view.")
        self.default_size.valueChanged.connect(lambda value: self.change_size(value, False))
        self.node_size.valueChanged.connect(lambda value: self.change_size(value, True))
        self.tip_size.setToolTip("Scale all leaf-tip circles without moving branch endpoints. Applies to both tree layouts and exports.")
        self.tip_size.valueChanged.connect(self.change_tip_size)
        size_form.addRow("All node symbols", self.default_size)
        size_form.addRow("All tip circles", self.tip_size)
        node_row = QHBoxLayout()
        node_row.addWidget(self.node_size)
        self.reset_node = self._reset_button("Reset selected node symbol to default size", self.reset_node_size)
        node_row.addWidget(self.reset_node)
        self.node_size_controls = QWidget()
        local_form = QFormLayout(self.node_size_controls)
        local_form.setContentsMargins(0, 0, 0, 0)
        local_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.selected_node_caption = QLabel("Selected node size", self.node_size_controls)
        local_form.addRow(self.selected_node_caption, node_row)
        self.reset_sizes = QPushButton("Reset symbol sizes", self.size_controls)
        self.reset_sizes.setToolTip("Reset all node and tip sizes, including individual node overrides.")
        self.reset_sizes.clicked.connect(self.reset_symbol_sizes)
        size_reset_row = QHBoxLayout()
        size_reset_row.addStretch(1)
        size_reset_row.addWidget(self.reset_sizes)
        size_form.addRow(size_reset_row)
        self.text_target = QComboBox(self)
        self.text_target.setFocusPolicy(Qt.StrongFocus)
        self.text_target.installEventFilter(self)
        for title, kind in (("Selected text", "selected"), ("All tip names", "names"),
                            ("All branch lengths", "lengths"), ("All branch support", "support")):
            self.text_target.addItem(title, kind)
        self.text_target.setCurrentIndex(self.text_target.findData("names"))
        self.text_target.setToolTip("Edit a label group, or click text on the tree to edit just that label.")
        self.text_target.currentIndexChanged.connect(self._text_target_changed)
        form.addRow("Text target", self.text_target)
        self.text_label = QLabel("None", self)
        self.text_label.setMinimumWidth(0)
        self.text_label.setMaximumWidth(180)
        form.addRow("Selected text", self.text_label)
        self.selected_text_caption = form.labelForField(self.text_label)
        self.font_family = QFontComboBox(self)
        self.font_family.setEditable(False)
        self.font_family.setMinimumContentsLength(10)
        self.font_family.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.font_family.activated.connect(self.change_font)
        form.addRow("Font", self.font_family)
        self.font_size = QSpinBox(self)
        self.font_size.setRange(4, 72)
        self.font_size.setSuffix(" pt")
        self.font_size.setKeyboardTracking(False)
        self.font_size.valueChanged.connect(self.change_font)
        font_row = QHBoxLayout()
        font_row.addWidget(self.font_size)
        self.font_bold, self.font_italic = QToolButton(self), QToolButton(self)
        for button, title, letter in ((self.font_bold, "Bold", "B"), (self.font_italic, "Italic", "I")):
            button.setText(letter)
            glyph = button.font()
            glyph.setBold(letter == "B")
            glyph.setItalic(letter == "I")
            button.setFont(glyph)
            button.setToolTip(title)
            button.setAccessibleName(title)
            button.setCheckable(True)
            button.clicked.connect(self.change_font)
            font_row.addWidget(button)
        self.reset_font = self._reset_button("Restore inherited font", self.reset_label_font)
        font_row.addWidget(self.reset_font)
        font_row.addStretch(1)
        form.addRow("Size and style", font_row)
        self.x_offset = self._spin(-10000, 10000, 1)
        self.y_offset = self._spin(-10000, 10000, 1)
        for spin in (self.x_offset, self.y_offset):
            spin.setToolTip("Offset in tree-canvas units, independent of zoom. Drag the selected text or enter an offset.")
            spin.valueChanged.connect(self.change_offset)
        self.x_caption = QLabel("X offset", self)
        self.y_caption = QLabel("Y offset", self)
        form.addRow(self.x_caption, self.x_offset)
        label_row = QHBoxLayout()
        label_row.addWidget(self.y_offset)
        self.reset_text = self._reset_button("Reset selected text position", self.reset_label)
        label_row.addWidget(self.reset_text)
        form.addRow(self.y_caption, label_row)
        layout.addLayout(form)
        buttons = QHBoxLayout()
        self.undo_action = self.undo_stack.createUndoAction(self, "Undo layout edit")
        self.redo_action = self.undo_stack.createRedoAction(self, "Redo layout edit")
        for action, icon_name, shortcut in (
            (self.undo_action, "Undo2", QKeySequence.Undo),
            (self.redo_action, "Redo2", QKeySequence.Redo),
        ):
            action.setIcon(icon(icon_name))
            action.setShortcuts(QKeySequence.keyBindings(shortcut))
            window.addAction(action)
        buttons.addStretch(1)
        self.reset_all = QPushButton("Reset label positions", self)
        self.reset_all.setToolTip("Reset manual text positions in both tree layouts. This can be undone.")
        self.reset_all.clicked.connect(self.reset_label_positions)
        buttons.addWidget(self.reset_all)
        layout.addLayout(buttons)
        layout.addStretch(1)
        self.panel.view_about_to_change.connect(self.detach_view)
        self.panel.viewport_changed.connect(self._viewport_changed)
        self.panel.view_changed.connect(self.attach_view)
        self.sync_selection()

    def _spin(self, low, high, step, suffix=""):
        spin = QDoubleSpinBox(self)
        spin.setRange(low, high)
        spin.setDecimals(1)
        spin.setSingleStep(step)
        spin.setSuffix(suffix)
        spin.setKeyboardTracking(False)
        spin.setFocusPolicy(Qt.StrongFocus)
        spin.installEventFilter(self)
        return spin

    def _reset_button(self, tooltip, callback):
        button = QToolButton(self)
        button.setIcon(icon("RotateCcw"))
        button.setToolTip(tooltip)
        button.clicked.connect(callback)
        return button

    def adapter(self):
        return getattr(self.window.renderer, "adapter", None)

    def set_editing(self, enabled):
        self.editing = bool(enabled)
        self.setVisible(self.editing)
        if not enabled:
            self.cancel_drag()
            self.select_label(None)

    def clear(self):
        self.cancel_drag()
        self.text_target.blockSignals(True)
        self.text_target.setCurrentIndex(self.text_target.findData("names"))
        self.text_target.blockSignals(False)
        self.select_label(None)
        self.undo_stack.clear()
        self.sync_selection()

    def detach_view(self):
        self.cancel_drag()
        saved_id = self.label_id
        self.select_label(None)
        self.label_id = saved_id
        if self.view is not None:
            self.view.viewport().removeEventFilter(self)
            self.view.removeEventFilter(self)
            self.view.destroyed.disconnect(self._view_destroyed)
        self.view = self._viewport = None

    def attach_view(self):
        self.view = self.panel.tree_widget
        self._viewport_changed(self.view.viewport())
        self.view.installEventFilter(self)
        self.view.destroyed.connect(self._view_destroyed)
        root = self.adapter().layout_root()
        if root is not None and self.label_id is not None:
            for item in root._rasp_layout_labels:
                if (item._rasp_font_key, item._rasp_label_kind) == self.label_id:
                    self.select_label(item)
                    break
        self.sync_selection()

    def _viewport_changed(self, viewport):
        if self.view is None or self.view is not self.panel.tree_widget:
            return
        if viewport is not self._viewport and (self.drag is not None or self.legend_drag is not None):
            self.cancel_drag()
        self._viewport = viewport
        if viewport is not None:
            viewport.installEventFilter(self)

    def _view_destroyed(self):
        self.view = self._viewport = None
        self.label = self.outline = self.drag = self.legend_drag = None
        self._consume_release = False

    def select_label(self, item):
        if self.outline is not None:
            scene = self.outline.scene()
            self.outline.setParentItem(None)
            if scene is not None:
                scene.removeItem(self.outline)
            self.outline = None
        self.label = item
        self.label_id = None if item is None else (item._rasp_font_key, item._rasp_label_kind)
        if item is not None:
            self.text_target.blockSignals(True)
            self.text_target.setCurrentIndex(0)
            self.text_target.blockSignals(False)
        if item is not None and self.editing:
            self.outline = QGraphicsRectItem(item.boundingRect(), item)
            pen = QPen(QColor("#237bb5"), 1, Qt.DashLine)
            pen.setCosmetic(True)
            self.outline.setPen(pen)
            self.outline.setAcceptedMouseButtons(Qt.NoButton)
        self.sync_selection()

    def _offset(self, state):
        key, kind = self.label._rasp_layout_key, self.label._rasp_label_kind
        return state["labels"][self.adapter()._tree_mode].get(key, {}).get(kind, [0.0, 0.0])

    def _text_target_changed(self):
        self.cancel_drag()
        self.select_label(None)

    def sync_selection(self):
        adapter = self.adapter()
        state = adapter.tree_layout() if adapter is not None else default_tree_layout()
        key = self.window.current_selected_clade_key
        has_pies = adapter is not None and adapter._diva_result is not None
        self.node_size_controls.setVisible(has_pies)
        root = adapter.layout_root() if adapter is not None else None
        has_node = bool(root is not None and any(node_key == key for _, node_key in root._rasp_layout_pies))
        values = ((self.default_size, state["pie_scale"] * 100),
                  (self.tip_size, state["tip_scale"] * 100),
                  (self.node_size, state["node_pie_scales"].get(key, state["pie_scale"]) * 100))
        for spin, value in values:
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self.default_size.setEnabled(has_pies)
        has_tips = bool(root is not None and root._rasp_layout_tips)
        self.tip_size.setEnabled(has_tips)
        self.node_size.setEnabled(has_node)
        self.reset_node.setEnabled(key in state["node_pie_scales"] and has_node)
        node_result = dict(getattr(self.window.current_result, "node_results", {}) or {}).get(key)
        node_label = str(getattr(node_result, "display_node_id", "") or getattr(node_result, "diva_node_id", "") or "").strip()
        self.selected_node_caption.setText("Node %s size" % node_label if node_label else "Selected node size")
        self.reset_sizes.setEnabled(bool(adapter is not None and (
            (has_pies and (not state.get("automatic_pie_size", False)
                           or state["pie_scale"] != adapter.default_tree_layout()["pie_scale"]
                           or bool(state["node_pie_scales"])))
            or (has_tips and state["tip_scale"] != adapter.default_tree_layout()["tip_scale"])
        )))
        target = self.text_target.currentData()
        grouped = target != "selected"
        mode = adapter._tree_mode if adapter is not None else "r"
        available = {item._rasp_label_kind for item in root._rasp_layout_labels} if root is not None else set()
        # Rectangular tip-name faces are only created when visible. Their
        # group offset can still be prepared while the name toggle is off.
        if adapter is not None and adapter.tree is not None and any(node.name for node in adapter.tree.iter_leaves()):
            available.add("names")
        for index in range(1, self.text_target.count()):
            self.text_target.model().item(index).setEnabled(self.text_target.itemData(index) in available)
        active = target in available if grouped else self.label is not None
        kind = target if grouped else self.label_id[1] if active else "names"
        font_key = self.label_id[0] if active and not grouped else None
        if adapter:
            font = adapter.resolved_label_font(kind, font_key)
            self.font_family.setCurrentFont(font)
            self.font_size.blockSignals(True)
            self.font_size.setValue(font.pointSize())
            self.font_size.blockSignals(False)
            self.font_bold.setChecked(font.bold())
            self.font_italic.setChecked(font.italic())
        for control in (self.font_family, self.font_size, self.font_bold, self.font_italic):
            control.setEnabled(active)
        specs = state["label_fonts"] if grouped else state["node_label_fonts"].get(font_key, {})
        self.reset_font.setEnabled(active and kind in specs)
        offset = (state["group_offsets"][mode].get(target, [0.0, 0.0]) if grouped else
                  self._offset(state) if active else [0.0, 0.0])
        radial = grouped and mode == "c"
        self.x_caption.setText("Radial offset" if radial else "X offset")
        self.y_caption.setText("Tangential offset" if radial else "Y offset")
        self.x_offset.setToolTip("Canvas units: positive moves outward from the center." if radial else
                                 "Canvas units: positive moves right. Individual and group offsets are added.")
        self.y_offset.setToolTip("Canvas units along each branch's local tangent: positive is clockwise." if radial else
                                 "Canvas units: positive moves down. Individual and group offsets are added.")
        self.text_label.setVisible(not grouped)
        self.selected_text_caption.setVisible(not grouped)
        for spin, value in zip((self.x_offset, self.y_offset), offset):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.setEnabled(active)
            spin.blockSignals(False)
        self.reset_text.setEnabled(active and offset != [0.0, 0.0])
        self.reset_text.setToolTip("Reset this text group's offset; keep individual adjustments." if grouped else
                                  "Reset this text's individual offset; keep the group offset.")
        text = (self.label._rasp_label_kind + ": " + self.label.text()) if self.label is not None else "None"
        self.text_label.setToolTip(text)
        self.text_label.setText(self.text_label.fontMetrics().elidedText(text, Qt.ElideRight, 180))
        defaults = adapter.default_tree_layout() if adapter else default_tree_layout()
        self.reset_all.setEnabled(
            state["labels"] != defaults["labels"] or state["group_offsets"] != defaults["group_offsets"]
        )

    def change_font(self, *args):
        self._store_font(dict(family=self.font_family.currentFont().family(), size=self.font_size.value(),
                              bold=self.font_bold.isChecked(), italic=self.font_italic.isChecked()))

    def reset_label_font(self):
        self._store_font(None)

    def _store_font(self, spec):
        state = self.adapter().tree_layout()
        kind = self.text_target.currentData()
        fonts = state["label_fonts"]
        if kind == "selected":
            if self.label_id is None:
                return
            key, kind = self.label_id
            fonts = state["node_label_fonts"].setdefault(key, {})
        if spec is None:
            fonts.pop(kind, None)
            if self.text_target.currentData() == "selected" and not fonts:
                del state["node_label_fonts"][key]
        else:
            fonts[kind] = spec
        self.commit(state, "Change label font" if spec else "Reset label font")

    def apply_state(self, state, remeasure_text=False):
        if state.get("automatic_pie_size"):
            state = dict(state, pie_scale=self.adapter().default_tree_layout()["pie_scale"])
        busy = remeasure_text and self.adapter().is_large_tree()
        if busy:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.adapter().set_tree_layout(state, apply_to_scene=not remeasure_text)
            if remeasure_text:
                self.panel.refresh_tree(preserve_view=True)
        finally:
            if busy:
                QApplication.restoreOverrideCursor()
        self.sync_selection()
        self.window._sync_canvas_legend_controls()

    def commit(self, state, description):
        before = self.adapter().tree_layout()
        if before != state:
            self.undo_stack.push(_LayoutCommand(self, before, state, description))

    def change_size(self, value, selected):
        state = self.adapter().tree_layout()
        if selected:
            state["node_pie_scales"][self.window.current_selected_clade_key] = value / 100
        else:
            state["pie_scale"] = value / 100
            state["automatic_pie_size"] = False
        self.commit(state, "Resize pie")

    def change_tip_size(self, value):
        state = self.adapter().tree_layout()
        state["tip_scale"] = value / 100
        self.commit(state, "Resize tip circles")

    def reset_node_size(self):
        state = self.adapter().tree_layout()
        state["node_pie_scales"].pop(self.window.current_selected_clade_key, None)
        self.commit(state, "Reset pie size")

    def reset_symbol_sizes(self):
        state = self.adapter().tree_layout()
        defaults = self.adapter().default_tree_layout()
        state["pie_scale"] = defaults["pie_scale"]
        if "automatic_pie_size" in defaults:
            state["automatic_pie_size"] = True
        state["tip_scale"] = defaults["tip_scale"]
        state["node_pie_scales"] = {}
        self.commit(state, "Reset symbol sizes")

    def reset_label_positions(self):
        state = self.adapter().tree_layout()
        defaults = self.adapter().default_tree_layout()
        state["labels"] = defaults["labels"]
        state["group_offsets"] = defaults["group_offsets"]
        self.commit(state, "Reset labels")

    def store_offset(self, offset, description):
        state = self.adapter().tree_layout()
        key, kind = self.label._rasp_layout_key, self.label._rasp_label_kind
        labels = state["labels"][self.adapter()._tree_mode]
        if offset == [0.0, 0.0]:
            labels.get(key, {}).pop(kind, None)
            if not labels.get(key):
                labels.pop(key, None)
        else:
            labels.setdefault(key, {})[kind] = offset
        self.commit(state, description)

    def change_offset(self):
        if self.text_target.currentData() != "selected":
            self.store_group_offset([self.x_offset.value(), self.y_offset.value()])
        elif self.label is not None:
            self.store_offset([self.x_offset.value(), self.y_offset.value()], "Move text")

    def reset_label(self):
        if self.text_target.currentData() != "selected":
            self.store_group_offset([0.0, 0.0])
        elif self.label is not None:
            self.store_offset([0.0, 0.0], "Reset text position")

    def store_group_offset(self, offset):
        adapter = self.adapter()
        if adapter is None:
            return
        state = adapter.tree_layout()
        target = self.text_target.currentData()
        groups = state["group_offsets"][adapter._tree_mode]
        if offset == [0.0, 0.0]:
            groups.pop(target, None)
        else:
            groups[target] = offset
        self.commit(state, "Move " + self.text_target.currentText().lower())

    def cancel_drag(self):
        if self.legend_drag is not None:
            item, start, position = self.legend_drag
            item.setPos(position)
            item.setCursor(Qt.OpenHandCursor)
            self.legend_drag = None
            self._consume_release = True
            self.view.viewport().releaseMouse()
        if self.drag is not None:
            set_label_offset(self.label, self.drag["offset"])
            self.drag = None
            self._consume_release = True
            self.view.viewport().releaseMouse()

    def eventFilter(self, watched, event):
        if not hasattr(self, "view"):
            return super().eventFilter(watched, event)
        if (event.type() == QEvent.Wheel and isinstance(watched, (QDoubleSpinBox, QComboBox))
                and not watched.hasFocus()):
            if watched not in (self.default_size, self.tip_size, self.node_size):
                self.wheelEvent(event)
            return True
        if self.view is None:
            return super().eventFilter(watched, event)
        if watched is self.window and event.type() in (QEvent.Hide, QEvent.WindowDeactivate):
            self.cancel_drag()
        if (watched is self._viewport and event.type() == QEvent.MouseButtonRelease
                and event.button() == Qt.LeftButton and self._consume_release):
            self._consume_release = False
            return True
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape and self.legend_drag is not None:
            self.cancel_drag()
            return True
        if watched is self._viewport:
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._consume_release = False
                items = self.view.items(event.pos())
                # A legend may cover labels; its hit area must win over text editing.
                if items and getattr(items[0], "_rasp_canvas_legend", False):
                    item = items[0]
                    self.legend_drag = (item, item.parentItem().mapFromScene(self.view.mapToScene(event.pos())), item.pos())
                    item.setCursor(Qt.ClosedHandCursor)
                    self.view.viewport().grabMouse()
                    return True
            if self.legend_drag is not None:
                item, start, position = self.legend_drag
                if event.type() == QEvent.MouseMove:
                    delta = item.parentItem().mapFromScene(self.view.mapToScene(event.pos())) - start
                    item.setPos(position + delta)
                    return True
                if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                    self.view.viewport().releaseMouse()
                    item.setCursor(Qt.OpenHandCursor)
                    self.legend_drag = None
                    state = self.adapter().tree_layout()
                    state["legend"]["positions"][self.adapter()._tree_mode] = [item.x(), item.y()]
                    self.commit(state, "Move legend")
                    return True
        if not self.editing:
            return super().eventFilter(watched, event)
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape and self.drag is not None:
            self.cancel_drag()
            return True
        if watched is not self._viewport:
            return super().eventFilter(watched, event)
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._consume_release = False
            candidates = [i for i in self.view.items(event.pos()) if hasattr(i, "_rasp_label_kind")]
            if candidates:
                # Dense tip labels overlap; stacking order alone selects a
                # different name even when clicking the intended text center.
                def distance(item):
                    point = self.view.viewportTransform().map(item.mapToScene(item.boundingRect().center()))
                    return (point.x() - event.pos().x()) ** 2 + (point.y() - event.pos().y()) ** 2
                item = min(candidates, key=distance)
                self.select_label(item)
                root = item._rasp_layout_root
                self.drag = {"start": root.mapFromScene(self.view.mapToScene(event.pos())),
                             "offset": list(self._offset(self.adapter().tree_layout()))}
                self.view.viewport().grabMouse()
                return True
            self.select_label(None)
        elif event.type() == QEvent.MouseMove and self.drag is not None:
            root = self.label._rasp_layout_root
            delta = root.mapFromScene(self.view.mapToScene(event.pos())) - self.drag["start"]
            offset = [max(-10000, min(10000, self.drag["offset"][0] + delta.x())),
                      max(-10000, min(10000, self.drag["offset"][1] + delta.y()))]
            set_label_offset(self.label, offset)
            self.drag["current"] = offset
            return True
        elif event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton and self.drag is not None:
            offset = self.drag.get("current", self.drag["offset"])
            self.view.viewport().releaseMouse()
            self.drag = None
            self.store_offset(offset, "Move text")
            return True
        return super().eventFilter(watched, event)
