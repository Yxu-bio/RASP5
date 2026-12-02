"""Compare legacy tables to the exact pre-DTT service, without changing old fixtures."""
import argparse
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--baseline", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:" or Path(args.project).resolve().drive.upper() != "D:":
        parser.error("Use D: test folders.")
    work.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from gui.main_window import MainWindow
    from PyQt5.QtCore import QCoreApplication, QEvent
    from application.services.result_table_service import ResultTableService
    baseline = Path(args.baseline)
    namespace = {"__file__": str(baseline)}
    exec(compile(baseline.read_text(encoding="utf-8"), str(baseline), "exec"), namespace)
    before = namespace["ResultTableService"]()
    after = ResultTableService()
    host = MainWindow()
    project = host.project_service.open(args.project)
    host._set_current_project(project, restore=False)
    records = []
    for run in project.runs:
        if run.status != "completed":
            continue
        for identity in run.output_object_ids:
            item = project.object_by_id(identity)
            if item.object_type not in ("reconstruction_result", "trait_result", "model_comparison", "bsm_event_set",
                                        "biogeo_rs_bsm", "biogeo_rs_sources"):
                continue
            request = host.workspace._result_request(project, run, item)
            current = after.load(request)
            original = before.load(request)
            assert json.dumps(current, sort_keys=True) == json.dumps(original, sort_keys=True), (run.run_id, run.method)
            records.append({"run": run.run_id, "method": run.method,
                            "tables": len(current["tables"]), "caption": current.get("caption", "")})
    assert records
    (work / "report.json").write_text(json.dumps({"status": "passed", "identical_outputs": records}, indent=2), encoding="utf-8")
    host.close()
    host.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    print("PASS: %d saved legacy outputs are exactly identical to pre-DTT ResultTableService." % len(records), flush=True)


if __name__ == "__main__":
    main()
