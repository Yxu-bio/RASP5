"""A small saved-result link, not a second analysis workbench."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QVBoxLayout,
)
from gui.presentation import button_style
from gui.window_behavior import configure_resizable_window


class AnalysisLinkDialog(QDialog):
    def __init__(self, controller, project, bsm, event, source_view=None, saved=None):
        super().__init__(controller.window)
        self.controller, self.project, self.bsm = controller, project, bsm
        self.source_view, self.event, self.trait = source_view, None, None
        self.linked_view = None
        self.setWindowTitle("Link BSM and Trait Analysis")
        self.resize(630, 410)
        configure_resizable_window(self)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.source_label = QLabel(project.object_by_id(bsm.object_id).name)
        self.source_label.setWordWrap(True)
        self.source_label.setTextFormat(Qt.PlainText)
        form.addRow("Stochastic histories", self.source_label)
        self.trait_combo = QComboBox()
        self.trait_combo.setMinimumContentsLength(28)
        self.trait_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.trait_combo.addItem("Select a saved trait reconstruction", "")
        for item in project.objects:
            if item.object_type == "trait_result":
                self.trait_combo.addItem(item.name, item.object_id)
        form.addRow("Trait result", self.trait_combo)
        self.event_label = QLabel()
        self.event_label.setWordWrap(True)
        self.event_label.setTextFormat(Qt.PlainText)
        form.addRow("Selected event", self.event_label)
        window = QHBoxLayout()
        self.youngest_edit = QLineEdit("0")
        self.oldest_edit = QLineEdit("%.17g" % bsm.graph.height)
        self.youngest_edit.setAccessibleName("Youngest shared age")
        self.oldest_edit.setAccessibleName("Oldest shared age")
        window.addWidget(QLabel("Youngest"))
        window.addWidget(self.youngest_edit)
        window.addWidget(QLabel("Oldest"))
        window.addWidget(self.oldest_edit)
        form.addRow("Tree-unit time window", window)
        layout.addLayout(form)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        layout.addWidget(self.status)
        note = QLabel(controller.service.NOTE)
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        commands = QHBoxLayout()
        self.filter_button = QPushButton("Apply to events")
        button_style(self.filter_button, "SlidersHorizontal")
        self.filter_button.setEnabled(source_view is not None)
        self.filter_button.clicked.connect(lambda: controller.apply_event_window(self))
        self.tree_button = QPushButton("Show on trait tree")
        button_style(self.tree_button, "Network")
        self.tree_button.clicked.connect(lambda: controller.show_tree(self))
        self.dtt_button = QPushButton("Add as DTT group")
        button_style(self.dtt_button, "FolderPlus")
        self.dtt_button.clicked.connect(lambda: controller.show_tree(self, dtt=True))
        self.dtt_button.setToolTip("Prepare a variance group and time window; retain saved DTT results. Does not run DTT.")
        for button in (self.filter_button, self.tree_button, self.dtt_button):
            commands.addWidget(button)
        layout.addLayout(commands)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        self.save_button = buttons.addButton("Save link", QDialogButtonBox.ActionRole)
        button_style(self.save_button, "Save", primary=True)
        self.save_button.clicked.connect(lambda: controller.save(self))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.trait_combo.currentIndexChanged.connect(self.check_trait)
        self.set_event(event)
        if saved:
            self.youngest_edit.setText("%.17g" % saved["youngest"])
            self.oldest_edit.setText("%.17g" % saved["oldest"])
            self.trait_combo.setCurrentIndex(self.trait_combo.findData(saved["trait_object_id"]))
        else:
            self.check_trait()

    def set_event(self, row):
        try:
            self.event = self.controller.service.event(self.bsm, row) if row is not None else None
            if self.event is None:
                self.event_label.setText("No event selected")
            else:
                self.event_label.setText("Sample %s | %s | age %.9g | %s %s" % (
                    self.event["sample"], self.event["event_kind"], self.event["age"], len(self.event["taxa"]),
                    "branch descendants" if self.event["selection_basis"] == "branch_descendants" else "split-node descendants"))
                self.event_label.setToolTip("\n".join(self.event["taxa"]))
            self.check_trait()
            self.controller.sync_tree(self)
        except Exception as exc:
            self.event = None
            self.status.setText(str(exc))
            self._enabled(False)

    def _enabled(self, valid):
        self.tree_button.setEnabled(valid)
        self.save_button.setEnabled(valid)
        continuous = self.trait is not None and type(self.trait.result).__name__ == "ContinuousTraitResult"
        self.dtt_button.setEnabled(valid and continuous and len(self.event["taxa"]) >= 2)

    def check_trait(self):
        self.trait = None
        self._enabled(False)
        object_id = self.trait_combo.currentData()
        if not object_id:
            self.status.setText("No trait result selected")
            return
        try:
            self.trait = self.controller.service.trait(self.project, object_id)
            self.controller.service.compatible(self.bsm.graph, self.trait.graph)
            self.status.setText("Matched: complete taxa, rooted topology and effective branch lengths. Age zero: most distant tip.")
            self._enabled(self.event is not None)
        except Exception as exc:
            self.trait = None
            self.status.setText(str(exc))

    def time_window(self):
        import math
        low, high = float(self.youngest_edit.text()), float(self.oldest_edit.text())
        if not all(math.isfinite(x) for x in (low, high)) or not 0 <= low < high <= self.bsm.graph.height:
            raise ValueError("Use youngest < oldest within 0 to %.9g tree units." % self.bsm.graph.height)
        return low, high
