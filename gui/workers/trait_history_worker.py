from PyQt5.QtCore import pyqtSignal
from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker


class TraitHistoryWorker(CancellableAnalysisWorker):
    progress = pyqtSignal(int, int, str)

    def __init__(self, operation):
        super().__init__()
        self.operation = operation

    def _analyze(self):
        return self.operation(self.report_progress)
