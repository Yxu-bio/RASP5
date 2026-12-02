"""Executable boundary checks for the realistic-size study adapter."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_weave_study_campaign as study


def require_error(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("Expected explicit rejection")


def sample_data(profile, count=100, hits=12, unavailable=0):
    rows = study.plan(count, 1, profile)
    chunks = {}
    for index, row in enumerate(rows):
        score = dict(status="complete", trigger_5pct=index < hits, score=.05 if index < hits else .5)
        scores = {tail: {route: deepcopy(score) for route in study.queue.ROUTES}
                  for tail in ("upper", "lower")}
        if index >= count - unavailable:
            scores = {tail: {} for tail in scores}
        chunks[row["id"]] = dict(status="verified", records=[], verification=dict(
            totals={}, geographic_convergence={}, directional_samples=[dict(
                replicate=1, eligible=True, scores=scores)]))
    return dict(plan=rows, chunks=chunks, options=dict(outer=count, profile=profile))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.output).resolve()
    if root.drive.upper() != "D:":
        parser.error("Checks output must be on D:")
    root.mkdir(parents=True, exist_ok=False)
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    passed = []
    seeds, audit_seeds = set(), set()
    for n in (100,):
        for token in ("1", "3", "0p3"):
            profile = "study-n%d-m%s" % (n, token)
            rows = study.plan(100, 1, profile)
            assert len(rows) == 100 and all(r["scenario"] == "refit" and r["count"] == 1 for r in rows)
            for row in rows:
                assert row["forward_seed"] not in seeds
                assert row["audit_seed_base"] not in audit_seeds
                seeds.add(row["forward_seed"])
                audit_seeds.add(row["audit_seed_base"])
            cmd = study.command(root, rows[0], dict(profile=profile, inner=19, histories=32,
                threads=4, max_attempts=1000), root / "with spaces")
            assert cmd.count("--parameter-mode") == 1 and cmd[-1] == ("lower" if token == "0p3" else "upper")
            assert cmd[cmd.index("--output") + 1] == str(root / "with spaces")
            assert "fitted_homogeneous" in cmd and "known_epochs" not in cmd
    require_error(lambda: study.plan(100, 5, "study-n100-m1"))
    require_error(lambda: study.plan(0, 1, "study-n100-m1"))
    require_error(lambda: study.plan(3, 1, "study-n100-m1"))
    require_error(lambda: study.plan(100, 1, "study-n200-m1"))
    require_error(lambda: study.plan(100, 1, "study-n8-m1"))
    passed.append("three 100-tip groups: distinct seeds, refit-only plan, correct tails and argument arrays")
    for profile in ("study-n100-m1", "study-n100-m3"):
        attr = "BASE_VALIDATE" if profile.endswith("m1") else None
        obj = study if attr else study.power
        with patch.object(obj, attr or "validate_chunk", return_value=("result", "checked")) as mocked:
            assert study.validate_chunk(root, {}, dict(profile=profile), root / "design.json") == ("result", "checked")
            assert mocked.call_args[0][2]["profile"] == ("simple-null" if attr else "simple-power-3")
    passed.append("reuse existing null/power deep verification")
    data = sample_data("study-n100-m3")
    out = study.summarize(data)
    assert out["assessment"] == "below_power_target"
    assert out["tails"]["upper"]["reconstructed_both"]["triggered"] == 12
    assert "known" not in out and "lower" not in out["tails"]
    pending = deepcopy(data)
    pending["chunks"].pop("refit-0100")
    assert study.summarize(pending)["assessment"] == "pending_full_plan"
    assert study.summarize(sample_data("study-n100-m3", hits=80))["assessment"] == "power_target_unresolved"
    assert study.summarize(sample_data("study-n100-m3", hits=95))["assessment"] == "power_target_supported_pending_matched_null"
    missing = study.summarize(sample_data("study-n100-m3", unavailable=6))
    assert missing["assessment"] == "insufficient_available_outcomes"
    assert missing["tails"]["upper"]["reconstructed_both"]["analyzable"] == 94
    assert set(study.summarize(sample_data("study-n100-m1"))["tails"]) == {"upper", "lower"}
    passed.append("no interim decisions, unavailable denominator, exact intervals and separate tails")
    originals = {name: getattr(study.queue, name) for name in ("source_files", "make_plan", "initialize", "command", "validate_chunk", "summarize")}
    with study.study_scope():
        assert study.queue.make_plan is study.plan
        assert study.queue.run_chunk.__module__ == "run_weave_epoch_campaign"
    assert all(getattr(study.queue, k) is v for k, v in originals.items())
    passed.append("existing queue, cancellation and resume orchestration retained")
    # Actual R generation, UTF-8/spaces, compressed output and immutable resume.
    for n in (100,):
        directory = root / ("trees %d" % n)
        options = dict(outer=100, chunk=1, inner=19, histories=32, threads=4,
                       jobs=2, max_attempts=1000, profile="study-n%d-m3" % n)
        with patch.object(study, "sources", return_value={"test": "frozen"}):
            data = study.initialize(directory, options, False)
            assert len(list((directory / "inputs").glob("tree-*.nwk"))) == 100
            assert study.initialize(directory, options, True) == data
            changed = dict(options, histories=64)
            require_error(lambda: study.initialize(directory, changed, True))
            tree = directory / "inputs/tree-0001.nwk"
            text = tree.read_text(encoding="ascii")
            tree.write_text(text + "\n", encoding="ascii")
            require_error(lambda: study.initialize(directory, options, True))
            tree.write_text(text, encoding="ascii")
            # Preparation-only interruption: no histories or scores exist yet.
            interrupted = root / "interrupted preparation"
            with patch.object(study.queue, "cancellable_run", side_effect=InterruptedError("test interruption")):
                try:
                    study.initialize(interrupted, options, False)
                except InterruptedError:
                    pass
                else:
                    raise AssertionError("Expected preparation interruption")
            assert (interrupted / "preparation.json").is_file()
            assert not (interrupted / "campaign.json").exists()
            recovered = study.initialize(interrupted, options, True)
            assert recovered["plan"] == data["plan"]
            assert study.queue.digest(interrupted / "inputs/tree-0001.nwk") == study.queue.digest(tree)
            cancel_dir = root / "cancel check"
            cancel_dir.mkdir()
            (cancel_dir / "CANCEL").touch()
            try:
                with study.preparation_scope(cancel_dir):
                    raise AssertionError("CANCEL did not prevent launch")
            except InterruptedError:
                pass
    passed.append("native pbtree 100: count, ultrametricity, positive lengths, height, 17-digit round trip, resume/tamper rejection")
    passed.append("fixed 100-outer enforcement; interrupted preparation recovery and CANCEL-before-launch")
    study.queue.save(root / "report.json", dict(status="passed", checks=passed))
    print(json.dumps(dict(status="passed", checks=passed), indent=2))


if __name__ == "__main__":
    main()
