"""Developer-only known-Q conditional calibration; never opens GUI significance tests."""
import argparse
import json
from pathlib import Path
import signal
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--trait-history", required=True)
    parser.add_argument("--bsm-history", required=True)
    parser.add_argument("--state-one", required=True)
    parser.add_argument("--design", required=True, help="Predeclared versioned JSON design")
    parser.add_argument("--output", required=True, help="New empty evidence directory; original project stays unchanged")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.weave_calibration_service import WeaveCalibrationService, validate_design
    from domain.models.weave_config import WeaveConfig
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    design = json.loads(Path(args.design).read_text(encoding="utf-8"))
    validate_design(design)
    projects = ProjectService()
    service = WeaveCalibrationService(projects, PhytoolsRunner(root / "engines/R/bin/Rscript.exe", root / "engines/R/site-library"))
    token = CancellationToken()
    previous = signal.signal(signal.SIGINT, lambda *unused: token.cancel())
    try:
        with cancellation_scope(token):
            path = service.analyze(projects.open(args.project),
                WeaveConfig(args.trait_history, args.bsm_history, args.state_one, design["pairs"], design["seed"]),
                design, args.output, lambda message: print(message, flush=True))
            report = service.read(path)
            for row in report["scenarios"]:
                print(row["name"] + ": " + json.dumps(row.get("paired_summary", row["summary"]), sort_keys=True), flush=True)
            print("NOT CALIBRATED: fixed-geography research experiment only.\n" + str(path), flush=True)
            return 0 if report["status"] == "finished" else 2
    except AnalysisCancelled:
        print("Calibration cancelled; partial evidence retained, no completed report.", file=sys.stderr)
        return 130
    finally:
        signal.signal(signal.SIGINT, previous)
        token.close()


if __name__ == "__main__":
    sys.exit(main())
