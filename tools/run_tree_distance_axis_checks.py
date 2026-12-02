"""Windows checks for tree coordinates, live display age, and direct label editing."""
import argparse
from copy import deepcopy
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workdir', type=Path, required=True)
    parser.add_argument('--scale', default='1')
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    os.environ['TEMP'] = os.environ['TMP'] = os.environ['RASP5_DATA_HOME'] = str(work)
    os.environ['QT_QPA_PLATFORM'] = 'windows'
    os.environ['QT_SCALE_FACTOR'] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QWidget
    from gui.dialogs.result_view_window import ResultViewWindow
    from tools.run_large_tree_rendering_checks import build_continuous_result, build_diva_result, validate_export
    from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    from infrastructure.tree.ete_adapter import ETEAdapter
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = boot.build_qt_application()
    errors = []
    def report_exception(kind, error, tb):
        message = ''.join(traceback.format_exception(kind, error, tb))
        errors.append(message)
        (work/'failure.log').write_text(message, encoding='utf-8')
        print(message, file=sys.__stderr__, flush=True)
    sys.excepthook = report_exception
    app.setQuitOnLastWindowClosed(False)

    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = Hidden(app)
    app.installEventFilter(hidden)

    def make(text, continuous=False, with_result=True, unit="unknown"):
        source = ETEAdapter()
        source.load_newick(text)
        tree = source.get_tree()
        tree._rasp_branch_unit = unit
        renderer = ContinuousTraitResultRenderer() if continuous else DivaResultRenderer()
        renderer.set_tree(tree)
        result = None
        if with_result:
            result = build_continuous_result(tree) if continuous else build_diva_result(tree)
            renderer.set_result(result)
        window = ResultViewWindow()
        window.set_project_source('test' if with_result else '')
        window.set_renderer(renderer)
        window.set_result(result)
        window.resize(1000, 680)
        window.show()
        QTest.qWait(80)
        return window, renderer.adapter, tree

    def axis(adapter):
        return getattr(adapter.layout_root(), '_rasp_distance_axis', None)

    def check_coordinates(adapter):
        length_axis = axis(adapter)
        root = adapter.layout_root()
        for node, item in adapter._scene.n2i.items():
            depth = adapter.tree.get_distance(node)
            expected = length_axis.x() + length_axis.width * depth / length_axis.span
            actual = item.content.mapToItem(root, item.branch_length, item.center).x()
            assert abs(actual - expected) < 1e-8, (node.name, actual, expected)
            marker = item.mapped_items[0]
            if marker is not None:
                assert abs(marker.mapToItem(root, marker.boundingRect().center()).x() - actual) < 1e-8
        bounds = length_axis.mapRectToScene(length_axis.boundingRect())
        assert adapter._scene.sceneRect().contains(bounds)

    text = "((Alpha:1.5,Beta:3.5):0.5,(Gamma:0,Delta:2):1):0.25;"
    view, adapter, tree = make(text, unit="Ma")
    lengths = [(n.name, n.dist) for n in tree.traverse()]
    probs = deepcopy([node.pie_percents for node in view.current_result.node_results.values()])
    assert axis(adapter).span == 4
    assert axis(adapter).ticks()[0][1] == 4 and axis(adapter).ticks()[-1][1] == 0
    view.branch_mode_actions["phylogram"].trigger()
    assert [t[1] for t in (axis(adapter).ticks()[0], axis(adapter).ticks()[-1])] == [0, 4]
    check_coordinates(adapter)
    view.branch_mode_actions["chronogram"].trigger()
    check_coordinates(adapter)
    assert view.grab().save(str(work/'original-axis.png'))
    time_panel = view.node_info_panel.time_panel
    panel = view.node_info_panel
    assert [panel.top_tabs.tabText(i) for i in range(panel.top_tabs.count())] == ["Tree", "Nodes", "Info"]
    assert panel.legacy_event_summary.isHidden() and not panel.time_dialog.isVisible()
    time_data = {'root_age': 2.0, 'area_names': ['A'], 'events': [
        {'clade_key': 'Alpha|Beta', 'node_age': 2.0, 'dispersal': 1, 'vicariance': 2, 'extinction': 3,
         'area_probabilities': {'A': 1.0}},
    ]}
    view.current_result.heuristic_time_data = deepcopy(time_data)
    panel.set_standard_result("DIVA", view.current_result, panel.current_node_payloads)
    panel.top_tabs.setCurrentWidget(panel.info_tab)
    panel.info_tabs.setCurrentWidget(panel.info_overview_page)
    QTest.qWait(60)
    assert panel.legacy_event_summary.isVisible() and panel.legacy_time_button.isVisible()
    assert panel.legacy_event_counts.text() == "Dispersal: 1  |  Vicariance: 2  |  Local extinction: 3"
    assert view.grab().save(str(work/'legacy-event-overview.png'))
    panel.legacy_time_button.click()
    QTest.qWait(60)
    assert panel.time_dialog.isVisible() and not panel.time_dialog.isModal()
    view._set_selected_clade("Alpha|Beta", toggle=False)
    assert time_panel.selected_clade_key == "Alpha|Beta"
    assert panel.time_dialog.grab().save(str(work/'legacy-time-curves.png'))
    panel.time_dialog.resize(600, 660)
    QTest.qWait(60)
    viewport = time_panel.controls_panel
    for control in (time_panel.mode_combo, time_panel.unit_time_spin, time_panel.y_spacing_spin,
                    time_panel.parent_event_check, time_panel.show_legend_check):
        corner = control.mapTo(viewport, control.rect().bottomRight())
        assert viewport.rect().contains(corner), (control.objectName() or control.metaObject().className(), corner, viewport.rect())
    panel.time_dialog.resize(940, 660)
    assert time_panel.values_table.rowCount() > 0
    time_panel.mode_combo.setCurrentIndex(time_panel.mode_combo.findData("area"))
    assert any("A" in row["values"] for row in time_panel.current_rows)
    panel.time_dialog.close()
    panel.legacy_time_button.click()
    assert panel.time_dialog.isVisible() and time_panel.mode_combo.currentData() == "area"
    time_panel.mode_combo.setCurrentIndex(time_panel.mode_combo.findData("event"))
    panel.top_tabs.setCurrentWidget(panel.appearance_tab)
    view.appearance_pages.setCurrentWidget(view.appearance_scale_page)
    assert view.tree_root_age.isVisible() and view.tree_root_age.isEnabled()
    original_axis = axis(adapter)
    original_scene = adapter._scene
    weights = [row['values'] for row in time_panel.current_rows]
    with patch.object(time_panel, '_calculate_rows', side_effect=AssertionError('Rescaling must not recompute events')):
        QTest.keyClicks(view.tree_root_age, '23.5')
        QTest.keyClick(view.tree_root_age, Qt.Key_Return)
    assert axis(adapter) is original_axis and adapter._scene is original_scene
    assert axis(adapter).ticks()[0][1] == 23.5
    assert axis(adapter).ticks()[-1][1] == 19.5
    assert not panel.legacy_time_button.isEnabled() and not panel.time_dialog.isVisible()
    assert [row['values'] for row in time_panel.current_rows] == weights
    assert view.current_result.heuristic_time_data == time_data
    assert view.has_unsaved_figure()
    QTest.qWait(100)
    assert view.grab().save(str(work/'scaled-axis-with-event-data.png'))
    view.current_result.heuristic_time_data = {}
    view.current_result.time_summary_text = "Saved time summary without a curve"
    panel.set_standard_result("DIVA", view.current_result, panel.current_node_payloads)
    assert not panel.time_dialog.isVisible() and panel.legacy_time_button.isHidden()
    assert view.current_result.time_summary_text in panel.info_raw_text.toPlainText()
    QTest.qWait(100)
    assert view.grab().save(str(work/'scaled-axis-scale-page.png'))
    for extension in ('png', 'svg', 'pdf'):
        path = work/('tree.' + extension)
        getattr(adapter, 'export_' + extension)(str(path))
        validate_export(path, extension)
    svg = (work/'tree.svg').read_text(encoding='utf-8')
    assert '>23.5</text>' in svg and 'Age (Ma)' in svg
    saved = deepcopy(view.figure_payload())
    assert saved['controls']['display_root_age'] == 23.5
    for invalid in ('nan', '-4', '1e300', 'bad'):
        view.tree_root_age.setText(invalid)
        QTest.keyClick(view.tree_root_age, Qt.Key_Return)
        assert axis(adapter).root_age == 23.5 and 'must be finite' in view.tree_time_status.text()
    view.tree_root_age.clear()
    QTest.keyClick(view.tree_root_age, Qt.Key_Return)
    assert axis(adapter).root_age is None and axis(adapter).ticks()[0][1] == 4
    view.apply_figure_payload(saved)
    assert not view.has_unsaved_figure() and axis(adapter).root_age == 23.5
    view.branch_mode_actions["cladogram"].trigger()
    assert axis(adapter) is None
    view.branch_mode_actions["chronogram"].trigger()
    assert axis(adapter).root_age == 23.5
    view.circular_tree_action.trigger()
    assert axis(adapter).duration_bar and axis(adapter).unit == "Ma"
    view.circular_tree_action.trigger()
    assert axis(adapter).root_age == 23.5
    check_coordinates(adapter)
    del saved['controls']['display_root_age']
    saved['viewport'] = dict(transform=[5, 0, 0, 5, 0, 0], center=[.5, .5])
    view.apply_figure_payload(saved)
    QTest.qWait(120)
    assert axis(adapter).root_age is None
    assert time_panel.display_root_age is None
    viewport = view.tree_panel.tree_widget.viewport()
    visible = view.tree_panel.tree_widget.mapToScene(viewport.rect()).boundingRect()
    assert visible.contains(axis(adapter).sceneBoundingRect())
    assert [(n.name, n.dist) for n in tree.traverse()] == lengths
    assert [node.pie_percents for node in view.current_result.node_results.values()] == probs
    view.show_tree_settings(view.appearance_labels_page)
    assert view.layout_editor.editing and view.layout_editor.isVisible()
    QTest.qWait(110)
    assert view.grab().save(str(work/'labels.png'))
    view.node_info_panel.top_tabs.setCurrentWidget(view.node_info_panel.list_tab)
    assert not view.layout_editor.editing
    view.current_result.heuristic_time_data = deepcopy(time_data)
    panel.set_standard_result("DIVA", view.current_result, panel.current_node_payloads)
    panel._open_time_curves()
    assert panel.time_dialog.isVisible()
    view.close()
    assert not panel.time_dialog.isVisible()
    view.deleteLater()
    print('PASS: Legacy overview, modeless Event/Area dialog, Scale page, exports and figure restore', file=sys.__stdout__, flush=True)

    for source in ("(A,B);", "((A:1,B:1),C:2);", "('A: name':1,'B name');", "(A:0,B:0);", "(A:-1,B:2);"):
        view, adapter, _ = make(source, with_result=False)
        assert axis(adapter) is None and not view.tree_root_age.isEnabled(), source
        view.close()
        view.deleteLater()
    for continuous, with_result in ((True, True), (False, False)):
        view, adapter, _ = make(text, continuous, with_result)
        assert axis(adapter).span == 4
        check_coordinates(adapter)
        view.close()
        view.deleteLater()
    large = '(' + ','.join('Taxon%d:1' % i for i in range(500)) + ');'
    view, adapter, _ = make(large, with_result=False)
    assert view.circular_tree_action.isChecked() and axis(adapter).duration_bar
    assert not view.branch_mode_actions["chronogram"].isEnabled()
    view.close()
    view.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not errors, errors
    print('PASS: Missing/mixed/zero/negative lengths do not get a scale; raw and continuous trees align with the axis', file=sys.__stdout__, flush=True)


if __name__ == '__main__':
    main()
