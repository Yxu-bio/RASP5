from PyQt5.QtCore import QThread, pyqtSignal


class ProjectCacheClearWorker(QThread):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, *, service, project):
        super().__init__()
        self.service = service
        self.project = project

    def run(self):
        try:
            result = self.service.clear_project_cache(self.project)
        except Exception as exc:
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(result)
