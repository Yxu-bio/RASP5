from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPalette
from PyQt5.QtWidgets import QWidget, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QStylePainter
from gui.icons import icon, status_icon
from gui.presentation import button_style


class _TaskMessageLabel(QLabel):
    def set_status_icon(self, value):
        self._status_icon = value
        self.update()

    def setText(self, text):
        super().setText(text)
        self.setToolTip(text)

    def display_text(self):
        return self.fontMetrics().elidedText(self.text(), Qt.ElideRight, max(0, self.contentsRect().width() - 24))

    def paintEvent(self, event):
        painter = QStylePainter(self)
        rect = self.contentsRect()
        symbol = getattr(self, "_status_icon", None)
        if symbol is not None:
            symbol.paint(painter, rect.left(), rect.center().y() - 8, 16, 16)
        painter.drawItemText(rect.adjusted(24, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter,
                             self.palette(), self.isEnabled(), self.display_text(), QPalette.WindowText)


class ProgressPanel(QWidget):
    activity_changed = pyqtSignal(str, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.activity = "idle"
        self._task_context = ""
        self._message = "Idle"

        self.label = _TaskMessageLabel('Idle')
        self.label.set_status_icon(icon("Info"))
        self.label.setTextFormat(Qt.PlainText)
        self.label.setMinimumWidth(110)
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        self.progress_bar.setMaximumWidth(420)
        self.cancel_button = QPushButton("Cancel Task")
        button_style(self.cancel_button, "Square")
        self.cancel_button.setVisible(False)
        self.cancel_button.clicked.connect(self._request_cancel)
        self._cancel_handler = None

        layout = QHBoxLayout()
        layout.setContentsMargins(8, 2, 8, 2)
        layout.setSpacing(8)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.progress_bar, 1)
        layout.addWidget(self.cancel_button)
        self.setLayout(layout)

    def set_task_context(self, context="") -> None:
        self._task_context = str(context or "")
        self._set_message(self._message)

    def _set_message(self, message):
        self._message = message
        self.label.setText("%s | %s" % (self._task_context, message)
                           if self._task_context else message)

    @property
    def message(self):
        return self._message

    def _set_activity(self, activity):
        if activity == "running" and self.activity == activity:
            return
        self.activity = activity
        self.activity_changed.emit(activity, self.message)

    def set_cancel_handler(self, handler, text: str = "Cancel Task") -> None:
        self._cancel_handler = handler
        self.cancel_button.setText(text)
        self.cancel_button.setMinimumWidth(max(
            self.cancel_button.fontMetrics().horizontalAdvance(label)
            for label in (text, "Cancelling...")) + 44)
        self.cancel_button.setEnabled(handler is not None)
        self.cancel_button.setVisible(handler is not None)
        self.cancel_button.setToolTip("Stop the running task and keep its inputs and logs.")

    def set_cancelling(self) -> None:
        self.cancel_button.setText("Cancelling...")
        self.cancel_button.setEnabled(False)
        self._set_message("Cancelling task; waiting for computation to stop")
        self.progress_bar.setRange(0, 0)
        self.progress_bar.show()
        self._set_activity("running")

    def set_cancelled(self, message="Cancelled") -> None:
        self.set_idle(message)
        self.label.set_status_icon(status_icon("cancelled"))

    def clear_cancel_handler(self) -> None:
        self._cancel_handler = None
        self.cancel_button.setEnabled(False)
        self.cancel_button.setVisible(False)

    def _request_cancel(self) -> None:
        handler = self._cancel_handler
        if handler is None:
            return
        self.cancel_button.setEnabled(False)
        handler()

    def set_idle(self, message: str = 'Idle') -> None:
        self.label.set_status_icon(icon("Info"))
        self.clear_cancel_handler()
        self._set_message(message)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        self._set_activity("idle")

    def set_busy_indeterminate(self, message: str, keep_cancel=False) -> None:
        self.label.set_status_icon(status_icon("running"))
        if not keep_cancel:
            self.clear_cancel_handler()
        self._set_message(message)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.show()
        self._set_activity("running")

    def set_progress(self, value: int, message: str = "") -> None:
        self.label.set_status_icon(status_icon("running"))
        self.progress_bar.show()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(max(0, min(100, int(value))))
        if message:
            self._set_message(message)
        self._set_activity("running")

    def set_done(self, message: str = 'Completed') -> None:
        self.label.set_status_icon(status_icon("completed"))
        self.clear_cancel_handler()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._set_message(message)
        self.progress_bar.hide()
        self._set_activity("completed")

    def set_error(self, message: str = 'Failed') -> None:
        self.label.set_status_icon(status_icon("failed"))
        self.clear_cancel_handler()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_message(message)
        self.progress_bar.hide()
        self._set_activity("failed")
