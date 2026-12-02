from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker


class AnalysisLinkWorker(CancellableAnalysisWorker):
    """File validation only; uses the normal task cancellation/lifecycle."""

    def __init__(self, operation):
        super().__init__()
        self.operation = operation

    def _analyze(self):
        return self.operation()
