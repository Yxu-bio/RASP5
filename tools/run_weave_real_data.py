"""Real biological inputs through production services, with independent checks."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from unittest.mock import patch


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def independent_overlap(x, y, xs, ys):
    # An all-interval-pairs integral, independent of the production sweep algorithm.
    result = [[0.0 for _ in ys] for _ in xs]
    for branch in x:
        for a in x[branch]:
            for b in y[branch]:
                duration = max(0., min(a["older"], b["older"]) - max(a["younger"], b["younger"]))
                result[xs.index(a["state"])][ys.index(b["state"])] += duration
    return result


def run_case(args):
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from infrastructure.tree.tree_reader import TreeReader
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.weave.trait_sources import read_trait_histories
    from infrastructure.weave.history_sources import RustHistories
    from application.services.project_service import ProjectService
    from application.services.trait_history_service import TraitHistoryService
    from application.services.corhmm_analysis_service import CorHMMAnalysisService
    from application.services.corhmm_history_service import CorHMMHistoryService
    from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
    from application.services.biogeo_rs_bsm_service import BiogeoRSBSMService
    from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
    from application.services.weave_state_state_service import WeaveStateStateService
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.weave_null_service import WeaveNullService
    from domain.models.trait_history_config import TraitHistoryConfig
    from domain.models.corhmm_config import CorHMMConfig
    from domain.models.corhmm_history_config import CorHMMHistoryConfig
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_state_state_config import WeaveStateStateConfig
    from domain.models.weave_null_config import WeaveNullConfig
    repo = Path(__file__).resolve().parents[1]
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(runtime)
    record = next(r for r in json.loads(Path(args.catalog).read_text(encoding="utf-8")) if r["id"] == args.dataset)
    report = dict(dataset=record, settings=vars(args), status="running", checks=[], results=[])
    started = time.monotonic()
    def check(message):
        report["checks"].append(message)
        save(work / "report.json", report)
        print("PASS " + message, flush=True)
    run = None
    try:
        inputs = Path(record["prepared_directory"])
        projects = ProjectService()
        project = projects.create_with_inputs(work / "\u771f\u5b9e data project", [
            dict(source_path=str(inputs/"tree.nwk"), object_type="tree"),
            dict(source_path=str(inputs/"ranges.csv"), object_type="range_matrix"),
            dict(source_path=str(inputs/"traits.csv"), object_type="trait_dataset")])
        tree_item = next(i for i in project.objects if i.object_type == "tree")
        tree_path = projects.verify_object_path(project, tree_item)
        tree = Tree(TreeReader().read_tree(str(tree_path)), format=1)
        trait_matrix = CsvMatrixReader().read(str(inputs/"traits.csv"))
        range_matrix = CsvMatrixReader().read(str(inputs/"ranges.csv"))
        runner = PhytoolsRunner(repo/"engines/R/bin/Rscript.exe", repo/"engines/R/site-library")
        def begin(method, config):
            run = projects.begin_analysis_run(project, method, [], requested_config=config)
            return run, projects.resolve_relative_path(project, run.run_directory)
        def register(run, path, kind, config_path=None, metadata=None):
            item = projects.register_result_object(project, run.run_id, object_type=kind, name=kind,
                                                   result_path=path, metadata=metadata or {})
            projects.complete_analysis_run(project, run.run_id, generated_config_path=config_path)
            return item
        geosvc = BiogeoRSSingleModelService()
        config = geosvc.default_config(record["areas"])
        config.selected_model = args.model
        config.include_null_range = args.include_null
        config.max_range_size = min(record["areas"], max(2, record["max_tip_range"]))
        config.optimization_max_iterations = 1000
        # These are explicitly functional test settings, not the paper's fitted model.
        report["geography_config"] = config.to_preset_dict()
        run, directory = begin("biogeo-rs", config.to_preset_dict())
        print("FIT " + args.dataset, flush=True)
        fit = geosvc.analyze(tree=tree, matrix=range_matrix, source_tree_path=tree_path,
                            config=config, run_directory=directory)
        snapshot = BiogeographicResultSnapshotService().write(fit, directory/"result.json", project.root_path)
        register(run, snapshot, "reconstruction_result", fit.generated_config_path,
                 dict(method="biogeo-rs", model_name=args.model))
        artifact = directory/"biogeo-rs-single/result"
        report["fit"] = fit.effective_parameters
        check("Converged native geographic fit, exact settings and replay validation")
        run, directory = begin("biogeo-rs Stochastic Histories", dict(samples=16, seed=29, threads=2))
        bsm = BiogeoRSBSMService().analyze(fitted_result=artifact, samples=16, seed=29, threads=2, run_directory=directory)
        y = register(run, bsm["metadata_path"], "biogeo_rs_bsm", bsm["request_path"])
        check("16 real BSM histories from saved fit, 2 threads, native deep validation")
        state = WeaveStateStateService(projects, runner.resolve_rscript_path, runner.resolve_site_library_path)
        event = WeaveAnalysisService(projects, runner.resolve_rscript_path, runner.resolve_site_library_path)
        saved = []
        for backend in args.backends.split(","):
            column = args.trait or ("BodySize" if "BodySize" in trait_matrix.state_columns else trait_matrix.state_columns[0])
            if backend == "phytools":
                tconfig = TraitHistoryConfig([column], column, model=args.trait_model, histories=16, threads=2, seed=37)
                run, directory = begin("Discrete Trait Histories", asdict(tconfig))
                history = TraitHistoryService(runner).analyze(tree=tree, matrix=trait_matrix, config=tconfig, directory=directory)
                x = register(run, history.path, "trait_history_set")
            else:
                tconfig = CorHMMConfig([column], column, model=args.trait_model, rate_categories=args.hidden,
                                      starts=2, threads=2, max_evaluations=3000)
                run, directory = begin("corHMM", asdict(tconfig))
                result = CorHMMAnalysisService(runner).analyze(tree=tree, matrix=trait_matrix, config=tconfig, directory=directory)
                projects.complete_analysis_run(project, run.run_id)
                run, directory = begin("corHMM Histories", dict(histories=16, threads=2, seed=37))
                history = CorHMMHistoryService(runner).analyze(source_directory=result.run_directory,
                    config=CorHMMHistoryConfig(histories=16, threads=2, seed=37), directory=directory)
                x = register(run, history.path, "corhmm_history_set")
            check("16 " + backend + " histories on the original biological tree and trait")
            cfg = WeaveStateStateConfig(x.object_id, y.object_id, 16, 43)
            run, directory = begin("PhyloWeave State x State", asdict(cfg))
            path = state.analyze(project, cfg, directory)
            result = state.read(path)
            item = register(run, path, "weave_state_state_result")
            saved.append((item, state, result))
            trait = read_trait_histories(state.links, project, x.object_id)
            graph = state.links.graph([dict(id=k, label=r["label"], age=r["age"]) for k,r in trait.nodes.items()],
                [dict(id=k, parent=r["parent"], child=r["child"], length=r["length"]) for k,r in trait.edges.items()])
            context = state.links.bsm(project, y.object_id)
            audit = work / (backend+"-independent")
            audit.mkdir()
            geo = RustHistories(project, projects, context, audit)
            geographic = dict(geo.histories())
            xs = [s["id"] for s in result["dictionaries"]["trait"]]
            ys = [s["id"] for s in result["dictionaries"]["ranges"]]
            maximum = 0.
            for row in result["history_pairs"]:
                intervals = defaultdict(list)
                for r in trait.sample(row["trait_sample"])["intervals"]:
                    intervals[graph.clades[graph.edges[str(r["edge"])]]].append(
                        dict(older=r["older_age"], younger=r["younger_age"], state=r["state"]))
                manual = independent_overlap(intervals, geographic[row["bsm_sample"]]["intervals"], xs, ys)
                total = math.fsum(v for line in manual for v in line)
                assert math.isclose(total, sum(n.dist for n in tree.traverse() if not n.is_root()), rel_tol=1e-8)
                maximum = max(maximum, max(abs(a-b) for aa,bb in zip(manual,row["joint_time"]) for a,b in zip(aa,bb)))
                assert maximum < 1e-7 * max(1., total), maximum
            check(backend + " State x State: all 16 pair integrals agree with independent O(n*m) intersection")
            report["results"].append(dict(backend=backend, trait=column, D=result["summary"]["D"],
                                          max_overlap_error=maximum, result=str(path)))
            if len(xs) == 2:
                focal = trait.states[xs[-1]]["label"]
                cfg = WeaveConfig(x.object_id, y.object_id, focal, 16, 43)
                run, directory = begin("PhyloWeave State x Event", asdict(cfg))
                path = event.analyze(project, cfg, directory)
                observed = event.read(path)
                item = register(run, path, "weave_result")
                saved.append((item, event, observed))
                for row in observed["history_pairs"]:
                    expansions = sum(e["kind"] == "range_expansion" for e in geographic[row["bsm_sample"]]["events"])
                    assert row["N0"]+row["N1"] == expansions
                    assert math.isclose(row["T0"]+row["T1"], result["tree_total_time"], rel_tol=1e-8)
                check(backend + " State x Event: expansions counted once, lineage-time conservation, persisted")
                if args.null and backend == "phytools":
                    null_config = WeaveNullConfig(4, 29, 2, "equal", 100)
                    run, directory = begin("PhyloWeave conditional null", asdict(null_config))
                    nullsvc = WeaveNullService(projects, runner)
                    nullpath = nullsvc.analyze(project, cfg, null_config, directory/"null-audit")
                    audit_result = nullsvc.read(nullpath)
                    assert audit_result["status"] == "completed"
                    assert audit_result["completed_replicates"] == null_config.replicates
                    assert audit_result["calibration_status"] == "not_calibrated"
                    register(run, nullpath, "weave_null_result")
                    check("Real-data conditional null: forward simulation, both-state rejection, re-fit and re-map")
        reopened = projects.open(project.root_path)
        with patch("subprocess.Popen", side_effect=AssertionError("Offline viewing must not launch engines")):
            for item, service, expected in saved:
                assert service.read(projects.verify_object_path(reopened, reopened.object_by_id(item.object_id))) == expected
        check("All result payloads identical after project close/reopen, engines explicitly disabled")
        report["project"] = str(project.root_path)
        report["status"] = "passed"
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
        if run is not None and run.status == "running":
            try:
                projects.fail_analysis_run(project, run.run_id, report["error"])
            except Exception:
                report["failure_save_error"] = traceback.format_exc()
        print(report["traceback"], flush=True)
    report["seconds"] = round(time.monotonic()-started, 2)
    save(work / "report.json", report)
    return 0 if report["status"] == "passed" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--dataset")
    parser.add_argument("--datasets", nargs="*")
    parser.add_argument("--backends", default="phytools,corhmm")
    parser.add_argument("--trait", default="")
    parser.add_argument("--trait-model", default="ER")
    parser.add_argument("--hidden", type=int, default=1)
    parser.add_argument("--model", default="DEC")
    parser.add_argument("--include-null", action="store_true")
    parser.add_argument("--null", action="store_true")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    if not args.backends or any(b not in ("phytools", "corhmm") for b in args.backends.split(",")):
        parser.error("--backends must contain phytools and/or corhmm")
    if args.jobs < 1 or args.timeout < 1:
        parser.error("--jobs and --timeout must be positive")
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    if Path(args.workdir).exists():
        parser.error("Use a new evidence directory")
    if args.dataset:
        return run_case(args)
    if not args.datasets:
        parser.error("Select explicit --datasets for the batch")
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, cancellable_run
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True)
    def execute(name):
        command = [sys.executable, str(Path(__file__).resolve()), "--catalog", str(Path(args.catalog).resolve()),
                   "--workdir", str(work/name), "--dataset", name, "--backends", args.backends,
                   "--trait", args.trait, "--trait-model", args.trait_model, "--hidden", str(args.hidden), "--model", args.model]
        command += (["--include-null"] if args.include_null else []) + (["--null"] if args.null else [])
        print("START " + name, flush=True)
        token = CancellationToken()
        error = None
        with (work/(name+".log")).open("wb") as log:
            try:
                with cancellation_scope(token):
                    code = cancellable_run(command, cwd=str(repo), stdout=log, stderr=subprocess.STDOUT,
                        timeout=args.timeout, creationflags=0x08000000 if os.name == "nt" else 0).returncode
            except subprocess.TimeoutExpired:
                code, error = -1, "timeout"
            finally:
                token.close()
        path = work/name/"report.json"
        result = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        result.update(exit_code=code, command=command, dataset_id=name)
        if code != 0 or result.get("status") != "passed":
            result["status"] = "failed"
            result["batch_error"] = error
        print(result["status"].upper() + " " + name, flush=True)
        return result
    results = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(execute, name) for name in args.datasets]
        for f in as_completed(futures):
            results.append(f.result())
            save(work/"batch-report.json", results)
    return 0 if all(r["status"] == "passed" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
