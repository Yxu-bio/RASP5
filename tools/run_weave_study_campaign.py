"""100-tip refit study using the existing queue and native validators."""
import argparse
from contextlib import ExitStack, contextmanager
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import run_weave_epoch_campaign as queue
import run_weave_power_campaign as power
from weave_baseline_protocol import contract
from weave_simple_null_profile import summarize as paired_summary
from infrastructure.r_runtime_environment import build_r_subprocess_environment

BASE_SOURCES = queue.source_files
BASE_COMMAND = queue.command
BASE_VALIDATE = queue.validate_chunk


def profile_values(profile):
    match = re.fullmatch(r"study-n(100)-m(1|3|0p3)", profile)
    if not match:
        raise ValueError("Unknown study profile")
    n, token = match.groups()
    return int(n), {"1": 1., "3": 3., "0p3": .3}[token]


def sources():
    result = BASE_SOURCES()
    for name in ("run_weave_study_campaign.py", "weave_study_trees.R", "run_weave_power_campaign.py"):
        path = ROOT / "tools" / name
        result[path.as_posix()] = queue.digest(path)
    return result


def plan(outer, chunk, profile):
    n, multiplier = profile_values(profile)
    if type(outer) is not int or outer != 100 or chunk != 1:
        raise ValueError("Study requires exactly 100 outer datasets and one independent tree per chunk")
    cell = (1., 3., .3).index(multiplier)
    return [dict(id="refit-%04d" % i, scenario="refit", first=i, count=1,
                 forward_seed=202610260000 + cell * 10000 + i,
                 audit_seed_base=1000000000 + cell * 1000000 + i * 1000)
            for i in range(1, outer + 1)]


def declaration(profile):
    n, m = profile_values(profile)
    return dict(tips=n, multiplier=m, primary_route="reconstructed_both",
        parameter_mode="refit Q and independent DEC d/e", alpha=.05,
        primary_tail="lower" if m == .3 else "upper",
        null_tails="upper and lower separately, not a combined test",
        threshold="inclusive plus-one score <= 0.05",
        power_target=.8, material_false_positive_ceiling=.1,
        decision="Only at full planned sample: power CP95 upper < .8 is below target; "
                 "CP95 lower >= .8 is supported; otherwise unresolved. "
                 "Require matched null CP95 upper <= .1 and availability >= .95 before support.",
        tree="independent phytools pbtree pure-birth topology/lengths per outer dataset; scaled crown age 3",
        sampling="same prespecified trees across multiplier cells, distinct forward and audit seeds",
        baseline="constant Q, geography and independent equal root priors; multiplier absent from reconstruction",
        unit="one outer dataset, not one map; all four history routes retained",
        conditioning="both observed tip trait states; monomorphic outer datasets retained as ineligible",
        stopping="fixed outer plan; resource checkpoints only, no score-dependent stopping",
        failures="retain all unavailable outcomes and convergence flags; no replacement",
        scope="simulation on random time trees, not empirical validation or a universal guarantee",
        intervals="marginal exact Clopper-Pearson 95%, not simultaneous across groups or tails")


def initialize(root, options, resume):
    expected_plan = plan(options["outer"], options["chunk"], options["profile"])
    manifest = root / "campaign.json"
    if resume and manifest.exists():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if (data.get("format") != queue.FORMAT or data.get("options") != options
                or data.get("plan") != expected_plan
                or data.get("declaration") != declaration(options["profile"])):
            raise ValueError("Study resume requires the identical prospective plan")
        if data["implementation"] != sources():
            raise ValueError("Implementation changed; do not mix study versions")
        for name, expected in data["inputs"].items():
            path = (root / name).resolve()
            if root not in path.parents or queue.digest(path) != expected:
                raise ValueError("Changed study input: " + name)
        return data
    preparation = root / "preparation.json"
    expected_preparation = dict(options=options, plan=expected_plan,
        declaration=declaration(options["profile"]), implementation=sources())
    if resume:
        if json.loads(preparation.read_text(encoding="utf-8")) != expected_preparation:
            raise ValueError("Interrupted preparation differs from the frozen plan")
        if (root / "chunks").exists():
            raise ValueError("Cannot regenerate preparation after computation began")
    else:
        root.mkdir(parents=True, exist_ok=False)
        queue.save(preparation, expected_preparation)
    if queue.shutil.disk_usage(str(root)).free < 2 * 1024**3:
        raise ValueError("Reserve at least 2 GiB for study evidence")
    # NTFS compression preserves file bytes and propagates to future output files.
    subprocess.run(["compact.exe", "/C", str(root)], check=True,
                   creationflags=queue.no_console_creationflags())
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=resume)
    temporary = root / "runtime-temp"
    temporary.mkdir(exist_ok=resume)
    env = build_r_subprocess_environment(ROOT / "engines/R/site-library")
    env.update(TEMP=str(temporary), TMP=str(temporary), TMPDIR=str(temporary))
    n, m = profile_values(options["profile"])
    with preparation_scope(root), (inputs / "tree-generation.log").open("wb") as log:
        queue.cancellable_run([str(ROOT / "engines/R/bin/Rscript.exe"), "--vanilla",
            str(ROOT / "tools/weave_study_trees.R"), str(inputs), str(n), str(options["outer"])],
            cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT,
            check=True, creationflags=queue.no_console_creationflags())
    expected_trees = {"tree-%04d.nwk" % i for i in range(1, options["outer"] + 1)}
    if {p.name for p in inputs.glob("tree-*.nwk")} != expected_trees:
        raise ValueError("Tree generation did not produce the planned files")
    base = queue.load_design(ROOT / "tools/weave_forward_designs/constant-equal-null.json")
    # The model is constant: cover the entire crown without an exact-float edge at 3.
    base["periods"][0]["older"] = 4.
    for row in expected_plan:
        cfg = deepcopy(base)
        cfg.update(tree="tree-%04d.nwk" % row["first"], replicates=1,
                   seed=row["forward_seed"], threads=options["threads"], trait_multipliers=[1., m])
        queue.validate_design(cfg)
        contract(cfg, "refit", "lower" if m == .3 else "upper")
        queue.save(inputs / (row["id"] + ".json"), cfg)
    data = dict(format=queue.FORMAT, status="prepared", options=options,
        plan=expected_plan, chunks={}, implementation=expected_preparation["implementation"],
        declaration=declaration(options["profile"]),
        inputs={p.relative_to(root).as_posix(): queue.digest(p) for p in inputs.iterdir()})
    queue.save(manifest, data)
    return data


