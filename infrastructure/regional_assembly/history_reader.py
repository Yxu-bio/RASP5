"""Validated event accounting from R/Rust BSM; never reconstruct from pie charts."""
import json
import math
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from application.services.analysis_link_service import AnalysisLinkService
from infrastructure.biogeo_rs.bsm import _decode
from infrastructure.biogeo_rs.cli import BiogeoCLI, read_key_values
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.task_cancellation import cancellable_run, check_cancelled
from infrastructure.weave.history_sources import RHistories, RustHistories, SampleRows, rows
from infrastructure.regional_assembly.r_stratified import bsm_context, load_stratified_pool


class _RustReader(RustHistories):
    """Reuse the event-preserving iterator, not Weave's model/opportunity work."""
    def __init__(self, context, output):
        self.reader, self.graph = context.reader, context.graph
        self.sample_ids = list(range(self.reader.sample_count))
        self.states = {int(r["state_index"]): int(r["range_bits"]) for r in self.reader.iter_rows("states.tsv")}
        area_rows = list(self.reader.iter_rows("areas.tsv"))
        if [int(r["area_index"]) for r in area_rows] != list(range(len(area_rows))):
            raise ValueError("Native area dictionary is not in range-bit order.")
        self.areas = [_decode(r["area"]) for r in area_rows]
        self.paths = sorted(p for p in self.reader.root.rglob("*.tsv") if p.is_file())
        cli = BiogeoCLI.current()
        info, digest = cli.handshake()
        stdout, _ = cli.run(["--error-format", "tsv", "bsm-inspect", "--bsm-result", str(self.reader.root), "--deep"],
            stdout_path=output / "inspect.tsv", stderr_path=output / "inspect.log")
        inspected = read_key_values(stdout, "biogeo-bsm-inspection-v1")
        if inspected.get("status") != "valid" or inspected.get("validation") != "deep" or inspected.get("run_status") != "complete":
            raise ValueError("Regional assembly requires complete, deeply validated BSM histories.")
        self.provenance = dict(backend="biogeo-rs", metadata=self.reader.metadata,
            inspector_version=info["engine_version"], inspector_sha256=digest)


