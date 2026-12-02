"""Real Qt wheel events: parameter values stay fixed while views still navigate."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from PyQt5.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QPixmap, QWheelEvent
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import (QComboBox, QDial, QDialog, QDoubleSpinBox, QLabel, QScrollArea,
                                QSlider, QSpinBox, QTableWidget, QVBoxLayout, QWidget)
    from gui.parameter_wheel_guard import install_parameter_wheel_guard
    from gui.widgets.figure_preview import FigurePreview
    errors, checks = [], []
    def exception(kind, value, trace):
        errors.append(str(value))
        (work / "exception.log").write_text("".join(traceback.format_exception(kind, value, trace)), encoding="utf-8")
    sys.excepthook = exception
    assert install_parameter_wheel_guard(app) is app._parameter_wheel_guard
    dialog = QDialog()
    dialog.resize(520, 370)
    layout = QVBoxLayout(dialog)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    content = QWidget()
    form = QVBoxLayout(content)
    controls = [QSpinBox(), QDoubleSpinBox(), QComboBox(), QComboBox(), QSlider(Qt.Horizontal), QDial()]
    controls[3].setEditable(True)
    for control in controls:
        if isinstance(control, QComboBox):
            control.addItems(["Choice %s" % i for i in range(60)])
            control.setCurrentIndex(5)
        else:
            control.setRange(0, 100)
            control.setValue(30)
        form.addWidget(control)
    filler = QLabel("Scroll space")
    filler.setMinimumHeight(1500)
    form.addWidget(filler)
    scroll.setWidget(content)
    layout.addWidget(scroll)
    dialog.show()
    dialog.activateWindow()
    QTest.qWait(100)
    def value(control):
        return control.currentIndex() if isinstance(control, QComboBox) else control.value()
    def wheel(widget, delta=QPoint(0, -120), pixels=QPoint()):
        point = widget.rect().center()
        event = QWheelEvent(QPointF(point), QPointF(widget.mapToGlobal(point)), pixels, delta,
                            Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False)
        QCoreApplication.sendEvent(widget, event)
        QTest.qWait(35)
    def passed(name):
        checks.append(name)
        print("PASS: " + name, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks, errors=errors), indent=2), encoding="utf-8")
    for focused in (False, True):
        for control in controls:
            if focused:
                control.setFocus()
            else:
                control.clearFocus()
            scroll.verticalScrollBar().setValue(0)
            before = value(control)
            wheel(control)
            assert value(control) == before, type(control).__name__
            assert scroll.verticalScrollBar().value() > 0, type(control).__name__
    passed("Focused and unfocused integer/decimal/combo/editable-combo/slider/dial: wheel only scrolls the page")
    for control in (controls[0], controls[1], controls[3]):
        before = value(control)
        wheel(control.lineEdit())
        wheel(control.lineEdit(), QPoint(120, 0))
        wheel(control.lineEdit(), QPoint(), QPoint(0, -20))
        assert value(control) == before
    passed("Child editors, horizontal wheel and touchpad pixel deltas cannot change values")
    for control in controls:
        before = value(control)
        QTest.keyClick(control, Qt.Key_Down if isinstance(control, QComboBox) else Qt.Key_Up)
        assert value(control) != before
    controls[0].lineEdit().selectAll()
    QTest.keyClicks(controls[0].lineEdit(), "57")
    QTest.keyClick(controls[0], Qt.Key_Return)
    assert controls[0].value() == 57
    passed("Keyboard arrows and direct numeric typing remain functional")
    combo = controls[2]
    scroll.ensureWidgetVisible(combo)
    combo.setMaxVisibleItems(8)
    combo.showPopup()
    QTest.qWait(100)
    popup = combo.view()
    popup.verticalScrollBar().setValue(0)
    wheel(popup.viewport())
    assert popup.verticalScrollBar().value() > 0
    combo.hidePopup()
    passed("An explicitly opened dropdown remains scrollable")
    preview = FigurePreview()
    preview.resize(600, 420)
    pixmap = QPixmap(400, 300)
    pixmap.fill(Qt.white)
    preview.setPixmap(pixmap)
    preview.show()
    QTest.qWait(100)
    old_zoom = preview.view.transform().m11()
    wheel(preview.view.viewport(), QPoint(0, 120))
    assert preview.view.transform().m11() > old_zoom
    table = QTableWidget(100, 3)
    table.show()
    QTest.qWait(100)
    wheel(table.viewport())
    assert table.verticalScrollBar().value() > 0
    passed("Figure wheel zoom and ordinary table scrolling are unchanged")
    assert not errors, errors
    dialog.close()
    preview.close()
    table.close()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


if __name__ == "__main__":
    main()
