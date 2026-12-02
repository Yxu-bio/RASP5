"""Offline null AnalysisSpec round-trip, compatibility and corruption checks."""
import argparse
from copy import deepcopy
from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--audit", required=True)
    p.add_argument("--workdir", required=True)
    p.add_argument("--paired", help="Saved paired calibration to verify full legacy reopening")
    args = p.parse_args()
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=False)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    b = ApplicationBootstrap()
    b.inject_conda_dll_paths()
    b.inject_vendor_packages()
    from application.services.weave_null_service import WeaveNullService as Service
    from application.services.weave_analysis_service import WeaveAnalysisService as Writer
    from domain.models.analysis_spec import AnalysisSpec
    from infrastructure.phytools.trait_history_reader import sha256
    source = Path(args.audit)
    shutil.copytree(str(source.parent), str(work / "moved"))
    path = work / "moved/null-audit.json"
    original = Service.read(path)
    spec = AnalysisSpec(original["analysis_spec"])
    w, n = spec.null_configs()
    assert asdict(w) == original["request"]["weave"] and asdict(n) == original["request"]["null"]
    assert AnalysisSpec(json.loads(json.dumps(spec.to_dict()))).digest == spec.digest
    checks = []
    def passed(s):
        checks.append(s)
        print("PASS: " + s, flush=True)
    def rejects(fn):
        try:
            fn()
        except (ValueError, OSError):
            return
        raise AssertionError("Invalid null contract accepted")
    rejects(lambda: spec.execution_config("state_event"))
    for key, value in (("target", "RR"), ("failed_replicates", "replace"), ("conditioning", "none")):
        bad = spec.to_dict()
        bad["inference"][key] = value
        rejects(lambda: AnalysisSpec(bad))
    passed("Schema round-trip, effective configs, wrong executor and altered scientific rules")
    with patch("subprocess.Popen", side_effect=AssertionError("Engine launched offline")):
        assert Service.read(path)["observed"] == original["observed"]
    side = path.parent / "analysis-spec.json"
    saved = side.read_bytes()
    side.unlink()
    rejects(lambda: Service.read(path))
    side.write_bytes(saved)
    for mutate in (lambda r: r["analysis_spec"]["inference"]["settings"].update(seed=999),
                   lambda r: r["analysis_spec"]["model_specification"]["binding"].update(tree_fingerprint="wrong")):
        bad = deepcopy(original)
        mutate(bad)
        bad["analysis_spec_sha256"] = AnalysisSpec(bad["analysis_spec"]).digest
        Writer.write_json(side, bad["analysis_spec"])
        for entry in bad["files"]:
            if entry["path"] == side.name:
                entry["sha256"] = sha256(side)
        Writer.write_json(path, bad)
        rejects(lambda: Service.read(path))
    side.write_bytes(saved)
    Writer.write_json(path, original)
    passed("Moved offline reopen; missing contract and rehashed inconsistent seed/tree rejected")
    old = deepcopy(original)
    old["format"] = Service.PRE_SPEC_ORACLE_FORMAT if original["format"] == Service.ORACLE_FORMAT else Service.PRE_SPEC_FORMAT
    old["request"]["format"] = old["format"]
    old.pop("analysis_spec")
    old.pop("analysis_spec_sha256")
    old["files"] = [e for e in old["files"] if e["path"] != side.name]
    side.unlink()
    Writer.write_json(path.parent / "request.json", old["request"])
    for entry in old["files"]:
        if entry["path"] == "request.json":
            entry["sha256"] = sha256(path.parent / "request.json")
    Writer.write_json(path, old)
    before = sha256(path)
    assert Service.read(path)["replicates"] == original["replicates"] and sha256(path) == before
    passed("Pre-spec protocol offline compatibility without rewriting or inventing metadata")
    if args.paired:
        from application.services.weave_calibration_service import WeaveCalibrationService
        paired_source = Path(args.paired)
        paired_original = WeaveCalibrationService.read(paired_source)
        paired_dir = work / "legacy-paired"
        shutil.copytree(str(paired_source.parent), str(paired_dir))

        def downgrade(audit_path, shared=None):
            audit = Service.read(audit_path)
            audit["format"] = Service.PRE_SPEC_ORACLE_FORMAT if shared else Service.PRE_SPEC_FORMAT
            audit["request"]["format"] = audit["format"]
            if shared:
                audit["request"]["shared_audit_sha256"] = sha256(shared)
            audit.pop("analysis_spec")
            audit.pop("analysis_spec_sha256")
            (audit_path.parent / "analysis-spec.json").unlink()
            audit["files"] = [e for e in audit["files"] if e["path"] != "analysis-spec.json"]
            Writer.write_json(audit_path.parent / "request.json", audit["request"])
            for entry in audit["files"]:
                entry["sha256"] = sha256(audit_path.parent / entry["path"])
            Writer.write_json(audit_path, audit)

        # Rebuild only protocol wrappers; retain all native outputs and scores.
        for plugin in sorted(paired_dir.glob("*/trial-*/inner/null-audit.json")):
            downgrade(plugin)
            oracle = plugin.parent.parent / "oracle/null-audit.json"
            if oracle.exists():
                downgrade(oracle, plugin)
        legacy = deepcopy(paired_original)
        legacy["files"] = [e for e in legacy["files"] if not e["path"].endswith("/analysis-spec.json")]
        for entry in legacy["files"]:
            entry["sha256"] = sha256(paired_dir / entry["path"])
        paired_path = paired_dir / "calibration.json"
        Writer.write_json(paired_path, legacy)
        before_files = {str(f): sha256(f) for f in paired_dir.rglob("*") if f.is_file()}
        with patch("subprocess.Popen", side_effect=AssertionError("Engine launched offline")):
            restored = WeaveCalibrationService.read(paired_path)
        assert restored["scenarios"] == paired_original["scenarios"]
        assert before_files == {str(f): sha256(f) for f in paired_dir.rglob("*") if f.is_file()}
        passed("Complete legacy paired report reopens offline with identical scores and no file changes")
    (work / "report.json").write_text(json.dumps(dict(status="passed", checks=checks)), encoding="utf-8")


if __name__ == "__main__":
    main()
