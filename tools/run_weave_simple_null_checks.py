"""Check paired null plans, directional ranks, missingness and persisted campaigns."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"tools"))
import run_weave_epoch_campaign as campaign
import weave_simple_null_profile as profile


def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected ValueError")


def verify_saved(root):
    data = json.loads((root/"campaign.json").read_text(encoding="utf-8"))
    assert data["options"]["profile"] == "simple-null"
    campaign.initialize(root, data["options"], True)
    selected, _ = campaign.stage_plan(data["plan"], data["options"]["outer"], data["through"])
    assert set(data["chunks"]) == {r["id"] for r in selected}
    checked = deepcopy(data)
    for row in selected:
        binding = data["chunks"][row["id"]]
        target = root/binding["path"]
        assert campaign.digest(target/"experiment.json") == binding["receipt_sha256"]
        checked["chunks"][row["id"]] = campaign.checked_record(root, target, row, data["options"], True)
    summary = campaign.summarize(checked)
    assert summary == data["summary"]
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--campaign")
    args = parser.parse_args()
    output = Path(args.output).resolve()
    if output.drive.upper() != "D:":
        parser.error("Write check evidence on D:")
    output.mkdir(parents=True, exist_ok=False)
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    checks = []
    def passed(name):
        checks.append(name)
        print("PASS " + name, flush=True)
    plan = campaign.make_plan(300,5,"simple-null")
    assert len(plan) == 120
    for mode in profile.MODES:
        assert [i for r in plan if r["scenario"] == mode for i in range(r["first"],r["first"]+r["count"])] == list(range(1,301))
    for a,b in zip(plan[::2], plan[1::2]):
        assert a["forward_seed"] == b["forward_seed"] and a["audit_seed_base"] == b["audit_seed_base"]
    assert len({(r["forward_seed"],i) for r in plan for i in range(1,r["count"]+1)}) == 300
    assert len({r["audit_seed_base"]+i for r in plan for i in range(1,r["count"]+1)}) == 300
    selected, limit = campaign.stage_plan(plan,300,30)
    assert len(selected) == 12 and limit == 30
    for value in (0,29,301,True):
        rejects(lambda: campaign.stage_plan(plan,300,value))
    rejects(lambda: campaign.make_plan(300,5,"unknown"))
    passed("300 distinct outer RNG streams, paired modes, fixed checkpoint boundaries")
    options = dict(profile="simple-null", outer=3, chunk=3, inner=19, histories=8,
                   threads=4, jobs=2, max_attempts=1000)
    data = campaign.initialize(output/"fixture",options,False)
    assert data["declaration"]["tails"] == ["upper","lower"]
    for row in data["plan"]:
        cfg = campaign.load_design(output/"fixture/inputs"/(row["id"]+".json"))
        assert len(cfg["periods"]) == 1 and cfg["trait_multipliers"] == [1.,1.]
        assert cfg["root_trait"] == [.5,.5] and len(cfg["root_range"]) == 7
        cmd = campaign.command(output/"fixture",row,options,output/"unused")
        assert cmd[cmd.index("--parameter-mode")+1] == row["scenario"]
        assert cmd[cmd.index("--arms")+1] == ("known_epochs" if row["scenario"] == "known" else "fitted_homogeneous")
    assert campaign.initialize(output/"fixture",options,True) == data
    altered = deepcopy(data)
    altered["declaration"]["tails"] = ["upper"]
    campaign.save(output/"fixture/campaign.json",altered)
    rejects(lambda: campaign.initialize(output/"fixture",options,True))
    campaign.save(output/"fixture/campaign.json",data)
    passed("Frozen constant model, independent equal roots, real command modes and immutable inference declaration")

    # A failed eligible sample and a monomorphic sample must not become non-rejections.
    for row in data["plan"]:
        samples = []
        for index in range(1,4):
            sample = dict(replicate=index, truth_sha256=str(index), eligible=index != 3,
                          scores={t:{} for t in profile.TAILS})
            if index == 1:
                for tail in profile.TAILS:
                    for route in campaign.ROUTES:
                        sample["scores"][tail][route] = dict(status="complete", trigger_5pct=tail == "upper")
            samples.append(sample)
        data["chunks"][row["id"]] = dict(status="verified",records=[],verification=dict(
            totals=dict(outer=3,monomorphic=1,failed=1,completed=1),directional_samples=samples))
    summary = campaign.summarize(data)
    s = summary["modes"]["known"]["tails"]["upper"]["reconstructed_both"]
    assert (s["eligible"],s["analyzable"],s["triggered"],s["unavailable"]) == (2,1,1,1)
    assert s["unresolved_outcome_fraction_bounds"] == [.5,1.]
    assert summary["paired"]["upper"]["reconstructed_both"]["both"] == 1
    assert s["cp95"][0] < s["cp95"][1]
    data["chunks"][data["plan"][1]["id"]]["verification"]["directional_samples"][0]["truth_sha256"] = "different"
    rejects(lambda: campaign.summarize(data))
    passed("Outer denominators exclude monomorphic samples, retain failures and reject mismatched pairs")

    rank_root = output/"rank-fixture"
    (rank_root/"forward/sample-000001").mkdir(parents=True)
    campaign.save(rank_root/"forward/sample-000001/truth.json",dict(eligibility=dict(both_tip_traits=True)))
    cfg = campaign.load_design(ROOT/"tools/weave_forward_designs/constant-equal-null.json")
    from weave_baseline_protocol import contract
    result = dict(parameter_mode="known",tail="upper",arms=["known_epochs"],baseline=contract(cfg,"known","upper"),
        records=[dict(replicate=1,reconstruction_status="complete",audit_status="complete",audit="audit/audit.json")])
    obs = {r:dict(summary=dict(S=1.)) for r in campaign.ROUTES}
    records = [dict(routes={r:dict(summary=dict(S=0.)) for r in campaign.ROUTES}) for _ in range(19)]
    saved = {r:dict(score=.05) for r in campaign.ROUTES}
    audit = dict(parameter_mode="known",arms=dict(known_epochs=dict(records=records,scores=saved)),observed_routes=obs)
    with patch("weave_forward.load_design",return_value=cfg), patch("run_weave_epoch_experiment.read_receipt",return_value=audit):
        scores = profile.verify_chunk(rank_root,result,"known",options)[0]["scores"]
        assert scores["upper"][campaign.ROUTES[0]]["score"] == .05
        assert scores["lower"][campaign.ROUTES[0]]["score"] == 1.
        records[0]["routes"] = obs
        for r in campaign.ROUTES:
            saved[r]["score"] = .1
        scores = profile.verify_chunk(rank_root,result,"known",options)[0]["scores"]
        assert scores["upper"][campaign.ROUTES[0]]["score"] == .1
        records.pop()
        scores = profile.verify_chunk(rank_root,result,"known",options)[0]["scores"]
        assert scores["lower"][campaign.ROUTES[0]]["status"] == "unavailable"
    passed("Independent inclusive upper/lower ranks, exact 5% boundary, ties and incomplete null sets")
    native = verify_saved(Path(args.campaign).resolve()) if args.campaign else None
    if native:
        passed("Persisted real campaign: inputs, native requests, all replayed histories, two tails and stored summary")
    campaign.save(output/"report.json",dict(status="complete",checks=checks,native=native))


if __name__ == "__main__":
    main()
