"""Stable state identity colors across actual saved engines, views and figures."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workdir', type=Path, required=True)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--trait-projects', type=Path, nargs='*', default=[])
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    os.environ['TEMP'] = os.environ['TMP'] = os.environ['RASP5_DATA_HOME'] = str(work)
    os.environ['QT_QPA_PLATFORM'] = 'windows'
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import Qt, QEvent, QObject
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QWidget, QApplication
    from domain.services.comparison_palette import apply_comparison_palette, categorical_color, range_color
    from domain.services.range_state_color_mapper import RangeStateColorMapper
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    sys.excepthook = sys.__excepthook__
    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    app.installEventFilter(hidden)
    checks = []
    def passed(message):
        print('PASS ' + message, flush=True)
        checks.append(message)
        (work/'report.json').write_text(json.dumps({'checks': checks}, indent=2), encoding='utf-8')
    def science(result):
        return [(key, deepcopy(getattr(node, 'pie_labels', [])), deepcopy(getattr(node, 'pie_percents', [])))
                for key, node in result.node_results.items()]
    areas = ['A','B','C','D']
    assert range_color('AB', areas) == range_color('B+A', list(reversed(areas)))
    assert range_color('AB', areas) != range_color('A', areas)
    assert range_color('EMPTY', areas) == '#ffffff'
    assert range_color('?', areas) == '#000000'
    assert categorical_color('0') != '#ffffff'
    assert len({categorical_color(s) for s in ('0','1','A','B')}) == 4
    assert range_color('East_West', ['East','West']) == range_color('West+East', ['West','East'])
    first = SimpleNamespace(state_order=['0','1','2'], state_colors={'0':'#ffffff'},
        node_results={1: SimpleNamespace(pie_labels=['0','1'], pie_percents=[20.,80.])})
    second = SimpleNamespace(state_order=['2','1'], node_results={1: SimpleNamespace(pie_labels=['1','2'], pie_percents=[60.,40.])})
    apply_comparison_palette(first)
    apply_comparison_palette(second)
    assert first.state_colors['1'] == second.state_colors['1']
    first.state_colors['1'] = '#123456'
    apply_comparison_palette(first)
    assert first.state_colors['1'] == '#123456'
    continuous = type('ContinuousTraitResult', (), {})()
    continuous.state_colors = {'1': '#abcdef'}
    apply_comparison_palette(continuous)
    assert continuous.state_colors == {'1': '#abcdef'}
    passed('Identity-based colors survive subset/order changes, geographic aliases, null states; trait zero stays a state; continuous scales unchanged')

    from gui.main_window import MainWindow
    from ete3.treeview import qt4_render
    from unittest.mock import patch
    host = MainWindow()
    shutil.copytree(str(args.project), str(work/'project'))
    project = host.project_service.open(work/'project')
    host._set_current_project(project, restore=False)
    sources = [item for item in project.objects if item.object_type == 'reconstruction_result']
    fingerprints = {item.object_id: hashlib.sha256(host.project_service.resolve_object_path(project, item).read_bytes()).hexdigest()
                    for item in sources}
    shared = {}
    mappings = {}
    for index, source in enumerate(sources):
        assert host._restore_project_reconstruction_result(source)
        context = host._active_project_reconstruction_context()
        result = context['result']
        before = science(result)
        order = list(result.state_order)
        host.open_result_window()
        window = host.current_result_window
        window.resize(1200, 800)
        QTest.qWait(30)
        colors = window._display_state_colors()
        mappings[source.name] = colors
        for state, color in colors.items():
            if state in shared:
                assert shared[state] == color, (source.name, state, shared[state], color)
            shared[state] = color
        for node in result.node_results.values():
            assert window.renderer.adapter._display_pie_colors(node) == [colors[s] for s in node.pie_labels]
        for mode in ('composition', 'biogeobears', 'independent'):
            window.range_color_combo.setCurrentIndex(window.range_color_combo.findData(mode))
            assert window._display_state_colors()['A'] == RangeStateColorMapper.AREA_PALETTE[0]
        assert science(result) == before and result.state_order == order
        if index < 4:
            window._add_canvas_legend()
            window.tree_panel.fit_to_view()
            QTest.qWait(180)
            assert not window.tree_panel.tree_widget.scene().sceneRect().isEmpty()
            assert window.grab().save(str(work/('method-%02d.png' % index)))
            window.renderer.export_tree_svg(str(work/('method-%02d.svg' % index)))
            svg = (work/('method-%02d.svg' % index)).read_text(encoding='utf-8')
            assert 'State legend' in svg and '#e41a1c' in svg
        window.mark_figure_clean()
        window.close()
    (work/'method-palettes.json').write_text(json.dumps(mappings, indent=2), encoding='utf-8')
    passed('%s actual saved geographic results share colors across DIVA, DEC, R/Rust BGB and tree-set engines; probabilities/order unchanged' % len(sources))

    source = next(item for item in sources if item.metadata.get('method') == 'DEC')
    assert host._restore_project_reconstruction_result(source)
    host.open_result_window()
    window = host.current_result_window
    window._on_state_color_changed('AB', '#123456')
    with patch.object(qt4_render, 'render', wraps=qt4_render.render) as draws:
        host._update_result_window(activate=True)
        assert draws.call_count == 1, ('refresh edited tree', draws.call_count)
    assert window.has_unsaved_figure()
    assert window._display_state_colors()['AB'] == '#123456'
    window._save_to_project()
    assert not window.has_unsaved_figure()
    saved = [item for item in project.objects if item.object_type == 'tree_figure'][-1]
    fresh = host.project_service.open(project.root_path)
    host._set_current_project(fresh, restore=False)
    with patch.object(qt4_render, 'render', wraps=qt4_render.render) as draws:
        host._open_project_tree_figure(fresh.object_by_id(saved.object_id))
        assert draws.call_count == 1, ('open saved tree figure', draws.call_count)
    assert not host.current_result_window.has_unsaved_figure()
    assert host.current_result_window._display_state_colors()['AB'] == '#123456'
    restored = host.current_result_window.current_result
    node = next(n for n in restored.node_results.values() if 'AB' in n.pie_labels)
    assert host.current_result_window.renderer.adapter._display_pie_colors(node)[node.pie_labels.index('AB')] == '#123456'
    host.current_result_window.mark_figure_clean()
    host.current_result_window.close()
    assert host._restore_project_reconstruction_result(fresh.object_by_id(source.object_id))
    host.open_result_window()
    assert host.current_result_window._display_state_colors()['AB'] == shared['AB']
    host.current_result_window.close()
    for item in sources:
        assert fingerprints[item.object_id] == hashlib.sha256(host.project_service.resolve_object_path(project, item).read_bytes()).hexdigest()
    passed('Manual colors survive redraw/save/project reopen; a fresh analysis view uses consistent defaults; original result files retain their hashes')
    for number, folder in enumerate(args.trait_projects):
        target = work/('traits-%s' % number)
        shutil.copytree(str(folder), str(target))
        trait_project = host.project_service.open(target)
        host._set_current_project(trait_project, restore=False)
        count = 0
        for item in trait_project.objects:
            if item.object_type != 'trait_result':
                continue
            assert host._restore_project_reconstruction_result(item)
            result = host._active_project_reconstruction_context()['result']
            if type(result).__name__ == 'ContinuousTraitResult' or not result.node_results:
                continue
            before = science(result)
            host.open_result_window()
            window = host.current_result_window
            for state in result.state_order:
                assert result.state_colors[state] == categorical_color(state)
            for node in result.node_results.values():
                assert window.renderer.adapter._display_pie_colors(node) == [result.state_colors[s] for s in node.pie_labels]
            assert before == science(result)
            window.close()
            count += 1
        assert count
        passed('%s actual discrete-trait fits retain node probabilities and use identity-based state colors: %s' % (count, folder.parent.name))
    host.close()
    (work/'report.json').write_text(json.dumps({'status':'passed','checks':checks}, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
