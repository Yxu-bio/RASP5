"""Import a validated, single-model biogeo-rs v3 posterior artifact."""
import csv
import hashlib
import io
import math
import re
from collections import defaultdict
from copy import deepcopy
from pathlib import Path

from domain.models.biogeobears_result import BioGeoBEARSNodeResult, BioGeoBEARSResult
from domain.services.range_state_color_mapper import RangeStateColorMapper
from infrastructure.biogeo_rs.optimization import read_optimization_starts
from infrastructure.tree.clade_node_identity import CladeNodeIdentityService
from infrastructure.biogeo_rs.cli import (
    BiogeoProtocolError, read_key_values, stable_fingerprint, validate_schema_fields,
)


def apply_reference_node_ids(result):
    """Use the same clade-based display numbering as the other RASP methods."""
    display_ids = CladeNodeIdentityService.build_reference_node_id_map(result.reference_tree)
    if not display_ids or set(display_ids) != set(result.node_results):
        raise BiogeoProtocolError("The biogeo-rs posterior nodes do not match the reference tree.")
    for key, node in result.node_results.items():
        node.display_node_id = display_ids[key]
    result.reference_node_ids = display_ids


def read_archived_reference_tree(artifact):
    """Recover the fitted tree from its recorded input-bundle entry."""
    from infrastructure.biogeo_rs.input_settings import parse_engine_tree
    from infrastructure.tree.tree_reader import TreeReader

    root = Path(artifact).resolve()
    with (root / "inputs.tsv").open(encoding="utf-8-sig", newline="") as stream:
        trees = [row for row in csv.DictReader(stream, delimiter="\t") if row.get("role") == "tree"]
    if len(trees) != 1:
        raise ValueError("The biogeo-rs archive does not identify one fitted tree.")
    record = trees[0]
    tree_path = (root / record["path"]).resolve()
    if root not in tree_path.parents:
        raise ValueError("The archived tree path is outside the analysis artifact.")
    data = tree_path.read_bytes()
    if len(data) != int(record["bytes"]) or stable_fingerprint(data) != record["fingerprint"]:
        raise ValueError("The archived fitted tree changed.")
    return parse_engine_tree(TreeReader().read_tree(str(tree_path)))


_ESCAPES = {"%25": "%", "%09": "\t", "%0D": "\r", "%0A": "\n"}


def _decode(value):
    return re.sub(r"%25|%09|%0D|%0A", lambda match: _ESCAPES[match.group()], value)


def fitted_display_tree(source, statistics):
    """Use the engine's effective edge lengths, keeping the input's order, names and support."""
    root = Path(statistics["artifact_path"]).resolve()
    hashes = statistics.get("artifact_sha256") or {}

    def rows(name):
        key = "posteriors/" + name + ".tsv"
        path = (root / key).resolve()
        if root not in path.parents or key not in hashes:
            raise ValueError("No verified fitted-tree table: " + key)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[key]:
            raise ValueError("The saved fitted-tree table changed: " + key)
        return csv.DictReader(io.StringIO(data.decode("utf-8-sig")), delimiter="\t")

    tips, roots, children, lengths = {}, [], defaultdict(list), {}
    for row in rows("nodes"):
        key = row["node_id"]
        if row["kind"] == "tip":
            tips[_decode(row["label"])] = key
        if row["is_root"] == "true":
            roots.append(key)
    for row in rows("edges"):
        key, length = row["child_id"], float(row["length"])
        if key in lengths or not math.isfinite(length) or length < 0:
            raise ValueError("Invalid fitted-tree edge: " + key)
        lengths[key] = length
        children[row["parent_id"]].append(key)
    return _display_tree_with_lengths(source, tips, roots, children, lengths)


def scaled_reference_display_tree(source, reference):
    """Use saved tree-set reference lengths, not a fit to one sampled tree."""
    tips, children, lengths = {}, defaultdict(list), {}
    for node in reference.traverse():
        if node.is_leaf():
            tips[node.name] = id(node)
        if not node.is_root():
            if not math.isfinite(node.dist) or node.dist < 0:
                raise ValueError("Invalid saved reference-tree branch length.")
            lengths[id(node)] = node.dist
            children[id(node.up)].append(id(node))
    return _display_tree_with_lengths(source, tips, [id(reference)], children, lengths)


