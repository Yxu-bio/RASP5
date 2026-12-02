"""File drops share the main window's existing import and project lifecycle."""
import csv
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QEvent, QObject, QTimer, Qt
from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox, QWidget

from application.services.spatial_data_service import SpatialDataService
from gui.dialogs.file_import_types_dialog import FileImportTypesDialog
from gui.file_dialog_paths import remember_path
from infrastructure.tree.tree_reader import MultipleTreesError


class InputFileError(ValueError):
    def __init__(self, path, error):
        self.source_path = str(path)
        super().__init__("%s: %s" % (Path(path).name, error))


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
                try:
                    self.host.tree_reader.read_tree(str(path))
                except MultipleTreesError:
                    return {"path": str(path), "roles": ["tree_set", "individual_trees"]}
                roles = ["tree"]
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

    def import_paths(self, paths, *, files_only=False):
        paths = list(dict.fromkeys(str(Path(path).resolve()) for path in paths))
        if not paths:
            return
        for path in paths:
            if len(paths) == 1 and not Path(path).exists():
                raise FileNotFoundError("The dropped file no longer exists: %s" % path)
        projects = [path for path in paths if Path(path).is_dir()
                    or Path(path).name.lower() == self.host.project_service.MANIFEST_FILENAME.lower()]
        if projects:
            if files_only:
                raise ValueError("Choose data files here. Use File > Open RASP5 Project to switch projects, "
                                 "or Data > Import Data Folder to import a folder.")
            if len(paths) != 1:
                raise ValueError("Drop a project or data folder on its own, separately from input files.")
            path = Path(projects[0])
            if path.is_dir() and not (path / self.host.project_service.MANIFEST_FILENAME).is_file():
                self.host._import_data_folder(str(path))
            else:
                self.host._open_rasp_project_path(str(path))
            return
        entries = []
        for path in paths:
            try:
                if not Path(path).is_file():
                    raise FileNotFoundError("The file no longer exists.")
                entries.append(self.describe_file(path))
            except (ValueError, OSError) as exc:
                if len(paths) == 1:
                    raise InputFileError(path, exc) from exc
                entries.append(dict(path=path, roles=[], error=str(exc), decision=True))
        with ExitStack() as cleanup:
            prepared = []

            def prepare(inputs):
                prepared.clear()
                # Discard temporary members immediately on a failed validation attempt.
                with ExitStack() as attempt:
                    for entry in inputs:
                        if entry["role"] not in ("occurrence", "area_definition"):
                            prepared.extend(self._prepare_input(entry, attempt))
                    cleanup.enter_context(attempt.pop_all())

            if any(entry.get("decision") or len(entry["roles"]) > 1 for entry in entries):
                dialog = FileImportTypesDialog(entries, self.host, prepare=prepare, describe=self.describe_file)
                if dialog.exec_() != QDialog.Accepted:
                    return
                inputs = dialog.selected_inputs()
            else:
                inputs = [{"path": entry["path"], "role": entry["roles"][0]} for entry in entries]
            spatial = [item for item in inputs if item["role"] in ("occurrence", "area_definition")]
            ordinary = [item for item in inputs if item not in spatial]
            if ordinary:
                def load():
                    if not prepared:
                        prepare(ordinary)
                    return self._save_inputs(ordinary, prepared)

                if not self.host._run_ui_task(
                        progress_text="Importing files", done_text="Files imported", task=load,
                        error_progress_text="File import stopped", error_title="Import Failed"):
                    return
        if spatial:
            self.host.open_spatial_data_manager(initial_imports=spatial)

    def _prepare_input(self, entry, cleanup):
        host = self.host
        path, role = Path(entry["path"]), entry["role"]
        try:
            if role != "individual_trees":
                yield dict(source_path=str(path), object_type=role,
                           metadata=host._validate_project_input(str(path), role))
                return
            cache = None
            if host.current_project:
                cache = Path(host.current_project.root_path) / host.project_service.CACHE_DIRECTORY
                cache.mkdir(exist_ok=True)
            tmp = Path(cleanup.enter_context(TemporaryDirectory(dir=cache)))
            digest = host.project_service.sha256(path)
            for i, (name, suffix, data) in enumerate(host.tree_reader.standalone_members(path), 1):
                member = tmp / ("tree-%06d%s" % (i, suffix))
                member.write_text(data, encoding="utf-8")
                metadata = host._validate_project_input(str(member), "tree")
                metadata.update(imported_from=str(path), source_file_sha256=digest,
                                source_tree_index=i, source_tree_name=name)
                yield dict(source_path=str(member), object_type="tree",
                           name="%s | %s" % (path.stem, name), metadata=metadata)
        except Exception as exc:
            raise InputFileError(path, exc) from exc

    def _save_inputs(self, inputs, prepared):
        host = self.host
        if host.current_project is None:
            if not host._create_project_for_import(prepared, Path(inputs[0]["path"]).stem):
                return False
            selected = host.current_project.objects[-1]
        else:
            selected = None
            for entry in prepared:
                try:
                    selected = host.project_service.import_data_object(host.current_project, **entry)
                except Exception as exc:
                    detail = ""
                    if selected:
                        host._refresh_project_explorer(select_object_id=selected.object_id)
                        detail = " Earlier imports were kept."
                    raise ValueError("%s: %s.%s" % (entry.get("name") or entry["source_path"], exc, detail)) from exc
        host._refresh_project_explorer(select_object_id=selected.object_id)
        remember_path(host, "import", inputs[-1]["path"])
        return True
