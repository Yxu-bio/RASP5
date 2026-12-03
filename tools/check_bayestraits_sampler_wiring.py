"""Exercise the Qt settings, native runners, configuration replay and T1 result tables."""
import argparse
from copy import deepcopy
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from check_empirical_bayestraits import (
    ROOT, BayesTraitsAnalysisService, BayesTraitsConfig, CsvMatrixReader, ResultTableService, Tree, TreeReader, verify
)
from check_bayestraits_binary_moves import recorded_engine, STOCK_SHA, MIXED_FLAG
from gui.dialogs.bayestraits_config_dialog import BayesTraitsConfigDialog
from infrastructure.bayestraits.binary_rate_reference import rate_reference
from infrastructure.bayestraits.bayestraits_runner import BayesTraitsRunner
from infrastructure.run_provenance import engine_sha256
from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox


def analytic_rate_checks():
    obs = {"a": "A", "b": "B"}
    def estimate(tree, x, y):
        return rate_reference(tree, obs, ["A", "B"], [{"qAB": [x], "qBA": [y]}])
    # Two different tips on fully saturated branches: L = 2*p*(1-p).
    # Integrate analytically over x=max(q1,q2), t=min(q1,q2)/x on the raw-rate square.
    target = 200*(1-math.log(2))/(3*(2*math.log(2)-1))
    for x, mass in [(100., 0.), (0., 1.)]:
        reference = estimate("(a:1e12,b:1e12);", x, x)
        assert reference["status"] == "available" and abs(reference["probability_above_sample_max"]-mass) < 1e-12
        assert all(abs(r["integrated_mean"]-target) < 1e-5 for r in reference["rates"])
    zero = estimate("(a:0,b:1e-10);", 1., 1.)
    floored = estimate("(a:1e-7,b:1e-7);", 1., 1.)
    assert zero["status"] == floored["status"] == "available"
    assert zero["short_branches_adjusted"] == 2 and floored["short_branches_adjusted"] == 0
    assert zero["rates"] == floored["rates"]
    assert rate_reference("", {"a":"?", "b":"B"}, ["A","B"], [])["status"] == "unavailable"
    assert rate_reference("", {i:"A" for i in range(129)}, ["A","B"], [])["status"] == "unavailable"


def project_rate_checks(out, fixture, tree, matrix, cfg, native):
    from application.services.project_service import ProjectService
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from gui.main_window import MainWindow
    svc, snapshots = ProjectService(), TraitResultSnapshotService()
    root = out / "project"
    project = svc.create(root)
    objects = [svc.import_data_object(project, fixture / n, t).object_id
               for n, t in [("tree.nwk", "tree"), ("traits.csv", "trait_dataset")]]
    config = replace(cfg, trait_columns=list(matrix.state_columns), independent_chains=1, random_seed=0)
    run = svc.begin_analysis_run(project, "BayesTraits", objects,
                                 dict(config.to_preset_dict(), input_profile={"source_columns": ["T1"]}))
    result = BayesTraitsAnalysisService(work_root=root).analyze(
        reference_tree=tree, matrix=matrix, config=config, run_name=run.run_directory)
    # Exercise the real project registration and replay without touching the user's recent projects.
    w = SimpleNamespace(current_project=project, current_matrix=matrix, project_service=svc,
                        trait_result_snapshot_service=snapshots, _pending_trait_project_run_id=run.run_id,
                        _is_trait_statistics_result=lambda r: False, _trait_result_has_nodes=lambda r: bool(r.node_results),
                        _project_trait_engine_paths=lambda method: {"bayestraits_executable": native},
                        _remember_project_reconstruction_result=Mock(), _refresh_project_explorer=Mock())
    w._project_series_run_artifacts = lambda d, r=None: MainWindow._project_series_run_artifacts(w, d, r)
    item = MainWindow._register_project_trait_result(w, result)
    reopened = svc.open(root)
    saved = reopened.run_by_id(run.run_id)
    assert Path(saved.engine["bayestraits_executable"]["path"]) == native.with_name("BayesTraitsV5-mixed.exe")
    assert saved.engine["bayestraits_executable"]["sha256"] == result.model_statistics["executable_sha256"]
    assert saved.effective_parameters["rate_sampler"] == "mixed_binary"
    restored = snapshots.read(svc.resolve_object_path(reopened, reopened.object_by_id(item.object_id)), tree, root)
    assert restored.model_statistics["binary_rate_reference"] == result.model_statistics["binary_rate_reference"]
    assert restored.model_statistics["binary_rate_reference"]["status"] == "available"
    MainWindow._reuse_analysis_parameters(w, saved)
    assert w.current_bayestraits_config.rate_sampler == "mixed_binary"
    w._record_project_run_failure = lambda *a, **k: MainWindow._record_project_run_failure(w, *a, **k)
    w._fail_pending_project_series_run = lambda *a, **k: MainWindow._fail_pending_project_series_run(w, *a, **k)
    for launched in (True, False):
        failed = svc.begin_analysis_run(project, "BayesTraits", objects, requested_config=config.to_preset_dict())
        w._pending_trait_project_run_id = failed.run_id
        service = BayesTraitsAnalysisService(work_root=root)
        service.output_parser.parse = Mock(side_effect=ValueError("injected parse failure"))
        bad = config if launched else replace(config, extra_commands="RestrictAll")
        with TestCase().assertRaises(ValueError):
            service.analyze(reference_tree=tree, matrix=matrix, config=bad, run_name=failed.run_directory)
        assert service.output_parser.parse.called == launched
        MainWindow._fail_pending_project_trait_run(w, "test failure")
        archived = svc.open(root).run_by_id(failed.run_id)
        assert archived.status == "failed"
        assert archived.engine == (saved.engine if launched else {"configured_bayestraits_executable": {"path": str(native)}})


