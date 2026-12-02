"""Regional facets and display transformations: exact arithmetic plus real saved histories."""
import argparse
from copy import deepcopy
import csv
from pathlib import Path
import os
import sys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--result', type=Path, required=True)
    p.add_argument('--workdir', type=Path, required=True)
    args = p.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=True)
    runtime = args.workdir/'runtime'
    runtime.mkdir(exist_ok=True)
    os.environ['TEMP'] = os.environ['TMP'] = os.environ['RASP5_DATA_HOME'] = str(runtime.resolve())
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.regional_assembly_service import read_json, write_json, digest
    from application.services.regional_plot_data import RegionalPlotData, RATE_NAMES
    checks = []
    def passed(message):
        checks.append(message)
        print('PASS '+message, flush=True)
    fixture = dict(config=dict(replicates=2), joint_rows=[])
    for replicate in (1, 2):
        for young, residents, events in ((2, 0, 0), (1, 1, 2), (0, 9, 9)):
            fixture['joint_rows'].append(dict(group='All clades', region='A', replicate=replicate,
                younger_ma=young, older_ma=young+1, residents_start=residents, in_situ=events,
                immigration=events, emigration=events, unresolved=int(replicate == 2 and young == 1),
                cumulative_in_situ=0 if young == 2 else 2 if young == 1 else 11))
    raw = deepcopy(fixture)
    data = RegionalPlotData(fixture)
    values = data.summarize('All clades', RATE_NAMES, 2)
    now = {r['metric']: r for r in values if r['younger_ma'] == 0}
    assert now[RATE_NAMES[0]]['median'] == 1.1  # 11 events / 10 resident-Ma, not mean(2, 1).
    assert now[RATE_NAMES[1]]['median'] == 1.1
    assert now[RATE_NAMES[2]]['available'] == 1 and now[RATE_NAMES[2]]['low_support']
    assert all(r['median'] is None for r in values if r['younger_ma'] == 2)
    cumulative = data.crop(data.summarize('All clades', ('cumulative_in_situ',), 10), 1)
    assert cumulative[0]['median'] == 11 and cumulative[-1]['median'] == 2
    assert fixture == raw
    passed('Per-history pooled exposure, missing windows, unresolved outgoing routes, weak cells, cumulative crop and immutable input')
    result = read_json(args.result)
    before = digest(args.result)
    data = RegionalPlotData(result)
    metrics = tuple(dict.fromkeys(r['metric'] for r in result['summary']))
    derived = data.summarize('All clades', metrics, 1, 90, 80)
    original = {(r['region'], r['younger_ma'], r['metric']): r for r in result['summary'] if r['group'] == 'All clades'}
    import math
    for row in derived:
        old = original[(row['region'], row['younger_ma'], row['metric'])]
        for key in ('median', 'low', 'high', 'available'):
            assert row[key] == old[key] or (row[key] is not None and old[key] is not None and math.isclose(row[key], old[key], abs_tol=1e-12)), (key, row, old)
    passed('Every unsmoothed existing metric agrees with the saved THH summaries')
    narrow = data.summarize('All clades', ('in_situ_per_lineage_ma',), 1, 50)
    wide = data.summarize('All clades', ('in_situ_per_lineage_ma',), 1, 90)
    assert all(a['median'] == b['median'] and (a['low'] is None or a['low'] >= b['low'] and a['high'] <= b['high']) for a, b in zip(narrow, wide))
    passed('50% and 90% bands use per-history quantiles, with unchanged medians')
    app = boot.build_qt_application()
    from PyQt5.QtCore import QCoreApplication, QEvent, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtGui import QFontDatabase, QFont, QImage
    from gui.regional_assembly import RegionalAssemblyResultDialog
    for name in ('segoeui.ttf', 'arial.ttf', 'arialbd.ttf'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+name)
    app.setFont(QFont('Segoe UI', 10))
    dialog = RegionalAssemblyResultDialog(result, args.result)
    dialog.show()
    app.processEvents()
    assert dialog.height() <= 800, dialog.size()
    QTest.qWait(250)
    assert dialog.metric.currentData() == 'residents_end' and dialog.oldest.value() == 40
    assert not dialog.settings_panel.isVisible() and not dialog.measure_selector.quantity.isVisible()
    assert dialog.preview.view.height() > dialog.height() * .65
    chart_rect = dialog.preview.chart.sceneBoundingRect()
    assert abs(chart_rect.width()-dialog.svg_size.width()) < .01
    assert abs(chart_rect.height()-dialog.svg_size.height()) < .01
    assert {r['metric'] for r in dialog.selected} == {'residents_end'}
    assert dialog.grab().save(str(args.workdir/'resident-entry.png'))
    selector = dialog.measure_selector
    selector.question.setCurrentIndex(selector.question.findData('accounting'))
    assert selector.quantity.isVisible() and not dialog.settings_panel.isVisible()
    dialog.region.setCurrentIndex(dialog.region.findData('Hengduan'))
    assert {r['region'] for r in dialog.selected} == {'Hengduan'}
    dialog.region.setCurrentIndex(0)
    selector.question.setCurrentIndex(selector.question.findData('assembly'))
    assert dialog.view_mode.currentData() == 'processes'
    assert dialog.process_measure.currentData() == 'events'
    QTest.qWait(150)
    assert len({r['metric'] for r in dialog.selected}) == 3
    before_rows = deepcopy(dialog.selected)
    key = dialog.preview.keys['Immigration']
    pos = dialog.preview.view.mapFromScene(key.sceneBoundingRect().center())
    QTest.mouseClick(dialog.preview.view.viewport(), Qt.LeftButton, pos=pos)
    assert dialog.focus_series == 'Immigration' and dialog.selected == before_rows
    assert b'Group: All clades' in dialog.svg
    assert 'enters a region' in dialog.preview.explanation.text()
    assert dialog.grab().save(str(args.workdir/'process-focus.png'))
    dialog.export_to(args.workdir/'focused.svg', 'svg')
    assert read_json(args.workdir/'focused.svg.view.json')['highlighted_series'] == 'Immigration'
    QTest.keyClick(key.widget(), Qt.Key_Space)
    assert dialog.focus_series is None
    dialog.settings_toggle.click()
    assert selector.summary.isVisible() and not dialog.support.isVisible()
    dialog.advanced.click()
    assert dialog.support.isVisible()
    dialog.settings_toggle.click()
    for ext in ('svg', 'pdf', 'png', 'csv'):
        target = args.workdir/('default-processes.'+ext)
        dialog.export_to(target, ext)
        assert target.stat().st_size > 100
        assert read_json(Path(str(target)+'.view.json'))['source_sha256'] == before
    with (args.workdir/'default-processes.csv').open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(dialog.selected) and 'low_support' in rows[0]
    image = QImage(str(args.workdir/'default-processes.png'))
    assert not image.isNull()
    colors = {image.pixel(x, y) for x in range(0, image.width(), 5) for y in range(0, image.height(), 5)}
    assert len(colors) > 40
    assert dialog.grab().save(str(args.workdir/'window-default.png'))
    passed('Real entry chart, four process panels, pointer and keyboard legend focus; SVG/PDF/PNG/CSV with settings')
    dialog.smooth.setCurrentIndex(dialog.smooth.findData(2))
    dialog.band.setCurrentIndex(dialog.band.findData(50))
    dialog.export_to(args.workdir/'smoothed-processes.png', 'png')
    dialog.process_measure.setCurrentIndex(dialog.process_measure.findData('cumulative'))
    assert not dialog.smooth.isEnabled() and dialog.view_settings['smoothing_bins'] == 1
    dialog.scale_mode.setCurrentText('Log10')
    dialog.export_to(args.workdir/'cumulative-log.png', 'png')
    assert 'nonpositive' in dialog.view_settings['definitions']
    dialog.view_mode.setCurrentIndex(dialog.view_mode.findData('regions'))
    dialog.metric.setCurrentIndex(dialog.metric.findData('in_situ_fraction'))
    dialog.scale_mode.setCurrentText('Linear')
    dialog.oldest.setValue(92)
    weak = [r for r in dialog.selected if r['region'] == 'Hengduan' and r['younger_ma'] == 91]
    assert weak[0]['available'] == 3 and weak[0]['low_support']
    dialog.export_to(args.workdir/'fraction-full-span.png', 'png')
    dialog.resize(1000, 750)
    app.processEvents()
    assert dialog.width() <= 1000 and dialog.height() <= 750, dialog.size()
    assert dialog.grab().save(str(args.workdir/'window-1000.png'))
    dialog.metric.setCurrentIndex(dialog.metric.findData('in_situ_per_lineage_ma'))
    dialog.oldest.setValue(.1)
    assert not dialog.selected and b'No time-bin values' in dialog.svg
    try:
        dialog.export_to(args.result.parent/'forbidden.svg', 'svg')
    except ValueError:
        pass
    else:
        raise AssertionError('Export overwrote saved analysis directory')
    assert digest(args.result) == before
    passed('Controls update figures; cumulative smoothing disabled; Log10 disclosed; 3/100 cell flagged; original result protected')
    dialog.close()
    dialog.deleteLater()
    dated = dict(config=dict(mode='dated_events'), warnings=[], summary=[dict(group='All clades', region='A',
        younger_ma=0, older_ma=1, metric='interval_support_in_situ', median=1., low=None, high=None, available=1)])
    legacy_dialog = RegionalAssemblyResultDialog(dated, args.result)
    legacy_dialog.export_to(args.workdir/'dated-unchanged.csv', 'csv')
    assert legacy_dialog.selected == dated['summary'] and not legacy_dialog.history_view
    assert legacy_dialog.measure_selector.question.findData('diversity') < 0
    assert read_json(args.workdir/'dated-unchanged.csv.view.json')['metrics'] == ['interval_support_in_situ']
    legacy_dialog.deleteLater()
    mixed = dict(dated, config=dict(mode='dated_events', smoothing_bins=5), summary=dated['summary'] + [
        dict(dated['summary'][0], metric=m, group=g) for m in ('immigration', 'interval_support_immigration', 'in_situ', 'unresolved') for g in ('All clades', 'Subset')])
    dated_explorer = RegionalAssemblyResultDialog(mixed, args.result)
    dated_explorer.show()
    app.processEvents()
    dates = dated_explorer.measure_selector
    assert dates.quantity.isVisible() and not dates.summary.isVisible()
    dates.quantity.setCurrentIndex(dates.quantity.findData('immigration'))
    assert {r['metric'] for r in dated_explorer.selected} == {'interval_support_immigration'}
    assert '5-bin centered mean' in dated_explorer.chart_options['note'] and 'across 5 bins' in dates.definition.text()
    assert 'not inferred from a tree' in dates.definition.text()
    dated_explorer.group.setCurrentText('Subset')
    assert {r['group'] for r in dated_explorer.selected} == {'Subset'}
    assert 'Subset' in dated_explorer.chart_options['title']
    dates.question.setCurrentIndex(dates.question.findData('diagnostics'))
    assert not dated_explorer.settings_toggle.isVisible()
    dated_explorer.close()
    dated_explorer.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    passed('Dated-event plots and CSV remain on their original calculation/display path')
    write_json(args.workdir/'report.json', dict(status='passed', checks=checks, source_sha256=before))


if __name__ == '__main__':
    main()
