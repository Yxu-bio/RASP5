"""Native continuous tree-set integration checks; all artifacts live on D:."""
import argparse
import csv
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workdir', type=Path, required=True)
    cli.add_argument('--no-gui', action='store_true')
    args = cli.parse_args()
    work = args.workdir.resolve()
    if work.drive.upper() != 'D:':
        raise ValueError('Test artifacts must be on D:')
    work.mkdir(parents=True, exist_ok=False)
    (work / 'runtime').mkdir()
    os.environ['RASP5_DATA_HOME'] = os.environ['TEMP'] = os.environ['TMP'] = str(work / 'runtime')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from application.services.bayestraits_analysis_service import BayesTraitsAnalysisService
    from application.services.sbayestraits_continuous_service import SBayesTraitsContinuousService
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from application.services.result_schema_adapter import ResultSchemaAdapterFactory
    from application.services.result_table_service import ResultTableService
    from application.services.export_service import ExportService
    from domain.models.bayestraits_config import BayesTraitsConfig
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from infrastructure.process_launch import no_console_creationflags
    root = Path(__file__).resolve().parents[1]
    inputs = work / 'inputs'
    inputs.mkdir()
    for name in ('Primates.tree', '100Trees.trees', 'characters.csv'):
        shutil.copy2(str(root / 'data/benchmarks/primate/Trees_States' / name), str(inputs / name))
    report = {'checks': [], 'native_runs': [], 'note': 'Explicit short smoke-test chains; not convergence certification'}
    def passed(text):
        report['checks'].append(text)
        (work / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print('PASS: ' + text, flush=True)
    matrix_path = inputs / 'six_taxa.csv'
    matrix_path.write_text('ID,Name,Value\n1,A,1\n2,B,2\n3,C,4\n4,D,5\n5,E,7\n6,F,8\n', encoding='utf-8')
    matrix = CsvMatrixReader().read(str(matrix_path))
    a = Tree('(((A:1,B:1):1,(C:1,D:1):1):1,(E:1,F:1.3):2);', format=1)
    b = Tree('(((A:1,C:1):1,(B:1,D:1):1):1,(E:1,F:1.3):2);', format=1)
    service = BayesTraitsAnalysisService(work_root=work / 'runs')
    cfg = BayesTraitsConfig(matrix.state_columns, trait_column='Value', model='CONTINUOUS_RANDOM_WALK',
        selected_trait_columns=['Value'], continuous_asr=True, use_tree_collection=True,
        iterations=50000, burnin=10000, sample_frequency=100, random_seed=29, stones='', threads=2)
    cfg.validate()
    assert BayesTraitsConfig.from_preset_json_text(cfg.to_preset_json_text(), matrix.state_columns).to_preset_dict() == cfg.to_preset_dict()
    mix = SBayesTraitsContinuousService(service)._mixture_summary([[0., 2.], [10.]])
    assert abs(mix['mean'] - 5.5) < 1e-12 and mix['lower95'] == 0 and mix['upper95'] == 10
    passed('Full-node tree-set settings persist; unequal chain lengths retain equal tree weight')
    entries = [SimpleNamespace(parsed_tree=t) for t in (a, b)]
    r = service.analyze(reference_tree=a, matrix=matrix, config=cfg, tree_entries=entries, run_name='parallel')
    assert r.input_tree_count == r.effective_tree_count == 2 and len(r.node_results) == 5
    assert r.node_results['A|B'].raw_method_payload['supporting_tree_count'] == 1
    assert r.node_results['A|B|C|D'].raw_method_payload['supporting_tree_count'] == 2
    assert r.node_results['A|B|C|D|E|F'].raw_method_payload['supporting_tree_count'] == 2
    assert ResultSchemaAdapterFactory.create(r).build_method_summary().is_tree_set
    assert 'Selected trees' in ResultTableService().from_result(r, trait=True)['tables'][0]['headers']
    exporter = ExportService()
    def exported_rows(result, name, summary=False):
        path = work / (name + '.csv')
        method = exporter.export_node_summary_csv if summary else exporter.export_result_csv
        method(result, str(path))
        with path.open(encoding='utf-8-sig', newline='') as handle:
            return list(csv.DictReader(handle))
    for summary in (False, True):
        row = next(row for row in exported_rows(r, 'coverage_%s' % summary, summary) if row['clade_key'] == 'A|B')
        assert row['supporting_tree_count'] == '1' and row['total_tree_count'] == '2'
        assert row['unmatched_tree_count'] == '1' and row['method_failed_tree_count'] == '0'
    seq = deepcopy(cfg)
    seq.threads = 1
    s = service.analyze(reference_tree=a, matrix=matrix, config=seq, tree_entries=entries, run_name='sequential')
    assert {k: n.raw_samples for k, n in s.node_results.items()} == {k: n.raw_samples for k, n in r.node_results.items()}
    passed('Two changing topologies: exact-clade coverage and root retained; sequential/parallel samples exactly identical')
    child, direct = work / 'runs/parallel/per_tree/tree_0001', work / 'direct_cli'
    shutil.copytree(str(child), str(direct))
    for name in ('trait_save_models.ini', 'trait_estimate_nodes.ini'):
        proc = subprocess.run([str(service.runner.resolve_executable_path()), 'trait.trees', 'trait.dat'],
            cwd=str(direct), input=(direct / name).read_text(encoding='ascii'), universal_newlines=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, creationflags=no_console_creationflags())
        assert proc.returncode == 0, proc.stdout + proc.stderr
        if name == 'trait_save_models.ini':
            (direct / 'trait.dat.Log.txt').replace(direct / 'direct_model_build.Log.txt')
    parser = service.output_parser
    for name, other in (('trait.dat.Log.txt', 'trait.dat.Log.txt'), ('model_build_trait.dat.Log.txt', 'direct_model_build.Log.txt')):
        assert parser._read_generic_table(child / name) == parser._read_generic_table(direct / other)
    h, rows = parser._read_generic_table(child / 'trait.dat.Log.txt')
    assert len({row[h.index('Model No')] for row in rows}) > 1
    passed('Direct CLI and RASP logs exactly agree in both stages; model samples move after the preserved root fix')
    for model, transform in (('CONTINUOUS_DIRECTIONAL', 'none'), ('CONTINUOUS_RANDOM_WALK', 'log'), ('CONTINUOUS_RANDOM_WALK', 'log10')):
        case = deepcopy(cfg)
        case.model, case.continuous_transform = model, transform
        out = service.analyze(reference_tree=a, matrix=matrix, config=case, tree_entries=entries, run_name=model + '_' + transform)
        assert out.effective_tree_count == 2 and len(out.node_results) == 5
        assert all(math.isfinite(v) for n in out.node_results.values() for v in (n.mean, n.median, n.lower95, n.upper95))
        passed('Actual native %s / %s gives finite node and root results' % (model, transform))
    out = service.analyze(reference_tree=a, matrix=matrix, config=cfg, tree_entries=[entries[1]], run_name='absent_clade')
    assert 'A|B' not in out.node_results and any('no successful tree' in text for text in out.parse_warnings)
    snaps = TraitResultSnapshotService()
    snaps.write(r, work / 'snapshot.json', project_root=work)
    out = snaps.read(work / 'snapshot.json', reference_tree=a, project_root=work)
    assert {k: n.raw_samples for k, n in out.node_results.items()} == {k: n.raw_samples for k, n in r.node_results.items()}
    assert out.node_results['A|B'].raw_method_payload['supporting_tree_count'] == 1
    passed('Zero-coverage clades not fabricated; samples, source blocks and coverage survive snapshots')
    bad = deepcopy(matrix)
    bad.rows[0]['Value'] = '-'
    for name, m, trees in (('missing_trait', bad, entries), ('mismatched_taxa', matrix, [SimpleNamespace(parsed_tree=Tree('(A:1,B:1);'))])):
        try:
            service.analyze(reference_tree=a, matrix=m, config=cfg, tree_entries=trees, run_name=name)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid inputs accepted')
    method = type(service).analyze
    def failing(self, **kwargs):
        if kwargs.get('run_name') == 'tree_0002':
            raise RuntimeError('Injected per-tree failure')
        return method(self, **kwargs)
    with patch.object(type(service), 'analyze', failing):
        out = service.analyze(reference_tree=a, matrix=matrix, config=cfg, tree_entries=entries, run_name='partial_failure')
    assert out.effective_tree_count == 1 and out.model_statistics['failed_tree_count'] == 1 and out.parse_warnings
    for summary in (False, True):
        rows = exported_rows(out, 'failure_%s' % summary, summary)
        assert rows and all(row['method_failed_tree_count'] == '1' for row in rows)
        assert all('Injected per-tree failure' in json.loads(row['tree_failure_reasons_json'])[0] for row in rows)
        assert all(row['unmatched_tree_count'] == '1' for row in rows)
    snaps.write(out, work / 'partial_snapshot.json', project_root=work)
    restored = snaps.read(work / 'partial_snapshot.json', reference_tree=a, project_root=work)
    assert exported_rows(restored, 'restored_failure')[0]['method_failed_tree_count'] == '1'
    passed('Standard and node-summary CSV preserve failed-tree reasons and clade coverage, including restored snapshots')
    with patch.object(type(service), 'analyze', side_effect=RuntimeError('Injected all failure')):
        try:
            SBayesTraitsContinuousService(service).analyze(reference_tree=a, matrix=matrix, config=cfg, tree_entries=entries, run_name='all_failure')
        except RuntimeError as exc:
            assert 'every selected tree' in str(exc)
        else:
            raise AssertionError('All failures treated as success')
    passed('Missing data/taxa rejected; partial and all-tree failures accounted for explicitly')
    _check_invalid_output_and_stage2_cancel(service, a, matrix, cfg, entries, passed)
    if not args.no_gui:
        from tools.sbayestraits_continuous_gui_checks import run_gui
        run_gui(boot, work, inputs, report, passed)
    report['status'] = 'passed'
    (work / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Completed: ' + str(work), flush=True)


def _check_invalid_output_and_stage2_cancel(service, tree, matrix, config, entries, passed):
    import threading
    import time
    from infrastructure.task_cancellation import AnalysisCancelled, CancellationToken, cancellation_scope
    parser = service.output_parser
    single = deepcopy(config)
    single.use_tree_collection = False
    source = service.work_root / 'parallel/per_tree/tree_0001'
    logs = ('trait.dat.Log.txt', 'model_build_trait.dat.Log.txt')
    for stage, filename in enumerate(logs):
        header, rows = parser._read_generic_table(source / filename)
        prefix = 'Est RASP_NODE_' if stage == 0 else 'Alpha'
        column = next(i for i, value in enumerate(header) if value.startswith(prefix))
        for failure in ('nan', 'not_numeric', 'incomplete'):
            files = service.dataset_builder.build(reference_tree=tree, matrix=matrix, config=single,
                output_dir=service.work_root, run_name='invalid_%s_%s' % (stage, failure))
            files.output_log_path = files.workdir / logs[0]
            for name in logs:
                shutil.copy2(str(source / name), str(files.workdir / name))
            changed = deepcopy(rows)
            if failure == 'incomplete':
                changed[0] = changed[0][:column]
            else:
                changed[0][column] = failure
            (files.workdir / filename).write_text('\t'.join(header) + '\n' +
                '\n'.join('\t'.join(row) for row in changed) + '\n', encoding='utf-8')
            try:
                parser.parse(reference_tree=tree, run_files=files)
            except ValueError as exc:
                assert 'sample' in str(exc), str(exc)
            else:
                raise AssertionError('Incomplete or invalid posterior was accepted: ' + failure)
    passed('Both native stages reject non-finite, non-numeric and incomplete required node samples')

    token, stage2 = CancellationToken(), threading.Event()
    errors = []
    original_build = service.dataset_builder.build
    def long_second_stage(**kwargs):
        files = original_build(**kwargs)
        if files.estimate_commands_path is not None:
            path = files.estimate_commands_path
            text = path.read_text(encoding='ascii')
            old = 'Iterations %s' % config.iterations
            assert old in text
            path.write_text(text.replace(old, 'Iterations 500000000'), encoding='ascii')
        return files
    def stop():
        if not stage2.wait(15):
            errors.append('Second stage did not start')
        directory = service.work_root / 'cancel_second_stage/per_tree'
        deadline = time.monotonic() + 5
        while not any((p.parent / 'trait.dat.Log.txt').is_file()
                      for p in directory.glob('*/model_build_trait.dat.Log.txt')):
            if time.monotonic() >= deadline:
                errors.append('Native loaded-model process did not create its log')
                break
            time.sleep(.05)
        token.cancel()
    watcher = threading.Thread(target=stop, daemon=True)
    watcher.start()
    try:
        with cancellation_scope(token), patch.object(service.dataset_builder, 'build', side_effect=long_second_stage):
            try:
                service.analyze(reference_tree=tree, matrix=matrix, config=config, tree_entries=entries,
                    run_name='cancel_second_stage', progress_callback=lambda d, t, m: stage2.set()
                    if 'Estimating internal nodes' in m else None)
            except AnalysisCancelled:
                pass
            else:
                raise AssertionError('Cancelled reconstruction returned a result')
    finally:
        token.cancel()
        stage2.set()
        watcher.join(20)
        token.close()
    assert not errors and not watcher.is_alive(), errors
    assert all(process.poll() is not None for process in token._processes)
    manifest = json.loads((service.work_root / 'cancel_second_stage/bayestraits_manifest.json').read_text())
    assert manifest['runtime']['status'] == 'cancelled'
    passed('Cancellation during native loaded-model estimation stops all children and marks the aggregate run cancelled')


if __name__ == '__main__':
    main()