def verify_launch_pin(out, cfg):
    exe = out / "pin" / "BayesTraitsV5.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"build A")
    pinned = engine_sha256(exe)
    stamp = exe.stat()
    exe.write_bytes(b"build B")
    os.utime(str(exe), ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert (exe.stat().st_mtime_ns, exe.stat().st_size) == (stamp.st_mtime_ns, stamp.st_size)
    files = SimpleNamespace(continuous_asr=False, config=replace(cfg, rate_sampler="standard"))
    with TestCase().assertRaisesRegex(RuntimeError, "changed between independent chains"):
        BayesTraitsRunner(exe).run(files, expected_engine=("standard", exe.resolve(), pinned))


def check_sampler_availability(out):
    from gui.dialogs.analysis_parameter_editor import collect_parameter_config
    app = QApplication.instance() or QApplication([])
    native = out / "standard-only" / "BayesTraitsV5.exe"
    native.parent.mkdir()
    native.touch()  # No engine is launched by these editor checks.
    runner = BayesTraitsRunner(native)
    records = [{"display_node_id": "3"}]
    base = BayesTraitsConfig(trait_columns=["T1"], trait_column="T1", analysis_method="MCMC",
                             selected_node_ids=["3"], stones="")
    mixed = replace(base, rate_sampler="mixed_binary", iterations=800000)
    unavailable = BayesTraitsConfigDialog(["T1"], records, config=mixed, runner=runner)
    combo = unavailable.sampler_combo
    assert combo.currentData() == "mixed_binary" and "not installed" in combo.currentText()
    assert not combo.model().item(combo.currentIndex()).isEnabled()
    with TestCase().assertRaisesRegex(ValueError, "not installed"):
        collect_parameter_config(unavailable)
    combo.setCurrentIndex(combo.findData("standard"))
    assert collect_parameter_config(unavailable).rate_sampler == "standard"
    trees = BayesTraitsConfigDialog(["T1"], records, config=base, runner=runner, tree_set_available=True)
    original = collect_parameter_config(trees).to_preset_dict()
    assert original["use_tree_collection"] and not base.use_tree_collection
    preset = out / "single-tree.json"
    preset.write_text(mixed.to_preset_json_text(), encoding="utf-8")
    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(preset), "")), \
            patch.object(QMessageBox, "warning") as warning:
        trees._load_settings()
    assert warning.call_count == 1 and "single-tree" in warning.call_args[0][2]
    assert collect_parameter_config(trees).to_preset_dict() == original and trees.config().rate_sampler == "standard"
    with TestCase().assertRaisesRegex(ValueError, "single-tree"):
        BayesTraitsConfigDialog(["T1"], records, config=mixed, runner=runner, tree_set_available=True)
    assert not mixed.use_tree_collection
    trees.close()
    unavailable.close()
    app.processEvents()
    print("PASS: standard-only installation, explicit recovery, incompatible tree-set preset preserves settings.")


