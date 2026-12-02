"""Executable forward-simulator validation, not an inferential power study."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from weave_forward import (branch, choose, load_design, opportunity_diagnostic,
                           period_at, prepare, run, save, score, simulate, stream,
                           validate_design, worker)


def rejects(call, error=ValueError):
    try:
        call()
    except error:
        return
    raise AssertionError("Expected explicit rejection")


def native_case(cfg, output):
    cfg = deepcopy(cfg)
    cfg["replicates"] = 2
    cfg["threads"] = 2
    run(cfg, output)
    native = json.loads((output / "native-kernels.json").read_text(encoding="utf-8"))
    return prepare(cfg, native), native


def analytic_joint_q(cfg, period, states):
    q = [[0. for _ in states] for _ in states]
    for i, (x, b) in enumerate(states):
        for j, (z, c) in enumerate(states):
            if z != x and c == b:
                q[i][j] = period["q01"] if x == 0 else period["q10"]
            elif z == x and c != b:
                if b & c == b and bin(b ^ c).count("1") == 1:
                    target = (b ^ c).bit_length()-1
                    q[i][j] = cfg["d"] * cfg["trait_multipliers"][x] * sum(
                        period["dispersal"][a][target] for a in range(len(cfg["areas"])) if b & (1<<a))
                elif b & c == c and bin(b ^ c).count("1") == 1:
                    q[i][j] = cfg["e"]
        q[i][i] = -sum(q[i])
    return q


def verify_history(cfg, prepared, h):
    nodes = prepared["nodes"]
    by_child = {b["child"]: b for b in h["branches"]}
    assert set(by_child) == set(prepared["parent"])
    total, counted = 0.0, 0
    for b in h["branches"]:
        rows = b["intervals"]
        assert rows[0]["older"] == nodes[b["parent"]]["age"]
        assert rows[-1]["younger"] == nodes[b["child"]]["age"]
        assert all(a["younger"] == c["older"] for a, c in zip(rows, rows[1:]))
        for row in rows:
            assert row["older"] > row["younger"]
            p = cfg["periods"][row["period"]]
            assert p["younger"] <= row["younger"] < row["older"] <= p["older"]
            total += row["older"] - row["younger"]
        for e in b["events"]:
            counted += 1
            before = next(r for r in rows if r["younger"] == e["age"])
            after = next(r for r in rows if r["older"] == e["age"])
            assert (before["trait"], before["range_bits"]) == (e["trait_before"], e["before"])
            assert (after["trait"], after["range_bits"]) == (e["trait_after"], e["after"])
            if e["kind"] == "range_expansion":
                assert e["before"] & e["after"] == e["before"]
                assert bin(e["before"] ^ e["after"]).count("1") == 1
            if e["kind"] == "local_extirpation":
                assert e["before"] & e["after"] == e["after"] and e["after"] > 0
    assert math.isclose(total, sum(nodes[p]["age"]-nodes[c]["age"] for c, p in prepared["parent"].items()))
    assert counted == h["event_count"]
    diagnostic = opportunity_diagnostic(h, prepared)
    assert math.isclose(diagnostic["lineage_time"], total)
    assert math.isclose(sum(r["fraction"] for r in diagnostic["time_by_omega"]), 1.)
    for s in h["splits"]:
        assert s["child_nodes"] == nodes[s["node"]]["children"]
        ancestor = by_child[s["node"]]["intervals"][-1] if s["node"] in by_child else dict(
            trait=h["root_trait"], range_bits=h["root_range"])
        assert (ancestor["trait"], ancestor["range_bits"]) == (s["inherited_trait"], s["parent_range"])
        options = prepared["periods"][s["period"]]["splits"][s["parent_range"]]
        assert tuple(s["child_ranges"] + [s["conditional_probability"], s["native_coo_entry"]]) in options
        for child, bits in zip(s["child_nodes"], s["child_ranges"]):
            first = by_child[child]["intervals"][0]
            assert first["trait"] == s["inherited_trait"] and first["range_bits"] == bits
    for tip in h["tips"]:
        node = next(i for i, n in nodes.items() if n["tip"] == tip["taxon"])
        end = by_child[node]["intervals"][-1]
        assert (end["trait"], end["range_bits"]) == (tip["trait"], tip["range_bits"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    started = time.time()
    checks, details = [], {}
    def passed(label):
        checks.append(label)
        save(output / "report.json", dict(status="running", checks=checks, details=details))
        print("PASS: " + label, flush=True)
    cfg = load_design(ROOT / "tools/weave_forward_designs/heterogeneous-dec.json")
    for key, value in (("include_null_range", True), ("unused", 1), ("d", -1), ("e", float("nan")),
                       ("seed", True), ("root_trait", [.2, .2]), ("trait_multipliers", [2, 3])):
        bad = deepcopy(cfg)
        bad[key] = value
        rejects(lambda: validate_design(bad))
    bad = deepcopy(cfg)
    bad["periods"][0]["younger"] = 1
    rejects(lambda: validate_design(bad))
    passed("Strict versioned design; no unknown fields, implicit null or survival conditioning")
    prepared, native = native_case(cfg, output / "DEC")
    passed("Native R kernel export; directional d/e transitions, COO normalization and Chinese-safe subprocess boundary")
    for modify in (
            lambda n: n.update(conditional_on_tips=True),
            lambda n: n["periods"][0]["q_d"][0].__setitem__(1, -1.),
            lambda n: n["periods"][0]["coo_rowsums"].__setitem__(0, 99.),
            lambda n: n["nodes"][0].update(age=-1)):
        bad = deepcopy(native)
        modify(bad)
        rejects(lambda: prepare(cfg, bad))
    passed("Reject conditional kernels, malformed Q, wrong COO normalization and invalid tree ages")
    for model in ("DECJ", "DIVALIKE", "DIVALIKEJ", "BAYAREALIKE", "BAYAREALIKEJ"):
        alt = deepcopy(cfg)
        alt["model"] = model
        alt["j"] = .2 if model.endswith("J") else 0
        ap, _ = native_case(alt, output / model)
        for i in range(1, 101):
            verify_history(alt, ap, simulate(alt, ap, i))
        passed("Native %s ordered inheritance and 100 complete forward histories" % model)
    for maximum in (1, 2):
        alt = deepcopy(cfg)
        alt["max_range_size"] = maximum
        ap, _ = native_case(alt, output / ("maximum-%d" % maximum))
        for i in range(20):
            h = simulate(alt, ap, i+1)
            verify_history(alt, ap, h)
            assert all(bin(r["range_bits"]).count("1") <= maximum for b in h["branches"] for r in b["intervals"])
    passed("Range-size constraints, including max=1 with no legal expansion and no empty-range leakage")
    for i in range(1, 101):
        verify_history(cfg, prepared, simulate(cfg, prepared, i))
    omega = prepared["periods"][0]["omega"]
    details["opportunity"] = dict(by_range=omega,
        positive_ratio=max(v for v in omega.values() if v > 0)/min(v for v in omega.values() if v > 0))
    assert details["opportunity"]["positive_ratio"] > 90
    passed("Whole-tree ancestry, child order, event continuity, coverage and >90-fold positive opportunity contrast")
    # Freeze a complete epoch model, not post-hoc manipulation of histories.
    epoch = deepcopy(cfg)
    epoch["trait_multipliers"] = [1, 1]
    young = deepcopy(epoch["periods"][0])
    young.update(older=1.0, q01=2., q10=.05)
    old = deepcopy(young)
    old.update(younger=1., older=3., q01=.05, q10=2.)
    old["dispersal"] = [[v*.01 for v in row] for row in young["dispersal"]]
    epoch["periods"] = [young, old]
    ep, en = native_case(epoch, output / "common-environment")
    assert period_at(epoch, 1.) == 0 and period_at(epoch, 1.+1e-12) == 1
    for i in range(1, 101):
        verify_history(epoch, ep, simulate(epoch, ep, i))
    passed("Common environment: period-dependent trait Q and geography, exact boundaries, no direct trait multiplier")
    zero = deepcopy(cfg)
    zero["d"] = zero["e"] = 0
    zero["periods"][0].update(q01=0, q10=0)
    zs = [simulate(zero, prepared, i) for i in range(1, 51)]
    assert all(h["event_count"] == 0 and not h["eligibility"]["both_tip_traits"] for h in zs)
    passed("Zero-rate and monomorphic data retained without redraw; full node inheritance still applied")
    high = deepcopy(cfg)
    high["periods"][0].update(q01=100000, q10=100000)
    high["max_events_per_history"] = 1
    rejects(lambda: simulate(high, prepared, 1))
    stop = output / "stop-test"
    stop.touch()
    rejects(lambda: simulate(cfg, prepared, 1, str(stop)), InterruptedError)
    rejects(lambda: run(cfg, output / "DEC"), FileExistsError)
    passed("Cancellation, event cap and no-overwrite fail explicitly instead of returning incomplete histories")
    import threading
    cancel_dir = output / "cancelled-run"
    def cancel_export():
        deadline = time.monotonic() + 30
        while not cancel_dir.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        if cancel_dir.exists():
            (cancel_dir/"CANCEL").touch()
    trigger = threading.Thread(target=cancel_export)
    trigger.start()
    try:
        rejects(lambda: run(cfg, cancel_dir), InterruptedError)
    finally:
        trigger.join()
    cancelled = json.loads((cancel_dir/"run.json").read_text(encoding="utf-8"))
    assert cancelled["status"] == "cancelled" and not (cancel_dir/"summary.json").exists()
    failed_dir = output/"failed-native-run"
    rejects(lambda: run(cfg, failed_dir, rscript=output/"does-not-exist.exe"), FileNotFoundError)
    assert json.loads((failed_dir/"run.json").read_text(encoding="utf-8"))["status"] == "failed"
    passed("Real run lifecycle persists cancellation and native-process failure without a successful summary")
    sequential = [worker(cfg, prepared, i, None) for i in range(1, 25)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(worker, cfg, prepared, i, None) for i in range(1, 25)]
        parallel = [f.result() for f in futures]
    assert parallel == sequential
    passed("Identical full histories and statistics with one versus four processes")
    # Independent finite-state CTMC oracle: analytical rules, not native Q export.
    bits = sorted(prepared["periods"][0]["omega"])
    states = [(x, b) for x in (0, 1) for b in bits]
    q = analytic_joint_q(cfg, cfg["periods"][0], states)
    duration, size = .8, 12000
    save(output / "expm-request.json", dict(Q=q, duration=duration))
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from infrastructure.process_launch import no_console_creationflags
    import subprocess
    subprocess.run([str(ROOT/"engines/R/bin/Rscript.exe"), "--vanilla",
        str(ROOT/"tools/weave_forward_expm.R"), str(output/"expm-request.json"),
        str(output/"expm-reference.json"), str(ROOT/"engines/R/site-library")], check=True,
        env=build_r_subprocess_environment(ROOT/"engines/R/site-library"),
        creationflags=no_console_creationflags())
    expected = json.loads((output/"expm-reference.json").read_text(encoding="utf-8"))["P"][states.index((0,1))]
    observed = Counter()
    for i in range(size):
        x, y, _, _ = branch(cfg, prepared, 0, 1, duration, 0, stream(1427, i, "expm"), 100000)
        observed[(x,y)] += 1
    difference = []
    for state, probability in zip(states, expected):
        difference.append(abs(observed[state]/size - probability))
        assert difference[-1] < 6*math.sqrt(probability*(1-probability)/size)+.002
    details["coupled_expm"] = dict(simulations=size, max_probability_error=max(difference),
        probabilities=[dict(trait=s[0], range_bits=s[1], expected=float(p), observed=observed[s]/size)
                       for s,p in zip(states,expected)])
    passed("12000 joint branch simulations agree with independently constructed CTMC matrix exponential")
    save(output / "epoch-expm-request.json", dict(stages=[
        dict(Q=analytic_joint_q(epoch, old, states), duration=.8),
        dict(Q=analytic_joint_q(epoch, young, states), duration=1.)]))
    subprocess.run([str(ROOT/"engines/R/bin/Rscript.exe"), "--vanilla",
        str(ROOT/"tools/weave_forward_expm.R"), str(output/"epoch-expm-request.json"),
        str(output/"epoch-expm-reference.json"), str(ROOT/"engines/R/site-library")], check=True,
        env=build_r_subprocess_environment(ROOT/"engines/R/site-library"),
        creationflags=no_console_creationflags())
    expected = json.loads((output/"epoch-expm-reference.json").read_text(encoding="utf-8"))["P"][states.index((0,1))]
    observed = Counter()
    for i in range(size):
        x, y, _, _ = branch(epoch, ep, 0, 1, 1.8, 0, stream(1917, i, "epoch-expm"), 100000)
        observed[(x,y)] += 1
    errors = [abs(observed[s]/size-p) for s,p in zip(states, expected)]
    assert all(error < 6*math.sqrt(p*(1-p)/size)+.002 for error,p in zip(errors, expected))
    details["epoch_expm"] = dict(simulations=size, max_probability_error=max(errors))
    passed("12000 epoch-crossing histories agree with ordered old/young matrix-exponential product")
    # Node probabilities must be unconditional normalized native COO weights.
    options = prepared["periods"][0]["splits"][7]
    counts = Counter(choose(stream(193, i, "node"), options, [v[2] for v in options])[3]
                     for i in range(12000))
    for l, r, probability, index in options:
        assert abs(counts[index]/12000-probability) < 6*math.sqrt(probability*(1-probability)/12000)+.002
    passed("12000 unconditional node draws agree with native ordered-daughter probabilities")
    controls = {}
    for label, multiplier in (("null",1.), ("promote",3.), ("suppress",.3)):
        alt = deepcopy(cfg)
        alt["trait_multipliers"][1] = multiplier
        rows = [score(simulate(alt, prepared, i), prepared) for i in range(1,1001)]
        sums = {k: sum(r[k] for r in rows) for k in ("N0","N1","E0","E1","T0","T1","U")}
        ratio = (sums["N1"]/sums["E1"])/(sums["N0"]/sums["E0"])
        controls[label] = dict(replicates=len(rows), true_multiplier=multiplier,
            pooled_RR_adjusted=ratio, mean_U=sums["U"]/len(rows), totals=sums)
        assert abs(math.log(ratio/multiplier)) < .3, controls[label]
    details["known_truth_controls"] = controls
    passed("3000 known-truth heterogeneous full-tree controls recover aggregate rate multipliers; not power")
    save(output / "report.json", dict(status="passed", checks=checks, details=details,
         elapsed_seconds=time.time()-started, inference="not_calibrated",
         note="No p values, no full-history reconstruction power claim."))


if __name__ == "__main__":
    main()
