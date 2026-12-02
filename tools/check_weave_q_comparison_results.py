"""Read-only independent ranks/paired counts for completed Q comparisons."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


def verify(path):
    from application.services.weave_calibration_service import WeaveCalibrationService, PAIRED_FORMAT
    with patch.object(subprocess, "Popen", side_effect=AssertionError("Saved-result verification must not execute engines")):
        report = WeaveCalibrationService.read(path)
    if report["format"] != PAIRED_FORMAT:
        raise ValueError("Expected a paired Q comparison.")
    design = report["design"]
    with (Path(path).parent / "paired-trials.csv").open(encoding="utf-8-sig", newline="") as stream:
        exported = list(csv.DictReader(stream))
    cursor = 0
    scenarios = []
    for entry in report["scenarios"]:
        cells = dict(neither=0, plugin_only=0, oracle_only=0, both=0)
        decisions = []
        counts = dict(plugin=0, oracle=0)
        for row in entry["trials"]:
            if cursor >= len(exported):
                raise ValueError("Missing paired CSV row.")
            csv_row = exported[cursor]
            cursor += 1
            if csv_row["scenario"] != entry["name"] or int(csv_row["trial"]) != row["trial"]:
                raise ValueError("Paired CSV binding mismatch.")
            fitted = row.get("fitted_Q", [[None, None], [None, None]])
            for key, value in (("q01_true", entry["generating_Q"][0][1]), ("q10_true", entry["generating_Q"][1][0]),
                               ("q01_fitted", fitted[0][1]), ("q10_fitted", fitted[1][0]), ("observed_S", row.get("observed_S"))):
                actual = None if csv_row[key] == "" else float(csv_row[key])
                if actual != value:
                    raise ValueError("Paired CSV numerical mismatch: " + key)
            pair = {}
            for arm, result in (("plugin", row), ("oracle", row["oracle"])):
                if (csv_row[arm + "_status"] != result["status"] or
                        csv_row[arm + "_reject"] != ("" if result["candidate_reject"] is None else str(result["candidate_reject"]))):
                    raise ValueError("Paired CSV status mismatch.")
                if result["status"] != "evaluable":
                    if csv_row[arm + "_score"] != "":
                        raise ValueError("Unavailable arm has CSV score.")
                    pair[arm] = None
                    continue
                audit = json.loads((Path(path).parent / entry["name"] / result["audit"]).read_text(encoding="utf-8"))
                values = [r["S"] for r in audit["replicates"]]
                if len(values) != design["inner_replicates"] or any(v is None for v in values):
                    raise ValueError("Incomplete inner sample.")
                obs = audit["observed"]["S"]
                if design["tail"] == "upper":
                    n = len([v for v in values if v >= obs])
                elif design["tail"] == "lower":
                    n = len([v for v in values if v <= obs])
                else:
                    n = len([v for v in values if abs(v) >= abs(obs)])
                score = (n + 1) / float(len(values) + 1)
                pair[arm] = score <= design["alpha"]
                counts[arm] += len(values)
                if score != result["candidate"]["score"] or pair[arm] != result["candidate_reject"]:
                    raise ValueError("Independent rank check failed.")
                if float(csv_row[arm + "_score"]) != score:
                    raise ValueError("Paired CSV score mismatch.")
            if pair["plugin"] is not None and pair["oracle"] is not None:
                p, o = pair["plugin"], pair["oracle"]
                cells["both" if p and o else "plugin_only" if p else "oracle_only" if o else "neither"] += 1
            decisions.append(dict(trial=row["trial"], decisions=pair))
        if cells != entry["paired_summary"]["cells"] or sum(cells.values()) != entry["paired_summary"]["complete_pairs"]:
            raise ValueError("Independent contingency check failed.")
        scenarios.append(dict(name=entry["name"], cells=cells, inner_datasets=counts, decisions=decisions))
    if cursor != len(exported):
        raise ValueError("Extra paired CSV rows.")
    return dict(verification="passed", inference="not_calibrated", scenarios=scenarios)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    result = verify(Path(args.result))
    Path(args.output).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
