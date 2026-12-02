from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker


class BBMRunWorker(CancellableAnalysisWorker):

    def __init__(
        self,
        *,
        service,
        tree,
        matrix,
        config,
        run_name=None,
    ):
        super().__init__()
        self.service = service
        self.tree = tree
        self.matrix = matrix
        self.config = config
        self.run_name = run_name

    def _analyze(self):
        result = self.service.analyze(
            tree=self.tree,
            matrix=self.matrix,
            config=self.config,
            run_name=self.run_name,
        )
        return result
