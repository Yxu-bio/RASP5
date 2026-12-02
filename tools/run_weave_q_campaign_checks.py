"""Campaign lifecycle checks with mocked subprocesses, not native statistics."""
import argparse
import json
import errno
from pathlib import Path
import sys
import time
import threading
from types import SimpleNamespace
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from infrastructure.task_cancellation import check_cancelled
    from tools import run_weave_q_campaign as campaign
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True, exist_ok=False)
    checks = []
    def run(name, native, free=12 * 1024 ** 3):
        path = work / name
        with patch.object(sys, "argv", ["campaign", "--project", "unused", "--output", str(path)]), \
                patch("shutil.disk_usage", return_value=SimpleNamespace(free=free)), \
                patch("infrastructure.task_cancellation.cancellable_run", side_effect=native):
            code = campaign.main()
        return code, json.loads((path / "campaign.json").read_text(encoding="utf-8"))
    def fail(cmd, **kwargs):
        assert cmd[1] == "-B" and "--design" in cmd and kwargs["creationflags"]
        assert Path(cmd[cmd.index("--project") + 1]) == Path("unused").resolve()
        cfg = json.loads(Path(cmd[cmd.index("--design") + 1]).read_text(encoding="utf-8"))
        assert cfg["threads"] == 4 and cfg["outer_replicates"] == 300
        return SimpleNamespace(returncode=1)
    code, report = run("failed", fail)
    assert code == 2 and report["status"] == "finished_with_failures_or_unavailable"
    assert len(report["scenarios"]) == 3 and all(r["verification_exit"] is None for r in report["scenarios"].values())
    checks.append("Three immutable design snapshots/four-worker commands and failed process accounting")
    def wait_for_cancel(cmd, **kwargs):
        (work / "cancelled/CANCEL").write_text("test cancellation", encoding="utf-8")
        until = time.monotonic() + 10
        while time.monotonic() < until:
            check_cancelled()
            time.sleep(.05)
        raise AssertionError("Stop file did not cancel")
    code, report = run("cancelled", wait_for_cancel)
    assert code == 130 and report["status"] == "cancelled" and report["cancellation_reason"] == "user_stop_file"
    checks.append("Stop-file cancellation propagates across the campaign worker scope")
    try:
        run("disk", fail, free=1024)
    except ValueError as exc:
        assert "9 GiB" in str(exc)
    else:
        raise AssertionError("Missing disk guard")
    checks.append("Insufficient disk space prevents native launch")
    barrier = threading.Barrier(3)
    siblings_cancelled = []
    def worker_error(cmd, **kwargs):
        from infrastructure.task_cancellation import AnalysisCancelled
        barrier.wait(timeout=10)
        if Path(cmd[cmd.index("--design") + 1]).stem == "asymmetric":
            raise RuntimeError("injected launch failure")
        until = time.monotonic() + 8
        try:
            while time.monotonic() < until:
                check_cancelled()
                time.sleep(.05)
        except AnalysisCancelled:
            siblings_cancelled.append(True)
            raise
        raise AssertionError("Sibling was not cancelled before executor shutdown")
    try:
        run("worker-error", worker_error)
    except RuntimeError as exc:
        assert "injected launch failure" in str(exc)
    else:
        raise AssertionError("Worker failure swallowed")
    assert len(siblings_cancelled) == 2
    checks.append("Exceptional later worker cancels siblings before executor shutdown waits")
    calls = []
    replace = Path.replace
    def disk_full(path, target):
        if path.name == "campaign.pending.json" and path.parent.name == "full-disk":
            calls.append(1)
            if len(calls) > 1:
                raise OSError(errno.ENOSPC, "injected full disk")
        return replace(path, target)
    def wait_full_disk(cmd, **kwargs):
        (work / "full-disk/CANCEL").write_text("test", encoding="utf-8")
        until = time.monotonic() + 10
        while time.monotonic() < until:
            check_cancelled()
            time.sleep(.05)
        raise AssertionError("Metadata write failure prevented cancellation")
    with patch.object(Path, "replace", disk_full):
        code, report = run("full-disk", wait_full_disk)
    assert code == 130 and len(calls) >= 2
    checks.append("ENOSPC in status publication cannot prevent cancellation")
    (work / "report.json").write_text(json.dumps(dict(checks=checks), indent=2), encoding="utf-8")
    print(json.dumps(checks), flush=True)


if __name__ == "__main__":
    main()
