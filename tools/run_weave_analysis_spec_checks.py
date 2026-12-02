"""Contract, legacy and real saved-history regression checks (outputs on D)."""
import argparse
import csv
from copy import deepcopy
import json
import os
import random
from pathlib import Path
import shutil
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--source-project", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True, exist_ok=False)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(runtime)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from domain.models.analysis_spec import AnalysisSpec
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_state_state_config import WeaveStateStateConfig
    from application.services.project_service import ProjectService
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.weave_state_state_service import WeaveStateStateService
    from infrastructure.phytools.trait_history_reader import sha256
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    projects = ProjectService()
    project = projects.open(args.source_project)
    services = {
        "weave-result.json": (WeaveAnalysisService, WeaveConfig),
        "weave-state-state.json": (WeaveStateStateService, WeaveStateStateConfig)}
    checks = []
    def passed(name):
        checks.append(name)
        print("PASS: " + name, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks), indent=2), encoding="utf-8")
    def rejects(fn):
        try:
            fn()
        except (ValueError, KeyError, OSError, AttributeError):
            return
        raise AssertionError("Invalid contract was accepted")
    results = []
    exercised = set()
    for filename, (service_type, config_type) in services.items():
        service = service_type(projects, lambda: "E:/RASP/engines/R/bin/Rscript.exe",
                               lambda: "E:/RASP/engines/R/site-library")
        for old_path in sorted(Path(project.root_path).glob("runs/*/" + filename)):
            original = json.loads(old_path.read_text(encoding="utf-8"))
            digest = sha256(old_path)
            old = service.read(old_path)
            assert sha256(old_path) == digest
            assert old["analysis_spec"]["origin"] == "legacy_v1_read_only"
            rejects(lambda: AnalysisSpec(old["analysis_spec"]).execution_config(
                old["analysis_spec"]["question"]["relationship"]))
            cfg = config_type(**original["config"])
            execute = service.execute_spec
            def checked_execute(spec, trait, graph, geography, identity, progress=None):
                if spec.kind not in exercised:
                    payload = spec.to_dict()
                    payload["computation"].update(pairs=3, seed=47)
                    changed_spec = AnalysisSpec(payload)
                    small = execute(changed_spec, trait, graph, geography, identity)
                    rng = random.Random(47)
                    expected = [(rng.choice(sorted(trait.samples)), rng.choice(geography.sample_ids)) for _ in range(3)]
                    assert [(r["trait_sample"], r["bsm_sample"]) for r in small] == expected
                    mismatch = spec.to_dict()
                    mismatch["model_specification"]["binding"]["tree_fingerprint"] = "different"
                    rejects(lambda: execute(AnalysisSpec(mismatch), trait, graph, geography, identity))
                    mismatch = spec.to_dict()
                    if spec.kind == "state_event":
                        mismatch["model_specification"]["binding"]["states"]["0"] = "wrong_state"
                    else:
                        mismatch["model_specification"]["binding"]["states"]["trait"][0]["label"] = "wrong_state"
                    rejects(lambda: execute(AnalysisSpec(mismatch), trait, graph, geography, identity))
                    for side in ("X", "Y"):
                        mismatch = spec.to_dict()
                        mismatch["question"]["objects"][side]["object_id"] += "_wrong"
                        rejects(lambda: execute(AnalysisSpec(mismatch), trait, graph, geography, identity))
                    mismatch = spec.to_dict()
                    mismatch["model_specification"]["binding"]["sources"][0]["sha256"] = "0" * 64
                    rejects(lambda: execute(AnalysisSpec(mismatch), trait, graph, geography, identity))
                    exercised.add(spec.kind)
                    passed("Executor consumes controls and rejects tree/state/object-ID/source-hash mismatch: " + spec.kind)
                return execute(spec, trait, graph, geography, identity, progress)
            with patch.object(service, "execute_spec", side_effect=checked_execute):
                new_path = service.analyze(project, cfg, work / (old_path.parent.name + " " + filename[:-5]))
            new = service.read(new_path)
            assert new["version"] == 2
            assert new["history_pairs"] == original["history_pairs"], old_path
            assert new["summary"] == original["summary"], old_path
            spec = AnalysisSpec(new["analysis_spec"])
            assert AnalysisSpec(json.loads(json.dumps(spec.to_dict()))).digest == spec.digest
            detached = spec.to_dict()
            detached["computation"]["pairs"] = 1
            assert spec.to_dict()["computation"]["pairs"] == cfg.pairs
            rejects(lambda: setattr(spec, "_json", "{}"))
            assert spec.execution_config(spec.kind) == cfg
            assert new["analysis_spec_sha256"] == spec.digest
            results.append((service, new_path, new))
            passed("Exact legacy regression: %s %s %s" % (spec.kind, new["trait_backend"]["backend"],
                new["geography_backend"]["backend"]))
    assert len(results) >= 8, "Expected multiple real trait and BSM backends"
    service, path, result = results[0]
    base = result["analysis_spec"]
    for key, value in (("schema_version", 99), ("origin", "guessed")):
        bad = deepcopy(base)
        bad[key] = value
        rejects(lambda: AnalysisSpec(bad))
    for section, key, value in (
            ("computation", "method", "direct"), ("computation", "pairs", 0),
            ("computation", "seed", True), ("inference", "mode", "calibrated_test"),
            ("statistical_definition", "definition_version", 99),
            ("statistical_definition", "aggregation", "D_from_mean_matrix")):
        bad = deepcopy(base)
        bad[section][key] = value
        rejects(lambda: AnalysisSpec(bad))
    passed("Immutable round-trip, unknown schema/recipe, invalid counts/seeds and unsupported inference/computation rejected")
    moved = work / "relocated offline result"
    shutil.copytree(str(path.parent), str(moved))
    with patch("application.services.weave_analysis_service.RustHistories", side_effect=AssertionError("Engine invoked")), \
            patch("application.services.weave_analysis_service.RHistories", side_effect=AssertionError("R invoked")):
        assert service.read(moved / path.name)["analysis_spec_sha256"] == result["analysis_spec_sha256"]
    sidecar = moved / "analysis-spec.json"
    saved = sidecar.read_bytes()
    sidecar.write_text("{}", encoding="utf-8")
    rejects(lambda: service.read(moved / path.name))
    sidecar.write_bytes(saved)
    sidecar.unlink()
    rejects(lambda: service.read(moved / path.name))
    sidecar.write_bytes(saved)
    changed = deepcopy(result)
    changed["analysis_spec_sha256"] = "0" * 64
    service.write_json(moved / path.name, changed)
    rejects(lambda: service.read(moved / path.name))
    changed = deepcopy(result)
    changed["analysis_spec"]["computation"]["seed"] += 1
    changed["analysis_spec_sha256"] = AnalysisSpec(changed["analysis_spec"]).digest
    service.write_json(sidecar, changed["analysis_spec"])
    for entry in changed["files"]:
        if entry["path"] == "analysis-spec.json":
            entry["sha256"] = sha256(sidecar)
    service.write_json(moved / path.name, changed)
    rejects(lambda: service.read(moved / path.name))
    passed("Offline moved-result reopen; missing/changed sidecar, bad hash and valid-but-conflicting contract rejected")
    token = CancellationToken()
    token.cancel()
    cancelled = work / "cancelled"
    with cancellation_scope(token):
        try:
            service.analyze(project, WeaveConfig(**result["config"]), cancelled)
        except AnalysisCancelled:
            pass
        else:
            raise AssertionError("Cancelled analysis continued")
    assert not (cancelled / "weave-result.json").exists()
    passed("Cancellation publishes no completed result")
    from infrastructure.weave.history_sources import settings_dependencies, stratified_opportunities
    from infrastructure.biogeo_rs.cli import stable_fingerprint
    fit = work / "two-period fit"
    bundle = fit / "input-bundle"
    inputs = bundle / "files/inputs"
    inputs.mkdir(parents=True)
    entries = []
    for i, scale in enumerate((1., .01)):
        matrix = inputs / ("matrix%d.tsv" % i)
        matrix.write_text("from\tA\tB\nA\t0\t%g\nB\t%g\t0\n" % (2*scale, 5*scale),
                          encoding="utf-8-sig" if i else "utf-8")
        entries.append(dict(path=matrix.relative_to(bundle).as_posix(), kind="dependency",
            parent_role="dispersal_strata", fingerprint=stable_fingerprint(matrix.read_bytes())))
    def manifest(target, entries):
        with target.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["path", "kind", "parent_role", "fingerprint"], delimiter="\t")
            writer.writeheader()
            writer.writerows(entries)
    manifest(bundle / "files.tsv", entries)
    schedule = inputs / "strata.tsv"
    schedule.write_text("oldest_age\tmatrix\n1\tmatrix0.tsv\n3\tmatrix1.tsv\n", encoding="utf-8")
    snapshot = dict(schedule=schedule.read_text(encoding="utf-8"), dependencies=settings_dependencies(fit))
    snapshot = json.loads(json.dumps(snapshot))
    assert len(snapshot["dependencies"]) == 2
    offline_fit = work / "offline two-period fit"
    offline_bundle = offline_fit / "input-bundle"
    offline_inputs = offline_bundle / "files/inputs"
    offline_inputs.mkdir(parents=True)
    for row in snapshot["dependencies"]:
        (offline_bundle / row["entry"]["path"]).write_bytes(row["text"].encode("utf-8"))
    manifest(offline_bundle / "files.tsv", [r["entry"] for r in snapshot["dependencies"]])
    restored_schedule = offline_inputs / "strata.tsv"
    restored_schedule.write_text(snapshot["schedule"], encoding="utf-8")
    periods = [dict(q_index=str(i), oldest_age=str(age), has_state_constraint="false", allowed_state_count="3")
               for i, age in enumerate((1., 3.))]
    roles = dict(dispersal_strata=dict(path=restored_schedule.relative_to(offline_fit).as_posix(),
                                      fingerprint=stable_fingerprint(restored_schedule.read_bytes())))
    values = stratified_opportunities(offline_fit, roles, periods, ["A", "B"], [1, 2, 3])
    assert values == {0: {1: 2., 2: 5., 3: 0.}, 1: {1: .02, 2: .05, 3: 0.}}
    (inputs / "matrix0.tsv").write_text("changed", encoding="utf-8")
    rejects(lambda: settings_dependencies(fit))
    manifest(offline_bundle / "files.tsv", entries + entries[:1])
    rejects(lambda: settings_dependencies(offline_fit))
    escaped = deepcopy(entries)
    escaped[0]["path"] = "../outside.tsv"
    manifest(offline_bundle / "files.tsv", escaped)
    rejects(lambda: settings_dependencies(offline_fit))
    passed("Two-period 100-fold opportunity settings reconstruct offline; changed, duplicate and escaping dependencies rejected")
    print("%d checks passed; %d real result regressions" % (len(checks), len(results)), flush=True)


if __name__ == "__main__":
    main()
