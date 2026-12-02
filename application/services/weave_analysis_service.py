"""Saved-history State x Event workflow; no likelihood fitting or p values."""
import csv
import json
import math
import random
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from application.services.analysis_link_service import AnalysisLinkService
from application.services.weave_statistics import compare_histories, ratio, summarize
from application.services.weave_specification import (
    SPEC_FILE, attach_spec, read_spec, resolve_spec, source_identity, validate_execution)
from domain.models.weave_config import WeaveConfig
from infrastructure.task_cancellation import check_cancelled
from infrastructure.weave.history_sources import RHistories, RustHistories
from infrastructure.weave.trait_sources import read_trait_histories, trait_provenance


class WeaveAnalysisService:
    FORMAT = "rasp5_weave_state_event"
    VERSION = 2
    NOTE = ("Descriptive association conditional on separately fitted history models. "
            "History quantiles are not confidence or credible intervals for a joint association parameter. "
            "No null calibration or p value. Finite-only RR summaries exclude separately reported infinite/unavailable ratios.")

    def __init__(self, projects, rscript_resolver=None, site_library_resolver=None):
        self.projects = projects
        self.links = AnalysisLinkService(projects)
        self.rscript_resolver = rscript_resolver
        self.site_library_resolver = site_library_resolver

    @staticmethod
    def write_json(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True,
                                   allow_nan=False), encoding="utf-8")

    def analyze(self, project, config, directory, progress_callback=None):
        config.validate()
        output = Path(directory)
        output.mkdir(parents=True, exist_ok=True)
        if (output / "request.json").exists() or (output / "weave-result.json").exists():
            raise ValueError("Use a new run directory; this directory already contains a Weave result.")
        progress = progress_callback or (lambda *args: None)
        self.write_json(output / "request.json", dict(format="rasp5_weave_request_v1", **asdict(config)))
        progress(0, 100, "Validating saved trait histories...")
        trait = read_trait_histories(self.links, project, config.trait_history_id)
        labels = {key: row["label"] for key, row in trait.states.items()}
        if len(labels) != 2 or len(set(labels.values())) != 2 or config.state_one not in labels.values():
            raise ValueError("State x Event requires exactly two trait states and a valid focal state.")
        graph = self.links.graph([dict(id=key, label=row["label"], age=row["age"]) for key, row in trait.nodes.items()],
            [dict(id=key, parent=row["parent"], child=row["child"], length=row["length"]) for key, row in trait.edges.items()])
        context = self.links.bsm(project, config.bsm_history_id)
        self.links.compatible(graph, context.graph)
        progress(10, 100, "Validating BSM histories and saved geographic model...")
        if context.backend == "biogeo-rs":
            geography = RustHistories(project, self.projects, context, output)
        else:
            if self.rscript_resolver is None:
                raise ValueError("The bundled R backend is required to read this saved R BSM model.")
            geography = RHistories(project, self.projects, context, output, self.rscript_resolver(),
                self.site_library_resolver() if self.site_library_resolver else None)
        paths = [trait.path] + [trait.root / entry["path"] for entry in trait.metadata["files"]] + geography.paths
        source_manifest = self.links._manifest(project, paths)
        opportunity = dict(available=geography.opportunity is not None, reason=geography.reason,
                           weights=geography.opportunity, provenance=geography.provenance)
        states = {"0": next(value for value in labels.values() if value != config.state_one), "1": config.state_one}
        spec = resolve_spec("state_event", config, trait, graph, geography, source_manifest, states, opportunity)
        self.write_json(output / SPEC_FILE, spec.to_dict())
        results = self.execute_spec(spec, trait, graph, geography, source_identity(config, source_manifest),
            lambda done, total: progress(20 + int(70 * done / total), 100, "Aligning and comparing saved histories..."))
        config = spec.execution_config("state_event")
        pairs = [(row["trait_sample"], row["bsm_sample"]) for row in results]
        trait_ids = sorted(trait.samples)
        # Detect source replacement while a long-running comparison is in flight.
        if source_manifest != self.links._manifest(project, paths):
            raise ValueError("A source file changed during analysis; no result was accepted.")
        self.write_json(output / "opportunities.json", opportunity)
        self.write_pairs(output / "history-pairs.csv", results)
        result = dict(format=self.FORMAT, version=self.VERSION, status="completed", note=self.NOTE,
            config=asdict(config), event_definition="anagenetic_range_expansion_one_area", scope="whole_tree",
            state_labels={"0": next(value for value in labels.values() if value != config.state_one), "1": config.state_one},
            tree_fingerprint=graph.fingerprint, time_basis=self.links.TIME_BASIS,
            pair_sampling="independent_uniform_with_replacement_python_random_v1", unique_pairs=len(set(pairs)),
            available_histories=dict(trait=len(trait_ids), bsm=len(geography.sample_ids)),
            trait_backend=trait_provenance(trait),
            geography_backend=geography.provenance, opportunity=opportunity,
            summary=summarize(results), history_pairs=results, sources=source_manifest)
        attach_spec(result, spec)
        result["files"] = [dict(path=name, sha256=self.projects.sha256(output / name))
                           for name in ("request.json", "opportunities.json", "history-pairs.csv", SPEC_FILE)]
        check_cancelled()
        self.write_json(output / "weave-result.pending.json", result)
        self.read(output / "weave-result.pending.json")
        check_cancelled()
        (output / "weave-result.pending.json").replace(str(output / "weave-result.json"))
        progress(100, 100, "History comparison complete")
        return output / "weave-result.json"

    @classmethod
    def execute_spec(cls, spec, trait, graph, geography, identity, progress=None):
        config = validate_execution(spec, "state_event", trait, graph, geography, identity)
        return cls.compare_readers(trait, graph, geography, config.state_one, config.pairs, config.seed, progress)

    @staticmethod
    def compare_readers(trait, graph, geography, state_one, pair_count, seed, progress=None):
        """One identical K-pair aggregation for observed and refitted null data."""
        labels = {key: row["label"] for key, row in trait.states.items()}
        if len(labels) != 2 or len(set(labels.values())) != 2 or state_one not in labels.values():
            raise ValueError("State x Event requires exactly two trait states and a valid focal state.")
        focal = next(key for key, value in labels.items() if value == state_one)
        rng = random.Random(seed)
        trait_ids = sorted(trait.samples)
        pairs = [(rng.choice(trait_ids), rng.choice(geography.sample_ids)) for _ in range(pair_count)]
        scheduled = defaultdict(list)
        for index, (x, y) in enumerate(pairs):
            scheduled[y].append((index, x))
        results = [None] * len(pairs)
        for index, (sample, history) in enumerate(geography.histories()):
            check_cancelled()
            for pair_index, trait_sample in scheduled[sample]:
                intervals = defaultdict(list)
                for row in trait.sample(trait_sample)["intervals"]:
                    edge = graph.clades[graph.edges[str(row["edge"])]]
                    intervals[edge].append(dict(older=row["older_age"], younger=row["younger_age"], state=row["state"]))
                for values in intervals.values():
                    values.sort(key=lambda row: -row["older"])
                stats = compare_histories(dict(intervals), history, focal, geography.opportunity)
                results[pair_index] = dict(pair=pair_index + 1, trait_sample=trait_sample, bsm_sample=sample, **stats)
            if progress:
                progress(index + 1, len(geography.sample_ids))
        if any(row is None for row in results):
            raise ValueError("Not all requested BSM history pairs were available.")
        return results

    @staticmethod
    def write_pairs(path, rows):
        fields = [key for key in rows[0] if key != "excluded_branch_events"] + ["excluded_branch_events"]
        with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                check_cancelled()
                writer.writerow(dict(row, excluded_branch_events=json.dumps(row["excluded_branch_events"], sort_keys=True)))

    @classmethod
    def read(cls, path):
        path = Path(path)
        def nonfinite(value):
            raise ValueError("Non-finite JSON value in saved PhyloWeave result: " + value)
        result = json.loads(path.read_text(encoding="utf-8"), parse_constant=nonfinite)
        if (result.get("format") != cls.FORMAT or type(result.get("version")) is not int or result.get("version") not in (1, cls.VERSION)
                or result.get("status") != "completed"):
            raise ValueError("Unknown or incomplete PhyloWeave result format.")
        config = WeaveConfig(**result["config"])
        config.validate()
        for index, row in enumerate(result["history_pairs"], 1):
            if row["pair"] != index or any(type(row[key]) is not int or row[key] < 0 for key in ("N0", "N1")):
                raise ValueError("Invalid PhyloWeave history pair or event count.")
            for key in ("T0", "T1", "E0", "E1"):
                value = row[key]
                if value is None and key.startswith("E"):
                    continue
                if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise ValueError("Invalid PhyloWeave duration or opportunity.")
            for name, exposure in (("raw", "T"), ("adjusted", "E")):
                expected, status = ratio(row["N0"], row["N1"], row[exposure + "0"], row[exposure + "1"])
                value = row["RR_" + name]
                if (status != row["RR_" + name + "_status"] or (value is None) != (expected is None)
                        or (expected is not None and (not math.isfinite(value) or not math.isclose(value, expected, rel_tol=1e-12, abs_tol=1e-12)))):
                    raise ValueError("PhyloWeave rate ratio contradicts saved counts/exposures.")
            exposure = [row["E0"], row["E1"]]
            if not result["opportunity"]["available"]:
                expected, status = None, "unavailable_opportunity"
                if exposure != [None, None]:
                    raise ValueError("Unavailable opportunity has numeric exposure values.")
            else:
                if any(value is None for value in exposure) or any(value == 0 and row["N" + str(i)] > 0 for i, value in enumerate(exposure)):
                    raise ValueError("Saved event counts have no corresponding opportunity.")
                expected = row["N1"] - (row["N0"] + row["N1"]) * exposure[1] / sum(exposure) if sum(exposure) else 0.
                status = "estimable" if min(exposure) > 0 else "no_contrast"
            if row["U_status"] != status or row["U"] != expected:
                raise ValueError("PhyloWeave U contradicts saved counts/opportunities.")
        if len(result["history_pairs"]) != config.pairs or summarize(result["history_pairs"]) != result["summary"]:
            raise ValueError("PhyloWeave history pairs and summary disagree.")
        from infrastructure.phytools.trait_history_reader import sha256
        expected_files = {"request.json", "opportunities.json", "history-pairs.csv"}
        if result["version"] == cls.VERSION:
            expected_files.add(SPEC_FILE)
        if {row["path"] for row in result["files"]} != expected_files or len(result["files"]) != len(expected_files):
            raise ValueError("Incomplete PhyloWeave companion file manifest.")
        for row in result["files"]:
            actual = (path.parent / row["path"]).resolve()
            if actual.parent != path.parent.resolve() or sha256(actual) != row["sha256"]:
                raise ValueError("PhyloWeave companion file is missing or changed: " + row["path"])
        request = json.loads((path.parent / "request.json").read_text(encoding="utf-8"))
        if request != dict(format="rasp5_weave_request_v1", **result["config"]):
            raise ValueError("PhyloWeave request and effective settings disagree.")
        if json.loads((path.parent / "opportunities.json").read_text(encoding="utf-8")) != result["opportunity"]:
            raise ValueError("PhyloWeave opportunity records disagree.")
        read_spec(result, path, "state_event")
        return result
