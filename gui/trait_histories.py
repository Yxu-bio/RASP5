"""Discrete trait histories using the existing project and worker lifecycle."""
from copy import deepcopy
from pathlib import Path
from PyQt5.QtCore import QObject
from PyQt5.QtWidgets import QMessageBox
from application.services.trait_history_service import TraitHistoryService
from domain.models.trait_history_config import TRAIT_HISTORY_METHOD
from infrastructure.phytools.trait_history_reader import TraitHistoryReader
from gui.dialogs.trait_history_config_dialog import TraitHistoryConfigDialog
from gui.dialogs.trait_history_dialog import TraitHistoryDialog
from gui.workers.trait_history_worker import TraitHistoryWorker


class TraitHistoryController(QObject):
    failure_title = "Discrete Trait Histories Failed"
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.service = TraitHistoryService(window.phytools_service.runner)
        self.dialogs = []
        self.config = None

    def run(self, prepared_config=None):
        host = self.window
        if host.current_project is None:
            QMessageBox.information(host, TRAIT_HISTORY_METHOD, "Create or open a project first.")
            return
        if host._analysis_input_change_blocked():
            return
        try:
            config = deepcopy(prepared_config)
            if config is None:
                if host.current_matrix is None:
                    raise ValueError("Select a trait dataset first.")
                dialog = TraitHistoryConfigDialog(host.current_matrix.state_columns, self.config, host)
                if not dialog.exec_():
                    return
                config = dialog.config
            self.service.validate_inputs(host.current_tree, host.current_matrix, config)
            self.service.runner.resolve_rscript_path()
            run_id = host._begin_project_trait_run(TRAIT_HISTORY_METHOD, config)
            run = host.current_project.run_by_id(run_id)
            directory = host.project_service.resolve_relative_path(host.current_project, run.run_directory)
            tree, matrix = host.current_tree.copy(method="deepcopy"), deepcopy(host.current_matrix)
            self.config = deepcopy(config)
            operation = lambda progress: self.service.analyze(tree=tree, matrix=matrix,
                config=config, directory=directory, progress_callback=progress)
            self._background(operation, self._completed, "Generating discrete trait histories...")
        except Exception as exc:
            self._failed(str(exc))

    def _background(self, operation, success, label, done_message="Discrete trait histories ready"):
        host = self.window
        action = self.background_action
        def succeeded(reader):
            try:
                success(reader)
                host.progress_panel.set_done(done_message)
            except Exception as exc:
                self._failed(str(exc))
        host._start_analysis_worker(worker_attr_name="trait_history_worker",
            worker=TraitHistoryWorker(operation), action=action,
            busy_text=label, on_success=succeeded, on_failed=self._failed,
            on_progress=self._progress,
            on_finished=lambda: host._finish_analysis_worker("trait_history_worker", action))

    @property
    def background_action(self):
        return self.window.run_trait_histories_action

    def _progress(self, done, total, message):
        self.window.progress_panel.set_progress(min(95, int(90 * done / max(1, total))), message)

    def _failed(self, message):
        host = self.window
        if host.current_project is not None and host._pending_trait_project_run_id:
            run_id = host._pending_trait_project_run_id
            run = host.current_project.run_by_id(run_id)
            directory = host.project_service.resolve_relative_path(host.current_project, run.run_directory)
            request = directory / "request.json"
            try:
                host.project_service.fail_analysis_run(host.current_project, run_id, message,
                    generated_config_path=request if request.exists() else "",
                    log_paths=list(directory.glob("*.log")))
            except OSError as exc:
                run.status, run.error_message = "failed", str(message)
                message += "\nCould not persist the failure record; check disk space and permissions: " + str(exc)
            finally:
                host._pending_trait_project_run_id = ""
            host._refresh_project_explorer()
        host.progress_panel.set_error(self.failure_title)
        QMessageBox.critical(host, self.failure_title, str(message))

    def _completed(self, reader):
        host, projects = self.window, self.window.project_service
        project = host.current_project
        run_id = host._pending_trait_project_run_id
        prefix = projects.relative_path(project, reader.root)
        metadata = dict(method=TRAIT_HISTORY_METHOD, trait_column=reader.config.trait_column,
            history_count=reader.sample_count, backend=reader.metadata["backend"],
            source_file_manifest=[dict(row, path=str(Path(prefix) / row["path"]).replace("\\", "/"))
                                  for row in reader.metadata["files"]])
        rscript = self.service.runner.resolve_rscript_path()
        effective = {key: value for key, value in reader.metadata.items() if key not in ("files", "parts")}
        effective["Q"] = reader.Q
        run = project.run_by_id(run_id)
        previous_objects, previous_run = list(project.objects), deepcopy(vars(run))
        try:
            item = projects.register_result_object(project, run_id, object_type="trait_history_set",
                name="%s histories (%d)" % (reader.config.trait_column, reader.sample_count),
                result_path=reader.path, metadata=metadata)
            projects.complete_analysis_run(project, run_id, effective_parameters=effective,
                generated_config_path=reader.root / "request.json", log_paths=list(reader.root.glob("*.log")),
                engine={"rscript_executable": {"path": str(rscript), "sha256": projects.sha256(rscript)},
                        "backend": reader.metadata["backend"], "phytools_version": reader.metadata["phytools_version"]})
        except Exception:
            # A failed final save must not leave a registered success object.
            project.objects[:] = previous_objects
            vars(run).clear()
            vars(run).update(previous_run)
            raise
        host._pending_trait_project_run_id = ""
        host._refresh_project_explorer(select_object_id=item.object_id)
        self.show(reader)

    def open_saved(self, item):
        project, projects = self.window.current_project, self.window.project_service
        def operation(progress):
            path = projects.verify_object_path(project, item)
            return TraitHistoryReader(path)
        self._background(operation, self.show, "Verifying saved trait histories...")

    def show(self, reader):
        project = self.window.current_project
        dialog = TraitHistoryDialog(reader, self.window,
            export_callback=lambda kind, path: self.export(project, reader, kind, path))
        self.dialogs.append(dialog)
        dialog.show()

    def export(self, project, reader, kind, path):
        if project is not self.window.current_project:
            QMessageBox.warning(self.window, "History Export Failed", "The source project is no longer open.")
            return
        if self.window._analysis_input_change_blocked():
            return
        self._background(lambda progress: self.service.export_table(reader, kind, path, progress),
            lambda result: None, "Exporting history " + kind + "...", "History table exported")

    def close_all(self):
        for dialog in self.dialogs:
            dialog.close()
            dialog.deleteLater()
        self.dialogs = []
