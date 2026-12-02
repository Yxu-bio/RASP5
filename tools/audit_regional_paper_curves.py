"""Compare calculated interval curves with published S18; never fit settings to it."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-tables", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.source_tables.read_text(encoding="utf-8"))
    result = json.loads(args.result.read_text(encoding="utf-8"))
    lookup = {(r["region"], r["metric"], r["younger_ma"]): r["median"] for r in result["summary"] if r["group"] == "All clades"}
    details, summaries = [], []
    for index, region in enumerate(("QTP", "TP", "HDM", "HIM")):
        for offset, kind in enumerate(("in_situ", "immigration", "emigration")):
            rows = []
            for reference in source["reference_s18"]:
                age, published = reference[0], reference[1+index*3+offset]
                calculated = lookup[(region, "interval_support_"+kind, age)]
                row = dict(region=region, kind=kind, age_ma=age, published=published, calculated=calculated,
                           difference=calculated-published if calculated is not None else None)
                rows.append(row)
            valid = [r for r in rows if r["difference"] is not None]
            summaries.append(dict(region=region, kind=kind, compared=len(valid),
                exact_points=sum(abs(r["difference"]) < 1e-9 for r in valid),
                total_absolute_difference=sum(abs(r["difference"]) for r in valid),
                max_absolute_difference=max(abs(r["difference"]) for r in valid)))
            details.extend(rows)
    args.output.mkdir(parents=True, exist_ok=False)
    for name, data in (("point-comparison.csv", details), ("summary.csv", summaries)):
        with (args.output/name).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    (args.output / "audit.json").write_text(json.dumps(dict(summary=summaries, source_issues=source["issues"],
        note="This audits the declared interval-overlap rule, not an exact reproduction claim. Set-valued directions are conservative and unresolved subregions remain separate."), indent=2), encoding="utf-8")
    for row in summaries:
        print(row)


if __name__ == "__main__":
    main()
