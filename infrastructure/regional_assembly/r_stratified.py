"""Join native R BSM tree pieces without treating period boundaries as splits."""
import csv
import math
from collections import defaultdict
from types import SimpleNamespace

from application.services.analysis_link_service import AnalysisLinkService
from infrastructure.task_cancellation import check_cancelled
from infrastructure.weave.history_sources import SampleRows, rows


STATIC = ("node", "node.type", "parent_br", "edge.length", "ancestor", "daughter_nds", "time_bp", "label")
PIECE = ("stratum", "piecenum", "piececlass", "time_top", "time_bot", "SUBnode", "SUBnode.type", "SUBdaughter_nds", "SUBedge.length", "fossils")
SPLITS = {"sympatry (y)", "subset (s)", "vicariance (v)", "founder (j)"}


def bsm_context(projects, project, object_id):
    links = AnalysisLinkService(projects)
    item = project.object_by_id(object_id)
    if item is None or item.object_type != "bsm_event_set":
        return links.bsm(project, object_id)
    item, path, run = links._required(project, object_id, ("bsm_event_set",))
    root = projects.resolve_relative_path(project, item.metadata["bsm_directory"])
    with (root / "bsm_clado_events.csv").open(encoding="utf-8-sig", newline="") as stream:
        table = csv.DictReader(stream)
        if "stratum" not in (table.fieldnames or []):
            return links.bsm(project, object_id)
        if not set(STATIC + PIECE + ("sample_id",)) <= set(table.fieldnames):
            raise ValueError("Stratified R BSM lacks its original-node and tree-piece mapping.")
        first, originals, signatures = None, {}, {}
        for row in table:
            check_cancelled()
            if first is None:
                first = row["sample_id"]
            if row["sample_id"] != first:
                break
            node = row["node"]
            static = tuple(row[k] for k in STATIC)
            if node in originals and originals[node] != static:
                raise ValueError("R time pieces disagree about the original tree.")
            originals[node] = static
            key = (row["stratum"], row["piecenum"], node)
            if key in signatures:
                raise ValueError("Duplicate R BSM tree piece.")
            signatures[key] = tuple(row[k] for k in STATIC + PIECE)
    records, edges = [], []
    for values in originals.values():
        row = dict(zip(STATIC, values))
        records.append(dict(id=row["node"], label=row["label"], native_age=float(row["time_bp"])))
        if row["node.type"] != "root":
            edges.append(dict(id=row["parent_br"], parent=row["ancestor"], child=row["node"], length=float(row["edge.length"])))
    graph = links.r_bsm_graph(records, edges)
    return SimpleNamespace(item=item, object_id=object_id, graph=graph, backend="BioGeoBEARS R", source_root=None,
        reader=None, input_ids=[object_id], paths=[path, root / "bsm_clado_events.csv", root / "bsm_ana_events.csv"],
        stratified_signatures=signatures)


def _rounded_time_equal(a, b):
    # Native R piece/event times are printed to seven decimals in several
    # fields. Allow at most three half-quanta, not a relative biological tolerance.
    return math.isfinite(a) and math.isfinite(b) and abs(a-b) <= 1.5e-7 + 8e-15*max(1., abs(a), abs(b))


