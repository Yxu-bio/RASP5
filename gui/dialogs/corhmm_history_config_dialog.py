from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout
from domain.models.corhmm_history_config import CorHMMHistoryConfig
from gui.dialogs.trait_history_config_dialog import TraitHistoryConfigDialog
from gui.window_behavior import configure_resizable_window


class CorHMMHistoryConfigDialog(QDialog):
    def __init__(self, source_name, config=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("corHMM Histories")
        configure_resizable_window(self)
        self.resize(540, 310)
        config = config or CorHMMHistoryConfig()
        layout = QVBoxLayout(self)
        source = QLabel(source_name)
        source.setWordWrap(True)
        layout.addWidget(source)
        form = QFormLayout()
        self.controls = {}
        for key, label, low, high in (("histories", "Histories", 1, 1000000),
                ("seed", "Random seed", 0, 2147483646), ("threads", "Parallel workers", 1, 128),
                ("max_attempt", "Sampling steps per branch", 1, 10000000)):
            control = TraitHistoryConfigDialog.spin(low, high, getattr(config, key))
            form.addRow(label, control)
            self.controls[key] = control
        self.controls["max_attempt"].setToolTip(
            "Counts proposed waiting-time steps, including rejected paths. Reaching this limit fails the run; no substitute history is accepted.")
        layout.addLayout(form)
        layout.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Generate Histories")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def accept(self):
        self.config = CorHMMHistoryConfig(**{k: w.value() for k, w in self.controls.items()})
        self.config.validate()
        super().accept()
