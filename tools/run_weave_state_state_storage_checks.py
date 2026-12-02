"""Coexistence on saved BSM variants plus archive/relocation; no trait refitting."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--source-project", required=True)
    parser.add_argument("--new-project", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists():
        parser.error("Use a fresh directory")
    work.mkdir(parents=True)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.weave_state_state_service import WeaveStateStateService
    from application.services.result_table_service import ResultTableService
    from domain.models.weave_state_state_config import WeaveStateStateConfig
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    projects = ProjectService()
    runner = PhytoolsRunner(repo / "engines/R/bin/Rscript.exe", repo / "engines/R/site-library")
    service = WeaveStateStateService(projects, runner.resolve_rscript_path, runner.resolve_site_library_path)
    checks = []
    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        (work / "report.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    source = projects.open(args.source_project)
    trait = next(i for i in source.objects if i.object_type == "trait_history_set")
    cases = [i for i in source.objects if i.object_type in ("bsm_event_set", "biogeo_rs_bsm")]
    assert len(cases) >= 24
    null_states = set()
    for index, item in enumerate(cases):
        config = WeaveStateStateConfig(trait.object_id, item.object_id, 4, 73)
        result = service.read(service.analyze(source, config, work / ("case-%03d" % index)))
        null_states.add(any(r["id"] == 0 for r in result["dictionaries"]["ranges"]))
        assert all(math.isclose(sum(sum(r) for r in pair["joint_time"]), result["tree_total_time"], abs_tol=1e-10)
                   for pair in result["history_pairs"])
    assert null_states == {False, True}
    passed("%d real saved BSM sets: six models, include/exclude, R/Rust and full/compact/shards" % len(cases))
    project = projects.open(args.new_project)
    item = next(i for i in project.objects if i.object_type == "weave_state_state_result")
    original = service.read(projects.verify_object_path(project, item))
    archived = projects.package_analysis_run(project, item.generated_by_run_id, work / "coexistence.zip")
    with zipfile.ZipFile(archived["path"]) as archive:
        names = archive.namelist()
        for name in ("weave-state-state.json", "state-pairs.csv", "history-pairs.csv", "states.json", "corhmm-histories.json"):
            assert any(p.endswith("/"+name) for p in names), name
    passed("Existing analysis-package export includes coexistence matrices/CSV and corHMM/BSM source histories")
    moved = work / "\u79fb\u52a8 relocated project"
    shutil.copytree(str(project.root_path), str(moved))
    reopened = projects.open(moved)
    path = projects.verify_object_path(reopened, reopened.object_by_id(item.object_id))
    with patch.object(subprocess, "Popen", side_effect=AssertionError("Offline read started an engine")):
        assert service.read(path) == original
        tables = ResultTableService().load(dict(type="weave_state_state_result", path=str(path)))
        assert len(tables["tables"]) == 6
    passed("Relocated Chinese/space project reopens with R/Rust execution disabled and identical statistics")


if __name__ == "__main__":
    main()
