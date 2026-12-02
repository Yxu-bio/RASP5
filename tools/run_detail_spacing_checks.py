"""Measure the real Meconopsis geometry with controlled node/tip symbols."""
import argparse
import os
from pathlib import Path
import sys
from itertools import combinations


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--workdir", required=True, type=Path)
    work = args.parse_args().workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtCore import Qt
    app = QApplication([])
    from infrastructure.tree.ete_adapter import ETEAdapter
    from infrastructure.tree.tree_reader import TreeReader
    from tools.run_large_tree_rendering_checks import build_diva_result
    a = ETEAdapter()
    a.load_newick(TreeReader().read_tree(str(root / "examples/tutorials/RegionalAssembly/Ding2020/Meconopsis/Meconopsis.nex")))
    lengths = [n.dist for n in a.tree.traverse()]
    result = build_diva_result(a.tree)
    a.apply_diva_result(result)
    a.apply_leaf_states({n.name: "A" for n in a.tree.iter_leaves()}, {"A": "#d79025"})
    state = a.tree_layout()

    def render():
        view = a.build_embedded_view()
        view.setAttribute(Qt.WA_DontShowOnScreen)
        view.resize(1320, 930)
        view.show()
        app.processEvents()
        a.fit_to_view()
        canvas = a.layout_root()
        tips = [i.sceneBoundingRect() for i in canvas._rasp_layout_tips]
        pies = [i.sceneBoundingRect() for i, _ in canvas._rasp_layout_pies]
        labels = [i.sceneBoundingRect() for i in canvas._rasp_layout_labels if i._rasp_label_kind == "names"]
        anchors = [r.center().y() for r in tips]
        return view, max(anchors) - min(anchors), tips, pies, labels

    view, _, tips, pies, labels = render()
    assert state["pie_scale"] == .8 and state["tip_scale"] == 1.2
    assert len(pies) == 46 and len(tips) == len(labels) == 47
    assert not any(p.intersects(r) for p in pies for r in tips + labels)
    assert not any(l.intersects(r) for boxes in (tips, pies, labels) for l, r in combinations(boxes, 2))
    assert view.grab().save(str(work / "Meconopsis-defaults.png"))
    view.close()
    state.update(automatic_pie_size=False, pie_scale=.8, tip_scale=1.7)
    a.set_tree_layout(state)
    a.set_display_profile("detailed")
    a.tree_style.min_leaf_separation = 48
    a.tree_style.rasp_rectangular_spacing = None
    view, old_height, *_ = render()
    view.close()
    a.set_display_profile("overview")
    view, overview_height, *_ = render()
    view.close()
    a.set_display_profile("detailed")
    view, height, tips, pies, labels = render()
    print("47 tips: old Detailed %.1f, new Detailed %.1f, Overview %.1f" % (old_height, height, overview_height))
    assert len(tips) == len(labels) == 47 and len(pies) == 46
    assert overview_height < height < old_height * .60
    for boxes in (tips, pies, labels):
        assert not any(l.intersects(r) for l, r in combinations(boxes, 2))
    assert not any(p.intersects(r) for p in pies for r in tips + labels)
    assert max(r.center().x() for r in tips) - min(r.center().x() for r in tips) < 1e-5
    for node, item in a._scene.n2i.items():
        if node.children:
            ys = [a._scene.n2i[c].start_y + a._scene.n2i[c].center for c in node.children]
            assert ys[0] - 1.e-6 <= item.center <= ys[-1] + 1.e-6
    assert view.grab().save(str(work / "Meconopsis-detailed.png"))
    a.export_svg(str(work / "Meconopsis-detailed.svg"))
    assert [n.dist for n in a.tree.traverse()] == lengths
    view.close()

    for count in (41, 81, 161):
        ladder = "T0:1"
        for i in range(1, count):
            ladder = "(%s,T%d:%.8f):0.00001" % (ladder, i, 1 + (i - 1) * .00001)
        a.load_newick(ladder + ";")
        a.apply_diva_result(build_diva_result(a.tree))
        view, height, tips, pies, labels = render()
        assert height < count * 70, (count, height)
        assert not any(l.intersects(r) for l, r in combinations(pies, 2))
        view.close()
    a.load_newick("(((A:0.001,B:0.001,C:0.001)95:0.5)90:0.5,D:1.001);")
    a.apply_diva_result(build_diva_result(a.tree))
    view, height, tips, pies, labels = render()
    assert not any(p.intersects(r) for p in pies for r in tips + labels)
    view.close()

    from gui.dialogs.result_view_window import ResultViewWindow
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    def window():
        renderer = DivaResultRenderer()
        renderer.set_tree(a.tree)
        renderer.set_result(a._diva_result)
        w = ResultViewWindow()
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.set_project_source("spacing-fixture")
        w.set_renderer(renderer)
        w.set_result(a._diva_result)
        w.show()
        app.processEvents()
        return w, renderer.adapter

    def centers(adapter):
        return [i.content.mapToScene(i.branch_length, i.center) for i in adapter._scene.n2i.values()]

    w, adapter = window()
    e = w.layout_editor
    for kind in ("support", "lengths"):
        e.text_target.setCurrentIndex(e.text_target.findData(kind))
        e.font_size.setValue(14)
        labels = [i for i in adapter.layout_root()._rasp_layout_labels if i._rasp_label_kind == kind]
        assert labels and all(i.font().pointSize() == 14 for i in labels)
        e.undo_stack.undo()
        assert not adapter.tree_layout()["label_fonts"]
    def supports():
        return {i.text(): i for i in adapter.layout_root()._rasp_layout_labels if i._rasp_label_kind == "support"}
    e.select_label(supports()["95"])
    e.font_size.setValue(19)
    assert e.label.text() == "95" and supports()["95"].font().pointSize() == 19
    assert supports()["90"].font().pointSize() == 8
    e.undo_stack.undo()
    before = centers(adapter)
    state = adapter.tree_layout()
    state.update(automatic_pie_size=False, pie_scale=.65, tip_scale=1.7)
    adapter.set_tree_layout(state)
    saved = w.figure_payload()
    assert saved["controls"]["rectangular_spacing_sizes"]["pie_scale"] != state["pie_scale"]
    assert centers(adapter) == before
    reopened, adapter2 = window()
    reopened.apply_figure_payload(saved)
    assert centers(adapter2) == before and adapter2.tree_layout() == state
    for w in (w, reopened):
        w.mark_figure_clean()
        w.close()


if __name__ == "__main__":
    main()
