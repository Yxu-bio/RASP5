"""Shown-window regression: support must actually render on ordinary trees."""
import argparse
import json
import math
import os
import shutil
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = str(work / "runtime")
    os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QImage
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QToolBar
    import numpy as np
    from ete3 import Tree
    from gui.dialogs.result_view_window import ResultViewWindow
    from infrastructure.tree.tree_reader import TreeReader
    from infrastructure.tree.tree_annotations import TreeLabel, input_support
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    from tools.run_large_tree_rendering_checks import build_diva_result, validate_export, LARGE_TREE_PATH

    target = work / "Psychotria.tree"
    shutil.copy2(str(root / "data/benchmarks/psychotria/Psychotria.tree"), str(target))
    large = work / "Ponerinae.tree"
    shutil.copy2(str(LARGE_TREE_PATH), str(large))
    report = {"baseline": args.baseline, "cases": []}

    def click(window, action):
        button = window.findChildren(QToolBar)[0].widgetForAction(action)
        assert button.isVisible()
        QTest.mouseClick(button, Qt.LeftButton)
        QTest.qWait(50)

    def supported_tree(start, size):
        if size == 1:
            return "Taxon%s:1" % start
        half = size // 2
        return "(%s,%s)95:1" % (supported_tree(start, half), supported_tree(start + half, size - half))

    fixtures = [("plain19", TreeReader().read_tree(str(target)), False),
                ("result19", TreeReader().read_tree(str(target)), True),
                ("short", "((Alpha:1,Beta:1)95:0.000001,(Gamma:1,Delta:1)72:0);", True),
                ("fraction", "((A:1,B:1)0.97:0.01,(C:1,D:1)1:0.02);", False),
                ("missing", "((A:1,B:1):0.1,(C:1,D:1)N0024:0.1);", False),
                ("large1534", TreeReader().read_tree(str(large)), True),
                ("supported512", supported_tree(1, 512) + ";", False)]
    for name, newick, result_mode in fixtures:
        (work / (name + ".tree")).write_text(newick, encoding="utf-8")
        tree = Tree(newick, format=1)
        original = [(node.name, node.dist, node.support) for node in tree.traverse()]
        renderer = DivaResultRenderer()
        renderer.set_tree(tree)
        window = ResultViewWindow()
        window.set_renderer(renderer)
        if result_mode:
            window.set_result(build_diva_result(tree))
        window.resize(1400, 900)
        window.show()
        window.splitter.setSizes([1040, 360])
        QTest.qWait(100)
        # Large trees initially select circular mode; explicitly exercise the
        # rectangular layout rather than silently testing that default.
        if window.circular_tree_action.isChecked():
            click(window, window.circular_tree_action)
        window.tree_panel.fit_to_view()
        QTest.qWait(50)
        assert renderer.adapter._tree_mode == "r"
        expected = {node: "%.3g" % input_support(node) for node in tree.traverse()
                    if input_support(node) is not None}
        view = window.tree_panel.tree_widget
        rect, transform = view.sceneRect(), view.transform()
        click(window, window.show_branch_support_action)
        assert view is window.tree_panel.tree_widget
        assert rect == view.sceneRect() and transform == view.transform()

        def check(label):
            view = window.tree_panel.tree_widget
            assert renderer.adapter._tree_mode == "r"
            supports = [item for item in view.scene().items()
                        if isinstance(item, TreeLabel) and item.kind == "support" and item.isVisible()]
            readable = []
            for item in supports:
                t = item.deviceTransform(view.viewportTransform())
                if item.readable_at(math.hypot(t.m11(), t.m12())):
                    readable.append(item)
            row = {"fixture": name, "state": label, "expected": len(expected),
                   "created": len(supports), "readable": len(readable), "zoom": view.transform().m11(),
                   "mode": renderer.adapter._tree_mode, "names_enabled": renderer.adapter._show_leaf_name}
            report["cases"].append(row)
            print(row, flush=True)
            assert window.grab().save(str(work / (name + "_" + label + ".png")))
            (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            if not args.baseline:
                assert {item.node: item.text() for item in supports} == expected
                if not renderer.adapter.is_large_tree() or label == "zoomed_support":
                    assert len(readable) == len(expected)
                elif expected:
                    assert readable
                if name == "supported512":
                    boxes = [item.sceneBoundingRect() for item in readable]
                    assert not any(a.intersects(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])

        check("support_on")
        click(window, window.show_branch_length_action)
        check("both_on")
        for _ in range(2):
            click(window, window.show_branch_support_action)
            assert not any(isinstance(item, TreeLabel) and item.kind == "support" and item.isVisible()
                           for item in view.scene().items())
            click(window, window.show_branch_support_action)
            assert rect == view.sceneRect() and transform == view.transform()
        click(window, window.show_leaf_name_action)
        window.tree_panel.fit_to_view()
        QTest.qWait(50)
        check("names_toggled_fit")
        if not args.baseline and not renderer.adapter.is_large_tree():
            # A readable label must contribute painted pixels, not merely
            # exist in the scene with isVisible=True.
            png = work / (name + "_support.png")
            renderer.export_tree_png(str(png))
            image = QImage(str(png)).convertToFormat(QImage.Format_ARGB32)
            assert not image.isNull()
            pixels = image.bits()
            pixels.setsize(image.byteCount())
            rgb = np.frombuffer(pixels, dtype=np.uint32) & 0xffffff
            assert np.count_nonzero(rgb != 0xffffff) > 100
            red = np.count_nonzero(rgb == 0x8b3030)
            if expected:
                assert red > 5
            svg = work / (name + "_support.svg")
            renderer.export_tree_svg(str(svg))
            validate_export(svg, "svg")
        click(window, window.circular_tree_action)
        click(window, window.circular_tree_action)
        window.tree_panel.fit_to_view()
        QTest.qWait(50)
        check("back_from_circle")
        if renderer.adapter.is_large_tree() and expected:
            if window.show_leaf_name_action.isChecked():
                click(window, window.show_leaf_name_action)
            window.tree_panel.fit_to_view()
            view = window.tree_panel.tree_widget
            supports = [item for item in view.scene().items()
                        if isinstance(item, TreeLabel) and item.kind == "support"]
            heights = []
            for item in supports:
                t = item.deviceTransform(view.viewportTransform())
                heights.append(item.boundingRect().height() * math.hypot(t.m11(), t.m12()))
            factor = max(1.0, 9.0 / min(heights))
            view.scale(factor, factor)
            view.centerOn(min(supports, key=lambda item: item.sceneBoundingRect().height()))
            QTest.qWait(50)
            check("zoomed_support")
        assert original == [(node.name, node.dist, node.support) for node in tree.traverse()]
        window.close()
        window.deleteLater()
        app.processEvents()
    report["status"] = "baseline" if args.baseline else "passed"
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    app.closeAllWindows()
    app.processEvents()


if __name__ == "__main__":
    main()
