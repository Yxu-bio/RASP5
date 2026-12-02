"""Downstream histories reuse the existing trait worker, run and export lifecycle."""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import json
from PyQt5.QtWidgets import QAction

from application.services.corhmm_history_service import CorHMMHistoryService
from domain.models.corhmm_config import history_unavailable_reason
from gui.trait_histories import TraitHistoryController
from gui.dialogs.corhmm_history_config_dialog import CorHMMHistoryConfigDialog
from infrastructure.corhmm.history_reader import CorHMMHistoryReader


class CorHMMHistoryController(TraitHistoryController):
    failure_title = "corHMM Histories Failed"
    def __init__(self, window):
        super().__init__(window)
        self.service = CorHMMHistoryService(window.phytools_service.runner)
        self._history_action = QAction("corHMM Histories", self)

    @property
    def background_action(self):
        return self._history_action

    def run_for_result(self, object_id, prepared_config=None):
        host, projects = self.window, self.window.project_service
        project = host.current_project
        if project is None or host._analysis_input_change_blocked():
            return
        try:
            item = project.object_by_id(object_id)
            if item is None or item.object_type != "trait_result" or item.metadata.get("method") != "corHMM":
                raise ValueError("Select a saved corHMM result first.")
            projects.verify_object_path(project, item)
            source_run = project.run_by_id(item.generated_by_run_id)
            if source_run is None or source_run.status != "completed":
                raise ValueError("The source corHMM analysis is not complete.")
            reason = history_unavailable_reason(source_run.effective_parameters.get("backend_version"),
                                                 source_run.requested_config.get("fixed_nodes"))
            if reason:
                raise ValueError(reason)
            config = deepcopy(prepared_config)
            if config is None:
                dialog = CorHMMHistoryConfigDialog(item.name, self.config, host)
                if not dialog.exec_():
                    return
                config = dialog.config
            config.validate()
            source_directory = projects.resolve_relative_path(project, source_run.run_directory)
            self.service.runner.resolve_rscript_path()
            inputs = [item.object_id] + list(source_run.input_object_ids)
            run = projects.begin_analysis_run(project, "corHMM Histories", inputs,
                requested_config=dict(asdict(config), source_result_object_id=item.object_id))
            host._pending_trait_project_run_id = run.run_id
            host._refresh_project_explorer()
            root = projects.resolve_relative_path(project, run.run_directory)
            self.config = deepcopy(config)
            def operation(progress):
                snapshot = json.loads(projects.verify_object_path(project, item).read_text(encoding="utf-8"))
                return self.service.analyze(source_directory=source_directory, config=config, directory=root,
                    progress_callback=progress, expected_statistics=snapshot["model_statistics"])
            self._background(operation, self._completed,
                "Generating corHMM histories...", "corHMM histories ready")
        except Exception as exc:
            self._failed(str(exc))

    def _completed(self, reader):
        host, projects = self.window, self.window.project_service
        project = host.current_project
        run = project.run_by_id(host._pending_trait_project_run_id)
        prefix = projects.relative_path(project, reader.root)
        metadata = dict(method="corHMM Histories", trait_column=reader.config.trait_column,
            history_count=reader.sample_count, backend=reader.metadata["backend"],
            source_result_object_id=run.requested_config["source_result_object_id"],
            source_file_manifest=[dict(r, path=(Path(prefix) / r["path"]).as_posix()) for r in reader.metadata["files"]])
        old_objects, old_run = list(project.objects), deepcopy(vars(run))
        try:
            item = projects.register_result_object(project, run.run_id, object_type="corhmm_history_set",
                name="%s corHMM histories (%d)" % (reader.config.trait_column, reader.sample_count),
                result_path=reader.path, metadata=metadata)
            effective = {k: v for k, v in reader.metadata.items() if k not in ("files", "parts")}
            effective["Q"] = reader.Q
            projects.complete_analysis_run(project, run.run_id, effective_parameters=effective,
                generated_config_path=reader.root / "request.json", log_paths=list(reader.root.glob("*.log")),
                engine=dict(backend=reader.metadata["backend"], backend_version=reader.metadata["backend_version"],
                    rscript_executable=dict(path=str(self.service.runner.resolve_rscript_path()),
                        sha256=projects.sha256(self.service.runner.resolve_rscript_path()))))
        except Exception:
            project.objects[:] = old_objects
            vars(run).clear()
            vars(run).update(old_run)
            raise
        host._pending_trait_project_run_id = ""
        host._refresh_project_explorer(select_object_id=item.object_id)
        self.show(reader)

    def open_saved(self, item):
        project, projects = self.window.current_project, self.window.project_service
        self._background(lambda progress: CorHMMHistoryReader(projects.verify_object_path(project, item)),
            self.show, "Verifying saved corHMM histories...", "corHMM histories ready")

    def show(self, reader):
        from gui.dialogs.trait_history_dialog import TraitHistoryDialog
        project = self.window.current_project
        dialog = TraitHistoryDialog(reader, self.window)
        dialog.export_callback = lambda kind, path: self.export(project, dialog.reader, kind, path)
        self.dialogs.append(dialog)
        dialog.show()
