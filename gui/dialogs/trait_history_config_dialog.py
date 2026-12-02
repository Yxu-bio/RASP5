from copy import deepcopy
from PyQt5.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                             QLabel, QMessageBox, QSpinBox, QVBoxLayout)
from domain.models.trait_history_config import TraitHistoryConfig
from gui.window_behavior import configure_resizable_window


class TraitHistoryConfigDialog(QDialog):
    def __init__(self, trait_columns, config=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Discrete Trait Histories")
        configure_resizable_window(self)
        self.resize(540, 360)
        config = deepcopy(config) if config else TraitHistoryConfig(list(trait_columns), trait_columns[0])
        self.trait_columns = list(trait_columns)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.column_combo = QComboBox()
        self.column_combo.addItems(self.trait_columns)
        self.column_combo.setCurrentText(config.trait_column)
        self.model_combo = QComboBox()
        for label, key in (("ER - equal rates", "ER"), ("SYM - symmetric rates", "SYM"),
                           ("ARD - all rates different", "ARD")):
            self.model_combo.addItem(label, key)
        self.model_combo.setCurrentIndex(self.model_combo.findData(config.model))
        self.root_combo = QComboBox()
        for label, key in (("Equal", "equal"), ("Stationary frequencies", "estimated"),
                           ("FitzJohn", "fitzjohn")):
            self.root_combo.addItem(label, key)
        self.root_combo.setCurrentIndex(self.root_combo.findData(config.root_prior))
        self.histories_spin = self.spin(1, 1000000, config.histories)
        self.seed_spin = self.spin(0, 2147483646, config.seed)
        self.threads_spin = self.spin(1, 128, config.threads)
        for label, control in (("Trait", self.column_combo), ("Transition model", self.model_combo),
                ("Root prior", self.root_combo), ("Histories", self.histories_spin),
                ("Random seed", self.seed_spin), ("Parallel workers", self.threads_spin)):
            form.addRow(label, control)
        layout.addLayout(form)
        note = QLabel("Histories are conditional on one fitted rate matrix Q. Rate-parameter uncertainty is not sampled.")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def spin(low, high, value):
        control = QSpinBox()
        control.setRange(low, high)
        control.setValue(value)
        return control

    def _collect_config(self):
        return TraitHistoryConfig(self.trait_columns, self.column_combo.currentText(),
            model=self.model_combo.currentData(), root_prior=self.root_combo.currentData(),
            histories=self.histories_spin.value(), seed=self.seed_spin.value(), threads=self.threads_spin.value())

    def accept(self):
        try:
            self.config = self._collect_config()
            self.config.validate()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid History Settings", str(exc))
            return
        super().accept()
