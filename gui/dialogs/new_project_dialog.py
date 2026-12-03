from pathlib import Path
import re

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QToolButton, QVBoxLayout,
)

from gui.window_behavior import configure_resizable_window
from gui.icons import icon
from gui.presentation import button_style
from gui.file_dialog_paths import default_project_location


class NewProjectDialog(QDialog):
    def __init__(self, project_service, location, parent=None, name_hint="", initial_inputs=None, *, protected_root=None):
        super().__init__(parent)
        self.project_service = project_service
        self.created_project = None
        self._suggested_name = ""
        self.initial_inputs = list(initial_inputs or [])
        self._protected_root = Path(protected_root).resolve() if protected_root else None
        self._name_hint = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name_hint)).strip(" .") or "New Project"
        self.setWindowTitle("New RASP5 Project")
        self.resize(620, 260)
        configure_resizable_window(self)

        self.name_edit = QLineEdit(self)
        self.location_edit = QLineEdit(str(location), self)
        self.browse_button = QToolButton(self)
        self.browse_button.setIcon(icon("FolderOpen"))
        self.browse_button.setToolTip("Choose project location")
        self.browse_button.setAccessibleName("Choose project location")
        location_row = QHBoxLayout()
        location_row.addWidget(self.location_edit, 1)
        location_row.addWidget(self.browse_button)
        self.folder_edit = QLineEdit(self)
        self.folder_edit.setReadOnly(True)
        self.folder_edit.setAccessibleName("Project folder")
        form = QFormLayout()
        if self.initial_inputs:
            self.setWindowTitle("Create Project for Import")
        if len(self.initial_inputs) > 4:
            form.addRow("Importing:", QLabel("%d files" % len(self.initial_inputs), self))
        else:
            for index, item in enumerate(self.initial_inputs):
                source = str(item.get("display_path") or item["source_path"])
                source_edit = QLineEdit(source, self)
                source_edit.setReadOnly(True)
                source_edit.setToolTip(source)
                source_edit.setAccessibleName("Import source")
                form.addRow("Importing:" if index == 0 else "", source_edit)
        form.addRow("Project name:", self.name_edit)
        form.addRow("Location:", location_row)
        form.addRow("Project folder:", self.folder_edit)

        self.error_label = QLabel(self)
        self.error_label.setTextFormat(Qt.PlainText)
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #a12622;")
        self.error_label.setMinimumHeight(self.fontMetrics().height())
        self.button_box = QDialogButtonBox(QDialogButtonBox.Cancel, self)
        self.create_button = self.button_box.addButton(
            "Create and Import" if self.initial_inputs else "Create", QDialogButtonBox.AcceptRole)
        button_style(self.create_button, "FolderPlus", primary=True)
        button_style(self.button_box.button(QDialogButtonBox.Cancel), "X")
        self.create_button.setDefault(True)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addStretch(1)
        layout.addWidget(self.button_box)

        self.name_edit.textChanged.connect(self._update_destination)
        self.location_edit.textChanged.connect(self._location_changed)
        self.browse_button.clicked.connect(self._browse)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self._location_changed()
        self.name_edit.selectAll()
        self.name_edit.setFocus()

    def _location_changed(self):
        if self.name_edit.text() == self._suggested_name:
            name, number = self._name_hint, 2
            location = Path(self.location_edit.text().strip())
            try:
                while (location / name).exists():
                    name = "%s %s" % (self._name_hint, number)
                    number += 1
            except (OSError, ValueError):
                pass  # The validation below reports an inaccessible location.
            self._suggested_name = name
            self.name_edit.setText(name)
        self._update_destination()

    def _destination(self):
        name = self.name_edit.text().strip()
        location_text = self.location_edit.text().strip()
        if not name:
            raise ValueError("Enter a project name.")
        if name in (".", "..") or name.endswith(".") or re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
            raise ValueError("Use a folder name without path separators or invalid filename characters.")
        if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", name, re.IGNORECASE):
            raise ValueError("This name is reserved by Windows. Choose another project name.")
        location = Path(location_text)
        if not location_text or not location.is_absolute() or not location.is_dir():
            if location == default_project_location():
                raise ValueError("The default Projects folder is unavailable. Choose another Location.")
            raise ValueError("Choose an existing parent folder for the project location.")
        destination = location / name
        if self._protected_root:
            resolved = destination.resolve()
            if resolved == self._protected_root or self._protected_root in resolved.parents:
                raise ValueError("Choose a project location outside the original example folder.")
        return destination

    def _update_destination(self):
        self.folder_edit.clear()
        self.folder_edit.setToolTip("")
        try:
            destination = self._destination()
            self.folder_edit.setText(str(destination))
            self.folder_edit.setToolTip(str(destination))
            if destination.exists() or destination.is_symlink():
                raise ValueError("A file or folder with this name already exists. Choose another project name.")
        except (OSError, ValueError) as exc:
            self.error_label.setText(str(exc))
            self.create_button.setEnabled(False)
            return
        self.error_label.clear()
        self.create_button.setEnabled(True)

    def _browse(self):
        dialog = QFileDialog(self, "Choose Project Location", self.location_edit.text())
        dialog.setOption(QFileDialog.DontUseNativeDialog, True)
        dialog.setFileMode(QFileDialog.Directory)
        dialog.setOption(QFileDialog.ShowDirsOnly, True)
        dialog.setAcceptMode(QFileDialog.AcceptOpen)
        dialog.setMinimumSize(640, 420)
        dialog.resize(860, 560)
        configure_resizable_window(dialog)
        if dialog.exec_() == QDialog.Accepted and dialog.selectedFiles():
            self.location_edit.setText(dialog.selectedFiles()[0])

    def accept(self):
        self._update_destination()
        if not self.create_button.isEnabled():
            return
        destination = Path(self.folder_edit.text())
        try:
            if self.initial_inputs:
                self.created_project = self.project_service.create_with_inputs(
                    destination, self.initial_inputs, name=self.name_edit.text().strip(),
                    active_types=("occurrence", "area_definition"))
            else:
                self.created_project = self.project_service.create(
                    destination, name=self.name_edit.text().strip(), require_new_directory=True)
        except Exception as exc:
            self.error_label.setText(
                "Could not create project: %s\nChoose another Location if this folder is not writable." % exc)
            try:
                incomplete = destination.is_dir()
            except OSError:
                incomplete = False
            if incomplete:
                self.error_label.setText(
                    self.error_label.text() + "\nThe folder may contain incomplete files; no project was opened."
                )
            return
        super().accept()
