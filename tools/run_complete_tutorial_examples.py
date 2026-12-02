"""Run the current GUI workers on real tutorial data; keep evidence on D:."""
import argparse
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import time
import traceback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workdir', required=True, type=Path)
    parser.add_argument('--data', type=Path, default=Path('D:/RASP5-Tutorial-Data-20261109/01_core'))
    parser.add_argument('--case', choices=('geography', 'bayarea', 'traits', 'continuous', 'corhmm'), required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    if work.drive.upper() != 'D:' or work.exists():
        parser.error('Use a new D: directory; existing evidence is never overwritten.')
    work.mkdir(parents=True)
    for name in ('runtime', 'figures', 'tables'):
        (work / name).mkdir()
    os.environ['RASP5_DATA_HOME'] = os.environ['TEMP'] = os.environ['TMP'] = str(work / 'runtime')
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtGui import QFont, QFontDatabase
    for font in ('segoeui.ttf', 'segoeuib.ttf', 'arial.ttf', 'msyh.ttc'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/' + font)
    app.setFont(QFont('Segoe UI', 10))
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QDialog, QMessageBox
    from gui.main_window import MainWindow
    from application.services.result_table_service import ResultTableService
    from domain.models.sdiva_config import SDivaConfig
    from domain.models.sdec_config import SDECConfig
    from domain.models.sbgb_config import SBGBConfig
    from domain.models.bbm_config import BBMConfig
    from domain.models.bayarea_config import BayAreaConfig
    from domain.models.phytools_config import PhytoolsConfig
    from domain.models.bayestraits_config import BayesTraitsConfig
    from domain.models.corhmm_config import CorHMMConfig
    from domain.models.trait_history_config import TraitHistoryConfig
    from domain.models.dtt_config import DTTConfig
    window = MainWindow()
    window.resize(1280, 850)
    window.show()
    errors = []
    def error(*parts):
        errors.append(str(parts[1:]))
        print('ERROR: ' + errors[-1], flush=True)
        return QMessageBox.Ok
    QMessageBox.critical = error
    def warning(*args, **kwargs):
        if len(args) > 3 and int(args[3]) & int(QMessageBox.Yes):
            return QMessageBox.Yes
        if len(args) > 1 and args[1] == 'BayArea convergence warning':
            report.setdefault('diagnostic_warnings', []).append(str(args[2]))
            return QMessageBox.Ok
        return error(*args)
    QMessageBox.warning = warning
    QMessageBox.information = lambda *a, **k: QMessageBox.Ok
    QMessageBox.question = lambda *a, **k: QMessageBox.Yes
    def exception(kind, value, trace):
        errors.append(''.join(traceback.format_exception(kind, value, trace)))
        print(errors[-1], flush=True)
    sys.excepthook = exception
    report = {'case': args.case, 'date': datetime.now().isoformat(), 'runs': [], 'errors': errors,
              'purpose': 'Reproducible tutorial examples, not MCMC convergence certification.'}
    def save():
        (work / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    def shot(widget, label):
        QTest.qWait(150)
        target = work / 'figures' / (label + '.png')
        assert widget.grab().save(str(target))
        return str(target.relative_to(work))
    def accept_dialog(dialog):
        dialog.show()
        shot(dialog, 'dialog-' + args.case)
        dialog.accept()
        return QDialog.Accepted
    QDialog.exec_ = accept_dialog
    projects = window.project_service
    project = projects.create(work / 'project', name='Tutorial ' + args.case)
    window._set_current_project(project, restore=False)
    def import_file(folder, filename, kind):
        item = window._register_project_input(args.data / folder / filename, kind)
        window._activate_project_object(item.object_id)
        return item
    def tree_set(folder, filename):
        item = import_file(folder, filename, 'tree_set')
        window.tree_collection_options.post_burnin = 0
        window.tree_collection_options.enable_random_sampling = True
        window.tree_collection_options.random_sample_size = 5
        window._recompute_tree_collection_state()
        assert len(window.current_prepared_tree_entries) == 5
        return item
    def wait():
        deadline = time.monotonic() + 3600
        while window._project_reconstruction_running():
            if time.monotonic() > deadline:
                raise TimeoutError('Analysis exceeded the tutorial time limit.')
            QTest.qWait(100)
        QTest.qWait(300)
        save()
        assert not errors, errors
    def record(label, started):
        run = project.runs[-1]
        assert run.status == 'completed', (label, run.status)
        entry = {'label': label, 'method': run.method, 'run_id': run.run_id,
                 'seconds': round(time.monotonic() - started, 2),
                 'requested': run.requested_config, 'effective': run.effective_parameters,
                 'engine': run.engine, 'outputs': []}
        for oid in run.output_object_ids:
            item = project.object_by_id(oid)
            entry['outputs'].append({'id': oid, 'type': item.object_type, 'path': item.relative_path})
            if item.object_type not in ('reconstruction_result', 'trait_result', 'model_comparison',
                                        'trait_history_set', 'corhmm_history_set', 'dtt_result'):
                continue
            request = dict(type=item.object_type, path=str(projects.resolve_object_path(project, item)),
                           root=project.root_path, metadata=item.metadata)
            for input_id in run.input_object_ids:
                source = project.object_by_id(input_id)
                if source and source.object_type == 'tree':
                    request['tree_path'] = str(projects.resolve_object_path(project, source))
            if item.metadata.get('nodes_tree_path'):
                request['nodes_tree_path'] = str(projects.resolve_relative_path(project, item.metadata['nodes_tree_path']))
            tables = ResultTableService().load(request)
            target = work / 'tables' / (label + '.json')
            target.write_text(json.dumps(tables, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
            entry['tables'] = str(target.relative_to(work))
            window._activate_project_object(oid)
            QTest.qWait(400)
            view = window.current_result_window
            if view is not None and view.isVisible() and item.object_type in ('reconstruction_result', 'trait_result'):
                view.resize(1280, 900)
                entry['figure'] = shot(view, label)
            else:
                window.project_explorer.select_run(run.run_id)
                window.workspace.show_run(run.run_id)
                window.workspace.run_tabs.setCurrentIndex(0)
                deadline = time.monotonic() + 60
                while window.workspace.result_text.loading:
                    assert time.monotonic() < deadline
                    QTest.qWait(50)
                assert window.workspace._run_id == run.run_id
                entry['figure'] = shot(window, label)
        reopened = projects.open(project.root_path)
        assert reopened.run_by_id(run.run_id).status == 'completed'
        for oid in run.output_object_ids:
            projects.verify_object_path(reopened, reopened.object_by_id(oid))
        entry['reopen_verified'] = True
        report['runs'].append(entry)
        save()
        print('PASS: %s (%.2fs)' % (label, entry['seconds']), flush=True)
        return entry
    def run(label, call, config):
        if args.case == 'bayarea' and label != 'bayarea':
            return
        print('START: ' + label, flush=True)
        before = len(project.runs)
        started = time.monotonic()
        call(prepared_config=config)
        wait()
        assert len(project.runs) == before + 1, label
        return record(label, started)

    try:
        if args.case in ('geography', 'bayarea'):
            import_file('Psychotria19', 'Psychotria.tree', 'tree')
            import_file('Psychotria19', 'distribution.csv', 'range_matrix')
            tree_set('Psychotria19', 'dataset.trees')
            areas = list('ABCD')
            diva = SDivaConfig.default_for_areas(areas)
            diva.threads = 4
            dec = SDECConfig.default_for_areas(areas)
            dec.max_areas, dec.threads = 4, 4
            bgb = SBGBConfig.default_for_areas(areas)
            bgb.cores = 4
            rust = window.biogeo_rs_single_service.default_config(4)
            rust.max_range_size = 4
            rust.parallel_trees = 4
            run('diva', window.run_diva, diva)
            run('dec', window.run_dec, dec)
            run('rust-dec', window.run_biogeo_rs_single, rust)
            run('r-bgb-dec', window.run_biogeobears, bgb)
            run('rust-six-models', window.run_biogeo_rs_model_test, rust)
            run('r-six-models', window.run_biogeobears_model_test, bgb)
            run('s-diva', window.run_sdiva, diva)
            run('s-dec', window.run_sdec, dec)
            run('s-rust', window.run_sbiogeo_rs, rust)
            run('s-r-bgb', window.run_sbgb, bgb)
            bbm = BBMConfig.default_for_areas(areas)
            bbm.selected_node_ids = [row['display_node_id'] for row in window._bbm_node_records_for_config()]
            run('bbm', window.run_bbm, bbm)
            bay = BayAreaConfig.default_for_areas(areas)
            from gui.dialogs.bayarea_config_dialog import BayAreaConfigDialog
            coordinate_text = (args.data / 'Psychotria19/coordinates.csv').read_text(encoding='utf-8-sig')
            with (args.data / 'Psychotria19/coordinates.csv').open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.reader(stream))
            expected = {row[0]: (float(row[1]), float(row[2])) for row in rows}
            assert len(rows) == len(expected) == len(areas) and set(expected) == set(areas)
            editor = BayAreaConfigDialog(areas, config=bay, parent=window)
            for text in (coordinate_text, 'area,latitude,longitude\n' + coordinate_text):
                editor._apply_geo_text(text)
                assert editor._collect_config().coordinates == expected
            try:
                editor._apply_geo_text('\n'.join(coordinate_text.splitlines()[1:]))
            except ValueError as exc:
                assert 'missing areas: A' in str(exc)
            else:
                raise AssertionError('Incomplete area coordinates were accepted')
            bay = editor._collect_config()
            editor.deleteLater()
            bay.chain_length, bay.sample_frequency, bay.burnin = 100000, 100, 20000
            bay.independent_chains = bay.parallel_chains = 4
            bay.seed = 29
            run('bayarea', window.run_bayarea, bay)
            native_inputs = list((work / 'project/runs').glob('*/bayarea_chain_*/bayarea.geo.txt'))
            assert len(native_inputs) == 4
            for path in native_inputs:
                actual = [tuple(map(float, line.split())) for line in path.read_text().splitlines()
                          if line.strip() and not line.startswith('#')]
                assert actual == [expected[area] for area in areas], path
            report['coordinate_checks'] = {
                'headerless_and_headered_gui_import': True, 'missing_area_rejected': True,
                'all_four_native_chain_inputs_match': True, 'coordinates': expected}
        elif args.case == 'traits':
            import_file('Anolis36', 'reference_MCC.tree', 'tree')
            import_file('Anolis36', 'traits_discrete.csv', 'trait_dataset')
            tree_set('Anolis36', 'posterior_100.trees')
            trait = 'Ecomorph'
            cfg = PhytoolsConfig([trait], trait_column=trait, method='ACE_ER', threads=4)
            run('phytools-discrete', window.run_phytools, cfg)
            run('s-phytools-discrete', window.run_sphytools, cfg)
            history = TraitHistoryConfig([trait], trait, model='ER', histories=100, seed=29, threads=4)
            run('phytools-histories', window.run_trait_histories, history)
            import_file('Butterflies48', 'reference_MCC_48.tree', 'tree')
            import_file('Butterflies48', 'traits_discrete.csv', 'trait_dataset')
            tree_set('Butterflies48', 'posterior_100_48.trees')
            trait = 'Overwintering_stage'
            bay = BayesTraitsConfig([trait], trait_column=trait, selected_trait_columns=[trait],
                                   auto_map_categorical=True, ml_tries=20, stones='', random_seed=29)
            builder = window.bayestraits_service.dataset_builder
            records = builder.build_node_records(window.current_tree,
                builder._collect_taxon_ids(window.current_matrix, window.current_tree.get_leaf_names()))
            bay.selected_node_ids = [row['display_node_id'] for row in records]
            run('bayestraits-discrete', window.run_bayestraits, bay)
            bay.use_tree_collection = True
            run('s-bayestraits-discrete', window.run_sbayestraits, bay)
        elif args.case == 'continuous':
            import_file('Primates42', 'Primates.tree', 'tree')
            import_file('Primates42', 'characters.csv', 'trait_dataset')
            tree_set('Primates42', '100Trees.trees')
            trait = 'Brain size species mean'
            cfg = PhytoolsConfig([trait], trait_column=trait, method='FASTANC_CI',
                                continuous_transform='log10', threads=4)
            run('fastanc', window.run_phytools, cfg)
            view = window.current_result_window
            view.dtt_action.setChecked(True)
            QTest.qWait(150)
            view.dtt_panel.editor.bootstrap_spin.setValue(100)
            started = time.monotonic()
            view.dtt_panel.run_button.click()
            wait()
            record('dtt', started)
            view = window.current_result_window
            view.dtt_panel.result_widget.preview.historical_check.setChecked(True)
            view.dtt_panel.result_widget.preview.slice_slider.setValue(10)
            shot(view, 'dtt-linked')
            for kind in ('png', 'svg', 'pdf'):
                view.dtt_panel.result_widget.export_to(work / 'figures' / ('dtt.' + kind), kind)
            run('s-fastanc', window.run_sphytools, cfg)
            bay = BayesTraitsConfig([trait], trait_column=trait, selected_trait_columns=[trait],
                model='CONTINUOUS_RANDOM_WALK', analysis_method='ML', ml_tries=20,
                continuous_transform='log10', random_seed=29, stones='')
            run('bayestraits-model-a-ml', window.run_bayestraits, bay)
            bay.analysis_method, bay.continuous_asr = 'MCMC', True
            bay.iterations, bay.burnin, bay.sample_frequency = 200000, 50000, 1000
            run('bayestraits-model-a-mcmc', window.run_bayestraits, bay)
            bay.use_tree_collection, bay.threads = True, 4
            run('s-bayestraits-continuous', window.run_sbayestraits, bay)
            # This collection, unlike Primates100, shares the reference time scale.
            import_file('Anolis36', 'reference_MCC.tree', 'tree')
            import_file('Anolis36', 'traits_continuous.csv', 'trait_dataset')
            tree_set('Anolis36', 'posterior_100.trees')
            dc = DTTConfig(trait_column='Log_SVL', transform='none', oldest_slice=49,
                           time_step=1, bootstrap_count=100, dated_tree_confirmed=True,
                           threads=4, seed=29)
            run('s-dtt', window.run_sdtt, dc)
        else:
            import_file('corHMM_Primates', 'tree.nwk', 'tree')
            import_file('corHMM_Primates', 'traits.csv', 'trait_dataset')
            cfg = CorHMMConfig(['T1', 'T2'], 'T1', model='ER', starts=4, threads=4, seed=29)
            run('corhmm-single', window.run_corhmm, cfg)
            cfg.rate_categories = 2
            run('corhmm-hidden', window.run_corhmm, cfg)
            cfg.rate_categories, cfg.model = 1, 'ARD'
            cfg.selected_traits = ['T1', 'T2']
            run('corhmm-dependent', window.run_corhmm, cfg)
            cfg.dependence = 'independent'
            run('corhmm-independent', window.run_corhmm, cfg)
        report['status'] = 'passed'
    except Exception:
        report['status'] = 'failed'
        report['failure'] = traceback.format_exc()
        save()
        raise
    finally:
        save()
        window._dispose_result_window()
        window.close()
        app.processEvents()
    print('COMPLETED: ' + str(work), flush=True)


if __name__ == '__main__':
    main()