def check(out):
    app = QApplication.instance() or QApplication([])
    service = BayesTraitsAnalysisService(work_root=out)
    native = service.runner.resolve_executable_path()
    if not service.runner.mixed_sampler_installed():
        raise SystemExit("Native integration requires the optional mixed-scale executable. "
                         "Use --availability-only for the standard installation check.")
    mixed = native.with_name("BayesTraitsV5-mixed.exe")
    fixture = ROOT / "examples/tutorials/corHMM_Primates"
    tree = Tree(TreeReader().read_tree(str(fixture / "tree.nwk")), format=1)
    matrix = CsvMatrixReader().read(str(fixture / "traits.csv"))
    records = service.dataset_builder.build_node_records(tree, {s: s for s in tree.get_leaf_names()})
    ids = [r["display_node_id"] for r in records]
    base = BayesTraitsConfig(trait_columns=["T1"], analysis_method="MCMC", selected_node_ids=ids,
                             stones="", independent_chains=3, iterations=20000, burnin=2000,
                             sample_frequency=100, random_seed=2611301)
    dialog = BayesTraitsConfigDialog(["T1"], records, config=base)
    dialog.show()
    app.processEvents()
    assert dialog.sampler_combo.isVisible() and dialog.sampler_combo.currentData() == "standard"
    dialog.sampler_combo.setCurrentIndex(dialog.sampler_combo.findData("mixed_binary"))
    dialog.accept()
    cfg = dialog.config()
    assert cfg.rate_sampler == "mixed_binary" and cfg.independent_chains == 3
    verify_launch_pin(out, cfg)
    preset = json.loads(cfg.to_preset_json_text())
    args = dict(trait_columns=["T1"], node_ids=ids, base_config=cfg)
    assert BayesTraitsConfig.from_preset_json_text(json.dumps(preset), **args).rate_sampler == "mixed_binary"
    del preset["config"]["rate_sampler"]
    assert BayesTraitsConfig.from_preset_json_text(json.dumps(preset), **args).rate_sampler == "standard"
    for kwargs in [dict(use_tree_collection=True), dict(analysis_method="ML"), dict(revjump_hp="RevJumpHP exp 0 10"),
                   dict(extra_commands="PriorAll exp 0.05"), dict(model="CONTINUOUS_RANDOM_WALK"),
                   dict(restrict_all="RestrictAll 1"), dict(fossil_states={"85": "1"})]:
        with TestCase().assertRaisesRegex(ValueError, "Mixed-scale"):
            replace(cfg, **kwargs).validate()
    other = deepcopy(matrix)
    other.rows[0]["T1"] = "2"
    with TestCase().assertRaisesRegex(ValueError, "three|found 3"):
        service.analyze(reference_tree=tree, matrix=other, config=cfg, run_name="three_states")
    result = service.analyze(reference_tree=tree, matrix=matrix, config=cfg, run_name="mixed")
    folder = out / "mixed"
    _, stats = verify("binary", tree, matrix, result, folder, list(range(2000, 20001, 100)))
    assert stats["internal_nodes"] == 58 and stats["table_max_abs_error"] <= 1e-4
    ref = result.model_statistics["binary_rate_reference"]
    expected = {"q01": 5.8165369414, "q10": 9.8313724668}
    assert all(abs(r["integrated_mean"] / expected[r["rate"]] - 1) < 1e-5 for r in ref["rates"])
    table = next(t for t in ResultTableService().from_result(result, trait=True)["tables"]
                 if t["title"] == "Transition rate estimates")
    assert len(table["rows"]) == 2 and all(len(row) == 6 for row in table["rows"])
    assert table["rows"][0][2:] == [ref["rates"][0]["integrated_mean"]] + ref["rates"][0]["chain_means"]
    project_rate_checks(out, fixture, tree, matrix, cfg, native)
    diag = result.model_statistics["bayestraits_chain_diagnostics"]
    assert diag["count"] == 3 and diag["reported_chain"] == 1
    for record in diag["chains"]:
        chain = (folder / record["log"]).parent
        manifest = json.loads((chain / "bayestraits_manifest.json").read_text(encoding="utf-8"))
        provenance = json.loads((chain / "rasp5_provenance.json").read_text(encoding="utf-8"))
        assert Path(manifest["engine"]["executable_path"]) == mixed
        assert manifest["engine"]["extra_argv"] == provenance["extra"]["extra_argv"] == ["--rasp-binary-moves"]
        assert manifest["config"]["rate_sampler"] == "mixed_binary" and provenance["engines"][0]["sha256"]
        recorded_engine(chain, provenance["engines"][0]["sha256"].lower(), [MIXED_FLAG])
        with TestCase().assertRaisesRegex(ValueError, "fingerprint"):
            recorded_engine(chain, STOCK_SHA, [MIXED_FLAG])
    with TestCase().assertRaisesRegex(ValueError, "Unverified historical"):
        recorded_engine(out / "no_record", STOCK_SHA, [])
    stock_cfg = replace(cfg, rate_sampler="standard", independent_chains=1)
    stock_result = service.analyze(reference_tree=tree, matrix=matrix, config=stock_cfg, run_name="stock")
    for r in (stock_result, result):
        ref = r.model_statistics["binary_rate_reference"]
        assert ref["node_state"] == "1" or ref["node_state"] == "0"
        prob = ref["node_probabilities"]["85"]
        assert abs((prob if ref["node_state"] == "1" else 1-prob) - .9263) < .0001
        check_table = next(t for t in ResultTableService().from_result(r, trait=True)["tables"]
                           if t["title"] == "Node probability check")
        assert len(check_table["rows"]) == 58
        lookup = {n.display_node_id: n.state_supports for n in r.node_results.values()}
        for node, label, native_value, integrated, delta in check_table["rows"]:
            assert native_value == lookup[str(node)][label] and integrated == 100 * ref["node_probabilities"][str(node)]
            assert abs(native_value-integrated) == delta
    subset = replace(stock_cfg, selected_node_ids=["85"])
    isolated_node = service.analyze(reference_tree=tree, matrix=matrix, config=subset, run_name="one_node")
    assert set(isolated_node.model_statistics["binary_rate_reference"]["node_probabilities"]) == {"85"}
    custom = service.analyze(reference_tree=tree, matrix=matrix, config=replace(subset, extra_commands="PriorAll exp 0.05"),
                             run_name="custom_prior")
    assert "binary_rate_reference" not in custom.model_statistics
    with patch.dict("application.services.bayestraits_analysis_service.VERIFIED_ENGINES", {}, clear=True):
        unverified = service.analyze(reference_tree=tree, matrix=matrix, config=replace(subset, rate_sampler="mixed_binary"),
                                     run_name="unverified_integration")
        assert unverified.node_results and unverified.model_statistics["binary_rate_reference"]["status"] == "unavailable"
    stock = json.loads((out / "stock/bayestraits_manifest.json").read_text(encoding="utf-8"))["engine"]
    assert Path(stock["executable_path"]) == native and stock["extra_argv"] == []
    # Rate proposals must be rejected, not silently ignored, by the native binary too.
    inputs = (folder / "trait.ini").read_text().replace("AddTag", "Restrict q01 q10\nAddTag", 1)
    r = subprocess.run([str(mixed), "trait.trees", "trait.dat", "--rasp-binary-moves"],
                       cwd=folder, input=inputs, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=10)
    assert r.returncode != 0 and "two free rates" in r.stderr
    service.analyze(reference_tree=tree, matrix=matrix, config=replace(cfg, independent_chains=1,
                    stones="stones 5 1000"), run_name="stones")
    assert list((out / "stones").glob("*Stones.txt"))
    placebo = out / "isolated" / native.name
    placebo.parent.mkdir()
    shutil.copy2(native, placebo)
    service.runner.set_executable_path(placebo)
    standalone = service.analyze(reference_tree=tree, matrix=matrix, config=subset, run_name="public_only")
    from gui.widgets.analysis_result_summary import AnalysisResultSummary
    panel = AnalysisResultSummary()
    panel._show_data(ResultTableService().from_result(standalone, trait=True))
    panel.show()
    panel.table_choice.setCurrentText("Node probability check")
    app.processEvents()
    assert panel.table.isVisible() and panel.proxy.rowCount() == 1 and panel.proxy.columnCount() == 5
    assert panel.proxy.index(0, 0).data() == "85"
    panel.table_choice.setCurrentText("Transition rate estimates")
    assert panel.proxy.rowCount() == 2
    panel.close()
    with TestCase().assertRaisesRegex(RuntimeError, "not installed"):
        service.analyze(reference_tree=tree, matrix=matrix, config=cfg, run_name="unavailable")
    shutil.copy2(native, placebo.with_name(mixed.name))
    with TestCase().assertRaisesRegex(RuntimeError, "does not identify"):
        service.analyze(reference_tree=tree, matrix=matrix, config=cfg, run_name="wrong_binary")
    print("PASS: GUI, old/new presets, native restrictions, 3-chain provenance, unmodified stock, "
          "stepping stones, fail-closed routing, all 58 node tables, numerical rate table and saved project replay.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--availability-only", action="store_true", help="Test preset handling without native sampling")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        check_sampler_availability(Path(tmp))
        if not args.availability_only:
            analytic_rate_checks()
            check(Path(tmp))
