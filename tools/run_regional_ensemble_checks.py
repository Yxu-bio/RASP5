"""Exact weighted-pool accounting and immutable v1 replay checks."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--legacy", type=Path, required=True)
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from application.services.regional_assembly_service import RegionalAssemblyService, digest
    from application.services.regional_assembly_statistics import summarize_ensemble
    from domain.models.regional_assembly_config import RegionalAssemblyConfig
    checks = []
    def passed(name):
        checks.append(name)
        print("PASS " + name, flush=True)
        (args.workdir / "report.json").write_text(json.dumps(dict(checks=checks), indent=2), encoding="utf-8")
    def rejects(call):
        try:
            call()
        except ValueError:
            return
        raise AssertionError("Expected explicit rejection")
    def pool(identity, clade, count, weight, residents):
        return dict(object_id=identity, name=identity, clade=clade, group="Group", weight=weight,
                    histories={i: [dict(kind="root", age=1., before=[], after=[["A"]]*residents)] for i in range(count)})
    pools = [pool("tree1", "Clade1", 20, 1., 1), pool("tree2", "Clade1", 50, 3., 2), pool("tree3", "Clade2", 20, 1., 4)]
    def run(inputs=pools, n=20, seed=19):
        return summarize_ensemble(inputs, {"A": ["A"]}, 1., 1., n, seed)
    result = run()
    assert result == run()
    assert [r["selected_histories"] for r in result["pool_allocations"]] == [5, 15, 20]
    assert len(result["pairings"]) == 40
    for identity in ("tree1", "tree2", "tree3"):
        selected = [r["sample"] for r in result["pairings"] if r["pool_object_id"] == identity]
        assert len(selected) == len(set(selected))
    counts = Counter(r["residents_end"] for r in result["joint_rows"] if r["group"] == "All clades")
    assert counts == {5: 5, 6: 15}, counts
    passed("Unequal weights, unequal pool sizes, one history per clade, distinct samples and exact combined counts")
    fractional = [pool("one", "C", 100, 1., 1), pool("two", "C", 100, 2., 2), pool("three", "C", 100, 4., 3)]
    totals = [0, 0, 0]
    for seed in range(1000):
        allocated = run(fractional, 10, seed)["pool_allocations"]
        assert sum(a["selected_histories"] for a in allocated) == 10
        for i, row in enumerate(allocated):
            target = row["normalized_weight"]*10
            assert abs(row["selected_histories"]-target) < 1.
            totals[i] += row["selected_histories"]
    assert all(abs(total/1000.-10.*w/7.) < .05 for total, w in zip(totals, [1, 2, 4])), totals
    passed("Fractional quotas stay within one sample of requested shares across 1000 seeds")
    too_small = deepcopy(pools)
    too_small[1]["histories"] = {0: too_small[1]["histories"][0]}
    rejects(lambda: run(too_small))
    duplicate = deepcopy(pools)
    duplicate[1]["object_id"] = duplicate[0]["object_id"]
    rejects(lambda: run(duplicate))
    sources = [dict(object_id=p["object_id"], clade=p["clade"], group=p["group"], weight=p["weight"],
                    area_mapping={"A": "A"}, ma_per_unit=1.) for p in pools]
    cfg = RegionalAssemblyConfig(sources=sources, regions={"A": ["A"]}, replicates=20)
    cfg.validate()
    for value in (0., -1., float("nan"), float("inf"), True):
        bad = deepcopy(cfg)
        bad.sources[0]["weight"] = value
        rejects(bad.validate)
    for key, value in (("group", "Other"), ("area_mapping", {"A": "Elsewhere"})):
        bad = deepcopy(cfg)
        bad.sources[1][key] = value
        rejects(bad.validate)
    passed("Insufficient histories, repeated pool IDs, invalid weights and inconsistent clade definitions rejected")
    legacy_files = sorted(args.legacy.rglob("regional-assembly.json"))
    verified = 0
    for path in legacy_files:
        original = json.loads(path.read_text(encoding="utf-8"))
        if original.get("version") != 1:
            continue
        before = digest(path)
        assert RegionalAssemblyService.read(path) == original
        assert digest(path) == before
        verified += 1
    assert verified >= 4, verified
    passed("%s original v1 R/Rust/dated results replay exactly without rewriting" % verified)


if __name__ == "__main__":
    main()
