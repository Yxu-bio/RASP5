"""Native unified appearance controls and scrollbar contrast/interaction checks."""
import argparse
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    from PyQt5.QtWidgets import QApplication, QStyle, QStyleOptionSlider, QTableWidget, QTableWidgetItem, QToolBar, QToolButton, QWidget
    from PyQt5.QtTest import QTest
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = Hidden(app)
    app.installEventFilter(hidden)
    from ete3 import Tree
    from gui.dialogs.result_view_window import ResultViewWindow
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    from tools.run_large_tree_rendering_checks import build_diva_result
    tree = Tree("((Alpha:1,Beta:1):1,(Gamma:1,Delta:1):1);", format=1)
    result = build_diva_result(tree)
    renderer = DivaResultRenderer()
    renderer.set_tree(tree)
    renderer.set_result(result)
    window = ResultViewWindow()
    window.set_renderer(renderer)
    assert window.range_color_combo.isHidden() and window.node_symbol_combo.isHidden()
    window.set_result(result)
    window.resize(1100, 780)
    window.show()
    QTest.qWait(100)
    toolbar = window.findChildren(QToolBar)[0]
    assert not {"Layout", "Appearance"} & {button.text() for button in toolbar.findChildren(QToolButton)}
    assert window.edit_layout_action not in toolbar.actions()
    assert window.node_info_panel.top_tabs.currentWidget() is window.node_info_panel.appearance_tab
    assert [window.appearance_pages.tabText(i) for i in range(window.appearance_pages.count())] == [
        "Layout", "Style", "Labels", "Scale", "Legend"]
    assert window.tree_shape.isVisible() and window.branch_positioning.isVisible()
    assert window.branch_positioning.currentData() == "phylogram"
    assert not window.branch_positioning.model().item(window.branch_positioning.findData("chronogram")).isEnabled()
    palette = dict(result.state_colors)
    window.tree_shape.setFocus()
    QTest.keyClick(window.tree_shape, Qt.Key_Down)
    assert window.circular_tree_action.isChecked() and renderer.adapter._tree_mode == "c"
    window.branch_positioning.setFocus()
    QTest.keyClick(window.branch_positioning, Qt.Key_Up)
    assert renderer.adapter.branch_mode == "cladogram" and renderer.adapter._tree_mode == "c"
    assert result.state_colors == palette
    QTest.qWait(80)
    assert window.grab().save(str(work / "tree-layout.png"))
    window.appearance_pages.setCurrentWidget(window.appearance_style_page)
    assert window.layout_editor.size_controls.isVisible()
    assert window.grab().save(str(work / "appearance-style.png"))
    window.appearance_pages.setCurrentWidget(window.appearance_labels_page)
    assert window.layout_editor.editing and window.layout_editor.isVisible()
    lengths = window.annotation_checks[window.show_branch_length_action]
    lengths.click()
    assert lengths.isChecked() and window.figure_payload()["controls"]["show_branch_lengths"]
    assert renderer.adapter.branch_mode == "cladogram"
    assert window.grab().save(str(work / "appearance-labels.png"))
    window.appearance_pages.setCurrentWidget(window.appearance_style_page)
    assert not window.layout_editor.editing
    window.appearance_pages.setCurrentWidget(window.appearance_labels_page)
    assert window.layout_editor.editing
    window.node_info_panel.top_tabs.setCurrentWidget(window.node_info_panel.list_tab)
    assert window.layout_editor.node_size.isVisible() and not window.layout_editor.default_size.isVisible()
    assert not window.current_selected_clade_key
    panel = window.node_info_panel
    panel.list_table.selectRow(0)
    key = window.current_selected_clade_key
    assert key and window.layout_editor.node_size.isEnabled()
    global_size = renderer.adapter.tree_layout()["pie_scale"]
    window.layout_editor.node_size.setValue(160)
    state = renderer.adapter.tree_layout()
    assert state["pie_scale"] == global_size and state["node_pie_scales"] == {key: 1.6}
    assert not window.layout_editor.editing and not window.edit_layout_action.isChecked()
    window.resize(950, 680)
    window.show_tree_settings(window.appearance_style_page)
    QTest.qWait(60)
    for control in (window.node_symbol_combo, window.range_color_combo):
        assert control.isVisible()
        corner = control.mapTo(window, control.rect().bottomRight())
        assert window.rect().contains(corner), (control, corner)
    assert window.grab().save(str(work / "appearance-small.png"))
    window.appearance_pages.setCurrentWidget(window.appearance_legend_page)
    assert window.legend_button.isVisible()
    assert window.rect().contains(window.legend_button.mapTo(window, window.legend_button.rect().bottomRight()))
    from tools.run_large_tree_rendering_checks import build_continuous_result
    from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer
    continuous = ResultViewWindow()
    continuous_result = build_continuous_result(tree)
    continuous_renderer = ContinuousTraitResultRenderer()
    continuous_renderer.set_tree(tree)
    continuous_renderer.set_result(continuous_result)
    continuous.set_renderer(continuous_renderer)
    continuous.set_result(continuous_result)
    continuous.show_tree_settings(continuous.appearance_style_page)
    continuous.show()
    QTest.qWait(60)
    assert all(c.isVisible() for c in continuous.continuous_style_controls)
    assert not continuous.result_tools_toolbar.isVisible()
    continuous.close()
    continuous.deleteLater()
    print("PASS: Tree inspector, independent layout dimensions, annotation toggles and node-level sizing", flush=True)

    table = QTableWidget(200, 12)
    table.resize(480, 460)
    for row in range(200):
        for column in range(12):
            table.setItem(row, column, QTableWidgetItem("%s / %s" % (row + 1, column + 1)))
    table.show()
    QTest.qWait(100)
    checks = []

    def slider_rect(bar):
        opt = QStyleOptionSlider()
        bar.initStyleOption(opt)
        return bar.style().subControlRect(QStyle.CC_ScrollBar, opt, QStyle.SC_ScrollBarSlider, bar)

    def pixel(bar, point):
        pixmap = bar.grab()
        dpr = pixmap.devicePixelRatio()
        return pixmap.toImage().pixelColor(round(point.x() * dpr), round(point.y() * dpr))

    def luminance(color):
        channels = [x / 255.0 for x in (color.red(), color.green(), color.blue())]
        linear = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in channels]
        return sum(a * b for a, b in zip(linear, (.2126, .7152, .0722)))

    for orientation, bar in (("vertical", table.verticalScrollBar()), ("horizontal", table.horizontalScrollBar())):
        assert bar.maximum() > 0 and bar.isVisible()
        bar.setValue(0)
        rect = slider_rect(bar)
        assert (rect.height() if orientation == "vertical" else rect.width()) >= 32
        track = QPoint(bar.width() // 2, bar.height() - 8) if orientation == "vertical" else QPoint(bar.width() - 8, bar.height() // 2)
        thumb_color, track_color = pixel(bar, rect.center()), pixel(bar, track)
        contrast = (luminance(track_color) + .05) / (luminance(thumb_color) + .05)
        assert contrast >= 3.0, (orientation, thumb_color.name(), track_color.name(), contrast)
        start = rect.center()
        end = start + (QPoint(0, 100) if orientation == "vertical" else QPoint(100, 0))
        QTest.mousePress(bar, Qt.LeftButton, pos=start)
        app.sendEvent(bar, QMouseEvent(QEvent.MouseMove, QPointF(end), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        QTest.mouseRelease(bar, Qt.LeftButton, pos=end)
        assert bar.value() > 0, (orientation, bar.value())
        bar.setFocus()
        QTest.keyClick(bar, Qt.Key_End)
        assert bar.value() == bar.maximum()
        QTest.keyClick(bar, Qt.Key_Home)
        assert bar.value() == 0
        QTest.mouseClick(bar, Qt.LeftButton, pos=track)
        assert bar.value() > 0
        checks.append({"orientation": orientation, "contrast": contrast, "thumb": thumb_color.name(), "track": track_color.name()})
    assert table.grab().save(str(work / "scrollbars.png"))
    print("PASS: Both scrollbar handles meet 3:1 track contrast; minimum grip, dragging, track paging and Home/End work", flush=True)
    window.close()
    window.deleteLater()
    table.close()
    table.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    (work / "report.json").write_text(json.dumps({"status": "passed", "scale": args.scale, "scrollbars": checks}, indent=2), encoding="utf-8")
    app.quit()


if __name__ == "__main__":
    main()
