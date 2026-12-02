"""Summarize retained evidence without treating failed attempts as successes."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--suite", required=True)
    args = parser.parse_args()
    root = Path(args.root).resolve()
    catalog = json.loads((root/"catalog.json").read_text(encoding="utf-8"))
    cases = []
    for path in sorted(root.glob("batch*/batch-report.json")):
        for row in json.loads(path.read_text(encoding="utf-8")):
            row["evidence"] = str(path.parent/row["dataset_id"]/"report.json")
            cases.append(row)
    for path in sorted(root.glob("*/report.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(row, dict) and isinstance(row.get("dataset"), dict):
            row["evidence"] = str(path)
            cases.append(row)
    ready = {r["id"] for r in catalog if r["status"] == "ready"}
    passed = [r for r in cases if r["status"] == "passed" and r.get("exit_code", 0) == 0]
    failures = [r for r in cases if r not in passed]
    ids = {r["dataset"]["id"] for r in passed}
    chosen = {key: next(r for r in passed if r["dataset"]["id"] == key) for key in sorted(ids)}
    fields = ["dataset", "tips", "areas", "max_tip_range", "trait", "geography_model", "include_null",
              "trait_model", "hidden_categories", "backends", "seconds", "lnL", "converged", "source", "report", "project"]
    with (root/"datasets-tested.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        for key, row in chosen.items():
            data, settings = row["dataset"], row["settings"]
            writer.writerow(dict(dataset=key, tips=data["tips"], areas=data["areas"], max_tip_range=data["max_tip_range"],
                trait=row["results"][0]["trait"], geography_model=settings["model"], include_null=settings["include_null"],
                trait_model=settings["trait_model"], hidden_categories=settings["hidden"], backends=settings["backends"],
                seconds=row["seconds"], lnL=row["fit"]["lnL"], converged=row["fit"]["optimization_converged"],
                source=data["source"], report=row["evidence"], project=row["project"]))
    suite = json.loads(Path(args.suite).read_text(encoding="utf-8"))
    report = dict(format="rasp5-real-data-validation-summary-v1", collected_input_variants=len(catalog),
        ready_input_variants=len(ready), tested_ready_variants=len(ids & ready), untested_ready_variants=sorted(ready-ids),
        distinct_source_studies=len({r["dataset"]["source"] for r in chosen.values()}),
        tip_records=sum(r["dataset"]["tips"] for r in chosen.values()),
        min_tips=min(r["dataset"]["tips"] for r in chosen.values()), max_tips=max(r["dataset"]["tips"] for r in chosen.values()),
        successful_scenarios=len(passed), failed_attempts=[dict(dataset=r["dataset"]["id"],
            error=r.get("error", ""), evidence=r["evidence"]) for r in failures],
        successful_evidence=[r["evidence"] for r in passed],
        independent_overlap_max_error=max(v["max_overlap_error"] for r in passed for v in r["results"]),
        state_state_history_pairs=sum(16*len(r["results"]) for r in passed),
        suite_status=suite["status"], suite_stages=len(suite["stages"]),
        suite_check_groups=sum(s["reported_checks"] for s in suite["stages"]),
        suite_failed_stages=[s["stage"] for s in suite["stages"] if s["status"] != "passed"],
        suite_report=str(Path(args.suite).resolve()),
        scope="Functional integration on biological inputs; not paper replication, calibrated inference or engine equivalence")
    (root/"validation-summary.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("successful_evidence", "failed_attempts")}, indent=2))


if __name__ == "__main__":
    main()
