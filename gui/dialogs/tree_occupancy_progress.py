from PyQt5.QtCore import QEventLoop, Qt
from PyQt5.QtWidgets import QProgressDialog

from gui.workers.trait_history_worker import TraitHistoryWorker


def load_with_progress(parent, operation):
    dialog = QProgressDialog("Reading BSM histories...", "Cancel", 0, 0, parent)
    dialog.setWindowTitle("Branch occupancy")
    dialog.setWindowModality(Qt.WindowModal)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    loop = QEventLoop(parent)
    outcome = {}

    def run(report):
        return operation(lambda n, total: report(n, total, ""))

    def update(n, total, unused):
        dialog.setRange(0, total)
        dialog.setValue(n)

    worker = TraitHistoryWorker(run)
    worker.succeeded.connect(lambda data: outcome.update(data=data))
    worker.failed.connect(lambda error: outcome.update(error=error))
    worker.progress.connect(update)
    worker.finished.connect(loop.quit)
    dialog.canceled.connect(worker.cancel)
    dialog.show()
    worker.start()
    loop.exec_()
    worker.wait()
    dialog.close()
    dialog.deleteLater()
    if "error" in outcome:
        raise ValueError(outcome["error"])
    return outcome.get("data")
