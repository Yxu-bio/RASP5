"""Reopen tutorial projects, render real Qt views and exercise downstream tools."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workdir', required=True, type=Path)
    cli.add_argument('--runs', type=Path, default=Path('D:/RASP5-Tutorial-Verification-20261109'))
    cli.add_argument('--phase', choices=('render', 'bsm', 'histories', 'dtt', 'spatial'), required=True)
    args = cli.parse_args()
    work = args.workdir.resolve()
    if work.drive.upper() != 'D:' or work.exists():
        cli.error('Use a fresh D: directory.')
    work.mkdir(parents=True)
    for name in ('runtime', 'figures', 'tables'):
        (work / name).mkdir()
    os.environ['RASP5_DATA_HOME'] = os.environ['TMP'] = os.environ['TEMP'] = str(work / 'runtime')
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
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QDialog, QMessageBox, QComboBox
    for name in ('segoeui.ttf', 'segoeuib.ttf', 'arial.ttf', 'msyh.ttc'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/' + name)
    app.setFont(QFont('Segoe UI', 10))
    from gui.main_window import MainWindow
    from application.services.result_table_service import ResultTableService
    errors, report = [], {'phase': args.phase, 'results': []}
    def failure(*parts):
        errors.append(str(parts[1:]))
        print('ERROR ' + errors[-1], flush=True)
        return QMessageBox.Ok
    QMessageBox.critical = QMessageBox.warning = failure
    QMessageBox.information = lambda *a, **k: QMessageBox.Ok
    QMessageBox.question = lambda *a, **k: QMessageBox.Yes
    sys.excepthook = lambda k, v, t: errors.append(''.join(traceback.format_exception(k, v, t)))
    def save():
        (work / 'report.json').write_text(json.dumps(dict(report, errors=errors), indent=2, default=str), encoding='utf-8')
    def shot(widget, label):
        widget.show()
        QTest.qWait(350)
        assert widget.grab().save(str(work / 'figures' / (label + '.png')))
    def accept(dialog):
        if dialog.windowTitle() == 'BSM Source Allocation':
            combo = next(c for c in dialog.findChildren(QComboBox) if c.findData('probabilities') >= 0)
            combo.setCurrentIndex(combo.findData('probabilities'))
        if dialog.windowTitle() == 'Generate BioGeoBEARS BSM Events':
            dialog.maps_spin.setValue(20)
        return QDialog.Accepted
    QDialog.exec_ = accept
    host = None
    def open_case(source, name):
        nonlocal host
        if host is not None:
            host._dispose_result_window()
            host.close()
        target = work / name
        shutil.copytree(str(source), str(target))
        host = MainWindow()
        host.resize(1280, 850)
        host._set_current_project(host.project_service.open(target), restore=True)
        host.show()
        QTest.qWait(150)
        return host.current_project
    def wait():
        deadline = time.monotonic() + 1800
        while host._project_reconstruction_running():
            if time.monotonic() > deadline:
                raise TimeoutError('Downstream task timeout')
            QTest.qWait(100)
        QTest.qWait(300)
        assert not errors, errors
    def table(item, label):
        projects, project = host.project_service, host.current_project
        payload = ResultTableService().load(dict(type=item.object_type,
            path=str(projects.verify_object_path(project, item)), root=project.root_path, metadata=item.metadata))
        (work / 'tables' / (label + '.json')).write_text(json.dumps(payload, indent=2, default=str), encoding='utf-8')
        run = project.run_by_id(item.generated_by_run_id)
        report['results'].append(dict(label=label, method=run.method, requested=run.requested_config,
            effective=run.effective_parameters, engine=run.engine, tables='tables/' + label + '.json'))
        save()
        print('PASS: ' + label, flush=True)
    try:
        if args.phase == 'render':
            for case in ('geography03', 'traits03', 'continuous03', 'corhmm01', 'bayarea04'):
                project = open_case(args.runs / case / 'project', case)
                records = json.loads((args.runs / case / 'report.json').read_text(encoding='utf-8'))['runs']
                for record in records:
                    if case == 'geography03' and record['label'] == 'bayarea':
                        continue
                    for output in record['outputs']:
                        item = project.object_by_id(output['id'])
                        if item.object_type not in ('reconstruction_result', 'trait_result', 'model_comparison', 'dtt_result'):
                            continue
                        host._activate_project_object(item.object_id)
                        wait()
                        if item.object_type in ('reconstruction_result', 'trait_result') and host.current_result_window:
                            widget = host.current_result_window
                            widget.resize(1280, 900)
                        else:
                            host.project_explorer.select_run(item.generated_by_run_id)
                            host.workspace.show_run(item.generated_by_run_id)
                            host.workspace.run_tabs.setCurrentIndex(0)
                            deadline = time.monotonic() + 60
                            while host.workspace.result_text.loading:
                                assert time.monotonic() < deadline
                                QTest.qWait(50)
                            assert host.workspace._run_id == item.generated_by_run_id
                            assert host.workspace.title.text() == project.run_by_id(item.generated_by_run_id).method
                            widget = host
                        shot(widget, record['label'])
                        if record['label'] == 'dtt' and host.current_result_window:
                            view = host.current_result_window
                            view.resize(1600, 1000)
                            preview = view.dtt_panel.result_widget.preview
                            preview.historical_check.setChecked(True)
                            preview.slice_slider.setValue(10)
                            shot(view, 'dtt-linked')
                    report['results'].append(dict(label=record['label'], reopened=True))
                    save()
            # Repeatedly switching geography and traits used to be a reported crash.
            project = open_case(Path('D:/RASP5_Demo_Butterflies_20260910/European_Butterflies_48'), 'butterflies-reopen')
            items = [i for i in project.objects if i.object_type in ('reconstruction_result', 'trait_result')]
            for repeat in range(3):
                for item in items:
                    host._activate_project_object(item.object_id)
                    wait()
            report['repeated_result_switches'] = len(items) * 3
        elif args.phase == 'bsm':
            project = open_case(args.runs / 'geography03/project', 'project')
            for backend in ('biogeo-rs', 'BioGeoBEARS'):
                item = next(i for i in project.objects if i.object_type == 'reconstruction_result' and i.metadata.get('method') == backend)
                host._generate_project_bsm_for_result(item.object_id)
                wait()
                run = project.runs[-1]
                assert run.status == 'completed'
                saved = project.object_by_id(run.output_object_ids[0])
                table(saved, 'rust-bsm' if backend == 'biogeo-rs' else 'r-bsm')
                if backend == 'biogeo-rs':
                    host._start_biogeo_rs_sources(saved)
                    wait()
                    source = project.object_by_id(project.runs[-1].output_object_ids[0])
                    table(source, 'rust-sources')
                    host._open_project_bsm_network(source.object_id)
                    wait()
                    network = host._biogeo_rs_bsm_network_dialog
                    network.resize(1280, 850)
                    network.threshold_edit.setText('0')
                    network.refresh_network(reset_layout=False)
                    shot(network, 'bsm-network')
                    network.export_svg_to_path(work / 'figures/bsm-network.svg')
                    network.export_pdf_to_path(work / 'figures/bsm-network.pdf')
                    values = network.current_network
                    report['network'] = {k: v for k, v in values.items() if k in ('edge_rows', 'node_rows', 'source_assignment_counts', 'source_reason_counts', 'source_assignment_method')}
                    network.save_to_project_requested.emit(network.build_layout_payload())
                    network.close()
            reopened = host.project_service.open(project.root_path)
            assert any(o.object_type == 'bsm_network_layout' for o in reopened.objects)
            report['saved_layout_verified'] = True
        elif args.phase == 'histories':
            project = open_case(args.runs / 'corhmm01/project', 'project')
            record = json.loads((args.runs / 'corhmm01/report.json').read_text(encoding='utf-8'))['runs'][1]
            item = project.object_by_id(record['outputs'][0]['id'])
            from domain.models.corhmm_history_config import CorHMMHistoryConfig
            host.corhmm_histories.run_for_result(item.object_id,
                prepared_config=CorHMMHistoryConfig(histories=100, seed=29, threads=4))
            wait()
            run = project.runs[-1]
            assert run.status == 'completed'
            saved = project.object_by_id(run.output_object_ids[0])
            table(saved, 'corhmm-histories')
            dialog = host.corhmm_histories.dialogs[-1]
            dialog.resize(1280, 900)
            shot(dialog, 'corhmm-histories')
            for kind in ('svg', 'pdf'):
                dialog.export_figure(kind, str(work / 'figures' / ('corhmm-histories.' + kind)))
            for kind in ('intervals', 'events'):
                dialog.export_table(kind, str(work / 'tables' / ('corhmm-' + kind + '.csv')))
                wait()
        elif args.phase == 'dtt':
            project = open_case(args.runs / 'continuous03/project', 'project')
            record = json.loads((args.runs / 'continuous03/report.json').read_text(encoding='utf-8'))['runs'][0]
            host._activate_project_object(record['outputs'][0]['id'])
            view = host.current_result_window
            view.resize(1600, 1000)
            view.dtt_action.setChecked(True)
            QTest.qWait(200)
            panel = view.dtt_panel
            panel.use_whole_tree()
            before = len(panel.results)
            candidates = [n for n in view.current_result.reference_tree.traverse() if 6 <= len(n) <= 20]
            chosen = max(candidates, key=len)
            key = '|'.join(sorted(chosen.get_leaf_names()))
            panel.select_clade(key)
            panel.add_lineage()
            wait()
            assert len(panel.results) == before + 1
            table(project.object_by_id(project.runs[-1].output_object_ids[0]), 'dtt-lineage')
            panel.use_whole_tree()
            panel.select_clade(key)
            panel.add_selected_group()
            panel.run_current()
            wait()
            assert panel.result.has_groups
            table(project.object_by_id(project.runs[-1].output_object_ids[0]), 'dtt-groups')
            panel.result_widget.preview.historical_check.setChecked(True)
            panel.result_widget.preview.slice_slider.setValue(8)
            shot(view, 'dtt-groups')
            for kind in ('svg', 'pdf', 'png'):
                panel.result_widget.export_to(work / 'figures' / ('dtt-groups.' + kind), kind)
            report['retained_dtt_analyses'] = len(panel.results)
        else:
            from application.services.spatial_data_service import SpatialDataService
            from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
            data = Path('D:/RASP5-Tutorial-Data-20261109/01_core/Anolis36')
            service = SpatialDataService()
            occurrences, issues = service.import_occurrences_csv(str(data / 'occurrences_gbif.csv'))
            areas, area_issues = service.import_area_geojson(str(data / 'areas_4_regions.geojson'))
            project = service.build_project(occurrences=occurrences, areas=areas,
                occurrence_source_path=str(data / 'occurrences_gbif.csv'),
                area_source_path=str(data / 'areas_4_regions.geojson'), qa_issues=issues + area_issues)
            matrix, audit = service.encode_occurrences_to_matrix(occurrences, areas)
            project.encoded_matrix, project.encoded_audit_rows = matrix, audit
            service.save_project_json(project, str(work / 'spatial.json'))
            dialog = SpatialDataManagerDialog(service, project=project, matrix_taxa=matrix.taxa_names)
            dialog.resize(1280, 900)
            shot(dialog, 'spatial-anolis')
            report.update(occurrences=len(occurrences), areas=len(areas), encoded_taxa=len(matrix.taxa_names),
                          unmatched=sum(r.status == 'unmatched' for r in audit), issues=len(issues + area_issues))
            with (work / 'tables/spatial-encoded.csv').open('w', encoding='utf-8', newline='') as stream:
                writer = csv.DictWriter(stream, ['ID', 'Name'] + matrix.state_columns)
                writer.writeheader()
                writer.writerows(matrix.rows)
            dialog.close()
        assert not errors, errors
        report['status'] = 'passed'
    except Exception:
        report['status'], report['failure'] = 'failed', traceback.format_exc()
        raise
    finally:
        save()
        for widget in app.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        from PyQt5.QtCore import QCoreApplication, QEvent
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
    print('COMPLETED: ' + str(work), flush=True)


if __name__ == '__main__':
    main()
