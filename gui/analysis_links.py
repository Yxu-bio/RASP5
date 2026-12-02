"""Connect existing result views and the existing task/project lifecycle."""
from PyQt5.QtCore import QObject
from PyQt5.QtWidgets import QAction, QMessageBox

from application.services.analysis_link_service import AnalysisLinkService
from gui.dialogs.analysis_link_dialog import AnalysisLinkDialog
from gui.workers.analysis_link_worker import AnalysisLinkWorker


class AnalysisLinkController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.service = AnalysisLinkService(window.project_service)
        self.dialogs, self.event_views = [], []
        self.action = QAction("Analysis link", self)

    def attach(self, view, object_id):
        project = self.window.current_project
        if project is None or project.object_by_id(object_id) is None:
            view.link_button.setEnabled(False)
            view.link_button.setToolTip("Save these stochastic histories to a project before linking.")
            return
        self.event_views.append(view)
        view.destroyed.connect(lambda *_: self._forget_view(view))
        view.link_button.clicked.connect(lambda: self.open_event(project, object_id, view))
        view.link_selection_changed.connect(lambda row: self.selection_changed(view, row))

    def _forget_view(self, view):
        if view in self.event_views:
            self.event_views.remove(view)
        for dialog in self.dialogs:
            if dialog.source_view is view:
                dialog.source_view = None
                dialog.filter_button.setEnabled(False)

    def selection_changed(self, view, row):
        for dialog in self.dialogs:
            if dialog.isVisible() and dialog.source_view is view:
                dialog.set_event(row)

    def _guard(self, project):
        if project is not self.window.current_project:
            raise ValueError("The source project is no longer open.")
        if self.window._analysis_input_change_blocked():
            return False
        return True

    def _error(self, message):
        QMessageBox.warning(self.window, "Cannot Link Analyses", str(message))

    def open_event(self, project, object_id, view):
        try:
            if not self._guard(project):
                return
            event = view.selected_link_event()
            if event is None:
                raise ValueError("Select an event row first.")
            bsm = self.service.bsm(project, object_id)
            dialog = AnalysisLinkDialog(self, project, bsm, event, view)
            low, high = view.link_time_window()
            if low is not None:
                dialog.youngest_edit.setText("%.17g" % low)
            if high is not None:
                dialog.oldest_edit.setText("%.17g" % high)
            self.dialogs.append(dialog)
            dialog.show()
        except Exception as exc:
            self._error(exc)

    def _background(self, operation, success):
        def succeeded(result):
            try:
                success(result)
                self.window.progress_panel.set_done("Analysis link sources verified")
            except Exception as exc:
                failed(str(exc))
        def failed(message):
            self.window.progress_panel.set_error("Analysis link failed")
            self._error(message)
        self.window._start_analysis_worker(worker_attr_name="analysis_link_worker",
            worker=AnalysisLinkWorker(operation), action=self.action, busy_text="Verifying analysis link sources...",
            on_success=succeeded, on_failed=failed,
            on_finished=lambda: self.window._finish_analysis_worker("analysis_link_worker", self.action))

    def open_saved(self, item):
        project = self.window.current_project
        def show(payload):
            dialog = AnalysisLinkDialog(self, project, self.service.bsm(project, payload["bsm_object_id"]),
                                        payload["event"], saved=payload)
            self.dialogs.append(dialog)
            dialog.show()
        self._background(lambda: self.service.read(project, item), show)

    def save(self, dialog):
        try:
            if not self._guard(dialog.project):
                return
            low, high = dialog.time_window()
            if dialog.event is None or dialog.trait is None:
                raise ValueError("Select a mapped event and compatible trait result first.")
            bsm_id, trait_id, event = dialog.bsm.object_id, dialog.trait.item.object_id, dict(dialog.event)
            def saved(payload):
                item = self.service.save(dialog.project, payload, validated=True)
                dialog.status.setText("Saved link: %s" % item.name)
                self.window._refresh_project_explorer(select_object_id=item.object_id)
            self._background(lambda: self.service.build(dialog.project, bsm_id, trait_id, event, low, high), saved)
        except Exception as exc:
            self._error(exc)

    def sync_tree(self, dialog):
        view = dialog.linked_view
        if view is not None and view is self.window.current_result_window and dialog.trait is not None:
            if view.project_source_object_id == dialog.trait.item.object_id:
                key = "|".join(dialog.event["taxa"]) if dialog.event is not None else ""
                view._set_selected_clade(key, toggle=False)

    def show_tree(self, dialog, dtt=False):
        try:
            if not self._guard(dialog.project):
                return
            dialog.check_trait()
            if dialog.trait is None or dialog.event is None or not dialog.tree_button.isEnabled():
                raise ValueError("Select a mapped event and compatible trait result first.")
            low, high = dialog.time_window()
            if not low <= dialog.event["age"] <= high:
                raise ValueError("The selected event is outside the shared time window.")
            item = dialog.trait.item
            view = self.window.current_result_window
            if view is None or view.project_source_object_id != item.object_id:
                self.window._restore_project_reconstruction_result(item)
                self.window.open_result_window()
                view = self.window.current_result_window
            dialog.linked_view = view
            self.sync_tree(dialog)
            if dtt:
                view.dtt_action.setChecked(True)
                view.dtt_panel.add_linked_group(dialog.event["taxa"], low, high)
            view.show()
            view.raise_()
        except Exception as exc:
            self._error(exc)

    def apply_event_window(self, dialog):
        try:
            if not self._guard(dialog.project):
                return
            low, high = dialog.time_window()
            if dialog.source_view is not None:
                dialog.source_view.set_link_time_window(low, high)
        except Exception as exc:
            self._error(exc)

    def close_all(self):
        for dialog in self.dialogs + self.event_views:
            dialog.close()
        self.dialogs.clear()
        self.event_views.clear()
