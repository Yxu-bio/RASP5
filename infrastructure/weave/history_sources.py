"""Complete historical intervals and event-preserving adapters for Weave."""
import csv
import json
import math
import shutil
import subprocess
from collections import defaultdict
from itertools import groupby
from pathlib import Path

from application.services.analysis_link_service import AnalysisLinkService
from infrastructure.biogeo_rs.cli import BiogeoCLI, read_key_values, stable_fingerprint
from infrastructure.phytools.trait_history_reader import close
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.task_cancellation import cancellable_run, check_cancelled


def rows(path, delimiter=","):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=delimiter)
        for row in reader:
            check_cancelled()
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Malformed history table: %s" % path)
            yield row


def parameter_snapshot(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        version = stream.readline().strip()
        if version != "biogeo-parameter-table-v1":
            raise ValueError("Unknown saved geographic parameter format: " + version)
        reader = csv.DictReader(stream, delimiter="\t")
        if reader.fieldnames != ["name", "mode", "value", "min", "max", "transform", "expression"]:
            raise ValueError("Unknown saved geographic parameter columns.")
        values = list(reader)
        if not values or any(None in row or any(v is None for v in row.values()) for row in values):
            raise ValueError("Malformed saved geographic parameter table.")
        return dict(format=version, rows=values)


def settings_dependencies(fit):
    """Preserve matrices and other transitive input-bundle settings offline."""
    bundle = Path(fit).resolve() / "input-bundle"
    manifest = bundle / "files.tsv"
    if not manifest.is_file():
        return []
    saved, seen = [], set()
    for entry in rows(manifest, "\t"):
        if entry["kind"] != "dependency":
            continue
        path = (bundle / entry["path"]).resolve()
        if path in seen or bundle not in path.parents:
            raise ValueError("Duplicate or escaping geographic settings dependency.")
        seen.add(path)
        data = path.read_bytes()
        if stable_fingerprint(data) != entry["fingerprint"]:
            raise ValueError("Saved geographic settings dependency fingerprint is invalid.")
        # Retain a possible BOM and original line endings for fingerprint replay.
        saved.append(dict(entry=entry, text=data.decode("utf-8")))
    return saved


class SampleRows:
    def __init__(self, source, key="sample"):
        self.groups = iter(groupby(source, lambda row: int(row[key])))
        self.current = next(self.groups, (None, []))

    def take(self, sample):
        key, records = self.current
        if key is not None and key < sample:
            raise ValueError("History table samples are repeated, unordered or unknown.")
        if key != sample:
            return []
        result = list(records)
        self.current = next(self.groups, (None, []))
        return result

    def finish(self):
        if self.current[0] is not None:
            raise ValueError("History tables contain unexpected extra samples.")


def segments_to_history(graph, segments, events, states):
    intervals = defaultdict(list)
    events_by_segment = defaultdict(list)
    normalized = []
    for row in events:
        events_by_segment[(row["edge"], row["segment"])].append(row)
    for row in segments:
        edge, index = row["edge"], row["segment"]
        if edge not in graph.edges:
            raise ValueError("Unknown BSM branch.")
        child = graph.edges[edge]
        clade = graph.clades[child]
        parent_age = graph.nodes[graph.parent[child]]["age"]
        older, younger = parent_age - row["start"], parent_age - row["end"]
        current, cursor = row["from"], older
        if (current not in states or row["to"] not in states or older < younger
                or not all(math.isfinite(value) for value in (older, younger))):
            raise ValueError("Invalid BSM segment states or duration.")
        group = events_by_segment.pop((edge, index), [])
        if len(group) != row["event_count"]:
            raise ValueError("BSM segment event count disagrees with its events.")
        for event in group:
            age = parent_age - event["elapsed"]
            if close(age, younger):
                age = younger
            if close(age, cursor):
                age = cursor
            if not math.isfinite(age) or not younger <= age <= cursor or event["from"] != current:
                raise ValueError("BSM event time or state continuity is invalid.")
            before, after = states[current], states[event["to"]]
            expected = ("range_expansion" if before and before & after == before and bin(after ^ before).count("1") == 1
                        else "local_extirpation" if before & after == after and bin(after ^ before).count("1") == 1
                        else "range_switching" if bin(before).count("1") == bin(after).count("1") == 1 and before != after
                        else None)
            if event["kind"] != expected:
                raise ValueError("BSM event kind contradicts its range transition.")
            intervals[clade].append(dict(older=cursor, younger=age, state=before, period=row["period"]))
            normalized.append(dict(edge=clade, age=age, kind=event["kind"], before=before, after=after))
            current, cursor = event["to"], age
        if current != row["to"]:
            raise ValueError("BSM events do not reach their segment endpoint.")
        intervals[clade].append(dict(older=cursor, younger=younger, state=states[current], period=row["period"]))
    if events_by_segment:
        raise ValueError("BSM events reference missing segments.")
    for edge, child in graph.edges.items():
        group = intervals[graph.clades[child]]
        group.sort(key=lambda row: -row["older"])
        if (not group or not close(group[0]["older"], graph.nodes[graph.parent[child]]["age"])
                or not close(group[-1]["younger"], graph.nodes[child]["age"])):
            raise ValueError("BSM history does not cover an entire branch.")
        for a, b in zip(group, group[1:]):
            if not close(a["younger"], b["older"]):
                raise ValueError("BSM intervals overlap or leave a gap.")
    return dict(intervals=dict(intervals), events=normalized)


class RustHistories:
    def __init__(self, project, projects, context, output):
        self.context, self.reader, self.graph = context, context.reader, context.graph
        self.sample_ids = list(range(self.reader.sample_count))
        self.states = {int(row["state_index"]): int(row["range_bits"]) for row in self.reader.iter_rows("states.tsv")}
        self.model_snapshot = dict(status="saved_history_metadata", metadata=self.reader.metadata,
            states=list(self.reader.iter_rows("states.tsv")), areas=list(self.reader.iter_rows("areas.tsv")),
            periods=list(self.reader.iter_rows("periods.tsv")),
            fit=dict(status="unknown", reason="saved_fit_binding_unavailable"))
        self.paths = sorted(self.reader.root.rglob("*.tsv"))
        cli = BiogeoCLI.current()
        capabilities, executable_sha = cli.handshake()
        text, _ = cli.run(["--error-format", "tsv", "bsm-inspect", "--bsm-result", str(self.reader.root), "--deep"],
            stdout_path=output / "bsm-inspect.tsv", stderr_path=output / "bsm-inspect.log")
        inspected = read_key_values(text, "biogeo-bsm-inspection-v1")
        if inspected.get("status") != "valid" or inspected.get("validation") != "deep" or inspected.get("run_status") != "complete":
            raise ValueError("BSM histories failed complete deep validation.")
        self.opportunity, self.reason = None, "Saved fit binding is unavailable; adjusted statistics were not calculated."
        self.provenance = dict(backend="biogeo-rs", engine_version=self.reader.metadata["engine_version"],
            inspector_version=capabilities["engine_version"], inspector_exe_sha256=executable_sha)
        run = project.run_by_id(context.item.generated_by_run_id)
        if not run.generated_config_path:
            return
        request_path = projects.resolve_relative_path(project, run.generated_config_path)
        request = json.loads(request_path.read_text(encoding="utf-8"))
        if request.get("format") != "rasp5_biogeo_rs_bsm_request_v1":
            return
        fit = projects.resolve_relative_path(project, request["source_fit"])
        text, _ = cli.run(["--error-format", "tsv", "analysis-result-inspect", "--analysis-result", str(fit), "--replay"],
            stdout_path=output / "fit-inspect.tsv", stderr_path=output / "fit-inspect.log")
        inspected = read_key_values(text, "biogeo-analysis-result-inspection-v2")
        if inspected.get("status") != "valid" or inspected.get("analysis_result_fingerprint") != self.reader.metadata.get("analysis_result_fingerprint"):
            raise ValueError("BSM and saved geographic fit do not have the same source fingerprint.")
        self.paths += [request_path] + sorted(path for path in fit.rglob("*") if path.is_file())
        inputs = list(rows(fit / "inputs.tsv", "\t"))
        roles = {row["role"]: row for row in inputs}
        self.model_snapshot["fit"] = dict(status="native_snapshot", inputs=inputs,
            tables={name: (list(rows(fit / name, "\t")) if name == "metadata.tsv" else parameter_snapshot(fit / name)) for name in
                    ("metadata.tsv", "resolved-parameters.tsv", "source-parameters.tsv") if (fit / name).is_file()},
            settings_inputs=[], settings_dependencies=settings_dependencies(fit))
        for item in inputs:
            if item["role"] in ("tree", "ranges"):
                continue
            source = (fit / item["path"]).resolve()
            if fit.resolve() not in source.parents or stable_fingerprint(source.read_bytes()) != item["fingerprint"]:
                raise ValueError("Saved model settings fingerprint or location is invalid.")
            self.model_snapshot["fit"]["settings_inputs"].append(dict(role=item["role"],
                path=item["path"], fingerprint=item["fingerprint"], text=source.read_text(encoding="utf-8-sig")))
        allowed = {"analysis_request", "tree", "ranges", "source_parameters", "extirpation_multipliers", "dispersal_multipliers", "dispersal_strata"}
        meta = self.reader.metadata
        periods = list(self.reader.iter_rows("periods.tsv"))
        if (set(roles) - allowed or ("dispersal_strata" not in roles and len(periods) != 1) or
                any(row["has_state_constraint"] != "false" for row in periods) or
                float(meta.get("parameter_b", "1")) != 1 or
                float(meta.get("parameter_w", "1")) != 1 or
                any(float(meta.get("parameter_" + name, "0")) != 0 for name in ("x", "n", "u"))):
            self.reason = "This Rust fit uses strata, constraints or modifiers whose effective opportunity export is not yet supported. Raw statistics only."
            return
        count = int(meta["areas"])
        if "dispersal_strata" in roles:
            from infrastructure.biogeo_rs.bsm import _decode
            areas = [_decode(row["area"]) for row in self.reader.iter_rows("areas.tsv")]
            try:
                self.opportunity = stratified_opportunities(fit, roles, periods, areas, self.states.values())
            except NotImplementedError as exc:
                self.reason = str(exc)
                return
            self.reason = ""
            self.provenance["opportunity_basis"] = "per_q_index_sum_source_to_target_multipliers_over_legal_expansions_unit_d"
            return
        matrix = [[1.0 for j in range(count)] for i in range(count)]
        if "dispersal_multipliers" in roles:
            item = roles["dispersal_multipliers"]
            path = (fit / item["path"]).resolve()
            if fit.resolve() not in path.parents or stable_fingerprint(path.read_bytes()) != item["fingerprint"]:
                raise ValueError("Geographic matrix fingerprint or location is invalid.")
            from infrastructure.biogeo_rs.bsm import _decode
            areas = [_decode(row["area"]) for row in self.reader.iter_rows("areas.tsv")]
            lines = [line.split() for line in path.read_text(encoding="utf-8-sig").splitlines()
                     if line.strip() and not line.lstrip().startswith("#")]
            if not lines or lines[0][1:] != areas or [row[0] for row in lines[1:]] != areas:
                raise ValueError("Saved dispersal matrix has a different area dictionary.")
            matrix = [[float(value) for value in row[1:]] for row in lines[1:]]
            if any(len(row) != count or any(not math.isfinite(x) or x < 0 for x in row) for row in matrix):
                raise ValueError("Invalid saved dispersal multipliers.")
        self.opportunity = {0: expansion_opportunities(self.states.values(), count, matrix)}
        self.reason = ""
        self.provenance["opportunity_basis"] = "sum_source_to_target_multipliers_over_legal_expansions_unit_d"

    def histories(self):
        segments = SampleRows(self.reader.iter_rows("branch_segments.tsv"))
        events = SampleRows(self.reader.iter_rows("anagenetic_events.tsv"))
        for sample in self.sample_ids:
            check_cancelled()
            ss = [dict(edge=row["edge"], segment=int(row["segment"]), period=int(row["q_index"]),
                       start=float(row["start_time_from_parent"]), end=float(row["end_time_from_parent"]),
                       **{"from": int(row["start_state_index"]), "to": int(row["end_state_index"]),
                          "event_count": int(row["event_count"])}) for row in segments.take(sample)]
            es = [dict(edge=row["edge"], segment=int(row["segment"]), elapsed=float(row["time_from_parent"]),
                       kind=row["event_kind"], **{"from": int(row["from_state_index"]), "to": int(row["to_state_index"])})
                  for row in events.take(sample)]
            yield sample, segments_to_history(self.graph, ss, es, self.states)
        segments.finish()
        events.finish()


def expansion_opportunities(states, area_count, matrix, allowed=None):
    states = set(states)
    allowed = states if allowed is None else set(allowed)
    result = {}
    for source in states:
        result[source] = math.fsum(matrix[a][b] for b in range(area_count)
            if source and source in allowed and not source & (1 << b) and (source | (1 << b)) in allowed
            for a in range(area_count) if source & (1 << a))
    return result


def stratified_opportunities(fit, roles, periods, areas, states):
    """Only explicit per-period dispersal matrices, bound to a replayed fit."""
    if "dispersal_multipliers" in roles:
        raise NotImplementedError("Combined static and period dispersal multipliers are not supported by Weave.")
    fit = Path(fit).resolve()
    item = roles["dispersal_strata"]
    path = (fit / item["path"]).resolve()
    if fit not in path.parents or stable_fingerprint(path.read_bytes()) != item["fingerprint"]:
        raise ValueError("Saved strata fingerprint or path is invalid")
    schedule = list(rows(path, "\t"))
    known = {"oldest_age", "matrix", "distance_matrix", "environment_distance_matrix", "area_sizes",
             "areas_allowed", "areas_adjacency", "allowed_ranges"}
    if not schedule or len(schedule) != len(periods):
        raise ValueError("Saved geographic schedule and BSM period count differ")
    bundle = fit / "input-bundle"
    entries = list(rows(bundle / "files.tsv", "\t"))
    files = {(bundle / row["path"]).resolve(): row for row in entries}
    if len(files) != len(entries):
        raise ValueError("Duplicate bundled input paths")
    state_list, result, previous = list(states), {}, 0.
    for index, (spec, period) in enumerate(zip(schedule, periods)):
        if set(spec) - known or not {"oldest_age", "matrix"} <= set(spec):
            raise ValueError("Unknown geographic schedule fields")
        if (any(v != "-" for k, v in spec.items() if k not in {"oldest_age", "matrix"})
                or spec["matrix"] == "-"):
            raise NotImplementedError("Weave epoch opportunities require explicit dispersal-only matrices; other period modifiers are not supported.")
        age = float(spec["oldest_age"])
        if (not math.isfinite(age) or age <= previous or int(period["q_index"]) != index or
                not close(age, float(period["oldest_age"])) or period["has_state_constraint"] != "false" or
                int(period["allowed_state_count"]) != len(state_list)):
            raise ValueError("BSM q_index, ages or allowed states differ from saved schedule")
        previous = age
        matrix_path = (path.parent / spec["matrix"]).resolve()
        entry = files.get(matrix_path)
        if (bundle not in matrix_path.parents or entry is None or entry["kind"] != "dependency" or
                entry["parent_role"] != "dispersal_strata" or
                stable_fingerprint(matrix_path.read_bytes()) != entry["fingerprint"]):
            raise ValueError("Saved epoch matrix fingerprint or location is invalid")
        lines = [line.split() for line in matrix_path.read_text(encoding="utf-8-sig").splitlines()
                 if line.strip() and not line.lstrip().startswith("#")]
        if not lines or lines[0] != ["from"] + areas or [r[0] for r in lines[1:]] != areas:
            raise ValueError("Saved epoch matrix area dictionary differs")
        matrix = [[float(x) for x in row[1:]] for row in lines[1:]]
        if any(len(row) != len(areas) or any(not math.isfinite(x) or x < 0 for x in row) for row in matrix):
            raise ValueError("Invalid epoch dispersal matrix")
        result[index] = expansion_opportunities(state_list, len(areas), matrix)
    return result


class RHistories:
    def __init__(self, project, projects, context, output, rscript, site_library=None):
        self.context, self.graph = context, context.graph
        self.root = projects.resolve_relative_path(project, context.item.metadata["bsm_directory"])
        summary_path = self.root / "bsm_summary.json"
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        if summary.get("format") != "rasp5_biogeobears_bsm_summary" or summary.get("version") != 1:
            raise ValueError("Unknown R BSM summary format.")
        self.sample_ids = list(range(1, int(summary["nummaps"]) + 1))
        if not self.sample_ids:
            raise ValueError("The R BSM result has no complete histories.")
        native = self.root / "BSM_inputs_file.Rdata"
        script = Path(__file__).with_name("export_r_opportunities.R")
        copied = output / script.name
        shutil.copy2(str(script), str(copied))
        exported = output / "r-opportunities.json"
        with (output / "opportunities.log").open("wb") as log:
            result = cancellable_run([str(rscript), "--vanilla", str(copied), str(native), str(exported)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=build_r_subprocess_environment(site_library),
                creationflags=no_console_creationflags())
        check_cancelled()
        if result.returncode:
            raise ValueError("Saved R BSM model could not be read: " +
                             (output / "opportunities.log").read_text(encoding="utf-8", errors="replace")[-1800:])
        data = json.loads(exported.read_text(encoding="utf-8"))
        if data.get("format") != "rasp5-r-bsm-opportunity-v1" or data["areas"] != summary["area_names"]:
            raise ValueError("Saved R BSM model has a different area dictionary.")
        self.states = dict(enumerate((int(value) for value in data["states"]), 1))
        self.model_snapshot = dict(status="native_snapshot", history_summary=summary, saved_model=data)
        self.reason = data["reason"]
        self.opportunity = None if self.reason else {0: dict(zip(self.states.values(), data["omega"]))}
        self.provenance = {key: data[key] for key in ("backend", "package_version", "r_version", "d", "basis")}
        self.provenance["rscript_sha256"] = projects.sha256(rscript)
        self.provenance["model_binding"] = "sibling_saved_BSM_inputs_file_with_analysis_time_sha256"
        self.provenance["time_reconstruction"] = "exact_branch_lengths_and_recorded_elapsed_event_time"
        self.provenance["native_node_age_rounding_digits"] = 7
        self.provenance["max_node_age_correction"] = max(
            abs(n["age"] - n["native_age"]) for n in self.graph.nodes.values())
        self.paths = [summary_path, native, self.root / "bsm_clado_events.csv", self.root / "bsm_ana_events.csv"]
        for entry in context.item.metadata.get("source_file_manifest", []):
            AnalysisLinkService(projects)._verify_file(project, entry)

    def histories(self):
        clado = SampleRows(rows(self.root / "bsm_clado_events.csv"), "sample_id")
        ana = SampleRows(rows(self.root / "bsm_ana_events.csv"), "sample_id")
        for sample in self.sample_ids:
            check_cancelled()
            endpoints = clado.take(sample)
            by_node = {row["node"]: row for row in endpoints}
            if len(endpoints) != len(self.graph.nodes) or set(by_node) != set(self.graph.nodes):
                raise ValueError("R BSM sample omits or duplicates tree nodes.")
            if any(not close(row["time_bp"], self.graph.nodes[key]["native_age"])
                   for key, row in by_node.items()):
                raise ValueError("R BSM recorded node ages change between histories.")
            es = []
            for row in ana.take(sample):
                if row["parent_br"] not in self.graph.edges or self.graph.edges[row["parent_br"]] != row["nodenum_at_top_of_branch"]:
                    raise ValueError("R BSM event branch and child node disagree.")
                kind = {"d": "range_expansion", "e": "local_extirpation", "a": "range_switching"}.get(row["event_type"])
                if kind is None:
                    raise ValueError("Unsupported R BSM event kind: " + row["event_type"])
                edge = row["parent_br"]
                child = self.graph.edges[edge]
                elapsed = AnalysisLinkService.r_event_elapsed(row, self.graph.nodes[child])
                es.append(dict(edge=edge, segment=0, elapsed=elapsed, kind=kind,
                    **{"from": int(row["current_rangenum_1based"]), "to": int(row["new_rangenum_1based"])}))
            es.sort(key=lambda row: (row["edge"], row["elapsed"]))
            event_counts = defaultdict(int)
            for event in es:
                event_counts[event["edge"]] += 1
            ss = []
            for edge, child in self.graph.edges.items():
                row, parent = by_node[child], by_node[self.graph.parent[child]]
                length = self.graph.nodes[child]["length"]
                if (row["parent_br"] != edge or row["ancestor"] != self.graph.parent[child]
                        or not close(row["edge.length"], length)):
                    raise ValueError("R BSM effective tree changes between histories.")
                corner = "samp_LEFT_dcorner" if parent["left_desc_nodes"] == child else "samp_RIGHT_dcorner" if parent["right_desc_nodes"] == child else None
                if corner is None or int(parent[corner]) != int(row["sampled_states_AT_brbots"]):
                    raise ValueError("R BSM branch start disagrees with the sampled cladogenetic split.")
                ss.append(dict(edge=edge, segment=0, period=0, start=0.0, end=length,
                    **{"from": int(row["sampled_states_AT_brbots"]), "to": int(row["sampled_states_AT_nodes"]),
                       "event_count": event_counts[edge]}))
            yield sample, segments_to_history(self.graph, ss, es, self.states)
        clado.finish()
        ana.finish()
