from PyQt5.QtCore import Qt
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
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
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
        self.cancel_button = QPushButton("Cancel")
        button_style(self.cancel_button, "X")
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

    def set_cancel_handler(self, handler, text: str = "Cancel") -> None:
        self._cancel_handler = handler
        self.cancel_button.setText(text)
        self.cancel_button.setEnabled(handler is not None)
        self.cancel_button.setVisible(handler is not None)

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

    def set_busy_indeterminate(self, message: str) -> None:
        self.label.set_status_icon(status_icon("running"))
        self.clear_cancel_handler()
        self._set_message(message)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.show()

    def set_progress(self, value: int, message: str = "") -> None:
        self.label.set_status_icon(status_icon("running"))
        self.progress_bar.show()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(max(0, min(100, int(value))))
        if message:
            self._set_message(message)

    def set_done(self, message: str = 'Completed') -> None:
        self.label.set_status_icon(status_icon("completed"))
        self.clear_cancel_handler()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._set_message(message)
        self.progress_bar.hide()

    def set_error(self, message: str = 'Failed') -> None:
        self.label.set_status_icon(status_icon("failed"))
        self.clear_cancel_handler()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_message(message)
        self.progress_bar.hide()
