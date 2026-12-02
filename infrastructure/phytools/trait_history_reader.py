"""Strict reader for complete, sampled discrete trait histories."""
import csv
import hashlib
import json
import math
from pathlib import Path

from domain.models.trait_history_config import TraitHistoryConfig, history_seed
from infrastructure.task_cancellation import check_cancelled


FORMAT = "rasp5-discrete-trait-histories"
TIME_BASIS = "tree_units_before_most_distant_tip"
COLUMNS = {
    "nodes": ["node", "label", "age"],
    "edges": ["edge", "parent", "child", "length"],
    "states": ["state", "label"],
    "samples": ["sample", "seed", "log_likelihood"],
    "intervals": ["sample", "edge", "segment", "older_age", "younger_age", "state"],
    "events": ["sample", "event", "edge", "age", "from_state", "to_state"],
}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while True:
            check_cancelled()
            block = stream.read(1024 * 1024)
            if not block:
                return digest.hexdigest()
            digest.update(block)


def close(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-12)


def validate_fixed_Q(Q):
    """Developer binary control; row/column order is explicitly labels 0, 1."""
    if not isinstance(Q, list) or len(Q) != 2 or any(not isinstance(r, list) or len(r) != 2 for r in Q):
        raise ValueError("Fixed binary Q must be a 2 by 2 matrix in label order 0, 1.")
    for i, row in enumerate(Q):
        if (any(type(v) not in (int, float) or not math.isfinite(v) for v in row)
                or row[1-i] <= 0 or not close(row[i], -row[1-i])):
            raise ValueError("Fixed binary Q needs positive off-diagonal rates and zero row sums.")
    return Q


