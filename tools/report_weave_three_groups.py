"""Reopen, independently verify and summarize the three completed 100-data campaigns."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import run_weave_epoch_campaign as coordinator
from run_weave_power_checks import verify_saved as verify_power
from run_weave_simple_null_checks import verify_saved as verify_null

GROUPS = ("simple-null", "simple-power-3", "simple-power-0p3")
METRICS = ("N0", "N1", "E0", "E1", "T0", "T1")
DIAGNOSTIC_COLUMNS = ("profile", "mode", "outer_id", "route", "S", "pair_count",
                      *METRICS, "RR_finite_median", "RR_status_counts")


def describe(values):
    values = [v for v in values if v is not None]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Nonfinite descriptive value")
    return dict(n=len(values), mean=statistics.mean(values) if values else None,
                median=statistics.median(values) if values else None,
                minimum=min(values) if values else None, maximum=max(values) if values else None)


def extract(root, data):
    rows = []
    for block in data["plan"]:
        binding = data["chunks"][block["id"]]
        base = root / binding["path"]
        for rec in binding["records"]:
            if rec.get("audit_status") != "complete":
                continue
            audit = coordinator.read_receipt(base / rec["audit"], "rasp5-weave-epoch-audit-v1")
            for route, values in audit["observed_routes"].items():
                pairs, summary = values["pairs"], values["summary"]
                row = dict(profile=data["options"]["profile"], mode=block["scenario"],
                           outer_id=block["first"] + rec["replicate"] - 1, route=route,
                           S=summary["S"], pair_count=len(pairs))
                for metric in METRICS:
                    value = statistics.mean(p[metric] for p in pairs)
                    if not math.isclose(value, summary[metric]["mean"], rel_tol=1e-10, abs_tol=1e-10):
                        raise ValueError("Saved diagnostic mean disagrees with pair data")
                    row[metric] = value
                counts = Counter(p["RR_adjusted_status"] for p in pairs)
                finite = [p["RR_adjusted"] for p in pairs if p["RR_adjusted_status"] == "finite"]
                row["RR_finite_median"] = statistics.median(finite) if finite else None
                row["RR_status_counts"] = dict(counts)
                rows.append(row)
    return rows


def collect(roots):
    groups, rows = {}, []
    for profile, root in zip(GROUPS, roots):
        data = json.loads((root / "campaign.json").read_text(encoding="utf-8"))
        if data["status"] not in ("complete", "complete_with_failures"):
            raise ValueError("Campaign is not finished: " + str(root))
        expected = dict(outer=100, inner=19, histories=8, profile=profile)
        if any(data["options"].get(k) != v for k, v in expected.items()) or data["through"] != 100:
            raise ValueError("Unexpected three-group scientific plan")
        print("Independently reopening " + profile, flush=True)
        checked = verify_null(root) if profile == "simple-null" else verify_power(root)
        # The verifier checks every saved native result and recomputes all ranks.
        if checked != data["summary"]:
            raise ValueError("Verifier returned an unexpected summary")
        for mode in checked["modes"].values():
            if mode["processed"] != 100 or mode["missing_outer_ids"]:
                raise ValueError("Missing outer datasets; not a complete three-group report")
        groups[profile] = dict(root=str(root), manifest_sha256=coordinator.digest(root / "campaign.json"),
                               status=data["status"], summary=checked)
        rows.extend(extract(root, data))
    descriptions = {}
    for profile in GROUPS:
        descriptions[profile] = {}
        for mode in ("known", "refit"):
            descriptions[profile][mode] = {}
            for route in coordinator.ROUTES:
                selected = [r for r in rows if (r["profile"], r["mode"], r["route"]) == (profile, mode, route)]
                statuses = Counter()
                for row in selected:
                    statuses.update(row["RR_status_counts"])
                descriptions[profile][mode][route] = dict(
                    outer_datasets=len(selected),
                    metrics={key: describe([r[key] for r in selected]) for key in (*METRICS, "S", "RR_finite_median")},
                    map_pair_RR_status_counts=dict(statuses))
    return dict(format="rasp5-weave-three-group-report-v1", groups=groups, diagnostics=descriptions,
                diagnostic_unit="Across outer datasets: map means for N/E/T; S=mean U; RR=median of finite map RR only, with all statuses retained",
                inference="Primary reconstructed_both; upper promotion and lower suppression separately; no combined two-sided test"), rows


def markdown(report):
    lines = ["# Three-group validation: 100 outer datasets per group", "",
             "B=19; K=8; eight-tip constant-model baseline. Each outer dataset is paired across known and refit parameters.",
             "Known fixes Q and baseline d/e. Refit estimates both. Nonvariable outer data are retained as ineligible, not replaced.", "",
             "## Primary route: both histories reconstructed", "",
             "| Group | Parameters | Tail | Eligible | Analyzable | Triggered | Fraction | Exact 95% interval | Unavailable |",
             "|---|---|---|---:|---:|---:|---:|---|---:|"]
    for profile, group in report["groups"].items():
        for mode, result in group["summary"]["modes"].items():
            for tail, routes in result["tails"].items():
                r = routes["reconstructed_both"]
                frac = "NA" if r["proportion"] is None else "%.2f%%" % (100 * r["proportion"])
                interval = "NA" if r["cp95"] is None else "%.2f%% to %.2f%%" % tuple(100*x for x in r["cp95"])
                lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    profile,mode,tail,r["eligible"],r["analyzable"],r["triggered"],frac,interval,r["unavailable"]))
    lines += ["", "## Diagnostic routes", "", "| Group | Parameters | Tail | Route | Triggered/analyzable |",
              "|---|---|---|---|---|"]
    for profile, group in report["groups"].items():
        for mode, result in group["summary"]["modes"].items():
            for tail, routes in result["tails"].items():
                for route, r in routes.items():
                    lines.append("| %s | %s | %s | %s | %s/%s |" % (profile,mode,tail,route,r["triggered"],r["analyzable"]))
    lines += ["", "## Interpretation boundaries", "",
              "- Unit of inference is the outer dataset, not individual sampled maps.",
              "- These are directional inclusive plus-one ranks at <=0.05. Upper/lower null results are not one combined test.",
              "- Alternatives deliberately omit trait-dependent geography from independent DEC reconstruction; this tests the actual separate-reconstruction workflow.",
              "- The generated multiplier is not an asserted unbiased target for reconstructed RR.",
              "- N/E/T diagnostics are outer-level map means. Finite-only RR medians exclude infinite/undefined values; their counts remain in JSON and TSV.",
              "- The null plan was explicitly reduced from 300 to 100 after the first 30 results; original manifest and amendment are retained.",
              "- This baseline does not establish behavior for larger trees, environmental confounding or other fitted models.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("null", "promotion", "suppression", "output"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    if output.drive.upper() != "D:":
        parser.error("Evidence must stay on D:")
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    report, rows = collect([Path(getattr(args, name)).resolve() for name in ("null", "promotion", "suppression")])
    output.mkdir(parents=True, exist_ok=False)
    coordinator.save(output / "report.json", report)
    (output / "report.md").write_text(markdown(report), encoding="utf-8")
    with (output / "outer-diagnostics.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=DIAGNOSTIC_COLUMNS, delimiter="\t")
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row, RR_status_counts=json.dumps(row["RR_status_counts"], sort_keys=True)))
    print("Verified all three groups; report saved to " + str(output), flush=True)


if __name__ == "__main__":
    main()
