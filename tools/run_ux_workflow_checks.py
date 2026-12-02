"""Native UI and persistence checks for task-oriented workflows; isolated D: artifacts."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sys
import traceback
import time
from unittest.mock import patch


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workdir', type=Path, required=True)
    p.add_argument('--project', type=Path, required=True)
    p.add_argument('--regional-result', type=Path, required=True)
    p.add_argument('--scale', default='1')
    p.add_argument('--study-fixtures', type=Path)
    args = p.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    runtime = work / 'runtime'
    runtime.mkdir()
    os.environ['TEMP'] = os.environ['TMP'] = os.environ['RASP5_DATA_HOME'] = str(runtime)
    os.environ['QT_QPA_PLATFORM'] = 'windows'
    os.environ['QT_SCALE_FACTOR'] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QObject, QEvent, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtGui import QCloseEvent
    from PyQt5.QtWidgets import QApplication, QWidget, QMessageBox, QInputDialog
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    app.installEventFilter(hidden)
    failures = []
    def exception(kind, exc, tb):
        failures.append(str(exc))
        traceback.print_exception(kind, exc, tb)
        (work/'failure.log').write_text(''.join(traceback.format_exception(kind, exc, tb)), encoding='utf-8')
    sys.excepthook = exception
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.regional_assembly import RegionalAssemblyResultDialog
    from domain.models.regional_analysis_definition import assembly_definition, metric_definition
    from application.services.regional_assembly_service import read_json, digest
    host = MainWindow()
    host.resize(1200, 850)
    host.show()
    checks = []
    def passed(text):
        assert not failures, failures
        print('PASS ' + text, flush=True)
        checks.append(text)
        (work/'report.json').write_text(json.dumps(dict(checks=checks, scale=args.scale), indent=2), encoding='utf-8')
    def shot(widget, name):
        QTest.qWait(100)
        assert widget.grab().save(str(work/(name+'.png')))
    def rejected(callback):
        try:
            callback()
        except (ValueError, OSError):
            return
        raise AssertionError('Invalid input accepted')
    shutil.copytree(str(args.project), str(work/'project'))
    project = host.project_service.open(work/'project')
    host._set_current_project(project, restore=False)
    tree = next(o for o in project.objects if o.object_type == 'tree')
    matrix = next(o for o in project.objects if o.object_type == 'range_matrix')
    dialog = ProjectAnalysisDialog(host, method='DEC', defaults={'tree': tree.object_id, 'range_matrix': matrix.object_id})
    dialog.show()
    QTest.qWait(450)
    assert dialog.matching_report and dialog.matching_report['only_in_tree_count'] == 0
    assert not dialog.matching_text.isVisible()
    dialog.match_details_button.click()
    assert dialog.matching_text.isVisible()
    dialog.match_details_button.click()
    shot(dialog, 'analysis-inputs')
    for _, methods in dialog.method_combo.groups:
        for method in methods:
            dialog.method_combo.setCurrentText(method)
            assert dialog.method_combo.engine_combo.currentData() == method
            assert dialog.method_combo.scope_combo.currentData() == dialog.category_combo.currentIndex()
    dialog.method_combo.question_combo.setCurrentIndex(1)
    assert dialog.method_combo.currentText() in ('BioGeoBEARS Model Test', 'biogeo-rs Model Test')
    dialog.method_combo.engine_combo.setCurrentIndex(1)
    assert dialog.method_combo.currentText() == 'biogeo-rs Model Test'
    dialog.method_combo.setCurrentText('DEC')
    dialog.accept()
    assert dialog.pages.currentIndex() == 1, dialog.error_label.text()
    before = deepcopy(dialog.dec_editor._collect_config())
    for i in range(dialog.dec_editor.tabs.count()):
        dialog.dec_editor.tabs.setCurrentIndex(i)
    assert before == dialog.dec_editor._collect_config()
    dialog.dec_editor.tabs.setCurrentIndex(0)
    shot(dialog, 'basic-settings')
    dialog.reject()
    passed('All registered methods round-trip through question / trees / engine; automatic matching; parameter navigation preserves scientific settings')

    run = next(r for r in project.runs if r.method == 'DEC' and r.status == 'completed')
    with patch.object(QInputDialog, 'getText', return_value=('Psychotria focal analysis', True)):
        host.workspace._rename_run(run.run_id)
    assert host.project_service.open(project.root_path).run_by_id(run.run_id).display_name == 'Psychotria focal analysis'
    with patch.object(host.project_service, 'save', side_effect=OSError('write failure')):
        rejected(lambda: host.project_service.rename_analysis(project, run.run_id, 'must not persist'))
    assert run.display_name == 'Psychotria focal analysis'
    host.workspace._run_signature = None
    host.workspace.show_run(run.run_id)
    assert host.workspace.title.text() == run.display_name
    shot(host, 'named-analysis')
    assert not host.workspace.empty_workspace.isVisible()
    passed('Analysis renaming persists, failed saves roll back; result stays visible')

    source = next(project.object_by_id(key) for key in run.output_object_ids if project.object_by_id(key).object_type == 'reconstruction_result')
    assert host._restore_project_reconstruction_result(source)
    host.open_result_window()
    window = host.current_result_window
    QTest.qWait(100)
    assert not window.has_unsaved_figure()
    other_project = host.project_service.create(work/'other-project', name='Other study')
    assert window.node_info_panel.list_table.horizontalHeaderItem(1).text() == 'Top state / support (%)'
    assert '%' in window.node_info_panel.list_table.item(0, 1).text()
    window.branch_mode_actions["cladogram"].trigger()
    assert not window.tree_root_age.isEnabled()
    assert window.has_unsaved_figure()
    with patch.object(QMessageBox, 'question', return_value=QMessageBox.Cancel):
        assert not window.close() and window.isVisible()
        other = next(o for o in project.objects if o.object_type == 'reconstruction_result' and o.object_id != source.object_id)
        assert not host._restore_project_reconstruction_result(other)
        assert window.project_source_object_id == source.object_id
        host._set_current_project(other_project, restore=False)
        assert host.current_project is project
        active = dict(project.active_object_ids)
        host._activate_project_object(tree.object_id)
        assert project.active_object_ids == active
        assert host._clear_project_reconstruction_selection() is False
        assert project.active_object_ids == active
    cached = dict(host._active_project_reconstruction_context())
    cached['project_object_id'] = other.object_id
    cached['result'] = deepcopy(cached['result'])
    with patch.object(host, '_active_project_reconstruction_context', return_value=cached), \
            patch.object(QMessageBox, 'question', return_value=QMessageBox.Cancel) as asked:
        host._update_result_window(activate=False)
        assert not asked.called and window.has_unsaved_figure()
        host.open_result_window()
        assert asked.call_count == 1
        assert window.project_source_object_id == source.object_id and window.has_unsaved_figure()
    with patch.object(host, '_project_reconstruction_running', return_value=True), \
            patch.object(QMessageBox, 'information'), \
            patch.object(QMessageBox, 'question', return_value=QMessageBox.Discard) as asked:
        event = QCloseEvent()
        host.closeEvent(event)
        assert not event.isAccepted() and not asked.called and window.has_unsaved_figure()
    with patch.object(host.project_service, 'save', side_effect=OSError('write failure')), \
            patch.object(QMessageBox, 'critical'), \
            patch.object(QMessageBox, 'question', return_value=QMessageBox.Discard) as asked:
        event = QCloseEvent()
        host.closeEvent(event)
        assert not event.isAccepted() and not asked.called and window.has_unsaved_figure()
    passed('Cached-result replacement honors Cancel; background refresh and blocked/failed host close preserve unsaved edits')
    with patch.object(QMessageBox, 'question', return_value=QMessageBox.Save), patch.object(window, '_save_to_project'):
        assert not window.confirm_figure_close()
    host._update_result_window(activate=True)
    assert window.has_unsaved_figure(), 'Refreshing the same result silently marked the figure saved'
    window._save_to_project()
    assert not window.has_unsaved_figure() and window._figure_saved
    saved = [o for o in project.objects if o.object_type == 'tree_figure'][-1]
    window.branch_mode_actions["phylogram"].trigger()
    with patch.object(QMessageBox, 'question', return_value=QMessageBox.Discard):
        assert window.close()
    host._open_project_tree_figure(saved)
    window = host.current_result_window
    assert window.branch_mode_actions["cladogram"].isChecked()
    assert window.renderer.adapter.display_root_age is None
    assert not window.has_unsaved_figure() and window._figure_saved
    window.resize(1000, 720)
    shot(window, 'tree-tools')
    assert len(window.export_menu.actions()) == 3
    passed('Top-state supports, compact tool menus, dirty state, cancel, failed save, same-result refresh and saved-figure reopen')

    from ete3 import Tree
    from infrastructure.tree.ete_adapter import ETEAdapter
    from types import SimpleNamespace
    adapter = ETEAdapter()
    adapter.set_display_profile('overview')
    captured = []
    with patch('infrastructure.tree.composite_range_pie_face.ProbabilityPieFace', side_effect=lambda values, **kw: captured.append(values) or object()), patch('ete3.faces.add_face_to_node'):
        for value in (51., 99.):
            node = Tree('(A:1,B:1);')
            adapter._layout_internal_node(node, SimpleNamespace(pie_percents=[value, 100-value], pie_labels=['A', 'B'], pie_colors=['#ff0000','#0000ff']))
    assert captured == [[51., 49.], [99., 1.]], captured
    window.node_info_panel.current_method_name = 'DIVA'
    payload = SimpleNamespace(state_summary='A B', state_supports={'A':50,'B':50})
    assert window.node_info_panel._list_state_summary(payload) == 'A B'
    window.node_info_panel.current_method_name = 'DEC'
    passed('Overview preserves distinct 51% and 99% shares; DIVA equal alternatives are not relabeled probabilities')

    result = read_json(args.regional_result)
    fingerprint = digest(args.regional_result)
    definition = assembly_definition(result)
    assert definition['source_mode'] == 'histories'
    for metric in ('residents_end','in_situ_per_lineage_ma','unknown_column'):
        rejected(lambda m=metric: metric_definition(m, 'dated_events'))
    assert metric_definition('emigration', 'histories')['summary'] == 'count'
    regional = RegionalAssemblyResultDialog(result, args.regional_result, host)
    regional.show()
    selector = regional.measure_selector
    selector.question.setCurrentIndex(selector.question.findData('diversity'))
    assert regional.metric.currentData() in ('residents_start','residents_end')
    assert selector.summary.count() == 1
    assert all(row['metric'] in ('residents_start','residents_end') for row in regional.selected)
    selector.question.setCurrentIndex(selector.question.findData('assembly'))
    selector.quantity.setCurrentIndex(selector.quantity.findData('immigration'))
    selector.summary.setCurrentIndex(selector.summary.findData('immigration_per_resident_ma'))
    assert regional.metric.currentData() == 'immigration_per_resident_ma'
    assert regional.view_settings['statistical_definitions'][0]['summary'] == 'rate'
    regional.export_to(work/'immigration.csv', 'csv')
    sidecar = read_json(work/'immigration.csv.view.json')
    assert sidecar['source_sha256'] == fingerprint
    assert 'not fitted d or e' in sidecar['statistical_definitions'][0]['definition']
    regional.resize(1100, 800)
    shot(regional, 'regional-rates')
    assert digest(args.regional_result) == fingerprint
    regional.close()
    passed('Regional quantity / summary separation, data capabilities, exposure definitions, provenance exports and unchanged real 17-clade source')

    controller = host.regional_assembly
    controller.open_workspace()
    workspace = controller.workspace
    for stage in range(4):
        controller.open_workspace(stage)
        assert controller.workspace is workspace and workspace.pages.currentIndex() == stage
        shot(workspace, 'regional-stage-%s' % stage)
    with patch.object(controller, 'run_extended') as start:
        next(button for button in workspace.buttons if button.text().startswith('Configure geographic')).click()
        assert start.call_args[0] == ('geographic_predictors',)
    if args.study_fixtures:
        from domain.models.regional_assembly_config import RegionalAssemblyConfig
        from application.services.regional_study_service import read_study
        errors = []
        def wait_worker():
            deadline = time.monotonic() + 180
            while host.regional_assembly_worker is not None:
                assert time.monotonic() < deadline, 'Regional worker timeout'
                QTest.qWait(20)
            assert not failures, failures
        def close_results():
            for item in list(controller.dialogs):
                item.close()
        with patch.object(QMessageBox, 'critical', side_effect=lambda *a: errors.append(str(a[-1]))):
            controller.run(RegionalAssemblyConfig(mode='dated_events', event_file=str(
                Path(__file__).resolve().parents[1]/'examples/tutorials/RegionalAssembly/dated-events.csv')))
            wait_worker()
            assert not errors, errors
            assembly_run = project.runs[-1]
            assert assembly_run.status == 'completed'
            parent = project.object_by_id(assembly_run.output_object_ids[0])
            assert parent.metadata['regional_analysis']['source_mode'] == 'dated_events'
            close_results()
            for kind, filename in (('node_randomization', 'node-path.json'),
                                   ('geographic_predictors', 'predictor-path.json')):
                fixture = read_study(read_json(args.study_fixtures/filename)['path'])
                config = deepcopy(fixture['config'])
                controller.run_extended(kind, config, source_object_id=parent.object_id)
                wait_worker()
                assert not errors, errors
                study_run = project.runs[-1]
                assert study_run.status == 'completed', study_run.error_message
                assert study_run.input_object_ids == [parent.object_id]
                item = project.object_by_id(study_run.output_object_ids[0])
                output = read_study(host.project_service.resolve_object_path(project, item))
                assert output['config']['related_assembly']['sha256'] == parent.sha256
                close_results()
                fresh = host.project_service.open(project.root_path)
                assert fresh.run_by_id(study_run.run_id).input_object_ids == [parent.object_id]
                with patch('subprocess.Popen', side_effect=AssertionError('Reopening must not compute')):
                    controller.open_saved(item)
                    wait_worker()
                close_results()
            config = deepcopy(read_study(read_json(args.study_fixtures/'node-path.json')['path'])['config'])
            config['replicates'] = 10000
            controller.run_extended('node_randomization', config, source_object_id=parent.object_id)
            host._request_analysis_cancel(host.regional_assembly_worker)
            wait_worker()
            assert project.runs[-1].status == 'cancelled' and not project.runs[-1].output_object_ids
            config['nodes_file'] = str(work/'missing.csv')
            controller.run_extended('node_randomization', config, source_object_id=parent.object_id)
            wait_worker()
            assert project.runs[-1].status == 'failed' and not project.runs[-1].output_object_ids
            assert errors
        passed('Real assembly, node test and R-INLA workers preserve related-analysis provenance; offline reopen, failure and cancellation')
    workspace.close()
    passed('One regional workspace for all four stages; existing workers remain the execution path')
    window.mark_figure_clean()
    window.close()
    host._set_current_project(other_project, restore=False)
    assert workspace.project_label.text() == 'Other study'
    assert workspace.results.count() == 0
    assert all(combo.count() == 1 for combo in workspace.source_combos)
    passed('Cancelled project switch retains the figure; a completed switch clears old regional result choices')
    host.close()
    assert not failures, failures


if __name__ == '__main__':
    main()
