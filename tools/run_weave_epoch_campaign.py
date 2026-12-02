"""Bounded, resumable developer batches using the existing epoch experiment."""
import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, wait
from copy import deepcopy
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from infrastructure.process_launch import no_console_creationflags
from infrastructure.task_cancellation import (CancellationToken, cancellation_scope,
    check_cancelled, cancellable_run, CancellableThreadPoolExecutor)
from run_weave_epoch_experiment import ARMS, ROUTES, FORMAT as EXPERIMENT, digest, read_receipt
from check_weave_epoch_experiment import verify
from weave_forward import load_design, validate_design

FORMAT = "rasp5-weave-epoch-campaign-v1"
SCENARIOS = ("n8-m1", "n8-m3", "n32-m1", "n32-m3")


def save(path, value):
    path = Path(path)
    temporary = path.with_name(path.name+".pending")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+"\n", encoding="utf-8")
    temporary.replace(str(path))


def balanced_tree(n):
    if n not in (8, 32):
        raise ValueError("This prospective campaign uses only 8- and 32-tip trees")
    length = format(3./int(math.log(n, 2)), ".17g")
    def clade(first, size):
        text = "t%d" % first if size == 1 else "(%s,%s)" % (
            clade(first, size//2), clade(first+size//2, size//2))
        return text+":"+length
    return "(%s,%s);\n" % (clade(1, n//2), clade(n//2+1, n//2))


def make_plan(outer, chunk, profile="epoch"):
    if type(outer) is not int or type(chunk) is not int or not 1 <= chunk <= outer <= 1000:
        raise ValueError("Expected 1 <= chunk <= outer <= 1000")
    if profile == "simple-null":
        from weave_simple_null_profile import plan
        return plan(outer, chunk)
    if profile != "epoch":
        raise ValueError("Unknown campaign profile")
    plan = []
    for start in range(1, outer+1, chunk):
        for scenario in SCENARIOS:
            number = len(plan)
            plan.append(dict(id="%s-b%03d" % (scenario, (start-1)//chunk+1),
                scenario=scenario, first=start, count=min(chunk, outer-start+1),
                forward_seed=202610240300+number, audit_seed_base=500000000+1000*number))
    return plan


def stage_plan(plan, outer, through):
    limit = outer if through is None else through
    if type(limit) is not int or not 1 <= limit <= outer:
        raise ValueError("Checkpoint must be within the prespecified outer plan")
    if limit not in {r["first"]+r["count"]-1 for r in plan}:
        raise ValueError("Checkpoint must end at a complete chunk boundary")
    return [r for r in plan if r["first"]+r["count"]-1 <= limit], limit


def source_files():
    from infrastructure.biogeo_rs.cli import BiogeoCLI
    paths = [ROOT/"tools"/name for name in (
        "run_weave_epoch_campaign.py", "run_weave_epoch_experiment.py",
        "check_weave_epoch_experiment.py", "run_weave_forward_reconstruction.py",
        "weave_forward.py", "weave_forward_kernels.R", "weave_baseline_protocol.py",
        "weave_simple_null_profile.py")]
    for folder in ("app", "application/services", "domain/models", "infrastructure"):
        for suffix in ("*.py", "*.R"):
            paths.extend((ROOT/folder).rglob(suffix))
    paths.extend((ROOT/"engines/biogeobears").rglob("*.R"))
    native = BiogeoCLI.current().executable
    paths.append(native)
    paths.extend(native.parent.rglob("*.tsv"))
    paths.extend(p for p in (ROOT/"engines/R/etc").rglob("*") if p.is_file())
    for suffix in ("*.exe", "*.dll"):
        paths.extend((ROOT/"engines/R/bin").rglob(suffix))
    for library in (ROOT/"engines/R/library", ROOT/"engines/R/site-library"):
        for package in library.iterdir():
            if not package.is_dir():
                continue
            for name in ("DESCRIPTION", "NAMESPACE"):
                if (package/name).is_file():
                    paths.append(package/name)
            for folder in ("R", "libs", "data", "Meta"):
                paths.extend(p for p in (package/folder).rglob("*") if p.is_file())
    paths.append(Path(sys.executable))
    paths.extend(Path(sys.executable).parent.glob("python*.dll"))
    return {p.resolve().as_posix(): digest(p) for p in sorted(set(paths))}


@contextmanager
def campaign_lock(root):
    """The OS releases the lock after a crash; a second coordinator cannot replay live work."""
    import msvcrt
    root.parent.mkdir(parents=True, exist_ok=True)
    with root.with_name(root.name+".lock").open("a+b") as stream:
        if not stream.tell():
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise ValueError("Another coordinator is already using this campaign")
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def initialize(root, options, resume):
    manifest = root/"campaign.json"
    profile = options.get("profile", "epoch")
    if resume:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if data.get("format") != FORMAT or data.get("options") != options:
            raise ValueError("Resume requires the same campaign format and prospective options")
        if data["plan"] != make_plan(options["outer"], options["chunk"], profile):
            raise ValueError("Changed prospective sample plan")
        if profile == "simple-null":
            from weave_simple_null_profile import declaration
            if data.get("declaration") != declaration():
                raise ValueError("Changed prospective inference declaration")
        if data["implementation"] != source_files():
            raise ValueError("Implementation changed; do not mix versions in a resumed campaign")
        for relative, expected in data["inputs"].items():
            path = (root/relative).resolve()
            if root not in path.parents or digest(path) != expected:
                raise ValueError("Changed campaign input: "+relative)
        return data
    root.mkdir(parents=True, exist_ok=False)
    if shutil.disk_usage(str(root)).free < 2*1024**3:
        raise ValueError("Reserve at least 2 GiB for campaign evidence")
    inputs = root/"inputs"
    inputs.mkdir()
    for n in (8, 32):
        (inputs/("n%d.nwk" % n)).write_text(balanced_tree(n), encoding="ascii")
    fixture = "constant-equal-null.json" if profile == "simple-null" else "common-environment-equal-null.json"
    base = load_design(ROOT/"tools/weave_forward_designs"/fixture)
    plan = make_plan(options["outer"], options["chunk"], profile)
    for row in plan:
        n, multiplier = (8, 1) if profile == "simple-null" else [int(v[1:]) for v in row["scenario"].split("-")]
        cfg = deepcopy(base)
        cfg.update(tree="n%d.nwk" % n, replicates=row["count"], seed=row["forward_seed"],
                   threads=options["threads"], trait_multipliers=[1., float(multiplier)])
        validate_design(cfg)
        save(inputs/(row["id"]+".json"), cfg)
    data = dict(format=FORMAT, status="prepared", options=options, plan=plan, chunks={},
        implementation=source_files(), inputs={p.relative_to(root).as_posix(): digest(p) for p in inputs.iterdir()},
        inference="Prospective conditional-null experiment; not general calibration or established power",
        replacement="No replacement of monomorphic or failed fits. Only interrupted chunks may be replayed with identical seeds.")
    if profile == "simple-null":
        from weave_simple_null_profile import declaration
        data["declaration"] = declaration()
    save(manifest, data)
    return data


def validate_chunk(root, row, options, design):
    result = read_receipt(root/"experiment.json", EXPERIMENT)
    if (result["requested"], result["B"], result["K"], result.get("audit_seed_base")) != (
            row["count"], options["inner"], options["histories"], row["audit_seed_base"]):
        raise ValueError("Chunk settings differ from the prospective plan")
    cfg = json.loads((root/"forward/design.json").read_text(encoding="utf-8"))
    expected = load_design(design)
    if digest(root/"forward/tree.nwk") != digest(expected["tree"]):
        raise ValueError("Chunk tree differs from the frozen input")
    cfg.pop("tree")
    expected.pop("tree")
    if cfg != expected or cfg["seed"] != row["forward_seed"]:
        raise ValueError("Chunk forward design does not match the frozen input")
    checked = verify(root)
    from infrastructure.biogeo_rs.cli import read_key_values
    convergence = Counter(dict(converged=0, not_converged=0, unavailable=0, not_attempted=0))
    for record in result["records"]:
        if record["reconstruction_status"] == "ineligible_monomorphic":
            convergence["not_attempted"] += 1
            continue
        local = (root/record["reconstruction_report"]).resolve()
        if root.resolve() not in local.parents:
            raise ValueError("Unsafe reconstruction report path")
        report = json.loads(local.read_text(encoding="utf-8"))
        flag = report.get("geographic_fit", {}).get("optimization_converged")
        native_paths = list(local.parent.glob("reconstruction project/runs/*/biogeo-rs-single/result/metadata.tsv"))
        if len(native_paths) > 1:
            raise ValueError("Multiple geographic fits in one reconstruction")
        if native_paths:
            metadata = read_key_values(native_paths[0].read_text(encoding="utf-8-sig"), "biogeo-analysis-result-v3")
            if options.get("profile") == "simple-null" and row["scenario"] == "known":
                from weave_baseline_protocol import contract
                expected_rates = contract(load_design(design), "known", "upper")["geographic_rates"]
                if (metadata.get("mode") != "evaluate" or metadata.get("optimization_performed") != "false"
                        or flag is not None or report.get("fixed_geographic_rates") != expected_rates):
                    raise ValueError("Known geographic parameters were not evaluated as specified")
                convergence["fixed_evaluation"] += 1
                continue
            raw = metadata.get("optimization_converged")
            if raw not in ("true", "false"):
                raise ValueError("Unknown native geographic convergence value")
            actual = raw == "true"
            if flag is not None and flag is not actual:
                raise ValueError("Native and reconstruction convergence disagree")
            flag = actual
        convergence["converged" if flag is True else "not_converged" if flag is False else "unavailable"] += 1
    checked["geographic_convergence"] = convergence
    if options.get("profile") == "simple-null":
        from weave_simple_null_profile import verify_chunk
        checked["directional_samples"] = verify_chunk(root, result, row["scenario"], options)
    return result, checked


def command(root, row, options, destination):
    cmd = [sys.executable, "-B", str(ROOT/"tools/run_weave_epoch_experiment.py"),
        "--design", str(root/"inputs"/(row["id"]+".json")), "--output", str(destination),
        "--outer", str(row["count"]), "--inner", str(options["inner"]),
        "--histories", str(options["histories"]), "--threads", str(options["threads"]),
        "--max-attempts", str(options["max_attempts"]), "--audit-seed-base", str(row["audit_seed_base"])]
    if options.get("profile") == "simple-null":
        mode = row["scenario"]
        cmd += ["--simple-baseline", "--parameter-mode", mode, "--arms",
                "known_epochs" if mode == "known" else "fitted_homogeneous", "--tail", "upper"]
    return cmd


def checked_record(root, destination, row, options, reused):
    result, checked = validate_chunk(destination, row, options, root/"inputs"/(row["id"]+".json"))
    return dict(path=destination.relative_to(root).as_posix(), verification=checked,
                receipt_sha256=digest(destination/"experiment.json"),
                status="verified", reused=reused, records=result["records"])


def run_chunk(root, row, options, binding=None):
    directory = root/"chunks"/row["id"]
    directory.mkdir(parents=True, exist_ok=True)
    if binding is not None:
        destination = (root/binding["path"]).resolve()
        if (destination.parent != directory.resolve() or
                not destination.name.startswith("attempt-") or
                digest(destination/"experiment.json") != binding.get("receipt_sha256")):
            raise ValueError("Previously verified chunk binding changed; no replacement allowed")
        for extra in directory.glob("attempt-*/experiment.json"):
            if extra.parent.resolve() == destination:
                continue
            try:
                status = json.loads(extra.read_text(encoding="utf-8")).get("status")
            except json.JSONDecodeError:
                continue
            if status == "complete":
                raise ValueError("Multiple completed attempts for a previously verified chunk")
        return checked_record(root, destination, row, options, True)
    for state_path in directory.glob("attempt-*-state.json"):
        attempt = directory/state_path.name[:-len("-state.json")]
        if not attempt.exists():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if state.get("status") not in ("running", "cancelled"):
                raise ValueError("Exited attempt without a result directory; no automatic retry: "+str(attempt))
    attempts = sorted(p for p in directory.glob("attempt-*") if p.is_dir())
    statuses = {}
    for attempt in attempts:
        state_path = directory/(attempt.name+"-state.json")
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        try:
            status = json.loads((attempt/"experiment.json").read_text(encoding="utf-8")).get("status")
        except (FileNotFoundError, json.JSONDecodeError):
            if state.get("status") not in ("running", "cancelled"):
                raise ValueError("Missing/corrupt receipt without an interrupted attempt: "+str(attempt))
            status = "interrupted"
        if status not in ("complete", "failed", "running", "cancelled", "interrupted"):
            raise ValueError("Unknown chunk status")
        statuses[attempt] = status
    complete = [p for p in attempts if statuses[p] == "complete"]
    if len(complete) > 1:
        raise ValueError("Multiple completed attempts for one chunk; no automatic result selection")
    for path in attempts:
        status = statuses[path]
        if status == "complete":
            return checked_record(root, path, row, options, True)
        if status == "failed":
            raise ValueError("Failed chunk retained without automatic retry: "+str(path))
    # Interrupted attempts remain immutable and never contribute to denominators.
    # Launch can be interrupted before the child creates its result directory.
    prior = [re.match(r"attempt-(\d+)(?:[-.]|$)", p.name) for p in directory.glob("attempt-*")]
    number = max([int(match.group(1)) for match in prior if match] or [0])+1
    destination = directory/("attempt-%03d" % number)
    cmd = command(root, row, options, destination)
    save(directory/(destination.name+"-command.json"), cmd)
    state_path = directory/(destination.name+"-state.json")
    save(state_path, dict(status="running", started_unix=time.time()))
    try:
        with (directory/(destination.name+".log")).open("wb") as stream:
            process = cancellable_run(cmd, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=stream,
                stderr=subprocess.STDOUT, creationflags=no_console_creationflags())
        check_cancelled()
    except (KeyboardInterrupt, InterruptedError):
        save(state_path, dict(status="cancelled", stopped_unix=time.time()))
        raise
    save(state_path, dict(status="exited", exit_code=process.returncode, finished_unix=time.time()))
    path = destination/"experiment.json"
    if process.returncode not in (0, 1) or not path.is_file():
        raise RuntimeError("Chunk process did not complete: %s (exit %s)" % (row["id"], process.returncode))
    result = checked_record(root, destination, row, options, False)
    save(directory/(destination.name+"-verification.json"), result["verification"])
    return result


def summarize(data):
    if data["options"].get("profile") == "simple-null":
        from weave_simple_null_profile import summarize as summarize_null
        return summarize_null(data)
    from application.services.weave_calibration_service import binomial_cp95
    summaries = {}
    for scenario in SCENARIOS:
        rows, seen = [], set()
        counts = Counter()
        for block in data["plan"]:
            if block["scenario"] != scenario or block["id"] not in data["chunks"]:
                continue
            item = data["chunks"][block["id"]]
            if item["status"] != "verified":
                continue
            checked = item["verification"]
            counts.update({k: checked["totals"][k] for k in (
                "outer", "monomorphic", "failed", "completed", "attempted", "accepted", "rejected", "native_refits")})
            counts.update({"geographic_"+k: v for k, v in checked.get("geographic_convergence", {}).items()})
            for record in item["records"]:
                counts["inner_fit_failures"] += record.get("inner_fit_failures", 0)
                counts["incomplete_tests"] += int(record.get("test_status") == "incomplete")
                index = block["first"]+record["replicate"]-1
                if index in seen or not block["first"] <= index < block["first"]+block["count"]:
                    raise ValueError("Duplicate/out-of-plan outer ID")
                seen.add(index)
                rows.append(dict(outer_id=index, record=record))
        out = dict(counts=counts, requested=data["options"]["outer"], scores={}, paired={},
            missing_outer_ids=sorted(set(range(1, data["options"]["outer"]+1))-seen))
        for arm in ARMS:
            out["scores"][arm] = {}
            for route in ROUTES:
                valid = [r["record"]["scores"][arm][route] for r in rows
                         if r["record"].get("audit_status") == "complete" and
                         r["record"]["scores"][arm][route]["status"] == "complete"]
                n, k = len(valid), sum(r["trigger_5pct"] for r in valid)
                out["scores"][arm][route] = dict(analyzable=n, triggered=k,
                    proportion=k/float(n) if n else None, cp95=binomial_cp95(k, n) if n else None)
        for other in ARMS[1:]:
            out["paired"][other] = {}
            for route in ROUTES:
                cells = Counter(dict(both=0, matched_only=0, other_only=0, neither=0))
                for row in rows:
                    scores = row["record"].get("scores", {})
                    a = scores.get(ARMS[0], {}).get(route, {})
                    b = scores.get(other, {}).get(route, {})
                    if a.get("status") != "complete" or b.get("status") != "complete":
                        continue
                    x, y = a["trigger_5pct"], b["trigger_5pct"]
                    cells["both" if x and y else "matched_only" if x else "other_only" if y else "neither"] += 1
                out["paired"][other][route] = cells
        summaries[scenario] = out
    return summaries


def run(root, options, resume, through=None):
    selected, limit = stage_plan(make_plan(options["outer"], options["chunk"], options.get("profile", "epoch")),
                                 options["outer"], through)
    data = initialize(root, options, resume)
    if resume and limit < data.get("through", 0):
        raise ValueError("A resumed checkpoint cannot discard later verified outer IDs")
    if (root/"CANCEL").exists():
        raise ValueError("CANCEL is present; acknowledge/remove it before explicitly resuming")
    token, stop = CancellationToken(), threading.Event()
    def monitor():
        while not stop.wait(1):
            if (root/"CANCEL").exists() or shutil.disk_usage(str(root)).free < 512*1024**2:
                token.cancel()
                return
    watcher = threading.Thread(target=monitor, daemon=True)
    watcher.start()
    previous = signal.signal(signal.SIGINT, lambda *unused: token.cancel())
    data.pop("error", None)
    data.pop("stopped_unix", None)
    bindings = deepcopy(data["chunks"])
    data.update(status="running", started_unix=time.time(), verified_this_run=[], through=limit)
    temporary = root/"runtime-temp"
    temporary.mkdir(exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["TMPDIR"] = str(temporary)
    data["summary"] = {}
    save(root/"campaign.json", data)
    try:
        with cancellation_scope(token), CancellableThreadPoolExecutor(max_workers=options["jobs"]) as pool:
            pending, iterator = {}, iter(selected)
            try:
                while True:
                    check_cancelled()
                    while len(pending) < options["jobs"]:
                        row = next(iterator, None)
                        if row is None:
                            break
                        if source_files() != data["implementation"]:
                            raise ValueError("Implementation or engine changed during campaign")
                        pending[pool.submit(run_chunk, root, row, options, bindings.get(row["id"]))] = row
                    if not pending:
                        break
                    done, _ = wait(pending, timeout=1, return_when=FIRST_COMPLETED)
                    for future in done:
                        row = pending.pop(future)
                        data["chunks"][row["id"]] = future.result()
                        data["verified_this_run"].append(row["id"])
                        current = dict(data, chunks={key:data["chunks"][key] for key in data["verified_this_run"]})
                        data["summary"] = summarize(current)
                        save(root/"campaign.json", data)
                        print("Verified %s (%d/%d stage chunks)" % (row["id"], len(data["verified_this_run"]), len(selected)), flush=True)
            except BaseException:
                token.cancel()
                for future in pending:
                    future.cancel()
                raise
        if source_files() != data["implementation"]:
            raise ValueError("Implementation or engine changed during campaign")
        failures = any(r.get("reconstruction_status") == "failed" or r.get("audit_status") == "failed"
                       or r.get("inner_fit_failures", 0) or r.get("test_status") == "incomplete"
                       for item in data["chunks"].values() for r in item["records"])
        status = "checkpoint" if limit < options["outer"] else "complete"
        data.update(status=status+"_with_failures" if failures else status, finished_unix=time.time())
        save(root/"campaign.json", data)
        return 1 if failures else 0
    except BaseException as exc:
        data.update(status="cancelled" if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else "failed",
                    error=str(exc), stopped_unix=time.time())
        save(root/"campaign.json", data)
        if isinstance(exc, (KeyboardInterrupt, InterruptedError)):
            return 130
        raise
    finally:
        stop.set()
        watcher.join()
        signal.signal(signal.SIGINT, previous)
        token.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--profile", choices=("epoch", "simple-null"), default="epoch")
    parser.add_argument("--through", type=int, help="Operational checkpoint at a complete chunk boundary")
    parser.add_argument("--outer", type=int, default=20)
    parser.add_argument("--chunk", type=int, default=5)
    parser.add_argument("--inner", type=int, default=19)
    parser.add_argument("--histories", type=int, default=8)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--max-attempts", type=int, default=1000)
    args = parser.parse_args()
    options = {k: getattr(args, k) for k in ("outer", "chunk", "inner", "histories", "threads", "jobs", "max_attempts")}
    if args.profile != "epoch":
        options["profile"] = args.profile
    stage_plan(make_plan(args.outer, args.chunk, args.profile), args.outer, args.through)
    if not (1 <= args.inner <= args.max_attempts <= 100000 and 2 <= args.histories <= 10000
            and 1 <= args.threads <= 8 and 1 <= args.jobs <= 4 and args.jobs*args.threads <= 8):
        parser.error("Invalid simulation limits or more than eight native workers")
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    root = Path(args.output).resolve()
    if args.profile == "simple-null" and root.drive.upper() != "D:":
        parser.error("Simple-null campaign evidence must be on D:")
    with campaign_lock(root):
        return run(root, options, args.resume, args.through)


if __name__ == "__main__":
    sys.exit(main())