def load_stratified_pool(context, reader, source, progress=None, residence=None):
    graph = context.graph
    mapping, scale = source["area_mapping"], source["ma_per_unit"]
    def state(number):
        try:
            bits = reader.states[int(number)]
        except (ValueError, KeyError):
            raise ValueError("Unknown state index in stratified R history: " + number)
        return [mapping[a] for i, a in enumerate(reader.areas) if bits & (1 << i)]
    def event(identity, kind, age, before, after, row=None):
        gained = sorted(set(a for s in after for a in s)-set(before)) if kind in ("node", "branch") else []
        result = dict(id=identity, kind=kind, age=age*scale, before=before, after=after,
                      dispersal_sources=before if gained else [], dispersal_targets=gained)
        if row:
            a, b = ((row.get("clado_dispersal_from"), row.get("clado_dispersal_to")) if kind == "node" else
                    (row.get("ana_dispersal_from"), row.get("dispersal_to")))
            if a in mapping and b in mapping:
                a, b = mapping[a], mapping[b]
                if a not in before or b not in gained:
                    raise ValueError("R source allocation disagrees with the original range change.")
                result["routes"] = [(a, b, 1.)]
        return result
    children = defaultdict(set)
    for child, parent in graph.parent.items():
        children[parent].add(child)
    if any(len(values) != 2 for values in children.values()):
        raise ValueError("Regional assembly requires bifurcating R BSM trees.")
    clado = SampleRows(rows(reader.root / "bsm_clado_events.csv"), "sample_id")
    ana = SampleRows(rows(reader.root / "bsm_ana_events.csv"), "sample_id")
    pools, total, max_correction, post_sampling_placeholders = {}, 0, 0., 0
    for sample_number, sample in enumerate(reader.sample_ids, 1):
        check_cancelled()
        pieces = clado.take(sample)
        by_key = {(r["stratum"], r["piecenum"], r["node"]): r for r in pieces}
        signatures = {key: tuple(r[k] for k in STATIC + PIECE) for key, r in by_key.items()}
        if len(by_key) != len(pieces) or signatures != context.stratified_signatures:
            raise ValueError("R BSM tree-piece coverage changes between histories.")
        local = {(r["stratum"], r["piecenum"], r["SUBnode"]): r["node"] for r in pieces}
        if len(local) != len(pieces):
            raise ValueError("Ambiguous local-to-original node map in R BSM.")
        splits, starting_states, ending_states, events = {}, {}, {}, []
        for row in pieces:
            kind, node = row["clado_event_type"], row["node"]
            if kind in ("", "NA"):
                continue
            if kind not in SPLITS or node not in children or node in splits:
                raise ValueError("Missing, repeated or unknown actual split in R tree pieces.")
            if row["SUBnode.type"] not in ("root", "internal"):
                raise ValueError("An artificial period tip cannot be counted as a split.")
            # left/right fields may be NA in R's younger subtree roots;
            # SUBdaughter_nds retains native child order in that same piece.
            descendants = row["SUBdaughter_nds"].split("|")
            if len(descendants) != 2:
                raise ValueError("R split lacks ordered native children.")
            for field, child in zip(("left_desc_nodes", "right_desc_nodes"), descendants):
                if row[field] not in ("", "NA", child):
                    raise ValueError("R split corner order disagrees with its saved subtree children.")
            try:
                original_children = [local[row["stratum"], row["piecenum"], child] for child in descendants]
            except KeyError:
                raise ValueError("R split child is absent from its native tree piece.")
            if set(original_children) != children[node]:
                raise ValueError("R piece child mapping disagrees with the original tree.")
            after = [state(row[k]) for k in ("samp_LEFT_dcorner", "samp_RIGHT_dcorner")]
            before = state(row["sampled_states_AT_nodes"])
            age = graph.nodes[node]["age"]
            if age < float(row["time_top"])-1.5e-7 or age > float(row["time_bot"])+1.5e-7:
                raise ValueError("Actual R split age lies outside its recorded period.")
            ending_states[node] = before
            starting_states.update(zip(original_children, after))
            splits[node] = row
            events.append(event("node:"+node, "node", graph.nodes[node]["age"], before, after, row))
        if set(splits) != set(children):
            raise ValueError("R BSM does not provide exactly one split per original internal node.")
        events.insert(0, event("root", "root", graph.height, [], [ending_states[graph.root]]))
        by_branch, branch_events = defaultdict(list), defaultdict(list)
        for key, row in by_key.items():
            if row["node"] != graph.root:
                by_branch[row["parent_br"]].append((key, row))
        for row in ana.take(sample):
            key = (row["stratum"], row["piecenum"], row["node"])
            if key not in by_key or any(row[k] != by_key[key][k] for k in STATIC + PIECE):
                raise ValueError("R event does not match its saved original branch and time piece.")
            if row["event_type"] not in ("d", "e", "a"):
                raise ValueError("Unsupported R branch event type: " + row["event_type"])
            branch_events[key].append(row)
        if set(by_branch) != set(graph.edges):
            raise ValueError("R BSM tree pieces do not cover every original branch.")
        for edge, child in graph.edges.items():
            check_cancelled()
            parent = graph.parent[child]
            old_age, young_age = graph.nodes[parent]["age"], graph.nodes[child]["age"]
            segments = []
            for key, row in by_branch[edge]:
                low, high = float(row["time_top"]), float(row["time_bot"])
                if not math.isfinite(low) or not math.isfinite(high) or low < 0 or high <= low:
                    raise ValueError("Invalid R time-period boundaries.")
                if child not in children and high <= young_age:
                    # BioGeoBEARS::stochastic_mapping_on_stratified leaves a
                    # table row but sets events=NULL when SUBedge.length is
                    # longer than the original fossil branch. It is not life
                    # after the observation time and must not add residents.
                    if (row["fossils"] != "TRUE" or row["piececlass"] != "subbranch" or
                            not float(row["SUBedge.length"]) > graph.nodes[child]["length"] or
                            row["anagenetic_events_txt_below_node"] != "none" or branch_events.pop(key, [])):
                        raise ValueError("R history contains unsupported post-sampling branch content; no events will be silently dropped.")
                    state(row["sampled_states_AT_brbots"])
                    state(row["sampled_states_AT_nodes"])
                    post_sampling_placeholders += 1
                    continue
                young, old = max(young_age, low), min(old_age, high)
                if old < young:
                    raise ValueError("R branch piece lies outside its original branch.")
                segments.append((old, young, key, row))
            segments.sort(key=lambda s: (-s[0], -s[1]))
            previous_age, previous_state, ordinal = old_age, starting_states[child], 0
            for old, young, key, row in segments:
                if not AnalysisLinkService._close(old, previous_age) or state(row["sampled_states_AT_brbots"]) != previous_state:
                    raise ValueError("R branch pieces leave a time gap, overlap, or discontinuous range state.")
                cursor = old
                for original in sorted(branch_events.pop(key, []), key=lambda r: float(r["event_time"])):
                    elapsed, absolute, length = (float(original[k]) for k in ("event_time", "abs_event_time", "brlen"))
                    if (not math.isfinite(elapsed) or elapsed < 0 or elapsed > old-young+1.5e-7 or
                            not _rounded_time_equal(length, old-young) or not _rounded_time_equal(absolute, old-elapsed)):
                        raise ValueError("R piece-relative and absolute event times disagree beyond recorded precision.")
                    age = max(young, old-elapsed)
                    max_correction = max(max_correction, abs(age-absolute))
                    before, after = state(original["current_rangenum_1based"]), state(original["new_rangenum_1based"])
                    if before != previous_state:
                        raise ValueError("R event path is discontinuous inside a time piece.")
                    if residence is not None:
                        residence(graph.clades[child], cursor-age, before)
                        cursor = age
                    events.append(event("branch:%s:%s" % (edge, ordinal), "branch", age, before, [after], original))
                    ordinal += 1
                    previous_state = after
                if previous_state != state(row["sampled_states_AT_nodes"]):
                    raise ValueError("R piece events do not reach the sampled endpoint state.")
                if residence is not None:
                    residence(graph.clades[child], cursor-young, previous_state)
                previous_age = young
            if not AnalysisLinkService._close(previous_age, young_age):
                raise ValueError("R branch pieces do not reach the original child node.")
            if child in ending_states and previous_state != ending_states[child]:
                raise ValueError("R branch endpoint disagrees with the actual split state.")
            ending_states[child] = previous_state
        if branch_events:
            raise ValueError("Unconsumed R events remain outside the mapped tree pieces.")
        for node in graph.nodes:
            if node not in children and graph.nodes[node]["age"] > 1e-10:
                events.append(event("tip:"+node, "termination", graph.nodes[node]["age"], ending_states[node], []))
        if residence is None:
            pools[sample] = events
        total += len(events)
        if residence is None and total > 1000000:
            raise ValueError("More than one million regional events in the selected R pool.")
        if progress:
            progress(sample_number, len(reader.sample_ids))
    clado.finish()
    ana.finish()
    reader.provenance.update(time_basis="exact original branches clipped at saved period boundaries; recorded piece elapsed time",
        max_event_age_rounding_correction=max_correction, period_boundaries_are_events=False,
        ignored_empty_post_sampling_placeholders=post_sampling_placeholders)
    return dict(clade=source["clade"], group=source["group"], histories=pools, taxa=list(graph.clades[graph.root]),
                oldest=graph.height*scale, provenance=reader.provenance, paths=reader.paths, tree_fingerprint=graph.fingerprint)
