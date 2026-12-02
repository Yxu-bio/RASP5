"""Time a real saved regional project through the Results table and chart entry points."""
import argparse
import os
import shutil
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def check_integrity(directory):
    from application.services.regional_assembly_service import RegionalAssemblyService as Service, digest
    from domain.models.regional_assembly_config import RegionalAssemblyConfig
    with TemporaryDirectory(dir=directory) as name:
        root = Path(name)
        events = root / 'example.csv'
        events.write_text('event_id,clade,group,event_kind,region,age_ma,lower_ma,upper_ma\n'
                          'e1,clade,group,immigration,R,1,0,2\n', encoding='utf-8')
        path = Service(None).analyze(None, RegionalAssemblyConfig(mode='dated_events', event_file=str(events)), root/'result')
        fingerprint = digest(path)
        original = Service.read(path)
        with patch.object(Service, 'calculate', side_effect=AssertionError('Unexpected replay')):
            assert Service.read(path, registered_sha256=fingerprint) == original
            for altered in [path, path.parent/'normalized-input.json']:
                content = altered.read_bytes()
                altered.write_bytes(content+b' ')
                try:
                    Service.read(path, registered_sha256=fingerprint)
                except ValueError:
                    pass
                else:
                    raise AssertionError('Changed bytes accepted: ' + altered.name)
                altered.write_bytes(content)
        with patch.object(Service, 'calculate', wraps=Service.calculate) as replay:
            assert Service.read(path, registered_sha256='') == original
            replay.assert_called_once()
        print('PASS replay equivalence, modified main and companion rejected, unregistered result replayed')


def check_dated_view():
    from gui.regional_assembly import RegionalAssemblyResultDialog
    rows = [dict(group='All clades', region=str(r), younger_ma=i, older_ma=i+1, metric='interval_support_in_situ',
                 median=i % 7, low=None, high=None, available=1) for r in range(24) for i in range(2000)]
    start = perf_counter()
    view = RegionalAssemblyResultDialog(dict(config=dict(mode='dated_events'), warnings=[], summary=rows), Path('unused'))
    elapsed = perf_counter()-start
    model = view.table.model()
    assert model.rowCount() == 48000 and model.columnCount() == 9
    assert model.data(model.index(47999, 5)) == str(1999 % 7)
    assert model.data(model.index(47999, 6)) == 'NA'
    print('48,000 dated-event values rows, chart and model prepared: %.3f s' % elapsed, flush=True)
    assert elapsed < 2
    view.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("result", help="Regional assembly run ID")
    parser.add_argument("workdir", type=Path)
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=True)
    for key in ('TEMP', 'TMP', 'RASP5_DATA_HOME'):
        os.environ[key] = str(args.workdir)
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.regional_assembly_service import RegionalAssemblyService as Service
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QMessageBox
    from gui.main_window import MainWindow
    check_integrity(args.workdir)
    app = boot.build_qt_application()
    check_dated_view()
    host = MainWindow()
    source = host.project_service.open(args.project)
    original = next(o for o in source.objects if o.object_type == 'regional_assembly_result' and o.generated_by_run_id == args.result)
    isolated = TemporaryDirectory(dir=args.workdir)
    copy = Path(isolated.name)
    metadata = host.project_service.MANIFEST_FILENAME
    shutil.copy2(args.project / metadata, copy / metadata)
    directory = host.project_service.resolve_object_path(source, original).parent.relative_to(args.project.resolve())
    (copy / directory).parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(args.project / directory, copy / directory)
    project = host.project_service.open(copy)
    item = project.object_by_id(original.object_id)
    host.current_project = project
    host.project_explorer.set_project(project)
    host.show()
    app.processEvents()
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(perf_counter()))
    timer.start(25)
    start = perf_counter()
    host.regional_assembly.open_workspace()
    print("Regional menu: %.3f s" % (perf_counter()-start), flush=True)
    errors = []
    with patch.object(Service, 'calculate', side_effect=AssertionError('Viewing must not replay the analysis')), \
         patch.object(QMessageBox, 'critical', side_effect=lambda *parts: errors.append(parts[-1])), \
         patch.object(host.project_service, 'save', side_effect=AssertionError('Opening must not write the project')):
        start = perf_counter()
        ticks.append(start)
        host.workspace.show_run(args.result)
        host._activate_project_object(item.object_id)
        clicked = perf_counter()
        while not errors and perf_counter()-start < 30:
            app.processEvents()
            if host.regional_assembly.dialogs and not host.workspace.result_text.loading and not host.regional_assembly_worker:
                break
            sleep(.005)
        ticks.append(perf_counter())
        assert not errors, errors
        assert host.regional_assembly.dialogs and not host.workspace.result_text.loading
        viewer = host.regional_assembly.dialogs[0]
        assert viewer.isVisible() and viewer.selected and host.workspace.result_text.model.rowCount() == len(viewer.result['summary'])
        gap = max(b-a for a, b in zip(ticks, ticks[1:]))
        print("Select + click: %.3f s; table and figure ready: %.3f s; longest GUI heartbeat gap: %.3f s" %
              (clicked-start, ticks[-1]-start, gap))
        assert gap < 2, "Qt event loop stalled"
        assert ticks[-1]-start < 10, "Slow registered regional result"
        viewer.close()
    timer.stop()
    host.regional_assembly.workspace.close()
    isolated.cleanup()


if __name__ == '__main__':
    main()
