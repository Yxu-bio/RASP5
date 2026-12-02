from pathlib import Path
from PyQt5.QtCore import Qt, QRectF, QSize
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtPrintSupport import QPrinter
from PyQt5.QtSvg import QSvgGenerator
from PyQt5.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QLabel,
    QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget,
    QToolButton, QVBoxLayout, QComboBox)
from gui.icons import icon
from gui.widgets.figure_preview import FigurePreview
from gui.window_behavior import configure_resizable_window


class TraitHistoryDialog(QDialog):
    PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00",
               "#56B4E9", "#882255", "#44AA99", "#AA4499", "#666666")

    def __init__(self, reader, parent=None, export_callback=None):
        super().__init__(parent)
        self.joint_reader = reader if hasattr(reader, "observed_view") else None
        self.reader = reader.observed_view() if self.joint_reader else reader
        self.export_callback = export_callback
        self.setWindowTitle("Discrete Trait Histories | " + reader.config.trait_column)
        configure_resizable_window(self)
        self.resize(1000, 680)
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("History"))
        self.sample_spin = QSpinBox()
        self.sample_spin.setRange(1, reader.sample_count)
        toolbar.addWidget(self.sample_spin)
        backend = ("corHMM " + reader.metadata["backend_version"] if self.joint_reader else
                   "phytools " + reader.metadata["phytools_version"])
        toolbar.addWidget(QLabel("/ %d | %s | %s" % (reader.sample_count, reader.config.model, backend)))
        if self.joint_reader:
            self.view_combo = QComboBox()
            self.view_combo.addItems(["Observed states", "States + hidden categories"])
            self.view_combo.setToolTip("Hidden-category changes are not counted as observed trait changes.")
            toolbar.addWidget(self.view_combo)
        toolbar.addStretch()
        if self.joint_reader:
            layout.addLayout(toolbar)
            export_toolbar = QHBoxLayout()
            export_toolbar.addStretch()
        else:
            export_toolbar = toolbar
        for text, callback in (("Export intervals...", lambda: self.export_table("intervals")),
                               ("Export events...", lambda: self.export_table("events")),
                               ("Export SVG...", lambda: self.export_figure("svg")),
                               ("Export PDF...", lambda: self.export_figure("pdf"))):
            button = QPushButton(text)
            button.setIcon(icon("Download"))
            button.clicked.connect(callback)
            export_toolbar.addWidget(button)
        layout.addLayout(export_toolbar)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.preview = FigurePreview(self)
        for button, name in zip(self.preview.findChildren(QToolButton), ("ZoomIn", "ZoomOut", "Scan")):
            button.setText("")
            button.setIcon(icon(name))
        self.preview.view.setRenderHint(QPainter.Antialiasing)
        self.tabs.addTab(self.preview, "History tree")
        self.tables = {}
        for kind, title in (("intervals", "State intervals"), ("events", "Transitions")):
            table = QTableWidget()
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            table.setAlternatingRowColors(True)
            self.tables[kind] = table
            self.tabs.addTab(table, title)
        summary = QTableWidget()
        summary.setEditTriggers(QAbstractItemView.NoEditTriggers)
        from application.services.result_table_service import ResultTableService
        data = (ResultTableService.corhmm_history_tables(reader) if self.joint_reader
                else ResultTableService.trait_history_tables(reader))
        rows = data["tables"][0]["rows"]
        self.fill_table(summary, ["Field", "Value"], rows)
        self.tabs.addTab(summary, "Summary")
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.sample_spin.valueChanged.connect(self.show_sample)
        if self.joint_reader:
            self.view_combo.currentIndexChanged.connect(self.change_view)
        self.show_sample(1)

    def change_view(self, index):
        self.reader = self.joint_reader if index else self.joint_reader.observed_view()
        self.show_sample(self.sample_spin.value())

    @staticmethod
    def fill_table(table, headers, rows):
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                table.setItem(i, j, QTableWidgetItem("%.12g" % value if isinstance(value, float) else str(value)))
        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)

    def color(self, state):
        if len(self.reader.states) <= len(self.PALETTE):
            return QColor(self.PALETTE[(state - 1) % len(self.PALETTE)])
        return QColor.fromHsv(int((state - 1) * 137.508) % 360, 180, 180)

    def show_sample(self, number):
        self.data = self.reader.sample(number)
        labels = {key: row["label"] for key, row in self.reader.states.items()}
        from infrastructure.phytools.trait_history_reader import COLUMNS
        for kind in self.tables:
            headers = COLUMNS[kind]
            self.fill_table(self.tables[kind], headers, [
                [labels[row[key]] if key in ("state", "from_state", "to_state") else row[key]
                 for key in headers] for row in self.data[kind]])
        self.draw_tree()
        kind = "joint-state transitions" if self.joint_reader and self.reader is self.joint_reader else "transitions"
        self.status.setText("%d %s | Seed %s | Conditional on fitted Q | Time: tree units before the most distant tip" % (
            len(self.data["events"]), kind, self.reader.samples[number]["seed"]))

    def draw_tree(self):
        reader, scene = self.reader, self.preview.view.scene()
        scene.clear()
        scene.setBackgroundBrush(Qt.white)
        legend_y = 12
        for state, row in sorted(reader.states.items()):
            y = legend_y
            scene.addLine(20, y + 10, 44, y + 10, QPen(self.color(state), 4))
            text = scene.addText(row["label"])
            text.setPos(50, y)
            legend_y += max(24, text.boundingRect().height() + 4)
        ys, tips = {}, []
        def arrange(node):
            children = reader.children[node]
            if not children:
                ys[node] = legend_y + 28 * len(tips) + 20
                tips.append(node)
            else:
                for child in children:
                    arrange(child)
                ys[node] = sum(ys[child] for child in children) / len(children)
        arrange(reader.root_node)
        x = lambda age: 30 + 700 * (reader.height - age) / reader.height
        for node, children in reader.children.items():
            if children:
                color = self.color(self.data["node_states"][node])
                scene.addLine(x(reader.nodes[node]["age"]), min(ys[c] for c in children),
                              x(reader.nodes[node]["age"]), max(ys[c] for c in children), QPen(color, 3))
        for row in self.data["intervals"]:
            edge = reader.edges[row["edge"]]
            scene.addLine(x(row["older_age"]), ys[edge["child"]],
                          x(row["younger_age"]), ys[edge["child"]], QPen(self.color(row["state"]), 4))
        for node in tips:
            text = scene.addText(reader.nodes[node]["label"])
            text.setPos(x(reader.nodes[node]["age"]) + 8, ys[node] - text.boundingRect().height() / 2)
        for node, children in reader.children.items():
            if children:
                text = scene.addText(str(node))
                text.setDefaultTextColor(QColor("#555555"))
                text.setPos(x(reader.nodes[node]["age"]) - text.boundingRect().width() - 3, ys[node] - 24)
        bottom = max(ys.values()) + 38
        scene.addLine(30, bottom, 730, bottom, QPen(QColor("#777777"), 1))
        for fraction in (0, 0.25, 0.5, 0.75, 1):
            age = reader.height * (1 - fraction)
            scene.addLine(x(age), bottom, x(age), bottom + 5, QPen(QColor("#777777"), 1))
            label = scene.addText("%.5g" % age)
            label.setPos(x(age) - label.boundingRect().width() / 2, bottom + 6)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-15, -10, 20, 15))
        self.preview.view.fit_image()

    def export_table(self, kind, path=None):
        if path is None:
            path, unused = QFileDialog.getSaveFileName(self, "Export all history " + kind,
                "trait-history-" + kind + ".csv", "CSV (*.csv)")
        if not path:
            return
        if self.export_callback is None:
            QMessageBox.warning(self, "History Export Unavailable", "Open this history result from its project to export tables.")
            return
        self.export_callback(kind, path)

    def export_figure(self, kind, path=None):
        if path is None:
            path, unused = QFileDialog.getSaveFileName(self, "Export current history",
                "trait-history-%d.%s" % (self.sample_spin.value(), kind), kind.upper() + " (*." + kind + ")")
        if not path:
            return
        destination = Path(path).resolve()
        if destination == self.reader.path or destination in {self.reader.local(name) for name in self.reader.files}:
            QMessageBox.critical(self, "History Export Failed", "Do not overwrite a saved history source with an export.")
            return
        scene = self.preview.view.scene()
        rect = scene.sceneRect()
        if kind == "svg":
            device = QSvgGenerator()
            device.setFileName(str(path))
            device.setSize(QSize(int(rect.width()), int(rect.height())))
            device.setViewBox(QRectF(0, 0, rect.width(), rect.height()))
            device.setTitle("Discrete trait history %d" % self.sample_spin.value())
        else:
            device = QPrinter(QPrinter.HighResolution)
            device.setOutputFormat(QPrinter.PdfFormat)
            device.setOutputFileName(str(path))
            device.setOrientation(QPrinter.Landscape)
        painter = QPainter()
        if not painter.begin(device):
            QMessageBox.critical(self, "History Export Failed", "Cannot write " + str(path))
            return
        try:
            target = QRectF(0, 0, rect.width(), rect.height()) if kind == "svg" else QRectF(device.pageRect())
            scene.render(painter, target, rect, Qt.KeepAspectRatio)
        finally:
            painter.end()
