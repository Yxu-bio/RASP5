"""Developer-only forward joint histories; never conditional BSM or inference."""
import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from copy import deepcopy
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FORMAT = "rasp5-weave-forward-design-v1"
KERNEL_FORMAT = "rasp5-weave-forward-native-kernels-v1"
HISTORY_FORMAT = "rasp5-weave-forward-history-v1"
PROTOCOL = "sha256-mt19937-branch-streams-v1"


def save(path, value):
    path = Path(path)
    pending = path.with_name(path.name+".pending")
    pending.write_text(json.dumps(value, indent=2, ensure_ascii=True,
                                 sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    pending.replace(str(path))


def sha(path, stop=None):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream_in:
        for block in iter(lambda: stream_in.read(1024 * 1024), b""):
            check_stop(stop)
            digest.update(block)
    return digest.hexdigest()


def number(value, name, low=0):
    if type(value) not in (int, float) or not math.isfinite(value) or value < low:
        raise ValueError("Invalid finite nonnegative " + name)
    return float(value)


def exact_keys(value, keys, name):
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        raise ValueError("Unknown or missing fields in " + name)


def validate_design(cfg):
    exact_keys(cfg, "format tree model areas max_range_size include_null_range d e j "
               "trait_multipliers root_trait root_range periods replicates seed threads "
               "max_events_per_history", "forward design")
    if cfg["format"] != FORMAT:
        raise ValueError("Unknown forward design format")
    if cfg["include_null_range"] is not False:
        raise ValueError("Forward v1 explicitly excludes null ranges. Extinct-lineage/survival conditioning is not implemented.")
    if cfg["model"] not in ("DEC", "DECJ", "DIVALIKE", "DIVALIKEJ", "BAYAREALIKE", "BAYAREALIKEJ"):
        raise ValueError("Unknown biogeographic preset")
    areas = cfg["areas"]
    if (not isinstance(areas, list) or not 2 <= len(areas) <= 6
            or any(not isinstance(a, str) for a in areas) or len(set(areas)) != len(areas)):
        raise ValueError("Expected 2..6 unique areas")
    if any(not isinstance(a, str) or not a.isalpha() or not a.isupper() or len(a) != 1
           or not "A" <= a <= "Z" for a in areas):
        raise ValueError("Forward v1 uses single ASCII uppercase area labels")
    for name, lo, hi in (("max_range_size", 1, len(areas)), ("replicates", 1, 100000),
                         ("seed", 0, 2**63-1), ("threads", 1, 64),
                         ("max_events_per_history", 1, 10000000)):
        if type(cfg[name]) is not int or not lo <= cfg[name] <= hi:
            raise ValueError("Invalid " + name)
    for name in ("d", "e", "j"):
        number(cfg[name], name)
    if (not cfg["model"].endswith("J") and cfg["j"] != 0) or cfg["j"] >= {
            "DEC": 3, "DECJ": 3, "DIVALIKE": 2, "DIVALIKEJ": 2,
            "BAYAREALIKE": 1, "BAYAREALIKEJ": 1}[cfg["model"]]:
        raise ValueError("Invalid j for the selected preset")
    for name in ("trait_multipliers", "root_trait"):
        if not isinstance(cfg[name], list) or len(cfg[name]) != 2:
            raise ValueError("Expected two values in " + name)
        for value in cfg[name]:
            number(value, name)
    if cfg["trait_multipliers"][0] != 1:
        raise ValueError("The reference trait multiplier m(0) must be 1")
    if not math.isclose(sum(cfg["root_trait"]), 1, abs_tol=1e-12):
        raise ValueError("Root trait probabilities must sum to one")
    if not isinstance(cfg["root_range"], list) or not cfg["root_range"]:
        raise ValueError("An explicit root range distribution is required")
    used = set()
    for row in cfg["root_range"]:
        exact_keys(row, "bits probability", "root range")
        bits = row["bits"]
        if (type(bits) is not int or not 1 <= bits < 2**len(areas) or bits in used
                or bin(bits).count("1") > cfg["max_range_size"]):
            raise ValueError("Illegal or duplicate root range")
        used.add(bits)
        number(row["probability"], "root range probability")
    if not math.isclose(sum(r["probability"] for r in cfg["root_range"]), 1, abs_tol=1e-12):
        raise ValueError("Root range probabilities must sum to one")
    if not isinstance(cfg["periods"], list) or not cfg["periods"]:
        raise ValueError("Explicit periods are required")
    boundary = 0.0
    for p in cfg["periods"]:
        exact_keys(p, "younger older q01 q10 dispersal", "period")
        for key in ("younger", "older", "q01", "q10"):
            number(p[key], key)
        if p["younger"] != boundary or p["older"] <= boundary:
            raise ValueError("Periods must be contiguous and ordered from present to past")
        boundary = p["older"]
        dm = p["dispersal"]
        if not isinstance(dm, list) or len(dm) != len(areas):
            raise ValueError("Dispersal matrix has wrong dimensions")
        for i, row in enumerate(dm):
            if not isinstance(row, list) or len(row) != len(areas):
                raise ValueError("Dispersal matrix has wrong dimensions")
            for v in row:
                number(v, "dispersal weight")
            if row[i] != 0:
                raise ValueError("Dispersal matrix diagonal must be zero")
    if not isinstance(cfg["tree"], str) or not cfg["tree"]:
        raise ValueError("A tree path is required")
    return cfg


def load_design(path):
    path = Path(path).resolve()
    cfg = validate_design(json.loads(path.read_text(encoding="utf-8-sig")))
    cfg["tree"] = str((path.parent / cfg["tree"]).resolve())
    if not Path(cfg["tree"]).is_file():
        raise ValueError("Tree does not exist")
    return cfg


def prepare(cfg, native):
    validate_design(cfg)
    if native.get("format") != KERNEL_FORMAT or native.get("conditional_on_tips") is not False:
        raise ValueError("Not an unconditional native kernel export")
    nodes = {r["id"]: r for r in native["nodes"]}
    root = native["root"]
    if len(nodes) != len(native["nodes"]) or root not in nodes:
        raise ValueError("Invalid native nodes")
    parent, clades, order = {}, {}, []
    visiting = set()
    def visit(i):
        if i not in nodes or i in visiting or i in order:
            raise ValueError("Invalid tree graph")
        visiting.add(i)
        row = nodes[i]
        number(row["age"], "node age")
        children = row["children"]
        if len(children) not in (0, 2) or bool(row["tip"]) != (len(children) == 0):
            raise ValueError("Expected rooted bifurcating tree with labelled tips")
        order.append(i)
        for child in children:
            if child in parent or child not in nodes or row["age"] <= nodes[child]["age"]:
                raise ValueError("Invalid edge length or parent")
            parent[child] = i
            visit(child)
        clades[i] = tuple(sorted(t for c in children for t in clades[c])) if children else (row["tip"],)
        visiting.remove(i)
    visit(root)
    if len(order) != len(nodes) or len(set(clades[root])) != len(clades[root]):
        raise ValueError("Disconnected tree or repeated tips")
    if cfg["periods"][-1]["older"] < nodes[root]["age"]:
        raise ValueError("Periods do not cover the root age")
    expected = {b for b in range(1, 2**len(cfg["areas"]))
                if bin(b).count("1") <= cfg["max_range_size"]}
    periods = []
    if len(native["periods"]) != len(cfg["periods"]):
        raise ValueError("Kernel periods disagree with design")
    for spec, p in zip(cfg["periods"], native["periods"]):
        bits = p["bits"]
        if len(bits) != len(set(bits)) or set(bits) != expected:
            raise ValueError("Native range dictionary disagrees with design")
        if any(p[k] != spec[k] for k in ("older", "younger")):
            raise ValueError("Native period boundaries disagree")
        size, expansions, losses, omega = len(bits), {}, {}, {}
        for key in ("q_d", "q_e"):
            mat = p[key]
            if len(mat) != size or any(len(r) != size for r in mat):
                raise ValueError("Invalid native Q dimensions")
            for i, row in enumerate(mat):
                if any(not math.isfinite(v) or (v < 0 if i != j else v > 0) for j, v in enumerate(row)):
                    raise ValueError("Invalid native Q rate")
                if abs(sum(row)) > 1e-6 * max(1, sum(abs(v) for v in row)):
                    raise ValueError("Native Q row does not conserve probability")
        for i, source in enumerate(bits):
            expansions[source], losses[source] = [], []
            for j, dest in enumerate(bits):
                if i == j:
                    continue
                d, e = p["q_d"][i][j], p["q_e"][i][j]
                is_add = source & dest == source and bin(dest ^ source).count("1") == 1
                is_loss = source & dest == dest and bin(dest ^ source).count("1") == 1
                if d and not is_add or e and not is_loss:
                    raise ValueError("Native kernel contains unsupported transitions")
                # Independent audit against the stated source-to-target opportunity.
                expected_d = sum(spec["dispersal"][a][b] for a in range(len(cfg["areas"]))
                    for b in range(len(cfg["areas"])) if source & (1 << a) and (dest ^ source) == 1 << b) if is_add else 0
                if not math.isclose(d, expected_d, rel_tol=1e-6, abs_tol=1e-12) or e != int(is_loss):
                    raise ValueError("Native kernel contradicts explicit d/e semantics")
                if d:
                    expansions[source].append((dest, d))
                if e:
                    losses[source].append((dest, e))
            omega[source] = math.fsum(v for _, v in expansions[source])
        coo = p["coo"]
        if len(coo) != 4 or len(set(len(c) for c in coo)) != 1:
            raise ValueError("Unknown native COO shape")
        splits = {b: [] for b in bits}
        for k, (a, l, r, w) in enumerate(zip(*coo)):
            if any(type(v) is not int or not 0 <= v < size for v in (a, l, r)):
                raise ValueError("Native COO index is outside its dictionary")
            number(w, "cladogenetic weight")
            if w:
                splits[bits[a]].append((bits[l], bits[r], w, k))
        if len(p["coo_rowsums"]) != size:
            raise ValueError("Unknown native COO normalization")
        for i, b in enumerate(bits):
            total = math.fsum(row[2] for row in splits[b])
            if total <= 0 or not math.isclose(total, p["coo_rowsums"][i], rel_tol=1e-6):
                raise ValueError("Missing or inconsistent native node inheritance")
            splits[b] = [(l, r, w / total, k) for l, r, w, k in splits[b]]
        periods.append(dict(expansions=expansions, losses=losses, omega=omega, splits=splits))
    return dict(nodes=nodes, root=root, parent=parent, clades=clades, order=order, periods=periods)


def stream(seed, replicate, kind, node=0):
    text = "%s:%d:%d:%s:%d" % (PROTOCOL, seed, replicate, kind, node)
    return random.Random(int(hashlib.sha256(text.encode("ascii")).hexdigest(), 16))


def choose(rng, choices, weights):
    total = math.fsum(weights)
    if not math.isfinite(total) or total <= 0:
        raise ValueError("Cannot sample from empty or nonfinite weights")
    value = rng.random() * total
    for item, weight in zip(choices, weights):
        if weight > 0 and value < weight:
            return item
        value -= weight
    return next(item for item, weight in reversed(list(zip(choices, weights))) if weight > 0)


def period_at(cfg, age):
    # Exact boundaries belong to the younger period, including node inheritance.
    for i, p in enumerate(cfg["periods"]):
        if p["younger"] < age <= p["older"] or age == p["younger"] == 0:
            return i
    raise ValueError("Age outside configured periods")


def check_stop(stop):
    if stop and Path(stop).exists():
        raise InterruptedError("Forward run cancelled")


def branch(cfg, prepared, x, y, older, younger, rng, remaining, stop=None):
    intervals, events, cursor = [], [], older
    while cursor > younger:
        check_stop(stop)
        pi = period_at(cfg, cursor)
        p, rates = cfg["periods"][pi], prepared["periods"][pi]
        boundary = max(younger, p["younger"])
        choices = [("trait_change", 1-x)]
        weights = [p["q01"] if x == 0 else p["q10"]]
        for target, weight in rates["expansions"][y]:
            choices.append(("range_expansion", target))
            weights.append(cfg["d"] * cfg["trait_multipliers"][x] * weight)
        for target, weight in rates["losses"][y]:
            choices.append(("local_extirpation", target))
            weights.append(cfg["e"] * weight)
        total = math.fsum(weights)
        if not math.isfinite(total):
            raise ValueError("Nonfinite total event intensity")
        waiting = rng.expovariate(total) if total > 0 else float("inf")
        age = max(boundary, cursor - waiting)
        if age >= cursor:
            raise ValueError("Event times are below representable branch-time precision")
        intervals.append(dict(older=cursor, younger=age, trait=x, range_bits=y, period=pi))
        if age > boundary:
            if len(events) >= remaining:
                raise ValueError("max_events_per_history exceeded; incomplete history is not a result")
            kind, target = choose(rng, choices, weights)
            events.append(dict(age=age, period=pi, kind=kind, trait_before=x,
                               trait_after=target if kind == "trait_change" else x,
                               before=y, after=y if kind == "trait_change" else target))
            if kind == "trait_change":
                x = target
            else:
                y = target
        cursor = age
    return x, y, intervals, events


def simulate(cfg, prepared, replicate, stop=None):
    check_stop(stop)
    root, nodes = prepared["root"], prepared["nodes"]
    rng = stream(cfg["seed"], replicate, "root")
    x = choose(rng, [0, 1], cfg["root_trait"])
    y = choose(rng, [r["bits"] for r in cfg["root_range"]], [r["probability"] for r in cfg["root_range"]])
    arrivals, starts = {root: (x, y)}, {}
    branches, splits, tips, count = [], [], [], 0
    for node in prepared["order"]:
        check_stop(stop)
        if node != root:
            parent = prepared["parent"][node]
            x, y, intervals, events = branch(cfg, prepared, *starts[node], nodes[parent]["age"],
                nodes[node]["age"], stream(cfg["seed"], replicate, "branch", node),
                cfg["max_events_per_history"] - count, stop)
            count += len(events)
            arrivals[node] = (x, y)
            branches.append(dict(parent=parent, child=node, clade=list(prepared["clades"][node]),
                                 intervals=intervals, events=events))
        x, y = arrivals[node]
        children = nodes[node]["children"]
        if children:
            pi = period_at(cfg, nodes[node]["age"])
            options = prepared["periods"][pi]["splits"][y]
            left, right, probability, index = choose(stream(cfg["seed"], replicate, "split", node),
                options, [r[2] for r in options])
            starts[children[0]], starts[children[1]] = (x, left), (x, right)
            splits.append(dict(node=node, age=nodes[node]["age"], period=pi, parent_range=y,
                child_nodes=children, child_ranges=[left, right], inherited_trait=x,
                native_coo_entry=index, conditional_probability=probability))
        else:
            tips.append(dict(taxon=nodes[node]["tip"], trait=x, range_bits=y))
    return dict(format=HISTORY_FORMAT, replicate=replicate, seed=cfg["seed"], rng_protocol=PROTOCOL,
        root_trait=arrivals[root][0], root_range=arrivals[root][1], branches=branches, splits=splits,
        tips=sorted(tips, key=lambda r: r["taxon"]), event_count=count,
        eligibility=dict(both_tip_traits=len({t["trait"] for t in tips}) == 2,
                         nonempty_tip_ranges=all(t["range_bits"] > 0 for t in tips)),
        conditioning="none; every forward replicate retained")


def truth_inputs(history):
    trait, geo, events = {}, {}, []
    for b in history["branches"]:
        edge = tuple(b["clade"])
        trait[edge] = [dict(older=r["older"], younger=r["younger"], state=r["trait"])
                       for r in b["intervals"]]
        geo[edge] = [dict(older=r["older"], younger=r["younger"], state=r["range_bits"], period=r["period"])
                     for r in b["intervals"]]
        events.extend(dict(edge=edge, age=e["age"], kind=e["kind"], before=e["before"], after=e["after"])
                      for e in b["events"] if e["kind"] != "trait_change")
    return trait, dict(intervals=geo, events=events)


def score(history, prepared):
    from application.services.weave_statistics import compare_histories
    x, y = truth_inputs(history)
    return compare_histories(x, y, 1, {i: p["omega"] for i, p in enumerate(prepared["periods"])})


def opportunity_diagnostic(history, prepared):
    durations = {}
    for branch_row in history["branches"]:
        for row in branch_row["intervals"]:
            omega = prepared["periods"][row["period"]]["omega"][row["range_bits"]]
            durations[omega] = durations.get(omega, 0.) + row["older"] - row["younger"]
    total = math.fsum(durations.values())
    positive = [v for v, duration in durations.items() if v > 0 and duration > 0]
    return dict(lineage_time=total, zero_fraction=durations.get(0., 0.)/total,
        realized_positive_ratio=max(positive)/min(positive) if positive else None,
        time_by_omega=[dict(omega=k, time=v, fraction=v/total) for k,v in sorted(durations.items())])


def worker(cfg, prepared, replicate, stop):
    history = simulate(cfg, prepared, replicate, stop)
    return history, score(history, prepared)


def write_sample(output, cfg, history, statistic):
    directory = output / ("sample-%06d" % history["replicate"])
    directory.mkdir()
    save(directory / "truth.json", history)
    save(directory / "truth-statistics.json", statistic)
    with (directory / "traits.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["taxon", "value"])
        writer.writerows((r["taxon"], r["trait"]) for r in history["tips"])
    with (directory / "ranges.tsv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(["tip"] + cfg["areas"])
        writer.writerows([r["taxon"]] + [int(bool(r["range_bits"] & 1 << i)) for i in range(len(cfg["areas"]))]
                         for r in history["tips"])


def run(cfg, output, rscript=None, library=None):
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from infrastructure.task_cancellation import cancellable_run
    from infrastructure.process_launch import no_console_creationflags
    validate_design(cfg)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    # Portable input copy; no edit or relocation of the user's source tree.
    original_tree = Path(cfg["tree"]).resolve()
    (output / "tree.nwk").write_bytes(original_tree.read_bytes())
    cfg = deepcopy(cfg)
    cfg["tree"] = str(output / "tree.nwk")
    save(output / "design.json", cfg)
    status = dict(format="rasp5-weave-forward-run-v1", status="running", inference="not_calibrated",
                  completed=0, requested=cfg["replicates"], conditioning="none",
                  meaning="Forward generation on a fixed tree; no likelihood fitting or BSM conditioning.")
    save(output / "run.json", status)
    stop = output / "CANCEL"
    rscript = Path(rscript or ROOT / "engines/R/bin/Rscript.exe")
    library = Path(library or ROOT / "engines/R/site-library")
    export = ROOT / "tools/weave_forward_kernels.R"
    wrapper = ROOT / "engines/biogeobears/bgb_runner.R"
    try:
        command = [str(rscript), "--vanilla", str(export), str(output / "design.json"), str(output),
                   str(library), str(wrapper)]
        save(output / "native-command.json", command)
        with (output / "native.stdout.log").open("w", encoding="utf-8") as stdout, \
                (output / "native.stderr.log").open("w", encoding="utf-8") as stderr:
            process = cancellable_run(command, stdout=stdout, stderr=stderr,
                env=build_r_subprocess_environment(library),
                creationflags=no_console_creationflags())
        if process.returncode:
            raise RuntimeError("Native kernel export failed; see native.stderr.log")
        native = json.loads((output / "native-kernels.json").read_text(encoding="utf-8"))
        prepared = prepare(cfg, native)
        save(output / "provenance.json", dict(source_tree=str(original_tree), source_tree_sha256=sha(original_tree),
            design_sha256=sha(output / "design.json"), native_kernel_sha256=sha(output / "native-kernels.json"),
            simulator_sha256=sha(__file__), exporter_sha256=sha(export), wrapper_sha256=sha(wrapper),
            rscript_sha256=sha(rscript), python=sys.version, rng_protocol=PROTOCOL,
            nodes=prepared["nodes"], native_versions={k: native[k] for k in
                ("r_version", "biogeobears_version", "cladorcpp_version")}))
        records = []
        workers = min(cfg["threads"], cfg["replicates"])
        with ProcessPoolExecutor(max_workers=workers) as pool:
            indices = iter(range(1, cfg["replicates"]+1))
            futures = set()
            def refill():
                while len(futures) < 2 * workers:
                    i = next(indices, None)
                    if i is None:
                        return
                    futures.add(pool.submit(worker, cfg, prepared, i, str(stop)))
            refill()
            try:
                while futures:
                    check_stop(str(stop))
                    finished, pending = wait(futures, timeout=.2, return_when=FIRST_COMPLETED)
                    futures = pending
                    for future in finished:
                        check_stop(str(stop))
                        history, statistic = future.result()
                        write_sample(output, cfg, history, statistic)
                        records.append(dict(replicate=history["replicate"], eligibility=history["eligibility"],
                            statistics=statistic, opportunity=opportunity_diagnostic(history, prepared)))
                        status["completed"] = len(records)
                        save(output / "run.json", status)
                    refill()
            except BaseException:
                stop.touch()
                for f in futures:
                    f.cancel()
                raise
        check_stop(str(stop))
        records.sort(key=lambda r: r["replicate"])
        from application.services.weave_statistics import summarize, ratio
        total = {k: math.fsum(r["statistics"][k] for r in records) for k in ("N0", "N1", "T0", "T1", "E0", "E1")}
        rr, rr_status = ratio(total["N0"], total["N1"], total["E0"], total["E1"])
        save(output / "summary.json", dict(inference="descriptive_truth_only", replicates=records,
            summary=summarize([r["statistics"] for r in records]), pooled=total,
            pooled_RR_adjusted=rr, pooled_RR_adjusted_status=rr_status,
            eligible_both_tip_traits=sum(r["eligibility"]["both_tip_traits"] for r in records),
            note="Pooled RR is an aggregate diagnostic, not the mean per-history RR or a calibrated test."))
        check_stop(str(stop))
        receipt = {}
        for p in output.rglob("*"):
            check_stop(str(stop))
            if p.is_file() and p.name != "run.json":
                receipt[str(p.relative_to(output)).replace("\\", "/")] = sha(p, str(stop))
        check_stop(str(stop))
        status.update(status="complete", files=receipt)
        save(output / "run.json", status)
    except BaseException as exc:
        status.pop("files", None)
        status.update(status="cancelled" if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else "failed",
                      error=str(exc))
        save(output / "run.json", status)
        raise
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", required=True)
    parser.add_argument("--output", required=True, help="New non-overwriting developer evidence directory")
    args = parser.parse_args()
    print(run(load_design(args.design), args.output), flush=True)


if __name__ == "__main__":
    main()
