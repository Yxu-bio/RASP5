from PyQt5.QtCore import QThread, pyqtSignal


class ProjectRunPackageWorker(QThread):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, *, service, project, run_id, destination_path):
        super().__init__()
        self.service = service
        self.project = project
        self.run_id = str(run_id or "")
        self.destination_path = str(destination_path or "")

    def run(self):
        try:
            result = self.service.package_analysis_run(
                self.project,
                self.run_id,
                self.destination_path,
            )
        except Exception as exc:
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(result)
