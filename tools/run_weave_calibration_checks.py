"""Calibration implementation checks, not evidence of inferential calibration."""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists():
        parser.error("Use a fresh test directory.")
    work.mkdir(parents=True)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.weave_calibration_service import (WeaveCalibrationService, candidate_tail_score,
        summarize_trials, validate_design, calibration_seed, binomial_cp95)
    from domain.models.weave_config import WeaveConfig
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.phytools.trait_history_reader import sha256
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    projects = ProjectService()
    project = projects.open(args.project)
    original_hash = sha256(Path(project.root_path) / projects.MANIFEST_FILENAME)
    source = next(x for x in project.objects if x.object_type == "trait_history_set")
    bsm = next(x for x in project.objects if x.object_type == "biogeo_rs_bsm")
    weave = WeaveConfig(source.object_id, bsm.object_id, "yes", 4, 1)
    service = WeaveCalibrationService(projects, PhytoolsRunner(root / "engines/R/bin/Rscript.exe", root / "engines/R/site-library"))
    design = json.loads((root / "tools/weave_calibration_pilot.json").read_text(encoding="utf-8"))
    design.update(outer_replicates=2, outer_max_attempts=40, inner_replicates=3,
                  inner_max_attempts=40, pairs=4, threads=2, alpha=.25)
    design["scenarios"] = [dict(name="smoke", q01=.4, q10=.4, fit_model="ER")]
    checks = []
    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        WeaveAnalysisService.write_json(work / "report.json", dict(checks=checks))
    def rejects(call):
        try:
            call()
        except (ValueError, OSError):
            return
        raise AssertionError("Expected rejection")
    assert candidate_tail_score(1., [0., 1., 2.], "upper")["score"] == .75
    assert candidate_tail_score(1., [0., 1., 2.], "lower")["score"] == .75
    assert candidate_tail_score(-1., [-2., -1., 0., 1.], "absolute")["score"] == .8
    assert candidate_tail_score(0., [0., 0.], "upper")["score"] == 1.
    assert candidate_tail_score(10., [0., 0., 0.], "upper")["score"] == .25
    rejects(lambda: candidate_tail_score(0., [float("nan")], "upper"))
    passed("Hand-counted one/two-sided candidate ranks, inclusive ties and nonzero minimum score")
    rows = [dict(status="evaluable", candidate_reject=False) for unused in range(10)]
    summary = summarize_trials(rows, 10)
    assert math.isclose(summary["cp95_among_evaluable"][1], 1 - .025 ** .1, abs_tol=1e-12)
    missing = summarize_trials([dict(status="evaluable", candidate_reject=True),
        dict(status="evaluable", candidate_reject=False), dict(status="inner_failed", candidate_reject=None)], 4)
    assert missing["rejection_fraction_evaluable"] == .5 and missing["not_generated"] == 1
    assert missing["rejection_fraction_bounds_all_accepted"] == [1/3, 2/3]
    assert summarize_trials([], 2)["cp95_among_evaluable"] is None
    passed("Independent analytic binomial endpoint and explicit missing-outcome denominators/bounds")
    from infrastructure.process_launch import no_console_creationflags
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    expression = ('for(n in c(1,4,10,100,1000)) for(k in unique(c(0,1,floor(n/2),n-1,n))) '
        'cat(n,k,if(k==0) 0 else qbeta(.025,k,n-k+1),'
        'if(k==n) 1 else qbeta(.975,k+1,n-k),"\\n")')
    reference = subprocess.run([str(service.runner.resolve_rscript_path()), "--vanilla", "-e", "options(digits=17);" + expression],
        env=build_r_subprocess_environment(service.runner.resolve_site_library_path()),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=no_console_creationflags(), check=True)
    for line in reference.stdout.decode("utf-8").splitlines():
        n, k, low, high = map(float, line.split())
        result = binomial_cp95(int(k), int(n))
        assert math.isclose(result[0], low, abs_tol=1e-11) and math.isclose(result[1], high, abs_tol=1e-11)
    passed("Clopper-Pearson inversion matches native R qbeta across endpoints/interior and 1-1000 trials")
    validate_design(design)
    for update in (dict(alpha=.05), dict(tail="choose-best"), dict(outer_max_attempts=1)):
        bad = dict(design, **update)
        rejects(lambda: validate_design(bad))
    bad = deepcopy(design)
    bad["scenarios"][0]["name"] = "../escape"
    rejects(lambda: validate_design(bad))
    for name in ("SMOKE", "CON", "Nul", "COM1", "lpt9"):
        bad = deepcopy(design)
        bad["scenarios"].append(dict(bad["scenarios"][0], name=name))
        rejects(lambda: validate_design(bad))
    passed("Predeclared tail, attainable Monte Carlo resolution, limits and safe scenario names")
    def run(cfg, output, progress=None):
        token = CancellationToken()
        try:
            with cancellation_scope(token):
                return service.read(service.analyze(project, weave, cfg, output, progress))
        finally:
            token.close()
    parallel = run(design, work / "parallel")
    assert parallel["status"] == "finished", parallel["scenarios"][0]["trials"]
    serial_cfg = dict(design, threads=1)
    serial = run(serial_cfg, work / "serial")
    a, b = parallel["scenarios"][0], serial["scenarios"][0]
    assert a["generation"] == b["generation"] and a["trials"] == b["trials"] and a["summary"] == b["summary"]
    for trial in a["trials"]:
        audit = service.null.read(work / "parallel/smoke" / trial["audit"])
        exceed = len([r for r in audit["replicates"] if r["S"] >= audit["observed"]["S"]])
        assert trial["candidate"]["score"] == (exceed + 1) / 4.
    passed("Real native outer generation and production inner workflow replay identically with one/two workers")
    one = dict(design, outer_replicates=1)
    original = service.null.histories.analyze
    failed_seed = calibration_seed(design["seed"], "smoke", 1, "source-fit")
    def fail_setup(**kwargs):
        if kwargs["config"].seed == failed_seed:
            raise RuntimeError("injected outer source fit failure")
        return original(**kwargs)
    with patch.object(service.null.histories, "analyze", side_effect=fail_setup):
        failed = run(one, work / "failed")
    assert failed["status"] == "finished_with_unavailable"
    assert failed["scenarios"][0]["summary"]["unavailable"] == 1
    assert failed["scenarios"][0]["summary"]["rejection_fraction_evaluable"] is None
    passed("Outer fitting failure is retained, not replaced or counted as non-significant")
    with patch.object(service.null, "_analyze_prepared", side_effect=RuntimeError("injected inner failure")):
        inner_failed = run(one, work / "inner-failed")
    assert inner_failed["scenarios"][0]["summary"]["statuses"] == {"inner_failed": 1}
    assert inner_failed["scenarios"][0]["summary"]["evaluable"] == 0
    capped = deepcopy(design)
    capped["outer_max_attempts"] = 2
    capped["scenarios"][0].update(q01=.000001, q10=.000001)
    cap_result = run(capped, work / "capped")
    cap_entry = cap_result["scenarios"][0]
    assert cap_result["status"] == "finished_with_unavailable"
    assert cap_entry["summary"]["not_generated"] == 2 and cap_entry["summary"]["evaluable"] == 0
    assert cap_entry["conditioning"]["attempted"] == 2 and cap_entry["conditioning"]["rejected_monomorphic"] == 2
    passed("Inner errors remain unavailable; exhausted outer draw budget retains every rejection and no score")
    moved = work / "relocated"
    shutil.copytree(str(work / "parallel"), str(moved))
    with patch("subprocess.Popen", side_effect=AssertionError("No engine on reopen")):
        assert service.read(moved / "calibration.json")["scenarios"][0]["summary"] == a["summary"]
    payload = (moved / "calibration.json").read_bytes()
    bad = deepcopy(parallel)
    bad["scenarios"][0]["summary"]["candidate_rejections"] += 1
    WeaveAnalysisService.write_json(moved / "calibration.json", bad)
    rejects(lambda: service.read(moved / "calibration.json"))
    (moved / "calibration.json").write_bytes(payload)
    companion = moved / "smoke/simulation/attempt-000001.csv"
    original_bytes = companion.read_bytes()
    companion.write_bytes(original_bytes + b"changed")
    rejects(lambda: service.read(moved / "calibration.json"))
    companion.write_bytes(original_bytes)
    passed("Relocated saved calibration reopens without engines; rejects changed summaries and companions")
    token = CancellationToken()
    try:
        with cancellation_scope(token):
            service.analyze(project, weave, one, work / "cancelled", lambda message: token.cancel())
        raise AssertionError("Expected cancellation")
    except AnalysisCancelled:
        assert not (work / "cancelled/calibration.json").exists()
    finally:
        token.close()
    assert original_hash == sha256(Path(project.root_path) / projects.MANIFEST_FILENAME)
    passed("Cancellation publishes no completion and original project is never changed")


if __name__ == "__main__":
    main()
