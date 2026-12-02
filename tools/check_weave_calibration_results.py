"""Independently count saved calibration outcomes against prospective designs."""
import argparse
import csv
import json
from pathlib import Path
import sys
from unittest.mock import patch


def check_results(design_dir, result_root):
    from application.services.weave_calibration_service import WeaveCalibrationService
    from infrastructure.phytools.trait_history_reader import sha256
    designs = sorted(Path(design_dir).glob("*.json"))
    if not designs:
        raise ValueError("No prospective designs found.")
    summaries, reference = [], None
    for design_path in designs:
        design = json.loads(design_path.read_text(encoding="utf-8"))
        directory = Path(result_root) / design_path.stem
        path = directory / "calibration.json"
        with patch("subprocess.Popen", side_effect=AssertionError("Saved-result verification must not run engines")):
            report = WeaveCalibrationService.read(path)
        if design != report["design"]:
            raise ValueError("Run does not match prospective design: " + str(path))
        identity = [report[key] for key in ("tree_fingerprint", "source_tree_sha256", "source_ids", "states", "state_one", "sources")]
        if reference is None:
            reference = identity
        elif reference != identity:
            raise ValueError("Scenario runs used different source inputs.")
        with (directory / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
            csv_rows = list(csv.DictReader(stream))
        if len(csv_rows) != len(report["scenarios"]):
            raise ValueError("CSV scenario count mismatch.")
        for scenario, exported in zip(report["scenarios"], csv_rows):
            eligible, rejected, total_inner = 0, 0, 0
            details = []
            for trial in scenario["trials"]:
                detail = dict(trial=trial["trial"], attempt=trial["attempt"], status=trial["status"],
                              reason=trial["reason"], score=None, candidate_reject=None)
                if trial["status"] == "evaluable":
                    audit_path = directory / scenario["name"] / trial["audit"]
                    audit = json.loads(audit_path.read_text(encoding="utf-8"))
                    observed = audit["observed"]["S"]
                    values = [r["S"] for r in audit["replicates"]]
                    if len(values) != design["inner_replicates"] or audit["status"] != "completed":
                        raise ValueError("Score based on incomplete inner sample.")
                    if design["tail"] == "upper":
                        extreme = len([v for v in values if v >= observed])
                    elif design["tail"] == "lower":
                        extreme = len([v for v in values if v <= observed])
                    else:
                        extreme = len([v for v in values if abs(v) >= abs(observed)])
                    score = (extreme + 1) / float(len(values) + 1)
                    decision = score <= design["alpha"]
                    if score != trial["candidate"]["score"] or decision != trial["candidate_reject"]:
                        raise ValueError("Independently counted tail disagrees with saved result.")
                    eligible += 1
                    rejected += int(decision)
                    total_inner += len(values)
                    detail.update(score=score, candidate_reject=decision,
                                  observed_S=observed, extreme_count=extreme,
                                  fitted_Q=trial["fitted_Q"], inner_conditioning=trial["inner_conditioning"])
                elif trial["candidate"] is not None or trial["candidate_reject"] is not None:
                    raise ValueError("Unavailable trial has a score.")
                details.append(detail)
            summary = scenario["summary"]
            if eligible != summary["evaluable"] or rejected != summary["candidate_rejections"]:
                raise ValueError("Independently counted denominator disagrees with summary.")
            for field, expected in (("scenario", scenario["name"]), ("planned", summary["planned_outer"]),
                    ("accepted", len(details)), ("evaluable", eligible), ("unavailable", len(details) - eligible),
                    ("candidate_rejections", rejected)):
                if exported[field] != str(expected):
                    raise ValueError("CSV disagrees with saved JSON: " + field)
            fraction = None if not eligible else rejected / float(eligible)
            interval = summary["cp95_among_evaluable"] or [None, None]
            bounds = summary["rejection_fraction_bounds_all_accepted"] or [None, None]
            for field, expected in zip(("fraction_evaluable", "cp95_low", "cp95_high", "missing_bound_low", "missing_bound_high"),
                                       [fraction] + interval + bounds):
                actual = None if exported[field] == "" else float(exported[field])
                if actual != expected:
                    raise ValueError("CSV numeric summary disagrees: " + field)
            summaries.append(dict(scenario=scenario["name"], design_path=str(design_path.resolve()),
                design_sha256=sha256(design_path), result_path=str(path.resolve()), result_sha256=sha256(path),
                run_status=report["status"], conditioning=scenario["conditioning"], summary=summary,
                independently_counted_inner_datasets=total_inner, trials=details))
    names = [s["scenario"].lower() for s in summaries]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate scenarios; results must not be pooled.")
    return dict(format="rasp5_weave_calibration_verification_v1", verification="passed",
                inference="not_calibrated", scenarios=summaries,
                note="No scenario pooling; failed trials are unavailable, not non-rejections. This is verification, not proof of nominal error control.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design-dir", required=True)
    parser.add_argument("--result-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    if output.exists():
        parser.error("Use a new verification output path.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    result = check_results(args.design_dir, args.result_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
    for s in result["scenarios"]:
        print(s["scenario"] + ": " + json.dumps(s["summary"], sort_keys=True))
    print("VERIFIED, NOT CALIBRATED: " + str(output))


if __name__ == "__main__":
    main()
