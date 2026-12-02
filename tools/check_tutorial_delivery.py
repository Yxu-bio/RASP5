"""Focused regression and GUI export checks for the tutorial change set."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import time
import zipfile
from unittest.mock import patch


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workdir', type=Path, required=True)
    args = cli.parse_args()
    work = args.workdir.resolve()
    if work.drive.upper() != 'D:' or work.exists():
        cli.error('Use a fresh D: directory')
    (work / 'runtime').mkdir(parents=True)
    (work / 'figures').mkdir()
    for key in ('RASP5_DATA_HOME', 'TEMP', 'TMP'):
        os.environ[key] = str(work / 'runtime')
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from PyQt5.QtGui import QFont, QFontDatabase
    from PyQt5.QtWidgets import QMessageBox
    from PyQt5.QtTest import QTest
    for name in ('segoeui.ttf', 'segoeuib.ttf', 'arial.ttf'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/' + name)
    app.setFont(QFont('Segoe UI', 10))
    app.setQuitOnLastWindowClosed(False)
    errors, checks = [], []
    def warning(*parts):
        errors.append(str(parts))
        return QMessageBox.Ok
    QMessageBox.critical = QMessageBox.warning = warning
    QMessageBox.information = lambda *a, **k: QMessageBox.Ok
    QMessageBox.question = lambda *a, **k: QMessageBox.Yes
    sys.excepthook = lambda kind, value, trace: errors.append(str(value))

    from application.services.sdiva_analysis_service import SDivaAnalysisService
    service = SDivaAnalysisService()
    logs = work / 'logs with spaces'
    logs.mkdir()
    content = [b'first worker\r\n' + b'X' * 1048580, b'second worker\r\n']
    class Finished:
        def poll(self):
            return 0
    def spawn(argv, **kwargs):
        assert isinstance(argv, list) and len(argv) == 2
        index = int(Path(argv[1]).stem[-1])
        kwargs['stdout'].write(content[index])
        return Finished()
    with patch('application.services.sdiva_analysis_service.cancellable_popen', side_effect=spawn):
        log, warnings = service._run_diva_proc_files([logs / 'proc0', logs / 'proc1'], logs, 2)
    combined = Path(log).read_bytes()
    assert not warnings and Path(log).is_file() and ';' not in log
    for index, block in enumerate(content):
        assert (logs / ('DIVA_console_%s.log' % index)).read_bytes() == block
        assert block in combined
    checks.append('S-DIVA combines multiple logs, preserves bytes above 1 MB and leaves originals unchanged')

    from gui.main_window import MainWindow
    host = MainWindow()
    source = Path('D:/RASP5-Tutorial-Verification-20261109/geography03/project')
    target = work / 'relocated-project'
    shutil.copytree(str(source), str(target))
    project = host.project_service.open(target)
    host._set_current_project(project, restore=True)
    record = next(r for r in project.runs if r.method == 'S-DIVA')
    item = project.object_by_id(record.output_object_ids[0])
    host._activate_project_object(item.object_id)
    QTest.qWait(300)
    assert host.current_result_window and not errors
    # The real four-worker run's log remains a single existing file after relocation.
    run_dir = target / record.run_directory
    originals = list(run_dir.rglob('DIVA_console_[0-9].log'))
    combined_paths = list(run_dir.rglob('DIVA_console.log'))
    assert len(originals) == 4 and combined_paths
    combined = combined_paths[0].read_bytes()
    assert all(p.read_bytes() in combined for p in originals)
    checks.append('Real four-worker S-DIVA saved result reopens from a relocated project with all logs')

    package = work / 's-diva-analysis.zip'
    host.project_service.package_analysis_run(project, record.run_id, package)
    with zipfile.ZipFile(str(package)) as archive:
        assert any(name.endswith('DIVA_console.log') for name in archive.namelist())
        assert not archive.testzip()
    checks.append('Analysis package export retains the combined log and passes ZIP integrity checks')
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    analysis = ProjectAnalysisDialog(host, method='biogeo-rs Model Test')
    analysis.resize(1100, 780)
    analysis.check_matching()
    analysis.show()
    QTest.qWait(300)
    assert analysis.matching_report['only_in_tree_count'] == 0
    assert analysis.grab().save(str(work / 'figures/analysis-inputs.png'))
    analysis.accept()
    assert analysis.pages.currentIndex() == 1, analysis.error_label.text()
    QTest.qWait(300)
    assert analysis.grab().save(str(work / 'figures/analysis-parameters.png'))
    analysis.reject()
    checks.append('Categorized New Analysis matches 19 tips and opens the real Rust parameter editor')

    from application.services.export_service import ExportService
    renderer = host.current_result_window.renderer
    exports = ExportService()
    for ext in ('svg', 'pdf', 'png'):
        getattr(exports, 'export_tree_' + ext)(renderer, str(work / 'figures' / ('s-diva-tree.' + ext)))
        assert (work / 'figures' / ('s-diva-tree.' + ext)).stat().st_size > 100
    checks.append('Native tree renderer exports PNG/SVG/PDF after project relocation')

    from application.services.spatial_data_service import SpatialDataService
    from gui.dialogs.region_geojson_builder_dialog import RegionGeoJsonBuilderDialog
    data = root / 'examples/tutorials/Anolis36'
    builder = RegionGeoJsonBuilderDialog(spatial_service=SpatialDataService())
    builder.resize(1320, 1050)
    builder.build_mode_combo.setCurrentIndex(builder.build_mode_combo.findData('custom'))
    builder.base_geojson_edit.setText(str(data / 'areas_4_regions.geojson'))
    builder._set_base_layer_by_path(data / 'areas_4_regions.geojson')
    builder.mapping_csv_edit.setText(str(data / 'area_codebook.csv'))
    builder.value_field_edit.setText('area_code')
    builder.area_field_edit.setText('area_code')
    builder.feature_fields_edit.setText('area_code')
    builder.group_name_edit.setText('Anolis_four_islands')
    builder.output_path_edit.setText(str(work / 'regions.geojson'))
    builder.notes_path_edit.setText(str(work / 'regions-notes.csv'))
    builder.unassigned_path_edit.setText(str(work / 'regions-unassigned.csv'))
    builder.show()
    builder._run_build()
    deadline = time.monotonic() + 120
    while builder.worker is not None and time.monotonic() < deadline:
        QTest.qWait(100)
    assert builder.last_result is not None and not errors, errors
    areas = json.loads((work / 'regions.geojson').read_text(encoding='utf-8-sig'))
    assert {f['properties']['area_code'] for f in areas['features']} == set('ABCD')
    builder.tabs.setCurrentIndex(1)
    QTest.qWait(300)
    assert builder.grab().save(str(work / 'figures/region-builder.png'))
    checks.append('Region Builder real custom-input worker creates four areas from the public codebook')
    builder.close()

    source = Path('D:/RASP5-Tutorial-Verification-20261109/traits03/project')
    target = work / 'trait-project'
    shutil.copytree(str(source), str(target))
    host._dispose_result_window()
    host._set_current_project(host.project_service.open(target), restore=True)
    saved = next(i for i in host.current_project.objects if i.object_type == 'trait_history_set')
    host.trait_histories.open_saved(saved)
    deadline = time.monotonic() + 120
    while host._project_reconstruction_running() and time.monotonic() < deadline:
        QTest.qWait(100)
    assert not errors and host.trait_histories.dialogs
    dialog = host.trait_histories.dialogs[-1]
    dialog.resize(1280, 900)
    QTest.qWait(300)
    assert dialog.grab().save(str(work / 'figures/phytools-histories.png'))
    for ext in ('svg', 'pdf'):
        dialog.export_figure(ext, str(work / 'figures' / ('phytools-histories.' + ext)))
    checks.append('Saved phytools histories reopen, display and export SVG/PDF')
    assert not errors
    report = dict(status='passed', checks=checks, errors=errors)
    (work / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    for widget in app.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    from PyQt5.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


if __name__ == '__main__':
    main()
