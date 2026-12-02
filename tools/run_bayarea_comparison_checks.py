"""Numerical, real-engine, persistence and visible Qt checks for distance-effect reports."""
import argparse
from copy import deepcopy
from dataclasses import asdict
import csv
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workdir', type=Path, required=True)
    args = cli.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    (work / 'runtime').mkdir()
    os.environ['TEMP'] = os.environ['TMP'] = os.environ['RASP5_DATA_HOME'] = str(work / 'runtime')
    os.environ['QT_QPA_PLATFORM'] = 'windows'
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.bayarea_comparison_service import BayAreaComparisonService
    from application.services.bayarea_analysis_service import BayAreaAnalysisService
    from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
    from application.services.project_service import ProjectService
    from application.services.result_table_service import ResultTableService
    from domain.models.bayarea_config import BayAreaConfig
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from infrastructure.tree.tree_reader import TreeReader
    from ete3 import Tree
    service = BayAreaComparisonService()
    checks = []
    def passed(label):
        checks.append(label)
        print('PASS: ' + label, flush=True)
    def close(a, b, relative=1e-10):
        assert math.isclose(a, b, rel_tol=relative, abs_tol=1e-12), (a, b)

    rng = random.Random(20260914)
    normal = [rng.gauss(0, 1) for _ in range(12000)]
    half = [abs(value) for value in normal]
    cases = {'normal': (normal, False, 1.0), 'half_normal': (half, True, 1.0),
             'tied_quartiles': ([0.0] * 400 + [0.3, 0.5, 1.0, 2.0], True, 0.1)}
    input_csv = work / 'r_input.csv'
    with input_csv.open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['case', 'value', 'positive', 'scale'])
        for name, (values, positive, scale) in cases.items():
            for value in values:
                writer.writerow([name, value, int(positive), scale])
    rscript = shutil.which('Rscript') or shutil.which('Rscript.exe')
    assert rscript, 'R is needed for this validation script, not for RASP5.'
    subprocess.run([rscript, '--vanilla', str(root / 'tools/bayarea_density_reference.R'),
                    str(input_csv), str(work / 'r_reference.csv')], check=True, timeout=60)
    with (work / 'r_reference.csv').open() as handle:
        for row in csv.DictReader(handle):
            values, positive, scale = cases[row['case']]
            h = service.bandwidth(values)
            posterior = math.exp(service.log_density_zero(values, h, positive))
            prior = (2 if positive else 1) / (math.pi * scale)
            close(h, float(row['bandwidth']))
            close(posterior, float(row['posterior0']))
            close(math.log(prior) - math.log(posterior), float(row['log_bf']))
            close(posterior, float(row['fft_posterior0']), 0.002)
    expected = math.sqrt(2 * math.pi) / math.pi
    for values, positive in ((normal, False), (half, True)):
        report = service.estimate([values[:6000], values[6000:]], 1.0, positive)
        close(report['bf_distance_null'], expected, 0.06)
    h = service.bandwidth(half)
    close(math.exp(service.log_density_zero(half, h, True)),
          2 * math.exp(service.log_density_zero(half, h, False)))
    prior_draws = [0.1 * math.tan(math.pi * ((i + 0.5) / 12000 - 0.5)) for i in range(12000)]
    rng.shuffle(prior_draws)
    for values, positive in ((prior_draws, False), ([abs(x) for x in prior_draws], True)):
        close(service.estimate([values[:6000], values[6000:]], 0.1, positive)['bf_distance_null'], 1.0, 0.06)
    passed('R bw.nrd0, direct Gaussian kernels and FFT density agree; analytic normal and boundary factor-of-two checks')

    for bad in ([1.0] * 200, []):
        try:
            service.bandwidth(bad)
        except ValueError:
            pass
        else:
            raise AssertionError('constant/empty samples accepted')
    sparse = service.estimate([[10 + x * 0.01 for x in half]], 0.1, True)
    assert sparse['status'] == 'not_estimable' and sparse['bf_distance_null'] is None
    try:
        service.estimate([normal], 0.1, True)
    except ValueError:
        pass
    else:
        raise AssertionError('negative samples accepted under half-Cauchy prior')
    passed('Constant, empty, conflicting-support and sparse-zero samples do not produce a spurious BF')

    old = root / 'runs/benchmarks/bayarea_convergence/psychotria_distance_norm_4chain_long_20260829_172322/chains'
    paths = []
    for source in sorted(old.glob('*/*.parameters.txt')):
        target = work / 'old_chains' / source.parent.name
        target.mkdir(parents=True)
        for name in (source.name, 'bayarea_manifest.json', 'bayarea_stdout.log',
                     'bayarea.areas.txt', 'bayarea.geo.txt', 'bayarea.tree.txt'):
            shutil.copy2(str(source.parent / name), str(target / name))
        paths.append(str(target / source.name))
    assert len(paths) == 4
    old_result = SimpleNamespace(model_statistics={'bayarea_model_type': 'DISTANCE_NORM',
        'burnin': 500000, 'bayarea_chain_count': 4, 'bayarea_chain_parameters_paths': paths})
    report = service.attach(old_result)
    assert report['status'] != 'unavailable', report
    assert report['sample_count'] == 18004, report['sample_count']
    (work / 'existing_4chain_report.json').write_text(json.dumps(report, indent=2, allow_nan=False))
    changed = deepcopy(old_result)
    changed.model_statistics['burnin'] = 1000000
    assert service.calculate(changed)['sample_count'] < report['sample_count']
    passed('Existing four 5M-cycle chains load using original settings; burn-in changes retained samples')

    def unavailable(mutator):
        value = deepcopy(old_result)
        mutator(value.model_statistics)
        result = service.calculate(value)
        assert result['status'] == 'unavailable' and result.get('bf_distance_null') is None, result
    unavailable(lambda stats: stats.update(bayarea_model_type='INDEPENDENCE'))
    unavailable(lambda stats: stats.update(bayarea_chain_parameters_paths=[paths[0]] * 4))
    unavailable(lambda stats: stats.update(bayarea_chain_parameters_paths=paths[:3]))
    unavailable(lambda stats: stats.update(burnin=9000000))
    manifest = Path(paths[0]).parent / 'bayarea_manifest.json'
    original = manifest.read_bytes()
    for key, value in (('distance_power_prior', 1.0), ('geo_distance_truncate', True),
                       ('other_options', '-useSteppingStone=T')):
        payload = json.loads(original.decode('utf-8'))
        payload['runtime'][key] = value
        manifest.write_text(json.dumps(payload))
        unavailable(lambda stats: None)
    manifest.write_bytes(original)
    raw_path = Path(paths[0])
    raw = raw_path.read_bytes()
    raw_path.write_bytes(raw + b'bad\trow\n')
    unavailable(lambda stats: None)
    raw_path.write_bytes(raw)
    passed('Reject wrong model, missing/duplicate chains, incompatible prior/settings, empty burn-in and malformed samples')

    ps = ProjectService()
    project = ps.create(work / 'project', 'BayArea comparison checks')
    source = work / 'small_inputs'
    source.mkdir()
    for original_name, name in (('Psychotria.tree', 'tree.nwk'), ('distribution.csv', 'matrix.csv'),
                                 ('coordinates.csv', 'coordinates.csv')):
        shutil.copy2(str(root / 'data/benchmarks/psychotria' / original_name), str(source / name))
    matrix = CsvMatrixReader().read(str(source / 'matrix.csv'))
    tree = Tree(TreeReader().read_tree(str(source / 'tree.nwk')), format=1)
    with (source / 'coordinates.csv').open() as handle:
        coordinates = {row[0]: (float(row[1]), float(row[2])) for row in csv.reader(handle)}
    config = BayAreaConfig(area_names=list('ABCD'), coordinates=coordinates,
        chain_length=500000, sample_frequency=100, burnin=50000, seed=20260914,
        independent_chains=2, parallel_chains=2)
    analysis = BayAreaAnalysisService(executable_path=root / 'engines/bayarea/bin/bayarea.exe',
                                     work_root=Path(project.root_path) / 'runs')
    deadline = time.monotonic() + 180
    result = analysis.analyze(tree=tree, matrix=matrix, config=config, run_name='real_psychotria',
                              cancel_callback=lambda: time.monotonic() > deadline)
    r = result.model_statistics[service.KEY]
    assert r['status'] != 'unavailable', r
    assert r['sample_counts'] == [4501, 4501]
    before = {key: asdict(node) for key, node in result.node_results.items()}
    single = deepcopy(config)
    single.geo_distance_power_positive = False
    single.independent_chains = single.parallel_chains = 1
    deadline = time.monotonic() + 180
    single_result = analysis.analyze(tree=tree, matrix=matrix, config=single, run_name='real_signed',
                                     cancel_callback=lambda: time.monotonic() > deadline)
    assert single_result.model_statistics[service.KEY]['status'] != 'unavailable'
    assert single_result.model_statistics[service.KEY]['positive_only'] is False
    assert single_result.model_statistics[service.KEY]['sample_counts'] == [4501]
    reparsed = analysis.reparse_existing_result(reference_tree=tree, result=result, burnin=100000)
    assert reparsed.model_statistics[service.KEY]['sample_counts'] == [4001, 4001]
    assert reparsed.model_statistics[service.KEY]['burnin'] == 100000
    passed('Fresh Psychotria engine runs: positive two-chain and signed single-chain results; reparse recomputes comparison')

    snapshots = BiogeographicResultSnapshotService()
    path = Path(project.root_path) / 'runs' / 'result.json'
    snapshots.write(result, path, project.root_path)
    restored = snapshots.read(path, tree, project.root_path)
    assert restored.model_statistics[service.KEY] == r
    assert {key: asdict(node) for key, node in restored.node_results.items()} == before
    table = ResultTableService().from_result(restored)
    assert any(t['title'] == 'Distance effect' for t in table['tables'])
    moved = work / 'moved_project'
    shutil.copytree(project.root_path, str(moved))
    moved_result = snapshots.read(moved / 'runs/result.json', tree, moved)
    moved_report = service.calculate(moved_result)
    assert moved_report['status'] != 'unavailable', moved_report
    close(moved_report['log_bf_distance_null'], r['log_bf_distance_null'])
    passed('Snapshot, workspace table and moved project retain comparison and identical ancestral probabilities')

    app = boot.build_qt_application()
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    from gui.dialogs.bayarea_comparison_dialog import BayAreaComparisonDialog
    from gui.dialogs.result_view_window import ResultViewWindow
    window = ResultViewWindow()
    window.set_result(restored)
    window.show()
    assert window.bayarea_comparison_action.isVisible()
    errors = []
    def visit_dialog():
        try:
            dialog = QApplication.activeModalWidget()
            assert isinstance(dialog, BayAreaComparisonDialog)
            for index in range(dialog.tabs.count()):
                dialog.tabs.setCurrentIndex(index)
                QTest.qWait(60)
                assert dialog.grab().save(str(work / ('gui_tab_%d.png' % index)))
            dialog.tabs.setCurrentIndex(0)
            dialog.resize(640, 480)
            QTest.qWait(60)
            dialog.grab().save(str(work / 'gui_small.png'))
            dialog.export_report(work / 'gui_report.json')
            dialog.export_report(work / 'gui_report.csv')
            assert json.loads((work / 'gui_report.json').read_text()) == r
            received = []
            dialog.comparison_ready.connect(received.append)
            QTest.mouseClick(dialog.recalculate_button, Qt.LeftButton)
            deadline = time.monotonic() + 60
            ticks = 0
            while dialog._timer.isActive() and time.monotonic() < deadline:
                QTest.qWait(30)
                ticks += 1
            assert received and ticks > 0
            close(dialog.report['log_bf_distance_null'], r['log_bf_distance_null'])
        except Exception as exc:
            errors.append(str(exc))
        finally:
            QApplication.activeModalWidget().close()
    QTimer.singleShot(100, visit_dialog)
    window.bayarea_comparison_action.trigger()
    assert not errors, errors
    assert {key: asdict(node) for key, node in restored.node_results.items()} == before
    other = deepcopy(restored)
    other.model_name = 'BioGeoBEARS-DEC'
    window.set_result(other)
    assert not window.bayarea_comparison_action.isVisible()
    window.close()
    passed('Actual Qt toolbar opens comparison; all tabs render, small window works, exports and background recalculation succeed')

    tree_item = ps.import_data_object(project, source / 'tree.nwk', 'tree')
    matrix_item = ps.import_data_object(project, source / 'matrix.csv', 'range_matrix')
    requested = config.to_preset_dict()
    requested['input_profile'] = {'preferred_column': 'State'}
    run = ps.begin_analysis_run(project, 'BayArea', [tree_item.object_id, matrix_item.object_id],
                                requested_config=requested)
    legacy = deepcopy(restored)
    legacy.model_statistics.pop(service.KEY)
    legacy_path = Path(project.root_path) / run.run_directory / 'legacy.json'
    snapshots.write(legacy, legacy_path, project.root_path)
    item = ps.register_result_object(project, run.run_id, object_type='reconstruction_result',
        name='Existing BayArea result', result_path=legacy_path,
        metadata={'method': 'BayArea', 'area_names': list('ABCD')})
    ps.complete_analysis_run(project, run.run_id)
    original_payload = json.loads(legacy_path.read_text())
    main_window = boot.build_main_window()
    main_window._set_current_project(project, restore=False)
    main_window.show()
    main_window.project_explorer.select_run(run.run_id)
    with patch('gui.main_window.QMessageBox.critical') as error_dialog:
        main_window._activate_project_object(item.object_id)
        assert not error_dialog.called, error_dialog.call_args
    result_window = main_window.current_result_window
    assert result_window and result_window.project_source_object_id == item.object_id
    assert service.KEY not in result_window.current_result.model_statistics

    def upgrade_dialog():
        dialog = QApplication.activeModalWidget()
        try:
            assert isinstance(dialog, BayAreaComparisonDialog)
            assert 'No comparison saved' in dialog.status.text()
            assert not dialog.export_button.isEnabled()
            QTest.mouseClick(dialog.recalculate_button, Qt.LeftButton)
            deadline = time.monotonic() + 60
            while dialog._timer.isActive() and time.monotonic() < deadline:
                QTest.qWait(30)
            assert not dialog._timer.isActive()
            assert dialog.report['status'] != 'unavailable', dialog.report
            dialog.showMaximized()
            QTest.qWait(60)
            dialog.grab().save(str(work / 'gui_maximized.png'))
            with patch('gui.dialogs.bayarea_comparison_dialog.get_save_file_name', return_value=('', '')):
                dialog._export()
            with patch('gui.dialogs.bayarea_comparison_dialog.get_save_file_name', return_value=(str(work), '')), \
                    patch('gui.dialogs.bayarea_comparison_dialog.QMessageBox.warning') as warning:
                dialog._export()
                assert warning.call_count == 1 and warning.call_args[0][1] == 'Export Failed'
        except Exception as exc:
            errors.append(repr(exc))
        finally:
            dialog.close()
    QTimer.singleShot(100, upgrade_dialog)
    result_window.bayarea_comparison_action.trigger()
    assert not errors, errors
    saved_result = snapshots.read(ps.verify_object_path(project, item), tree, project.root_path)
    close(saved_result.model_statistics[service.KEY]['log_bf_distance_null'], r['log_bf_distance_null'])
    updated_payload = json.loads(legacy_path.read_text())
    updated_payload['model_statistics'].pop(service.KEY)
    assert updated_payload == original_payload, 'Saving comparison changed scientific result payload'
    deadline = time.monotonic() + 10
    while main_window.workspace.result_text.loading and time.monotonic() < deadline:
        QTest.qWait(30)
    assert service.KEY in main_window.workspace.result_text.statistics, main_window.workspace.result_text.statistics
    main_window.grab().save(str(work / 'gui_project_saved.png'))

    saved_bytes, saved_hash = legacy_path.read_bytes(), item.sha256
    missing_sources = deepcopy(saved_result)
    missing_sources.model_statistics['bayarea_chain_parameters_paths'][0] = str(work / 'missing_chain/parameters.txt')
    failure_dialog = BayAreaComparisonDialog(missing_sources)
    saves = []
    failure_dialog.comparison_ready.connect(saves.append)
    failure_dialog.comparison_ready.connect(lambda updated: main_window._save_bayarea_comparison(
        updated, item.object_id, str(project.root_path)))
    failure_dialog.show()
    QTest.mouseClick(failure_dialog.recalculate_button, Qt.LeftButton)
    deadline = time.monotonic() + 30
    while failure_dialog._timer.isActive() and time.monotonic() < deadline:
        QTest.qWait(30)
    assert not failure_dialog._timer.isActive()
    assert failure_dialog.status.text().startswith('Recalculation failed')
    assert 'missing_chain' in failure_dialog.warnings.toPlainText()
    assert not saves and legacy_path.read_bytes() == saved_bytes
    assert failure_dialog.report == saved_result.model_statistics[service.KEY]
    assert missing_sources.model_statistics[service.KEY] == saved_result.model_statistics[service.KEY]
    failure_dialog.export_report(work / 'preserved_report.json')
    assert json.loads((work / 'preserved_report.json').read_text()) == saved_result.model_statistics[service.KEY]
    failure_dialog.grab().save(str(work / 'gui_recalculation_failed.png'))
    failure_dialog.close()
    passed('Missing raw files during recalculation preserve the saved report, avoid a persistence signal and explain the failure')

    test_result = deepcopy(saved_result)
    test_result.model_statistics[service.KEY]['burnin'] += 1
    with patch.object(main_window.project_service, 'save', side_effect=OSError('Test: project save denied')), \
            patch('gui.main_window.QMessageBox.warning') as warning:
        main_window._save_bayarea_comparison(test_result, item.object_id, str(project.root_path))
        assert warning.call_count == 1
    assert legacy_path.read_bytes() == saved_bytes and item.sha256 == saved_hash
    with patch.object(main_window.project_service, 'verify_object_path', side_effect=OSError('Test: file unavailable')), \
            patch('gui.main_window.QMessageBox.warning') as warning:
        main_window._save_bayarea_comparison(test_result, item.object_id, str(project.root_path))
        assert warning.call_count == 1
    assert legacy_path.read_bytes() == saved_bytes
    main_window._save_bayarea_comparison(test_result, item.object_id, str(moved))
    main_window._save_bayarea_comparison(test_result, tree_item.object_id, str(project.root_path))
    assert legacy_path.read_bytes() == saved_bytes, 'Wrong project/object was modified'
    reopened = ps.open(project.root_path)
    main_window._set_current_project(reopened, restore=True)
    main_window._activate_project_object(item.object_id)
    assert main_window.current_result_window.current_result.model_statistics[service.KEY] == saved_result.model_statistics[service.KEY]
    for index in range(3):
        QTimer.singleShot(60, lambda: QApplication.activeModalWidget().close())
        main_window.current_result_window.bayarea_comparison_action.trigger()
    assert legacy_path.read_bytes() == saved_bytes
    main_window.current_result_window.close()
    main_window.close()
    QTest.qWait(100)
    passed('Legacy GUI recalculation saves only its report; workspace refreshes, project reopens, failed saves roll back, exports fail clearly, repeated dialogs close')
    (work / 'report.json').write_text(json.dumps({'checks': checks, 'real_psychotria': r,
                                                'existing_4chain': report}, indent=2, allow_nan=False))
    print('ALL CHECKS PASSED: ' + str(work), flush=True)


if __name__ == '__main__':
    main()
