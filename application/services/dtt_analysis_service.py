"""Time-sliced variance over saved reconstructions or bundled phytools estimates."""
from concurrent.futures import FIRST_COMPLETED, wait
from contextlib import ExitStack
import csv
import hashlib
import heapq
import itertools
import json
import math
from pathlib import Path
import shutil
import sys
import uuid

from application.services.phytools_dataset_builder import PhytoolsDatasetBuilder
from domain.models.dtt_config import DTTConfig
from domain.models.dtt_result import DTTResult
from domain.models.state_matrix import StateMatrix
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.run_provenance import write_run_provenance
from infrastructure.task_cancellation import (
    CancellableThreadPoolExecutor, cancellable_run, check_cancelled,
)


class DTTAnalysisService:
    SCRIPT = Path(__file__).resolve().parents[2] / "infrastructure/phytools/dtt_runner.R"
    FIGURE_FORMAT = "rasp5_dtt_figures_v4"
    SAMPLE_FIGURE_FORMAT = "rasp5_dtt_figures_v3"
    NODE_FIGURE_FORMAT = "rasp5_dtt_figures_v2"
    POINT_FORMAT = "rasp5_dtt_trait_points_v1"
    POINT_COLUMNS = ["node_id", "kind", "age", "analysis_value", "group_id", "taxon"]
    SAMPLE_FORMAT = "rasp5_dtt_slice_samples_v1"
    SAMPLE_COLUMNS = ["time", "branch_id", "selected_node", "group_id", "frequency", "analysis_value"]
    BRANCH_COLUMNS = ["branch_id", "ancestor_node", "descendant_node", "ancestor_age", "descendant_age", "group_id"]
    MAX_SAMPLE_ROWS = 1000000
    OBSERVED_FORMAT = "rasp5_dtt_observed_points_v1"
    OBSERVED_COLUMNS = ["taxon", "age", "analysis_value", "group_id"]
    ASR_FORMAT = "rasp5_dtt_reconstruction_v1"
    INTERACTIVE_FORMAT = "rasp5_dtt_interactive_plot_v1"
    SPLIT_WEIGHTS = {"gradual_corrected": "endpoint_proximity",
                     "gradual": "paper_original_reversed", "equal": "equal"}
    SPLIT_NOTES = {"gradual_corrected": "Gradual split: the nearer endpoint has higher sampling probability.",
                   "gradual": "Paper original: reversed endpoint weights, retained only for reproduction.",
                   "equal": "Equal split: ancestor and descendant have equal sampling probability."}
    COMPONENTS = ("total", "within", "between")
    NOTE = ("Time-slicing with replacement bootstrap; fastAnc point estimates. "
            "Bands are 2.5-97.5% resampling percentiles, not full ancestral-state uncertainty. "
            "Means use pooled tree/rarefaction replicates.")

    def __init__(self, phytools_runner, work_root=None):
        self.runner = phytools_runner
        self.work_root = Path(work_root or "runs/dtt")
        self.builder = PhytoolsDatasetBuilder()

    @classmethod
    def reconstruction_input(cls, result, source_id="", source_sha256=""):
        if type(result).__name__ != "ContinuousTraitResult" or result.reference_tree is None:
            raise ValueError("DTT needs a continuous ancestral reconstruction with a reference tree.")
        tree = result.reference_tree.copy(method="deepcopy")
        transform = result.trait_transform
        if transform not in ("none", "log", "log10"):
            raise ValueError("Unsupported reconstruction transform; DTT will not guess the analysis scale.")
        nodes = dict(result.analysis_node_values)
        expected = {"|".join(sorted(n.get_leaf_names())) for n in tree.traverse() if not n.is_leaf()}
        if set(nodes) != expected:
            raise ValueError("DTT needs estimates for every internal node, including the root. "
                             "This result has missing or incompatible node estimates.")
        names = sorted(tree.get_leaf_names())
        tips = dict(result.tip_values)
        if set(tips) != set(names) or any(not math.isfinite(float(v)) for v in list(nodes.values()) + list(tips.values())):
            raise ValueError("DTT needs complete finite reconstruction values.")
        original = dict(result.original_tip_values)
        if not original:
            try:
                original = {name: (tips[name] if transform == "none" else
                    math.exp(tips[name]) if transform == "log" else 10 ** tips[name]) for name in names}
            except OverflowError:
                raise ValueError("Reconstruction values cannot be converted to finite observed traits.")
        if set(original) != set(names) or any(not math.isfinite(float(v)) for v in original.values()):
            raise ValueError("DTT needs complete finite original observations.")
        column = result.trait_name
        if not column:
            raise ValueError("This reconstruction does not record its trait name.")
        matrix = StateMatrix(list(range(1, len(names) + 1)), names, [column],
            [{"ID": i, "Name": name, column: original[name]} for i, name in enumerate(names, 1)], "")
        payload = {"format": cls.ASR_FORMAT, "source_result_object_id": str(source_id),
            "source_result_sha256": str(source_sha256), "model": str(result.model_name),
            "trait_column": column, "transform": transform, "node_values": nodes,
            "tip_values": tips, "original_tip_values": original,
            "reference_tree": tree.write(format=1, dist_formatter="%.17g"),
            "node_summary": str(result.metadata.get("summary_statistic") or "saved node values"),
            "input_tree_count": int(result.input_tree_count),
            "effective_tree_count": int(result.effective_tree_count)}
        return tree, matrix, payload

    @classmethod
    def validate_reconstruction(cls, source, tree, matrix, config):
        if (not isinstance(source, dict) or source.get("format") != cls.ASR_FORMAT or
                source.get("trait_column") != config.trait_column or source.get("transform") != config.transform or
                source.get("reference_tree") != tree.write(format=1, dist_formatter="%.17g")):
            raise ValueError("DTT reconstruction tree, trait or transform does not match the requested analysis.")
        expected = {"|".join(sorted(n.get_leaf_names())) for n in tree.traverse() if not n.is_leaf()}
        nodes, tips = source.get("node_values", {}), source.get("tip_values", {})
        if set(nodes) != expected or set(tips) != set(tree.get_leaf_names()):
            raise ValueError("DTT reconstruction has missing or incompatible node/tip estimates.")
        if any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v)
               for v in list(nodes.values()) + list(tips.values())):
            raise ValueError("DTT reconstruction values must be finite numbers.")
        values = cls(None)._trait_values(tree, matrix, config)
        if any(not math.isclose(values[name], tips[name], rel_tol=1e-12, abs_tol=1e-12) for name in values):
            raise ValueError("Reconstruction observations disagree with their saved analysis transform.")

    @staticmethod
    def clades(tree):
        return {frozenset(node.get_leaf_names()): node for node in tree.traverse()}

    @staticmethod
    def lineage_time_window(tree, scope_taxa=None, youngest_tip_age=0):
        depths = {tree: 0.0}
        for parent in tree.traverse("preorder"):
            for child in parent.children:
                depths[child] = depths[parent] + child.dist
        root_age = max(depths[leaf] for leaf in tree.iter_leaves()) + youngest_tip_age
        ages = {node: root_age - depth for node, depth in depths.items()}
        scope = tree.get_common_ancestor(scope_taxa) if scope_taxa else tree
        return {"oldest": ages[scope], "youngest": min(ages[leaf] for leaf in scope.iter_leaves()),
                "root_age": root_age,
                "tip_ages": {leaf.name: ages[leaf] for leaf in scope.iter_leaves()},
                "branches": [(ages[parent], ages[child]) for parent in scope.traverse()
                             for child in parent.children]}

    @classmethod
    def validate_time_window(cls, tree, config, trees=None, check_effective=True):
        times = cls.time_grid(config)
        if len(times) < 2:
            raise ValueError(
                "Slice interval %.9g generates only one time slice in window %.9g to %.9g. "
                "DTT needs at least two slices. Decrease the interval (for example, %.9g). "
                "Branch lengths are used unchanged." % (
                    config.time_step, config.youngest_slice, config.oldest_slice,
                    (config.oldest_slice - config.youngest_slice) / 50))
        if not check_effective:
            return
        candidates = trees if trees is not None else [tree]
        for candidate in candidates:
            check_cancelled()
            window = cls.lineage_time_window(candidate, config.scope_taxa, config.youngest_tip_age)
            for time in times:
                tolerance = 8 * sys.float_info.epsilon * max(
                    abs(window["root_age"]), abs(time), sys.float_info.min)
                if time > window["oldest"] + tolerance or time < window["youngest"] - tolerance:
                    continue
                count = 0
                for oldest, youngest in window["branches"]:
                    if oldest + tolerance >= time >= youngest - tolerance:
                        count += 1
                        if count >= 2:
                            return
        window = cls.lineage_time_window(tree, config.scope_taxa, config.youngest_tip_age)
        raise ValueError(
            "No requested time slice crosses at least two branches. Selected lineage ages: "
            "%.9g to %.9g; requested window: %.9g to %.9g; interval: %.9g. "
            "Choose a window inside the lineage range and a smaller interval. "
            "Changing the unit label does not calibrate the tree." % (
                window["youngest"], window["oldest"], config.youngest_slice,
                config.oldest_slice, config.time_step))

    def validate_tree(self, tree, config, reference_taxa=None):
        if tree is None or len(tree.get_leaf_names()) < 2:
            raise ValueError("DTT requires a rooted tree with at least two tips.")
        from domain.services.tree_branch_scale import require_time_tree
        require_time_tree(getattr(tree, "_rasp_branch_unit", "unknown"), tree, confirmed=config.dated_tree_confirmed)
        names = tree.get_leaf_names()
        if len(set(names)) != len(names) or any(not name or "|" in name for name in names):
            raise ValueError("DTT needs unique non-empty taxon names without '|'.")
        if reference_taxa is not None and set(names) != set(reference_taxa):
            raise ValueError("All S-DTT trees must have the same taxa as the reference tree.")
        for node in tree.traverse():
            if not node.is_leaf() and len(node.children) != 2:
                raise ValueError("DTT currently requires bifurcating time trees; polytomies are not resolved silently.")
            if node is not tree and (not math.isfinite(node.dist) or node.dist <= 0):
                raise ValueError("DTT requires finite positive branch durations; zero/negative edges are not rescaled.")
        clades = self.clades(tree)
        scope = frozenset(config.scope_taxa or names)
        if scope not in clades or len(scope) < 2:
            raise ValueError("The selected DTT lineage is not an exact clade in this tree.")
        for group in config.groups if config.partition else []:
            taxa = frozenset(group["taxa"])
            if taxa not in clades or not taxa.issubset(scope):
                raise ValueError("DTT group '%s' must be an exact clade within the selected lineage on every tree." % group["name"])
        return clades, scope

    @classmethod
    def validate_sample_cloud_limit(cls, trees, config):
        rows = 0
        for tree in trees:
            window = cls.lineage_time_window(tree, config.scope_taxa, config.youngest_tip_age)
            for time in cls.time_grid(config):
                check_cancelled()
                tolerance = 8 * sys.float_info.epsilon * max(abs(window["root_age"]), abs(time), sys.float_info.min)
                n = sum(oldest + tolerance >= time >= youngest - tolerance
                        for oldest, youngest in window["branches"])
                rows += 2 * n if n >= 2 else 0
                if rows > cls.MAX_SAMPLE_ROWS:
                    raise ValueError("DTT slice-sample cloud exceeds the saved-point limit. "
                                     "Increase the interval or select fewer trees/a smaller lineage; "
                                     "samples are not silently thinned.")

    def analyze(self, *, tree, matrix, config, tree_entries=None, run_name=None, progress_callback=None,
                reconstruction=None):
        if progress_callback:
            progress_callback(0, 0, "Preparing DTT inputs and ancestral estimates")
        config.validate()
        if reconstruction is not None:
            if tree_entries is not None:
                raise ValueError("A saved reference reconstruction is not a per-tree S-DTT reconstruction.")
            self.validate_reconstruction(reconstruction, tree, matrix, config)
        trees = [getattr(entry, "parsed_tree", None) for entry in tree_entries] if tree_entries is not None else [tree]
        if not trees or any(item is None for item in trees):
            raise ValueError("S-DTT needs prepared trees; unparsed trees are not omitted silently.")
        self.validate_tree(tree, config)
        for item in trees:
            self.validate_tree(item, config, tree.get_leaf_names())
        self.validate_time_window(tree, config, trees=trees)
        self.validate_sample_cloud_limit(trees, config)
        rscript = self.runner.resolve_rscript_path()
        run_name = str(run_name or ("dtt_" + uuid.uuid4().hex))
        directory = (self.work_root / run_name).resolve()
        if self.work_root.resolve() not in directory.parents:
            raise ValueError("DTT run directory must stay inside the work root.")
        directory.mkdir(parents=True, exist_ok=True)
        if (directory / "dtt_result.json").exists():
            raise ValueError("DTT will not overwrite an existing result. Use a new run directory.")
        times = self.time_grid(config)
        if reconstruction is not None:
            self.write_json(directory / "reconstruction.json", reconstruction)
        groups = [{"name": "Remaining lineages", "taxa": []}] + (list(config.groups) if config.partition else [])
        self.write_json(directory / "dtt_request.json", {
            "format": "rasp5_dtt_analysis_v1", "config": config.to_preset_dict(),
            "times": times, "tree_count": len(trees), "threads": min(config.threads, len(trees)),
            "group_order": [group["name"] for group in groups],
        })
        write_run_provenance(directory, analysis="DTT", engine_paths={
            "rscript_executable": rscript, "dtt_runner_script": self.SCRIPT},
            extra={"config": config.to_preset_dict(), "tree_count": len(trees)})
        summaries = []
        states = [(0, 0, 0)] * len(trees)
        last_progress = None
        with CancellableThreadPoolExecutor(max_workers=min(config.threads, len(trees))) as executor:
            futures = [executor.submit(self._run_tree, item, matrix, config, times, groups, directory, idx, reconstruction)
                       for idx, item in enumerate(trees, 1)]
            pending = set(futures)
            finished_trees = set()
            while pending:
                completed, pending = wait(pending, timeout=0.2, return_when=FIRST_COMPLETED)
                check_cancelled()
                for future in completed:
                    summary = future.result()
                    summaries.append(summary)
                    finished_trees.add(summary["tree_index"])
                if progress_callback:
                    for index in range(1, len(trees) + 1):
                        if index in finished_trees:
                            states[index - 1] = (len(times), 0, 0)
                        else:
                            progress = self._read_slice_progress(
                                directory / "per_tree" / ("tree_%04d" % index) / "progress.tsv", len(times))
                            if progress is not None:
                                states[index - 1] = progress
                    state = (tuple(states), len(finished_trees))
                    if state != last_progress and any(done or draws for done, drawn, draws in states):
                        slices = sum(done for done, drawn, draws in states)
                        units = sum(done + (drawn / draws if draws else 0) for done, drawn, draws in states)
                        message = "Sampling | %s/%s slices completed" % (slices, len(times) * len(trees))
                        if len(trees) > 1:
                            message += " | %s/%s trees complete" % (len(finished_trees), len(trees))
                        elif states[0][2]:
                            message += " | current slice: %s/%s resamples" % states[0][1:]
                        progress_callback(int(1000 * units / (len(times) * len(trees))), 1000, message)
                        last_progress = state
        summaries.sort(key=lambda row: row["tree_index"])
        check_cancelled()
        if progress_callback:
            progress_callback(0, 0, "Summarizing DTT variance and intervals")
        rows = self._summarize(directory, summaries, times, groups)
        if not any(row["total_mean"] is not None for row in rows):
            raise ValueError("No DTT slice contains at least two effective branches. Review the lineage and time window.")
        warnings = ["Slices with fewer than two branches are undefined (NA), not zero."]
        if config.partition and config.groups:
            warnings.append("Groups start at their selected clade roots. Nested groups override outer groups; incoming stem branches retain their parent group.")
        result = DTTResult(config=config, rows=rows, per_tree=summaries, warnings=warnings,
            input_tree_count=len(trees), run_directory=str(directory), method={
                "estimator": "phytools::fastAnc (Brownian ML point estimates)",
                "bootstrap": "branches with replacement; rarefaction n down to 5, or n when n < 5",
                "split_weights": self.SPLIT_WEIGHTS[config.split_method],
                "node_boundary": "inclusive; 8-epsilon scaled roundoff tolerance",
                "summary": "pooled replicate mean; percentile interval",
                "note": self.NOTE + " " + self.SPLIT_NOTES[config.split_method],
                "paper_doi": "10.1126/sciadv.aeb0801", "groups": groups,
                "threads": min(config.threads, len(trees)),
                "versions": sorted(set((s["r_version"], s["phytools_version"]) for s in summaries)),
            })
        result.method["observed_points"] = self._write_observed_points(tree, matrix, config, directory)
        if reconstruction is not None:
            result.method["reconstruction"] = {"format": self.ASR_FORMAT, "path": "reconstruction.json",
                "sha256": self.sha256(directory / "reconstruction.json"),
                "source_result_object_id": reconstruction["source_result_object_id"],
                "source_result_sha256": reconstruction["source_result_sha256"]}
            result.method["estimator"] = "%s (%s; saved reference-tree estimates)" % (
                reconstruction["model"], reconstruction["node_summary"])
            result.method["note"] = result.method["note"].replace("fastAnc point estimates",
                "saved %s point estimates" % reconstruction["model"])
            if reconstruction["input_tree_count"] > 1:
                result.warnings.append("DTT uses the saved reference-tree node summaries, not per-tree "
                                       "posterior reconstructions. It does not propagate ASR uncertainty.")
            result.method["interactive_plot"] = {"format": self.INTERACTIVE_FORMAT,
                "basis": "saved_reference_endpoints", "default_slices": 10,
                "interpolation": "linear on the saved analysis scale; display only"}
        if progress_callback:
            progress_callback(0, 0, "Validating DTT outputs and rendering figures")
        self._render_figures(result, directory)
        check_cancelled()
        if progress_callback:
            progress_callback(0, 0, "Saving DTT results")
        self.write_json(directory / "dtt_result.json", result.payload())
        self.export_csv(result, directory / "dtt_summary.csv")
        return result

    @staticmethod
    def _read_slice_progress(path, slice_count):
        # Progress is an optional sidecar, never evidence of a completed result.
        try:
            with path.open("rb") as stream:
                stream.seek(0, 2)
                stream.seek(max(0, stream.tell() - 4096))
                lines = stream.read().splitlines(keepends=True)
            complete = [line for line in lines if line.endswith(b"\n")]
            if not complete:
                return None
            fields = complete[-1].decode("ascii").strip().split("\t")
            if len(fields) != 5 or fields[0] != "rasp5_dtt_progress_v1":
                return None
            done, total, drawn, draws = map(int, fields[1:])
            if total != slice_count or not 0 <= done <= total or not 0 <= drawn <= draws:
                return None
            if done == total and draws:
                return None
            return done, drawn, draws
        except (OSError, UnicodeError, ValueError):
            return None

    def _render_figures(self, result, directory):
        counts = {"observed_tip": 0, "fastAnc_node": 0, "reconstruction_node": 0, "nonpositive": 0, "in_window": 0}
        for item in result.per_tree:
            info = self._validate_points(directory, item, result.config, len(result.method["groups"]))
            for key in counts:
                counts[key] += info[key]
        samples = [item.get("slice_samples_format") for item in result.per_tree]
        slice_cloud = all(marker == self.SAMPLE_FORMAT for marker in samples)
        if (any(marker is not None for marker in samples) and not slice_cloud or
                result.method.get("figure_format") in (self.FIGURE_FORMAT, self.SAMPLE_FIGURE_FORMAT) and not slice_cloud):
            raise ValueError("Inconsistent DTT slice-sample formats; refusing a legacy downgrade.")
        if slice_cloud:
            counts.update(sample_rows=0, sample_occurrences=0, sampled_nonpositive=0)
            for item in result.per_tree:
                info = self._validate_slice_samples(directory, item, result.config, len(result.method["groups"]))
                for key in ("sample_rows", "sample_occurrences", "sampled_nonpositive"):
                    counts[key] += info[key]
            if counts["sample_rows"] > self.MAX_SAMPLE_ROWS:
                raise ValueError("DTT saved slice-sample cloud exceeds the point limit.")
        scale = {"none": "original trait", "log": "ln trait", "log10": "log10 trait"}[result.config.transform]
        observed = result.method.get("observed_points")
        observed_counts = self._validate_observed_points(
            directory, observed, result.config, result.method["groups"], result.per_tree) if observed else None
        result.method["figure_format"] = (self.FIGURE_FORMAT if observed else
            self.SAMPLE_FIGURE_FORMAT if slice_cloud else self.NODE_FIGURE_FORMAT)
        result.method["point_plot"] = dict(counts, left_axis="log10 of original trait",
            right_axis="variance of " + scale,
            note="Left axis: log10 trait values at observed tips and fastAnc-estimated internal nodes. "
                 "Right axis: variance of %s, using the saved analysis transform. "
                 "All selected input trees contribute points; no branch-interpolated points." % scale)
        if observed:
            result.method["point_plot"].update(observed_counts,
                kind="observed_taxa", age_basis="reference_tree_tip_age",
                note="Left axis: one observed trait per taxon at its reference time-tree tip age. "
                     "No ancestral node or bootstrap sample points, interpolation or jitter. "
                     "S-DTT uses the same reference observations once; all selected trees still "
                     "contribute to variance. Right axis: variance of %s. "
                     "Scatter follows the paper's observation layer, not its unavailable final plotting code." % scale)
        elif slice_cloud:
            result.method["point_plot"].update(
                kind="time_slice_endpoint_samples", aggregation="time, branch, selected endpoint; frequency",
                note="Left axis: actual endpoint selections from the variance bootstrap at each time slice. "
                     "Identical time/value/group positions are combined with frequencies; darkness shows "
                     "relative sampling frequency within each slice. Counts include replacement/rarefaction "
                     "repeats, not independent lineages or ancestral posterior samples. "
                     "No extra RNG calls, interpolation or jitter. Right axis: variance of %s." % scale)
        omitted = (observed_counts["omitted_observations"] if observed else
                   counts["sampled_nonpositive"] if slice_cloud else counts["nonpositive"])
        if omitted:
            result.warnings.append("%s non-positive %s cannot be shown on a log10 axis; "
                                   "values are retained and variance is unchanged." % (
                                       omitted, "observed traits" if observed else
                                       "sample occurrences" if slice_cloud else "trait points"))
        if result.method.get("interactive_plot"):
            from application.services.dtt_display_service import DTTDisplayService
            item = result.per_tree[0]
            with (directory / item["points"]).open(encoding="utf-8") as stream:
                nodes = {int(row["node_id"]): float(row["analysis_value"])
                         for row in csv.DictReader(stream, delimiter="\t")}
            with (directory / item["sample_branches"]).open(encoding="utf-8") as stream:
                branches = [{key: float(value) if key.endswith("_age") else int(value)
                             for key, value in row.items()} for row in csv.DictReader(stream, delimiter="\t")]
            limits = []
            nonpositive = False
            # Fixed axes cover every selectable density, including original-scale zero crossings.
            for count in range(2, 31):
                check_cancelled()
                points, omitted_count = DTTDisplayService.interpolate(nodes, branches, result.config, count)
                limits.extend(point["log10_value"] for point in points)
                nonpositive = nonpositive or omitted_count > 0
            result.method["interactive_plot"]["log10_range"] = [min(limits), max(limits)] if limits else []
            if nonpositive:
                result.warnings.append("Some interpolated estimates are non-positive and cannot appear "
                                       "on the log10 axis. The display reports omissions at its selected density.")
        script = directory / "dtt_plot.R"
        shutil.copyfile(str(self.SCRIPT.with_name("dtt_plot.R")), str(script))
        request = directory / "dtt_plot_request.json"
        payload = result.payload()
        payload["status"] = "rendering"
        self.write_json(request, payload)
        with (directory / "plot_stdout.log").open("w", encoding="utf-8") as stdout, (directory / "plot_stderr.log").open("w", encoding="utf-8") as stderr:
            proc = cancellable_run([str(self.runner.resolve_rscript_path()), "--vanilla", str(script),
                    str(request), str(directory / "figures")], cwd=str(directory),
                    env=build_r_subprocess_environment(self.runner.resolve_site_library_path()),
                    stdout=stdout, stderr=stderr, creationflags=no_console_creationflags())
        check_cancelled()
        if proc.returncode:
            raise RuntimeError("DTT plotting failed. Numerical files were retained.\n" +
                               (directory / "plot_stderr.log").read_text(encoding="utf-8", errors="replace")[-3000:])
        modes = result.figure_modes
        result.method["figures"] = {mode: {extension: {"path": "figures/%s.%s" % (mode, extension),
            "sha256": self.sha256(directory / "figures" / (mode + "." + extension))}
            for extension in ("png", "svg", "pdf")} for mode in modes}
        if result.method.get("interactive_plot"):
            result.method["interactive_plot"]["manifest"] = "figures/plot_manifest.json"
            result.method["interactive_plot"]["manifest_sha256"] = self.sha256(directory / "figures/plot_manifest.json")

    @staticmethod
    def time_grid(config):
        count = int(math.floor((config.oldest_slice - config.youngest_slice) / config.time_step + 1e-10))
        return [float("%.15g" % (config.oldest_slice - i * config.time_step)) for i in range(count + 1)]

    def _write_observed_points(self, tree, matrix, config, directory):
        values = self._trait_values(tree, matrix, config)
        ages = self.lineage_time_window(tree, config.scope_taxa, config.youngest_tip_age)["tip_ages"]
        path = directory / "observed_points.tsv"
        reference = directory / "observation_reference.nwk"
        reference.write_text(tree.write(format=1, dist_formatter="%.17g"), encoding="utf-8")
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t")
            writer.writerow(self.OBSERVED_COLUMNS)
            for taxon in sorted(ages):
                check_cancelled()
                owners = [(len(g["taxa"]), idx) for idx, g in enumerate(config.groups, 1)
                          if config.partition and taxon in g["taxa"]]
                writer.writerow([taxon, "%.17g" % ages[taxon], "%.17g" % values[taxon],
                                 min(owners)[1] if owners else 0])
        return {"format": self.OBSERVED_FORMAT, "path": path.name, "sha256": self.sha256(path),
                "rows": len(ages), "age_basis": "reference_tree_tip_age",
                "reference_tree": reference.name, "reference_tree_sha256": self.sha256(reference)}

    @classmethod
    def _validate_observed_points(cls, directory, metadata, config, groups, per_tree):
        if (not isinstance(metadata, dict) or metadata.get("format") != cls.OBSERVED_FORMAT or
                metadata.get("age_basis") != "reference_tree_tip_age"):
            raise ValueError("Unsupported DTT observed-point format or age basis.")
        root = Path(directory).resolve()
        paths = {}
        for key, hash_key in (("path", "sha256"), ("reference_tree", "reference_tree_sha256")):
            if key not in metadata or hash_key not in metadata:
                raise ValueError("Incomplete DTT observed-point metadata.")
            path = (root / metadata[key]).resolve()
            if root not in path.parents or not path.is_file() or cls.sha256(path) != metadata[hash_key]:
                raise ValueError("DTT observation source is missing or modified.")
            paths[key] = path
        from ete3 import Tree
        reference = Tree(paths["reference_tree"].read_text(encoding="utf-8"), format=1)
        clades = cls.clades(reference)
        if frozenset(config.scope_taxa or reference.get_leaf_names()) not in clades:
            raise ValueError("DTT observation lineage does not match its reference tree.")
        ages = cls.lineage_time_window(reference, config.scope_taxa, config.youngest_tip_age)["tip_ages"]
        observations = {}
        in_window = omitted = 0
        with paths["path"].open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            if reader.fieldnames != cls.OBSERVED_COLUMNS:
                raise ValueError("Unsupported DTT observed-point columns.")
            for row in reader:
                check_cancelled()
                taxon, age, value, group = row["taxon"], float(row["age"]), float(row["analysis_value"]), int(row["group_id"])
                owners = [(len(g["taxa"]), idx) for idx, g in enumerate(groups[1:], 1) if taxon in g["taxa"]]
                owner = min(owners)[1] if owners else 0
                if (taxon not in ages or taxon in observations or not math.isfinite(age) or
                        not math.isfinite(value) or group != owner or
                        not math.isclose(age, ages[taxon], rel_tol=1e-12, abs_tol=1e-12)):
                    raise ValueError("DTT observed point does not match its reference taxon, age or group.")
                observations[taxon] = (value, group)
                tolerance = 8 * sys.float_info.epsilon * max(abs(age), config.oldest_slice, sys.float_info.min)
                if config.youngest_slice - tolerance <= age <= config.oldest_slice + tolerance:
                    in_window += 1
                    omitted += int(config.transform == "none" and value <= 0)
        if (set(observations) != set(ages) or type(metadata.get("rows")) is not int or
                metadata["rows"] != len(observations) or not observations):
            raise ValueError("DTT observed-point count or taxon dictionary is inconsistent.")
        for item in per_tree:
            with (root / item["points"]).open(encoding="utf-8", newline="") as stream:
                tips = {r["taxon"]: (float(r["analysis_value"]), int(r["group_id"]))
                        for r in csv.DictReader(stream, delimiter="\t") if r["kind"] == "observed_tip"}
            if set(tips) != set(observations) or any(
                    not math.isclose(tips[t][0], observations[t][0], rel_tol=1e-13, abs_tol=1e-13) or
                    tips[t][1] != observations[t][1] for t in observations):
                raise ValueError("DTT observed traits do not match the saved analysis inputs.")
        return {"observations": len(observations), "observations_in_window": in_window,
                "omitted_observations": omitted, "plotted_observations": in_window - omitted}

    def _run_tree(self, tree, matrix, config, times, groups, directory, index, reconstruction=None):
        check_cancelled()
        work = directory / "per_tree" / ("tree_%04d" % index)
        work.mkdir(parents=True, exist_ok=False)
        clades, scope = self.validate_tree(tree, config)
        node_taxa = {node: taxa for taxa, node in clades.items()}
        branch_rows = []
        for parent in tree.traverse():
            parent_taxa = node_taxa[parent]
            owners = [(len(group["taxa"]), idx) for idx, group in enumerate(groups[1:], 1)
                      if parent_taxa.issubset(set(group["taxa"]))]
            owner = min(owners)[1] if owners else 0
            for child in parent.children:
                branch_rows.append(("|".join(sorted(node_taxa[child])), owner, int(parent_taxa.issubset(scope))))
        values = self._trait_values(tree, matrix, config)
        tree_path, traits_path, branch_path = work / "tree.nwk", work / "traits.csv", work / "branches.csv"
        tree_path.write_text(tree.write(format=1, dist_formatter="%.17g"), encoding="utf-8")
        self.builder._write_traits_csv(traits_path, values)
        with branch_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["clade", "group", "enabled"])
            writer.writerows(branch_rows)
        script = work / "dtt_runner.R"
        shutil.copyfile(str(self.SCRIPT), str(script))
        request = work / "request.json"
        seed = (config.seed - 1 + index - 1) % 2147483646 + 1
        payload = {"format": "rasp5_dtt_request_v1", "config": config.to_preset_dict(),
            "tree": str(tree_path), "traits": str(traits_path), "branches": str(branch_path),
            "nodes": str(work / "node_values.tsv"), "output": str(work / "replicates.tsv"),
            "points": str(work / "trait_points.tsv"),
            "slice_samples": str(work / "slice_samples.tsv"),
            "sample_branches": str(work / "sample_branches.tsv"),
            "progress": str(work / "progress.tsv"),
            "completion": str(work / "complete.json"), "times": times, "seed": seed, "group_count": len(groups)}
        if reconstruction is not None:
            supplied = work / "reconstruction_nodes.csv"
            with supplied.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["clade", "value"])
                writer.writerows((key, "%.17g" % value) for key, value in sorted(reconstruction["node_values"].items()))
            payload.update(reconstruction_format=self.ASR_FORMAT, reconstruction_nodes=str(supplied))
        self.write_json(request, payload)
        rscript = self.runner.resolve_rscript_path()
        env = build_r_subprocess_environment(self.runner.resolve_site_library_path())
        with (work / "stdout.log").open("w", encoding="utf-8") as stdout, (work / "stderr.log").open("w", encoding="utf-8") as stderr:
            proc = cancellable_run([str(rscript), "--vanilla", str(script), str(request)],
                cwd=str(work), env=env, stdout=stdout, stderr=stderr, creationflags=no_console_creationflags())
        check_cancelled()
        if proc.returncode:
            raise RuntimeError("DTT tree %s failed (exit %s).\n%s\nLogs: %s" % (
                index, proc.returncode, (work / "stderr.log").read_text(encoding="utf-8", errors="replace")[-4000:], work))
        complete = json.loads((work / "complete.json").read_text(encoding="utf-8"))
        if complete.get("format") != "rasp5_dtt_tree_v1" or complete.get("status") != "completed":
            raise ValueError("Unknown or incomplete DTT tree result.")
        if complete.get("split_method") != config.split_method:
            raise ValueError("DTT engine time-slicing method does not match the request.")
        if reconstruction is not None and complete.get("node_estimator") != "saved_reconstruction":
            raise ValueError("DTT engine did not use the requested saved reconstruction.")
        if complete.get("points_format") != self.POINT_FORMAT:
            raise ValueError("Unknown or missing DTT trait-point format.")
        if complete.get("slice_samples_format") != self.SAMPLE_FORMAT:
            raise ValueError("Unknown or missing DTT slice-sample format.")
        raw = work / "replicates.tsv"
        points = work / "trait_points.tsv"
        return {"tree_index": index, "seed": seed, "request": request.relative_to(directory).as_posix(),
                "request_sha256": self.sha256(request),
                "completion": (work / "complete.json").relative_to(directory).as_posix(),
                "completion_sha256": self.sha256(work / "complete.json"),
                "replicates": raw.relative_to(directory).as_posix(), "replicates_sha256": self.sha256(raw),
                "points": points.relative_to(directory).as_posix(), "points_sha256": self.sha256(points),
                "points_format": complete["points_format"], "points_rows": complete["points_rows"],
                "slice_samples": (work / "slice_samples.tsv").relative_to(directory).as_posix(),
                "slice_samples_sha256": self.sha256(work / "slice_samples.tsv"),
                "slice_samples_format": complete["slice_samples_format"],
                "slice_samples_rows": complete["slice_samples_rows"],
                "slice_sample_occurrences": complete["slice_sample_occurrences"],
                "sample_branches": (work / "sample_branches.tsv").relative_to(directory).as_posix(),
                "sample_branches_sha256": self.sha256(work / "sample_branches.tsv"),
                "sample_branches_rows": complete["sample_branches_rows"],
                "slice_age_scale": complete["slice_age_scale"],
                "slices": complete["slices"], "r_version": complete["r_version"],
                "phytools_version": complete["phytools_version"]}

    @classmethod
    def _validate_points(cls, directory, item, config, group_count):
        if item.get("points_format") != cls.POINT_FORMAT:
            raise ValueError("Unsupported DTT trait-point format.")
        root = Path(directory).resolve()
        path = (root / item["points"]).resolve()
        if root not in path.parents or not path.is_file() or cls.sha256(path) != item["points_sha256"]:
            raise ValueError("DTT trait points are missing or modified.")
        seen = set()
        counts = {"observed_tip": 0, "fastAnc_node": 0, "reconstruction_node": 0, "nonpositive": 0, "in_window": 0}
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            if reader.fieldnames != cls.POINT_COLUMNS:
                raise ValueError("Unsupported DTT trait-point columns.")
            for row in reader:
                node, group = int(row["node_id"]), int(row["group_id"])
                age, value = float(row["age"]), float(row["analysis_value"])
                kind = row["kind"]
                if (node < 1 or node in seen or kind not in ("observed_tip", "fastAnc_node", "reconstruction_node") or
                        not 0 <= group < group_count or not math.isfinite(age) or not math.isfinite(value) or
                        (kind == "observed_tip" and not row["taxon"]) or
                        (kind != "observed_tip" and row["taxon"])):
                    raise ValueError("Invalid DTT trait-point record.")
                seen.add(node)
                counts[kind] += 1
                tolerance = 8 * sys.float_info.epsilon * max(
                    abs(age), config.oldest_slice, sys.float_info.min)
                if age < -tolerance:
                    raise ValueError("DTT trait-point age cannot be negative.")
                if config.youngest_slice - tolerance <= age <= config.oldest_slice + tolerance:
                    counts["in_window"] += 1
                if config.transform == "none" and value <= 0:
                    counts["nonpositive"] += 1
        if type(item["points_rows"]) is not int or item["points_rows"] != len(seen) or not seen:
            raise ValueError("DTT trait-point count does not match its saved metadata.")
        return counts

    @classmethod
    def _validate_slice_samples(cls, directory, item, config, group_count):
        if item.get("slice_samples_format") != cls.SAMPLE_FORMAT:
            raise ValueError("Unsupported DTT slice-sample format.")
        required = ("slice_samples", "slice_samples_sha256", "slice_samples_rows", "slice_sample_occurrences",
                    "sample_branches", "sample_branches_sha256", "sample_branches_rows", "slice_age_scale", "slices")
        if any(key not in item for key in required):
            raise ValueError("Incomplete DTT slice-sample metadata.")
        cls._validate_points(directory, item, config, group_count)
        root = Path(directory).resolve()
        paths = {}
        for field in ("slice_samples", "sample_branches"):
            path = (root / item[field]).resolve()
            if root not in path.parents or not path.is_file() or cls.sha256(path) != item[field + "_sha256"]:
                raise ValueError("DTT %s file is missing or modified." % field)
            paths[field] = path
        with (root / item["points"]).open(encoding="utf-8", newline="") as stream:
            source = {int(row["node_id"]): (float(row["age"]), float(row["analysis_value"]))
                      for row in csv.DictReader(stream, delimiter="\t")}
        scale = item["slice_age_scale"]
        if (isinstance(scale, bool) or not isinstance(scale, (int, float)) or
                not math.isfinite(scale) or scale <= 0 or scale + 1e-12 < max(age for age, value in source.values())):
            raise ValueError("Invalid DTT slice age scale.")
        branches = {}
        descendants = set()
        with paths["sample_branches"].open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            if reader.fieldnames != cls.BRANCH_COLUMNS:
                raise ValueError("Unsupported DTT slice branch columns.")
            for row in reader:
                branch, ancestor, descendant, group = [int(row[field]) for field in
                    ("branch_id", "ancestor_node", "descendant_node", "group_id")]
                oldest, youngest = float(row["ancestor_age"]), float(row["descendant_age"])
                if (branch < 1 or branch in branches or descendant in descendants or ancestor == descendant or
                        ancestor not in source or descendant not in source or not 0 <= group < group_count or
                        not all(math.isfinite(value) for value in (oldest, youngest)) or oldest < youngest or
                        not math.isclose(oldest, source[ancestor][0], rel_tol=1e-12, abs_tol=1e-12) or
                        not math.isclose(youngest, source[descendant][0], rel_tol=1e-12, abs_tol=1e-12)):
                    raise ValueError("Invalid DTT slice branch mapping.")
                branches[branch] = (ancestor, descendant, oldest, youngest, group)
                descendants.add(descendant)
        if (type(item["sample_branches_rows"]) is not int or item["sample_branches_rows"] != len(branches) or
                len(branches) != len(source) - 1 or
                {node for record in branches.values() for node in record[:2]} != set(source)):
            raise ValueError("DTT slice branch count does not match its node dictionary.")
        times = cls.time_grid(config)
        if [row["time"] for row in item["slices"]] != times:
            raise ValueError("DTT slice metadata does not match the requested grid.")
        expected = {}
        for time, info in zip(times, item["slices"]):
            check_cancelled()
            tolerance = 8 * sys.float_info.epsilon * max(scale, abs(time), sys.float_info.min)
            active = [record for record in branches.values() if record[2] + tolerance >= time >= record[3] - tolerance]
            n = len(active)
            group_counts = [sum(record[4] == group for record in active) for group in range(group_count)]
            if (type(info["lineages"]) is not int or info["lineages"] != n or
                    info["group_counts"] != group_counts or info["replicates_per_size"] != config.bootstrap_count):
                raise ValueError("DTT slice lineage metadata does not match its branch mapping.")
            expected[time] = (0 if n < 2 else n if n < 5 else (n + 5) * (n - 4) // 2) * config.bootstrap_count
        frequencies = dict.fromkeys(times, 0)
        seen = set()
        nonpositive = 0
        with paths["slice_samples"].open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            if reader.fieldnames != cls.SAMPLE_COLUMNS:
                raise ValueError("Unsupported DTT slice-sample columns.")
            for index, row in enumerate(reader):
                if index % 1000 == 0:
                    check_cancelled()
                time, value = float(row["time"]), float(row["analysis_value"])
                branch, node, group, frequency = [int(row[field]) for field in
                    ("branch_id", "selected_node", "group_id", "frequency")]
                key = (time, branch, node)
                if (not math.isfinite(time) or not math.isfinite(value) or time not in expected or
                        branch not in branches or key in seen or frequency <= 0):
                    raise ValueError("Invalid DTT slice-sample record.")
                ancestor, descendant, oldest, youngest, owner = branches[branch]
                tolerance = 8 * sys.float_info.epsilon * max(scale, abs(time), sys.float_info.min)
                if (node not in (ancestor, descendant) or group != owner or
                        not oldest + tolerance >= time >= youngest - tolerance or
                        value != source[node][1]):
                    raise ValueError("DTT sample does not match its active branch/selected endpoint.")
                seen.add(key)
                if len(seen) > cls.MAX_SAMPLE_ROWS:
                    raise ValueError("DTT slice-sample table exceeds the saved-point limit.")
                frequencies[time] += frequency
                if config.transform == "none" and value <= 0:
                    nonpositive += frequency
        count = sum(frequencies.values())
        if (frequencies != expected or type(item["slice_samples_rows"]) is not int or
                item["slice_samples_rows"] != len(seen) or type(item["slice_sample_occurrences"]) is not int or
                item["slice_sample_occurrences"] != count):
            raise ValueError("DTT slice-sample frequencies/counts do not match the actual bootstrap sizes.")
        return {"sample_rows": len(seen), "sample_occurrences": count, "sampled_nonpositive": nonpositive}

    def _trait_values(self, tree, matrix, config):
        names = [str(row.get("Name", "") or "").strip() for row in matrix.rows]
        if len(names) != len(set(names)):
            raise ValueError("DTT trait matrix contains duplicate taxon names; resolve them before running.")
        by_name = self.builder._row_by_taxon_name(matrix)
        output = {}
        for name in tree.get_leaf_names():
            if name not in by_name:
                raise ValueError("DTT matrix is missing taxon '%s'." % name)
            raw = by_name[name].get(config.trait_column, "")
            try:
                value = float(raw)
            except (TypeError, ValueError):
                raise ValueError("DTT trait '%s' is missing or non-numeric for '%s'." % (config.trait_column, name))
            if not math.isfinite(value):
                raise ValueError("DTT requires finite trait values: '%s'." % name)
            output[name] = self.builder._transform_value(value, config.transform, name, config.trait_column)
        return output

    def _summarize(self, directory, per_tree, times, groups):
        import numpy as np
        fields = list(self.COMPONENTS) + ["within_g%s" % idx for idx in range(len(groups))]
        expected = ["time", "lineage_count", "sample_size", "replicate"] + fields
        for time in times:
            draws = sum((max(1, int(row["lineages"]) - 4) * int(row.get("replicates_per_size", 0)))
                        for item in per_tree for row in item["slices"]
                        if row["time"] == time and row["lineages"] >= 2)
            if draws * len(fields) > 1e7:
                raise ValueError("DTT pooled slice exceeds the in-memory draw limit. Reduce bootstrap replicates, tree count or lineage size.")
        by_time = {}
        with ExitStack() as stack:
            streams = []
            for item in per_tree:
                reader = csv.DictReader(stack.enter_context((directory / item["replicates"]).open(encoding="utf-8")), delimiter="\t")
                if reader.fieldnames != expected:
                    raise ValueError("Unknown DTT replicate columns; refusing to guess their meaning.")
                streams.append(reader)
            merged = heapq.merge(*streams, key=lambda row: -float(row["time"]))
            for time, rows in itertools.groupby(merged, key=lambda row: float(row["time"])):
                check_cancelled()
                values = []
                for idx, row in enumerate(rows):
                    if idx % 1000 == 0:
                        check_cancelled()
                    values.append([float(row[field]) for field in fields])
                data = np.asarray(values, dtype=float)
                if not np.isfinite(data).all() or (data < -1e-12).any():
                    raise ValueError("DTT output contains invalid variance contributions.")
                if not np.allclose(data[:, 0], data[:, 1] + data[:, 2], rtol=1e-9, atol=1e-12):
                    raise ValueError("DTT total != within + between in saved replicates.")
                if not np.allclose(data[:, 1], np.sum(data[:, 3:], axis=1), rtol=1e-9, atol=1e-12):
                    raise ValueError("DTT group contributions do not sum to the within component.")
                summary = {"replicate_count": len(values)}
                for column, field in enumerate(fields):
                    q = np.percentile(data[:, column], [2.5, 50, 97.5])
                    summary.update({field + "_mean": float(np.mean(data[:, column])),
                                    field + "_lower": float(q[0]), field + "_median": float(q[1]),
                                    field + "_upper": float(q[2])})
                total = summary["total_mean"]
                summary["within_fraction"] = summary["within_mean"] / total if total > 0 else None
                summary["between_fraction"] = summary["between_mean"] / total if total > 0 else None
                by_time[time] = summary
        output = []
        for time in times:
            info = [slice_row for tree in per_tree for slice_row in tree["slices"] if slice_row["time"] == time]
            counts = [int(item["lineages"]) for item in info]
            summary = by_time.get(time)
            if summary is None:
                summary = {field + "_" + stat: None for field in fields for stat in ("mean", "median", "lower", "upper")}
                summary.update(replicate_count=0, within_fraction=None, between_fraction=None)
            summary.update(time=time, tree_count=sum(count >= 2 for count in counts),
                           lineage_count_min=min(counts), lineage_count_max=max(counts))
            output.append(summary)
        return output

    @classmethod
    def read(cls, path):
        path = Path(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("format") != DTTResult.FORMAT or payload.get("status") != "completed":
            raise ValueError("Unsupported or incomplete DTT result format.")
        if any(key not in payload["config"] for key in ("transform", "split_method")):
            raise ValueError("Saved DTT results must explicitly record the analysis transform and split method.")
        config = DTTConfig(**payload["config"])
        config.validate()
        groups = payload["method"]["groups"]
        expected_groups = [{"name": "Remaining lineages", "taxa": []}] + (config.groups if config.partition else [])
        if groups != expected_groups or type(payload["input_tree_count"]) is not int or payload["input_tree_count"] < 1:
            raise ValueError("DTT group dictionary or tree count is inconsistent.")
        if len(payload["per_tree"]) != payload["input_tree_count"]:
            raise ValueError("DTT saved tree count does not match the tree records.")
        figure_format = payload["method"].get("figure_format")
        if figure_format not in (None, cls.NODE_FIGURE_FORMAT, cls.SAMPLE_FIGURE_FORMAT, cls.FIGURE_FORMAT):
            raise ValueError("Unsupported DTT figure format.")
        point_plot = payload["method"].get("point_plot", {})
        observation_markers = ("observations", "observations_in_window", "omitted_observations", "plotted_observations")
        if figure_format != cls.FIGURE_FORMAT and (
                "observed_points" in payload["method"] or point_plot.get("kind") == "observed_taxa" or
                point_plot.get("age_basis") == "reference_tree_tip_age" or
                any(key in point_plot for key in observation_markers)):
            raise ValueError("DTT observation metadata cannot be downgraded to a legacy figure.")
        if figure_format is None and ("point_plot" in payload["method"] or any(
                any(key in item for key in ("points", "points_format", "points_rows", "points_sha256",
                                           "slice_samples", "slice_samples_format", "sample_branches"))
                for item in payload["per_tree"])):
            raise ValueError("DTT trait-point metadata requires an explicit figure format.")
        modes = ({"total", "partition", "fractions", "groups"} if config.partition else {"total"}) if figure_format is None else (
            {"total", "partition", "fractions", "groups"} if config.partition and config.groups else {"total"})
        figures = payload["method"]["figures"]
        if set(figures) != modes or any(set(figures[mode]) != {"png", "svg", "pdf"} for mode in modes):
            raise ValueError("Unsupported DTT figure dictionary.")
        fields = list(cls.COMPONENTS) + ["within_g%s" % index for index in range(len(groups))]
        rows = payload["rows"]
        if not rows or [row["time"] for row in rows] != cls.time_grid(config):
            raise ValueError("DTT result time grid does not match its saved settings.")
        for row in rows:
            if (type(row["replicate_count"]) is not int or type(row["tree_count"]) is not int or
                    not 0 <= row["tree_count"] <= payload["input_tree_count"]):
                raise ValueError("DTT replicate/tree counts are invalid.")
            components = [row[key + "_mean"] for key in cls.COMPONENTS]
            if components[0] is None:
                if (row["replicate_count"] != 0 or row["tree_count"] != 0 or
                        any(row[field + "_" + stat] is not None for field in fields
                            for stat in ("mean", "lower", "median", "upper"))):
                    raise ValueError("DTT missing-slice record is inconsistent.")
            elif (any(not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 for value in components)
                  or not math.isclose(components[0], components[1] + components[2], rel_tol=1e-9, abs_tol=1e-12)):
                raise ValueError("Saved DTT variance decomposition is invalid.")
            else:
                if row["replicate_count"] < 1 or row["tree_count"] < 1:
                    raise ValueError("DTT variance has no contributing replicates/trees.")
                for field in fields:
                    numbers = [row[field + "_" + stat] for stat in ("mean", "lower", "median", "upper")]
                    if any(isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or n < 0 for n in numbers):
                        raise ValueError("DTT variance summary contains a missing or invalid value.")
                    tolerance = 8 * sys.float_info.epsilon * max(
                        abs(numbers[1]), abs(numbers[2]), abs(numbers[3]), sys.float_info.min)
                    if numbers[1] > numbers[2] + tolerance or numbers[2] > numbers[3] + tolerance:
                        raise ValueError("DTT percentile interval is invalid.")
                if not math.isclose(row["within_mean"], sum(row["within_g%s_mean" % i] for i in range(len(groups))),
                                    rel_tol=1e-9, abs_tol=1e-12):
                    raise ValueError("DTT saved group contributions do not sum to Within.")
            for component in ("within", "between"):
                fraction = row[component + "_fraction"]
                expected = row[component + "_mean"] / components[0] if components[0] else None
                if (expected is None and fraction is not None) or (expected is not None and
                    (not isinstance(fraction, (int, float)) or not math.isfinite(fraction) or
                     not math.isclose(fraction, expected, rel_tol=1e-9, abs_tol=1e-12))):
                    raise ValueError("DTT saved contribution fraction is inconsistent.")
        if figure_format == cls.NODE_FIGURE_FORMAT and any(
                any(key in item for key in ("slice_samples", "slice_samples_format", "sample_branches"))
                for item in payload["per_tree"]):
            raise ValueError("DTT slice samples cannot be downgraded to a node-point figure.")
        if figure_format in (cls.NODE_FIGURE_FORMAT, cls.SAMPLE_FIGURE_FORMAT, cls.FIGURE_FORMAT):
            for item in payload["per_tree"]:
                cls._validate_points(path.parent, item, config, len(groups))
                if figure_format in (cls.SAMPLE_FIGURE_FORMAT, cls.FIGURE_FORMAT):
                    cls._validate_slice_samples(path.parent, item, config, len(groups))
            if figure_format in (cls.SAMPLE_FIGURE_FORMAT, cls.FIGURE_FORMAT) and sum(
                    item["slice_samples_rows"] for item in payload["per_tree"]) > cls.MAX_SAMPLE_ROWS:
                raise ValueError("DTT saved slice-sample cloud exceeds the point limit.")
        if figure_format == cls.FIGURE_FORMAT:
            if payload["method"].get("split_weights") != cls.SPLIT_WEIGHTS[config.split_method]:
                raise ValueError("DTT saved endpoint weighting does not match its settings.")
            for item in payload["per_tree"]:
                records = {}
                for name in ("request", "completion"):
                    if name not in item or name + "_sha256" not in item:
                        raise ValueError("DTT effective-method provenance is incomplete.")
                    source = (path.parent / item[name]).resolve()
                    if (path.parent.resolve() not in source.parents or not source.is_file() or
                            cls.sha256(source) != item[name + "_sha256"]):
                        raise ValueError("DTT effective-method provenance is missing or modified.")
                    records[name] = json.loads(source.read_text(encoding="utf-8"))
                request, complete = records["request"], records["completion"]
                saved_estimates = bool(payload["method"].get("reconstruction"))
                if (saved_estimates != (request.get("reconstruction_format") == cls.ASR_FORMAT) or
                        saved_estimates != (complete.get("node_estimator") == "saved_reconstruction")):
                    raise ValueError("DTT reconstruction provenance contradicts the native estimator.")
                if (request.get("format") != "rasp5_dtt_request_v1" or
                        request.get("config") != config.to_preset_dict() or
                        complete.get("format") != "rasp5_dtt_tree_v1" or complete.get("status") != "completed" or
                        complete.get("split_method") != config.split_method or
                        complete.get("seed") != item["seed"] or request.get("seed") != item["seed"]):
                    raise ValueError("DTT saved settings contradict the actual native request or completion.")
            cls._validate_observed_points(path.parent, payload["method"].get("observed_points"),
                                          config, groups, payload["per_tree"])
        if payload["method"].get("reconstruction") is not None:
            source = cls._validate_reconstruction_result(path.parent, payload, config)
        if payload["method"].get("interactive_plot") is not None:
            if not payload["method"].get("reconstruction") or figure_format != cls.FIGURE_FORMAT:
                raise ValueError("Interactive DTT needs an explicit saved reference reconstruction.")
            interactive = payload["method"]["interactive_plot"]
            if (interactive.get("format") != cls.INTERACTIVE_FORMAT or
                    interactive.get("basis") != "saved_reference_endpoints"):
                raise ValueError("Unsupported interactive DTT plot format.")
            manifest = (path.parent / interactive["manifest"]).resolve()
            if (path.parent.resolve() not in manifest.parents or
                    cls.sha256(manifest) != interactive["manifest_sha256"]):
                raise ValueError("Interactive DTT plot geometry is missing or modified.")
        return DTTResult(config=config, rows=rows, per_tree=payload["per_tree"], warnings=payload["warnings"],
                         method=payload["method"], input_tree_count=payload["input_tree_count"], run_directory=str(path.parent))

    @classmethod
    def _validate_reconstruction_result(cls, directory, payload, config):
        from ete3 import Tree
        metadata = payload["method"]["reconstruction"]
        source_path = (directory / metadata["path"]).resolve()
        if (metadata.get("format") != cls.ASR_FORMAT or directory.resolve() not in source_path.parents or
                cls.sha256(source_path) != metadata["sha256"]):
            raise ValueError("Saved DTT reconstruction is missing, modified or unsupported.")
        source = json.loads(source_path.read_text(encoding="utf-8"))
        names = sorted(source["original_tip_values"])
        matrix = StateMatrix([], names, [config.trait_column],
            [{"Name": n, config.trait_column: source["original_tip_values"][n]} for n in names], "")
        tree = Tree(source["reference_tree"], format=1)
        cls.validate_reconstruction(source, tree, matrix, config)
        if (payload["input_tree_count"] != 1 or
                metadata["source_result_object_id"] != source["source_result_object_id"] or
                metadata["source_result_sha256"] != source["source_result_sha256"]):
            raise ValueError("DTT reconstruction source identity is inconsistent.")
        item = payload["per_tree"][0]
        request = json.loads((directory / item["request"]).read_text(encoding="utf-8"))
        complete = json.loads((directory / item["completion"]).read_text(encoding="utf-8"))
        if request.get("reconstruction_format") != cls.ASR_FORMAT or complete.get("node_estimator") != "saved_reconstruction":
            raise ValueError("Saved DTT estimates do not match the actual native estimator.")
        # Native IDs are joined through descendant clades, never display-node numbers.
        with (directory / item["sample_branches"]).open(encoding="utf-8") as stream:
            branches = list(csv.DictReader(stream, delimiter="\t"))
        with (directory / item["points"]).open(encoding="utf-8") as stream:
            points = {int(row["node_id"]): row for row in csv.DictReader(stream, delimiter="\t")}
        children = {}
        for branch in branches:
            children.setdefault(int(branch["ancestor_node"]), []).append(int(branch["descendant_node"]))
        def taxa(node):
            row = points[node]
            if row["kind"] == "observed_tip":
                return [row["taxon"]]
            return sorted(itertools.chain.from_iterable(taxa(child) for child in children[node]))
        for node, row in points.items():
            expected = (source["tip_values"][row["taxon"]] if row["kind"] == "observed_tip" else
                        source["node_values"]["|".join(taxa(node))])
            if (row["kind"] not in ("observed_tip", "reconstruction_node") or
                    not math.isclose(float(row["analysis_value"]), expected, rel_tol=1e-13, abs_tol=1e-13)):
                raise ValueError("DTT endpoint values disagree with their saved reconstruction.")
        return source

    @staticmethod
    def write_json(path, payload):
        Path(path).write_text(json.dumps(payload, ensure_ascii=True, indent=2, allow_nan=False), encoding="utf-8")

    @staticmethod
    def sha256(path):
        digest = hashlib.sha256()
        with Path(path).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def export_csv(result, path):
        fields = ["time", "tree_count", "lineage_count_min", "lineage_count_max", "replicate_count"]
        fields += [key for key in result.rows[0] if key not in fields and (
            result.has_groups or not key.startswith(("within", "between")))]
        aliases = {key: key for key in fields}
        for index, group in enumerate(result.method["groups"] if result.has_groups else []):
            for stat in ("mean", "median", "lower", "upper"):
                aliases["within_g%s_%s" % (index, stat)] = "within[%s]_%s" % (group["name"], stat)
        with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[aliases[key] for key in fields])
            writer.writeheader()
            writer.writerows({aliases[key]: "NA" if row[key] is None else row[key] for key in fields} for row in result.rows)

    @classmethod
    def export_samples_csv(cls, result, path):
        if result.method.get("figure_format") not in (cls.SAMPLE_FIGURE_FORMAT, cls.FIGURE_FORMAT):
            raise ValueError("This saved DTT result has no time-slice sample cloud. Run a new analysis.")
        directory = Path(result.run_directory)
        for item in result.per_tree:
            cls._validate_slice_samples(directory, item, result.config, len(result.method["groups"]))
        fields = ["tree_index"] + cls.SAMPLE_COLUMNS
        sources = {(directory / item["slice_samples"]).resolve() for item in result.per_tree}
        if Path(path).resolve() in sources:
            raise ValueError("DTT sample export cannot overwrite its saved source table.")
        with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for item in result.per_tree:
                with (directory / item["slice_samples"]).open(encoding="utf-8", newline="") as source:
                    for index, row in enumerate(csv.DictReader(source, delimiter="\t")):
                        if index % 1000 == 0:
                            check_cancelled()
                        row["tree_index"] = item["tree_index"]
                        writer.writerow(row)
