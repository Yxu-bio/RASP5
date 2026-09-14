"""Regression checks for continuous BayesTraits root sampling; outputs stay in --workdir."""
import argparse
from copy import deepcopy
from dataclasses import asdict
import csv
import json
import math
import os
from pathlib import Path
import statistics
import sys
from unittest.mock import patch


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workdir', type=Path, required=True)
    cli.add_argument('--case', type=Path, required=True)
    cli.add_argument('--legacy-case', type=Path, required=True)
    args = cli.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    (work / 'runtime').mkdir()
    os.environ['RASP5_DATA_HOME'] = os.environ['TEMP'] = os.environ['TMP'] = str(work / 'runtime')
    os.environ['QT_QPA_PLATFORM'] = 'windows'
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    from ete3 import Tree
    from application.services.bayestraits_analysis_service import BayesTraitsAnalysisService
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from application.services.result_table_service import ResultTableService
    from application.services.export_service import ExportService
    from domain.models.bayestraits_config import BayesTraitsConfig
    from domain.models.state_matrix import StateMatrix
    from domain.models.trait_model_result import TraitModelResult
    service = BayesTraitsAnalysisService(work_root=work / 'runs')
    reader = service.output_parser
    snapshots = TraitResultSnapshotService()
    checks = []

    def passed(message):
        checks.append(message)
        print('PASS: ' + message, flush=True)
        (work / 'report.json').write_text(json.dumps({'checks': checks}, indent=2))

    def log_column(path, name):
        header, rows = reader._read_generic_table(path)
        index = [x.strip() for x in header].index(name)
        return [float(r[index]) for r in rows]

    def verify_root(result, run, tree):
        root_key = '|'.join(sorted(tree.get_leaf_names()))
        assert result.metadata['continuous_asr_root_source'] == 'model_build_alpha'
        assert result.metadata['continuous_asr_root_clade_key'] == root_key
        assert len(result.node_results) == sum(not n.is_leaf() for n in tree.traverse())
        root = result.node_results[root_key]
        samples = log_column(run / 'model_build_trait.dat.Log.txt', 'Alpha 1')
        assert samples == root.raw_samples
        assert root.sample_count == len(samples)
        assert root.mean == statistics.mean(samples) or math.isclose(root.mean, statistics.mean(samples), rel_tol=1e-12)
        assert root.median == statistics.median(samples)
        assert all(math.isfinite(x) for x in (root.mean, root.lower95, root.upper95))
        assert root.raw_method_payload['estimate_stage'] == 'model_build'
        assert root.raw_method_payload['estimate_column'] == 'Alpha 1'
        assert root.raw_method_payload['sample_source'] == 'model_build_trait.dat.Log.txt'
        commands = (run / 'trait_estimate_nodes.ini').read_text()
        assert ('AddMRCA RASP_NODE_' + root.display_node_id + ' ') not in commands
        assert commands.count('AddMRCA ') == len(result.node_results) - 1
        for key, node in result.node_results.items():
            if key != root_key:
                column = 'Est RASP_NODE_%s - 1' % node.display_node_id
                assert node.raw_samples == log_column(run / 'trait.dat.Log.txt', column)
        if result.trait_transform != 'none':
            back = (lambda x: 10 ** x) if result.trait_transform == 'log10' else math.exp
            assert math.isclose(root.raw_method_payload['original_mean'], statistics.mean(map(back, samples)), rel_tol=1e-12)
        return root

    tree = Tree(str(args.case / 'inputs' / 'bayes_subset.tree'), format=1)
    for chain in (1, 2):
        result = snapshots.read(args.case / ('bayes_chain_%s.json' % chain), tree, args.case)
        run = args.case / 'bayestraits' / ('chain_%s' % chain)
        verify_root(result, run, tree)
        models = log_column(run / 'trait.dat.Log.txt', 'Model No')
        assert len(set(models)) > 1000
        legacy = snapshots.read(args.legacy_case / ('bayes_chain_%s.json' % chain), tree, args.legacy_case)
        assert asdict(result.config) == asdict(legacy.config), 'Numerical settings changed'
        assert 'Rerun this analysis' in ResultTableService().from_result(legacy)['tables'][0]['note']
        assert 'Rerun this analysis' not in ResultTableService().from_result(result)['tables'][0]['note']
        original = deepcopy({key: asdict(n) for key, n in result.node_results.items()})
        path = work / ('roundtrip_%s.json' % chain)
        snapshots.write(result, path, project_root=work)
        restored = snapshots.read(path, tree, work)
        assert {key: asdict(n) for key, n in restored.node_results.items()} == original
        ExportService().export_node_summary_csv(restored, str(work / ('node_summary_%s.csv' % chain)))
        with (work / ('node_summary_%s.csv' % chain)).open(encoding='utf-8-sig', newline='') as f:
            assert len(list(csv.DictReader(f))) == len(result.node_results)
    for stage in ('model_build', 'node_estimate'):
        with (args.case / (stage + '_diagnostics.csv')).open() as f:
            for row in csv.DictReader(f):
                assert float(row['classic_PSRF']) < 1.05, row
    passed('Original 12-tip paired runs: same inputs/settings, complete roots, source-exact samples, >1000 visited models and PSRF <1.05')
    passed('New snapshots/export preserve all 11 nodes and sample sources; legacy results retain rerun warning and unchanged settings')

    columns = ['Value', 'State']
    rows = [{'ID': name, 'Name': name, 'Value': str(value), 'State': state}
            for name, value, state in [('A', 1.2, 'X'), ('B', 2.1, 'Y'), ('C', 1.6, 'X'), ('D', 3.4, 'Y')]]
    matrix = StateMatrix([r['ID'] for r in rows], [r['Name'] for r in rows], columns, rows, 'synthetic regression fixture')
    with (work / 'fixture_traits.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, ['ID', 'Name'] + columns)
        writer.writeheader()
        writer.writerows(rows)
    shapes = [('two_tip', '(A:1,B:1);'), ('star', '(A:1,B:2,C:1.5,D:3);'),
              ('non_ultrametric', '((A:1,B:2):1,(C:1.5,D:2.5):0.5);')]
    last_files = None
    for name, newick in shapes:
        small_tree = Tree(newick, format=1)
        (work / (name + '.tree')).write_text(newick)
        selected = [r for r in rows if r['Name'] in small_tree.get_leaf_names()]
        small_matrix = StateMatrix([r['ID'] for r in selected], [r['Name'] for r in selected], columns, selected, str(work / 'fixture_traits.csv'))
        methods = ['CONTINUOUS_RANDOM_WALK', 'CONTINUOUS_DIRECTIONAL'] if name == 'non_ultrametric' else ['CONTINUOUS_RANDOM_WALK']
        for model in methods:
            for transform in ('none', 'log', 'log10'):
                cfg = BayesTraitsConfig(columns, trait_column='Value', selected_trait_columns=['Value'],
                    model=model, analysis_method='MCMC', continuous_asr=True, continuous_transform=transform,
                    iterations=20000, burnin=5000, sample_frequency=100, random_seed=20260914, stones='')
                files = service.dataset_builder.build(reference_tree=small_tree, matrix=small_matrix, config=cfg,
                    output_dir=work / 'runs', run_name=name + '_' + model + '_' + transform)
                output = service.runner.run(files)
                small_result = reader.parse(reference_tree=small_tree, run_files=files, run_output=output)
                verify_root(small_result, files.workdir, small_tree)
                last_files = files
        passed(name + ': root-only or branched topology, complete output and none/log/log10 back-transforms')

    # Damaged model-building logs must not silently substitute stage-2 Alpha or drop the root.
    original_read = reader._read_generic_table
    for damage in ('missing_column', 'nonfinite', 'missing_nonroot'):
        def damaged(path):
            header, values = original_read(path)
            if path.name == 'model_build_trait.dat.Log.txt' and damage != 'missing_nonroot':
                index = [x.strip() for x in header].index('Alpha 1')
                if damage == 'missing_column':
                    header[index] = 'MissingAlpha'
                else:
                    values[0][index] = 'nan'
            elif path.name == 'trait.dat.Log.txt' and damage == 'missing_nonroot':
                index = next(i for i, x in enumerate(header) if x.startswith('Est RASP_NODE_'))
                header[index] = 'MissingNode'
            return header, values
        with patch.object(reader, '_read_generic_table', side_effect=damaged):
            try:
                reader.parse(reference_tree=small_tree, run_files=last_files, run_output=output)
            except ValueError:
                pass
            else:
                raise AssertionError('Incomplete/corrupt output was accepted: ' + damage)
    passed('Missing/non-finite root samples and incomplete non-root output fail explicitly')

    archive_test = work / 'archive_failure'
    archive_test.mkdir()
    (archive_test / 'trait.dat.Log.txt').write_text('new model-building log')
    with patch.object(Path, 'rename', side_effect=PermissionError('locked log')):
        try:
            service.runner._archive_stage_outputs(archive_test, 'model_build')
        except RuntimeError as exc:
            assert 'model-building log' in str(exc)
        else:
            raise AssertionError('Failed model-building log archival must stop the run')
    assert (archive_test / 'trait.dat.Log.txt').read_text() == 'new model-building log'
    passed('Failed model-building log archival stops execution instead of accepting a stale root')

    cfg.continuous_asr = False
    cfg.model = 'CONTINUOUS_RANDOM_WALK'
    cfg.analysis_method = 'ML'
    cfg.ml_tries = 3
    stats = service.analyze(reference_tree=small_tree, matrix=small_matrix, config=cfg, run_name='model_a_statistics')
    assert isinstance(stats, TraitModelResult)
    cfg.model = 'MULTISTATE'
    cfg.trait_column = 'State'
    cfg.selected_trait_columns = ['State']
    cfg.continuous_transform = 'none'
    cfg.auto_map_categorical = True
    cfg.restrict_all = 'RestrictAll 1'
    records = service.dataset_builder.build_node_records(small_tree, {name: name for name in small_tree.get_leaf_names()})
    cfg.selected_node_ids = [r['display_node_id'] for r in records]
    discrete = service.analyze(reference_tree=small_tree, matrix=small_matrix, config=cfg, run_name='multistate')
    assert len(discrete.node_results) == len(records)
    passed('Model A statistics-only and MultiState selected-root reconstruction still run')

    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from gui.dialogs.result_view_window import ResultViewWindow
    from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    fresh = snapshots.read(args.case / 'bayes_chain_1.json', tree, args.case)
    renderer = ContinuousTraitResultRenderer()
    renderer.set_tree(tree)
    renderer.set_result(fresh)
    window = ResultViewWindow()
    window.set_renderer(renderer)
    window.set_result(fresh)
    window.resize(1200, 820)
    window.show()
    window.splitter.setSizes([720, 480])
    root_key = fresh.metadata['continuous_asr_root_clade_key']
    window._set_selected_clade(root_key, toggle=False)
    QTest.qWait(150)
    assert window.current_selected_clade_key == root_key
    assert window.node_info_panel.list_table.rowCount() == 11
    assert window.grab().save(str(work / 'root_selected.png'))
    window.circular_tree_action.setChecked(True)
    QTest.qWait(150)
    assert window.grab().save(str(work / 'root_circular.png'))
    ExportService().export_tree_png(renderer, str(work / 'result_tree.png'))
    canvas = window.tree_panel.tree_widget.viewport().grab().toImage()
    assert any(max(canvas.pixelColor(x,y).getRgb()[:3]) - min(canvas.pixelColor(x,y).getRgb()[:3]) > 25
               for x in range(0,canvas.width(),8) for y in range(0,canvas.height(),8))
    window.close()
    QTest.qWait(100)
    passed('Native rectangular/circular result tree selects the retained root, shows all nodes and exports nonblank PNG')
    (work / 'report.json').write_text(json.dumps({'checks': checks, 'completed': True}, indent=2))


if __name__ == '__main__':
    main()