def _display_tree_with_lengths(source, tips, roots, children, lengths):
    from infrastructure.tree.backend.ete3_vendor.ete3 import Tree

    by_children = {tuple(sorted(group)): key for key, group in children.items()}
    mapped, seen, changed = {}, set(), False
    for node in source.traverse("postorder"):
        pairs = [mapped.pop(child) for child in node.children]
        key = (by_children.get(tuple(sorted(k for k, _ in pairs))) if pairs else tips.get(node.name))
        if key is None or key in seen:
            raise ValueError("The fitted tree does not match the input tree's tips and rooted clades.")
        seen.add(key)
        clone = Tree()
        clone.name, clone.support = node.name, node.support
        for field in node.features - {"name", "dist", "support"}:
            if not field.startswith("_"):
                clone.add_feature(field, deepcopy(getattr(node, field)))
        if hasattr(node, "_rasp_input_support"):
            clone._rasp_input_support = node._rasp_input_support
        if not node.is_root():
            clone.dist = lengths[key]
            changed |= clone.dist != node.dist or bool(getattr(node, "_rasp_missing_branch_length", False))
        else:
            clone.dist = 0.0
        for _, child in pairs:
            clone.add_child(child)
        mapped[node] = (key, clone)
    key, tree = mapped[source]
    if roots != [key] or seen != set(lengths) | {key}:
        raise ValueError("The fitted tree does not cover exactly the input tree.")
    return tree, changed


