from PyQt5.QtCore import QThread, pyqtSignal


class ProjectRunDeleteWorker(QThread):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, *, service, project, run_id):
        super().__init__()
        self.service = service
        self.project = project
        self.run_id = str(run_id or "")

    def run(self):
        try:
            result = self.service.delete_analysis_run(
                self.project,
                self.run_id,
            )
        except Exception as exc:
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(result)