class TraitHistoryReader:
    def __init__(self, path, deep=True):
        self.path = Path(path).resolve()
        self.root = self.path.parent
        self.metadata = json.loads(self.path.read_text(encoding="utf-8"))
        meta = self.metadata
        if (meta.get("format") != FORMAT or type(meta.get("version")) is not int
                or meta["version"] != 1 or meta.get("status") != "complete"):
            raise ValueError("Unknown or incomplete discrete trait history format/version.")
        fixed = meta.get("rate_matrix_mode") == "fixed_developer"
        uncertainty = "histories_conditional_on_known_Q" if fixed else "histories_conditional_on_fitted_Q"
        if (meta.get("time_basis") != TIME_BASIS or meta.get("uncertainty") != uncertainty
                or meta.get("rate_matrix_mode") not in ("empirical", "fixed_developer")):
            raise ValueError("Unsupported trait history time or uncertainty semantics.")
        self.config = TraitHistoryConfig(**meta["config"])
        self.config.validate()
        self._cache = None
        records = meta["files"]
        self.files = {row["path"]: row for row in records}
        if len(self.files) != len(records):
            raise ValueError("Duplicate trait history file references.")
        for name, row in self.files.items():
            path = self.local(name)
            if (type(row.get("size")) is not int or path.stat().st_size != row["size"]
                    or sha256(path) != row["sha256"]):
                raise ValueError("Trait history source changed: %s" % name)
        required = {"nodes.tsv", "edges.tsv", "states.tsv", "samples.tsv", "tree.nwk", "traits.csv",
                    "fit.json", "fit.rds", "request.json", "trait_histories.R"}
        for part in meta["parts"]:
            required.update(part[key] for key in ("intervals", "events", "native", "raw"))
        if not required <= set(self.files):
            raise ValueError("Incomplete trait history file manifest.")
        self.nodes = self._dictionary("nodes", "node", "nodes.tsv")
        self.edges = self._dictionary("edges", "edge", "edges.tsv")
        self.states = self._dictionary("states", "state", "states.tsv")
        self.samples = self._dictionary("samples", "sample", "samples.tsv")
        for row in self.nodes.values():
            row["age"] = self.number(row["age"])
        for row in self.edges.values():
            row["parent"], row["child"] = int(row["parent"]), int(row["child"])
            row["length"] = self.number(row["length"])
        self.sample_count = self.config.histories
        if set(self.samples) != set(range(1, self.sample_count + 1)):
            raise ValueError("Incomplete or duplicate trait history sample indices.")
        self._parts_by_sample = {}
        for part in meta["parts"]:
            for sample in part["samples"]:
                if type(sample) is not int or sample in self._parts_by_sample:
                    raise ValueError("Invalid or repeated history shard sample index.")
                self._parts_by_sample[sample] = part
        if set(self._parts_by_sample) != set(self.samples):
            raise ValueError("History shards do not cover all requested samples.")
        self._validate_tree()
        with self.local("traits.csv").open(encoding="utf-8-sig", newline="") as stream:
            observations = list(csv.DictReader(stream))
        self.observations = {row["taxon"]: row["value"] for row in observations}
        tips = {node["label"] for node in self.nodes.values() if node["label"]}
        if len(self.observations) != len(observations) or set(self.observations) != tips:
            raise ValueError("Tip observations and history tree do not match.")
        self.fit = json.loads(self.local("fit.json").read_text(encoding="utf-8"))
        if (self.fit.get("format") != "rasp5-trait-history-fit" or self.fit.get("version") != 1
                or self.fit.get("backend") != "phytools::make.simmap"
                or self.fit.get("root_prior") != self.config.root_prior
                or self.fit.get("config") != meta["config"]):
            raise ValueError("Unsupported native trait fit or root prior.")
        labels = [self.states[i]["label"] for i in sorted(self.states)]
        if (self.fit["states"] != labels or len(set(labels)) != len(labels) or len(labels) < 2
                or sorted(self.states) != list(range(1, len(labels) + 1))):
            raise ValueError("Native and standardized state dictionaries disagree.")
        self.Q = self.fit["Q"]
        request = json.loads(self.local("request.json").read_text(encoding="utf-8"))
        if fixed:
            expected_Q = validate_fixed_Q(request.get("fixed_Q"))
            if (labels != ["0", "1"] or self.Q != expected_Q or self.config.model != "ARD"
                    or self.config.root_prior != "equal" or meta.get("optimizer_converged") is not None):
                raise ValueError("Fixed-Q history settings or state order disagree with the request.")
        elif "fixed_Q" in request:
            raise ValueError("A fixed-Q request cannot be reported as an empirical fit.")
        if len(self.Q) != len(labels) or any(len(row) != len(labels) for row in self.Q):
            raise ValueError("Invalid fitted transition matrix dimensions.")
        for i, row in enumerate(self.Q):
            if (any(not isinstance(value, (int, float)) or not math.isfinite(value)
                    or (j != i and value < 0) for j, value in enumerate(row))
                    or abs(sum(row)) > 1e-10 * max(1, sum(abs(value) for value in row))):
                raise ValueError("Invalid fitted transition rate matrix.")
        self.number(self.fit["log_likelihood"])
        for key in ("backend", "phytools_version", "r_version", "uncertainty", "rate_matrix_mode"):
            if self.metadata.get(key) != self.fit.get(key):
                raise ValueError("Native and standardized history provenance disagree: %s" % key)
        if deep:
            intervals, events = 0, 0
            for sample in sorted(self.samples):
                check_cancelled()
                data = self.sample(sample)
                intervals += len(data["intervals"])
                events += len(data["events"])
            if intervals != meta["interval_count"] or events != meta["event_count"]:
                raise ValueError("Trait history totals disagree with the saved manifest.")

    def local(self, name):
        relative = Path(name)
        if relative.is_absolute():
            raise ValueError("History source paths must be relative.")
        path = (self.root / relative).resolve()
        try:
            path.relative_to(self.root)
        except ValueError:
            raise ValueError("History source path escapes the result directory.")
        return path

    @staticmethod
    def number(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError("Non-finite trait history value.")
        return result

    def rows(self, name, kind):
        with self.local(name).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            if reader.fieldnames != COLUMNS[kind]:
                raise ValueError("Unknown %s table columns." % kind)
            result = []
            for row in reader:
                check_cancelled()
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("Incomplete %s row." % kind)
                result.append(row)
            return result

    def _dictionary(self, kind, key, filename):
        rows = self.rows(filename, kind)
        result = {int(row[key]): row for row in rows}
        if len(result) != len(rows) or not rows:
            raise ValueError("Empty or duplicate history %s dictionary." % kind)
        return result

    def _validate_tree(self):
        from ete3 import Tree
        from infrastructure.tree.tree_reader import TreeReader
        tree = Tree(TreeReader().read_tree(str(self.local("tree.nwk"))), format=1)
        self.height = self.number(self.metadata["height"])
        self.root_node = int(self.metadata["root_node"])
        self.children = {node: [] for node in self.nodes}
        parent = {}
        for edge in self.edges.values():
            a, b = edge["parent"], edge["child"]
            if a not in self.nodes or b not in self.nodes or b in parent or edge["length"] < 0:
                raise ValueError("Invalid history branch mapping.")
            parent[b] = a
            self.children[a].append(b)
            if not close(self.nodes[a]["age"] - self.nodes[b]["age"], edge["length"]):
                raise ValueError("History branch ages and durations disagree.")
        if set(self.nodes) - set(parent) != {self.root_node} or len(self.edges) != len(self.nodes) - 1:
            raise ValueError("History node mapping is not a rooted tree.")
        if not close(self.nodes[self.root_node]["age"], self.height):
            raise ValueError("History root age differs from its input tree height.")
        active, clades, native = set(), {}, {}
        def descend(node):
            if node in active:
                raise ValueError("Cycle in history tree.")
            active.add(node)
            children = self.children[node]
            if len(children) == 1 or (bool(children) == bool(self.nodes[node]["label"])):
                raise ValueError("Invalid tip or unary node in history tree.")
            taxa = tuple(sorted(taxon for child in children for taxon in descend(child))) if children else (self.nodes[node]["label"],)
            active.remove(node)
            clades[node] = taxa
            return taxa
        descend(self.root_node)
        if len(clades) != len(self.nodes) or len(set(clades.values())) != len(self.nodes):
            raise ValueError("Disconnected or ambiguous history nodes.")
        for node in tree.traverse():
            taxa = tuple(sorted(node.get_leaf_names()))
            native[taxa] = 0 if node.up is None else float(node.dist)
        if set(native) != set(clades.values()) or not close(tree.get_farthest_leaf()[1], self.height):
            raise ValueError("Effective history topology or height differs from its input tree.")
        for node, taxa in clades.items():
            length = 0 if node == self.root_node else self.nodes[parent[node]]["age"] - self.nodes[node]["age"]
            if not close(length, native[taxa]) or self.nodes[node]["age"] < -1e-12:
                raise ValueError("Effective history branch lengths differ from their input tree.")
        self.clades = clades

    def sample(self, sample):
        if type(sample) is not int or sample not in self.samples:
            raise ValueError("Unknown trait history sample.")
        part = self._parts_by_sample[sample]
        if self._cache is None or self._cache[0] != part["intervals"]:
            data = {n: {"intervals": [], "events": []} for n in part["samples"]}
            for kind in ("intervals", "events"):
                for raw in self.rows(part[kind], kind):
                    row = {key: self.number(value) if key in ("age", "older_age", "younger_age") else int(value)
                           for key, value in raw.items()}
                    if row["sample"] not in data:
                        raise ValueError("History row belongs to a different shard.")
                    data[row["sample"]][kind].append(row)
            self._cache = part["intervals"], data
        data = self._cache[1][sample]
        spec = self.samples[sample]
        if int(spec["seed"]) != history_seed(self.config.seed, sample) or not close(spec["log_likelihood"], self.fit["log_likelihood"]):
            raise ValueError("History seed or conditional likelihood disagrees with the fitted model.")
        groups = {edge: [] for edge in self.edges}
        for row in data["intervals"]:
            if row["edge"] not in groups or row["state"] not in self.states:
                raise ValueError("Unknown branch or state in history interval.")
            groups[row["edge"]].append(row)
        node_states, expected = {}, []
        for edge_id, edge in sorted(self.edges.items()):
            rows = groups[edge_id]
            if not rows or [row["segment"] for row in rows] != list(range(1, len(rows) + 1)):
                raise ValueError("History omits a branch or has unordered state intervals.")
            if not close(rows[0]["older_age"], self.nodes[edge["parent"]]["age"]) or not close(rows[-1]["younger_age"], self.nodes[edge["child"]]["age"]):
                raise ValueError("State intervals do not cover the complete branch.")
            for index, row in enumerate(rows):
                if row["older_age"] < row["younger_age"]:
                    raise ValueError("Reversed state interval time direction.")
                if index:
                    previous = rows[index - 1]
                    if not close(previous["younger_age"], row["older_age"]) or previous["state"] == row["state"]:
                        raise ValueError("Discontinuous or duplicated adjacent state intervals.")
                    expected.append(dict(sample=sample, event=len(expected) + 1, edge=edge_id,
                                         age=row["older_age"], from_state=previous["state"], to_state=row["state"]))
            for node, state in ((edge["parent"], rows[0]["state"]), (edge["child"], rows[-1]["state"])):
                if node in node_states and node_states[node] != state:
                    raise ValueError("Node states are inconsistent across adjoining branches.")
                node_states[node] = state
        if len(expected) != len(data["events"]):
            raise ValueError("Transition events do not match state-interval boundaries.")
        for actual, wanted in zip(data["events"], expected):
            if any(not close(actual[key], value) if key == "age" else actual[key] != value for key, value in wanted.items()):
                raise ValueError("Transition event has a wrong time, state or branch.")
        for node, row in self.nodes.items():
            if row["label"] and self.states[node_states[node]]["label"] != self.observations[row["label"]]:
                raise ValueError("Sampled history contradicts an observed tip state.")
        return dict(data, node_states=node_states)
