from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QPainter
from PyQt5.QtWidgets import QGraphicsScene, QGraphicsView, QHBoxLayout, QToolButton, QVBoxLayout, QWidget


class _PreviewView(QGraphicsView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.auto_fit = True
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)

    def fit_image(self):
        self.auto_fit = True
        rect = self.sceneRect()
        if not rect.isEmpty() and self.isVisible():
            self.fitInView(rect, Qt.KeepAspectRatio)

    def zoom(self, factor):
        self.auto_fit = False
        self.scale(factor, factor)

    def wheelEvent(self, event):
        self.zoom(1.2 if event.angleDelta().y() > 0 else 1 / 1.2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.auto_fit:
            QTimer.singleShot(0, self.fit_image)

    def showEvent(self, event):
        super().showEvent(event)
        if self.auto_fit:
            QTimer.singleShot(0, self.fit_image)


class FigurePreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        toolbar = QHBoxLayout()
        self.view = _PreviewView(self)
        for label, tooltip, callback in (
            ("+", "Zoom in", lambda: self.view.zoom(1.2)),
            ("-", "Zoom out", lambda: self.view.zoom(1 / 1.2)),
            ("Fit", "Fit figure", self.view.fit_image),
        ):
            button = QToolButton(self)
            button.setText(label)
            button.setToolTip(tooltip)
            button.clicked.connect(callback)
            toolbar.addWidget(button)
        toolbar.addStretch()
        layout.addLayout(toolbar)
        layout.addWidget(self.view, 1)

    def setPixmap(self, pixmap):
        scene = self.view.scene()
        scene.clear()
        item = scene.addPixmap(pixmap)
        item.setTransformationMode(Qt.SmoothTransformation)
        scene.setSceneRect(item.boundingRect())
        self.view.fit_image()
