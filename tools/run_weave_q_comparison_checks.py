"""Paired known-Q controls: implementation tests, not scientific calibration."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", required=True)
    p.add_argument("--workdir", required=True)
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.weave_calibration_service import WeaveCalibrationService, summarize_paired, validate_design
    from application.services.weave_null_service import WeaveNullService
    from domain.models.weave_config import WeaveConfig
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    from tools.check_weave_q_comparison_results import verify
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True, exist_ok=False)
    checks = []
    def passed(label):
        checks.append(label)
        WeaveAnalysisService.write_json(work / "report.json", dict(checks=checks))
        print("PASS: " + label, flush=True)
    def rejects(call):
        try:
            call()
        except (ValueError, OSError):
            return
        raise AssertionError("Expected explicit rejection")
    cfg = json.loads((root / "tools/weave_calibration_designs/paired-q-20261021/smoke.json").read_text(encoding="utf-8"))
    cfg.update(inner_replicates=3, pairs=3, threads=2, alpha=.25)
    cfg["scenarios"] = [dict(name="ER", q01=.2, q10=.2, fit_model="ER"),
                        dict(name="ARD", q01=1., q10=.1, fit_model="ARD")]
    validate_design(cfg)
    rejects(lambda: validate_design(dict(cfg, simulation_root="stationary")))
    rejects(lambda: WeaveNullService.validate_known_Q([[0., -1.], [1., -1.]]))
    rejects(lambda: WeaveNullService.validate_known_Q([[0., 0.], [0., 0.]]))
    rejects(lambda: WeaveNullService.validate_known_Q([[float("nan"), 1.], [1., -1.]]))
    passed("Paired protocol requires equal roots and valid explicit generating Q")
    def row(p, o):
        def arm(value):
            return dict(status="inner_failed" if value is None else "evaluable", candidate_reject=value)
        return dict(arm(p), oracle=arm(o))
    counts = summarize_paired([row(True, False), row(False, True), row(True, True), row(False, False), row(None, False)], 6)
    assert counts["cells"] == dict(plugin_only=1, oracle_only=1, both=1, neither=1)
    assert counts["complete_pairs"] == 4 and counts["unavailable_pairs"] == 1
    assert counts["plugin_minus_oracle"] == 0. and counts["plugin"]["not_generated"] == 1
    assert counts["oracle"]["evaluable"] == 5
    passed("Hand-counted paired table, arm-specific missingness and planned denominators")
    projects = ProjectService()
    project = projects.open(args.project)
    service = WeaveCalibrationService(projects, PhytoolsRunner(root / "engines/R/bin/Rscript.exe", root / "engines/R/site-library"))
    trait = next(i for i in project.objects if i.object_type == "trait_history_set")
    geo = next(i for i in project.objects if i.object_type == "biogeo_rs_bsm")
    from infrastructure.phytools.trait_history_reader import TraitHistoryReader
    reader = TraitHistoryReader(projects.verify_object_path(project, trait))
    weave = WeaveConfig(trait.object_id, geo.object_id, reader.states[2]["label"], 3, 1)
    def run(design, directory, callback=None):
        token = CancellationToken()
        try:
            with cancellation_scope(token):
                return service.analyze(project, weave, design, directory, callback)
        finally:
            token.close()
    parallel_path = run(cfg, work / "parallel")
    parallel = service.read(parallel_path)
    assert parallel["status"] == "finished"
    verify(parallel_path)
    for scenario in parallel["scenarios"]:
        trial = scenario["trials"][0]
        d = parallel_path.parent / scenario["name"] / "trial-000001"
        plugin = service.null.read(d / "inner/null-audit.json")
        oracle = service.null.read(d / "oracle/null-audit.json")
        assert plugin["observed"] == oracle["observed"]
        assert plugin["generating_model"]["Q"] == trial["fitted_Q"]
        assert oracle["generating_model"]["Q"] == scenario["generating_Q"]
        assert oracle["generating_model"]["Q"] != trial["fitted_Q"]
        for rep in oracle["replicates"]:
            assert rep["status"] == "completed" and rep["fit_Q"] is not None
    passed("Real ER/ARD paired native runs share exact observed histories while independently refitting both arms")
    serial_path = run(dict(cfg, threads=1), work / "serial")
    serial = service.read(serial_path)
    for a, b in zip(parallel["scenarios"], serial["scenarios"]):
        assert a["trials"] == b["trials"] and a["paired_summary"] == b["paired_summary"]
    passed("Serial and two-worker native results and paired scores match")
    moved = work / "relocated Chinese project"
    shutil.copytree(str(parallel_path.parent), str(moved))
    with patch.object(subprocess, "Popen", side_effect=AssertionError("No engine on reopen")):
        assert service.read(moved / "calibration.json")["scenarios"] == parallel["scenarios"]
    passed("Relocated saved paired results reopen without engine execution")
    bad = deepcopy(parallel)
    bad["scenarios"][0]["paired_summary"]["complete_pairs"] += 1
    bad_path = parallel_path.parent / "mutated.json"
    WeaveAnalysisService.write_json(bad_path, bad)
    rejects(lambda: service.read(bad_path))
    # Exercise semantic oracle validation independently of the outer manifest hash gate.
    original = parallel["scenarios"][0]["trials"][0]
    trial_dir = parallel_path.parent / "ER/trial-000001"
    bad = deepcopy(original)
    bad["oracle"]["candidate"]["score"] = .123
    rejects(lambda: service.validate_oracle(bad, trial_dir, cfg, parallel["scenarios"][0]["generating_Q"], set(), "ER/trial-000001"))
    rejects(lambda: service.validate_oracle(original, trial_dir, cfg, [[-.3, .3], [.3, -.3]], set(), "ER/trial-000001"))
    passed("Changed paired counts, oracle scores and true-Q binding rejected")
    # No extra native work: inject arm failure after a real source audit exists.
    copied = work / "failed-arm"
    shutil.copytree(str(trial_dir / "source-fit"), str(copied / "source-fit"))
    shutil.copytree(str(trial_dir / "inner"), str(copied / "inner"))
    class Geo:
        paths = []
    with patch.object(service.null, "_analyze_prepared", side_effect=RuntimeError("injected oracle failure")):
        result = service.oracle_arm(original, Geo(), weave, cfg, cfg["scenarios"][0], copied, lambda *a: None)
    assert result["status"] == "inner_failed" and result["candidate_reject"] is None
    passed("Oracle failure retained as unavailable without replacement")
    cancelled = work / "cancelled-arm"
    shutil.copytree(str(trial_dir / "source-fit"), str(cancelled / "source-fit"))
    shutil.copytree(str(trial_dir / "inner"), str(cancelled / "inner"))
    with patch.object(service.null, "_analyze_prepared", side_effect=AnalysisCancelled("cancel")):
        try:
            service.oracle_arm(original, Geo(), weave, cfg, cfg["scenarios"][0], cancelled, lambda *a: None)
        except AnalysisCancelled:
            pass
        else:
            raise AssertionError("Cancellation swallowed")
    assert not (cancelled / "oracle/null-audit.json").exists()
    passed("Cancellation propagates without publishing an oracle completion")


if __name__ == "__main__":
    main()
