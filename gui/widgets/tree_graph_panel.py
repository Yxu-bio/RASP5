from PyQt5.QtCore import QTimer, pyqtSignal
from PyQt5.QtGui import QTransform
from PyQt5.QtWidgets import QWidget, QVBoxLayout


class TreeGraphPanel(QWidget):
    node_clicked = pyqtSignal(dict)
    view_about_to_change = pyqtSignal()
    view_changed = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.renderer = None
        self.tree_widget = None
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

    def refresh_tree(self, preserve_view: bool = False) -> None:
        if self.renderer is None:
            return

        old_state = self.capture_view_state() if preserve_view else None
        self.view_about_to_change.emit()
        self._fit_timer.stop()
        self._restore_timer.stop()
        self._pending_view_state = None

        if self.tree_widget is not None:
            self.main_layout.removeWidget(self.tree_widget)
            self.tree_widget.setParent(None)
            self.tree_widget.deleteLater()
            self.tree_widget = None

        self.tree_widget = self.renderer.build_view()
        self.renderer.bind_node_click_callback(self.node_clicked.emit)
        self.main_layout.addWidget(self.tree_widget)
        self.view_changed.emit()

        if old_state is not None:
            self.restore_view_state(old_state)
        else:
            self._fit_timer.start(0)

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
        if self.renderer is None:
            return
        self._apply_pending_view_state()
        self.renderer.zoom_in()

    def zoom_out(self) -> None:
        if self.renderer is None:
            return
        self._apply_pending_view_state()
        self.renderer.zoom_out()

    def fit_to_view(self) -> None:
        if self.renderer is None:
            return
        self._fit_timer.stop()
        self._restore_timer.stop()
        self._pending_view_state = None
        self.renderer.fit_to_view()

    def reset_zoom(self) -> None:
        if self.renderer is None:
            return
        self.fit_to_view()
