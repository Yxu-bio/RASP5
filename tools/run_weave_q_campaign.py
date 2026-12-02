"""Long-running developer campaign: three fixed paired-Q designs, no GUI changes."""
import argparse
from concurrent.futures import as_completed
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.weave_calibration_service import validate_design, PAIRED_DESIGN
    from infrastructure.phytools.trait_history_reader import sha256
    from infrastructure.process_launch import no_console_creationflags
    from infrastructure.task_cancellation import (CancellationToken, cancellation_scope, cancellable_run,
        CancellableThreadPoolExecutor, AnalysisCancelled)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    if shutil.disk_usage(str(output)).free < 9 * 1024 ** 3:
        raise ValueError("Reserve at least 9 GiB free for all histories and logs.")
    designs = root / "tools/weave_calibration_designs/paired-q-20261021"
    snapshots = output / "designs"
    snapshots.mkdir()
    for name in ("regular", "low", "asymmetric"):
        cfg = json.loads((designs / (name + ".json")).read_text(encoding="utf-8"))
        validate_design(cfg)
        if cfg["format"] != PAIRED_DESIGN or cfg["outer_replicates"] != 300 or cfg["threads"] != 4:
            raise ValueError("Unexpected prospective campaign size or worker budget.")
        shutil.copy2(str(designs / (name + ".json")), str(snapshots / (name + ".json")))
    metadata = dict(format="rasp5_weave_q_campaign_v1", status="running", inference="not_calibrated",
        project=str(Path(args.project).resolve()), total_outer=900, inner_per_arm=19, max_native_workers=12,
        stop_file=str(output / "CANCEL"), scenarios={},
        designs={name: sha256(snapshots / (name + ".json")) for name in ("regular", "low", "asymmetric")})
    lock = threading.Lock()
    def save():
        pending = output / "campaign.pending.json"
        pending.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        pending.replace(str(output / "campaign.json"))
    def save_best_effort():
        try:
            save()
        except OSError as exc:
            print("Could not persist campaign status: " + str(exc), file=sys.stderr, flush=True)
    save()
    token = CancellationToken()
    stopped = threading.Event()
    def monitor():
        while not stopped.wait(2):
            reason = "user_stop_file" if (output / "CANCEL").exists() else (
                "disk_reserve_below_1_GiB" if shutil.disk_usage(str(output)).free < 1024 ** 3 else None)
            if reason:
                token.cancel()
                with lock:
                    metadata["cancellation_reason"] = reason
                    save_best_effort()
                return
    watcher = threading.Thread(target=monitor, daemon=True)
    watcher.start()
    previous = signal.signal(signal.SIGINT, lambda *unused: token.cancel())
    def run(name):
        with cancellation_scope(token):
            cmd = [sys.executable, "-B", str(root / "tools/run_weave_calibration.py"),
                "--project", metadata["project"], "--trait-history", "trait_history_set_4fdf2a313ec4",
                "--bsm-history", "biogeo_rs_bsm_a2cde0463826", "--state-one", "yes",
                "--design", str(snapshots / (name + ".json")), "--output", str(output / name)]
            with (output / (name + ".log")).open("wb") as stream:
                process = cancellable_run(cmd, cwd=str(root), stdin=subprocess.DEVNULL, stdout=stream,
                    stderr=subprocess.STDOUT, creationflags=no_console_creationflags())
            result = dict(calculation_exit=process.returncode, verification_exit=None)
            if process.returncode in (0, 2) and (output / name / "calibration.json").is_file():
                cmd = [sys.executable, "-B", str(root / "tools/check_weave_q_comparison_results.py"),
                    "--result", str(output / name / "calibration.json"),
                    "--output", str(output / (name + "-verification.json"))]
                with (output / (name + "-verification.log")).open("wb") as stream:
                    checked = cancellable_run(cmd, cwd=str(root), stdin=subprocess.DEVNULL, stdout=stream,
                        stderr=subprocess.STDOUT, creationflags=no_console_creationflags())
                result["verification_exit"] = checked.returncode
            with lock:
                metadata["scenarios"][name] = result
                save()
            return result
    try:
        with cancellation_scope(token):
            with CancellableThreadPoolExecutor(max_workers=3) as executor:
                try:
                    futures = [executor.submit(run, name) for name in ("regular", "low", "asymmetric")]
                    results = [future.result() for future in as_completed(futures)]
                except BaseException:
                    token.cancel()
                    raise
            metadata["status"] = "finished" if all(r["calculation_exit"] == 0 and r["verification_exit"] == 0 for r in results) else "finished_with_failures_or_unavailable"
            save()
            return 0 if metadata["status"] == "finished" else 2
    except AnalysisCancelled:
        with lock:
            metadata["status"] = "cancelled"
            save_best_effort()
        return 130
    except Exception as exc:
        token.cancel()
        with lock:
            metadata.update(status="failed", error="%s: %s" % (type(exc).__name__, exc))
            save_best_effort()
        raise
    finally:
        stopped.set()
        watcher.join(timeout=3)
        signal.signal(signal.SIGINT, previous)
        token.close()


if __name__ == "__main__":
    sys.exit(main())
