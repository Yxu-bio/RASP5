"""Four-route descriptive pilot on prespecified forward replicates; no p values."""
import argparse
from collections import defaultdict
import csv
from dataclasses import asdict
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import threading
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from weave_forward import prepare, save, sha, truth_inputs


def inspect_forward(source):
    source = Path(source).resolve()
    manifest = json.loads((source / "run.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "rasp5-weave-forward-run-v1" or manifest.get("status") != "complete":
        raise ValueError("Only complete forward simulations can be reconstructed")
    for name, digest in manifest["files"].items():
        path = (source / name).resolve()
        if source not in path.parents or sha(path) != digest:
            raise ValueError("Forward evidence was modified: " + name)
    cfg = json.loads((source/"design.json").read_text(encoding="utf-8"))
    native = json.loads((source/"native-kernels.json").read_text(encoding="utf-8"))
    return cfg, prepare(cfg, native)


@contextmanager
def native_cli_cancellation(token, outer_token=None):
    """Bind existing native CLI objects (including inspectors) to a run token."""
    from infrastructure.biogeo_rs.cli import BiogeoCLI
    from infrastructure.task_cancellation import terminate_process_tree
    clients = []
    stop = threading.Event()
    def watch_cancel():
        while not stop.wait(.1):
            if outer_token is not None and outer_token.event.is_set():
                token.cancel()
            if token.event.is_set():
                for client in list(clients):
                    client.cancel()
    monitor = threading.Thread(target=watch_cancel, daemon=True)
    monitor.start()
    original_factory = BiogeoCLI.current
    def tracked_factory():
        token.check()
        client = original_factory()
        clients.append(client)
        return client
    try:
        with patch.object(BiogeoCLI, "current", side_effect=tracked_factory):
            token.check()
            yield
    finally:
        stop.set()
        monitor.join()
        for client in clients:
            process = client._process
            if process is not None and process.poll() is None:
                client.cancel()
                terminate_process_tree(process)


def reconstruct(source, output, replicate, histories, threads, trait_model, token=None, parameter_mode="refit"):
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope
    outer_token = token
    if outer_token is not None:
        outer_token.check()
    token = CancellationToken()
    try:
        with cancellation_scope(token), native_cli_cancellation(token, outer_token):
            if parameter_mode == "refit":
                return _reconstruct(source, output, replicate, histories, threads, trait_model, token)
            return _reconstruct(source, output, replicate, histories, threads, trait_model, token, parameter_mode)
    finally:
        token.close()


def _reconstruct(source, output, replicate, histories, threads, trait_model, token, parameter_mode="refit"):
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from infrastructure.tree.tree_reader import TreeReader
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.weave.trait_sources import read_trait_histories
    from infrastructure.weave.history_sources import RustHistories
    from application.services.project_service import ProjectService
    from application.services.trait_history_service import TraitHistoryService
    from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
    from application.services.biogeo_rs_bsm_service import BiogeoRSBSMService
    from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.weave_statistics import compare_histories, summarize
    from domain.models.trait_history_config import TraitHistoryConfig
    from domain.models.weave_config import WeaveConfig
    cfg, prepared = inspect_forward(source)
    if parameter_mode not in ("known", "refit"):
        raise ValueError("Unknown reconstruction parameter mode")
    fixed_Q = None
    if parameter_mode == "known":
        from weave_baseline_protocol import constant_Q, fixed_geographic_table, validate_baseline
        validate_baseline(cfg, parameter_mode, "lower" if cfg["trait_multipliers"][1] < 1 else "upper")
        if trait_model != "ARD":
            raise ValueError("Known-Q baseline uses ARD with an explicitly fixed binary Q")
        fixed_Q = constant_Q(cfg)
    sample = source / ("sample-%06d" % replicate)
    output.mkdir(parents=True, exist_ok=False)
    history = json.loads((sample / "truth.json").read_text(encoding="utf-8"))
    report = dict(status="running", replicate=replicate, inference="descriptive_only",
        source=str(source), source_receipt_sha256=sha(source/"run.json"),
        replacement_policy="none; prespecified replicates including ineligible/failed fits are retained",
        histories_per_engine=histories, threads=threads, trait_model=trait_model,
        parameter_mode=parameter_mode, fixed_trait_Q=fixed_Q,
        reconstruction_root="equal", generative_root_range=cfg["root_range"],
        trait_reconstruction_root="equal", generative_root_trait=cfg["root_trait"],
        geographic_periods=len(cfg["periods"]),
        limitations=["No route-specific null calibration or power estimate.",
            "Uncoupled reconstruction models do not include the generative trait multiplier.",
            "The fitted geographic root prior is equal; the generative distribution is recorded separately."])
    save(output/"report.json", report)
    projects, project, active = ProjectService(), None, None
    try:
        if not history["eligibility"]["both_tip_traits"]:
            report.update(status="ineligible_monomorphic", reason="Current Mk reconstruction requires two observed tip states")
            save(output/"report.json", report)
            return report
        # The reconstruction project receives only the tree, observed tips and
        # explicit model settings. Neither engine receives truth.json.
        project = projects.create_with_inputs(output/"reconstruction project", [
            dict(source_path=str(source/"tree.nwk"), object_type="tree"),
            dict(source_path=str(sample/"traits.csv"), object_type="trait_dataset"),
            dict(source_path=str(sample/"ranges.tsv"), object_type="range_matrix")])
        tree_item = next(x for x in project.objects if x.object_type == "tree")
        tree_path = projects.verify_object_path(project, tree_item)
        tree = Tree(TreeReader().read_tree(str(tree_path)), format=1)
        matrices = {kind: CsvMatrixReader().read(str(projects.verify_object_path(project,
            next(x for x in project.objects if x.object_type == kind))))
            for kind in ("trait_dataset", "range_matrix")}
        def begin(method, config):
            nonlocal active
            active = projects.begin_analysis_run(project, method, [], requested_config=config)
            return active, projects.resolve_relative_path(project, active.run_directory)
        def register(run, path, kind, config_path=None):
            item = projects.register_result_object(project, run.run_id, object_type=kind, name=kind, result_path=path)
            projects.complete_analysis_run(project, run.run_id, generated_config_path=config_path)
            return item
        matrix_path = output/"dispersal.tsv"
        with matrix_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(["from"] + cfg["areas"])
            writer.writerows([a] + row for a,row in zip(cfg["areas"], cfg["periods"][0]["dispersal"]))
        geosvc = BiogeoRSSingleModelService()
        config = geosvc.default_config(len(cfg["areas"]))
        config.selected_model = cfg["model"][:-1]+"+J" if cfg["model"].endswith("J") else cfg["model"]
        config.include_null_range = False
        config.max_range_size = cfg["max_range_size"]
        config.root_prior = "equal"
        if len(cfg["periods"]) == 1:
            config.modifier_paths = dict(dispersal_multipliers=str(matrix_path))
        else:
            from infrastructure.biogeo_rs.visual_strata import FORMAT
            config.visual_strata = dict(format=FORMAT, areas=cfg["areas"], periods=[
                dict(oldest_age=p["older"], matrix=p["dispersal"]) for p in cfg["periods"]])
        config.optimization_max_iterations = 1000
        if parameter_mode == "known":
            config.parameter_tables[config.selected_model] = fixed_geographic_table(
                config.parameter_tables[config.selected_model], cfg)
        run, directory = begin("biogeo-rs", config.to_preset_dict())
        fit = geosvc.analyze(tree=tree, matrix=matrices["range_matrix"], source_tree_path=tree_path,
                            config=config, run_directory=directory,
                            **({"evaluate_only": True} if parameter_mode == "known" else {}))
        snapshot = BiogeographicResultSnapshotService().write(fit, directory/"result.json", project.root_path)
        register(run, snapshot, "reconstruction_result", fit.generated_config_path)
        artifact = directory/"biogeo-rs-single/result"
        if parameter_mode == "known":
            with (artifact/"resolved-parameters.tsv").open(encoding="utf-8-sig", newline="") as stream:
                stream.readline()
                parameters = {row["name"]: row for row in csv.DictReader(stream, delimiter="\t")}
            if any(float(parameters[k]["value"]) != cfg[k] for k in ("d", "e", "j")):
                raise ValueError("Fixed geographic rates changed in the effective engine result")
            report["fixed_geographic_rates"] = {k: float(parameters[k]["value"]) for k in ("d", "e", "j")}
        report["geographic_fit"] = fit.effective_parameters
        run, directory = begin("biogeo-rs Stochastic Histories", dict(samples=histories, seed=29, threads=threads))
        bsm = BiogeoRSBSMService().analyze(fitted_result=artifact, samples=histories, seed=29,
                                         threads=threads, run_directory=directory,
                                         **({"allow_fixed_evaluation": True} if parameter_mode == "known" else {}))
        y = register(run, bsm["metadata_path"], "biogeo_rs_bsm", bsm["request_path"])
        runner = PhytoolsRunner(ROOT/"engines/R/bin/Rscript.exe", ROOT/"engines/R/site-library")
        tconfig = TraitHistoryConfig(["value"], "value", model=trait_model, histories=histories,
                                    threads=threads, seed=37)
        run, directory = begin("Discrete Trait Histories", asdict(tconfig))
        options = {} if fixed_Q is None else {"fixed_Q": fixed_Q}
        trait = TraitHistoryService(runner).analyze(tree=tree, matrix=matrices["trait_dataset"], config=tconfig, directory=directory, **options)
        x = register(run, trait.path, "trait_history_set")
        service = WeaveAnalysisService(projects, runner.resolve_rscript_path, runner.resolve_site_library_path)
        wc = WeaveConfig(x.object_id, y.object_id, "1", histories, 43)
        run, directory = begin("PhyloWeave State x Event", asdict(wc))
        path = service.analyze(project, wc, directory)
        observed = service.read(path)
        result_item = register(run, path, "weave_result")
        tr = read_trait_histories(service.links, project, x.object_id)
        graph = service.links.graph([dict(id=k, label=r["label"], age=r["age"]) for k,r in tr.nodes.items()],
            [dict(id=k, parent=r["parent"], child=r["child"], length=r["length"]) for k,r in tr.edges.items()])
        audit = output/"geography-validation"
        audit.mkdir()
        geo = RustHistories(project, projects, service.links.bsm(project, y.object_id), audit)
        yh = dict(geo.histories())
        if geo.opportunity is None:
            raise ValueError("Pilot opportunity unavailable: " + geo.reason)
        xh = {}
        for sid in sorted(tr.samples):
            intervals = defaultdict(list)
            for row in tr.sample(sid)["intervals"]:
                label = tr.states[row["state"]]["label"]
                if label not in ("0", "1"):
                    raise ValueError("Unexpected reconstructed trait dictionary")
                intervals[graph.clades[graph.edges[str(row["edge"])]]].append(
                    dict(older=row["older_age"], younger=row["younger_age"], state=int(label)))
            xh[sid] = dict(intervals)
        xt, yt = truth_inputs(history)
        truth_omega = {i:p["omega"] for i,p in enumerate(prepared["periods"])}
        routes = {
            "truth_truth": [compare_histories(xt, yt, 1, truth_omega)],
            "reconstructed_trait_truth_geo": [compare_histories(v, yt, 1, truth_omega) for v in xh.values()],
            "truth_trait_reconstructed_geo": [compare_histories(xt, v, 1, geo.opportunity) for v in yh.values()],
            "reconstructed_both": [compare_histories(xh[r["trait_sample"]], yh[r["bsm_sample"]], 1,
                                                       geo.opportunity) for r in observed["history_pairs"]]}
        for actual, expected in zip(routes["reconstructed_both"], observed["history_pairs"]):
            if any(actual[k] != expected[k] for k in actual):
                raise AssertionError("Four-route adapter disagrees with production Weave")
        save(output/"four-routes.json", dict(inference="descriptive_only", routes={
            name:dict(pairs=rows, summary=summarize(rows)) for name,rows in routes.items()}))
        reopened = projects.open(project.root_path)
        if service.read(projects.verify_object_path(reopened, reopened.object_by_id(result_item.object_id))) != observed:
            raise AssertionError("Saved result changed on reopen")
        report.update(status="complete", project=str(project.root_path),
            production_result=str(path), route_pairs={name:len(rows) for name,rows in routes.items()})
    except BaseException as exc:
        token.cancel()
        cancelled = isinstance(exc, (KeyboardInterrupt, InterruptedError))
        message = str(exc) or ("Cancelled by user" if cancelled else type(exc).__name__)
        report.update(status="cancelled" if cancelled else "failed", error=message, traceback=traceback.format_exc())
        if project is not None and active is not None and active.status == "running":
            if cancelled:
                projects.cancel_analysis_run(project, active.run_id, message)
            else:
                projects.fail_analysis_run(project, active.run_id, message)
    save(output/"report.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forward", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--replicates", default="1,2,3", help="Prespecified IDs; failures/monomorphic datasets are not replaced")
    parser.add_argument("--histories", type=int, default=16)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--trait-model", choices=("ER", "SYM", "ARD"), default="ER")
    args = parser.parse_args()
    source, output = Path(args.forward).resolve(), Path(args.output).resolve()
    cfg, _ = inspect_forward(source)
    indices = [int(i) for i in args.replicates.split(",")]
    if (not indices or len(set(indices)) != len(indices) or min(indices) < 1
            or max(indices) > cfg["replicates"] or not 2 <= args.histories <= 10000
            or not 1 <= args.threads <= 64):
        parser.error("Invalid IDs, histories or threads")
    output.mkdir(parents=True, exist_ok=False)
    reports = []
    for i in indices:
        print("RECONSTRUCT replicate %d" % i, flush=True)
        report = reconstruct(source, output/("sample-%06d" % i), i, args.histories, args.threads, args.trait_model)
        reports.append(report)
        save(output/"pilot.json", dict(inference="not_calibrated", reports=reports))
        print(report["status"] + (": " + report["error"] if "error" in report else ""), flush=True)
        if report["status"] == "cancelled":
            return 130
    return int(any(r["status"] == "failed" for r in reports))


if __name__ == "__main__":
    sys.exit(main())
