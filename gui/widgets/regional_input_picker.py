from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget


class RegionalInputPicker(QWidget):
    """Browse the immediate inputs of a multi-clade run without one row per object."""
    open_requested = pyqtSignal(str)
    TYPE_NAMES = {
        "biogeo_rs_sources": "Histories with dispersal origins",
        "biogeo_rs_bsm": "BSM histories", "bsm_event_set": "BSM event sets",
        "tree": "Trees", "tree_set": "Tree sets", "range_matrix": "Range matrices",
    }

    def __init__(self, parent):
        super().__init__(parent)
        self.groups = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.kind = QComboBox()
        self.kind.setAccessibleName("Regional input type")
        self.only_kind = QLabel()
        self.choice = QComboBox()
        self.choice.setAccessibleName("Regional analysis input")
        self.choice.setMinimumContentsLength(12)
        self.choice.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.open_button = QPushButton("Open")
        self.open_button.setAccessibleName("Open selected regional input")
        self.kind.currentIndexChanged.connect(self._list_inputs)
        self.open_button.clicked.connect(lambda: self.open_requested.emit(self.choice.currentData()))
        for widget in (self.kind, self.only_kind, self.choice, self.open_button):
            row.addWidget(widget, int(widget is self.choice))

    def set_inputs(self, items):
        self.groups = {}
        for item in items:
            self.groups.setdefault(item.object_type, []).append(item)
        self.kind.blockSignals(True)
        self.kind.clear()
        for key, objects in self.groups.items():
            title = self.TYPE_NAMES.get(key, key.replace("_", " ").title())
            self.kind.addItem("%s (%d)" % (title, len(objects)), key)
        self.kind.blockSignals(False)
        self.only_kind.setText(self.kind.currentText())
        self.only_kind.setVisible(len(self.groups) == 1)
        self.kind.setVisible(len(self.groups) > 1)
        self._list_inputs()
        self.setVisible(bool(self.groups))

    def _list_inputs(self):
        self.choice.clear()
        kind = self.kind.currentData()
        hint = ("These BSM histories include the inferred origin of dispersal events, "
                "not an additional set of histories." if kind == "biogeo_rs_sources" else "")
        self.only_kind.setToolTip(hint)
        self.kind.setToolTip(hint)
        for item in self.groups.get(kind, []):
            self.choice.addItem(item.name, item.object_id)
            self.choice.setItemData(self.choice.count()-1, item.relative_path, Qt.ToolTipRole)

    def select_input(self, identity):
        for key, objects in self.groups.items():
            if any(item.object_id == identity for item in objects):
                self.kind.setCurrentIndex(self.kind.findData(key))
                self.choice.setCurrentIndex(self.choice.findData(identity))
                return
