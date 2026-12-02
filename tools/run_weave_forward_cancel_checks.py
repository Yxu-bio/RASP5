"""Focused regressions for cancellation during commit and reconstruction."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import weave_forward as forward


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--forward", required=True)
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    checks = []
    cfg = forward.load_design(ROOT/"tools/weave_forward_designs/heterogeneous-dec.json")
    cfg["replicates"], cfg["threads"] = 2, 2
    actual_save, actual_sha = forward.save, forward.sha
    for stage in ("summary", "hash"):
        directory = output / stage
        def stop_after_summary(path, value):
            actual_save(path, value)
            if Path(path) == directory/"summary.json":
                (directory/"CANCEL").touch()
        def stop_in_hash(path, stop=None):
            if stop is not None:
                (directory/"CANCEL").touch()
            return actual_sha(path, stop)
        with patch.object(forward, "save", stop_after_summary if stage == "summary" else actual_save), \
                patch.object(forward, "sha", stop_in_hash if stage == "hash" else actual_sha):
            try:
                forward.run(deepcopy(cfg), directory)
            except InterruptedError:
                pass
            else:
                raise AssertionError("Late cancellation published a successful run")
        report = json.loads((directory/"run.json").read_text(encoding="utf-8"))
        assert report["status"] == "cancelled" and "files" not in report
        checks.append("Cancellation at %s prevents a complete receipt" % stage)
        print("PASS: " + checks[-1], flush=True)
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    import run_weave_forward_reconstruction as reconstruction
    from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
    from application.services.project_service import ProjectService
    from infrastructure.process_launch import no_console_creationflags
    processes = []
    def interrupted_fit(service, **kwargs):
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=no_console_creationflags())
        processes.append(process)
        service.cli._process = process
        raise KeyboardInterrupt()
    directory = output/"interrupted-pilot"
    argv = ["pilot", "--forward", str(Path(args.forward).resolve()), "--output", str(directory),
            "--replicates", "1,2", "--histories", "2", "--threads", "2"]
    try:
        with patch.object(sys, "argv", argv), \
                patch.object(BiogeoRSSingleModelService, "analyze", interrupted_fit):
            assert reconstruction.main() == 130
        pilot = json.loads((directory/"pilot.json").read_text(encoding="utf-8"))
        assert len(pilot["reports"]) == 1 and pilot["reports"][0]["status"] == "cancelled"
        project = ProjectService().open(directory/"sample-000001/reconstruction project")
        assert all(r.status != "running" for r in project.runs)
        assert any(r.status == "cancelled" for r in project.runs)
        assert not (directory/"sample-000002").exists()
        assert all(p.poll() is not None for p in processes)
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
            process.wait()
    checks.append("Ctrl+C persists cancelled sample/project/pilot, stops batch and terminates native child")
    print("PASS: " + checks[-1], flush=True)
    forward.save(output/"report.json", dict(status="passed", checks=checks, inference="lifecycle_only"))


if __name__ == "__main__":
    main()
