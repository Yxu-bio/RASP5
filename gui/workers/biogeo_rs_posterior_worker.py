from PyQt5.QtCore import QThread, pyqtSignal


class BiogeoRSPosteriorWorker(QThread):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal(str)

    def __init__(self, service, **options):
        super().__init__()
        self.service = service
        self.options = options

    def cancel(self):
        self.service.cli.cancel()

    def run(self):
        try:
            result = self.service.analyze(**self.options)
        except InterruptedError as exc:
            self.cancelled.emit(str(exc))
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)
