"""Checks the independent verifier against real saved evidence and targeted mutations."""
import argparse
from copy import deepcopy
import csv
import json
from pathlib import Path
import shutil
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", required=True)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work, pilot = Path(args.workdir).resolve(), Path(args.pilot).resolve()
    if work.exists():
        parser.error("Use a fresh test directory.")
    work.mkdir(parents=True)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.weave_calibration_service import WeaveCalibrationService
    from check_weave_calibration_results import check_results
    checks = []
    def passed(label):
        checks.append(label)
        print("PASS: " + label, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks), indent=2), encoding="utf-8")
    def rejects(call):
        try:
            call()
        except (ValueError, OSError):
            return
        raise AssertionError("Expected explicit rejection")
    designs = work / "real-designs"
    designs.mkdir()
    shutil.copy2(str(pilot / "design.json"), str(designs / (pilot.name + ".json")))
    result = check_results(designs, pilot.parent)
    assert len(result["scenarios"]) == 3
    assert sum(r["independently_counted_inner_datasets"] for r in result["scenarios"]) == 342
    assert [r["summary"]["candidate_rejections"] for r in result["scenarios"]] == [0, 0, 1]
    passed("Real pilot: all 18 tail scores and 342 inner datasets verified without engine execution")
    raw = json.loads((pilot / "calibration.json").read_text(encoding="utf-8"))
    fixture = work / "fixture"
    fixture.mkdir()
    for name in ("calibration.json", "summary.csv"):
        shutil.copy2(str(pilot / name), str(fixture / name))
    for s in raw["scenarios"]:
        for row in s["trials"]:
            relative = Path(s["name"]) / row["audit"]
            destination = fixture / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(pilot / relative), str(destination))
    designs = work / "mutation-designs"
    designs.mkdir()
    shutil.copy2(str(pilot / "design.json"), str(designs / "fixture.json"))
    def verify(data):
        # Bypass the existing deep reader ONLY to challenge the verifier's own counts.
        with patch.object(WeaveCalibrationService, "read", return_value=data):
            return check_results(designs, work)
    verify(raw)
    bad = deepcopy(raw)
    bad["scenarios"][0]["trials"][0]["candidate"]["score"] = -.5
    rejects(lambda: verify(bad))
    bad = deepcopy(raw)
    bad["scenarios"][0]["summary"]["evaluable"] += 1
    rejects(lambda: verify(bad))
    passed("Independent counts reject altered tail score and evaluable denominator even with deep reader bypassed")
    bad = deepcopy(raw)
    bad["design"]["seed"] += 1
    rejects(lambda: verify(bad))
    passed("Prospective design mismatch is rejected")
    with (fixture / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields, rows = reader.fieldnames, list(reader)
    rows[0]["fraction_evaluable"] = "0.99"
    with (fixture / "summary.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    rejects(lambda: verify(raw))
    passed("Exported CSV numeric drift is independently rejected")


if __name__ == "__main__":
    main()
