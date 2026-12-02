from gui.workers.biogeo_rs_posterior_worker import BiogeoRSPosteriorWorker
from PyQt5.QtCore import pyqtSignal


class SBiogeoRSRunWorker(BiogeoRSPosteriorWorker):
    progress = pyqtSignal(int, int, str)

    def __init__(self, service, **options):
        super().__init__(service, **options)
        self.options["progress_callback"] = self.progress.emit

    def cancel(self):
        self.service.cancel()
