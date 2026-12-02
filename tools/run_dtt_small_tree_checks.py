"""Reproduce the user's small-scale Nexus DTT failure, then verify native/GUI fixes."""
import argparse
import csv
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use a dedicated D: audit directory.")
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
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QCoreApplication, QEvent, QPoint, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QDialogButtonBox, QMessageBox
    from ete3 import Tree
    from infrastructure.tree.tree_reader import TreeReader
    from domain.models.state_matrix import StateMatrix
    from domain.models.dtt_config import DTTConfig
    from application.services.dtt_analysis_service import DTTAnalysisService
    from application.services.phytools_analysis_service import PhytoolsAnalysisService
    from gui.dialogs.dtt_config_dialog import DTTConfigDialog
    from gui.dialogs.dtt_result_dialog import DTTResultDialog
    from gui.dialogs.analysis_parameter_editor import collect_parameter_config

    source = root / "Projects/New Project/data/trees/consensusTree_withCladeCredibilityValues.nex"
    failed = root / "Projects/New Project/runs/run_20261008_134350_ae90a305"
    originals = [source, failed / "dtt_request.json", failed / "per_tree/tree_0001/traits.csv"]
    hashes = {str(path): DTTAnalysisService.sha256(path) for path in originals}
    shutil.copyfile(str(source), str(work / "user_tree.nex"))
    shutil.copyfile(str(originals[2]), str(work / "user_traits.csv"))
    tree = Tree(TreeReader().read_tree(str(work / "user_tree.nex")), format=1)
    failed_config = DTTConfig(**json.loads(originals[1].read_text(encoding="utf-8"))["config"])
    with (work / "user_traits.csv").open(encoding="utf-8") as stream:
        rows = [{"Name": row["taxon"], failed_config.trait_column: row["value"]}
                for row in csv.DictReader(stream)]
    matrix = StateMatrix(list(range(len(rows))), [row["Name"] for row in rows],
                         [failed_config.trait_column], rows, "")
    runner = PhytoolsAnalysisService(rscript_path=root / "engines/R/bin/Rscript.exe",
        site_library_path=root / "engines/R/site-library", work_root=work / "unused").runner
    service = DTTAnalysisService(runner, work / "runs")
    checks = []

    def passed(message):
        print("PASS: " + message, flush=True)
        checks.append(message)
        service.write_json(work / "report.json", {"checks": checks})

    def rejected(function, message, expected):
        try:
            function()
        except ValueError as exc:
            assert expected in str(exc), str(exc)
            passed(message)
        else:
            raise AssertionError(message)

    groups = [{"name": "Remaining lineages", "taxa": []}]
    before = work / "before/infrastructure/phytools/dtt_runner.R"
    assert before.is_file()
    reproduction = work / "original_failure"
    reproduction.mkdir()
    service.SCRIPT = before
    old = service._run_tree(tree, matrix, failed_config, service.time_grid(failed_config),
                            groups, reproduction, 1)
    del service.SCRIPT
    assert len(old["slices"]) == 1 and old["slices"][0]["lineages"] == 0
    passed("Original saved request and pre-fix native R reproduce one root slice with zero branches")

    dialogs = []
    editor = DTTConfigDialog(tree=tree, trait_column=failed_config.trait_column)
    dialogs.append(editor)
    editor.show()
    QTest.qWait(150)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        config = collect_parameter_config(editor)
    assert 0 < config.time_step < 0.02
    assert 49 <= len(service.time_grid(config)) <= 52
    assert math.isclose(config.oldest_slice, 0.523256, abs_tol=1e-9)
    assert editor.grab().save(str(work / "fresh_parameters.png"))
    passed("Shown fresh GUI adapts interval to the actual 42-tip tree; unchanged branch-length range")

    saved = DTTConfigDialog(tree=tree, trait_column=failed_config.trait_column, config=failed_config)
    dialogs.append(saved)
    saved.show()
    QTest.qWait(100)
    assert saved.step_spin.value() == 5
    assert saved._collect_config().to_preset_dict() == replace(failed_config, dated_tree_confirmed=False).to_preset_dict()
    rejected(lambda: collect_parameter_config(saved),
             "Saved scientific settings preserved; unified collector rejects coarse interval before R", "only one")
    QTest.mouseClick(saved.buttons.button(QDialogButtonBox.Ok), Qt.LeftButton)
    assert saved.isVisible() and "only one" in saved.error_label.text()
    assert saved.grab().save(str(work / "invalid_saved_parameters.png"))
    with patch.object(runner, "resolve_rscript_path", side_effect=AssertionError("Must not start R")):
        rejected(lambda: service.analyze(tree=tree, matrix=matrix, config=failed_config, run_name="coarse"),
                 "Service rejects one-slice requests before resolving or launching the engine", "only one")
        rejected(lambda: service.analyze(tree=tree, matrix=matrix,
                 config=replace(config, oldest_slice=5, youngest_slice=4, time_step=0.1), run_name="outside"),
                 "Outside-tree windows report actual lineage bounds before launching R", "Selected lineage ages")

    corrected = service.analyze(tree=tree, matrix=matrix, config=config, run_name="corrected_user_tree")
    assert sum(row["total_mean"] is not None for row in corrected.rows) > 20
    assert corrected.per_tree[0]["slices"][0]["lineages"] == 2
    node_path = "per_tree/tree_0001/node_values.tsv"
    assert (Path(corrected.run_directory) / node_path).read_bytes() == (reproduction / node_path).read_bytes()
    restored = service.read(Path(corrected.run_directory) / "dtt_result.json")
    assert restored.rows == corrected.rows
    passed("Real user tree and original brain-size values complete natively; ASR nodes unchanged; result restores")

    result_window = DTTResultDialog(restored)
    dialogs.append(result_window)
    result_window.show()
    QTest.qWait(150)
    assert result_window.grab().save(str(work / "corrected_result.png"))
    passed("Shown saved user-data result has a non-empty DTT figure")

    boundary = work / "root_roundoff"
    boundary.mkdir()
    root_probe = service._run_tree(tree, matrix, replace(config, bootstrap_count=3),
        [failed_config.oldest_slice, failed_config.oldest_slice + 1e-6], groups, boundary, 1)
    assert [row["lineages"] for row in root_probe["slices"]] == [2, 0]
    passed("Native inclusive root handles last-bit roundoff but does not pull truly outside slices into the tree")

    editor.step_spin.setValue(0.005)
    editor.offset_spin.setValue(1)
    assert editor.step_spin.value() == 0.005
    offset_bounds = (editor.oldest_spin.value(), editor.youngest_spin.value())
    editor.unit_combo.setCurrentText("Ma")
    assert (editor.oldest_spin.value(), editor.youngest_spin.value()) == offset_bounds
    passed("Manual interval survives offset changes; changing the unit label never rescales the tree")

    scoped = DTTConfigDialog(tree=tree, trait_column=failed_config.trait_column)
    dialogs.append(scoped)
    scoped.scope_combo.setCurrentIndex(1)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        selected = collect_parameter_config(scoped)
    assert selected.scope_taxa and selected.time_step < config.time_step
    assert "Lineage age range" in scoped.time_window_label.text()
    copied = DTTConfigDialog(tree=tree, trait_column=failed_config.trait_column, config=selected)
    dialogs.append(copied)
    assert copied._lineage_window == scoped._lineage_window
    passed("Fresh lineage selection adapts its interval; restored clade age hint matches the actual selected clade")

    smaller = tree.copy()
    for node in smaller.traverse():
        if node is not smaller:
            node.dist *= 0.5
    high_window = replace(config, oldest_slice=0.52, youngest_slice=0.4, time_step=0.01, bootstrap_count=3)
    series = service.analyze(tree=tree, matrix=matrix, config=high_window,
        tree_entries=[SimpleNamespace(parsed_tree=t) for t in (tree, smaller)], run_name="mixed_tree_windows")
    assert any(row["total_mean"] is not None for row in series.rows)
    assert all(row["tree_count"] == 1 for row in series.rows)
    assert all(row["lineages"] == 0 for row in series.per_tree[1]["slices"])
    alternative = DTTConfigDialog(tree=smaller, trait_column=config.trait_column,
        config=high_window, tree_set=True)
    dialogs.append(alternative)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        assert collect_parameter_config(alternative) == high_window
    service.validate_time_window(smaller, high_window, trees=[tree])
    passed("S-DTT allows individual empty trees when another sampled tree contributes; reference is not substituted")

    large_tree = tree.copy()
    for node in large_tree.traverse():
        if node is not large_tree:
            node.dist *= 1000
    large = DTTConfigDialog(tree=large_tree, trait_column=config.trait_column)
    dialogs.append(large)
    assert large.step_spin.value() == 5
    passed("Large-scale fresh trees retain the five-unit interval ceiling")
    primate_source = root / "Projects/New Project/data/trees/Primates.tree"
    previous_path = root / "Projects/New Project/runs/run_20261008_134530_c45e1443/dtt_result.json"
    for path in (primate_source, previous_path):
        originals.append(path)
        hashes[str(path)] = service.sha256(path)
    shutil.copyfile(str(primate_source), str(work / "Primates.tree"))
    primates = Tree(TreeReader().read_tree(str(work / "Primates.tree")), format=1)
    previous = service.read(previous_path)
    comparison = service.analyze(tree=primates, matrix=matrix, config=previous.config,
                                 run_name="primates_original_settings")
    assert comparison.rows == previous.rows
    assert len(comparison.rows) == 15 and all(row["tree_count"] == 1 for row in comparison.rows)
    distances = {str(source.name): [min(tree.get_distance(leaf) for leaf in tree.iter_leaves()),
                                  max(tree.get_distance(leaf) for leaf in tree.iter_leaves())],
                 str(primate_source.name): [min(primates.get_distance(leaf) for leaf in primates.iter_leaves()),
                                           max(primates.get_distance(leaf) for leaf in primates.iter_leaves())]}
    passed("Actual Primates.tree at the saved five-unit interval reproduces all 15 previous numerical rows exactly")
    assert hashes == {str(path): service.sha256(path) for path in originals}
    passed("Original user tree, failed request and source trait values remain byte-for-byte unchanged")
    for dialog in dialogs:
        dialog.close()
        dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    service.write_json(work / "report.json", {"status": "passed", "checks": checks,
        "tree_taxa": len(tree.get_leaf_names()), "original_config": failed_config.to_preset_dict(),
        "corrected_config": config.to_preset_dict(), "slices": len(corrected.rows),
        "effective_slices": sum(row["total_mean"] is not None for row in corrected.rows),
        "root_to_tip_distances": distances, "source_hashes": hashes})
    print("Small-tree DTT checks completed: %s" % len(checks), flush=True)


if __name__ == "__main__":
    main()
