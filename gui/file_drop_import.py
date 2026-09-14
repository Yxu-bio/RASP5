"""File drops share the main window's existing import and project lifecycle."""
import csv
from pathlib import Path

from PyQt5.QtCore import QEvent, QObject, QTimer, Qt
from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox, QWidget

from application.services.spatial_data_service import SpatialDataService
from gui.dialogs.file_import_types_dialog import FileImportTypesDialog
from gui.file_dialog_paths import remember_path
from infrastructure.tree.tree_reader import MultipleTreesError


class FileDropImport(QObject):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.busy = False
        host.setAcceptDrops(True)
        # Text/table viewports may accept drops themselves; intercept file URLs
        # throughout the main window without affecting text edits or other windows.
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, receiver, event):
        if event.type() not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            return False
        if not isinstance(receiver, QWidget) or receiver.window() is not self.host:
            return False
        mime = event.mimeData()
        if not mime.hasUrls():
            return False
        urls = mime.urls()
        if (not urls or not all(url.isLocalFile() for url in urls)
                or not (event.possibleActions() & Qt.CopyAction)
                or self.busy or QApplication.activeModalWidget() is not None
                or self.host._project_reconstruction_running()):
            event.ignore()
            return True
        event.setDropAction(Qt.CopyAction)
        event.accept()
        if event.type() == QEvent.Drop:
            paths = list(dict.fromkeys(url.toLocalFile() for url in urls))
            self.busy = True
            # Finish the OS drag operation before opening modal import dialogs.
            QTimer.singleShot(0, lambda: self._dispatch(paths))
        return True

    def _dispatch(self, paths):
        try:
            if not self.host.isVisible() or self.host._analysis_input_change_blocked():
                return
            self.import_paths(paths)
        except Exception as exc:
            QMessageBox.critical(self.host, "Import Failed", str(exc))
        finally:
            self.busy = False

    def describe_file(self, path):
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix in (".geojson", ".json"):
            roles = ["area_definition"]
        elif suffix == ".xlsx":
            roles = ["range_matrix", "trait_dataset"]
        elif suffix in (".tree", ".tre", ".nwk", ".newick", ".nex", ".nexus", ".trees", ".txt", ".csv", ".tsv"):
            with path.open(encoding="utf-8-sig", errors="replace") as stream:
                sample = stream.read(4096)
            tree_suffix = suffix not in (".txt", ".csv", ".tsv")
            if tree_suffix or sample.lstrip().upper().startswith(("(", "#NEXUS")):
                role = "tree_set" if suffix == ".trees" else "tree"
                if role == "tree":
                    try:
                        self.host.tree_reader.read_tree(str(path))
                    except MultipleTreesError:
                        role = "tree_set"
                roles = [role]
            else:
                roles = ["range_matrix", "trait_dataset", "occurrence"]
                delimiter = "\t" if "\t" in sample.split("\n", 1)[0] else ","
                header = next(csv.reader(sample.splitlines(), delimiter=delimiter), [])
                fields = {value.strip().lower() for value in header}
                if (fields.intersection(SpatialDataService.LATITUDE_FIELDS)
                        and fields.intersection(SpatialDataService.LONGITUDE_FIELDS)
                        and fields.intersection(SpatialDataService.TAXON_FIELDS)):
                    roles = ["occurrence", "range_matrix", "trait_dataset"]
        else:
            raise ValueError("Unsupported file: %s\nImport a tree, table, area GeoJSON or RASP5 project." % path.name)
        return {"path": str(path), "roles": roles}

    def import_paths(self, paths):
        paths = list(dict.fromkeys(str(Path(path).resolve()) for path in paths))
        if not paths:
            return
        for path in paths:
            if not Path(path).exists():
                raise FileNotFoundError("The dropped file no longer exists: %s" % path)
        projects = [path for path in paths if Path(path).is_dir()
                    or Path(path).name.lower() == self.host.project_service.MANIFEST_FILENAME.lower()]
        if projects:
            if len(paths) != 1:
                raise ValueError("Drop a project or data folder on its own, separately from input files.")
            path = Path(projects[0])
            if path.is_dir() and not (path / self.host.project_service.MANIFEST_FILENAME).is_file():
                self.host._import_data_folder(str(path))
            else:
                self.host._open_rasp_project_path(str(path))
            return
        entries = [self.describe_file(path) for path in paths]
        if len(entries) > 1 or len(entries[0]["roles"]) > 1:
            dialog = FileImportTypesDialog(entries, self.host)
            if dialog.exec_() != QDialog.Accepted:
                return
            inputs = dialog.selected_inputs()
        else:
            inputs = [{"path": entries[0]["path"], "role": entries[0]["roles"][0]}]
        if not inputs:
            return
        spatial = [item for item in inputs if item["role"] in ("occurrence", "area_definition")]
        ordinary = [item for item in inputs if item not in spatial]
        if ordinary:
            succeeded = []

            def load():
                prepared = [{"source_path": item["path"], "object_type": item["role"],
                             "metadata": self.host._validate_project_input(item["path"], item["role"])}
                            for item in ordinary]
                if self.host.current_project is None:
                    if not self.host._create_project_for_import(prepared, Path(ordinary[0]["path"]).stem):
                        return False
                for item in ordinary:
                    role, path = item["role"], item["path"]
                    try:
                        if role == "tree":
                            self.host._import_and_load_tree(path)
                        elif role == "tree_set":
                            self.host._import_and_load_tree_collection(path)
                        else:
                            self.host._import_and_load_matrix(path, object_type=role)
                    except Exception as exc:
                        raise ValueError("Could not import %s: %s\nEarlier imports were kept: %s" % (
                            path, exc, ", ".join(succeeded) or "none"))
                    succeeded.append(Path(path).name)
                    remember_path(self.host, "import", path)
                return True

            self.host._run_ui_task(
                progress_text="Importing dropped files", done_text="Dropped files imported",
                error_progress_text="File import stopped", error_title="Import Failed", task=load)
            if len(succeeded) != len(ordinary):
                return
        if spatial:
            self.host.open_spatial_data_manager(initial_imports=spatial)
