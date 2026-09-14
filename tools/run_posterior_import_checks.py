"""Bounded checks for multi-tree input accidentally reaching the single-tree GUI."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--legacy-probe", action="store_true")
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from gui.main_window import MainWindow
    from infrastructure.tree.ete_renderer import EteTreeRenderer
    from infrastructure.tree.tree_reader import TreeReader, MultipleTreesError
    from ete3 import Tree

    filename = "Ponerinae_all_posteriors_phylogeny_1534t.tree"
    source = root / "data/benchmarks/dore_ponerinae/final_inputs" / filename
    target = work / filename
    shutil.copy2(str(source), str(target))
    with target.open(encoding="utf-8") as stream:
        first = stream.readline()
        second = stream.readline()
        trees = 2 + sum(1 for line in stream if line.strip())
    report = {"bytes": target.stat().st_size, "tree_lines": trees,
              "first_tree_taxa": len(Tree(first, format=1)),
              "two_trees_passed_as_one_taxa": len(Tree(first + second, format=1))}
    assert report["tree_lines"] == 1000 and report["first_tree_taxa"] == 1534
    window = MainWindow()
    window.show()
    QTest.qWait(100)
    start = time.monotonic()
    if args.legacy_probe:
        def intercept(renderer, data):
            report["single_parser_input_characters"] = len(data)
            report["single_parser_input_semicolons"] = data.count(";")
            raise ValueError("Audit stopped the 1000-tree file before single-tree parsing and rendering.")
        with patch.object(EteTreeRenderer, "load_tree", intercept), \
             patch.object(window, "_choose_file", return_value=str(target)), \
             patch.object(QMessageBox, "critical") as errors:
            window.open_tree_file()
        assert errors.called and report["single_parser_input_semicolons"] == 1000
    else:
        with patch.object(EteTreeRenderer, "load_tree") as render, \
             patch.object(window, "_choose_file", return_value=str(target)), \
             patch.object(QMessageBox, "critical") as errors:
            window.open_tree_file()
        assert not render.called and errors.called
        report["error"] = errors.call_args[0][2]
        assert "multiple trees" in report["error"].lower(), report["error"]
    report["single_tree_import_seconds"] = time.monotonic() - start
    if not args.legacy_probe:
        reader = TreeReader()
        for number, content in enumerate((
            "(A:1,B:1);", "(A:1,\nB:1);\n[trailing; comment]",
            "('A;B':1,C:1);", "('A''B;C':1,D:1);", "(A[annotation;]:1,B:1);",
            "#NEXUS\nBegin trees;\n[tree fake=;]\ntree t1 = (A:1,B:1);\nEnd;",
        )):
            fixture = work / ("single_%d.tree" % number)
            fixture.write_text(content, encoding="utf-8")
            assert reader.read_tree(str(fixture))
        for number, content in enumerate((
            "(A:1,B:1);(A:2,B:2);", "(A:1,B:1);\n(A:2,B:2);",
            "#NEXUS\nBegin trees;\ntree t1=(A:1,B:1);\ntree t2=(A:2,B:2);\nEnd;",
            "#NEXUS\nBegin trees; tree t1=(A:1,B:1); tree t2=(A:2,B:2); End;",
            "#NEXUS\nBegin trees; [outer [nested] rest] tree t1=(A:1,B:1); [nested [x]] tree t2=(A:2,B:2); End;",
            "#NEXUS\nBegin trees; utree t1=(A:1,B:1); utree t2=(A:2,B:2); End;",
            "#NEXUS\nBegin trees; tree t1=(A:1,B:1); utree t2=(A:2,B:2); End;",
        )):
            fixture = work / ("multiple_%d.tree" % number)
            fixture.write_text(content, encoding="utf-8")
            try:
                reader.read_tree(str(fixture))
            except MultipleTreesError:
                pass
            else:
                raise AssertionError("Multiple trees reached the single-tree parser")
        report["record_boundary_checks"] = 13
    assert window.current_project is None and window.current_tree is None
    window.grab().save(str(work / "main_after_import.png"))
    window.close()
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
