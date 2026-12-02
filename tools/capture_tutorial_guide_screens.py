"""Capture real saved-project controls for the illustrated guide, without new fits."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workdir', type=Path, required=True)
    cli.add_argument('--tree-only', action='store_true')
    args = cli.parse_args()
    work = args.workdir.resolve()
    if work.drive.upper() != 'D:' or work.exists():
        cli.error('Use a fresh D: directory')
    (work / 'runtime').mkdir(parents=True)
    (work / 'figures').mkdir()
    for key in ('RASP5_DATA_HOME', 'TEMP', 'TMP'):
        os.environ[key] = str(work / 'runtime')
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.environ['QT_FONT_DPI'] = '96'
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from PyQt5.QtCore import QCoreApplication, QEvent
    from PyQt5.QtGui import QFont, QFontDatabase
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox, QTabWidget, QTableWidget
    for name in ('segoeui.ttf', 'segoeuib.ttf', 'arial.ttf', 'msyh.ttc', 'msyhbd.ttc', 'msyhl.ttc'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/' + name)
    app.setFont(QFont('Segoe UI', 10))
    app.setQuitOnLastWindowClosed(False)
    errors, captures = [], []
    def fail(*parts):
        errors.append(str(parts[1:]))
        return QMessageBox.Ok
    QMessageBox.critical = QMessageBox.warning = fail
    sys.excepthook = lambda kind, value, trace: errors.append(str(value))
    from gui.main_window import MainWindow
    from gui.dialogs.biogeo_rs_config_dialog import BiogeoRSConfigDialog
    from gui.dialogs.bayarea_tracer_dialog import BayAreaTracerDialog
    host = MainWindow()
    host.resize(1360, 900)
    host.show()
    evidence = Path('D:/RASP5-Tutorial-Verification-20261109')
    def open_project(case):
        host._dispose_result_window()
        target = work / case
        shutil.copytree(str(evidence / case / 'project'), str(target))
        project = host.project_service.open(target)
        host._set_current_project(project, restore=False)
        return project
    def shot(widget, name, source):
        widget.show()
        QTest.qWait(450)
        assert not errors, errors
        path = work / 'figures' / (name + '.png')
        assert widget.grab().save(str(path))
        captures.append(dict(file=path.name, source=source, width=widget.width(), height=widget.height()))
    try:
        project = open_project('geography03')
        def capture_tree():
            single = next(r for r in project.runs if r.method == 'biogeo-rs')
            host._activate_project_object(single.output_object_ids[0])
            view = host.current_result_window
            view.resize(1360, 900)
            view.show_tree_settings(view.appearance_style_page)
            shot(view, 'guide-tree-appearance', 'Tree > Style, saved Psychotria DEC result')
        if args.tree_only:
            capture_tree()
            return
        matrix = next(i for i in project.objects if i.object_type == 'range_matrix')
        host._activate_project_object(matrix.object_id)
        host.workspace.show_object(matrix.object_id)
        shot(host, 'guide-range-matrix', 'Saved Psychotria range input')
        run = next(r for r in project.runs if r.method == 'biogeo-rs Model Test')
        host.project_explorer.select_run(run.run_id)
        host.workspace.show_run(run.run_id)
        host.workspace.run_tabs.setCurrentIndex(1)
        shot(host, 'guide-run-settings', 'Saved Rust model comparison, Inputs and Parameters')
        host.workspace.run_tabs.setCurrentIndex(0)
        deadline = time.monotonic() + 60
        while host.workspace.result_text.loading:
            assert time.monotonic() < deadline
            QTest.qWait(50)
        shot(host, 'guide-project-results', 'Saved Rust six-model result workspace')
        for method, label in [('biogeo-rs Model Test', 'guide-rust-comparison'),
                              ('BioGeoBEARS Model Test', 'guide-r-comparison')]:
            comparison_run = next(r for r in project.runs if r.method == method)
            item = next(project.object_by_id(i) for i in comparison_run.output_object_ids
                        if project.object_by_id(i).object_type == 'model_comparison')
            host._open_project_model_comparison(item)
            dialog = host._model_comparison_dialog
            tabs = dialog.findChild(QTabWidget)
            tabs.setCurrentIndex(next(i for i in range(tabs.count()) if tabs.tabText(i) == 'Model Comparison'))
            dialog.resize(1450, 680)
            QTest.qWait(250)
            table = tabs.currentWidget().findChild(QTableWidget)
            required = sum(table.columnWidth(i) for i in range(table.columnCount()))
            if required > table.viewport().width():
                dialog.resize(dialog.width() + required - table.viewport().width() + 24, 680)
                QTest.qWait(100)
            headers = [table.horizontalHeaderItem(i).text() for i in range(table.columnCount())]
            assert all(name in headers for name in ('Model', 'AIC', 'AICc', 'Model weight'))
            assert table.columnViewportPosition(headers.index('Model weight')) + table.columnWidth(headers.index('Model weight')) <= table.viewport().width()
            assert table.rowCount() == 6
            shot(dialog, label, 'Saved ' + method + '; model names, criterion values and weights visible together')
            dialog.close()
        capture_tree()
        editor = BiogeoRSConfigDialog(host.biogeo_rs_single_service, 4, parent=host,
                                     single_model=True, area_names=list('ABCD'))
        editor.resize(1080, 720)
        tabs = editor.findChild(QTabWidget)
        for name, filename in [('Parameter tables', 'guide-parameter-table'), ('Geography', 'guide-geography')]:
            tabs.setCurrentIndex(next(i for i in range(tabs.count()) if tabs.tabText(i) == name))
            shot(editor, filename, 'Actual default Rust editor; controls only, not a new analysis')
        editor.close()
        project = open_project('bayarea04')
        run = next(r for r in project.runs if r.method.startswith('BayArea-'))
        host._activate_project_object(run.output_object_ids[0])
        result = host.current_result_window.current_result
        stats = result.model_statistics
        trace = BayAreaTracerDialog(stats['bayarea_chain_parameters_paths'], stats['sample_frequency'],
                                    stats['chain_length'], stats['burnin'], host)
        trace.resize(1200, 800)
        shot(trace, 'guide-bayarea-trace', 'Corrected four-chain BayArea tutorial run; not converged')
        trace.close()
        from application.services.spatial_data_service import SpatialDataService
        from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
        spatial_service = SpatialDataService()
        spatial_project = spatial_service.load_project_json(str(evidence / 'spatial01/spatial.json'))
        spatial = SpatialDataManagerDialog(spatial_service, project=spatial_project,
                                           matrix_taxa=spatial_project.encoded_matrix.taxa_names)
        spatial.resize(1400, 1000)
        spatial.show()
        spatial.tabs.setCurrentWidget(spatial.map_widget)
        spatial.map_widget.show_labels_check.setChecked(True)
        QTest.qWait(200)
        spatial.map_widget.view.fit_to_scene()
        assert spatial.map_widget._drawn_area_count == 4
        assert spatial.map_widget._drawn_point_count == 369
        shot(spatial, 'guide-spatial-map', 'Saved Anolis 369 occurrences and four regions, Map Preview')
        spatial.close()
        state_source = Path('D:/RASP5-Weave-Evidence/weave-closeout-20261109/checks01/coexistence-config.png')
        shutil.copyfile(str(state_source), str(work / 'figures/guide-coexistence.png'))
        captures.append(dict(file='guide-coexistence.png', source='2026-11-09 closeout check, existing descriptive interface'))
        report = dict(status='passed', captures=captures, errors=errors)
        (work / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    except Exception:
        failure = traceback.format_exc()
        (work / 'report.json').write_text(json.dumps(dict(status='failed', failure=failure, errors=errors)), encoding='utf-8')
        print(failure, file=sys.__stderr__, flush=True)
        raise
    finally:
        for widget in app.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()


if __name__ == '__main__':
    main()
