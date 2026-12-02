"""Executable prospective-plan, resume, denominator and child-cancel checks."""
import argparse
from copy import deepcopy
import ctypes
import json
import math
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"tools"))
import run_weave_epoch_campaign as campaign
from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
from tools.weave_forward import save


def rejects(fn, exception=ValueError):
    try:
        fn()
    except exception:
        return
    raise AssertionError("Expected rejection")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=False)
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    checks = []
    def passed(name):
        checks.append(name)
        save(root/"report.json", dict(checks=checks, status="running"))
        print("PASS: "+name, flush=True)
    for n, duration in ((8, 14.), (32, 37.2)):
        tree = Tree(campaign.balanced_tree(n), format=1)
        assert len(tree) == n and len(set(tree.get_leaf_names())) == n
        assert all(math.isclose(tree.get_distance(tip), 3., abs_tol=1e-12) for tip in tree)
        assert math.isclose(sum(node.dist for node in tree.traverse() if not node.is_root()), duration)
    rejects(lambda: campaign.balanced_tree(16))
    passed("8/32-tip fixtures have distinct tips, positive durations and equal root age 3")
    plan = campaign.make_plan(20, 5)
    assert len(plan) == 16 and len({p["id"] for p in plan}) == 16
    assert len({p["forward_seed"] for p in plan}) == 16
    seeds = [p["audit_seed_base"]+i for p in plan for i in range(1, p["count"]+1)]
    assert len(seeds) == len(set(seeds)) == 80
    for name in campaign.SCENARIOS:
        assert [i for p in plan if p["scenario"] == name for i in range(p["first"],p["first"]+p["count"])] == list(range(1,21))
    assert [p["count"] for p in campaign.make_plan(7,5) if p["scenario"] == "n8-m1"] == [5,2]
    rejects(lambda: campaign.make_plan(0,5))
    passed("Prospective IDs and both seed schedules are unique, fixed and complete including remainder chunks")
    options = dict(outer=2, chunk=1, inner=19, histories=8, threads=2, jobs=1, max_attempts=1000)
    class Disk:
        free = 10*1024**3
    with patch.object(campaign.shutil, "disk_usage", return_value=Disk()):
        data = campaign.initialize(root/"saved", options, False)
    for name in ("application/services/trait_history_service.py",
                 "application/services/biogeo_rs_single_model_service.py",
                 "engines/biogeobears/bgb_runner.R", "biogeo-cli.exe", "Rscript.exe"):
        assert any(p.endswith(name) for p in data["implementation"]), name
    assert campaign.initialize(root/"saved", options, True) == data
    rejects(lambda: campaign.initialize(root/"saved", options, False), FileExistsError)
    changed = deepcopy(options)
    changed["inner"] = 99
    rejects(lambda: campaign.initialize(root/"saved", changed, True))
    with patch.object(campaign, "source_files", return_value={}):
        rejects(lambda: campaign.initialize(root/"saved", options, True))
    tree_path = root/"saved/inputs/n32.nwk"
    original = tree_path.read_bytes()
    tree_path.write_bytes(original+b" ")
    rejects(lambda: campaign.initialize(root/"saved", options, True))
    tree_path.write_bytes(original)
    passed("Resume binds immutable designs, trees, implementation and options; no overwrite or version mixing")
    row = data["plan"][0]
    target = root/"saved/chunks"/row["id"]/"attempt-001"
    target.mkdir(parents=True)
    save(target/"experiment.json", dict(status="complete"))
    fake = (dict(records=[]), dict(totals={}))
    with patch.object(campaign, "validate_chunk", return_value=fake), patch.object(campaign, "command", side_effect=AssertionError("Must not run")):
        binding = campaign.run_chunk(root/"saved", row, options)
        assert binding["reused"]
        (target/"experiment.json").unlink()
        rejects(lambda: campaign.run_chunk(root/"saved", row, options, binding), FileNotFoundError)
        (target/"experiment.json").write_text("{", encoding="utf-8")
        rejects(lambda: campaign.run_chunk(root/"saved", row, options, binding))
    save(target/"experiment.json", dict(status="complete"))
    extra = target.parent/"attempt-002"
    extra.mkdir()
    save(extra/"experiment.json", dict(status="complete"))
    rejects(lambda: campaign.run_chunk(root/"saved", row, options))
    save(extra/"experiment.json", dict(status="cancelled"))
    save(target/"experiment.json", dict(status="failed"))
    rejects(lambda: campaign.run_chunk(root/"saved", row, options))
    passed("Completed chunks are checked/reused; duplicate completions and scientific failures are not retried")
    passed("Previously verified output bindings reject missing or corrupt receipts instead of rerunning samples")
    atomic = root/"atomic.json"
    save(atomic, dict(status="running"))
    with patch.object(Path, "replace", side_effect=OSError("interrupt before atomic replace")):
        rejects(lambda: save(atomic, dict(status="complete")), OSError)
    assert json.loads(atomic.read_text())["status"] == "running"
    save(atomic, dict(status="complete"))
    assert json.loads(atomic.read_text())["status"] == "complete"
    interrupted_row = data["plan"][2]
    interrupted = root/"saved/chunks"/interrupted_row["id"]/"attempt-001"
    interrupted.mkdir(parents=True)
    (interrupted/"experiment.json").write_text("{", encoding="utf-8")
    state_path = interrupted.parent/"attempt-001-state.json"
    save(state_path, dict(status="cancelled"))
    with patch.object(campaign, "command", side_effect=RuntimeError("replay allowed")):
        rejects(lambda: campaign.run_chunk(root/"saved", interrupted_row, options), RuntimeError)
    save(state_path, dict(status="exited", exit_code=1))
    rejects(lambda: campaign.run_chunk(root/"saved", interrupted_row, options))
    passed("Atomic receipts preserve the last valid checkpoint; only recorded interruptions may replay truncated receipts")
    with campaign.campaign_lock(root/"lock-test"):
        rejects(lambda: campaign.campaign_lock(root/"lock-test").__enter__())
    with campaign.campaign_lock(root/"lock-test"):
        pass
    passed("Windows campaign lock prevents a second coordinator and releases for subsequent resume")
    native_fixture = root/"convergence-fixture"
    (native_fixture/"forward").mkdir(parents=True)
    frozen = root/"saved/inputs"/(row["id"]+".json")
    cfg = campaign.load_design(frozen)
    (native_fixture/"forward/tree.nwk").write_bytes(Path(cfg["tree"]).read_bytes())
    cfg["tree"] = str(native_fixture/"forward/tree.nwk")
    save(native_fixture/"forward/design.json", cfg)
    report_path = native_fixture/"reconstructions/sample-000001/report.json"
    report_path.parent.mkdir(parents=True)
    save(report_path, dict(status="failed"))
    metadata = report_path.parent/"reconstruction project/runs/test/biogeo-rs-single/result/metadata.tsv"
    metadata.parent.mkdir(parents=True)
    failure_result = dict(requested=row["count"], B=options["inner"], K=options["histories"],
        audit_seed_base=row["audit_seed_base"], records=[dict(reconstruction_status="failed",
        reconstruction_report=report_path.relative_to(native_fixture).as_posix())])
    with patch.object(campaign, "read_receipt", return_value=failure_result), patch.object(campaign, "verify", return_value={}):
        metadata.write_text("key\tvalue\nformat\tbiogeo-analysis-result-v3\noptimization_converged\tfalse\n", encoding="ascii")
        _, result = campaign.validate_chunk(native_fixture, row, options, frozen)
        assert result["geographic_convergence"]["not_converged"] == 1
        metadata.write_text("key\tvalue\nformat\tbiogeo-analysis-result-v3\noptimization_converged\ttrue\n", encoding="ascii")
        _, result = campaign.validate_chunk(native_fixture, row, options, frozen)
        assert result["geographic_convergence"]["converged"] == 1
        metadata.unlink()
        _, result = campaign.validate_chunk(native_fixture, row, options, frozen)
        assert result["geographic_convergence"]["unavailable"] == 1
    passed("Real metadata paths distinguish geographic nonconvergence from later trait failure and missing fit data")
    sample = deepcopy(data)
    block = sample["plan"][0]
    record = dict(replicate=1, reconstruction_status="complete", audit_status="complete", scores={})
    for arm in campaign.ARMS:
        record["scores"][arm] = {r:dict(status="complete", trigger_5pct=arm == "known_epochs") for r in campaign.ROUTES}
    sample["chunks"][block["id"]] = dict(status="verified", records=[record], verification=dict(totals=dict(
        outer=1, monomorphic=0, failed=0, completed=1, attempted=57, accepted=57, rejected=0, native_refits=57)))
    summary = campaign.summarize(sample)[block["scenario"]]
    assert summary["missing_outer_ids"] == [2]
    assert summary["scores"]["known_epochs"]["reconstructed_both"]["analyzable"] == 1
    assert summary["paired"]["fitted_homogeneous"]["reconstructed_both"]["matched_only"] == 1
    record.update(inner_fit_failures=2, test_status="incomplete")
    sample["chunks"][block["id"]]["verification"]["geographic_convergence"] = dict(not_converged=1)
    counts = campaign.summarize(sample)[block["scenario"]]["counts"]
    assert counts["inner_fit_failures"] == 2 and counts["incomplete_tests"] == 1 and counts["geographic_not_converged"] == 1
    duplicate = next(p for p in sample["plan"] if p["scenario"] == block["scenario"] and p["first"] == 2)
    sample["chunks"][duplicate["id"]] = deepcopy(sample["chunks"][block["id"]])
    sample["chunks"][duplicate["id"]]["records"][0]["replicate"] = 0
    rejects(lambda: campaign.summarize(sample))
    passed("Summary uses outer-dataset denominators and paired comparisons, never inner histories or missing IDs")
    row = data["plan"][1]
    pid_file = root/"child.pid"
    cmd = [sys.executable, "-c", "import os,time;open(%r,'w').write(str(os.getpid()));time.sleep(60)" % str(pid_file)]
    token = CancellationToken()
    timer = threading.Timer(2, token.cancel)
    start = time.monotonic()
    try:
        with patch.object(campaign, "command", return_value=cmd), cancellation_scope(token):
            timer.start()
            rejects(lambda: campaign.run_chunk(root/"saved", row, options), AnalysisCancelled)
    finally:
        timer.cancel()
        token.close()
    assert time.monotonic()-start < 20 and pid_file.is_file()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x1000, False, int(pid_file.read_text()))
    if handle:
        code = ctypes.c_ulong()
        assert kernel.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != 259
        kernel.CloseHandle(handle)
    passed("Campaign scope terminates an actual native child and retains interrupted evidence")
    directory = root/"saved/chunks"/row["id"]
    assert not (directory/"attempt-001").exists()
    before = {p.name:p.read_bytes() for p in directory.iterdir() if p.is_file()}
    with patch.object(campaign, "command", side_effect=RuntimeError("replay allowed")) as mocked:
        rejects(lambda: campaign.run_chunk(root/"saved", row, options), RuntimeError)
        assert mocked.call_args[0][3].name == "attempt-002"
    assert before == {p.name:p.read_bytes() for p in directory.iterdir() if p.is_file()}
    save(directory/"attempt-001-state.json", dict(status="exited", exit_code=1))
    with patch.object(campaign, "command", side_effect=AssertionError("Must not retry")):
        rejects(lambda: campaign.run_chunk(root/"saved", row, options))
    save(directory/"attempt-001-state.json", dict(status="cancelled"))
    save(directory/"attempt-009-command.json", ["launch interrupted before state checkpoint"])
    with patch.object(campaign, "command", side_effect=RuntimeError("replay allowed")) as mocked:
        rejects(lambda: campaign.run_chunk(root/"saved", row, options), RuntimeError)
        assert mocked.call_args[0][3].name == "attempt-010"
    passed("Pre-directory interruption preserves logs and command-only evidence; exited orphan attempts are not retried")
    save(root/"report.json", dict(checks=checks, status="complete"))


if __name__ == "__main__":
    main()
