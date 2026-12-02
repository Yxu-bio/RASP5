"""Check tree/sample accounting using real saved GUI results and visible Qt windows."""
import argparse
from copy import deepcopy
from dataclasses import asdict
import csv
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workdir', type=Path, required=True)
    cli.add_argument('--project', type=Path, required=True)
    args = cli.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    (work / 'runtime').mkdir()
    os.environ['TEMP'] = os.environ['TMP'] = os.environ['RASP5_DATA_HOME'] = str(work / 'runtime')
    os.environ['QT_QPA_PLATFORM'] = 'windows'
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from application.services.bayestraits_dataset_builder import BayesTraitsRunFiles
    from application.services.export_service import ExportService
    from application.services.result_schema_adapter import ResultSchemaAdapterFactory
    from domain.models.bayestraits_config import BayesTraitsConfig
    from domain.models.phytools_config import PhytoolsConfig
    from infrastructure.bayestraits.bayestraits_output_parser import BayesTraitsOutputParser
    from ete3 import Tree
    reader, snapshots = BayesTraitsOutputParser(), TraitResultSnapshotService()
    checks = []

    def passed(message):
        checks.append(message)
        print('PASS: ' + message, flush=True)

    source = args.project.resolve()
    project = work / 'project'
    shutil.copytree(str(source), str(project))
    path = next(project.glob('runs/*/trait_result.json'))
    original_bytes = path.read_bytes()
    original = json.loads(original_bytes.decode('utf-8'))
    manifest = json.loads((path.parent / 'bayestraits_manifest.json').read_text())
    tree = Tree(manifest['numeric_reference_tree_text'], format=1)
    for tip in tree.iter_leaves():
        tip.name = dict(zip(manifest['taxon_ids'], manifest['taxon_names']))[tip.name]
    result = snapshots.read(path, tree, project)
    assert original['effective_tree_count'] == original['model_statistics']['sample_count'] == 4001
    assert result.input_tree_count == result.effective_tree_count == 1
    assert result.effective_parameters['effective_tree_count'] == 1
    assert {k: asdict(v) for k, v in result.node_results.items()} == original['node_results']
    expected_config = dict(original['config']['values'])
    expected_config.setdefault('use_tree_collection', False)
    expected_config.setdefault('threads', 4)
    assert asdict(result.config) == expected_config
    assert result.model_statistics['sample_count'] == 4001
    assert path.read_bytes() == original_bytes
    passed('Existing 12-tip GUI project: 4001 rows corrected to one tree without rewriting its file, settings or any node samples')

    run = work / 'reparsed'
    shutil.copytree(str(path.parent), str(run))
    fields = {key: manifest[key] for key in ('taxon_names', 'taxon_ids', 'taxon_count', 'node_records',
        'selected_node_ids', 'state_symbols', 'state_display_labels', 'numeric_reference_tree_text', 'tree_count')}
    files = BayesTraitsRunFiles(workdir=run, config=result.config, continuous_asr=True,
        trees_path=run / 'trait.trees', data_path=run / 'trait.dat', commands_path=run / 'trait_estimate_nodes.ini',
        manifest_path=run / 'bayestraits_manifest.json', stdout_log_path=run / 'stdout.log', stderr_log_path=run / 'stderr.log',
        analysis_log_path=run / 'analysis_result.log', output_log_path=run / 'trait.dat.Log.txt',
        model_save_commands_path=run / 'trait_save_models.ini', estimate_commands_path=run / 'trait_estimate_nodes.ini',
        model_save_path=run / 'RASP_continuous_models.bin', extra_metadata=manifest['runtime'], **fields)
    parsed = reader.parse(reference_tree=tree, run_files=files)
    assert parsed.input_tree_count == parsed.effective_tree_count == 1
    assert parsed.model_statistics['sample_count'] == 4001
    assert {k: asdict(v) for k,v in parsed.node_results.items()} == original['node_results']
    passed('Fresh parsing of real Model A logs preserves all 11 estimates and 4001 samples; effective tree count is one')

    def synthetic(kind, method, input_count, tree_numbers):
        folder = work / ('%s_%s_%s' % (kind, method, input_count))
        folder.mkdir()
        cfg = BayesTraitsConfig(['Value'], trait_column='Value', selected_trait_columns=['Value'],
            model='MULTISTATE' if kind == 'discrete' else 'CONTINUOUS_RANDOM_WALK', analysis_method=method)
        h = (['Iteration', 'Lh', 'Tree No'] if method == 'MCMC' else ['Tree No', 'Lh'])
        h += ['Root P(A)', 'Root P(B)', 'Node3 P(A)', 'Node3 P(B)'] if kind == 'discrete' else ['Alpha 1']
        rows = []
        for i, number in enumerate(tree_numbers):
            row = [str(i*100), '-1', str(number)] if method == 'MCMC' else [str(number), '-1']
            rows.append(row + (['0.3', '0.7', '0.25', '0.75'] if kind == 'discrete' else ['1.2']))
        log = folder / 'trait.dat.Log.txt'
        log.write_text('\t'.join(h) + '\n' + '\n'.join('\t'.join(row) for row in rows) + '\n')
        data = folder / 'trait.dat'
        data.write_text('A A\nB B\n')
        f = SimpleNamespace(config=cfg, output_log_path=log, continuous_asr=False, tree_count=input_count,
            state_display_labels={'A':'A','B':'B'}, state_symbols=['A','B'], stones_path=None,
            selected_node_ids=['3'], node_records=[{'display_node_id':'3','clade_key':'A|B','terminal_span':'1-2'}],
            analysis_log_path=folder / 'analysis.log', commands_path=folder / 'commands.ini', data_path=data,
            numeric_reference_tree_text='(A:1,B:1);', taxon_ids=['A','B'], taxon_names=['A','B'])
        output = reader.parse(reference_tree=None, run_files=f)
        assert output.input_tree_count == input_count
        assert output.effective_tree_count == len(set(tree_numbers))
        assert output.model_statistics['sample_count'] == len(rows)
        if kind == 'discrete':
            node = output.node_results['A|B']
            assert node.supporting_tree_count == len(set(tree_numbers))
            assert node.total_tree_count == input_count
            assert node.raw_method_payload['sample_count'] == len(rows)
            assert node.state_supports == {'B':75.0, 'A':25.0}
        saved = folder / 'snapshot.json'
        snapshots.write(output, saved, work)
        restored = snapshots.read(saved, None, work)
        assert restored.effective_tree_count == output.effective_tree_count
        if input_count == 1:
            old = json.loads(saved.read_text())
            old['effective_tree_count'] = len(rows)
            if kind == 'discrete':
                old['node_results']['A|B']['supporting_tree_count'] = len(rows)
            saved.write_text(json.dumps(old))
            old_bytes = saved.read_bytes()
            restored = snapshots.read(saved, None, work)
            assert restored.effective_tree_count == 1
            if kind == 'discrete':
                assert restored.node_results['A|B'].supporting_tree_count == 1
                assert restored.node_results['A|B'].state_supports == output.node_results['A|B'].state_supports
                assert restored.node_results['A|B'].raw_method_payload == output.node_results['A|B'].raw_method_payload
            assert saved.read_bytes() == old_bytes
        return output

    for kind in ('discrete', 'statistics'):
        for method in ('ML', 'MCMC'):
            synthetic(kind, method, 1, [1]*8)
            synthetic(kind, method, 5, [1,3,3,5,1,3,5,5])
    passed('MultiState and statistics-only ML/MCMC: repeated rows count once per tree; five input trees with three logged IDs count as three')

    for output in (result, parsed):
        csv_path = work / ('restored.csv' if output is result else 'parsed.csv')
        ExportService().export_result_csv(output, str(csv_path))
        with csv_path.open(encoding='utf-8-sig', newline='') as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) == 11
        for row in rows:
            assert all(row[key] == '1' for key in ('method_input_tree_count', 'method_effective_tree_count',
                'supporting_tree_count', 'total_tree_count'))
            assert '4001' in row['support_summary']
        ExportService().export_node_summary_csv(output, str(work / (csv_path.stem + '_summary.csv')))
    passed('CSV and node-summary exports retain 11 nodes; tree fields no longer contain MCMC sample counts')

    non_bayes = deepcopy(result)
    non_bayes.config = PhytoolsConfig(['Value'])
    non_bayes.model_name = 'S-phytools'
    non_bayes.input_tree_count, non_bayes.effective_tree_count = 5, 3
    non_bayes.metadata = {'uncertainty_kind':'across_tree_percentile_interval','tree_set':True}
    for node in non_bayes.node_results.values():
        node.sample_count = 2
    target = work / 'series.json'
    snapshots.write(non_bayes, target, work)
    series = snapshots.read(target, tree, work)
    assert series.effective_tree_count == 3
    standard = ResultSchemaAdapterFactory.create(series).to_standard_result()
    assert all(n.supporting_tree_count == 2 and n.total_tree_count == 3 for n in standard.node_payloads.values())
    non_bayes.input_tree_count = 1
    snapshots.write(non_bayes, target, work)
    assert snapshots.read(target, tree, work).effective_tree_count == 3
    passed('Non-BayesTraits snapshots are not migrated; S-phytools clade counts remain two supporting / three successful trees')

    from PyQt5.QtTest import QTest
    from gui.dialogs.result_view_window import ResultViewWindow
    from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    window = ResultViewWindow()
    renderer = ContinuousTraitResultRenderer()
    renderer.set_tree(tree)
    renderer.set_result(result)
    window.set_renderer(renderer)
    window.set_result(result)
    window.set_window_title_by_method(result.model_name)
    window.resize(1220, 850)
    window.show()
    window.splitter.setSizes([760,460])
    panel = window.node_info_panel
    panel.top_tabs.setCurrentWidget(panel.info_tab)
    QTest.qWait(200)
    text = panel.info_placeholder.toPlainText()
    assert 'Effective trees\n1' in text and 'Input trees\n1' in text
    assert 'Logged samples\n4001' in text and 'Effective trees\n4001' not in text
    assert window.grab().save(str(work / 'information_fixed.png'))
    before = deepcopy({k: asdict(v) for k,v in result.node_results.items()})
    window.circular_tree_action.setChecked(True)
    QTest.qWait(200)
    assert 'Logged samples\n4001' in panel.info_placeholder.toPlainText()
    assert {k: asdict(v) for k,v in result.node_results.items()} == before
    assert window.grab().save(str(work / 'information_circular.png'))
    window.close()
    QTest.qWait(100)
    assert path.read_bytes() == original_bytes
    passed('Real rectangular/circular Qt result windows show 1 input tree, 1 effective tree, 4001 logged samples; estimates unchanged')
    (work / 'report.json').write_text(json.dumps({'completed':True,'checks':checks}, indent=2))


if __name__ == '__main__':
    main()
