from copy import deepcopy
from PyQt5.QtCore import QObject
from PyQt5.QtWidgets import QMessageBox
from application.services.corhmm_analysis_service import CorHMMAnalysisService
from gui.dialogs.corhmm_config_dialog import CorHMMConfigDialog
from gui.workers.corhmm_run_worker import CorHMMRunWorker


class CorHMMController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.service = CorHMMAnalysisService(window.phytools_service.runner)

    def run(self, prepared_config=None):
        host = self.window
        if host.current_project is None:
            QMessageBox.information(host, "corHMM", "Create or open a project first.")
            return
        if host._analysis_input_change_blocked():
            return
        try:
            if host.current_matrix is None:
                raise ValueError("corHMM requires a trait dataset.")
            config = deepcopy(prepared_config)
            if config is None:
                dialog = CorHMMConfigDialog(host.current_matrix.state_columns, host.current_corhmm_config, host, matrix=host.current_matrix)
                if not dialog.exec_():
                    return
                config = dialog.config
            self.service.validate_inputs(host.current_tree, host.current_matrix, config)
            self.service.runner.resolve_rscript_path()
            run_id = host._begin_project_trait_run("corHMM", config)
            run = host.current_project.run_by_id(run_id)
            root = host.project_service.resolve_relative_path(host.current_project, run.run_directory)
            host.current_corhmm_config = deepcopy(config)
            tree, matrix = host._copy_tree_for_worker(host.current_tree), deepcopy(host.current_matrix)
            operation = lambda progress: self.service.analyze(tree=tree, matrix=matrix,
                config=config, directory=root, progress_callback=progress)
            host._start_analysis_worker(worker_attr_name="corhmm_worker", worker=CorHMMRunWorker(operation),
                action=host.run_corhmm_action, busy_text="Running corHMM",
                on_success=self.completed, on_failed=self.failed, on_progress=self.progress,
                on_finished=lambda: host._finish_analysis_worker("corhmm_worker", host.run_corhmm_action))
        except Exception as exc:
            self.failed(str(exc))

    def progress(self, done, total, message):
        self.window.progress_panel.set_progress(min(95, int(90 * done / max(total, 1))), message)

    def failed(self, message):
        host = self.window
        host._fail_pending_project_trait_run(message)
        host.progress_panel.set_error("corHMM failed")
        QMessageBox.critical(host, "corHMM Failed", str(message))

    def completed(self, result):
        host, project = self.window, self.window.current_project
        run = project.run_by_id(host._pending_trait_project_run_id)
        old_objects, old_run = list(project.objects), deepcopy(vars(run))
        old_active = deepcopy(project.active_object_ids)
        try:
            item = host._register_project_trait_result(result)
        except Exception as exc:
            project.objects[:] = old_objects
            vars(run).clear()
            vars(run).update(old_run)
            project.active_object_ids.clear()
            project.active_object_ids.update(old_active)
            host._pending_trait_project_run_id = run.run_id
            self.failed(str(exc))
            return
        host._finish_range_result(result, result.model_name, item)
