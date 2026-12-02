"""Keep wheel gestures for navigation, never incidental parameter changes."""
from PyQt5.QtCore import QCoreApplication, QEvent, QObject, QPointF
from PyQt5.QtGui import QWheelEvent
from PyQt5.QtWidgets import (
    QAbstractScrollArea, QAbstractSpinBox, QComboBox, QDial, QSlider, QWidget,
)


class ParameterWheelGuard(QObject):
    def eventFilter(self, watched, event):
        if event.type() != QEvent.Wheel or not isinstance(watched, QWidget):
            return False
        control = watched
        while control is not None:
            if isinstance(control, (QAbstractSpinBox, QComboBox, QSlider, QDial)):
                break
            # A combo's open item view and normal scrolling views keep their wheel behavior.
            if isinstance(control, QAbstractScrollArea) or control.isWindow():
                return False
            control = control.parentWidget()
        if control is None:
            return False
        parent = control.parentWidget()
        while parent is not None:
            if isinstance(parent, QAbstractScrollArea):
                viewport = parent.viewport()
                forwarded = QWheelEvent(QPointF(viewport.mapFromGlobal(event.globalPos())), event.globalPosF(),
                    event.pixelDelta(), event.angleDelta(), event.buttons(), event.modifiers(),
                    event.phase(), event.inverted(), event.source())
                QCoreApplication.sendEvent(viewport, forwarded)
                break
            parent = parent.parentWidget()
        event.accept()
        return True


def install_parameter_wheel_guard(app):
    if not hasattr(app, "_parameter_wheel_guard"):
        app._parameter_wheel_guard = ParameterWheelGuard(app)
        app.installEventFilter(app._parameter_wheel_guard)
    return app._parameter_wheel_guard
