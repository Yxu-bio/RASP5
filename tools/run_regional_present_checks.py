"""Explicit present-day tolerance, legacy replay and real THH resident accounting."""
import argparse
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import sys
import os

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from application.services.regional_assembly_service import RegionalAssemblyService, present_day_pools, read_json, write_json, digest
from application.services.regional_assembly_statistics import history_counts, grid
from domain.models.regional_assembly_config import RegionalAssemblyConfig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workdir', type=Path, required=True)
    parser.add_argument('--case', type=Path)
    parser.add_argument('--gui', action='store_true')
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=True)
    runtime = args.workdir.resolve()/'runtime'
    runtime.mkdir(exist_ok=True)
    os.environ['TEMP'] = os.environ['TMP'] = os.environ['RASP5_DATA_HOME'] = str(runtime)
    source = dict(object_id='one', clade='one', group='', area_mapping={'A': 'A'}, ma_per_unit=1.)
    def event(identity, kind, age, before, after):
        return dict(id=identity, kind=kind, age=age, before=before, after=after)
    events = [event('root', 'root', 3, [], [['A']]),
              event('n1', 'node', 2, ['A'], [['A'], ['A']]),
              event('n2', 'node', 1, ['A'], [['A'], ['A']]),
              event('fossil', 'termination', .5, ['A'], []),
              event('near', 'termination', .000004, ['A'], [])]
    pool = dict(object_id='one', clade='one', group='', weight=1., oldest=3., histories={1: events, 2: deepcopy(events)})
    original = deepcopy(pool)
    strict, audit = present_day_pools([pool], [source])
    assert strict == [original] and not audit
    adjusted_source = dict(source, present_day_tolerance_ma=.000005)
    adjusted, audit = present_day_pools([pool], [adjusted_source])
    assert pool == original
    assert audit[0]['tips'] == [dict(id='near', original_age_ma=.000004)]
    before = history_counts(events, {'A': ['A']}, grid(1., 3.))['A']
    after = history_counts(adjusted[0]['histories'][1], {'A': ['A']}, grid(1., 3.))['A']
    assert before[-1]['residents_end'] == 1 and after[-1]['residents_end'] == 2
    assert sum(r['sample_termination'] for r in after) == 1
    assert all(x['in_situ'] == y['in_situ'] and x['local_loss'] == y['local_loss'] for x, y in zip(before, after))
    at, _ = present_day_pools([pool], [dict(source, present_day_tolerance_ma=.000004)])
    below, _ = present_day_pools([pool], [dict(source, present_day_tolerance_ma=.00000399)])
    assert len(at[0]['histories'][1]) == 4 and len(below[0]['histories'][1]) == 5
    other = dict(pool, object_id='two', clade='two')
    different, audits = present_day_pools([pool, other], [adjusted_source,
        dict(source, object_id='two', clade='two', present_day_tolerance_ma=.000003)])
    assert len(different[0]['histories'][1]) == 4 and len(different[1]['histories'][1]) == 5
    assert audits[0]['object_id'] == 'one' and audits[1]['object_id'] == 'two' and audits[1]['tips'] == []
    for value in (-1, float('inf'), float('nan'), True, '0.1'):
        try:
            RegionalAssemblyConfig(sources=[dict(source, present_day_tolerance_ma=value)], regions={'A': ['A']}).validate()
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid tolerance accepted')
    cfg = RegionalAssemblyConfig(sources=[adjusted_source], regions={'A': ['A']}, replicates=2)
    first = RegionalAssemblyService.calculate(cfg, dict(pools=[pool]))
    assert first['present_day_adjustments'] == audit
    assert first == RegionalAssemblyService.calculate(cfg, dict(pools=[original]))
    print('PASS strict default; exact boundary; older fossil retained; raw events unchanged; invalid settings rejected; deterministic replay', flush=True)
    report = dict(unit_checks='passed')
    if args.gui:
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
        from app.bootstrap import ApplicationBootstrap
        boot = ApplicationBootstrap()
        boot.inject_conda_dll_paths()
        boot.inject_vendor_packages()
        app = boot.build_qt_application()
        from PyQt5.QtCore import Qt, QCoreApplication, QEvent
        from PyQt5.QtGui import QFontDatabase, QFont
        from PyQt5.QtWidgets import QWidget
        for name in ('segoeui.ttf', 'arial.ttf', 'arialbd.ttf'):
            QFontDatabase.addApplicationFont('C:/Windows/Fonts/' + name)
        app.setFont(QFont('Segoe UI', 10))
        from application.services.project_service import ProjectService
        from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
        from application.services.regional_batch_service import RegionalBatchService
        from gui.regional_workflows import RegionalBatchDialog, CladeDialog
        from gui.regional_assembly import RegionalAssemblyConfigDialog
        saved = read_json(args.workdir/'batch-path.json')
        from unittest.mock import patch
        original_reader = read_json
        saved_path = Path(saved['path'])
        bad = read_json(saved_path)
        bad['present_day_adjustments'][0]['tolerance_ma'] *= 2
        with patch('application.services.regional_assembly_service.read_json',
                   side_effect=lambda path: bad if Path(path) == saved_path else original_reader(path)):
            try:
                RegionalAssemblyService.read(saved_path)
            except ValueError as exc:
                assert 'present-day adjustments' in str(exc)
            else:
                raise AssertionError('Tampered adjustment audit accepted')
        host = QWidget()
        host.project_service = ProjectService()
        host.current_project = host.project_service.open(saved['project'])
        host.biogeo_rs_single_service = BiogeoRSSingleModelService()
        batch = RegionalBatchDialog(host)
        batch.restore_config(saved['config'])
        assert batch.config == saved['config']
        changed = deepcopy(saved['config'])
        changed['clades'][0]['present_day_tolerance_ma'] = .000005
        batch.restore_config(changed)
        assert batch.config == changed
        clade = CladeDialog(host, changed['clades'][0])
        assert clade.row == changed['clades'][0]
        clade.show()
        app.processEvents()
        assert clade.grab().save(str(args.workdir/'present-clade.png'))
        jobs = RegionalBatchService(host.project_service).prepare(host.current_project, changed)
        assert jobs[0]['row']['present_day_tolerance_ma'] == .000005
        dialog = RegionalAssemblyConfigDialog(host.current_project, host.project_service)
        dialog.source_table.item(0, 0).setCheckState(Qt.Checked)
        assert 'present_day_tolerance_ma' not in dialog.config.sources[0]
        dialog.source_table.cellWidget(0, 7).setValue(.000005)
        assert dialog.config.sources[0]['present_day_tolerance_ma'] == .000005
        dialog.resize(1350, 750)
        dialog.show()
        app.processEvents()
        assert dialog.grab().save(str(args.workdir/'present-saved-histories.png'))
        for window in (dialog, clade, batch, host):
            window.close()
            window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        report['gui'] = 'passed: strict default, explicit control, batch restore/edit/preflight, screenshots'
    if args.case:
        from app.bootstrap import ApplicationBootstrap
        boot = ApplicationBootstrap()
        boot.inject_conda_dll_paths()
        boot.inject_vendor_packages()
        from application.services.project_service import ProjectService
        from application.services.regional_batch_service import range_matrix
        projects = ProjectService()
        project = projects.open(args.case)
        record = read_json(args.case / 'case-verification.json')
        old_path = Path(record['result_path'])
        old_hash = digest(old_path)
        old = RegionalAssemblyService.read(old_path)
        cfg = RegionalAssemblyConfig(**deepcopy(old['config']))
        for row in cfg.sources:
            row['present_day_tolerance_ma'] = .000005
        run = projects.begin_analysis_run(project, 'Regional Assembly', [s['object_id'] for s in cfg.sources], requested_config=asdict(cfg))
        directory = projects.resolve_relative_path(project, run.run_directory)
        try:
            last = [-1]
            def progress(done, total, message):
                if done//10 != last[0]:
                    print('%s%% %s' % (done, message), flush=True)
                    last[0] = done//10
            path = RegionalAssemblyService(projects).analyze(project, cfg, directory, progress)
            result = RegionalAssemblyService.read(path)
            # Every selected tree is extant-only in this documented case, not a general inference from topology.
            batch = next(r for r in project.runs if r.method == 'Regional Assembly Batch')
            counts = {region: 0 for region in cfg.regions}
            for row in batch.requested_config['clades']:
                item = project.object_by_id(row['matrix_object_id'])
                matrix, _ = range_matrix(projects.verify_object_path(project, item), row['columns'])
                for entry in matrix.rows:
                    for region, members in cfg.regions.items():
                        counts[region] += int(any(str(entry[area]) == '1' for area in members))
            for row in result['joint_rows']:
                if row['group'] == 'All clades' and row['younger_ma'] == 0:
                    assert row['residents_end'] == counts[row['region']], (row, counts)
            stable = ('in_situ', 'immigration', 'emigration', 'local_loss', 'unresolved', 'cumulative_in_situ', 'cumulative_immigration', 'cumulative_emigration')
            assert len(old['joint_rows']) == len(result['joint_rows'])
            assert all(all(a[k] == b[k] for k in stable) for a, b in zip(old['joint_rows'], result['joint_rows']))
            assert old['pairings'] == result['pairings'] and old['inputs'] == result['inputs']
            item = projects.register_result_object(project, run.run_id, object_type='regional_assembly_result',
                name='THH | explicit 5-year present tolerance', result_path=path, metadata=dict(method='Regional Assembly', mode='histories'))
            projects.complete_analysis_run(project, run.run_id, generated_config_path=path.parent/'request.json', effective_parameters=asdict(cfg))
            fresh = projects.open(args.case)
            assert RegionalAssemblyService.read(projects.verify_object_path(fresh, fresh.object_by_id(item.object_id))) == result
            assert digest(old_path) == old_hash
            report.update(result_path=str(path), present_residents=counts, adjusted_tips=sum(len(r['tips']) for r in result['present_day_adjustments']),
                          rows_checked=len(result['joint_rows']), original_result_unchanged=True, original_inputs_unchanged=True, offline_reopen=True)
        except BaseException as exc:
            projects.fail_analysis_run(project, run.run_id, str(exc))
            raise
    write_json(args.workdir/('present-gui-report.json' if args.gui else 'present-report.json'), report)
    print(report, flush=True)


if __name__ == '__main__':
    main()
