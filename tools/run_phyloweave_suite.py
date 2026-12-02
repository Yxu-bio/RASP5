"""Run the currently implemented PhyloWeave stack, including real engines/Qt."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--audit-root", required=True)
    parser.add_argument("--timeout", type=int, default=1800, help="Maximum seconds per test stage")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists() or args.timeout <= 0:
        parser.error("Use a fresh work directory and a positive timeout")
    if os.name == "nt" and work.drive.upper() != "D:":
        parser.error("Existing upstream GUI suites require a fresh dedicated D: evidence directory")
    work.mkdir(parents=True)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, cancellable_run
    project = work / "weave" / "\u4e2d\u6587 history project"
    stages = [
        ("trait-histories", "run_trait_history_checks.py", []),
        ("corhmm", "run_corhmm_checks.py", []),
        ("corhmm-histories", "run_corhmm_history_checks.py", []),
        ("corhmm-histories-gui", "run_corhmm_history_gui_checks.py", ["--project",
         str(work / "corhmm-histories" / "\u4e2d\u6587 corHMM project")]),
        ("alignment", "run_analysis_link_checks.py", ["--audit", args.audit_root]),
        ("weave", "run_weave_checks.py", ["--audit-root", args.audit_root]),
        ("state-state", "run_weave_state_state_checks.py", ["--source-project", str(project)]),
        ("state-state-storage", "run_weave_state_state_storage_checks.py", [
         "--source-project", str(project), "--new-project",
         str(work / "state-state" / "\u4e2d\u6587 coexistence project")]),
        ("null", "run_weave_null_checks.py", ["--project", str(project)]),
        ("null-gui", "run_weave_null_gui_checks.py", ["--source-project", str(project)]),
    ]
    results = []
    for name, script, extra in stages:
        command = [sys.executable, str(root / "tools" / script), "--workdir", str(work / name)] + extra
        print("START " + name, flush=True)
        started = time.monotonic()
        error = ""
        token = CancellationToken()
        with (work / (name + ".log")).open("wb") as log:
            try:
                with cancellation_scope(token):
                    result = cancellable_run(command, cwd=str(root), stdout=log, stderr=subprocess.STDOUT,
                        timeout=args.timeout, creationflags=0x08000000 if os.name == "nt" else 0)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code, error = -1, "Test stage timeout"
            finally:
                token.close()
        report_path = work / name / "report.json"
        try:
            details = json.loads(report_path.read_text(encoding="utf-8"))
            if isinstance(details, list) and all(isinstance(value, str) for value in details):
                details = {"checks": details}
            if not isinstance(details, dict) or not isinstance(details.get("checks"), list):
                raise ValueError("Unknown test report format")
        except (OSError, ValueError) as exc:
            details = {"checks": [], "errors": ["Cannot read test report: " + str(exc)]}
        content = (work / (name + ".log")).read_text(encoding="utf-8", errors="replace")
        passes = sum(line.startswith("PASS:") for line in content.splitlines())
        status = "passed" if code == 0 and not details.get("errors") and not details.get("unhandled") else "failed"
        results.append(dict(stage=name, status=status, exit_code=code, seconds=round(time.monotonic() - started, 2),
            reported_checks=len(details.get("checks", [])), pass_lines=passes, command=command,
            error=error, log=name + ".log", details=details))
        report = dict(format="rasp5-phyloweave-suite-v1", stages=results,
            status="running" if len(results) < len(stages) else "passed" if all(r["status"] == "passed" for r in results) else "failed",
            scope="Implemented history/fit/alignment/descriptive/null/GUI stack; not formal statistical calibration")
        (work / "suite-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("%s %s (%ss)" % (status.upper(), name, results[-1]["seconds"]), flush=True)
    return 0 if all(r["status"] == "passed" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
