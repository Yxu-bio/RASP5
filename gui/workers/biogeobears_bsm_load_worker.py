from PyQt5.QtCore import pyqtSignal
from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker


class BioGeoBEARSBSMLoadWorker(CancellableAnalysisWorker):
    progress = pyqtSignal(int, int, str)

    def __init__(self, *, service, source_path, destination_directory=None):
        super().__init__()
        self.service = service
        self.source_path = source_path
        self.destination_directory = destination_directory

    def _analyze(self):
        if self.destination_directory:
            result = self.service.stage_existing_bsm_events(
                self.source_path,
                self.destination_directory,
                progress_callback=self.report_progress,
            )
        else:
            result = self.service.load_existing_bsm_events(
                self.source_path,
                progress_callback=self.report_progress,
            )
        return result
