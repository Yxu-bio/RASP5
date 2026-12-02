"""Saved-history coexistence with exact clade alignment and offline results."""
import csv
import json
import math
import random
from collections import defaultdict
from dataclasses import asdict
from itertools import zip_longest
from pathlib import Path

from application.services.analysis_link_service import AnalysisLinkService
from application.services.weave_analysis_service import WeaveAnalysisService
from application.services.weave_state_state_statistics import (
    MAX_PAIR_CELLS, compare_states, occupancy_statistics, summarize_states)
from application.services.weave_specification import (
    SPEC_FILE, attach_spec, read_spec, resolve_spec, source_identity, validate_execution)
from domain.models.weave_state_state_config import WeaveStateStateConfig
from infrastructure.phytools.trait_history_reader import sha256
from infrastructure.task_cancellation import check_cancelled
from infrastructure.weave.history_sources import RHistories, RustHistories
from infrastructure.weave.trait_sources import read_trait_histories, trait_provenance


class WeaveStateStateService(WeaveAnalysisService):
    FORMAT = "rasp5_weave_state_state"
    VERSION = 2
    COMPANIONS = ("request.json", "states.json", "history-pairs.csv", "state-pairs.csv")
    NOTE = ("Descriptive observed-trait x complete-geographic-range occupancy over lineage time. "
            "Dij = pij - pi*pj; D = sum(abs(Dij)). The marginal independence baseline is not a phylogenetic null. "
            "Quantiles describe separately reconstructed history pairs, not independent biological replicates "
            "or parameter confidence intervals. No calibrated p value or causal conclusion.")

    @staticmethod
    def dictionaries(trait, geography):
        if isinstance(geography, RustHistories):
            from infrastructure.biogeo_rs.bsm import _decode
            areas = [_decode(r["area"]) for r in geography.reader.iter_rows("areas.tsv")]
        else:
            areas = json.loads((geography.root / "bsm_summary.json").read_text(encoding="utf-8"))["area_names"]
        if not areas or len(set(areas)) != len(areas) or any(not isinstance(a, str) or not a for a in areas):
            raise ValueError("Invalid geographic area dictionary.")
        bits = sorted(set(geography.states.values()))
        if any(type(b) is not int or not 0 <= b < (1 << len(areas)) for b in bits):
            raise ValueError("Geographic range states do not match the area dictionary.")
        return dict(trait=[dict(id=s, label=trait.states[s]["label"]) for s in sorted(trait.states)],
            areas=areas, ranges=[dict(id=b, areas=[a for i, a in enumerate(areas) if b & (1 << i)],
                label=" + ".join(a for i, a in enumerate(areas) if b & (1 << i)) if b else "(null range)") for b in bits])

    def analyze(self, project, config, directory, progress_callback=None):
        config.validate()
        output = Path(directory)
        output.mkdir(parents=True, exist_ok=True)
        if (output / "request.json").exists() or (output / "weave-state-state.json").exists():
            raise ValueError("Use a new run directory for State x State.")
        progress = progress_callback or (lambda *args: None)
        request = dict(format="rasp5_weave_state_state_request_v1", **asdict(config))
        self.write_json(output / "request.json", request)
        progress(0, 100, "Validating observed trait histories...")
        trait = read_trait_histories(self.links, project, config.trait_history_id)
        graph = self.links.graph([dict(id=k, label=r["label"], age=r["age"]) for k, r in trait.nodes.items()],
            [dict(id=k, parent=r["parent"], child=r["child"], length=r["length"]) for k, r in trait.edges.items()])
        context = self.links.bsm(project, config.bsm_history_id)
        self.links.compatible(graph, context.graph)
        progress(10, 100, "Validating complete geographic histories...")
        if context.backend == "biogeo-rs":
            geography = RustHistories(project, self.projects, context, output)
        else:
            if self.rscript_resolver is None:
                raise ValueError("The bundled R backend is required to read saved R BSM histories.")
            geography = RHistories(project, self.projects, context, output, self.rscript_resolver(),
                self.site_library_resolver() if self.site_library_resolver else None)
        dictionaries = self.dictionaries(trait, geography)
        nx, ny = len(dictionaries["trait"]), len(dictionaries["ranges"])
        if nx < 2 or len({r["label"] for r in dictionaries["trait"]}) != nx or not ny:
            raise ValueError("State x State requires distinct observed trait labels and a complete range dictionary.")
        if nx * ny * config.pairs > MAX_PAIR_CELLS:
            raise ValueError("Too many history-pair state cells (limit %d). Reduce History pairs." % MAX_PAIR_CELLS)
        paths = [trait.path] + [trait.root / r["path"] for r in trait.metadata["files"]] + geography.paths
        sources = self.links._manifest(project, paths)
        spec = resolve_spec("state_state", config, trait, graph, geography, sources, dictionaries, "not_applicable")
        self.write_json(output / SPEC_FILE, spec.to_dict())
        results = self.execute_spec(spec, trait, graph, geography, source_identity(config, sources),
            lambda done, total: progress(20 + int(65 * done / total), 100, "Integrating joint state occupancy..."))
        config = spec.execution_config("state_state")
        dictionaries = spec.to_dict()["model_specification"]["binding"]["states"]
        trait_ids, bsm_ids = sorted(trait.samples), list(geography.sample_ids)
        pairs = [(row["trait_sample"], row["bsm_sample"]) for row in results]
        if sources != self.links._manifest(project, paths):
            raise ValueError("A source changed during state coexistence analysis; no result was accepted.")
        progress(86, 100, "Saving state coexistence tables...")
        result = dict(format=self.FORMAT, version=self.VERSION, status="completed", config=asdict(config),
            note=self.NOTE, scope="whole_tree", time_basis=self.links.TIME_BASIS,
            range_representation="complete_range", trait_state_view="observed", dictionaries=dictionaries,
            tree_fingerprint=graph.fingerprint, tree_total_time=math.fsum(r["length"] for r in trait.edges.values()),
            pair_sampling="independent_uniform_with_replacement_python_random_v1", unique_pairs=len(set(pairs)),
            sample_ids=dict(trait=trait_ids, bsm=bsm_ids), trait_backend=trait_provenance(trait),
            geography_backend=geography.provenance, sources=sources,
            summary=summarize_states(results), history_pairs=results)
        self.write_json(output / "states.json", dictionaries)
        for name in ("history-pairs.csv", "state-pairs.csv"):
            with (output / name).open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                for row in self.csv_rows(result, name):
                    check_cancelled()
                    writer.writerow(row)
        attach_spec(result, spec)
        result["files"] = [dict(path=n, sha256=sha256(output / n)) for n in self.COMPANIONS + (SPEC_FILE,)]
        pending = output / "weave-state-state.pending.json"
        self.write_json(pending, result)
        progress(95, 100, "Validating saved state coexistence result...")
        self.read(pending)
        check_cancelled()
        path = output / "weave-state-state.json"
        pending.replace(str(path))
        progress(100, 100, "State coexistence complete")
        return path

    @classmethod
    def execute_spec(cls, spec, trait, graph, geography, identity, progress=None):
        config = validate_execution(spec, "state_state", trait, graph, geography, identity)
        dictionaries = spec.to_dict()["model_specification"]["binding"]["states"]
        if dictionaries != cls.dictionaries(trait, geography):
            raise ValueError("AnalysisSpec state dictionary differs from execution inputs.")
        xs, ys = [r["id"] for r in dictionaries["trait"]], [r["id"] for r in dictionaries["ranges"]]
        if len(xs) * len(ys) * config.pairs > MAX_PAIR_CELLS:
            raise ValueError("Too many history-pair state cells.")
        trait_ids, bsm_ids = sorted(trait.samples), list(geography.sample_ids)
        rng = random.Random(config.seed)
        pairs = [(rng.choice(trait_ids), rng.choice(bsm_ids)) for _ in range(config.pairs)]
        scheduled = defaultdict(list)
        for index, (x, y) in enumerate(pairs):
            scheduled[y].append((index, x))
        results = [None] * config.pairs
        for index, (y, history) in enumerate(geography.histories()):
            check_cancelled()
            for pair_index, x in scheduled[y]:
                intervals = defaultdict(list)
                for row in trait.sample(x)["intervals"]:
                    edge = graph.clades[graph.edges[str(row["edge"])]]
                    intervals[edge].append(dict(older=row["older_age"], younger=row["younger_age"], state=row["state"]))
                for values in intervals.values():
                    values.sort(key=lambda row: -row["older"])
                stats = compare_states(dict(intervals), history["intervals"], xs, ys)
                results[pair_index] = dict(pair=pair_index+1, trait_sample=x, bsm_sample=y, **stats)
            if progress:
                progress(index+1, len(bsm_ids))
        if any(r is None for r in results):
            raise ValueError("Not all requested history pairs were available.")
        return results

    @staticmethod
    def csv_rows(result, name):
        if name == "history-pairs.csv":
            keys = ("pair", "trait_sample", "bsm_sample", "total_time", "D", "status")
            yield keys
            for row in result["history_pairs"]:
                yield [row[k] for k in keys]
        else:
            yield ("pair", "trait_sample", "bsm_sample", "trait_state", "trait_label", "range_bits", "range_label",
                   "joint_time", "joint_proportion", "trait_marginal", "range_marginal", "Dij")
            for row in result["history_pairs"]:
                for i, x in enumerate(result["dictionaries"]["trait"]):
                    for j, y in enumerate(result["dictionaries"]["ranges"]):
                        yield [row["pair"], row["trait_sample"], row["bsm_sample"], x["id"], x["label"], y["id"], y["label"],
                               row["joint_time"][i][j], row["joint_proportion"][i][j],
                               row["trait_marginal"][i], row["range_marginal"][j], row["departure"][i][j]]

    @classmethod
    def read(cls, path):
        path = Path(path)
        def invalid(value):
            raise ValueError("Non-finite value in state coexistence result: " + value)
        result = json.loads(path.read_text(encoding="utf-8"), parse_constant=invalid)
        if (result.get("format") != cls.FORMAT or type(result.get("version")) is not int
                or result.get("version") not in (1, cls.VERSION) or result.get("status") != "completed"):
            raise ValueError("Unknown or incomplete State x State result format.")
        config = WeaveStateStateConfig(**result["config"])
        config.validate()
        if (result["scope"], result["time_basis"], result["range_representation"], result["trait_state_view"], result["pair_sampling"]) != (
                "whole_tree", AnalysisLinkService.TIME_BASIS, "complete_range", "observed",
                "independent_uniform_with_replacement_python_random_v1"):
            raise ValueError("Unsupported state coexistence semantics.")
        ds = result["dictionaries"]
        xs, ys = ds["trait"], ds["ranges"]
        if (len(xs) < 2 or not ys or len(set(ds["areas"])) != len(ds["areas"]) or not ds["areas"]
                or any(not isinstance(s, str) or not s for s in ds["areas"])
                or len({r["label"] for r in xs}) != len(xs)
                or any(not isinstance(r["label"], str) or not r["label"] for r in xs)):
            raise ValueError("Invalid saved state dictionaries.")
        for values in (xs, ys):
            ids = [r["id"] for r in values]
            if any(type(i) is not int or i < 0 for i in ids) or ids != sorted(set(ids)):
                raise ValueError("Invalid state dictionary identifiers.")
        for r in ys:
            areas = [a for i, a in enumerate(ds["areas"]) if r["id"] & (1 << i)]
            if r["id"] >= (1 << len(ds["areas"])) or r["areas"] != areas or r["label"] != (" + ".join(areas) if areas else "(null range)"):
                raise ValueError("Range label contradicts its saved area bits.")
        if len(xs) * len(ys) * config.pairs > MAX_PAIR_CELLS or len(result["history_pairs"]) != config.pairs:
            raise ValueError("Invalid or excessive number of state coexistence pairs.")
        ids = result["sample_ids"]
        for key in ("trait", "bsm"):
            if not ids[key] or any(type(v) is not int or v < 0 for v in ids[key]) or ids[key] != sorted(set(ids[key])):
                raise ValueError("Invalid history sample dictionary.")
        rng = random.Random(config.seed)
        pairs = [(rng.choice(ids["trait"]), rng.choice(ids["bsm"])) for _ in range(config.pairs)]
        for index, row in enumerate(result["history_pairs"]):
            check_cancelled()
            if (type(row["pair"]) is not int or row["pair"] != index+1
                    or type(row["trait_sample"]) is not int or type(row["bsm_sample"]) is not int
                    or (row["trait_sample"], row["bsm_sample"]) != pairs[index]):
                raise ValueError("Saved history pairing contradicts the pairing seed.")
            if len(row["joint_time"]) != len(xs) or any(len(r) != len(ys) for r in row["joint_time"]):
                raise ValueError("Joint occupancy dimensions differ from state dictionaries.")
            expected = occupancy_statistics(row["joint_time"])
            if any(row.get(k) != v for k, v in expected.items()):
                raise ValueError("State statistics contradict saved joint occupancy durations.")
            if not math.isclose(row["total_time"], result["tree_total_time"], rel_tol=1e-10, abs_tol=1e-12):
                raise ValueError("Joint occupancy does not cover the saved total tree time.")
        if len(set(pairs)) != result["unique_pairs"] or summarize_states(result["history_pairs"]) != result["summary"]:
            raise ValueError("State coexistence summary disagrees with its history pairs.")
        files = result["files"]
        companions = cls.COMPANIONS + ((SPEC_FILE,) if result["version"] == cls.VERSION else ())
        if len(files) != len(companions) or {r["path"] for r in files} != set(companions):
            raise ValueError("Incomplete State x State companion manifest.")
        for r in files:
            actual = (path.parent / r["path"]).resolve()
            if actual.parent != path.parent.resolve() or sha256(actual) != r["sha256"]:
                raise ValueError("State coexistence companion file is missing or changed: " + r["path"])
        if json.loads((path.parent / "request.json").read_text(encoding="utf-8")) != dict(
                format="rasp5_weave_state_state_request_v1", **result["config"]):
            raise ValueError("State coexistence request disagrees with effective settings.")
        if json.loads((path.parent / "states.json").read_text(encoding="utf-8")) != ds:
            raise ValueError("State coexistence dictionaries disagree.")
        for name in ("history-pairs.csv", "state-pairs.csv"):
            with (path.parent / name).open(encoding="utf-8-sig", newline="") as stream:
                for actual, expected in zip_longest(csv.reader(stream), cls.csv_rows(result, name)):
                    check_cancelled()
                    if expected is None or actual != [str(v) for v in expected]:
                        raise ValueError("Saved state coexistence CSV disagrees with its result.")
        read_spec(result, path, "state_state")
        return result

