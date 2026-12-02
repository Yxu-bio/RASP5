"""Offline independent count/rank and forward-replay checks for epoch pilots."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"tools"))
from run_weave_epoch_experiment import FORMAT, ARMS, ROUTES, read_receipt, known_model
from run_weave_forward_reconstruction import inspect_forward
from infrastructure.weave.epoch_trait_simulator import simulate
from domain.models.weave_null_config import null_seed
from weave_forward import save


def checked_s(route, expected_pairs):
    pairs = route["pairs"]
    assert len(pairs) == expected_pairs
    u = []
    for pair in pairs:
        n0, n1, e0, e1 = (pair[k] for k in ("N0", "N1", "E0", "E1"))
        expected = n1-(n0+n1)*e1/(e0+e1) if e0+e1 else 0.
        assert math.isclose(expected, pair["U"], rel_tol=1e-12, abs_tol=1e-12)
        u.append(expected)
    expected = math.fsum(u)/len(u)
    assert math.isclose(expected, route["summary"]["S"], rel_tol=1e-12, abs_tol=1e-12)
    return expected


def verify(root):
    data = read_receipt(root/"experiment.json", FORMAT)
    cfg, prepared = inspect_forward(root/"forward")
    arms = tuple(data.get("arms", ARMS))
    tail = data.get("tail", "upper")
    assert tail in ("upper", "lower") and arms and set(arms) <= set(ARMS)
    if data.get("baseline"):
        from weave_baseline_protocol import contract
        assert data["baseline"] == contract(cfg, data["parameter_mode"], tail)
    assert [r["replicate"] for r in data["records"]] == list(range(1, data["requested"]+1))
    totals = dict(outer=data["requested"], monomorphic=0, failed=0, completed=0,
                  attempted=0, accepted=0, rejected=0, native_refits=0, native_fixed_evaluations=0,
                  native_reconstructions=0, scores={}, root_prior="matched_equal")
    arm_counts = {arm: {route: [] for route in ROUTES} for arm in arms}
    sample_rows = []
    for record in data["records"]:
        index = record["replicate"]
        truth = json.loads((root/"forward"/("sample-%06d" % index)/"truth.json").read_text(encoding="utf-8"))
        if record["reconstruction_status"] == "ineligible_monomorphic":
            assert not truth["eligibility"]["both_tip_traits"]
            totals["monomorphic"] += 1
            continue
        if record.get("audit_status") != "complete":
            totals["failed"] += 1
            continue
        totals["completed"] += 1
        audit_path = root/record["audit"]
        audit = read_receipt(audit_path, "rasp5-weave-epoch-audit-v1")
        assert audit["seed"] == data.get("audit_seed_base", 10000)+index
        if ARMS[0] in arms:
            assert audit["arms"][ARMS[0]]["model"] == known_model(cfg)
        assert set(audit["arms"]) == set(arms) and audit["tail"] == tail
        pair_counts = {r: 1 if r == ROUTES[0] else data["K"] for r in ROUTES}
        obs = {r: checked_s(audit["observed_routes"][r], pair_counts[r]) for r in ROUTES}
        for name, arm in audit["arms"].items():
            attempts = arm["generation"]["attempts"]
            assert [a["attempt"] for a in attempts] == list(range(1, len(attempts)+1))
            accepted = []
            directory = audit_path.parent/name
            for a in attempts:
                path = directory/"simulation"/a["history"]
                history = json.loads(path.read_text(encoding="utf-8"))
                assert a["seed"] == null_seed(audit["seed"], a["attempt"], "epoch-simulate")
                assert history == simulate(prepared["nodes"], prepared["root"], arm["model"], a["seed"])
                with (directory/"simulation"/a["tips"]).open(encoding="utf-8", newline="") as f:
                    tips = {r["taxon"]:r["value"] for r in csv.DictReader(f)}
                assert tips == history["tips"]
                assert a["accepted"] == (set(tips.values()) == {"0", "1"})
                if a["accepted"]:
                    accepted.append(a)
            assert len(accepted) == arm["generation"]["accepted"]
            assert len(attempts)-len(accepted) == arm["generation"]["rejected"]
            assert len(arm["records"]) == len(accepted)
            totals["attempted"] += len(attempts)
            totals["accepted"] += len(accepted)
            totals["rejected"] += len(attempts)-len(accepted)
            null_scores = {r: [] for r in ROUTES}
            for i, (a, rec) in enumerate(zip(accepted, arm["records"]), 1):
                assert rec["replicate"] == i and rec["simulation_seed"] == a["seed"]
                saved = json.loads((directory/("null-%06d" % i)/"replicate.json").read_text(encoding="utf-8"))
                assert saved["simulation_seed"] == a["seed"]
                completed = rec["status"] == "completed"
                fixed = audit.get("parameter_mode", "refit") == "known"
                totals["native_reconstructions"] += completed
                totals["native_refits"] += completed and not fixed
                totals["native_fixed_evaluations"] += completed and fixed
                for route in ROUTES:
                    if route in rec["routes"]:
                        null_scores[route].append(checked_s(rec["routes"][route], pair_counts[route]))
            for route in ROUTES:
                score = arm["scores"][route]
                if len(null_scores[route]) != data["B"]:
                    assert score["status"] == "unavailable"
                    continue
                # Compare the saved S values exactly: no tolerance added to tail ties.
                actual_s = audit["observed_routes"][route]["summary"]["S"]
                actual_null = [r["routes"][route]["summary"]["S"] for r in arm["records"]]
                extreme = sum(s >= actual_s if tail == "upper" else s <= actual_s for s in actual_null)
                expected = (extreme+1.)/(data["B"]+1)
                assert score["extreme_count"] == extreme and score["score"] == expected
                assert score["trigger_5pct"] == (expected <= .05)
                assert record["scores"][name][route] == score
                arm_counts[name][route].append(score["trigger_5pct"])
            sample_rows.append(dict(replicate=index, arm=name, observed_S=obs,
                                    scores={r: arm["scores"][r].get("score") for r in ROUTES},
                                    observed_RR={r:audit["observed_routes"][r]["summary"]["RR_adjusted"] for r in ROUTES}))
    for arm in arms:
        totals["scores"][arm] = {}
        for route, values in arm_counts[arm].items():
            summary = data["summary"][arm][route]
            assert summary["analyzable"] == len(values) and summary["triggered"] == sum(values)
            totals["scores"][arm][route] = summary
    return dict(status="verified", totals=totals, samples=sample_rows,
                note="No engines called; all saved forward attempts replayed and tail counts independently recalculated")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        parser.error("Use a new verification output")
    result = verify(Path(args.experiment).resolve())
    save(output, result)
    print(json.dumps(result["totals"], sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
