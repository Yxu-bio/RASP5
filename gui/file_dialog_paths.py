"""Project-scoped recent folders, independently for input and output dialogs."""
from pathlib import Path
from datetime import datetime
import json
from urllib.parse import quote

from PyQt5.QtCore import QSettings, QStandardPaths
from PyQt5.QtWidgets import QFileDialog


TABLE_FILTER = "Table Files (*.csv *.tsv *.txt *.xlsx);;All Files (*)"
DATA_FILE_FILTERS = {
    "tree": "Tree Files (*.tre *.tree *.nwk *.newick *.nex *.nexus *.txt);;All Files (*)",
    "tree_set": "Tree Sets (*.nex *.nexus *.trees *.tre *.tree *.nwk *.newick *.txt);;All Files (*)",
    "range_matrix": TABLE_FILTER,
    "trait_dataset": TABLE_FILTER,
}


def _settings():
    return QSettings("RASP5", "FileDialogPaths")


def _inspection_key(project):
    return "inspection/%s/%s" % (quote(str(Path(project.root_path).resolve()), safe=""),
                                 quote(project.project_id, safe=""))


def remember_inspection(project, kind, identity):
    _settings().setValue(_inspection_key(project), kind + ":" + identity)


def last_inspection(project):
    kind, _, identity = str(_settings().value(_inspection_key(project), "") or "").partition(":")
    return kind, identity


def default_project_location():
    return Path(__file__).resolve().parents[1] / "Projects"


def recent_projects():
    try:
        entries = json.loads(str(_settings().value("global/recent_projects", "[]")))
    except (TypeError, ValueError):
        return []
    return [item for item in entries if isinstance(item, dict)
            and isinstance(item.get("path"), str) and isinstance(item.get("name"), str)][:8] if isinstance(entries, list) else []


def remember_project(project):
    path = str(Path(project.root_path).resolve())
    previous = next((item for item in recent_projects() if Path(item["path"]) == Path(path)), {})
    entries = [item for item in recent_projects() if Path(item["path"]) != Path(path)]
    entries.insert(0, {"name": project.name, "path": path,
                       "opened_at": datetime.now().isoformat(timespec="seconds"),
                       "pinned": bool(previous.get("pinned", False))})
    _write_recent_projects(entries)


def _write_recent_projects(entries):
    entries = sorted(entries, key=lambda item: not item.get("pinned", False))
    _settings().setValue("global/recent_projects", json.dumps(entries[:8], ensure_ascii=False))


def update_recent_project(path, pinned=None, remove=False):
    entries = recent_projects()
    if remove:
        entries = [item for item in entries if Path(item["path"]) != Path(path)]
    elif pinned is not None:
        for item in entries:
            if Path(item["path"]) == Path(path):
                item["pinned"] = bool(pinned)
    _write_recent_projects(entries)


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
    if operation == "project":
        return "global/open_project_parent"
    if operation == "project_create":
        return "global/project_create"
    root = project_root(owner)
    return "%s/%s" % (quote(root, safe="") if root else "standalone", operation)


def initial_path(owner, operation, suggested=""):
    if operation == "project_create":
        directory = default_project_location()
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            # Keep the requested default visible; the user can choose another location.
            pass
        return str(directory / Path(suggested).name) if suggested else str(directory)
    remembered = str(_settings().value(_key(owner, operation), "") or "")
    root = project_root(owner)
    if operation == "project":
        if root and Path(root).is_dir():
            return str(Path(root).parent)
        if remembered and Path(remembered).is_dir():
            return remembered
        default = default_project_location()
        return str(default) if default.is_dir() else QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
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
