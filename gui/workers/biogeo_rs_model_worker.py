from PyQt5.QtCore import QThread, pyqtSignal


class BiogeoRSModelWorker(QThread):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal(str)
    progress = pyqtSignal(int, int, str)

    def __init__(self, *, service, tree, matrix, source_tree_path, config, run_directory):
        super().__init__()
        self.service = service
        self.tree = tree
        self.matrix = matrix
        self.source_tree_path = source_tree_path
        self.config = config
        self.run_directory = run_directory

    def cancel(self):
        self.service.cli.cancel()

    def run(self):
        try:
            result = self.service.analyze(
                tree=self.tree, matrix=self.matrix, source_tree_path=self.source_tree_path,
                config=self.config, run_directory=self.run_directory,
                progress_callback=self.progress.emit)
        except InterruptedError as exc:
            self.cancelled.emit(str(exc))
            return
        except Exception as exc:
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(result)
