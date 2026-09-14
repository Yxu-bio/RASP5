"""Project-scoped recent folders, independently for input and output dialogs."""
from pathlib import Path
from urllib.parse import quote

from PyQt5.QtCore import QSettings, QStandardPaths
from PyQt5.QtWidgets import QFileDialog


def _settings():
    return QSettings("RASP5", "FileDialogPaths")


def project_root(owner):
    while owner is not None:
        explicit = getattr(owner, "project_root_path", "")
        project = getattr(owner, "current_project", None)
        root = explicit or getattr(project, "root_path", "")
        if root:
            return str(Path(root).resolve())
        owner = owner.parentWidget()
    return ""


def _key(owner, operation):
    if operation == "project_create":
        return "global/project_create"
    root = project_root(owner)
    return "%s/%s" % (quote(root, safe="") if root else "standalone", operation)


def initial_path(owner, operation, suggested=""):
    remembered = str(_settings().value(_key(owner, operation), "") or "")
    root = project_root(owner)
    if operation == "package" and root and remembered:
        folder = Path(remembered).resolve()
        if folder == Path(root) or Path(root) in folder.parents:
            remembered = ""
    if remembered and Path(remembered).is_dir():
        directory = remembered
    elif root and Path(root).is_dir():
        exports = Path(root) / "exports"
        if operation in ("package", "project_create"):
            directory = str(Path(root).parent)
        else:
            directory = str(exports) if operation == "export" and exports.is_dir() else root
    else:
        directory = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    return str(Path(directory) / Path(suggested).name) if suggested else directory


def remember_path(owner, operation, selected, directory=False):
    if selected:
        folder = Path(selected) if directory else Path(selected).parent
        if folder.is_dir():
            _settings().setValue(_key(owner, operation), str(folder.resolve()))
    return selected


def get_save_file_name(owner, title, suggested="", name_filter=""):
    selected, selected_filter = QFileDialog.getSaveFileName(
        owner, title, initial_path(owner, "export", suggested), name_filter)
    remember_path(owner, "export", selected)
    return selected, selected_filter


def get_open_file_name(owner, title, suggested="", name_filter=""):
    selected, selected_filter = QFileDialog.getOpenFileName(
        owner, title, initial_path(owner, "import", suggested), name_filter)
    remember_path(owner, "import", selected)
    return selected, selected_filter
