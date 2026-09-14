"""Opt-in tree-label dragging and probability-marker sizing."""
from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtGui import QColor, QKeySequence, QPen
from PyQt5.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFormLayout, QGraphicsRectItem, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QStyle, QToolButton, QUndoCommand, QUndoStack, QVBoxLayout, QWidget,
)

from infrastructure.tree.tree_figure_layout import default_tree_layout, set_label_offset


class _LayoutCommand(QUndoCommand):
    def __init__(self, editor, before, after, text):
        super().__init__(text)
        self.editor, self.before, self.after = editor, before, after

    def undo(self):
        self.editor.apply_state(self.before)

    def redo(self):
        self.editor.apply_state(self.after)


class TreeLayoutEditor(QScrollArea):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.panel = window.tree_panel
        self.editing = False
        self.view = None
        self.label = None
        self.label_id = None
        self.outline = None
        self.drag = None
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
        self.default_size = self._spin(25, 300, 10, "%")
        self.node_size = self._spin(25, 300, 10, "%")
        self.default_size.setToolTip("Default diameter for probability pies and overview markers. Node overrides take precedence.")
        self.node_size.setToolTip("Override the selected node's diameter relative to its original size. Its center stays on the branch endpoint.")
        self.default_size.valueChanged.connect(lambda value: self.change_size(value, False))
        self.node_size.valueChanged.connect(lambda value: self.change_size(value, True))
        form.addRow("Default pie size", self.default_size)
        node_row = QHBoxLayout()
        node_row.addWidget(self.node_size)
        self.reset_node = self._reset_button("Reset selected pie to default size", self.reset_node_size)
        node_row.addWidget(self.reset_node)
        form.addRow("Selected pie size", node_row)
        self.text_target = QComboBox(self)
        self.text_target.setFocusPolicy(Qt.StrongFocus)
        self.text_target.installEventFilter(self)
        for title, kind in (("Selected text", "selected"), ("All tip names", "names"),
                            ("All branch lengths", "lengths"), ("All branch support", "support")):
            self.text_target.addItem(title, kind)
        self.text_target.setToolTip("Group offsets are added to individual text adjustments. Each tree layout keeps its own offsets.")
        self.text_target.currentIndexChanged.connect(self._text_target_changed)
        form.addRow("Text target", self.text_target)
        self.text_label = QLabel("None", self)
        self.text_label.setMinimumWidth(0)
        self.text_label.setMaximumWidth(180)
        form.addRow("Selected text", self.text_label)
        self.selected_text_caption = form.labelForField(self.text_label)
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
        for action, icon, shortcut in (
            (self.undo_action, QStyle.SP_ArrowBack, QKeySequence.Undo),
            (self.redo_action, QStyle.SP_ArrowForward, QKeySequence.Redo),
        ):
            action.setIcon(self.style().standardIcon(icon))
            action.setShortcuts(QKeySequence.keyBindings(shortcut))
            window.addAction(action)
            button = QToolButton(self)
            button.setDefaultAction(action)
            buttons.addWidget(button)
        buttons.addStretch(1)
        self.reset_all = QPushButton("Reset layout", self)
        self.reset_all.setToolTip("Reset manual positions in both tree modes and all pie sizes. This can be undone.")
        self.reset_all.clicked.connect(lambda: self.commit(self.adapter().default_tree_layout(), "Reset layout"))
        buttons.addWidget(self.reset_all)
        layout.addLayout(buttons)
        self.panel.view_about_to_change.connect(self.detach_view)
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
        button.setIcon(self.style().standardIcon(QStyle.SP_DialogResetButton))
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
        self.text_target.setCurrentIndex(0)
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
        self.view = None

    def attach_view(self):
        self.view = self.panel.tree_widget
        self.view.viewport().installEventFilter(self)
        self.view.installEventFilter(self)
        root = self.adapter().layout_root()
        if root is not None and self.label_id is not None:
            for item in root._rasp_layout_labels:
                if (item._rasp_layout_key, item._rasp_label_kind) == self.label_id:
                    self.select_label(item)
                    break
        self.sync_selection()

    def select_label(self, item):
        if self.outline is not None:
            scene = self.outline.scene()
            self.outline.setParentItem(None)
            if scene is not None:
                scene.removeItem(self.outline)
            self.outline = None
        self.label = item
        self.label_id = None if item is None else (item._rasp_layout_key, item._rasp_label_kind)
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
        key, kind = self.label_id
        return state["labels"][self.adapter()._tree_mode].get(key, {}).get(kind, [0.0, 0.0])

    def _text_target_changed(self):
        self.cancel_drag()
        self.select_label(None)

    def sync_selection(self):
        adapter = self.adapter()
        state = adapter.tree_layout() if adapter is not None else default_tree_layout()
        key = self.window.current_selected_clade_key
        has_pies = adapter is not None and adapter._diva_result is not None
        root = adapter.layout_root() if adapter is not None else None
        has_node = bool(root is not None and any(node_key == key for _, node_key in root._rasp_layout_pies))
        values = ((self.default_size, state["pie_scale"] * 100),
                  (self.node_size, state["node_pie_scales"].get(key, state["pie_scale"]) * 100))
        for spin, value in values:
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self.default_size.setEnabled(has_pies)
        self.node_size.setEnabled(has_node)
        self.reset_node.setEnabled(key in state["node_pie_scales"] and has_node)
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
        self.reset_all.setEnabled(state != (adapter.default_tree_layout() if adapter else default_tree_layout()))

    def apply_state(self, state):
        self.adapter().set_tree_layout(state)
        self.sync_selection()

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
        self.commit(state, "Resize pie")

    def reset_node_size(self):
        state = self.adapter().tree_layout()
        state["node_pie_scales"].pop(self.window.current_selected_clade_key, None)
        self.commit(state, "Reset pie size")

    def store_offset(self, offset, description):
        state = self.adapter().tree_layout()
        key, kind = self.label_id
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
        if self.drag is not None:
            set_label_offset(self.label, self.drag["offset"])
            self.drag = None
            self._consume_release = True
            self.view.viewport().releaseMouse()

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Wheel and isinstance(watched, (QDoubleSpinBox, QComboBox))
                and not watched.hasFocus()):
            self.wheelEvent(event)
            return True
        if self.view is None:
            return super().eventFilter(watched, event)
        if watched is self.window and event.type() in (QEvent.Hide, QEvent.WindowDeactivate):
            self.cancel_drag()
        if (watched is self.view.viewport() and event.type() == QEvent.MouseButtonRelease
                and event.button() == Qt.LeftButton and self._consume_release):
            self._consume_release = False
            return True
        if not self.editing:
            return super().eventFilter(watched, event)
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape and self.drag is not None:
            self.cancel_drag()
            return True
        if watched is not self.view.viewport():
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
