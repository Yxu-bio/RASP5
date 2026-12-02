"""Scientific plan and summaries for the existing resumable campaign coordinator."""
from collections import Counter
import json
import math
from pathlib import Path

MODES = ("known", "refit")
TAILS = ("upper", "lower")


def plan(outer, chunk):
    rows = []
    for start in range(1, outer+1, chunk):
        block = (start-1)//chunk
        for mode in MODES:
            rows.append(dict(id="%s-b%03d" % (mode, block+1), scenario=mode,
                first=start, count=min(chunk, outer-start+1),
                forward_seed=202610251000+block, audit_seed_base=700000000+1000*block))
    return rows


def declaration():
    return dict(target="conditional false-positive frequency under constant m=1 baseline",
        primary_route="reconstructed_both", tails=list(TAILS), alpha=.05,
        threshold="score <= 0.05", ties="inclusive", score="(1 + extreme_count)/(B + 1)",
        unit="prespecified independent outer dataset; known/refit share the same data",
        conditioning="tree, constant settings, independent equal root priors, both observed tip trait states",
        replacement="none for monomorphic data, failed fits or incomplete tests",
        interval="marginal Clopper-Pearson 95%; not simultaneous across tails/modes or interim looks",
        interpretation="separate directional tests, not a combined two-sided test; interval containing .05 does not prove calibration",
        stopping="fixed outer plan; checkpoint size is operational, never chosen from observed scores")


def verify_chunk(root, result, mode, options):
    from run_weave_epoch_experiment import read_receipt, digest, ROUTES
    from infrastructure.phytools.trait_history_reader import TraitHistoryReader
    from weave_baseline_protocol import contract
    from weave_forward import load_design
    cfg = load_design(root/"forward/design.json")
    expected_arm = "known_epochs" if mode == "known" else "fitted_homogeneous"
    if (result.get("parameter_mode") != mode or result.get("tail") != "upper"
            or result.get("arms") != [expected_arm] or cfg["trait_multipliers"] != [1.,1.]
            or result.get("baseline") != contract(cfg, mode, "upper")):
        raise ValueError("Chunk does not match its simple-null parameter/generator contract")
    samples = []
    for rec in result["records"]:
        truth_path = root/"forward"/("sample-%06d" % rec["replicate"])/"truth.json"
        truth = json.loads(truth_path.read_text(encoding="utf-8"))
        eligible = truth["eligibility"]["both_tip_traits"]
        if (rec["reconstruction_status"] == "ineligible_monomorphic") != (not eligible):
            raise ValueError("Outer eligibility disagrees with the retained forward data")
        row = dict(replicate=rec["replicate"], truth_sha256=digest(truth_path), eligible=eligible,
                   scores={t:{} for t in TAILS}, audit_status=rec.get("audit_status"),
                   reconstruction_status=rec["reconstruction_status"])
        samples.append(row)
        if rec.get("audit_status") != "complete":
            continue
        path = (root/rec["audit"]).resolve()
        if root.resolve() not in path.parents:
            raise ValueError("Unsafe audit path")
        audit = read_receipt(path, "rasp5-weave-epoch-audit-v1")
        if audit.get("parameter_mode") != mode or set(audit["arms"]) != {expected_arm}:
            raise ValueError("Audit uses the wrong parameter mode or null generator")
        arm = audit["arms"][expected_arm]
        Q = contract(cfg, mode, "upper")["Q"]
        for native in path.parent.rglob("trait-histories.json"):
            reader = TraitHistoryReader(native, deep=True)
            if reader.config.model != "ARD" or reader.config.root_prior != "equal":
                raise ValueError("Unexpected reconstructed trait model or root prior")
            if mode == "known":
                if reader.Q != Q or reader.metadata["rate_matrix_mode"] != "fixed_developer":
                    raise ValueError("Known parameter arm silently refitted Q")
            elif reader.metadata["rate_matrix_mode"] != "empirical":
                raise ValueError("Refit arm did not estimate Q")
        for route in ROUTES:
            observed = audit["observed_routes"].get(route, {}).get("summary", {}).get("S")
            values = [r.get("routes", {}).get(route, {}).get("summary", {}).get("S") for r in arm["records"]]
            if observed is None or len(values) != options["inner"] or any(v is None for v in values):
                for tail in TAILS:
                    row["scores"][tail][route] = dict(status="unavailable")
                continue
            if not all(math.isfinite(v) for v in [observed]+values):
                raise ValueError("Nonfinite rank statistic")
            for tail in TAILS:
                count = sum(v >= observed if tail == "upper" else v <= observed for v in values)
                score = (count+1.)/(len(values)+1)
                row["scores"][tail][route] = dict(status="complete", score=score,
                    extreme_count=count, B=len(values), trigger_5pct=score <= .05)
            saved = arm["scores"][route]
            if saved["score"] != row["scores"]["upper"][route]["score"]:
                raise ValueError("Independent upper rank differs from the native experiment record")
    return samples


