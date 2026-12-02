"""Fresh-process saved-project verification and existing GUI exports for THH."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    args = parser.parse_args()
    root = args.project.resolve()
    runtime = root.parent / 'runtime'
    for key in ('TEMP', 'TMP', 'RASP5_DATA_HOME'):
        os.environ[key] = str(runtime)
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.regional_assembly_service import RegionalAssemblyService, write_json
    from gui.regional_assembly import RegionalAssemblyResultDialog
    projects = ProjectService()
    project = projects.open(root)
    record = json.loads((root / 'case-verification.json').read_text(encoding='utf-8'))
    path = Path(record['result_path'])
    result = RegionalAssemblyService.read(path)
    assert len(project.runs) == 52 and all(r.status == 'completed' for r in project.runs)
    assert len(result['pairings']) == 1700
    # Conda and the packaged application use different Qt plugin layouts.
    from PyQt5.QtCore import QCoreApplication
    from PyQt5.QtWidgets import QApplication
    plugins = Path(sys.prefix) / 'Library/plugins'
    if plugins.is_dir():
        os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = str(plugins / 'platforms')
        QCoreApplication.setLibraryPaths([str(plugins)])
        app = QApplication([])
    else:
        app = boot.build_qt_application()
    from PyQt5.QtGui import QFont, QFontDatabase
    for font in ('segoeui.ttf', 'arial.ttf', 'arialbd.ttf'):
        assert QFontDatabase.addApplicationFont('C:/Windows/Fonts/' + font) >= 0
    app.setFont(QFont('Segoe UI', 10))
    dialog = RegionalAssemblyResultDialog(result, path)
    dialog.show()
    app.processEvents()
    output = root / 'exports'
    output.mkdir(exist_ok=True)
    metrics=('cumulative_in_situ', 'cumulative_immigration', 'cumulative_emigration',
             'in_situ', 'immigration', 'emigration', 'in_situ_fraction',
             'in_situ_per_lineage_ma', 'emigration_per_source_lineage_ma')
    for metric in metrics:
        idx = dialog.metric.findData(metric)
        assert idx >= 0
        dialog.metric.setCurrentIndex(idx)
        app.processEvents()
        for ext in ('svg', 'png', 'pdf', 'csv'):
            target = output / (metric + '.' + ext)
            dialog.export_to(target, ext)
            assert target.stat().st_size > 100
    assert dialog.grab().save(str(output / 'regional-result-window.png'))
    # Check ratios and accounting from each joint history, not ratios of medians.
    import math
    for row in result['joint_rows']:
        end=row['residents_start']+row['initial_residents']+row['in_situ']+row['immigration']-row['local_loss']-row['sample_termination']
        assert math.isclose(row['residents_end'],end,abs_tol=1e-8)
        total=row['cumulative_in_situ']+row['cumulative_immigration']
        assert row['in_situ_fraction']==(row['cumulative_in_situ']/total if total else None)
        exposure=row['residents_start']*(row['older_ma']-row['younger_ma'])
        assert row['in_situ_per_lineage_ma']==(row['in_situ']/exposure if exposure else None)
        assert row['emigration_per_source_lineage_ma']==(row['emigration']/exposure if exposure and not row['unresolved'] else None)
    from gui.regional_workflows import RegionalBatchDialog
    from PyQt5.QtWidgets import QWidget, QMessageBox
    from unittest.mock import patch
    host=QWidget()
    host.current_project=project
    batch=RegionalBatchDialog(host)
    run=next(r for r in project.runs if r.method=='Regional Assembly Batch')
    original=deepcopy(run.requested_config)
    batch.saved_batch.setCurrentIndex(batch.saved_batch.findData(run.run_id))
    batch.load_saved_batch()
    assert batch.config==original and len(project.runs)==52
    for mutation in ('missing_object','out_of_range','unknown_field','missing_model','area_separator'):
        bad=deepcopy(original)
        if mutation=='missing_object':
            bad['clades'][0]['tree_object_id']='absent'
        elif mutation=='out_of_range':
            bad['cores']=1000
        elif mutation=='missing_model':
            del bad['clades'][0]['model_config']['selected_model']
        elif mutation=='area_separator':
            for clade in bad['clades']:
                clade['area_mapping']['H']='H|Y'
            bad['regions']={'Union':['H|Y']}
        else:
            bad['unknown']=True
        try:
            batch.restore_config(bad)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid saved config accepted: '+mutation)
        assert batch.config==original
    batch.seed.setValue(7)
    with patch.object(QMessageBox,'question',return_value=QMessageBox.No):
        batch.load_saved_batch()
    assert batch.seed.value()==7
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
        batch.load_saved_batch()
    assert batch.config==original and run.requested_config==original and len(project.runs)==52
    batch.show()
    app.processEvents()
    assert batch.grab().save(str(output/'batch-restored.png'))
    batch.close()
    host.close()
    fits = []
    for run in project.runs:
        if run.method != 'biogeo-rs':
            continue
        directory = projects.resolve_relative_path(project, run.run_directory)
        snapshot = json.loads((directory / 'result.json').read_text(encoding='utf-8'))
        fits.append(dict(run_id=run.run_id, effective_parameters=snapshot['effective_parameters']))
    write_json(output / 'fit-diagnostics.json', fits)
    # Summarize totals within each replicate first; quantiles of bins cannot be added.
    from application.services.regional_assembly_statistics import quantiles
    totals = []
    for region in result['config']['regions']:
        for metric in ('in_situ', 'immigration', 'emigration', 'unresolved'):
            values = [sum(r[metric] for r in result['joint_rows'] if r['replicate'] == rep
                          and r['region'] == region and r['group'] == 'All clades')
                      for rep in range(1, 101)]
            totals.append(dict(region=region, metric=metric, quantiles=quantiles(values)))
    write_json(output / 'whole-history-totals.json', totals)
    write_json(output / 'verification.json', dict(fresh_process=True, completed_runs=52,
        model_fits=len(fits), joint_repetitions=100, pairings=1700, export_formats=['svg', 'png', 'pdf', 'csv'],
        exported_metrics=list(metrics), accounting_rows=len(result['joint_rows']), restored_batch=True))
    dialog.close()
    print(json.dumps(totals, indent=2))
    print('PASS: fresh-process read, recomputation, 52 saved runs, GUI and four export formats')


if __name__ == '__main__':
    main()
