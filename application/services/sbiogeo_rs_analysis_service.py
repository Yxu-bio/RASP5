"""Tree-set biogeo-rs fits using RASP's existing exact-clade aggregation."""
import json
import os
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from copy import deepcopy
from pathlib import Path
from threading import Event, Lock

from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from application.services.sbgb_analysis_service import SBGBAnalysisService
from domain.models.biogeobears_result import BioGeoBEARSNodeResult, BioGeoBEARSResult
from infrastructure.biogeo_rs.cli import BiogeoCLI
from infrastructure.biogeo_rs.input_settings import SCALED_TREE_FORMAT, stage_tree, write_engine_tree, parse_engine_tree


class SBiogeoRSAnalysisService(SBGBAnalysisService):
    ANALYSIS_LABEL = "S-biogeo-rs"

    def __init__(self, single_service=None):
        super().__init__(None)
        self.single_service = single_service or BiogeoRSSingleModelService()
        self.cli = self.single_service.cli
        self._cancelled = Event()
        self._lock = Lock()
        self._active = set()

    @property
    def cancel_requested(self):
        return self._cancelled.is_set()

    def reset_cancel(self):
        with self._lock:
            if self._active:
                raise RuntimeError("A tree-set analysis is still running.")
            self._cancelled.clear()
            self.cli.reset_cancel()

    def cancel(self):
        with self._lock:
            self._cancelled.set()
            self.cli.cancel()
            for cli in self._active:
                cli.cancel()

    def _check_cancel(self):
        if self.cancel_requested:
            raise InterruptedError("S-biogeo-rs cancelled; completed per-tree files were retained.")

    @staticmethod
    def _write_manifest(path, payload):
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)

    def _fit_tree(self, index, entry, matrix, config, root, taxa):
        cli = BiogeoCLI(self.cli.executable, allow_development=self.cli.allow_development)
        with self._lock:
            self._check_cancel()
            self._active.add(cli)
        try:
            tree = self._extract_tree(entry)
            self._validate_tree_taxa(tree, taxa, "tree %s" % index)
            directory = root / "trees" / ("tree_%06d" % index)
            directory.mkdir(parents=True)
            # Preserve omitted branches and Nexus translation rather than ETE's implicit defaults.
            text = str(getattr(entry, "translated_tree_text", "") or "")
            if not text:
                text = write_engine_tree(tree, preserve_missing=True)
            source = directory / "source.tre"
            source.write_text(text, encoding="utf-8")
            return BiogeoRSSingleModelService(cli).analyze(
                tree=tree, matrix=matrix, source_tree_path=source, config=deepcopy(config),
                run_directory=directory)
        finally:
            with self._lock:
                self._active.discard(cli)

    def analyze(self, *, reference_tree, matrix, tree_entries, config, run_directory,
                progress_callback=None):
        entries = list(tree_entries or [])
        if not entries or reference_tree is None or matrix is None:
            raise ValueError("S-biogeo-rs requires a reference tree, range matrix and sampled trees.")
        config.validate()
        from domain.services.tree_branch_scale import validate_time_series
        validate_time_series(config, reference_tree, entries, self._extract_tree)
        self._check_cancel()
        taxa_order, taxa, indices = self._build_global_taxon_order(matrix)
        self._validate_tree_taxa(reference_tree, taxa, "reference tree")
        root = Path(run_directory).resolve() / "biogeo-rs-series"
        root.mkdir(parents=True)
        manifest_path = root / "series-request.json"
        records = [{"tree_index": i, "tree_name": str(getattr(entry, "tree_name", "") or i),
                    "status": "not_started", "directory": "trees/tree_%06d" % i}
                   for i, entry in enumerate(entries, 1)]
        workers = min(config.parallel_trees, len(entries), os.cpu_count() or 1)
        manifest = {"format": "rasp5-biogeo-rs-tree-set-v1", "status": "running",
                    "requested_config": config.to_preset_dict(), "parallel_trees": workers,
                    "aggregation": "exact_clade_conditional_mean", "trees": records}
        self._write_manifest(manifest_path, manifest)
        try:
            execution_config = deepcopy(config)
            if config.root_age:
                # The display reference is scaled too; every sampled tree is staged independently.
                reference_inputs = root / "reference-inputs"
                reference_inputs.mkdir()
                source_reference = root / "reference-source.nwk"
                source_reference.write_text(write_engine_tree(reference_tree, preserve_missing=True), encoding="utf-8")
                staged_reference, _ = stage_tree(source_reference, reference_inputs, config)
                reference_tree = parse_engine_tree(staged_reference.read_text(encoding="utf-8"))
            if config.modifier_paths:
                frozen = root / "frozen-modifiers"
                frozen.mkdir()
                for field in self.single_service.inputs.MODIFIERS:
                    if config.modifier_paths.get(field):
                        execution_config.modifier_paths[field] = str(
                            self.single_service.inputs._copy_modifier(
                                field, config.modifier_paths[field], frozen))
            info, digest = self.cli.handshake()
            manifest.update(engine_version=info["engine_version"], exe_sha256=digest)
            self._write_manifest(manifest_path, manifest)
            result = self._new_result(reference_tree, config, len(entries), workers, root, info, digest)
            if config.root_age:
                result.model_statistics["tree_preparation_format"] = SCALED_TREE_FORMAT
            reference_clades = {row["node_key"]: row for row in
                                self._build_reference_nodes(reference_tree, taxa, indices)}
            for key, row in reference_clades.items():
                result.reference_node_ids[key] = str(row["display_id"])
                result.node_results[key] = BioGeoBEARSNodeResult(
                    node_key=key, display_node_id=str(row["display_id"]),
                    supporting_tree_count=0, total_tree_count=0,
                    raw_method_payload={"state_percent_sums": {}})
            sums = defaultdict(float)
            pending = {}
            next_index = 0
            done = 0
            with ThreadPoolExecutor(max_workers=workers) as executor:
                while next_index < len(entries) or pending:
                    while next_index < len(entries) and len(pending) < workers and not self.cancel_requested:
                        record = records[next_index]
                        record["status"] = "running"
                        future = executor.submit(self._fit_tree, next_index + 1, entries[next_index],
                                                 matrix, execution_config, root, taxa)
                        pending[future] = record
                        next_index += 1
                    self._write_manifest(manifest_path, manifest)
                    if not pending:
                        break
                    completed, _ = wait(pending, return_when=FIRST_COMPLETED)
                    for future in sorted(completed, key=lambda f: pending[f]["tree_index"]):
                        record = pending.pop(future)
                        try:
                            per_tree = future.result()
                            self._check_cancel()
                            self._accumulate_tree(result, per_tree.reference_tree, per_tree,
                                                  reference_clades, sums)
                            result.effective_tree_count += 1
                            result.per_tree_result_paths.append(per_tree.generated_config_path)
                            artifact = str(per_tree.model_statistics["artifact_path"])
                            result.per_tree_engine_result_paths.append(artifact)
                            record.update(status="complete", optimization_converged=True,
                                          lnL=per_tree.effective_parameters["lnL"],
                                          optimization_starts=per_tree.model_statistics.get("optimization_starts", []),
                                          artifact=str(Path(artifact).relative_to(root).as_posix()))
                        except InterruptedError as exc:
                            record.update(status="cancelled", error=str(exc))
                            self.cancel()
                        except Exception as exc:
                            record.update(status="failed", error=str(exc))
                            message = "Tree %s (%s): %s" % (
                                record["tree_index"], record["tree_name"], exc)
                            result.tree_failure_reasons.append(message)
                            result.parse_warnings.append(message)
                        done += 1
                        self._write_manifest(manifest_path, manifest)
                        if progress_callback is not None:
                            progress_callback(done, len(entries), "S-biogeo-rs: %s/%s trees; %s eligible" %
                                              (done, len(entries), result.effective_tree_count))
            self._check_cancel()
            if not result.effective_tree_count:
                raise RuntimeError("No eligible S-biogeo-rs tree fits. " +
                                   " ".join(result.tree_failure_reasons[:5]))
            result.failed_tree_count = len(entries) - result.effective_tree_count
            self._finalize_node_results(result, result.effective_tree_count, sums,
                                        area_order=list(matrix.state_columns))
            result.unmatched_clade_count = sum(n.unmatched_tree_count for n in result.node_results.values())
            result.model_statistics.update(
                per_tree_fits=records, input_tree_count=len(entries),
                effective_tree_count=result.effective_tree_count,
                failed_tree_count=result.failed_tree_count,
                zero_contribution_tree_count=result.unmatched_tree_count,
                unmatched_clade_observation_count=result.unmatched_clade_count)
            result.config_path = str(manifest_path)
            result.generated_config_path = str(manifest_path)
            result.requested_config = config.to_preset_dict()
            result.engine_paths = {"biogeo_cli": str(self.cli.executable)}
            result.analysis_log_path = str(self._write_analysis_log(
                run_dir=root, result=result, taxa_order=taxa_order, matrix=matrix,
                reference_numeric_newick=self._build_numeric_newick(reference_tree, taxa) + ";"))
            result.log_paths = [result.analysis_log_path] + [str(p) for p in root.rglob("*.log")]
            manifest["status"] = "complete_with_failures" if result.failed_tree_count else "complete"
            self._write_manifest(manifest_path, manifest)
            return result
        except BaseException as exc:
            self.cancel()
            manifest["status"] = "cancelled" if isinstance(exc, InterruptedError) else "failed"
            manifest["error"] = str(exc)
            self._write_manifest(manifest_path, manifest)
            raise

    @staticmethod
    def _new_result(reference_tree, config, count, workers, root, info, digest):
        result = BioGeoBEARSResult(reference_tree=reference_tree)
        result.model_name = "S-biogeo-rs " + config.selected_model
        result.input_tree_count = count
        result.effective_tree_count = 0
        result.run_dir = str(root)
        result.run_directory = str(root.parent)
        result.per_tree_result_paths = []
        result.per_tree_engine_result_paths = []
        result.result_note = (
            "biogeo-rs per-tree fitted ancestral probabilities; equal-weight means conditional "
            "on the exact reference clade being present among eligible trees. Failed or "
            "non-converged fits are excluded. This aggregate is not a single fitted model or BSM input.")
        result.config = config
        result.model_statistics = {
            "backend": "biogeo-rs", "engine_version": info["engine_version"], "exe_sha256": digest,
            "model_name": config.selected_model, "max_range_size": config.max_range_size,
            "include_null_range": config.include_null_range, "root_prior": config.root_prior,
            "root_age": config.root_age, "range_constraints": config.range_constraints,
            "aggregation_mode": "exact_clade_conditional_mean", "posterior_location": "branch_top_at_node",
            "requested_threads": config.parallel_trees, "threads": workers, "per_tree_cores": 1}
        return result
