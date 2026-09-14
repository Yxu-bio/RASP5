"""Render native Qt chrome without taking desktop focus; all artifacts go to --workdir."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = args.workdir.resolve()
    for name in ("runtime", "screenshots", "exports"):
        (work / name).mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QObject, QEvent, QPoint, QSettings, QSize, Qt, QTimer
    from PyQt5.QtGui import QColor, QIcon, QImage, QPalette
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QDialogButtonBox, QLabel, QWidget
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    class HiddenWindows(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = HiddenWindows(app)
    app.installEventFilter(hidden)
    from gui import file_dialog_paths
    file_dialog_paths._settings = lambda: QSettings(str(work / "runtime/settings.ini"), QSettings.IniFormat)
    from gui.main_window import MainWindow
    from gui.dialogs.new_project_dialog import NewProjectDialog
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.dialogs.dec_config_dialog import DECConfigDialog
    from gui.dialogs.sdiva_config_dialog import SDivaConfigDialog
    from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog
    from gui.dialogs.bayarea_config_dialog import BayAreaConfigDialog
    from gui.dialogs.bbm_config_dialog import BBMConfigDialog
    from gui.icons import icon, object_icon, status_icon
    from gui._lucide_data import SVG
    from gui.presentation import apply_interface_style
    report = {"scale": args.scale, "checks": [], "screenshots": []}

    def passed(message):
        report["checks"].append(message)
        print("PASS: " + message, flush=True)

    def shot(widget, name):
        QTest.qWait(120)
        path = work / "screenshots" / (name + ".png")
        assert widget.grab().save(str(path))
        report["screenshots"].append(str(path))

    def inside(control, window):
        assert control.isVisible()
        rect = control.rect()
        assert window.rect().contains(control.mapTo(window, rect.topLeft()))
        assert window.rect().contains(control.mapTo(window, rect.bottomRight())), control.objectName()

    for name in SVG:
        symbol = icon(name)
        assert not symbol.isNull()
        for size in (16, 20, 32, 48):
            for mode in (QIcon.Normal, QIcon.Disabled, QIcon.Selected):
                image = symbol.pixmap(QSize(size, size), mode).toImage()
                assert any(image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height()))
        assert symbol.pixmap(24, 24, QIcon.Normal).toImage() != symbol.pixmap(24, 24, QIcon.Disabled).toImage()
    for role in ("tree", "tree_set", "range_matrix", "trait_dataset", "occurrence", "area_definition",
                 "spatial_assignment", "reconstruction_result", "trait_result", "bsm_event_set",
                 "model_comparison", "tree_figure", "bsm_network_layout"):
        assert not object_icon(role).isNull()
    for status in ("running", "completed", "failed", "cancelled", "interrupted", "pending"):
        assert not status_icon(status).isNull()
    passed("All bundled icon types, normal/disabled/selected states and 16-48 pixel rendering")

    host = MainWindow()
    host.resize(1180, 780)
    host.show()
    shot(host, "main_initial")
    text_image = host.workspace.title.grab().toImage()
    dark_pixels = sum(QColor(text_image.pixel(x, y)).lightness() < 90
                      for x in range(text_image.width()) for y in range(text_image.height()))
    assert dark_pixels > 10, "Font rendering is blank; these captures cannot be used as visual evidence"
    assert not host.project_explorer.new_analysis_button.isEnabled()
    d = NewProjectDialog(host.project_service, str(work), host)
    d.show()
    shot(d, "new_project")
    inside(d.create_button, d)
    assert d.create_button.isDefault() and d.create_button.property("primary")
    d.reject()
    passed("Empty state and New Project: text actually rendered, disabled state and default action retained")

    shutil.copytree(str(args.project), str(work / "project"))
    project = host.project_service.open(work / "project")
    host._set_current_project(project, restore=False)
    matrix = next(obj for obj in project.objects if obj.object_type == "range_matrix")
    host.project_explorer.select_object(matrix.object_id)
    QTest.qWait(120)
    table = host.workspace.stack.currentWidget()
    column = table.selected_trait_column()
    for width, height in ((1180, 780), (1000, 680)):
        host.resize(width, height)
        shot(host, "matrix_%s" % width)
        assert table.selected_trait_column() == column
        for button in host.project_explorer.context_actions.findChildren(QWidget):
            if button.isVisible() and button.isEnabled():
                inside(button, host)
    for item in host.project_explorer._walk_items():
        assert not item.icon(0).isNull(), item.text(0)
    passed("Project type icons, matrix selection, context commands and window resize")

    run = next(run for run in project.runs if run.method == "DEC" and run.status == "completed")
    host.project_explorer.select_run(run.run_id)
    host.resize(1180, 780)
    shot(host, "analysis_results")
    for value, name in ((None, "running"), (50, "progress"), (100, "completed"), (-1, "failed")):
        panel = host.progress_panel
        if value is None:
            panel.set_busy_indeterminate("Running DEC")
            panel.set_cancel_handler(lambda: None)
        elif value == 100:
            panel.set_done("DEC completed")
        elif value == -1:
            panel.set_error("Analysis failed: test status, no engine error")
        else:
            panel.set_progress(value, "Processing " + "long input name " * 30)
        shot(host, "task_" + name)
        assert panel.label.fontMetrics().horizontalAdvance(panel.label.display_text()) <= panel.label.contentsRect().width() - 24
    passed("Task icons, numeric and indeterminate progress, completion, failure and long-message elision")

    tree = next(obj for obj in project.objects if obj.object_type == "tree")
    d = ProjectAnalysisDialog(host, method="DEC", defaults={"tree": tree.object_id, "range_matrix": matrix.object_id})
    d.show()
    shot(d, "analysis_inputs")
    QTest.mouseClick(d.buttons.button(QDialogButtonBox.Ok), Qt.LeftButton)
    assert d.pages.currentIndex() == 1, d.error_label.text()
    d.resize(900, 650)
    shot(d, "analysis_parameters_small")
    inside(d.buttons.button(QDialogButtonBox.Ok), d)
    inside(d.back_button, d)
    config = deepcopy(d.dec_editor.validated_config().to_preset_dict())
    QTest.mouseClick(d.back_button, Qt.LeftButton)
    QTest.mouseClick(d.buttons.button(QDialogButtonBox.Ok), Qt.LeftButton)
    assert d.dec_editor.validated_config().to_preset_dict() == config
    d.reject()
    for cls in (DECConfigDialog, SDivaConfigDialog, SBGBConfigDialog, BayAreaConfigDialog):
        d = cls(["A", "B", "C", "D"])
        d.show()
        shot(d, cls.__name__)
        if isinstance(d, BayAreaConfigDialog):
            original = deepcopy(d._collect_config())
            d.resize(680, 440)
            QTest.qWait(80)
            for button in (d.save_setting_button, d.load_setting_button, d.reset_button, d.ok_button, d.cancel_button):
                inside(button, d)
                assert button.width() >= button.sizeHint().width(), button.text()
            assert d._collect_config() == original
            shot(d, "BayArea_small")
        d.reject()
    d = BBMConfigDialog(["A", "B", "C", "D"], [])
    d.show()
    shot(d, "BBMConfigDialog")
    d.reject()
    passed("Input and parameter icons/default action, backtracking, DEC/DIVA/S-BioGeoBEARS form rendering")

    from application.services.spatial_data_service import SpatialDataService
    from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
    from gui.dialogs.bsm_network_map_editor_dialog import BSMNetworkMapEditorDialog
    from domain.models.biogeobears_event_result import BioGeoBEARSEventResult
    for d in (SpatialDataManagerDialog(SpatialDataService()),
              BSMNetworkMapEditorDialog(BioGeoBEARSEventResult())):
        d.show()
        shot(d, type(d).__name__)
        d.reject()
    passed("BayArea, BBM, spatial manager and empty BSM editor retain usable native controls")

    host.project_explorer.select_run(run.run_id)
    host.project_explorer.open_button.click()
    result = host.current_result_window
    assert result is not None
    result.resize(1260, 800)
    shot(result, "result_tree")
    palette = deepcopy(result._display_state_colors())
    before, after = work / "exports/neutral.png", work / "exports/styled.png"
    app.setStyleSheet("")
    app.setPalette(app.style().standardPalette())
    result.renderer.export_tree_png(str(before))
    apply_interface_style(app)
    result.renderer.export_tree_png(str(after))
    assert QImage(str(before)) == QImage(str(after)), "UI theme changed exported tree pixels"
    assert result._display_state_colors() == palette
    result.resize(1000, 680)
    shot(result, "result_tree_small")
    result.close()
    host.close()
    passed("Result toolbar and small window; UI theme does not change tree export pixels or scientific palette")
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    QTimer.singleShot(0, app.quit)
    assert app.exec_() == 0


if __name__ == "__main__":
    main()