@contextmanager
def preparation_scope(root):
    """Extend existing process-tree cancellation to the short input-preparation step."""
    token, stop = queue.CancellationToken(), queue.threading.Event()
    def monitor():
        while not stop.wait(.1):
            if (root / "CANCEL").exists():
                token.cancel()
                return
    watcher = queue.threading.Thread(target=monitor, daemon=True)
    previous = queue.signal.signal(queue.signal.SIGINT, lambda *unused: token.cancel())
    watcher.start()
    try:
        with queue.cancellation_scope(token):
            if (root / "CANCEL").exists():
                token.cancel()
            queue.check_cancelled()
            yield
            queue.check_cancelled()
    finally:
        stop.set()
        watcher.join()
        queue.signal.signal(queue.signal.SIGINT, previous)
        token.close()


def command(root, row, options, destination):
    _, m = profile_values(options["profile"])
    return BASE_COMMAND(root, row, options, destination) + ["--simple-baseline",
        "--parameter-mode", "refit", "--arms", "fitted_homogeneous", "--tail",
        "lower" if m == .3 else "upper"]


def validate_chunk(root, row, options, design):
    _, m = profile_values(options["profile"])
    delegated = dict(options, profile="simple-null" if m == 1 else
                     "simple-power-3" if m == 3 else "simple-power-0p3")
    validator = BASE_VALIDATE if m == 1 else power.validate_chunk
    return validator(root, row, delegated, design)


def summarize(data):
    plan(data["options"]["outer"], 1, data["options"]["profile"])
    out = paired_summary(data)["modes"]["refit"]
    _, m = profile_values(data["options"]["profile"])
    if m != 1:
        tail = "lower" if m == .3 else "upper"
        out["tails"] = {tail: out["tails"][tail]}
    out["declaration"] = declaration(data["options"]["profile"])
    out["assessment"] = "pending_full_plan"
    if not out["missing_outer_ids"]:
        tail = "lower" if m == .3 else "upper"
        result = out["tails"][tail]["reconstructed_both"]
        availability = result["analyzable"] / out["eligible"] if out["eligible"] else 0
        if availability < .95:
            out["assessment"] = "insufficient_available_outcomes"
        elif m == 1:
            out["assessment"] = "see_separate_upper_and_lower_calibration_intervals"
        else:
            low, high = result["cp95"]
            out["assessment"] = ("below_power_target" if high < .8 else
                "power_target_supported_pending_matched_null" if low >= .8 else "power_target_unresolved")
    return out


@contextmanager
def study_scope():
    with ExitStack() as stack:
        for name, function in dict(source_files=sources, make_plan=plan, initialize=initialize,
                command=command, validate_chunk=validate_chunk, summarize=summarize).items():
            stack.enter_context(patch.object(queue, name, function))
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--tips", type=int, choices=(100,), default=100)
    parser.add_argument("--multiplier", type=float, choices=(1., 3., .3), required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--through", type=int)
    for name, default in (("outer", 100), ("inner", 19), ("histories", 32),
                          ("threads", 4), ("jobs", 2), ("max-attempts", 1000)):
        parser.add_argument("--" + name, type=int, default=default)
    args = parser.parse_args()
    options = {k: getattr(args, k) for k in ("outer", "inner", "histories", "threads", "jobs", "max_attempts")}
    options.update(chunk=1, profile="study-n%d-m%s" % (args.tips, {1.: "1", 3.: "3", .3: "0p3"}[args.multiplier]))
    queue.stage_plan(plan(args.outer, 1, options["profile"]), args.outer, args.through)
    if not (19 <= args.inner <= args.max_attempts <= 100000 and 2 <= args.histories <= 10000
            and 1 <= args.threads <= 8 and 1 <= args.jobs <= 4 and args.jobs * args.threads <= 8):
        parser.error("Invalid limits or more than eight native workers")
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    root = Path(args.output).resolve()
    if root.drive.upper() != "D:":
        parser.error("Study evidence must be on D:")
    with study_scope(), queue.campaign_lock(root):
        if args.prepare_only:
            initialize(root, options, args.resume)
            return 0
        return queue.run(root, options, args.resume, args.through)


if __name__ == "__main__":
    sys.exit(main())
