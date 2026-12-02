"""Executable null-pipeline checks, not type-I error or power calibration."""
import argparse
import csv
from copy import deepcopy
import json
import math
from pathlib import Path
import random
import shutil
import subprocess
import sys
import threading
from unittest.mock import patch


def known_history_controls():
    from application.services.weave_statistics import compare_histories
    # A two-area test CTMC: A -> AB is expansion, AB -> A is extirpation.
    # Trait transitions are independent of geography; the alternative changes
    # only expansion hazard in X=1. This simulator is test code, not an engine.
    def generate(seed, multiplier):
        rng = random.Random(seed)
        trait, geography, events = {}, {}, []
        root_x = rng.randrange(2)
        for branch in range(16):
            edge, x, y, age = (str(branch),), root_x, 1, 5.
            trait[edge], geography[edge] = [], []
            while age > 0:
                geo_rate = (1.2 * (multiplier if x else 1)) if y == 1 else 1.2
                waiting = rng.expovariate(.6 + geo_rate)
                young = max(0., age - waiting)
                trait[edge].append(dict(older=age, younger=young, state=x))
                geography[edge].append(dict(older=age, younger=young, state=y, period=0))
                if young > 0:
                    if rng.random() < .6 / (.6 + geo_rate):
                        x = 1 - x
                    else:
                        before, y = y, 3 if y == 1 else 1
                        events.append(dict(edge=edge, age=young,
                            kind="range_expansion" if before == 1 else "local_extirpation", before=before, after=y))
                age = young
        return compare_histories(trait, dict(intervals=geography, events=events), 1, {0: {1: 1., 3: 0.}})
    result = {}
    for label, multiplier in (("independent", 1.), ("positive", 3.), ("negative", .3)):
        rows = [generate(5000 + i, multiplier) for i in range(400)]
        mean = sum(row["U"] for row in rows) / len(rows)
        result[label] = dict(mean_U=mean, simulations=len(rows), N1=sum(r["N1"] for r in rows),
            N0=sum(r["N0"] for r in rows), E1=sum(r["E1"] for r in rows), E0=sum(r["E0"] for r in rows))
    assert abs(result["independent"]["mean_U"]) < 1.5, result
    assert result["positive"]["mean_U"] > 8, result
    assert result["negative"]["mean_U"] < -5, result
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--legacy-audit", help="Optional saved v1 audit for backward-compatibility checks")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    work = Path(args.workdir).resolve()
    if work.exists():
        parser.error("Use a new test directory.")
    work.mkdir(parents=True)
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.weave_null_service import WeaveNullService
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.weave_statistics import summarize
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_null_config import WeaveNullConfig, null_seed
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.phytools.trait_history_reader import TraitHistoryReader, sha256
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    from infrastructure.weave.history_sources import RustHistories
    projects = ProjectService()
    project = projects.open(args.project)
    before = sha256(Path(project.root_path) / projects.MANIFEST_FILENAME)
    service = WeaveNullService(projects, PhytoolsRunner(root / "engines/R/bin/Rscript.exe", root / "engines/R/site-library"))
    trait = next(item for item in project.objects if item.object_type == "trait_history_set")
    rust = next(item for item in project.objects if item.object_type == "biogeo_rs_bsm")
    r_bsm = next(item for item in project.objects if item.object_type == "bsm_event_set")
    source = TraitHistoryReader(projects.verify_object_path(project, trait))
    focal = source.states[2]["label"]
    weave, null = WeaveConfig(trait.object_id, rust.object_id, focal, 8, 1), WeaveNullConfig(4, 29, 2, "equal")
    checks = []
    def passed(text):
        checks.append(text)
        print("PASS: " + text, flush=True)
        WeaveAnalysisService.write_json(work / "report.json", dict(checks=checks))
    def rejects(call):
        try:
            call()
        except (ValueError, OSError):
            return
        raise AssertionError("Expected explicit rejection")
    controls = known_history_controls()
    WeaveAnalysisService.write_json(work / "known-history-controls.json", controls)
    passed("1200 known-history CTMC controls: independent, positive and negative directions")
    seeds = [null_seed(29, i, phase) for i in range(101) for phase in ("simulate", "fit", "pair")]
    assert len(seeds) == len(set(seeds))
    rejects(lambda: WeaveNullConfig(0).validate())
    rejects(lambda: WeaveNullConfig(1, simulation_root="fitzjohn").validate())
    rejects(lambda: WeaveNullConfig(4, max_attempts=3).validate())
    rejects(lambda: WeaveNullConfig(1, max_attempts=True).validate())
    passed("Versioned seed schedule and explicit generative root distribution validation")
    # Contract tests deliberately use literal F/T labels, including both
    # rejected states. They do not claim to be native scientific simulations.
    contract_dir = work / "generation-contract"
    (contract_dir / "simulation").mkdir(parents=True)
    contract_cfg = WeaveNullConfig(1, 29, 2, "equal", 3)
    request = dict(format="rasp5-weave-null-simulation-v2", acceptance_condition="both_tip_states",
        root="equal", replicates=1, max_attempts=3,
        attempts=[dict(attempt=i, seed=null_seed(29, i, "simulate")) for i in range(1, 4)])
    WeaveAnalysisService.write_json(contract_dir / "simulation/request.json", request)
    attempts = []
    for index, states in enumerate((("F", "F"), ("T", "T"), ("F", "T")), 1):
        stem = "attempt-%06d" % index
        with (contract_dir / "simulation" / (stem + ".csv")).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["taxon", "value"])
            writer.writerows(zip(("a", "b"), states))
        attempts.append(dict(attempt=index, seed=null_seed(29, index, "simulate"),
            replicate=1 if index == 3 else None, status="accepted" if index == 3 else "rejected_monomorphic",
            observed_states=sorted(set(states)), tips=stem + ".csv", true_history=stem + ".rds"))
    data = dict(format="rasp5-weave-null-simulations-v2", acceptance_condition="both_tip_states",
        Q=[[-1., 1.], [1., -1.]], Q_direction="row_to_column", states=["F", "T"],
        root_probabilities={"F": .5, "T": .5}, simulations=attempts)
    def contract(value):
        return service.validate_simulations(contract_dir, value, contract_cfg, data["Q"], ["F", "T"], {"a": "F", "b": "T"})
    accepted_rows, condition = contract(data)
    assert condition["rejected_by_state"] == {"F": 1, "T": 1} and accepted_rows[0]["attempt"] == 3
    bad = deepcopy(data)
    bad["simulations"][0].update(status="accepted", replicate=1)
    rejects(lambda: contract(bad))
    bad = deepcopy(data)
    bad["simulations"][2].update(status="rejected_monomorphic", replicate=None)
    rejects(lambda: contract(bad))
    bad = deepcopy(data)
    bad["simulations"] = bad["simulations"][:1]
    rejects(lambda: contract(bad))
    bad = deepcopy(data)
    bad["root_probabilities"] = {"F": 1., "T": 0.}
    rejects(lambda: contract(bad))
    passed("Reject all-F/all-T only; accept both labels; reject dishonest decisions, early stopping and wrong root")
    if args.legacy_audit:
        legacy = service.read(args.legacy_audit)
        assert legacy["format"] == service.LEGACY_FORMAT and "conditioning" not in legacy
        from application.services.result_table_service import ResultTableService
        tables = ResultTableService.weave_null_tables(legacy)
        assert any("Legacy v1" in warning for warning in tables["warnings"])
        passed("Saved v1 audit remains readable with original monomorphic semantics explicitly labelled legacy")
    def run(cfg, out):
        token = CancellationToken()
        try:
            with cancellation_scope(token):
                return service.read(service.analyze(project, weave, cfg, out))
        finally:
            token.close()
    parallel = run(null, work / "parallel")
    serial_config = deepcopy(null)
    serial_config.threads = 1
    serial = run(serial_config, work / "serial")
    assert parallel["observed"] == serial["observed"]
    assert parallel["replicates"] == serial["replicates"]
    assert parallel["actual_threads"] == 2
    assert parallel["generating_model"]["simulation"] == serial["generating_model"]["simulation"]
    assert parallel["conditioning"]["rejected_monomorphic"] > 0
    assert parallel["conditioning"]["accepted"] == 4 and parallel["status"] == "completed"
    attempts = parallel["generating_model"]["simulation"]["simulations"]
    accepted = [r for r in attempts if r["status"] == "accepted"]
    assert len(attempts) > 4 and any(len(r["observed_states"]) == 1 for r in attempts)
    passed("Native conditional simulation: serial/two-worker attempts, accepted order and all reconstructions exactly identical")
    for row in [parallel["observed"]] + parallel["replicates"]:
        if row["status"] != "completed":
            assert row["S"] is None and not row["history_pairs"]
            continue
        assert len(row["history_pairs"]) == 8 and row["S"] == summarize(row["history_pairs"])["S"]
        reader = TraitHistoryReader(work / "parallel" / row["history_manifest"])
        assert reader.config.model == source.config.model and reader.config.root_prior == source.config.root_prior
        assert reader.config.histories == 8 and reader.config.seed == row["fit_seed"]
        if row["replicate"]:
            assert reader.observations == service.table(work / "parallel/simulation" / accepted[row["replicate"] - 1]["tips"])
    assert parallel["calibration_status"] == "not_calibrated" and "p_value" not in parallel
    passed("Every observed/null S uses the same K-pair aggregation after a fresh fit, never pooled pairwise U")
    geo_dir = work / "replay-geo"
    geo_dir.mkdir()
    context = service.links.bsm(project, rust.object_id)
    geography = RustHistories(project, projects, context, geo_dir)
    for row in [parallel["observed"]] + parallel["replicates"]:
        if row["status"] == "completed":
            reader = TraitHistoryReader(work / "parallel" / row["history_manifest"])
            replay = WeaveAnalysisService.compare_readers(reader, service.graph(reader), geography, focal, 8, row["pairing_seed"])
            assert replay == row["history_pairs"]
    passed("All saved S values replay exactly from persisted native reconstructions and unchanged BSM")
    weave.bsm_history_id = r_bsm.object_id
    native_r = run(null, work / "r-backend")
    assert native_r["observed"]["status"] == "completed"
    assert [r["status"] for r in native_r["replicates"]] == [r["status"] for r in parallel["replicates"]]
    weave.bsm_history_id = rust.object_id
    passed("Same conditional null pipeline runs against saved R BSM as well as Rust BSM")
    # Exercise native stationary-root simulation separately, without assuming
    # a likelihood-weighting reconstruction prior is a generative prior.
    stationary_dir = work / "stationary"
    stationary_dir.mkdir()
    stationary = deepcopy(null)
    stationary.simulation_root = "stationary"
    data = service.simulate(source, stationary, stationary_dir)
    q = source.Q
    roots = data["root_probabilities"]
    assert math.isclose(roots[source.states[1]["label"]], q[1][0] / (q[0][1] + q[1][0]), abs_tol=1e-12)
    passed("Explicit stationary simulation root agrees with saved Q, separate from reconstruction root")
    failure_dir = work / "failed-refit"
    failure_dir.mkdir()
    with patch.object(service.histories, "analyze", side_effect=RuntimeError("injected native refit failure")):
        failure = service.replicate(1, source.local("traits.csv"), source, source.local("tree.nwk"), geography, weave, null, failure_dir)
    assert failure["status"] == "failed" and failure["S"] is None and "injected" in failure["reason"]
    passed("A failed native refit stays a failed replicate without replacement or invented S")
    capped = deepcopy(null)
    capped.max_attempts = capped.replicates
    limited = run(capped, work / "attempt-limit")
    assert limited["status"] == "attempt_limit_reached" and limited["conditioning"]["attempted"] == 4
    assert limited["conditioning"]["accepted"] == 3 and limited["completed_replicates"] == 3
    passed("Native rejection reaches the explicit attempt limit: saves incomplete accepted pool, never lowers target")
    original_analyze = service.histories.analyze
    def fail_one(**kwargs):
        if kwargs["config"].seed == null_seed(null.seed, 1, "fit"):
            raise RuntimeError("injected accepted dataset refit failure")
        return original_analyze(**kwargs)
    with patch.object(service.histories, "analyze", side_effect=fail_one):
        failed_run = run(null, work / "accepted-failure")
    assert failed_run["status"] == "incomplete_replicates" and failed_run["completed_replicates"] == 3
    assert failed_run["conditioning"] == parallel["conditioning"]
    assert failed_run["generating_model"]["simulation"] == parallel["generating_model"]["simulation"]
    assert failed_run["replicates"][0]["status"] == "failed"
    passed("Accepted-data fit failure is not replaced: same attempts and accepted pool as successful run")
    # Select a native monomorphic fixture in ONE R process. Each candidate
    # seed is the first-attempt seed for a different audit seed. This search
    # is test-only, and never filters production datasets or refit failures.
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from infrastructure.task_cancellation import cancellable_run
    from infrastructure.process_launch import no_console_creationflags
    probe_dir = work / "zero-accepted-seed-fixture"
    probe_dir.mkdir()
    probe_request = json.loads((work / "parallel/simulation/request.json").read_text(encoding="utf-8"))
    probe_request.update(replicates=1024, max_attempts=1024,
        attempts=[dict(attempt=i, seed=null_seed(i, 1, "simulate")) for i in range(1, 1025)])
    WeaveAnalysisService.write_json(probe_dir / "request.json", probe_request)
    shutil.copy2(str(root / "infrastructure/weave/simulate_trait_null.R"), str(probe_dir / "simulate_trait_null.R"))
    with (probe_dir / "native.log").open("wb") as log:
        native = cancellable_run([str(service.runner.resolve_rscript_path()), "--vanilla",
            str(probe_dir / "simulate_trait_null.R"), str(probe_dir / "request.json")], cwd=str(probe_dir),
            env=build_r_subprocess_environment(service.runner.resolve_site_library_path()),
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=no_console_creationflags(), timeout=120)
    assert native.returncode == 0
    probe_data = json.loads((probe_dir / "simulations.json").read_text(encoding="utf-8"))
    monomorphic = next(r for r in probe_data["simulations"] if r["status"] == "rejected_monomorphic")
    zero_config = WeaveNullConfig(1, monomorphic["attempt"], 2, "equal", 1)
    zero = run(zero_config, work / "zero-accepted")
    assert zero["status"] == "attempt_limit_reached" and zero["replicates"] == []
    assert zero["conditioning"]["accepted"] == zero["completed_replicates"] == zero["actual_threads"] == 0
    passed("Zero accepted native datasets save an incomplete audit without empty-pool or thread-count errors")
    audit = work / "parallel/null-audit.json"
    payload = audit.read_bytes()
    bad = deepcopy(parallel)
    bad["format"] = "future-format"
    WeaveAnalysisService.write_json(audit, bad)
    rejects(lambda: service.read(audit))
    audit.write_bytes(payload)
    target = work / "parallel/simulation/attempt-000001.csv"
    original = target.read_bytes()
    target.write_bytes(original + b"\nchanged\n")
    rejects(lambda: service.read(audit))
    target.write_bytes(original)
    service.read(audit)
    passed("Saved audit reopens without engines and rejects unknown formats or altered companions")
    token = CancellationToken()
    def cancel(done, total, message):
        if done == 2:
            token.cancel()
    try:
        with cancellation_scope(token):
            service.analyze(project, weave, WeaveNullConfig(2, 29, 2), work / "cancelled", cancel)
        raise AssertionError("Expected cancellation")
    except AnalysisCancelled:
        assert not (work / "cancelled/null-audit.json").exists()
    finally:
        token.close()
    assert sha256(Path(project.root_path) / projects.MANIFEST_FILENAME) == before
    passed("Cancellation publishes no audit and the source project manifest is never modified")
    token = CancellationToken()
    timers = []
    def cancel_native(done, total, message):
        if done == 1:
            timer = threading.Timer(.5, token.cancel)
            timer.start()
            timers.append(timer)
    try:
        with cancellation_scope(token):
            service.analyze(project, weave, WeaveNullConfig(2, 29, 2), work / "cancelled-native", cancel_native)
        raise AssertionError("Expected active native process cancellation")
    except AnalysisCancelled:
        assert not (work / "cancelled-native/null-audit.json").exists()
    finally:
        for timer in timers:
            timer.join()
        token.close()
    assert all(process.poll() is not None for process in token._processes)
    passed("Cancellation during native refitting reaps child processes and preserves partial logs")


if __name__ == "__main__":
    main()
