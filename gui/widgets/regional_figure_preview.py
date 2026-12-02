"""A vector figure with keyboard- and pointer-operable keys over its printed legend."""
from PyQt5.QtCore import QByteArray, QEvent, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QPainter, QTransform
from PyQt5.QtSvg import QGraphicsSvgItem, QSvgRenderer
from PyQt5.QtWidgets import QGraphicsItem, QLabel, QToolButton

from gui.widgets.figure_preview import FigurePreview


class RegionalFigurePreview(FigurePreview):
    series_clicked = pyqtSignal(str)
    canvas_resized = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.view.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.view.setBackgroundBrush(Qt.white)
        self.explanation = QLabel()
        self.explanation.setWordWrap(True)
        self.layout().itemAt(0).layout().addWidget(self.explanation, 1)
        self.renderer = QSvgRenderer(self)
        self.chart = QGraphicsSvgItem()
        self.chart.setSharedRenderer(self.renderer)
        self.chart.setCacheMode(QGraphicsItem.NoCache)
        self.view.scene().addItem(self.chart)
        self.keys = {}
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(90)
        self.timer.timeout.connect(self.canvas_resized)
        self.view.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and obj is self.view.viewport():
            self.timer.start()
        return super().eventFilter(obj, event)

    def display(self, svg, size, hits, descriptions, focus):
        self.renderer.load(QByteArray(svg))
        # QGraphicsSvgItem caches its bounding rectangle when a renderer is set.
        self.chart.setSharedRenderer(self.renderer)
        bounds = self.chart.boundingRect()
        if not bounds.isEmpty():
            # Qt interprets the SVG's physical size using device DPI. Keep
            # the artwork and the legend targets in the same viewBox units.
            self.chart.setTransform(QTransform.fromScale(size.width()/bounds.width(), size.height()/bounds.height()))
        scene = self.view.scene()
        scene.setSceneRect(0, 0, size.width(), size.height())
        for name in self.keys.keys() - {n for n, _ in hits}:
            proxy = self.keys.pop(name)
            scene.removeItem(proxy)
            proxy.deleteLater()
        for name, rect in hits:
            if name not in self.keys:
                button = QToolButton()
                button.setCheckable(True)
                button.setFocusPolicy(Qt.StrongFocus)
                button.setAccessibleName("Highlight " + name)
                button.setCursor(Qt.PointingHandCursor)
                button.setStyleSheet("QToolButton {background: transparent; border: 1px solid transparent;}"
                                     "QToolButton:focus {border: 1px dotted #48777c;}")
                button.clicked.connect(lambda checked, n=name: self.series_clicked.emit(n))
                self.keys[name] = scene.addWidget(button)
                self.keys[name].setZValue(1)
            proxy = self.keys[name]
            button = proxy.widget()
            button.setToolTip(descriptions[name])
            button.setChecked(name == focus)
            button.setFixedSize(rect.size().toSize())
            proxy.setPos(rect.topLeft())
        self.explanation.setText(descriptions.get(focus, ""))
        if self.view.auto_fit:
            self.view.fit_image()
