from PyQt5 import sip
from PyQt5.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QTransform
from PyQt5.QtWidgets import QApplication, QWidget, QVBoxLayout


class TreeGraphPanel(QWidget):
    node_clicked = pyqtSignal(dict)
    view_about_to_change = pyqtSignal()
    view_changed = pyqtSignal()
    viewport_changed = pyqtSignal(object)
    clear_selection_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.renderer = None
        self.tree_widget = None
        self._viewport = None
        self._pan_start = None
        self._panning = False
        self._pending_view_state = None
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.timeout.connect(self.fit_to_view)
        self._restore_timer = QTimer(self)
        self._restore_timer.setSingleShot(True)
        self._restore_timer.timeout.connect(self._apply_pending_view_state)

        self.main_layout = QVBoxLayout()
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)
        self.setLayout(self.main_layout)

    def set_renderer(self, renderer) -> None:
        self.renderer = renderer
        self.refresh_tree()

    def refresh_tree(self, preserve_view: bool = False, anchor_branch=False) -> None:
        if self.renderer is None:
            return

        if anchor_branch:
            self._apply_pending_view_state()
        old_state = self.capture_view_state() if preserve_view else None
        anchor = None
        adapter = getattr(self.renderer, "adapter", None)
        if old_state is not None and anchor_branch and getattr(adapter, "_scene", None):
            center = self.tree_widget.mapToScene(self.tree_widget.viewport().rect().center())
            nodes = adapter._scene.n2i
            anchor = min(nodes, key=lambda n: (
                nodes[n].content.mapToScene(nodes[n].branch_length, nodes[n].center) - center
            ).manhattanLength(), default=None)
        had_focus = self.tree_widget is not None and self.tree_widget.hasFocus()
        self.view_about_to_change.emit()
        self.cancel_pending_view_updates()

        if self.tree_widget is not None:
            self._end_pan()
            if self._viewport is not None and not sip.isdeleted(self._viewport):
                self._viewport.removeEventFilter(self)
            self.tree_widget.removeEventFilter(self)
            self.tree_widget.destroyed.disconnect(self._view_destroyed)
            self.main_layout.removeWidget(self.tree_widget)
            self.tree_widget.setParent(None)
            self.tree_widget.deleteLater()
            self.tree_widget = None

        self.tree_widget = self.renderer.build_view()
        self.tree_widget.installEventFilter(self)
        self._sync_viewport()
        self.tree_widget.destroyed.connect(self._view_destroyed)
        self.renderer.bind_node_click_callback(self.node_clicked.emit)
        self.main_layout.addWidget(self.tree_widget)
        if had_focus:
            self.tree_widget.setFocus(Qt.OtherFocusReason)
        self.view_changed.emit()

        if old_state is not None:
            if anchor is not None and anchor in adapter._scene.n2i:
                branch = adapter._scene.n2i[anchor]
                point = branch.content.mapToScene(branch.branch_length, branch.center)
                rect = self.tree_widget.sceneRect()
                old_state["center"] = [(point.x()-rect.left()) / max(1., rect.width()),
                                       (point.y()-rect.top()) / max(1., rect.height())]
            self.restore_view_state(old_state)
        else:
            self._fit_timer.start(0)

    def _view_destroyed(self):
        # The viewport can still deliver teardown events after its view is gone.
        self.tree_widget = self._viewport = None
        self._pan_start = None
        self._panning = False
        self.cancel_pending_view_updates()

    def cancel_pending_view_updates(self):
        self._pending_view_state = None
        self._fit_timer.stop()
        self._restore_timer.stop()

    def _sync_viewport(self, restore_filter_order=False):
        viewport = self.tree_widget.viewport()
        if self._viewport is viewport:
            if viewport is not None and restore_filter_order:
                # Qt installs its own input handler after parenting a replacement viewport.
                viewport.installEventFilter(self)
                self.viewport_changed.emit(viewport)
            return
        if self._viewport is not None and not sip.isdeleted(self._viewport):
            self._viewport.removeEventFilter(self)
        self._viewport = viewport
        self._panning = False
        self._pan_start = None
        if viewport is not None:
            viewport.installEventFilter(self)
        self.viewport_changed.emit(viewport)

    def eventFilter(self, watched, event):
        view = self.tree_widget
        if view is not None and watched is view and not sip.isdeleted(view):
            if event.type() in (QEvent.ChildAdded, QEvent.ChildRemoved):
                self._sync_viewport(restore_filter_order=event.type() == QEvent.ChildRemoved)
            elif event.type() == QEvent.Close:
                self.cancel_pending_view_updates()
        if view is not None and watched is self._viewport:
            kind = event.type()
            if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and event.button() == Qt.LeftButton and not event.modifiers():
                self._end_pan()
                adapter = getattr(self.renderer, "adapter", None)
                pick = getattr(adapter, "node_at_view_position", None)
                if pick and pick(view, event.pos()) is None and not any(
                        getattr(i, "_rasp_canvas_legend", False) or hasattr(i, "_rasp_label_kind")
                        for i in view.items(event.pos())):
                    self._pan_start = event.pos()
                    self._pan_origin = (view.horizontalScrollBar().value(), view.verticalScrollBar().value())
                    return True
            if self._pan_start is not None:
                if kind == QEvent.MouseMove:
                    if not (event.buttons() & Qt.LeftButton):
                        self._end_pan()
                        return False
                    delta = event.pos() - self._pan_start
                    if not self._panning and delta.manhattanLength() >= QApplication.startDragDistance():
                        self._panning = True
                        self._previous_cursor = watched.cursor() if watched.testAttribute(Qt.WA_SetCursor) else None
                        watched.setCursor(Qt.ClosedHandCursor)
                    if self._panning:
                        view.horizontalScrollBar().setValue(self._pan_origin[0] - delta.x())
                        view.verticalScrollBar().setValue(self._pan_origin[1] - delta.y())
                    return True
                if kind == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                    self._end_pan()
                    return True
                if kind in (QEvent.Hide, QEvent.UngrabMouse, QEvent.WindowDeactivate):
                    self._end_pan()
        if watched is self.tree_widget and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.clear_selection_requested.emit()
            return True
        return super().eventFilter(watched, event)

    def _end_pan(self):
        if self._panning:
            viewport = self.tree_widget.viewport()
            if self._previous_cursor is None:
                viewport.unsetCursor()
            else:
                viewport.setCursor(self._previous_cursor)
        self._panning = False
        self._pan_start = None

    def capture_view_state(self):
        if self._pending_view_state is not None:
            return dict(self._pending_view_state)
        view = self.tree_widget
        if view is None or self._fit_timer.isActive():
            return None
        transform = view.transform()
        center = view.mapToScene(view.viewport().rect().center())
        rect = view.sceneRect()
        return {
            "transform": [transform.m11(), transform.m12(), transform.m21(),
                          transform.m22(), transform.dx(), transform.dy()],
            "center": [(center.x() - rect.left()) / max(rect.width(), 1.0),
                       (center.y() - rect.top()) / max(rect.height(), 1.0)],
        }

    def refresh_annotations(self, kind):
        adapter = getattr(self.renderer, "adapter", None)
        update = getattr(adapter, "update_annotation_visibility", None)
        if callable(update) and update(kind):
            return
        self.refresh_tree(preserve_view=True)

    def restore_view_state(self, state):
        self._fit_timer.stop()
        self._pending_view_state = dict(state)
        # Layout/show events must settle before centering the new graphics view.
        self._restore_timer.start(0)

    def _apply_pending_view_state(self):
        state = self._pending_view_state
        self._pending_view_state = None
        view = self.tree_widget
        if state is None or view is None:
            return
        view.setTransform(QTransform(*state["transform"]))
        rect = view.sceneRect()
        view.centerOn(rect.left() + state["center"][0] * rect.width(),
                      rect.top() + state["center"][1] * rect.height())
        view.viewport().update()

    def zoom_in(self) -> None:
        if self.tree_widget is None:
            return
        self._apply_pending_view_state()
        self.renderer.zoom_in()

    def zoom_out(self) -> None:
        if self.tree_widget is None:
            return
        self._apply_pending_view_state()
        self.renderer.zoom_out()

    def fit_to_view(self) -> None:
        if self.tree_widget is None:
            return
        self._fit_timer.stop()
        self._restore_timer.stop()
        self._pending_view_state = None
        self.renderer.fit_to_view()

    def reset_zoom(self) -> None:
        if self.renderer is None:
            return
        self.fit_to_view()