def summarize(data):
    from application.services.weave_calibration_service import binomial_cp95
    from run_weave_epoch_experiment import ROUTES
    rows = {mode:{} for mode in MODES}
    totals = {mode:Counter() for mode in MODES}
    for block in data["plan"]:
        item = data["chunks"].get(block["id"])
        if not item or item["status"] != "verified":
            continue
        mode = block["scenario"]
        counts = item["verification"]["totals"]
        totals[mode].update({k:counts.get(k,0) for k in ("outer", "monomorphic", "failed", "completed",
            "attempted", "accepted", "rejected", "native_refits", "native_fixed_evaluations", "native_reconstructions")})
        totals[mode].update({"geographic_"+k:v for k,v in item["verification"].get("geographic_convergence",{}).items()})
        for record in item["records"]:
            totals[mode]["inner_fit_failures"] += record.get("inner_fit_failures",0)
            totals[mode]["incomplete_tests"] += record.get("test_status") == "incomplete"
        for sample in item["verification"]["directional_samples"]:
            index = block["first"]+sample["replicate"]-1
            if index in rows[mode] or not block["first"] <= index < block["first"]+block["count"]:
                raise ValueError("Duplicate/out-of-plan outer ID")
            rows[mode][index] = sample
    result = dict(modes={}, paired={}, note="Marginal directional intervals; missing scores are not counted as non-rejections")
    for mode in MODES:
        samples = rows[mode]
        eligible = sum(r["eligible"] for r in samples.values())
        out = dict(counts=dict(totals[mode]), planned=data["options"]["outer"], processed=len(samples),
            eligible=eligible, missing_outer_ids=sorted(set(range(1,data["options"]["outer"]+1))-set(samples)), tails={})
        result["modes"][mode] = out
        for tail in TAILS:
            out["tails"][tail] = {}
            for route in ROUTES:
                valid = [r["scores"][tail].get(route,{}) for r in samples.values() if r["eligible"]
                         and r["scores"][tail].get(route,{}).get("status") == "complete"]
                n, k = len(valid), sum(r["trigger_5pct"] for r in valid)
                missing = eligible-n
                out["tails"][tail][route] = dict(analyzable=n, triggered=k, eligible=eligible, unavailable=missing,
                    proportion=k/n if n else None, cp95=binomial_cp95(k,n) if n else None,
                    unresolved_outcome_fraction_bounds=[k/eligible,(k+missing)/eligible] if eligible else None)
    for index in set(rows["known"]) & set(rows["refit"]):
        if (rows["known"][index]["truth_sha256"] != rows["refit"][index]["truth_sha256"]
                or rows["known"][index]["eligible"] != rows["refit"][index]["eligible"]):
            raise ValueError("Known/refit pairs have different generating data or eligibility")
    for tail in TAILS:
        result["paired"][tail] = {}
        for route in ROUTES:
            cells = Counter(dict(both=0, known_only=0, refit_only=0, neither=0))
            for index in set(rows["known"]) & set(rows["refit"]):
                a = rows["known"][index]["scores"][tail].get(route,{})
                b = rows["refit"][index]["scores"][tail].get(route,{})
                if a.get("status") != "complete" or b.get("status") != "complete":
                    continue
                x,y = a["trigger_5pct"],b["trigger_5pct"]
                cells["both" if x and y else "known_only" if x else "refit_only" if y else "neither"] += 1
            result["paired"][tail][route] = dict(cells)
    return result