class _RReader(RHistories):
    def __init__(self, context, projects, project, output, rscript, site_library):
        self.graph = context.graph
        self.root = projects.resolve_relative_path(project, context.item.metadata["bsm_directory"])
        summary = json.loads((self.root / "bsm_summary.json").read_text(encoding="utf-8"))
        if summary.get("format") != "rasp5_biogeobears_bsm_summary" or summary.get("version") != 1:
            raise ValueError("Unknown R BSM summary format.")
        self.sample_ids = list(range(1, int(summary["nummaps"])+1))
        self.areas = summary["area_names"]
        native = self.root / "BSM_inputs_file.Rdata"
        if rscript is None:
            raise ValueError("Reading native R histories requires RASP5's bundled R runtime.")
        script = Path(__file__).with_name("export_r_states.R")
        copied, exported = output / script.name, output / "r-states.json"
        shutil.copy2(str(script), str(copied))
        with (output / "states.log").open("wb") as log:
            done = cancellable_run([str(rscript), "--vanilla", str(copied), str(native), str(exported)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=build_r_subprocess_environment(site_library),
                creationflags=no_console_creationflags())
        check_cancelled()
        if done.returncode:
            raise ValueError("Could not read saved R BSM states: " + (output / "states.log").read_text(encoding="utf-8", errors="replace")[-1600:])
        data = json.loads(exported.read_text(encoding="utf-8"))
        if data.get("format") != "rasp5-regional-r-states-v1" or data["areas"] != self.areas:
            raise ValueError("R BSM dictionaries disagree.")
        if hasattr(context, "stratified_signatures") and data.get("period_count") != len({k[0] for k in context.stratified_signatures}):
            raise ValueError("R saved model periods and history pieces disagree.")
        self.states = dict(enumerate(map(int, data["states"]), 1))
        self.paths = [native, self.root / "bsm_summary.json", self.root / "bsm_clado_events.csv", self.root / "bsm_ana_events.csv"]
        self.provenance = dict(backend="BioGeoBEARS R", states_export=data, summary=summary,
            rscript_sha256=projects.sha256(rscript), time_basis="exact branch lengths and elapsed event time")
        for entry in context.item.metadata.get("source_file_manifest", []):
            AnalysisLinkService(projects)._verify_file(project, entry)


def load_pool(projects, project, source, output, rscript=None, site_library=None, progress=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    context = bsm_context(projects, project, source["object_id"])
    reader = (_RustReader(context, output) if context.backend == "biogeo-rs" else
              _RReader(context, projects, project, output, rscript, site_library))
    if not reader.sample_ids or set(reader.areas) != set(source["area_mapping"]):
        raise ValueError("Shared-area mapping must cover exactly the native areas of " + source["clade"])
    if len(set(reader.areas)) != len(reader.areas) or any(not a for a in reader.areas):
        raise ValueError("Invalid native area dictionary.")
    if hasattr(context, "stratified_signatures"):
        return load_stratified_pool(context, reader, source, progress)
    mapping, scale, graph = source["area_mapping"], source["ma_per_unit"], context.graph
    def area_set(bits):
        if bits < 0 or bits >= (1 << len(reader.areas)):
            raise ValueError("BSM range exceeds the area dictionary.")
        return [mapping[a] for i, a in enumerate(reader.areas) if bits & (1 << i)]
    children = defaultdict(list)
    for child, parent in graph.parent.items():
        children[parent].append(child)
    if any(len(c) != 2 for c in children.values()):
        raise ValueError("Regional assembly currently requires bifurcating BSM trees.")
    source_rows, allocations = None, {}
    if context.backend == "biogeo-rs":
        clado = SampleRows(reader.reader.iter_rows("cladogenetic_splits.tsv"))
        node_rows = SampleRows(reader.reader.iter_rows("node_states.tsv"))
        child_order = {str(r["parent"]): {} for r in reader.reader.iter_rows("edges.tsv")}
        for row in reader.reader.iter_rows("edges.tsv"):
            child_order[str(row["parent"])][int(row["child_order"])] = str(row["child"])
        if context.source_root:
            from application.services.biogeo_rs_source_service import BiogeoRSSourceService
            item = project.object_by_id(source["object_id"])
            run = project.run_by_id(item.generated_by_run_id)
            req = json.loads(projects.resolve_relative_path(project, run.generated_config_path).read_text(encoding="utf-8"))
            mode = req.get("allocation_mode", "sample")
            inspected = BiogeoRSSourceService().analyze(fitted_result=req["source_fit"], bsm_result=req["source_bsm"],
                project_root=project.root_path, source_result=context.source_root.relative_to(Path(project.root_path).resolve()).as_posix(),
                allocation_mode=mode)
            allocated = inspected["reader"]
            stream = (allocated._probability_rows() if allocated.probability_allocation else ((row, None) for row in allocated.rows()))
            for row, candidates in stream:
                check_cancelled()
                sample = int(row["sample"])
                key = (("branch", row["edge"], int(row["event_ordinal"])) if row["event_scope"] == "anagenetic"
                       else ("node", row["node"]))
                if (sample, key) in allocations:
                    raise ValueError("Duplicate source allocation for one original BSM event.")
                route = None
                if candidates:
                    route = [(mapping[allocated.areas[int(r["source_area_index"])]], mapping[allocated.areas[int(r["target_area_index"])]], float(r["conditional_probability"])) for r in candidates]
                elif row["source_area_index"] != "NA" and row["target_area_index"] != "NA":
                    route = [(mapping[allocated.areas[int(row["source_area_index"])]], mapping[allocated.areas[int(row["target_area_index"])]], 1.)]
                allocations[(sample, key)] = dict(routes=route, allocation_undetermined=row["assignment_status"] == "undetermined",
                                                  allocation_status=row["assignment_status"],
                                                  allocation_reason=row.get("reason", "undetermined"))
            reader.paths += sorted(p for p in context.source_root.rglob("*.tsv") if p.is_file())
            reader.provenance["source_allocation"] = dict(metadata=allocated.metadata, complete=allocated.complete)
    else:
        clado = SampleRows(rows(reader.root / "bsm_clado_events.csv"), "sample_id")
        source_rows = SampleRows(rows(reader.root / "bsm_ana_events.csv"), "sample_id")
    pools, total_events, used_allocations = {}, 0, set()
    edge_by_child = {child: edge for edge, child in graph.edges.items()}
    for sample, history in reader.histories():
        check_cancelled()
        endpoints = clado.take(sample)
        if context.backend == "biogeo-rs":
            states = {r["node"]: reader.states[int(r["state_index"])] for r in node_rows.take(sample)}
            splits = {r["node"]: r for r in endpoints}
            if set(states) != set(graph.nodes) or set(splits) != set(children) or len(splits) != len(endpoints):
                raise ValueError("BSM samples must contain every node and every split exactly once.")
        else:
            by_node = {r["node"]: r for r in endpoints}
            states = {key: reader.states[int(r["sampled_states_AT_nodes"])] for key, r in by_node.items()}
            splits = {k: by_node[k] for k in children}
        root_state = area_set(states[graph.root])
        events = [dict(id="root", kind="root", age=graph.height*scale, before=[], after=[root_state])]
        for node, row in splits.items():
            before = area_set(states[node])
            if context.backend == "biogeo-rs":
                if reader.states[int(row["ancestor_state_index"])] != states[node]:
                    raise ValueError("Split ancestor disagrees with sampled node.")
                descendants = [child_order[node][i] for i in (0, 1)]
                bits = [reader.states[int(row[k])] for k in ("left_state_index", "right_state_index")]
            else:
                descendants = [row["left_desc_nodes"], row["right_desc_nodes"]]
                bits = [reader.states[int(row[k])] for k in ("samp_LEFT_dcorner", "samp_RIGHT_dcorner")]
            after = [area_set(b) for b in bits]
            for child, state in zip(descendants, bits):
                intervals = history["intervals"][graph.clades[child]]
                if intervals[0]["state"] != state or intervals[-1]["state"] != states[child]:
                    raise ValueError("BSM branch endpoints disagree with node states and splits.")
            gained = sorted(set(a for s in after for a in s) - set(before))
            event = dict(id="node:"+node, kind="node", age=graph.nodes[node]["age"]*scale, before=before, after=after,
                         dispersal_sources=before if gained else [], dispersal_targets=gained)
            if context.backend == "biogeo-rs":
                key = (sample, ("node", node))
                if key in allocations:
                    used_allocations.add(key)
                    event.update(allocations[key])
            elif row.get("clado_dispersal_from") in mapping and row.get("clado_dispersal_to") in mapping:
                event["routes"] = [(mapping[row["clado_dispersal_from"]], mapping[row["clado_dispersal_to"]], 1.)]
            events.append(event)
        r_ana = defaultdict(list)
        if source_rows:
            for row in source_rows.take(sample):
                r_ana[row["parent_br"]].append(row)
            for group in r_ana.values():
                group.sort(key=lambda r: float(r["event_time"]))
        ordinal = Counter()
        for row in history["events"]:
            child = graph.by_clade[tuple(row["edge"])]
            edge = edge_by_child[child]
            index = ordinal[edge]
            ordinal[edge] += 1
            before, after = area_set(row["before"]), area_set(row["after"])
            gained = sorted(set(after)-set(before))
            event = dict(id="branch:%s:%s" % (edge, index), kind="branch", age=row["age"]*scale, before=before, after=[after],
                         dispersal_sources=before if gained else [], dispersal_targets=gained)
            if context.backend == "biogeo-rs":
                key = (sample, ("branch", edge, index))
                if key in allocations:
                    used_allocations.add(key)
                    event.update(allocations[key])
            else:
                original = r_ana[edge][index]
                if original.get("ana_dispersal_from") in mapping and original.get("dispersal_to") in mapping:
                    event["routes"] = [(mapping[original["ana_dispersal_from"]], mapping[original["dispersal_to"]], 1.)]
            events.append(event)
        for node in graph.nodes:
            if node not in children and graph.nodes[node]["age"] > 1e-10:
                events.append(dict(id="tip:"+node, kind="termination", age=graph.nodes[node]["age"]*scale,
                                   before=area_set(states[node]), after=[]))
        for event in events:
            if event.get("routes") is not None:
                source_areas, target_areas = set(event["dispersal_sources"]), set(event["dispersal_targets"])
                routes = event["routes"]
                if (not routes or any(a not in source_areas or b not in target_areas or not math.isfinite(w) or w <= 0 for a, b, w in routes)
                        or not math.isclose(math.fsum(r[2] for r in routes), 1., rel_tol=1e-8, abs_tol=1e-10)):
                    raise ValueError("Saved source routes disagree with the original range-change event.")
        total_events += len(events)
        if total_events > 1000000:
            raise ValueError("More than one million normalized history events in one clade. Use a smaller BSM sample set.")
        pools[sample] = events
        if progress:
            progress(len(pools), len(reader.sample_ids))
    clado.finish()
    if context.backend == "biogeo-rs":
        node_rows.finish()
        if used_allocations != set(allocations):
            raise ValueError("Source allocations contain events absent from the normalized BSM histories.")
    elif source_rows:
        source_rows.finish()
    return dict(clade=source["clade"], group=source["group"], histories=pools, taxa=list(graph.clades[graph.root]),
                oldest=graph.height*scale, provenance=reader.provenance, paths=reader.paths, tree_fingerprint=graph.fingerprint)
