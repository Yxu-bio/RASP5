from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker


class BioGeoBEARSRunWorker(CancellableAnalysisWorker):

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
        self.run_name = run_name
        self.config = config

    def _analyze(self):
        result = self.service.analyze(
            tree=self.tree,
            matrix=self.matrix,
            run_name=self.run_name,
            config=self.config,
        )
        return result
