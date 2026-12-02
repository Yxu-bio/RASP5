"""Executable checks for environmental null generation and period opportunities."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"tools"))
from infrastructure.weave.epoch_trait_simulator import (FORMAT, branch, simulate,
    validate_model, time_average_model)
from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
from weave_forward import save
from run_weave_epoch_experiment import generate, scores, receipt, read_receipt


def rejects(fn, exception=ValueError):
    try:
        fn()
    except exception:
        return
    raise AssertionError("Expected rejection")


def transition(a, b, t):
    if a+b == 0:
        return [[1., 0.], [0., 1.]]
    z = math.exp(-(a+b)*t)
    return [[b/(a+b)+a/(a+b)*z, a/(a+b)*(1-z)],
            [b/(a+b)*(1-z), a/(a+b)+b/(a+b)*z]]


def matrix_product(a, b):
    return [[sum(a[i][k]*b[k][j] for k in range(2)) for j in range(2)] for i in range(2)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    checks, details = [], {}
    def passed(name):
        checks.append(name)
        save(output/"report.json", dict(status="running", checks=checks, details=details))
        print("PASS: " + name, flush=True)
    model = dict(format=FORMAT, root=[.5, .5], periods=[
        dict(younger=0., older=1., Q=[[-2., 2.], [.05, -.05]]),
        dict(younger=1., older=3., Q=[[-.05, .05], [2., -2.]])])
    nodes = {0: dict(age=3., children=[1,2], tip=""),
             1: dict(age=0., children=[], tip="A"), 2: dict(age=.3, children=[], tip="B")}
    for change in (lambda m: m.update(extra=1), lambda m: m.update(root=[.2,.2]),
                   lambda m: m["periods"][0].update(Q=[[-1, 1], [-1, 1]]),
                   lambda m: m["periods"][1].update(younger=1.1),
                   lambda m: m["periods"][1].update(Q=[[float("nan"), 0], [0, 0]])):
        bad = deepcopy(model)
        change(bad)
        rejects(lambda: validate_model(bad))
    badnodes = deepcopy(nodes)
    badnodes[0]["age"] = 4.
    rejects(lambda: simulate(badnodes, 0, model, 1))
    badnodes[0]["age"] = 3.
    badnodes[2]["tip"] = "A"
    rejects(lambda: simulate(badnodes, 0, model, 1))
    passed("Strict Q, roots, contiguous epochs, tree coverage and unique tips")
    reference = matrix_product(transition(.05, 2., 2.), transition(2., .05, 1.))
    errors = []
    for start in (0,1):
        n = 12000
        count = sum(branch(model, 3., 0., start, random.Random(100000*start+i))[0] == 1 for i in range(n))
        error = abs(count/float(n)-reference[start][1])
        bound = 6*math.sqrt(reference[start][1]*(1-reference[start][1])/n)+1/n
        assert error < bound, (count, reference, error, bound)
        errors.append(error)
    details["endpoint_max_error"] = max(errors)
    details["endpoint_draws"] = 24000
    passed("24000 branch draws vs independent analytic exp(Q_old*t) exp(Q_young*t)")
    class BoundaryRng:
        def __init__(self):
            self.waits = iter([2., float("inf")])
            self.rates = []
        def expovariate(self, rate):
            self.rates.append(rate)
            return next(self.waits)
    rng = BoundaryRng()
    end, segments, events = branch(model, 3., 0., 0, rng)
    assert end == 0 and not events and rng.rates == [.05, 2.]
    assert [r["period"] for r in segments] == [1,0]
    boundary = branch(model, 1., 0., 0, random.Random(1))
    assert all(r["period"] == 0 for r in boundary[1])
    passed("Exact period boundary enters younger model without a fabricated trait event")
    serial = [simulate(nodes, 0, model, i) for i in range(100)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        parallel = list(pool.map(lambda i: simulate(nodes, 0, model, i), range(100)))
    assert serial == parallel
    for h in serial:
        assert h["both_tip_states"] == (set(h["tips"].values()) == {"0", "1"})
        for b in h["branches"]:
            assert b["intervals"][0]["state"] == h["root_state"]
            assert b["intervals"][-1]["younger"] == nodes[b["child"]]["age"]
            assert all(x["younger"] == y["older"] for x,y in zip(b["intervals"], b["intervals"][1:]))
    passed("Serial/four-worker equality, inherited roots, fossil tip ages and branch continuity")
    mean = time_average_model(nodes, 0, model)
    assert math.isclose(mean["periods"][0]["Q"][0][1], (1.7*2+4*.05)/5.7)
    assert mean["root"] == [.5,.5]
    zero = dict(format=FORMAT, root=[1.,0.], periods=[dict(younger=0., older=3., Q=[[0.,0.],[0.,0.]])])
    accepted, generation = generate(dict(nodes=nodes, root=0), zero, output/"monomorphic", 2, 5, 37)
    assert accepted == [] and generation["rejected"] == 5 and generation["limit_reached"]
    assert len(list((output/"monomorphic").glob("attempt-*.json"))) == 5
    rejects(lambda: generate(dict(nodes=nodes, root=0), model, output/"monomorphic", 2, 5, 37), FileExistsError)
    token = CancellationToken()
    token.cancel()
    with cancellation_scope(token):
        rejects(lambda: simulate(nodes, 0, model, 1), AnalysisCancelled)
    token.close()
    passed("Known time-average, monomorphic rejection logs, attempt limit, cancellation and no overwrite")
    from run_weave_epoch_experiment import ROUTES
    observed = {r:dict(summary=dict(S=1.)) for r in ROUTES}
    records = [dict(routes={r:dict(summary=dict(S=0.)) for r in ROUTES}) for _ in range(19)]
    assert all(v["score"] == .05 and v["trigger_5pct"] for v in scores(observed, records, 19).values())
    records[0]["routes"].pop(ROUTES[3])
    assert scores(observed, records, 19)[ROUTES[3]]["status"] == "unavailable"
    assert scores(observed, records, 20)[ROUTES[0]]["status"] == "unavailable"
    ties = scores(observed, [dict(routes=observed)]*19, 19)
    assert all(v["score"] == 1. for v in ties.values())
    passed("Inclusive upper tail, B=19 threshold, ties and failed/incomplete-route exclusion")
    from infrastructure.weave.history_sources import stratified_opportunities
    from infrastructure.biogeo_rs.cli import stable_fingerprint
    fit = output/"fit"
    base = fit/"input-bundle/files/inputs"
    base.mkdir(parents=True)
    tables = []
    for i, scale in enumerate([1.,.01]):
        path = base/("matrix%d.tsv" % i)
        path.write_text("from\tA\tB\nA\t0\t%g\nB\t%g\t0\n" % (2*scale, 5*scale), encoding="utf-8")
        tables.append(dict(path=path.relative_to(fit/"input-bundle").as_posix(), kind="dependency",
                           parent_role="dispersal_strata", fingerprint=stable_fingerprint(path.read_bytes())))
    with (fit/"input-bundle/files.tsv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["path","kind","parent_role","fingerprint"], delimiter="\t")
        w.writeheader()
        w.writerows(tables)
    schedule = base/"strata.tsv"
    schedule.write_text("oldest_age\tmatrix\n1\tmatrix0.tsv\n3\tmatrix1.tsv\n", encoding="utf-8")
    roles = dict(dispersal_strata=dict(path=schedule.relative_to(fit).as_posix(), fingerprint=stable_fingerprint(schedule.read_bytes())))
    periods = [dict(q_index=str(i), oldest_age=str(a), has_state_constraint="false", allowed_state_count="3") for i,a in enumerate([1.,3.])]
    values = stratified_opportunities(fit, roles, periods, ["A","B"], [1,2,3])
    assert values == {0:{1:2.,2:5.,3:0.},1:{1:.02,2:.05,3:0.}}
    bad = deepcopy(periods)
    bad[0]["q_index"] = "1"
    rejects(lambda: stratified_opportunities(fit, roles, bad, ["A","B"], [1,2,3]))
    roles["dispersal_multipliers"] = {}
    rejects(lambda: stratified_opportunities(fit, roles, periods, ["A","B"], [1,2,3]), NotImplementedError)
    roles.pop("dispersal_multipliers")
    (base/"matrix1.tsv").write_text("changed", encoding="utf-8")
    rejects(lambda: stratified_opportunities(fit, roles, periods, ["A","B"], [1,2,3]))
    passed("Period-indexed opportunities, 100-fold difference, zero opportunity and fingerprints")
    checkdir = output/"receipt"
    checkdir.mkdir()
    save(checkdir/"input.json", {"x":1})
    save(checkdir/"audit.json", dict(format="test", status="complete", files=receipt(checkdir, {"audit.json"})))
    read_receipt(checkdir/"audit.json", "test")
    save(checkdir/"input.json", {"x":2})
    rejects(lambda: read_receipt(checkdir/"audit.json", "test"))
    passed("Saved experiment reopens offline and detects changed companion files")
    from unittest.mock import patch
    import subprocess
    import threading
    import run_weave_epoch_experiment as experiment
    interrupted = output/"interrupted-audit"
    def interrupt_audit(*args):
        interrupted.mkdir()
        save(interrupted/"audit.json", dict(format="rasp5-weave-epoch-audit-v1", status="running"))
        raise KeyboardInterrupt()
    with patch.object(experiment, "_audit", side_effect=interrupt_audit):
        rejects(lambda: experiment.audit(output, output, interrupted, 1, 19, 8, 2, 100, 29), KeyboardInterrupt)
    assert json.loads((interrupted/"audit.json").read_text())["status"] == "cancelled"
    rejects(lambda: read_receipt(interrupted/"audit.json", "rasp5-weave-epoch-audit-v1"))
    passed("Interrupted audit persists cancelled status and is not a readable success")
    import run_weave_forward_reconstruction as reconstruction
    from infrastructure.biogeo_rs.cli import BiogeoCLI
    from infrastructure.process_launch import no_console_creationflags
    child = []
    token = CancellationToken()
    def wait_for_child(*args):
        client = BiogeoCLI.current()
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                   creationflags=no_console_creationflags())
        child.append(process)
        client._process = process
        timer = threading.Timer(.2, token.cancel)
        timer.start()
        try:
            process.wait(timeout=8)
            assert process.returncode != 0
            raise InterruptedError("outer cancel")
        finally:
            timer.cancel()
            timer.join()
    try:
        with patch.object(reconstruction, "_reconstruct", side_effect=wait_for_child):
            rejects(lambda: reconstruction.reconstruct(output, output, 1, 8, 2, "ARD", token=token), InterruptedError)
        assert child and child[0].poll() is not None
    finally:
        for process in child:
            if process.poll() is None:
                process.kill()
                process.wait()
        token.close()
    passed("Outer experiment cancellation terminates an actual tracked native child")
    token = CancellationToken()
    inspection = output/"cancelled-inspection"
    child = []
    def inspect_child(*args):
        inspection.mkdir()
        save(inspection/"audit.json", dict(format="rasp5-weave-epoch-audit-v1", status="running"))
        return wait_for_child(*args)
    try:
        with patch.object(experiment, "_audit", side_effect=inspect_child):
            rejects(lambda: experiment.audit(output, output, inspection, 1, 19, 8, 2, 100, 29, token=token), InterruptedError)
        assert child and child[0].poll() is not None
        assert json.loads((inspection/"audit.json").read_text())["status"] == "cancelled"
    finally:
        for process in child:
            if process.poll() is None:
                process.kill()
                process.wait()
        token.close()
    passed("Audit deep/replay CLI scope cancels a real child and persists cancellation")
    failed = dict(arms={"known_epochs":dict(records=[dict(replicate=1, status="failed", routes={
        r:dict(summary=dict(S=0.)) for r in (ROUTES[0], ROUTES[2])})])})
    experiment.finish_arms(failed, observed, 1)
    assert failed["inner_fit_failures"] == 1 and failed["test_status"] == "incomplete"
    assert failed["arms"]["known_epochs"]["scores"][ROUTES[3]]["status"] == "unavailable"
    assert experiment.experiment_exit_code(dict(records=[dict(audit_status="complete",
        inner_fit_failures=failed["inner_fit_failures"], test_status=failed["test_status"])])) == 1
    assert experiment.experiment_exit_code(dict(records=[dict(reconstruction_status="ineligible_monomorphic")])) == 0
    passed("Accepted-fit failure remains unreplaced and propagates incomplete tests/nonzero batch exit")
    save(output/"report.json", dict(status="complete", checks=checks, details=details))


if __name__ == "__main__":
    main()
