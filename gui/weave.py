"""History association using the normal RASP project task lifecycle."""
import os
from copy import deepcopy
from dataclasses import asdict
from PyQt5.QtCore import QObject
from PyQt5.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                            QLabel, QMessageBox, QSpinBox, QVBoxLayout)
from application.services.weave_analysis_service import WeaveAnalysisService
from application.services.weave_state_state_service import WeaveStateStateService
from application.services.weave_null_service import WeaveNullService
from domain.models.weave_config import WeaveConfig, WEAVE_METHOD
from domain.models.weave_null_config import WeaveNullConfig
from domain.models.weave_state_state_config import WeaveStateStateConfig, STATE_STATE_METHOD
from infrastructure.weave.trait_sources import TRAIT_HISTORY_TYPES, trait_labels
from gui.icons import icon
from gui.workers.trait_history_worker import TraitHistoryWorker


NULL_METHOD = "PhyloWeave Conditional Null (Research)"


class WeaveConfigDialog(QDialog):
    def __init__(self, project, projects, parent=None, comparison="state_state"):
        super().__init__(parent)
        if comparison != "state_state":
            raise ValueError("State x Event and conditional null analyses are not available in the user interface.")
        self.project, self.projects = project, projects
        self.setWindowTitle("PhyloWeave | State x State")
        self.resize(740, 430)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.mode = QComboBox()
        self.mode.addItem("State x State: state coexistence", "state_state")
        self.mode.setCurrentIndex(max(0, self.mode.findData(comparison)))
        form.addRow("Analysis", self.mode)
        self.trait = QComboBox()
        self.bsm = QComboBox()
        self.state = QComboBox()
        self.pairs, self.seed = QSpinBox(), QSpinBox()
        self.pairs.setRange(1, 100000)
        self.pairs.setValue(100)
        self.seed.setRange(0, 2147483646)
        self.seed.setValue(1)
        for label, widget in (("Trait histories", self.trait), ("Geographic histories", self.bsm),
                              ("Focal state (X = 1)", self.state), ("History pairs", self.pairs), ("Pairing seed", self.seed)):
            form.addRow(label, widget)
        layout.addLayout(form)
        self.null_form = form
        self.replicates, self.null_seed, self.threads = QSpinBox(), QSpinBox(), QSpinBox()
        self.replicates.setRange(1, 10000)
        self.replicates.setValue(100)
        self.max_attempts = QSpinBox()
        self.max_attempts.setRange(1, 100000)
        self.max_attempts.setValue(10000)
        self.condition = QLabel("Both tip states observed")
        self.null_seed.setRange(0, 2147483646)
        self.null_seed.setValue(1)
        self.threads.setRange(1, 128)
        self.threads.setValue(min(4, os.cpu_count() or 1))
        self.simulation_root = QComboBox()
        self.simulation_root.addItem("Select simulation root distribution", None)
        self.simulation_root.addItem("Equal", "equal")
        self.simulation_root.addItem("Stationary under fitted Q", "stationary")
        self.null_fields = []
        for label, widget in (("Acceptance condition", self.condition), ("Target accepted datasets", self.replicates),
                              ("Maximum simulation attempts", self.max_attempts), ("Simulation seed", self.null_seed),
                              ("Parallel workers", self.threads), ("Simulation root", self.simulation_root)):
            self.null_form.addRow(label, widget)
            self.null_fields.extend((widget, self.null_form.labelForField(widget)))
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch()
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("Analyze")
        self.buttons.button(QDialogButtonBox.Ok).setIcon(icon("Play"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        for item in project.objects:
            run = project.run_by_id(item.generated_by_run_id)
            if run is None or run.status != "completed":
                continue
            combo = self.trait if item.object_type in TRAIT_HISTORY_TYPES else self.bsm if item.object_type in ("bsm_event_set", "biogeo_rs_bsm") else None
            if combo is not None:
                name = item.name
                if combo is self.trait:
                    name += " | corHMM (observed)" if item.object_type == "corhmm_history_set" else " | phytools"
                combo.addItem(name, item.object_id)
        self.trait.currentIndexChanged.connect(self.update_states)
        self.mode.currentIndexChanged.connect(self.update_mode)
        self.simulation_root.currentIndexChanged.connect(self.update_validity)
        self.replicates.valueChanged.connect(self.update_validity)
        self.max_attempts.valueChanged.connect(self.update_validity)
        self.update_states()
        self.update_mode()

    def update_mode(self):
        coexistence = self.mode.currentData() == "state_state"
        self.setWindowTitle("PhyloWeave | State x State" if coexistence else "PhyloWeave | State x Event")
        self.state.setVisible(not coexistence)
        self.null_form.labelForField(self.state).setVisible(not coexistence)
        for widget in self.null_fields:
            widget.setVisible(self.mode.currentData() == "null")
        self.note.setText("Observed trait states x complete geographic ranges | Whole-tree lineage time | Descriptive; no p value"
            if coexistence else "Conditional on both tip states | Fixed geographic histories | Not calibrated; no p value"
            if self.mode.currentData() == "null" else
            "Whole tree | Branch range expansions only | Descriptive analysis; no calibrated p value")
        self.update_validity()

    def update_validity(self):
        item = self.project.object_by_id(self.trait.currentData())
        unsupported_null = self.mode.currentData() == "null" and item is not None and item.object_type == "corhmm_history_set"
        valid_states = self.state.count() >= 2 if self.mode.currentData() == "state_state" else self.state.count() == 2
        message = getattr(self, "_state_error", "")
        if unsupported_null:
            message = "corHMM histories support descriptive analyses. The research null refits ordinary Mk only; no backend substitution is allowed."
        elif self.state.count() > 2 and self.mode.currentData() != "state_state":
            message = "State x Event currently requires two observed states. State x State supports this multistate history."
        self.status.setText(message)
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(valid_states and self.bsm.count() > 0 and not unsupported_null
            and (self.mode.currentData() != "null" or (self.simulation_root.currentData() is not None
                and self.max_attempts.value() >= self.replicates.value())))

    def update_states(self):
        self.state.clear()
        self.status.clear()
        self._state_error = ""
        try:
            item = self.project.object_by_id(self.trait.currentData())
            if item is None or self.bsm.count() == 0:
                raise ValueError("Completed phytools/corHMM trait histories and BSM histories are required.")
            path = self.projects.verify_object_path(self.project, item)
            labels = trait_labels(path, item.object_type)
            self.state.addItems(labels)
            self.state.setCurrentIndex(1)
        except Exception as exc:
            self._state_error = str(exc)
        self.update_validity()

    @property
    def config(self):
        if self.mode.currentData() == "state_state":
            return WeaveStateStateConfig(self.trait.currentData(), self.bsm.currentData(), self.pairs.value(), self.seed.value())
        raise ValueError("Only state coexistence is available in the user interface.")

    @property
    def null_config(self):
        if self.mode.currentData() != "null":
            return None
        return WeaveNullConfig(self.replicates.value(), self.null_seed.value(), self.threads.value(),
            self.simulation_root.currentData(), self.max_attempts.value())


class WeaveController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.service = WeaveAnalysisService(window.project_service, window.phytools_service.runner.resolve_rscript_path,
            window.phytools_service.runner.resolve_site_library_path)
        self.null_service = WeaveNullService(window.project_service, window.phytools_service.runner)
        self.state_state_service = WeaveStateStateService(window.project_service,
            window.phytools_service.runner.resolve_rscript_path, window.phytools_service.runner.resolve_site_library_path)

    def run(self, prepared_config=None, prepared_null=None, comparison="state_state"):
        host = self.window
        if (comparison != "state_state" or prepared_null is not None or
                (prepared_config is not None and not isinstance(prepared_config, WeaveStateStateConfig))):
            QMessageBox.information(host, "Analysis Unavailable",
                "State x Event and conditional null analyses are no longer available for new analyses. Saved results remain readable.")
            return
        if host.current_project is None:
            QMessageBox.information(host, WEAVE_METHOD, "Create or open a project first.")
            return
        if host._analysis_input_change_blocked():
            return
        try:
            config = deepcopy(prepared_config)
            null = deepcopy(prepared_null)
            if config is None:
                dialog = WeaveConfigDialog(host.current_project, host.project_service, host, comparison=comparison)
                if not dialog.exec_():
                    return
                config = dialog.config
                null = dialog.null_config
            config.validate()
            coexistence = isinstance(config, WeaveStateStateConfig)
            if not coexistence or null is not None:
                raise ValueError("Only state coexistence is available in the user interface.")
            if null is not None:
                null.validate()
                item = host.current_project.object_by_id(config.trait_history_id)
                if coexistence or item is None or item.object_type != "trait_history_set":
                    raise ValueError("The conditional null supports ordinary phytools Mk State x Event only; no corHMM substitution.")
            method = NULL_METHOD if null else STATE_STATE_METHOD if coexistence else WEAVE_METHOD
            run = host.project_service.begin_analysis_run(host.current_project, method,
                [config.trait_history_id, config.bsm_history_id],
                requested_config=dict(weave=asdict(config), null=asdict(null)) if null else asdict(config))
            host._pending_weave_run_id = run.run_id
            project = host.current_project
            directory = host.project_service.resolve_relative_path(project, run.run_directory)
            def operation(progress):
                if null is None:
                    if coexistence:
                        path = self.state_state_service.analyze(project, config, directory, progress)
                        result = self.state_state_service.read(path)
                        compact = {k: v for k, v in result.items() if k not in ("history_pairs", "sources", "files")}
                        return dict(kind="state_state", path=path, effective=compact, digest=host.project_service.sha256(path))
                    return self.service.analyze(project, config, directory, progress)
                path = self.null_service.analyze(project, config, null, directory / "null-audit", progress)
                # Deep/native-history validation belongs on the worker, not Qt's
                # main thread. Only compact metadata crosses the success signal.
                report = self.null_service.read(path)
                return (path, self.null_service.project_summary(report), host.project_service.sha256(path))
            host._start_analysis_worker(worker_attr_name="weave_worker", worker=TraitHistoryWorker(operation),
                action=host.run_weave_state_state_action, busy_text="Comparing saved histories...", on_success=self.completed,
                on_failed=self.failed, on_progress=lambda done, total, message: host.progress_panel.set_progress(
                    min(95, int(done * 95 / max(1, total))), message),
                on_finished=lambda: host._finish_analysis_worker("weave_worker", host.run_weave_state_state_action))
        except Exception as exc:
            self.failed(str(exc))

    def completed(self, path):
        host, projects = self.window, self.window.project_service
        project = host.current_project
        run = project.run_by_id(host._pending_weave_run_id)
        previous_objects, previous_run = list(project.objects), deepcopy(vars(run))
        previous_active = deepcopy(project.active_object_ids)
        try:
            is_null = isinstance(path, tuple)
            if isinstance(path, dict) and path.get("kind") == "state_state":
                path, effective, digest = path["path"], path["effective"], path["digest"]
                item = projects.register_result_object(project, run.run_id, object_type="weave_state_state_result",
                    name="State x State | State coexistence", result_path=path,
                    metadata=dict(method=STATE_STATE_METHOD, pairs=effective["config"]["pairs"]))
                if item.sha256 != digest:
                    raise ValueError("The validated coexistence result changed before project registration.")
                engine = dict(backend="PhyloWeave state coexistence v1", trait=effective["trait_backend"], geography=effective["geography_backend"])
                done_message = "State coexistence saved"
            elif is_null:
                path, effective, digest = path
                item = projects.register_result_object(project, run.run_id, object_type="weave_null_result",
                    name="Conditional null (research) | " + effective["request"]["weave"]["state_one"], result_path=path,
                    metadata=dict(method=NULL_METHOD, audit_status=effective["status"],
                        completed_replicates=effective["completed_replicates"], requested_replicates=effective["requested_replicates"],
                        calibration_status="not_calibrated"))
                if item.sha256 != digest:
                    raise ValueError("The validated null result changed before project registration.")
                engine = dict(backend="PhyloWeave conditional null research v2", **effective["engine"])
                done_message = "Research simulation saved: %d/%d usable replicates; not calibrated" % (
                    effective["completed_replicates"], effective["requested_replicates"])
                if effective["status"] == "attempt_limit_reached":
                    done_message += "; simulation attempt limit reached"
            else:
                result = self.service.read(path)
                item = projects.register_result_object(project, run.run_id, object_type="weave_result",
                    name="State x Event | " + result["state_labels"]["1"], result_path=path,
                    metadata=dict(method=WEAVE_METHOD, pairs=result["config"]["pairs"],
                        opportunity_available=result["opportunity"]["available"]))
                effective = {key: value for key, value in result.items() if key not in ("history_pairs", "sources", "files")}
                engine = dict(backend="PhyloWeave descriptive statistics v1", trait=result["trait_backend"], geography=result["geography_backend"])
                done_message = "History comparison saved"
            projects.complete_analysis_run(project, run.run_id, effective_parameters=effective,
                generated_config_path=path.parent / "request.json", log_paths=list(path.parent.rglob("*.log")), engine=engine)
        except Exception as exc:
            project.objects[:] = previous_objects
            project.active_object_ids = previous_active
            vars(run).clear()
            vars(run).update(previous_run)
            self.failed(str(exc))
            return
        host._pending_weave_run_id = ""
        host._refresh_project_explorer(select_object_id=item.object_id)
        # Keep the explorer and workspace on the same result when the worker's
        # final refresh restores the current explorer selection.
        host.project_explorer.select_object(item.object_id)
        host.workspace.show_run(run.run_id)
        host.progress_panel.set_done(done_message)

    def failed(self, message):
        host = self.window
        if host.current_project is not None and host._pending_weave_run_id:
            run = host.current_project.run_by_id(host._pending_weave_run_id)
            directory = host.project_service.resolve_relative_path(host.current_project, run.run_directory)
            if run.method == NULL_METHOD:
                directory = directory / "null-audit"
            request = directory / "request.json"
            try:
                host.project_service.fail_analysis_run(host.current_project, run.run_id, message,
                    generated_config_path=request if request.exists() else "", log_paths=list(directory.rglob("*.log")))
            except OSError as exc:
                run.status, run.error_message = "failed", str(message)
                message += "\nCould not save failure record: " + str(exc)
            finally:
                host._pending_weave_run_id = ""
            host._refresh_project_explorer()
        host.progress_panel.set_error("History comparison failed")
        QMessageBox.critical(host, "PhyloWeave Analysis Failed", message)