def artifact_sha256_files(root):
    """Bind a RASP snapshot to every byte in its self-contained engine result."""
    root = Path(root).resolve()
    files = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if root not in path.resolve().parents:
            raise BiogeoProtocolError("A biogeo-rs result file points outside its artifact.")
        files[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    if not files:
        raise BiogeoProtocolError("The biogeo-rs result artifact is empty.")
    return files


def _state_display_labels(states):
    raw = [_decode(row["range"]) for row in states]
    if len(raw) == len(set(raw)):
        return raw
    return ["%s [state=%s]" % (label, row["state_index"])
            for row, label in zip(states, raw)]


def _table(path, schemas, columns=None):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        header = reader.fieldnames or []
        if columns is not None:
            validate_schema_fields(schemas, "biogeo-single-model-posteriors-v1",
                                   Path(path).name, "column", header)
        rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise BiogeoProtocolError("Invalid biogeo-rs posterior table: %s" % path)
    return rows


class BiogeoRSSingleModelPosteriorParser:
    def __init__(self, schema_dir):
        self.schemas = Path(schema_dir)

    def parse(self, artifact, reference_tree, model_name):
        root = Path(artifact).resolve()
        parent = read_key_values((root / "metadata.tsv").read_text(encoding="utf-8-sig"),
                                 "biogeo-analysis-result-v3")
        validate_schema_fields(self.schemas, "biogeo-analysis-result-v3",
                               "metadata.tsv", "key", parent)
        if parent.get("status") != "complete" or parent.get("posteriors_available") != "true":
            raise BiogeoProtocolError("The fitted model has no complete single-model posterior artifact.")
        directory = root / "posteriors"
        meta = read_key_values((directory / "metadata.tsv").read_text(encoding="utf-8-sig"),
                               "biogeo-single-model-posteriors-v1")
        validate_schema_fields(self.schemas, "biogeo-single-model-posteriors-v1",
                               "metadata.tsv", "key", meta)
        if (meta.get("status") != "complete" or meta.get("node_posteriors") != "true" or
                meta.get("posterior_location") != "branch_top_at_node" or
                meta.get("analysis_result_format") != parent["format"] or
                meta.get("model_fingerprint") != parent["model_fingerprint"] or
                meta.get("include_null_range") != parent["include_null_range"]):
            raise BiogeoProtocolError("Single-model posteriors disagree with their fitted result.")
        manifest_path = directory / "files.tsv"
        if stable_fingerprint(manifest_path.read_bytes()) != meta["files_fingerprint"]:
            raise BiogeoProtocolError("Single-model posterior manifest changed.")
        manifest = _table(manifest_path, self.schemas, True)
        declared = set()
        for row in manifest:
            name = row["file"]
            if name in declared or name != Path(name).name:
                raise BiogeoProtocolError("Invalid posterior file name: %s" % name)
            declared.add(name)
            path = directory / name
            if (not path.is_file() or path.stat().st_size != int(row["bytes"]) or
                    stable_fingerprint(path.read_bytes()) != row["fingerprint"]):
                raise BiogeoProtocolError("Posterior file is missing or changed: %s" % name)
        required = {"nodes.tsv", "edges.tsv", "areas.tsv", "states.tsv", "node_posteriors.tsv"}
        if not required <= declared or (meta.get("split_posteriors") == "true") != ("split_posteriors.tsv" in declared):
            raise BiogeoProtocolError("The posterior artifact is incomplete.")
        nodes = _table(directory / "nodes.tsv", self.schemas, True)
        edges = _table(directory / "edges.tsv", self.schemas, True)
        areas = _table(directory / "areas.tsv", self.schemas, True)
        states = _table(directory / "states.tsv", self.schemas, True)
        probabilities = _table(directory / "node_posteriors.tsv", self.schemas, True)
        by_id = {int(row["node_id"]): row for row in nodes}
        if len(by_id) != len(nodes) or len(nodes) != int(meta["nodes"]):
            raise BiogeoProtocolError("Invalid posterior node IDs.")
        child_edges = defaultdict(list)
        for edge in edges:
            child_edges[int(edge["parent_id"])].append(edge)
        for children in child_edges.values():
            children.sort(key=lambda edge: int(edge["child_order"]))
        root_id = int(meta["root_node_id"])
        if root_id not in by_id or not hasattr(reference_tree, "get_children"):
            raise BiogeoProtocolError("The posterior root or project tree is unavailable.")
        mapped = {}

        def match(node_id, tree_node):
            record = by_id[node_id]
            if node_id in mapped:
                raise BiogeoProtocolError("The posterior node graph contains a cycle.")
            mapped[node_id] = tree_node
            children = child_edges.get(node_id, [])
            tree_children = tree_node.get_children()
            if len(children) != len(tree_children):
                raise BiogeoProtocolError("The saved tree topology differs from the fitted tree.")
            if not children:
                if record["kind"] != "tip" or _decode(record["label"]) != str(tree_node.name):
                    raise BiogeoProtocolError("The saved tree tip labels differ from the fitted tree.")
            elif record["kind"] != "internal":
                raise BiogeoProtocolError("The posterior node kind conflicts with the tree.")
            for position, (edge, child) in enumerate(zip(children, tree_children)):
                if int(edge["child_order"]) != position:
                    raise BiogeoProtocolError("The fitted tree child order is invalid.")
                match(int(edge["child_id"]), child)

        match(root_id, reference_tree)
        if len(mapped) != len(nodes):
            raise BiogeoProtocolError("The posterior graph has unreachable nodes.")
        area_names = [_decode(row["area"]) for row in areas]
        if len(area_names) != int(meta["areas"]):
            raise BiogeoProtocolError("The posterior area dictionary is incomplete.")
        if [int(row["area_index"]) for row in areas] != list(range(len(areas))):
            raise BiogeoProtocolError("The posterior area indices are not ordered.")
        state_labels = _state_display_labels(states)
        if len(states) != int(meta["states"]):
            raise BiogeoProtocolError("The posterior state dictionary is incomplete.")
        state_by_index = {int(row["state_index"]): state_labels[index]
                          for index, row in enumerate(states)}
        if set(state_by_index) != set(range(len(states))):
            raise BiogeoProtocolError("The posterior state indices are incomplete.")
        values = defaultdict(dict)
        for row in probabilities:
            node_id, state_id = int(row["node_id"]), int(row["state_index"])
            value = float(row["probability"])
            if (node_id not in by_id or by_id[node_id]["kind"] != "internal" or
                    state_id not in state_by_index or state_id in values[node_id] or
                    not math.isfinite(value) or not 0 <= value <= 1):
                raise BiogeoProtocolError("Invalid single-model node probability.")
            values[node_id][state_id] = value
        event_probabilities = defaultdict(lambda: defaultdict(float))
        split_totals = defaultdict(float)
        if meta["split_posteriors"] == "true":
            for row in _table(directory / "split_posteriors.tsv", self.schemas, True):
                node_id = int(row["node_id"])
                value = float(row["probability"])
                children = child_edges.get(node_id, [])
                if (len(children) != 2 or
                        int(row["left_node_id"]) != int(children[0]["child_id"]) or
                        int(row["right_node_id"]) != int(children[1]["child_id"]) or
                        not math.isfinite(value) or not 0 <= value <= 1):
                    raise BiogeoProtocolError("Invalid single-model split posterior.")
                event_probabilities[node_id][row["event"]] += value
                split_totals[node_id] += value
            if any(not math.isclose(total, 1, abs_tol=1e-8)
                   for total in split_totals.values()):
                raise BiogeoProtocolError("Unnormalized single-model split probabilities.")
        result = BioGeoBEARSResult(reference_tree=reference_tree)
        result.model_name = "biogeo-rs " + model_name
        result.result_note = "Single-model fitted posterior; branch top at node."
        result.area_order = area_names
        result.state_order = state_labels
        result.model_statistics = {"log_likelihood": float(parent["lnL"]),
                                   "posterior_location": "branch_top_at_node",
                                   "backend": "biogeo-rs", "artifact_path": str(root),
                                   "state_dictionary": [
                                       {"state_index": int(row["state_index"]),
                                        "range_bits": int(row["range_bits"]),
                                        "range": _decode(row["range"]),
                                        "display": state_labels[index]}
                                       for index, row in enumerate(states)]}
        result.model_statistics["optimization_starts"] = read_optimization_starts(root, self.schemas, parent)
        for node_id, node in mapped.items():
            if by_id[node_id]["kind"] != "internal":
                continue
            probs = values[node_id]
            if set(probs) != set(state_by_index) or not math.isclose(sum(probs.values()), 1, abs_tol=1e-8):
                raise BiogeoProtocolError("Incomplete or unnormalized node probability: %s" % node_id)
            leaves = sorted(str(leaf.name) for leaf in node.iter_leaves())
            if any("|" in name or name != name.strip() for name in leaves):
                raise BiogeoProtocolError(
                    "The current RASP tree viewer cannot map tip names containing '|' "
                    "or surrounding whitespace.")
            key = "|".join(leaves)
            if key in result.node_results:
                raise BiogeoProtocolError(
                    "The current RASP tree viewer cannot distinguish repeated internal clades.")
            supports = {state_by_index[index]: 100.0 * value for index, value in probs.items()}
            labels = [state_by_index[index] for index, value in probs.items() if value > 0]
            events = dict(event_probabilities.get(node_id, {}))
            summary = ("Cladogenetic split: " + ", ".join(
                "%s %.1f%%" % (event, 100 * value)
                for event, value in sorted(events.items(), key=lambda item: -item[1]))
                if events else "No cladogenetic split at this node")
            result.node_results[key] = BioGeoBEARSNodeResult(
                node_key=key, states=labels,
                state_supports=supports, branch_top_supports=supports,
                pie_labels=labels, pie_percents=[supports[label] for label in labels],
                event_summary=summary,
                raw_method_payload={"engine_node_id": node_id,
                                    "posterior_location": "branch_top_at_node",
                                    "split_event_probabilities": events,
                                    "fossil_status": by_id[node_id]["fossil_status"]})
        apply_reference_node_ids(result)
        RangeStateColorMapper.apply_to_result(result, area_order=area_names)
        result.state_area_members = {
            state_labels[index]: [area for bit, area in enumerate(area_names)
                                  if int(row["range_bits"]) & (1 << bit)]
            for index, row in enumerate(states)
        }
        for state, members in result.state_area_members.items():
            if members:
                result.state_colors[state] = RangeStateColorMapper.mix_colors(
                    [result.area_colors[area] for area in members])
        for node in result.node_results.values():
            node.pie_colors = [result.state_colors[label] for label in node.pie_labels]
        return result
