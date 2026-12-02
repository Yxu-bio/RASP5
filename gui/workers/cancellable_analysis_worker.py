from PyQt5.QtCore import QThread, pyqtSignal

from infrastructure.task_cancellation import CancellationToken, cancellation_scope


class CancellableAnalysisWorker(QThread):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.cancellation = CancellationToken()

    def cancel(self):
        self.cancellation.cancel()

    def report_progress(self, *args):
        self.cancellation.check()
        self.progress.emit(*args)

    def run(self):
        try:
            with cancellation_scope(self.cancellation):
                self.cancellation.check()
                result = self._analyze()
                self.cancellation.check()
        except Exception as exc:
            self.cancellation.close()
            if self.cancellation.event.is_set():
                self.cancelled.emit("Analysis cancelled by the user. Partial files and logs were kept.")
            else:
                self.failed.emit(str(exc))
            return
        self.cancellation.close()
        self.succeeded.emit(result)

    def _analyze(self):
        raise NotImplementedError
