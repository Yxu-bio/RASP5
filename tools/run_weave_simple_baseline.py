"""Small declared matched-null/power pipeline checks; never claim calibration from smoke runs."""
import argparse
from copy import deepcopy
from pathlib import Path
import os
import sys
import threading
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from infrastructure.task_cancellation import CancellationToken, cancellation_scope, check_cancelled
from run_weave_epoch_experiment import campaign, experiment_exit_code, receipt, digest
from weave_baseline_protocol import contract
from weave_forward import load_design, save


def implementation():
    from run_weave_epoch_campaign import source_files
    sources = source_files()
    for name in ("run_weave_simple_baseline.py", "weave_baseline_protocol.py", "run_weave_baseline_checks.py"):
        path = (ROOT/"tools"/name).resolve()
        sources[path.as_posix()] = digest(path)
    return sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--outer", type=int, default=1)
    parser.add_argument("--inner", type=int, default=3)
    parser.add_argument("--histories", type=int, default=4)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--modes", nargs="+", choices=("known", "refit"), default=["known", "refit"])
    parser.add_argument("--multipliers", nargs="+", type=float, choices=(1., 3., .3), default=[1., 3., .3])
    args = parser.parse_args()
    if not (1 <= args.outer <= 100000 and 1 <= args.inner <= 10000 and
            2 <= args.histories <= 10000 and 1 <= args.threads <= 64):
        parser.error("Invalid counts or threads")
    if len(set(args.modes)) != len(args.modes) or len(set(args.multipliers)) != len(args.multipliers):
        parser.error("Duplicate cells are not allowed")
    output = Path(args.output).resolve()
    if output.drive.upper() != "D:":
        parser.error("Baseline evidence must use a fresh directory on D:")
    output.mkdir(parents=True, exist_ok=False)
    temporary = output/"runtime-temp"
    temporary.mkdir()
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["TMPDIR"] = str(temporary)
    base = load_design(ROOT/"tools/weave_forward_designs/constant-equal-null.json")
    cells = []
    for mode in args.modes:
        for multiplier in args.multipliers:
            cfg = deepcopy(base)
            cfg["trait_multipliers"][1] = multiplier
            cfg["replicates"], cfg["threads"] = args.outer, args.threads
            tail = "lower" if multiplier < 1 else "upper"
            name = mode + "-m" + str(multiplier).replace(".", "p")
            design = output/(name+".json")
            save(design, cfg)
            cells.append(dict(name=name, design=str(design), contract=contract(cfg, mode, tail)))
    report = dict(format="rasp5-weave-simple-baseline-suite-v1", status="running", cells=cells,
        outer=args.outer, inner=args.inner, histories=args.histories, threads=args.threads,
        inference="execution smoke only; no calibrated false-positive or power claim",
        primary_route="reconstructed_both", independent_unit="outer dataset, not map or history pair",
        threshold=dict(alpha=.05, rule="score <= alpha", ties="inclusive", minimum_score=1/(args.inner+1)),
        replacement_policy="no replacement of prespecified outer IDs; record monomorphic, failed and incomplete separately")
    save(output/"suite.json", report)
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    report["implementation"] = implementation()
    save(output/"suite.json", report)
    token, stop = CancellationToken(), threading.Event()
    def watch():
        while not stop.wait(.1):
            if (output/"CANCEL").exists():
                token.cancel()
                return
    monitor = threading.Thread(target=watch, daemon=True)
    monitor.start()
    code = 0
    try:
        with cancellation_scope(token):
            for cell in cells:
                check_cancelled()
                spec = cell["contract"]
                options = argparse.Namespace(outer=args.outer, inner=args.inner, histories=args.histories,
                    threads=args.threads, max_attempts=max(100, args.inner*100), audit_seed_base=25000,
                    tail=spec["tail"], parameter_mode=spec["parameter_mode"], simple_baseline=True,
                    arms=("known_epochs",) if spec["parameter_mode"] == "known" else ("fitted_homogeneous",))
                print("START " + cell["name"], flush=True)
                result = campaign(Path(cell["design"]), output/cell["name"], options, token)
                cell.update(status=result["status"], exit_code=experiment_exit_code(result),
                            summary=result["summary"], records=result["records"])
                code = max(code, cell["exit_code"])
                save(output/"suite.json", report)
                print("END " + cell["name"] + " exit=" + str(cell["exit_code"]), flush=True)
        report["status"] = "complete" if not code else "completed_with_failures"
        if implementation() != report["implementation"]:
            raise ValueError("Implementation changed during the baseline; do not publish mixed-version evidence")
        report["files"] = receipt(output, {"suite.json"})
    except BaseException as exc:
        token.cancel()
        code = 130 if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else 1
        report.update(status="cancelled" if code == 130 else "failed", error=str(exc), traceback=traceback.format_exc())
        raise
    finally:
        stop.set()
        monitor.join()
        token.close()
        save(output/"suite.json", report)
    return code


if __name__ == "__main__":
    sys.exit(main())
