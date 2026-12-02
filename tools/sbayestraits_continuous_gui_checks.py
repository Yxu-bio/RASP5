"""Shown Windows Qt checks called by run_sbayestraits_continuous_checks."""
import json
import time
from unittest.mock import patch


def run_gui(boot, work, inputs, report, passed):
    from PyQt5.QtCore import QTimer, Qt
    from PyQt5.QtTest import QTest, QSignalSpy
    from PyQt5.QtWidgets import QDialogButtonBox, QMessageBox
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    windows, dialogs, captures = [window], [], []
    project = window.project_service.create(work / '\u8fde\u7eed\u6027\u72b6 tree set project', name='Continuous S-BayesTraits Check')
    window._set_current_project(project, restore=False)
    window.resize(1280, 850)
    window.show()
    def capture(widget, name):
        QTest.qWait(50)
        path = work / (name + '.png')
        assert widget.grab().save(str(path))
        captures.append(str(path))
    def click(button):
        assert button.isEnabled() and button.isVisible(), button.text()
        QTest.mouseClick(button, Qt.LeftButton)
        QTest.qWait(30)
    def drive(count=10, long=False, mode='CONTINUOUS_RANDOM_WALK'):
        failures = []
        def operate():
            d = next(w for w in app.topLevelWidgets() if isinstance(w, ProjectAnalysisDialog) and w.isVisible())
            dialogs.append(d)
            try:
                if not project.objects:
                    for button, name in ((d.import_tree_button, 'Primates.tree'), (d.import_matrix_button, 'characters.csv'),
                                         (d.import_tree_set_button, '100Trees.trees')):
                        with patch('gui.dialogs.project_analysis_inputs_dialog.get_open_file_name', return_value=(str(inputs / name), '')):
                            click(button)
                        assert not d.error_label.text(), d.error_label.text()
                else:
                    for combo, kind in ((d.tree_combo, 'tree'), (d.matrix_combo, 'trait_dataset'), (d.tree_set_combo, 'tree_set')):
                        item = project.objects_of_type(kind)[0]
                        combo.setCurrentIndex(combo.findData(item.object_id))
                d.column_combo.setCurrentIndex(d.column_combo.findData('Brain size species mean'))
                d.pre_burnin.setValue(0)
                d.post_burnin.setValue(0)
                d.sample_enabled.setChecked(count != 100)
                d.sample_size.setValue(count)
                click(d.buttons.button(QDialogButtonBox.Ok))
                assert d.pages.currentIndex() == 1, d.error_label.text()
                editor = d.parameter_editor
                editor.model_combo.setCurrentIndex(editor.model_combo.findData(mode))
                editor.output_mode_combo.setCurrentIndex(editor.output_mode_combo.findData('INTERNAL_NODES'))
                assert editor.analysis_combo.currentData() == 'MCMC' and not editor.analysis_combo.isEnabled()
                assert editor.threads_spin.isVisible()
                editor.iterations_spin.setValue(500000000 if long else (5000 if count == 100 else 50000))
                editor.burnin_spin.setValue(1000 if count == 100 else 10000)
                editor.sample_spin.setValue(100 if count == 100 else 200)
                editor.seed_spin.setValue(20261007)
                editor.threads_spin.setValue(4)
                editor.stones_combo.setEditText('')
                before = editor._collect_config().to_preset_dict()
                click(d.back_button)
                click(d.buttons.button(QDialogButtonBox.Ok))
                assert d.parameter_editor._collect_config().to_preset_dict() == before
                for width, height in ((900, 650), (1180, 800)):
                    d.resize(width, height)
                    capture(d, 'parameters_%s_%s' % (len(project.runs), width))
                click(d.buttons.button(QDialogButtonBox.Ok))
            except BaseException as exc:
                failures.append(exc)
                d.reject()
        QTimer.singleShot(100, operate)
        with patch.object(QMessageBox, 'warning', return_value=QMessageBox.Yes):
            window.run_sbayestraits_action.trigger()
        if failures:
            raise failures[0]
        assert window.bayestraits_worker is not None
    def wait(timeout=240):
        deadline = time.monotonic() + timeout
        while window.bayestraits_worker is not None and time.monotonic() < deadline:
            QTest.qWait(30)
        if window.bayestraits_worker is not None:
            window._request_analysis_cancel(window.bayestraits_worker)
            while window.bayestraits_worker is not None and time.monotonic() < deadline + 15:
                QTest.qWait(30)
            raise AssertionError('Native GUI job timeout')
    def open_run(run):
        explorer = window.project_explorer
        explorer.select_run(run.run_id)
        explorer.tree.expandAll()
        item = explorer.tree.currentItem()
        explorer.tree.scrollToItem(item)
        QTest.qWait(100)
        rect = explorer.tree.visualItemRect(item)
        spy = QSignalSpy(explorer.tree.itemDoubleClicked)
        QTest.mouseClick(explorer.tree.viewport(), Qt.LeftButton, pos=rect.center())
        QTest.qWait(30)
        QTest.mouseDClick(explorer.tree.viewport(), Qt.LeftButton, pos=rect.center())
        QTest.qWait(150)
        assert len(spy)
        assert window.current_result_window is not None and window.current_result_window.isVisible()
    try:
        for count, mode in ((10, 'CONTINUOUS_RANDOM_WALK'), (100, 'CONTINUOUS_RANDOM_WALK'), (3, 'CONTINUOUS_DIRECTIONAL')):
            start = time.monotonic()
            with patch.object(QMessageBox, 'critical') as errors:
                drive(count=count, mode=mode)
                capture(window, 'running_%s_%s' % (count, mode))
                ticks = []
                timer = QTimer()
                timer.timeout.connect(lambda: ticks.append(time.monotonic()))
                timer.start(20)
                wait()
                timer.stop()
                run = project.runs[-1]
                assert run.status == 'completed' and not errors.called, (run.error_message, errors.call_args_list)
                obj = project.object_by_id(run.output_object_ids[0])
                result = window._load_project_trait_result(obj)
                assert result.input_tree_count == result.effective_tree_count == count
                assert result.config.continuous_asr and result.config.use_tree_collection and ticks
                assert len(result.node_results) == 41
                root_key = '|'.join(sorted(result.reference_tree.get_leaf_names()))
                assert root_key in result.node_results
                open_run(run)
                view = window.current_result_window
                table = view.node_info_panel.list_table
                cell = table.item(table.rowCount() - 1, 0)
                table.scrollToItem(cell)
                QTest.qWait(50)
                QTest.mouseClick(table.viewport(), Qt.LeftButton, pos=table.visualItemRect(cell).center())
                capture(view, 'result_%s_%s' % (count, mode))
                out = work / ('export_nodes_%s_%s.csv' % (count, mode))
                with patch('gui.dialogs.result_view_window.get_save_file_name', return_value=(str(out), '')):
                    with patch.object(QMessageBox, 'information'):
                        view._export_csv()
                assert out.is_file() and out.stat().st_size > 200
                report['native_runs'].append({'name': 'GUI_' + mode, 'trees': count, 'nodes': 41,
                    'seconds': time.monotonic() - start, 'responsive_ticks': len(ticks), 'run_id': run.run_id})
                if count == 10:
                    saved_id, saved_obj = run.run_id, obj.object_id
            passed('Shown GUI: original 42-tip / %s trees / %s full-node native results, responsive UI, root and CSV export' % (count, mode))
        with patch.object(QMessageBox, 'critical') as errors:
            drive(count=100, long=True)
            deadline = time.monotonic() + 10
            directory = window.project_service.resolve_relative_path(project, project.runs[-1].run_directory)
            while not list(directory.glob('per_tree/*/trait.dat.Log.txt')) and time.monotonic() < deadline:
                QTest.qWait(30)
            assert window.bayestraits_worker is not None
            click(window.progress_panel.cancel_button)
            wait(20)
            assert project.runs[-1].status == 'cancelled' and not project.runs[-1].output_object_ids
            assert not errors.called
            capture(window, 'cancelled')
            assert json.loads((directory / 'bayestraits_manifest.json').read_text())['runtime']['status'] == 'cancelled'
        passed('Cancel Task stops parallel native jobs, preserves inputs/logs and registers no partial result')
        project_path = project.root_path
        window.project_service.save(project)
        window._dispose_result_window()
        window.close()
        QTest.qWait(50)
        window = MainWindow()
        windows.append(window)
        window.show()
        with patch.object(QMessageBox, 'critical') as errors:
            window._open_rasp_project_path(project_path)
            project = window.current_project
            open_run(project.run_by_id(saved_id))
            assert not errors.called, errors.call_args_list
            loaded = window._load_project_trait_result(project.object_by_id(saved_obj))
            assert loaded.config.continuous_asr and loaded.config.use_tree_collection and loaded.input_tree_count == 10
            capture(window.current_result_window, 'reopened_saved_tree')
        passed('Fresh MainWindow reopens saved tree-set full-node posterior and coverage without recomputation')
        errors, count_before = [], len(project.runs)
        def reuse_saved():
            d = next(w for w in app.topLevelWidgets() if isinstance(w, ProjectAnalysisDialog) and w.isVisible())
            dialogs.append(d)
            try:
                click(d.buttons.button(QDialogButtonBox.Ok))
                assert d.pages.currentIndex() == 1, d.error_label.text()
                editor = d.parameter_editor
                restored = editor._collect_config()
                for field in ('continuous_asr', 'use_tree_collection', 'model', 'continuous_transform',
                              'threads', 'iterations', 'burnin', 'sample_frequency', 'random_seed'):
                    assert getattr(restored, field) == getattr(loaded.config, field), field
                assert editor.output_mode_combo.currentData() == 'INTERNAL_NODES'
                assert d.sample_enabled.isChecked() and d.sample_size.value() == 10
                capture(d, 'reused_saved_parameters')
                click(d.buttons.button(QDialogButtonBox.Cancel))
            except BaseException as exc:
                errors.append(exc)
                d.reject()
        QTimer.singleShot(100, reuse_saved)
        window.new_project_analysis(source_run_id=saved_id)
        if errors:
            raise errors[0]
        assert len(project.runs) == count_before and window.bayestraits_worker is None
        passed('Reusing saved continuous analysis restores output, MCMC, sampling and parallel settings; cancelling creates no run')
        report['screenshots'] = captures
    finally:
        if window.bayestraits_worker is not None:
            window._request_analysis_cancel(window.bayestraits_worker)
            wait(20)
        for dialog in dialogs:
            dialog.close()
            dialog.deleteLater()
        for owner in windows:
            owner._dispose_result_window()
            owner.close()
            owner.deleteLater()
        QTest.qWait(100)
