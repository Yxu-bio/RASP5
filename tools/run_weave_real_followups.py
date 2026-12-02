"""Cross-backend and conditional-null checks using an existing real-data fit."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time
import traceback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--reuse-r-bsm", action="store_true")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from application.services.project_service import ProjectService
    from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.weave_state_state_service import WeaveStateStateService
    from application.services.weave_null_service import WeaveNullService
    from application.services.result_table_service import ResultTableService
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.phytools.trait_history_reader import TraitHistoryReader
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from infrastructure.tree.tree_reader import TreeReader
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_state_state_config import WeaveStateStateConfig
    from domain.models.weave_null_config import WeaveNullConfig
    from domain.models.sbgb_config import SBGBConfig
    evidence = json.loads((Path(args.case)/"report.json").read_text(encoding="utf-8"))
    projects = ProjectService()
    project = projects.open(evidence["project"])
    runner = PhytoolsRunner(repo/"engines/R/bin/Rscript.exe", repo/"engines/R/site-library")
    record = dict(status="running", checks=[], source_case=args.case)
    destination = Path(args.report).resolve()
    if destination.exists():
        parser.error("Use a new report path")
    def passed(text):
        record["checks"].append(text)
        destination.write_text(json.dumps(record, indent=2), encoding="utf-8")
        print("PASS " + text, flush=True)
    def begin(method, config):
        run = projects.begin_analysis_run(project, method, [], requested_config=config)
        return run, projects.resolve_relative_path(project, run.run_directory)
    def finish(run, path, kind, metadata=None):
        item = projects.register_result_object(project, run.run_id, object_type=kind, name=kind,
                                               result_path=path, metadata=metadata or {})
        projects.complete_analysis_run(project, run.run_id)
        return item
    run = None
    try:
        source = evidence["dataset"]
        prepared = Path(source["prepared_directory"])
        tree = Tree(TreeReader().read_tree(str(prepared/"tree.nwk")), format=1)
        matrix = CsvMatrixReader().read(str(prepared/"ranges.csv"))
        config = SBGBConfig.default_for_areas(matrix.state_columns)
        config.max_areas = evidence["geography_config"]["max_range_size"]
        config.cores = 2
        config.include_null_range = evidence["geography_config"]["include_null_range"]
        config.refresh_range_lists()
        if args.reuse_r_bsm:
            y = next(i for i in reversed(project.objects) if i.object_type == "bsm_event_set"
                     and project.run_by_id(i.generated_by_run_id).status == "completed")
            record["reused_r_bsm_run"] = y.generated_by_run_id
            passed("Reused completed native R real-data BSM; no refit or resampling")
        else:
            run, directory = begin("BioGeoBEARS real-data BSM", config.to_preset_dict())
            rsvc = BioGeoBEARSAnalysisService(rscript_path=runner.resolve_rscript_path(),
                wrapper_script_path=repo/"engines/biogeobears/bgb_runner.R",
                site_library_path=runner.resolve_site_library_path(), work_root=directory)
            print("R FIT AND BSM", flush=True)
            bsm = rsvc.generate_bsm_events(tree=tree, matrix=matrix, config=config, run_name="r",
                                           nummaps=16, seed=29)
            y = finish(run, bsm.result_index_path, "bsm_event_set",
                       dict(bsm_directory=projects.relative_path(project, Path(bsm.result_index_path).parent)))
            passed("Original R BioGeoBEARS: real-data fit and 16 BSM histories, 2 cores, saved source inputs")
        record["r_bsm_object_id"] = y.object_id
        for kind in ("trait_history_set", "corhmm_history_set"):
            x = next(i for i in project.objects if i.object_type == kind)
            for mode in ("state", "event"):
                service = (WeaveStateStateService if mode == "state" else WeaveAnalysisService)(
                    projects, runner.resolve_rscript_path, runner.resolve_site_library_path)
                cfg = (WeaveStateStateConfig(x.object_id, y.object_id, 16, 43) if mode == "state" else
                       WeaveConfig(x.object_id, y.object_id, source["trait_states"]["BodySize"][-1], 16, 43))
                run, directory = begin("Real R BSM Weave " + mode, asdict(cfg))
                path = service.analyze(project, cfg, directory)
                result = service.read(path)
                item = finish(run, path, "weave_state_state_result" if mode == "state" else "weave_result")
                tables = ResultTableService().load(dict(type=item.object_type, path=str(path), root=project.root_path))
                assert len(tables["tables"]) == (6 if mode == "state" else 5)
                passed(kind + " x original R BSM: " + mode + " analysis and complete result tables")
        x = next(i for i in project.objects if i.object_type == "trait_history_set")
        y = next(i for i in project.objects if i.object_type == "biogeo_rs_bsm")
        trait = TraitHistoryReader(projects.verify_object_path(project, x))
        weave = WeaveConfig(x.object_id, y.object_id, trait.states[sorted(trait.states)[-1]]["label"], 8, 29)
        null = WeaveNullConfig(4, 29, 2, "equal", 100)
        run, directory = begin("Real-data conditional null", asdict(null))
        svc = WeaveNullService(projects, runner)
        path = svc.analyze(project, weave, null, directory/"null-audit")
        result = svc.read(path)
        assert result["status"] == "completed" and result["completed_replicates"] == 4, result["status"]
        assert result["calibration_status"] == "not_calibrated"
        finish(run, path, "weave_null_result")
        passed("Four real-data conditional-null replicates: both-tip-states conditioning, Q refit, histories and Weave; no p-value claim")
        record["null_result"] = str(path)
        record["status"] = "passed"
    except Exception:
        record["status"] = "failed"
        record["error"] = traceback.format_exc()
        if run is not None and run.status == "running":
            try:
                projects.fail_analysis_run(project, run.run_id, record["error"])
            except Exception:
                record["failure_save_error"] = traceback.format_exc()
        print(record["error"], flush=True)
    destination.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return 0 if record["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
