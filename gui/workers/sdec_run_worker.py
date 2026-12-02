from PyQt5.QtCore import pyqtSignal
from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker


class SDECRunWorker(CancellableAnalysisWorker):
    progress = pyqtSignal(int, int, str)

    def __init__(
        self,
        *,
        service,
        reference_tree,
        matrix,
        tree_entries,
        run_name_prefix="sdec",
        config=None,
        run_directory_name=None,
    ):
        super().__init__()
        self.service = service
        self.reference_tree = reference_tree
        self.matrix = matrix
        self.tree_entries = list(tree_entries or [])
        self.run_name_prefix = run_name_prefix
        self.config = config
        self.run_directory_name = run_directory_name

    def _analyze(self):
        result = self.service.analyze(
            reference_tree=self.reference_tree,
            matrix=self.matrix,
            tree_entries=self.tree_entries,
            run_name_prefix=self.run_name_prefix,
            config=self.config,
            progress_callback=self.report_progress,
            run_directory_name=self.run_directory_name,
        )
        return result
