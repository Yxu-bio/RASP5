import copy
import csv
import math
import os
import threading
from collections import defaultdict
from concurrent.futures import as_completed
from pathlib import Path

from domain.models.continuous_trait_result import ContinuousTraitNodeResult
from infrastructure.run_provenance import write_run_provenance
from infrastructure.task_cancellation import (
    AnalysisCancelled, CancellableThreadPoolExecutor, check_cancelled,
)


class SBayesTraitsContinuousService:
    """Native two-stage jobs per tree, with an equal-tree exact-clade posterior mixture."""

    def __init__(self, single_tree_service):
        self.service = single_tree_service

    def analyze(self, *, reference_tree, matrix, config, tree_entries, run_name, progress_callback=None):
        config.validate()
        entries = self.service.dataset_builder._select_tree_entries(reference_tree, tree_entries, config)
        directory = self.service.work_root / run_name
        if (directory / "per_tree").exists():
            raise FileExistsError("S-BayesTraits requires a new run directory: %s" % directory)
        files = self.service.dataset_builder.build(
            reference_tree=reference_tree, matrix=matrix, config=config, tree_entries=tree_entries,
            output_dir=self.service.work_root, run_name=run_name)
        workers = min(config.threads, len(entries), os.cpu_count() or 1)
        exe = self.service.runner.resolve_executable_path()
        version = self.service.runner.detect_version(exe)
        runtime = files.extra_metadata
        runtime.update(execution_mode="per_tree_two_stage", aggregation="equal_tree_posterior_mixture",
                       node_matching="exact_clade", threads=workers, status="running",
                       engine_reported_version=version,
                       seed_strategy="positive base seed + tree index - 1, wrapped to 1..2147483647; 0 is native automatic",
                       per_tree_runs=[])
        self.service.dataset_builder._write_manifest(files)
        write_run_provenance(directory, analysis="S-BayesTraits Continuous ASR",
            engine_paths={"bayestraits_executable": exe},
            extra={"engine_reported_version": version, "threads": workers,
                   "input_tree_count": len(entries), "aggregation": runtime["aggregation"]})
        child_service = copy.copy(self.service)
        child_service.work_root = directory / "per_tree"
        child_service.runner = copy.copy(self.service.runner)
        child_service.runner.set_executable_path(exe)
        reference_keys = {r["clade_key"] for r in files.node_records}
        stages = [0] * len(entries)
        lock = threading.Lock()
        runs = []

        def stage_progress(index, done, total, message):
            with lock:
                stages[index - 1] = done
                if progress_callback:
                    progress_callback(sum(stages), 2 * len(entries) + 1,
                        "S-BayesTraits tree %s/%s: %s" % (index, len(entries), message))

        def run_tree(index, tree):
            check_cancelled()
            tree_config = copy.deepcopy(config)
            tree_config.use_tree_collection = False
            tree_config.threads = 1
            if config.random_seed:
                tree_config.random_seed = ((config.random_seed + index - 2) % 2147483647) + 1
            name = "tree_%04d" % index
            item = {"tree_index": index, "run_directory": "per_tree/" + name,
                    "requested_seed": tree_config.random_seed, "status": "failed", "error": ""}
            try:
                result = child_service.analyze(reference_tree=tree, matrix=matrix, config=tree_config,
                    run_name=name, progress_callback=lambda d, t, m: stage_progress(index, d, t, m))
                check_cancelled()
                # Keep only the clades needed by the reference view; native logs retain all nodes.
                result.node_results = {k: n for k, n in result.node_results.items() if k in reference_keys}
                item["status"] = "completed"
                item["node_count"] = len(result.node_results)
                return item, result
            except Exception as exc:
                check_cancelled()
                item["error"] = str(exc)
                return item, None

        try:
            with CancellableThreadPoolExecutor(max_workers=workers) as executor:
                futures = [executor.submit(run_tree, i, tree) for i, tree in enumerate(entries, 1)]
                for future in as_completed(futures):
                    check_cancelled()
                    item, result = future.result()
                    runs.append((item, result))
                    runtime["per_tree_runs"] = sorted([r[0] for r in runs], key=lambda r: r["tree_index"])
                    self.service.dataset_builder._write_manifest(files)
                    stage_progress(item["tree_index"], 2, 2, item["status"])
            check_cancelled()
            runs.sort(key=lambda r: r[0]["tree_index"])
            result = self._aggregate(reference_tree, config, files, runs, workers)
            check_cancelled()
            runtime["status"] = "completed"
            self.service.dataset_builder._write_manifest(files)
            if progress_callback:
                progress_callback(2 * len(entries) + 1, 2 * len(entries) + 1, "Posterior mixture saved")
            return result
        except Exception as exc:
            runtime["status"] = "cancelled" if isinstance(exc, AnalysisCancelled) else "failed"
            runtime["error"] = str(exc)
            self.service.dataset_builder._write_manifest(files)
            raise

    def _aggregate(self, reference_tree, config, files, runs, workers):
        successful = [(item, result) for item, result in runs if result is not None]
        if not successful:
            details = "\n".join("Tree %s: %s" % (item["tree_index"], item["error"]) for item, _ in runs)
            raise RuntimeError("S-BayesTraits continuous reconstruction failed for every selected tree.\n" + details)
        parser = self.service.output_parser
        result = copy.copy(successful[0][1])
        result.reference_tree = reference_tree
        result.config = config
        result.model_name = "S-BayesTraits Continuous ASR"
        result.input_tree_count = files.tree_count
        result.effective_tree_count = len(successful)
        result.parse_warnings = ["Tree %s failed: %s" % (item["tree_index"], item["error"])
                                 for item, node_result in runs if node_result is None]
        result.node_results, result.reference_node_ids = {}, {}
        result.analysis_node_values, result.original_node_values, result.plot_node_values = {}, {}, {}
        by_clade = defaultdict(list)
        for item, tree_result in successful:
            for warning in tree_result.parse_warnings:
                result.parse_warnings.append("Tree %s: %s" % (item["tree_index"], warning))
            for key, node in tree_result.node_results.items():
                by_clade[key].append((item, node))
        for record in files.node_records:
            check_cancelled()
            key = record["clade_key"]
            nodes = by_clade.get(key, [])
            if not nodes:
                result.parse_warnings.append("Reference node %s has no successful tree with its exact clade; no estimate is displayed."
                                             % record["display_node_id"])
                continue
            blocks = [list(node.raw_samples) for _, node in nodes]
            summary = self._mixture_summary(blocks)
            originals = [parser._back_transform_continuous_samples(block, result.trait_transform) for block in blocks]
            if any(len(a) != len(b) for a, b in zip(blocks, originals)):
                raise ValueError("S-BayesTraits node %s has samples that cannot be represented on the original scale."
                                 % record["display_node_id"])
            original = self._mixture_summary(originals)
            samples = [v for block in blocks for v in block]
            payload = dict(nodes[0][1].raw_method_payload)
            payload.update(tree_set=True, aggregation="equal_tree_posterior_mixture",
                supporting_tree_count=len(nodes), total_tree_count=files.tree_count,
                effective_tree_count=len(successful), unavailable_tree_count=files.tree_count - len(nodes),
                terminal_span=record["terminal_span"], sample_count=len(samples))
            for prefix, values in (("analysis", summary), ("original", original),
                                   ("display", original if result.trait_display_scale == "original" else summary)):
                for name in ("mean", "median", "lower95", "upper95"):
                    payload[prefix + "_" + name] = values[name]
            payload.update({name: summary[name] for name in ("mean", "median", "lower95", "upper95")})
            payload["plot_mean"] = summary["mean"]
            payload["posterior_blocks"] = []
            offset = 0
            for item, node in nodes:
                source = node.raw_method_payload
                payload["posterior_blocks"].append(dict(tree_index=item["tree_index"], start=offset,
                    count=node.sample_count, weight=1.0 / len(nodes),
                    estimate_column=source["estimate_column"], estimate_stage=source["estimate_stage"],
                    source_log=item["run_directory"] + "/" + source["sample_source"]))
                offset += node.sample_count
            node = ContinuousTraitNodeResult(node_key=key, display_node_id=record["display_node_id"],
                trait_name=result.trait_name, mean=summary["mean"], median=summary["median"],
                lower95=summary["lower95"], upper95=summary["upper95"], minimum=summary["min"],
                maximum=summary["max"], sample_count=len(samples), raw_samples=samples, raw_method_payload=payload)
            result.node_results[key] = node
            result.reference_node_ids[key] = record["display_node_id"]
            result.analysis_node_values[key] = result.plot_node_values[key] = summary["median"]
            result.original_node_values[key] = original["median"]
        scale = list(result.plot_tip_values.values()) + list(result.plot_node_values.values())
        result.color_scale_min, result.color_scale_max = min(scale), max(scale)
        if result.color_scale_min == result.color_scale_max:
            result.color_scale_max += 1
        result.result_note = (
            "Two native BayesTraits MCMC stages per sampled tree, not a native multi-tree chain. "
            "For each exact reference clade, successful trees containing that clade receive equal weight; "
            "their full posterior samples form the mixture, not an average of node means. "
            "Missing clades are not replaced by a larger MRCA. The root uses each tree's model-building Alpha samples. "
            "Root and non-root samples are marginal distributions from different stages, not row-matched joint samples. "
            "Completion does not establish convergence; inspect the per-tree chains."
        )
        result.metadata = dict(result.metadata, tree_set=True, aggregation="equal_tree_posterior_mixture",
            node_matching="exact_clade", interval_label="95% tree-mixture posterior interval",
            execution_mode="per_tree_two_stage")
        result.model_statistics = dict(result.model_statistics, model_name=result.model_name,
            tree_count=files.tree_count, effective_tree_count=len(successful),
            failed_tree_count=files.tree_count - len(successful), threads=workers,
            sample_count=sum(r.model_statistics["sample_count"] for _, r in successful),
            node_count=len(result.node_results), color_scale_min=result.color_scale_min,
            color_scale_max=result.color_scale_max, output_log_path="", model_save_path="",
            model_save_commands_path="", estimate_commands_path="", run_directory=str(files.workdir),
            per_tree_runs=[item for item, _ in runs], **result.metadata)
        lines = [result.model_name, result.result_note,
                 "Successful trees: %s/%s" % (len(successful), files.tree_count)]
        lines.extend(result.parse_warnings)
        files.analysis_log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result.analysis_log_path = str(files.analysis_log_path)
        result.model_statistics["analysis_log_path"] = result.analysis_log_path
        with (files.workdir / "continuous_node_summary.tsv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter="\t")
            writer.writerow(["node", "clade", "mean", "median", "lower95", "upper95", "samples", "trees_with_clade", "selected_trees"])
            for key, node in result.node_results.items():
                writer.writerow([node.display_node_id, key, node.mean, node.median, node.lower95, node.upper95,
                                 node.sample_count, node.raw_method_payload["supporting_tree_count"], files.tree_count])
        return result

    def _mixture_summary(self, blocks):
        if not blocks or any(not block or not all(math.isfinite(v) for v in block) for block in blocks):
            raise ValueError("A tree posterior must contain finite samples before aggregation.")
        samples = [v for block in blocks for v in block]
        if len({len(block) for block in blocks}) == 1:
            return self.service.output_parser._continuous_sample_summary(samples)
        # Unequal chain lengths must not give a tree greater weight. Use the empirical mixture CDF.
        pairs = sorted((value, 1.0 / (len(blocks) * len(block))) for block in blocks for value in block)
        cumulative, quantiles = 0.0, {}
        for value, weight in pairs:
            cumulative += weight
            for name, fraction in (("lower95", .025), ("median", .5), ("upper95", .975)):
                if name not in quantiles and cumulative + 1e-12 >= fraction:
                    quantiles[name] = value
        return dict(quantiles, mean=math.fsum(value * weight for value, weight in pairs),
                    min=pairs[0][0], max=pairs[-1][0])
