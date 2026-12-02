"""Check branch-time accounting, tree view switching, saved pins and optional real BSM data."""
import argparse
import os
from pathlib import Path
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--plant-project", type=Path)
    parser.add_argument("--clade", default="Chesneya")
    parser.add_argument("--r-strata-project", type=Path)
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = os.environ["TEMP"] = os.environ["RASP5_DATA_HOME"] = str(args.workdir)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import Qt, QEvent
    from ete3 import Tree, faces
    from application.services.analysis_link_service import AnalysisLinkService
    from application.services.bsm_branch_occupancy import Residence, read_occupancy, linked_histories
    from gui.dialogs.result_view_window import ResultViewWindow
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    from tools.run_large_tree_rendering_checks import build_diva_result

    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    for n in (149, 150):
        renderer = DivaResultRenderer()
        tree = Tree()
        tree.populate(n)
        renderer.set_tree(tree)
        assert renderer.is_large_tree() == (n == 150)
        renderer.set_display_profile("auto")
        assert renderer.adapter._use_overview_profile() == (n == 150)
        for mode in ("detailed", "overview"):
            renderer.set_display_profile(mode)
            assert renderer.adapter._use_overview_profile() == (mode == "overview")
    tree = Tree("((x:1,y:0):1,z:2);", format=1)
    graph = AnalysisLinkService.tree_graph(tree)
    residence = Residence(graph, ["A", "B"])
    for key, length in residence.lengths.items():
        residence.add(key, length/2, ["A"])
        residence.add(key, length/2, ["A", "B"])
        residence.add(key, length, ["B"])
    data = residence.finish(2)
    assert data["edges"]["x|y"] == [.5, .75] and data["edges"]["y"] is None
    print("PASS: 149/150 defaults, manual overrides, two-map joint-area and zero-length accounting")
    renderer = DivaResultRenderer()
    renderer.set_tree(tree)
    result = build_diva_result(tree)
    renderer.set_result(result)
    window = ResultViewWindow()
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.set_project_source("fit")
    window.set_renderer(renderer)
    window.set_result(result)
    window.set_occupancy_sources([("maps", "Test histories")], lambda identity, report: data)
    window.show()
    app.processEvents()
    combo = window.tree_detail_combo
    change = lambda mode: combo.setCurrentIndex(combo.findData(mode))
    change("occupancy")
    adapter = renderer.adapter
    assert adapter.branch_occupancy == data and adapter.get_display_profile() == "occupancy"
    key = "x|y"
    leaf = tree & "x"
    previous_weights = data["edges"]["x"]
    def branch_color(weights):
        data["edges"]["x"] = weights
        adapter._occupancy_branch(leaf)
        return leaf.img_style["hz_line_color"]
    assert branch_color([1, 1]) != branch_color([0, 1])
    data["edges"]["x"] = previous_weights
    renderer.apply_leaf_states({"x": "AB"}, {"AB": "#333333"})
    assert ("Tip: AB", ["#333333"]) in window._tree_legend_data()[0]
    data["refit"] = True
    assert "refitted" in window._tree_legend_data()[1]
    data["refit"] = False
    def pies():
        with patch.object(faces, "add_face_to_node") as draw:
            adapter._layout_internal_node(tree.get_common_ancestor(["x", "y"]), result.get_node_result(key))
            return draw.call_count
    window._set_selected_clade(key, toggle=False)
    assert window.pin_pie_action.isEnabled() and pies() == 0
    window.pin_pie_action.trigger()
    assert pies() == 1
    change("overview")
    change("selected")
    assert pies() == 1
    change("occupancy")
    saved = window.figure_payload()
    assert saved["controls"]["occupancy_source"] == "maps"
    window.pin_pie_action.trigger()
    assert pies() == 0
    change("detailed")
    window.apply_figure_payload(saved)
    assert pies() == 1 and adapter.get_display_profile() == "occupancy"
    from copy import deepcopy
    legacy = deepcopy(saved)
    legacy["controls"]["detail"] = "auto"
    del legacy["controls"]["auto_overview_from"]
    with patch.object(renderer, "get_leaf_count", return_value=200), patch.object(renderer, "is_large_tree", return_value=True):
        window.apply_figure_payload(legacy)
        assert adapter.get_display_profile() == "detailed"
    window.apply_figure_payload(saved)
    from PyQt5.QtCore import QLineF
    from PyQt5.QtTest import QTest
    def diameter():
        pie = next(i for i, k in adapter.layout_root()._rasp_layout_pies if k == key)
        items = pie.childItems()
        while items:
            item = items.pop()
            if hasattr(item, "percents") and hasattr(item, "rect"):
                r = item.rect()
                return QLineF(item.mapToScene(r.topLeft()), item.mapToScene(r.topRight())).length()
            items.extend(item.childItems())
        raise AssertionError("Could not measure rendered pie")
    window.layout_editor.default_size.setValue(110)
    QTest.qWait(30)
    initial_zoom = window.tree_panel.tree_widget.transform().m11()
    for mode in ("detailed", "overview", "selected", "occupancy"):
        change(mode)
        assert abs(diameter() - 26.4) < 1e-7, (mode, diameter())
        QTest.qWait(20)
        assert abs(window.tree_panel.tree_widget.transform().m11() - initial_zoom) < 1e-7
    change("overview")
    window._set_selected_clade("", toggle=False)
    assert abs(diameter() - 26.4) < 1e-7
    change("occupancy")
    print("PASS: rendered pie diameter is 26.4 units at 110% across profiles; zoom is retained")
    legacy = deepcopy(saved)
    legacy["controls"].update(detail="overview")
    legacy["controls"].pop("pie_diameter_basis")
    legacy["tree_layout"].pop("automatic_pie_size", None)
    legacy["tree_layout"].update(pie_scale=1.1, node_pie_scales={})
    legacy["selected_clade_key"] = key
    window.apply_figure_payload(legacy)
    assert abs(diameter() - 17.6) < 1e-7
    assert abs(adapter.tree_layout()["pie_scale"] * 24 - 6.6) < 1e-7
    legacy["controls"].pop("node_symbol_mode", None)
    legacy["controls"].pop("auto_overview_from", None)
    window.apply_figure_payload(legacy)
    assert abs(adapter.tree_layout()["pie_scale"] * 24 - 3.3) < 1e-7
    legacy["controls"]["range_color_mode"] = "biogeobears"
    window.apply_figure_payload(legacy)
    assert abs(adapter.tree_layout()["pie_scale"] * 24 - 6.6) < 1e-7
    window.apply_figure_payload(saved)
    for circular in (False, True):
        renderer.set_circular_enabled(circular)
        window.refresh_view()
        node = tree.get_common_ancestor(["x", "y"])
        strokes = adapter._scene.n2i[node].vt_line._rasp_child_strokes
        assert [pen.color().name() for pen, _ in strokes] == [c.img_style["hz_line_color"] for c in node.children]
        assert strokes[0][0].color() != strokes[1][0].color()
        ends = [(path.pointAtPercent(0), path.pointAtPercent(1)) for _, path in strokes]
        assert all(QLineF(a, b).length() > 0 for a, b in ends)
        assert min(QLineF(a, b).length() for a in ends[0] for b in ends[1]) < 1e-7
        out = args.workdir / ("occupancy-%d.svg" % circular)
        adapter.export_svg(str(out))
        assert out.stat().st_size > 1000
    window.hide()
    window.mark_figure_clean()
    window.close()
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    print("PASS: pin/unpin, saved figure, child-colored straight and arc connectors and both SVG exports")
    if args.plant_project:
        from application.services.project_service import ProjectService
        projects = ProjectService()
        project = projects.open(args.plant_project)
        objs = {item.name: item for item in project.objects}
        fit = objs[args.clade + " | tree 1 | DEC"].object_id
        bsm = linked_histories(project, fit)[0]
        native_tree = AnalysisLinkService.read_tree(projects.resolve_object_path(project, objs.get(
            args.clade + " | selected tree 1", objs[args.clade])))
        data = read_occupancy(projects, project, fit, bsm.object_id, native_tree, None, lambda n, t: None)
        assert data["samples"] == 100 and len(data["edges"]) == 2*len(native_tree)-2
        assert all(0 <= x <= 1 for row in data["edges"].values() if row for x in row)
        from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
        from visualization.renderers.biogeobears_result_renderer import BioGeoBEARSResultRenderer
        native_result = BiogeographicResultSnapshotService().read(
            projects.verify_object_path(project, project.object_by_id(fit)), reference_tree=native_tree, project_root=project.root_path)
        example = BioGeoBEARSResultRenderer()
        example.set_tree(native_tree)
        example.set_result(native_result)
        figure = ResultViewWindow()
        figure.setAttribute(Qt.WA_DontShowOnScreen)
        figure.set_project_source(fit)
        figure.set_renderer(example)
        figure.set_result(native_result)
        figure.set_occupancy_sources([(bsm.object_id, bsm.name)], lambda identity, report: data)
        figure.tree_detail_combo.setCurrentIndex(figure.tree_detail_combo.findData("occupancy"))
        if not figure.circular_tree_action.isChecked():
            figure.circular_tree_action.trigger()
        if figure.show_leaf_name_action.isChecked():
            figure.show_leaf_name_action.trigger()
        for child in native_tree.children:
            if not child.is_leaf():
                figure._set_selected_clade("|".join(sorted(child.get_leaf_names())), toggle=False)
                figure.pin_pie_action.trigger()
        figure._set_selected_clade("", toggle=False)
        figure.legend_action.trigger()
        path = args.workdir / (args.clade + "-100-maps.svg")
        example.adapter.export_svg(str(path))
        svg = path.read_text(encoding="utf-8")
        assert "Branch: " in svg and "Pie: " in svg
        print("PASS: %s, %d tips, %d matched branches, %d complete maps, %s" %
              (args.clade, len(native_tree), len(data["edges"]), data["samples"], data["areas"]))
    if args.r_strata_project:
        from application.services.project_service import ProjectService
        from infrastructure.regional_assembly.history_reader import _RReader
        from infrastructure.regional_assembly.r_stratified import bsm_context, load_stratified_pool
        projects = ProjectService()
        project = projects.open(args.r_strata_project)
        ctx = bsm_context(projects, project, project.objects[0].object_id)
        runtime = Path(__file__).resolve().parents[1] / "engines" / "R"
        reader = _RReader(ctx, projects, project, args.workdir, runtime / "bin" / "Rscript.exe", runtime / "site-library")
        residence = Residence(ctx.graph, reader.areas)
        source = dict(clade="Test", group="Test", ma_per_unit=1., area_mapping={a:a for a in reader.areas})
        load_stratified_pool(ctx, reader, source, residence=residence.add)
        result = residence.finish(len(reader.sample_ids))
        assert result["edges"] and all(0 <= v <= 1 for shares in result["edges"].values() if shares for v in shares)
        print("PASS: native BioGeoBEARS stratified histories, %d maps, %d original branches" %
              (result["samples"], len(result["edges"])))


if __name__ == "__main__":
    main()
