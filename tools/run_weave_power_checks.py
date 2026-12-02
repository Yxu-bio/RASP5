"""Executable checks of power profiles, prior native outputs and size amendments."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tools"))
import run_weave_power_campaign as power
import run_weave_epoch_campaign as coordinator
from amend_weave_campaign_size import amend


def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected rejection")


def verify_saved(root):
    data = json.loads((root/"campaign.json").read_text(encoding="utf-8"))
    with power.profile_scope():
        power.initialize(root,data["options"],True)
        selected,_ = coordinator.stage_plan(data["plan"],data["options"]["outer"],data["through"])
        if set(data["chunks"]) != {r["id"] for r in selected}:
            raise ValueError("Incomplete power checkpoint")
        rebuilt = deepcopy(data)
        for row in selected:
            binding = data["chunks"][row["id"]]
            rebuilt["chunks"][row["id"]] = coordinator.run_chunk(root,row,data["options"],binding)
        summary = coordinator.summarize(rebuilt)
        if summary != data["summary"]:
            raise ValueError("Saved power summary differs from replay")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True)
    parser.add_argument("--suite")
    parser.add_argument("--campaign")
    args = parser.parse_args()
    root = Path(args.output).resolve()
    if root.drive.upper() != "D:":
        parser.error("Evidence must be on D:")
    root.mkdir(parents=True,exist_ok=False)
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    checks = []
    def passed(name):
        checks.append(name)
        print("PASS "+name,flush=True)
    streams = set()
    profiles = [coordinator.make_plan(100,5,"simple-null")]+[power.plan(100,5,p) for p in power.PROFILES]
    for plan in profiles:
        assert len(plan) == 40
        for a,b in zip(plan[::2],plan[1::2]):
            assert a["forward_seed"] == b["forward_seed"] and a["audit_seed_base"] == b["audit_seed_base"]
        local = {(r["forward_seed"],i) for r in plan for i in range(1,r["count"]+1)}
        assert len(local) == 100 and not streams & local
        streams |= local
    assert len(streams) == 300
    passed("Three 100-dataset groups use distinct generating streams and exact known/refit pairing")
    options = dict(profile="simple-power-3",outer=2,chunk=1,inner=19,histories=8,threads=4,jobs=2,max_attempts=1000)
    original = {name:getattr(coordinator,name) for name in ("make_plan","source_files","initialize","command","validate_chunk","summarize","run_chunk","run")}
    with power.profile_scope():
        assert coordinator.run is original["run"] and coordinator.run_chunk is original["run_chunk"]
        fixture = power.initialize(root/"fixture",options,False)
        assert power.initialize(root/"fixture",options,True) == fixture
        for profile,(_,tail,_,_) in power.PROFILES.items():
            opts = dict(options,profile=profile)
            for row in power.plan(2,1,profile):
                cmd = power.command(root/"fixture",row,opts,root/"unused")
                assert cmd[cmd.index("--tail")+1] == tail
                assert cmd[cmd.index("--parameter-mode")+1] == row["scenario"]
                assert power.declaration(profile)["tail"] == tail
        changed = dict(options,inner=99)
        rejects(lambda: power.initialize(root/"fixture",changed,True))
    assert all(getattr(coordinator,k) is v for k,v in original.items())
    passed("Power profiles reuse queue/cancel/resume, freeze science and restore original coordinator functions")
    oldopts = dict(options,profile="simple-null",outer=6)
    amendment_root = root/"amendment"
    data = coordinator.initialize(amendment_root,oldopts,False)
    (amendment_root/"chunks/known-b001").mkdir(parents=True)
    data.update(status="checkpoint",through=1,summary=coordinator.summarize(data))
    coordinator.save(amendment_root/"campaign.json",data)
    before = (amendment_root/"campaign.json").read_bytes()
    (amendment_root/"chunks/known-b005").mkdir()
    rejects(lambda: amend(amendment_root,4,"Test explicit user amendment"))
    (amendment_root/"chunks/known-b005").rmdir()
    assert (amendment_root/"campaign.json").read_bytes() == before
    record = amend(amendment_root,4,"Test explicit user amendment")
    assert (amendment_root/record["prior_manifest"]).read_bytes() == before
    updated = coordinator.initialize(amendment_root,dict(oldopts,outer=4),True)
    assert updated["through"] == 4 and len(updated["plan"]) == 8
    passed("Size amendment archives original bytes, preserves seeds and rejects dropping executed blocks")
    native = []
    if args.suite:
        suite = Path(args.suite).resolve()
        for multiplier,tag in ((3.,"3p0"),(.3,"0p3")):
            profile = "simple-power-3" if multiplier == 3 else "simple-power-0p3"
            opts = dict(options,profile=profile,outer=1)
            for mode in ("known","refit"):
                name = mode+"-m"+tag
                row = dict(scenario=mode,count=1,audit_seed_base=25000)
                _,checked = power.validate_chunk(suite/name,row,opts,suite/(name+".json"))
                assert checked["totals"]["accepted"] == 19 and len(checked["directional_samples"]) == 1
                native.append(dict(cell=name,totals=checked["totals"]))
        passed("Four prior real B19/K8 native power cells: fixed/refit parameters, tails and independent rank replay")
    saved = verify_saved(Path(args.campaign).resolve()) if args.campaign else None
    if saved:
        passed("Full saved power campaign independently reopened and replayed")
    coordinator.save(root/"report.json",dict(status="complete",checks=checks,native=native,saved=saved))


if __name__ == "__main__":
    main()
