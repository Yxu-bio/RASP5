"""Batch existing native engines, retaining normal project runs for every stage."""
from concurrent.futures import FIRST_COMPLETED, wait
from copy import deepcopy
from dataclasses import asdict
import csv
import math
import os
from pathlib import Path
import random
from threading import RLock

from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from application.services.biogeo_rs_bsm_service import BiogeoRSBSMService
from application.services.biogeo_rs_source_service import BiogeoRSSourceService
from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
from application.services.regional_assembly_service import RegionalAssemblyService, write_json, digest
from application.services.range_input_detection import detect_range_input
from domain.models.biogeo_rs_config import BiogeoRSConfig
from domain.models.regional_assembly_config import RegionalAssemblyConfig
from domain.models.state_matrix import StateMatrix
from infrastructure.biogeo_rs.input_settings import parse_engine_tree
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.tree_reader import TreeReader
from infrastructure.task_cancellation import CancellableThreadPoolExecutor, check_cancelled


def range_matrix(path, columns=None):
    service = BiogeoRSSingleModelService()
    builder = service.inputs.dataset_builder
    matrix = CsvMatrixReader().read(str(path))
    if columns:
        if not isinstance(columns, list) or len(set(columns)) != len(columns) or not set(columns) <= set(matrix.state_columns):
            raise ValueError("Invalid selected distribution columns.")
        matrix.state_columns = list(columns)
    profile = detect_range_input(matrix, builder)
    if profile["mode"] == "encoded":
        rows, areas = builder._collect_encoded_rows(matrix.rows, profile["source_columns"])
    else:
        areas = profile["source_columns"]
        rows = builder._collect_binary_rows(matrix.rows, areas)
    matrix = StateMatrix([str(i+1) for i in range(len(rows))], [r[0] for r in rows], list(areas),
        [dict({"ID": str(i+1), "Name": name}, **dict(zip(areas, bits))) for i, (name, bits) in enumerate(rows)], str(path))
    return matrix, profile


def selected_trees(path, burnin, thin, count, seed):
    if any(type(v) is not int for v in (burnin, thin, count)) or burnin < 0 or thin < 1 or count < 0:
        raise ValueError("Tree selection needs non-negative burn-in/count and positive thinning.")
    reader = TreeReader()
    with Path(path).open(encoding="utf-8-sig") as stream:
        nexus = stream.read(4096).lstrip().upper().startswith("#NEXUS")
    if nexus:
        records = [(i, e.translated_tree_text) for i, e in enumerate(reader.read_tree_collection(str(path)).entries, 1)]
    else:
        with Path(path).open(encoding="utf-8-sig") as stream:
            records = list(enumerate(reader._iter_newick_records(stream), 1))
    records = records[burnin::thin]
    if count and count > len(records):
        raise ValueError("Requested more trees than remain after burn-in and thinning.")
    if count:
        records = sorted(random.Random(seed).sample(records, count))
    if not records or len(records) > 10000:
        raise ValueError("Select 1-10000 dated trees per clade.")
    return records


