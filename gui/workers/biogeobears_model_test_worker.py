from PyQt5.QtCore import QThread, pyqtSignal


class BioGeoBEARSModelTestWorker(QThread):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(int, int, str)

    def __init__(
        self,
        *,
        service,
        tree,
        matrix,
        config,
        run_name_prefix="bgb_model_test",
        run_directory_name=None,
    ):
        super().__init__()
        self.service = service
        self.tree = tree
        self.matrix = matrix
        self.run_name_prefix = run_name_prefix
        self.config = config
        self.run_directory_name = run_directory_name

    def run(self):
        try:
            result = self.service.analyze(
                tree=self.tree,
                matrix=self.matrix,
                run_name_prefix=self.run_name_prefix,
                config=self.config,
                progress_callback=self.progress.emit,
                run_directory_name=self.run_directory_name,
            )
        except Exception as exc:
            self.failed.emit(str(exc))
            return

        self.succeeded.emit(result)
