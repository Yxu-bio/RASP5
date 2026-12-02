from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker


class DECRunWorker(CancellableAnalysisWorker):

    def __init__(
            self,
            *,
            service,
            tree,
            matrix,
            run_name=None,
            config=None,
            scale_tree_to_root_age=False,
    ):
        super().__init__()
        self.service = service
        self.tree = tree
        self.matrix = matrix
        self.run_name = run_name
        self.config = config
        self.scale_tree_to_root_age = scale_tree_to_root_age

    def _analyze(self):
        result = self.service.analyze(
            tree=self.tree,
            matrix=self.matrix,
            run_name=self.run_name,
            config=self.config,
            scale_tree_to_root_age=self.scale_tree_to_root_age,
        )
        return result