class RegionalBatchService:
    def __init__(self, projects):
        self.projects = projects
        self.lock = RLock()

    @staticmethod
    def freeze_models(jobs, root):
        """Snapshot external settings once per clade before parallel jobs begin."""
        models, records = {}, []
        adapter = BiogeoRSSingleModelService().inputs
        for job in jobs:
            clade = job["row"]["clade"]
            if clade not in models:
                model = deepcopy(job["model"])
                if set(model.modifier_paths) - set(adapter.MODIFIERS):
                    raise ValueError("Unknown geographic modifier in batch settings.")
                destination = root/"batch-inputs"/("clade-%s" % (len(models)+1))
                destination.mkdir(parents=True)
                for name, source in model.modifier_paths.items():
                    if not source:
                        continue
                    source = Path(source).resolve()
                    originals = {source}
                    if name == "dispersal_strata":
                        with source.open(encoding="utf-8-sig", newline="") as stream:
                            rows = csv.DictReader((line for line in stream if line.strip() and not line.lstrip().startswith("#")), delimiter="\t")
                            for row in rows:
                                for field in ("matrix", "distance_matrix", "environment_distance_matrix", "area_sizes", "areas_allowed", "areas_adjacency", "allowed_ranges"):
                                    dependency = str(row.get(field, "")).strip()
                                    if dependency and dependency.lower() not in ("-", "none"):
                                        originals.add((source.parent/dependency).resolve())
                    hashes = {path: digest(path) for path in originals}
                    target = adapter._copy_modifier(name, source, destination)
                    if any(digest(path) != sha for path, sha in hashes.items()):
                        raise ValueError("A geographic input changed while being copied.")
                    for path, sha in hashes.items():
                        staged = target if path == source else target.parent/path.name
                        staged_sha = digest(staged)
                        if path != source and staged_sha != sha:
                            raise ValueError("A staged geographic dependency differs from its source.")
                        records.append(dict(clade=clade, original_path=str(path), original_sha256=sha,
                            staged_path=staged.relative_to(root).as_posix(), staged_sha256=staged_sha))
                    model.modifier_paths[name] = str(target)
                models[clade] = model
            job["model"] = deepcopy(models[clade])
        write_json(root/"batch-effective-models.json", dict(models={k: asdict(v) for k,v in models.items()}, inputs=records))

    def prepare(self, project, config):
        required = {"clades", "regions", "bin_width", "max_age", "replicates", "seed", "histories_per_tree", "workers", "cores"}
        if set(config) != required or not isinstance(config["clades"], list) or not config["clades"]:
            raise ValueError("Unknown or incomplete regional batch settings.")
        for key in ("workers", "cores", "histories_per_tree"):
            if type(config[key]) is not int or not 1 <= config[key] <= (100000 if key == "histories_per_tree" else 256):
                raise ValueError("Invalid batch control: " + key)
        jobs, taxa_by_clade, mock_sources = [], {}, []
        for row in config["clades"]:
            expected = {"clade", "group", "tree_object_id", "matrix_object_id", "columns", "area_mapping", "ma_per_unit", "burnin", "thin", "tree_count", "model_config"}
            if not expected <= set(row) or set(row)-expected-{"present_day_tolerance_ma"} or not row["clade"].strip() or row["clade"] in taxa_by_clade:
                raise ValueError("Each batch row needs one distinct clade and complete settings.")
            tree_item = project.object_by_id(row["tree_object_id"])
            matrix_item = project.object_by_id(row["matrix_object_id"])
            if tree_item is None or tree_item.object_type not in ("tree", "tree_set") or matrix_item is None or matrix_item.object_type != "range_matrix":
                raise ValueError("Select project trees and a distribution matrix for every clade.")
            tree_path = self.projects.verify_object_path(project, tree_item)
            from domain.services.tree_branch_scale import require_time_tree, check_regional_units
            unit = tree_item.metadata.get("branch_unit", "unknown")
            rescaled = bool(row["model_config"].get("root_age"))
            check_regional_units({"unknown" if rescaled and unit in ("Ma", "years") else unit}, row["ma_per_unit"])
            matrix, profile = range_matrix(self.projects.verify_object_path(project, matrix_item), row["columns"])
            model = BiogeoRSConfig(**row["model_config"])
            model.validate()
            if set(row["area_mapping"]) != set(matrix.state_columns):
                raise ValueError("Shared-area mapping must cover every native area: " + row["clade"])
            records = selected_trees(tree_path, row["burnin"], row["thin"], row["tree_count"], config["seed"])
            if config["histories_per_tree"] < math.ceil(config["replicates"]/len(records)):
                raise ValueError("Too few histories per tree for the requested joint repetitions: " + row["clade"])
            taxa = set(matrix.taxa_names)
            if any(taxa & old for old in taxa_by_clade.values()):
                raise ValueError("Different batch clades overlap in taxa.")
            taxa_by_clade[row["clade"]] = taxa
            for tree_index, text in records:
                check_cancelled()
                tree = parse_engine_tree(text)
                require_time_tree(unit, tree, confirmed=True)
                if set(tree.get_leaf_names()) != taxa or len(tree) != len(taxa):
                    raise ValueError("Tree/matrix taxa differ in %s, tree %s." % (row["clade"], tree_index))
                job = dict(index=len(jobs)+1, row=deepcopy(row), tree_index=tree_index, text=text,
                           matrix=matrix, profile=profile, model=deepcopy(model))
                jobs.append(job)
                mock_sources.append(dict(object_id="job-%s" % job["index"], clade=row["clade"], group=row["group"],
                                         area_mapping=row["area_mapping"], ma_per_unit=row["ma_per_unit"], weight=1.))
                if "present_day_tolerance_ma" in row:
                    mock_sources[-1]["present_day_tolerance_ma"] = row["present_day_tolerance_ma"]
        if len(jobs) > 10000:
            raise ValueError("More than 10000 selected trees across clades.")
        RegionalAssemblyConfig(sources=mock_sources, regions=config["regions"], bin_width=config["bin_width"],
            max_age=config["max_age"], replicates=config["replicates"], seed=config["seed"]).validate()
        return jobs

    def analyze(self, project, parent_run_id, config, progress=None):
        projects = self.projects
        parent = project.run_by_id(parent_run_id)
        root = projects.resolve_relative_path(project, parent.run_directory)
        write_json(root/"batch-request.json", dict(format="rasp5-regional-batch-v1", **config))
        jobs = self.prepare(project, config)
        self.freeze_models(jobs, root)
        for job in jobs:
            check_cancelled()
            tree_path = Path(project.root_path)/"data/trees"/("%s-tree-%s.nwk" % (parent_run_id, job["index"]))
            tree_path.write_text(job["text"], encoding="utf-8")
            tree_item = projects.import_data_object(project, tree_path, "tree",
                name="%s | selected tree %s" % (job["row"]["clade"], job["tree_index"]),
                metadata=dict(source_tree_object_id=job["row"]["tree_object_id"],
                              source_tree_index=job["tree_index"], regional_batch_run_id=parent_run_id))
            job["selected_tree_object_id"] = tree_item.object_id
        workers = min(config["workers"], config["cores"], len(jobs), os.cpu_count() or 1)
        per_tree = max(1, min(256, config["cores"]//workers))
        records = [dict(index=j["index"], clade=j["row"]["clade"], tree_index=j["tree_index"],
                        status="pending", runs=[]) for j in jobs]
        manifest = dict(format="rasp5-regional-batch-v1", status="running", backend="biogeo-rs",
                        workers=workers, threads_per_history_job=per_tree, jobs=records)
        def persist():
            target = root/"batch-progress.json"
            pending = root/"batch-progress.pending.json"
            write_json(pending, manifest)
            pending.replace(str(target))
        completed = [0]
        def stage(job, method, input_ids, settings, execute, register):
            record = records[job["index"]-1]
            run, directory = None, None
            try:
                with self.lock:
                    check_cancelled()
                    try:
                        run = projects.begin_analysis_run(project, method, input_ids,
                            requested_config=dict(settings, regional_batch_run_id=parent_run_id,
                                                  regional_batch_job_index=job["index"]))
                    except BaseException:
                        # begin_analysis_run can append the record before saving fails.
                        run = next((r for r in reversed(project.runs)
                            if r.requested_config.get("regional_batch_run_id") == parent_run_id
                            and r.requested_config.get("regional_batch_job_index") == job["index"]
                            and r.method == method), None)
                        raise
                    directory = projects.resolve_relative_path(project, run.run_directory)
                    record["runs"].append(run.run_id)
                    record.update(status="running", stage=method)
                    persist()
                result = execute(directory)
                check_cancelled()
                with self.lock:
                    previous, active, state = list(project.objects), deepcopy(project.active_object_ids), deepcopy(vars(run))
                    try:
                        item, effective, request, logs, engine = register(run, directory, result)
                        projects.complete_analysis_run(project, run.run_id, effective_parameters=effective,
                            generated_config_path=request, log_paths=logs, engine=engine)
                    except BaseException:
                        project.objects[:], project.active_object_ids = previous, active
                        vars(run).clear()
                        vars(run).update(state)
                        raise
                    completed[0] += 1
                    if progress:
                        progress(completed[0], len(jobs)*3+1, "%s | tree %s | %s saved" % (job["row"]["clade"], job["tree_index"], method))
                    persist()
                return item, result
            except BaseException as exc:
                with self.lock:
                    status = "cancelled" if isinstance(exc, InterruptedError) else "failed"
                    record.update(status=status, error=str(exc))
                    if run is not None:
                        if run.run_id not in record["runs"]:
                            record["runs"].append(run.run_id)
                        end = projects.cancel_analysis_run if status == "cancelled" else projects.fail_analysis_run
                        try:
                            end(project, run.run_id, str(exc), log_paths=list(directory.rglob("*.log")) if directory else [])
                        except Exception as save_error:
                            run.status, run.error_message = status, str(exc)
                            record["error"] += "\nCould not save child status: " + str(save_error)
                    try:
                        persist()
                    except OSError:
                        pass
                raise
        def run_job(job):
            row = job["row"]
            single = BiogeoRSSingleModelService()
            label = "%s | tree %s" % (row["clade"], job["tree_index"])
            def fit(directory):
                source = directory/"selected-tree.nwk"
                source.write_text(job["text"], encoding="utf-8")
                return single.analyze(tree=parse_engine_tree(job["text"]), matrix=job["matrix"],
                    source_tree_path=source, config=job["model"], run_directory=directory)
            def register_fit(run, directory, result):
                snapshot = BiogeographicResultSnapshotService().write(result, directory/"result.json", project.root_path)
                item = projects.register_result_object(project, run.run_id, object_type="reconstruction_result", name=label+" | "+job["model"].selected_model,
                    result_path=snapshot, metadata=dict(method="biogeo-rs", source_model=job["model"].selected_model,
                                                       area_names=result.area_order, snapshot_format=BiogeographicResultSnapshotService.FORMAT))
                return item, result.effective_parameters, result.generated_config_path, result.log_paths, result.effective_parameters
            fitted_item, fitted = stage(job, "biogeo-rs", [job["selected_tree_object_id"], row["matrix_object_id"]],
                dict(asdict(job["model"]), input_profile=job["profile"], selected_tree_index=job["tree_index"]), fit, register_fit)
            fit_path = Path(fitted.model_statistics["artifact_path"])
            seed = (config["seed"]+job["index"]) % 2147483647
            def bsm(directory):
                return BiogeoRSBSMService().analyze(fitted_result=fit_path, samples=config["histories_per_tree"],
                    seed=seed, threads=str(per_tree), run_directory=directory)
            def register_bsm(run, directory, result):
                item = projects.register_result_object(project, run.run_id, object_type="biogeo_rs_bsm", name=label+" | histories",
                    result_path=result["metadata_path"], metadata=dict(backend="biogeo-rs", source_object_id=fitted_item.object_id,
                    source_model=job["model"].selected_model, completed_samples=result["completed_samples"], result_format=result["result_format"]))
                return item, dict(samples=result["completed_samples"], seed=seed, threads=per_tree), result["request_path"], result["log_paths"], dict(backend="biogeo-rs", version=result["engine_version"], sha256=result["exe_sha256"])
            bsm_item, histories = stage(job, "biogeo-rs BSM", [fitted_item.object_id],
                dict(source_model=job["model"].selected_model, samples=config["histories_per_tree"], seed=seed, threads=per_tree), bsm, register_bsm)
            def sources(directory):
                return BiogeoRSSourceService().analyze(fitted_result=projects.relative_path(project, fit_path),
                    bsm_result=projects.relative_path(project, Path(histories["metadata_path"]).parent), project_root=project.root_path,
                    threads=str(per_tree), run_directory=projects.relative_path(project, directory), allocation_mode="probabilities")
            def register_sources(run, directory, result):
                item = projects.register_result_object(project, run.run_id, object_type="biogeo_rs_sources", name=label+" | route probabilities",
                    result_path=result["metadata_path"], metadata=dict(backend="biogeo-rs", source_bsm_object_id=bsm_item.object_id,
                    allocation_mode="probabilities", completed_samples=result["completed_samples"], events=result["events"],
                    undetermined_events=result["undetermined_events"], route_rows=result["route_rows"]))
                return item, dict(result["reader"].metadata), result["request_path"], result["log_paths"], dict(backend="biogeo-rs", version=result["engine_version"], sha256=result["exe_sha256"])
            source_item, _ = stage(job, "biogeo-rs Sources", [bsm_item.object_id], dict(threads=per_tree, allocation_mode="probabilities"), sources, register_sources)
            with self.lock:
                records[job["index"]-1].update(status="completed", source_object_id=source_item.object_id)
                persist()
            selected = dict(object_id=source_item.object_id, clade=row["clade"], group=row["group"],
                            area_mapping=row["area_mapping"], ma_per_unit=row["ma_per_unit"], weight=1.)
            if "present_day_tolerance_ma" in row:
                selected["present_day_tolerance_ma"] = row["present_day_tolerance_ma"]
            return selected
        selected, failures = {}, []
        try:
            persist()
            with CancellableThreadPoolExecutor(max_workers=workers) as executor:
                pending, next_job = {}, 0
                while next_job < len(jobs) or pending:
                    check_cancelled()
                    while next_job < len(jobs) and len(pending) < workers and not failures:
                        job = jobs[next_job]
                        pending[executor.submit(run_job, job)] = job["index"]
                        next_job += 1
                    if not pending:
                        break
                    done, _ = wait(pending, timeout=.2, return_when=FIRST_COMPLETED)
                    for future in done:
                        index = pending.pop(future)
                        try:
                            selected[index] = future.result()
                        except InterruptedError:
                            raise
                        except Exception as exc:
                            failures.append("Tree job %s: %s" % (index, exc))
            check_cancelled()
            if failures:
                raise RuntimeError("Batch stopped without a pooled result. Completed fits/histories remain available.\n"+"\n".join(failures))
            cfg = RegionalAssemblyConfig(sources=[selected[i] for i in sorted(selected)], regions=config["regions"],
                bin_width=config["bin_width"], max_age=config["max_age"], replicates=config["replicates"], seed=config["seed"])
            parent.input_object_ids.extend(s["object_id"] for s in cfg.sources if s["object_id"] not in parent.input_object_ids)
            projects.save(project)
            path = RegionalAssemblyService(projects).analyze(project, cfg, root/"assembly",
                lambda d,t,m: progress(len(jobs)*300+int(100*d/max(1,t)), len(jobs)*300+100, m) if progress else None)
            manifest["status"] = "completed"
            persist()
            return path
        except BaseException as exc:
            manifest.update(status="cancelled" if isinstance(exc, InterruptedError) else "failed", error=str(exc))
            for record in records:
                if record["status"] in ("pending", "running"):
                    record["status"] = "cancelled" if isinstance(exc, InterruptedError) else "not_run"
            persist()
            raise
