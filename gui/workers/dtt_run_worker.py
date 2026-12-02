from PyQt5.QtCore import pyqtSignal
from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker


class DTTRunWorker(CancellableAnalysisWorker):
    progress = pyqtSignal(int, int, str)

    def __init__(self, *, service, tree, matrix, config, tree_entries=None, run_name=None, reconstruction=None):
        super().__init__()
        self.service = service
        self.arguments = dict(tree=tree, matrix=matrix, config=config, tree_entries=tree_entries,
                              run_name=run_name, progress_callback=self.report_progress, reconstruction=reconstruction)

    def _analyze(self):
        return self.service.analyze(**self.arguments)
