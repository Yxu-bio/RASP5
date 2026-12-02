"""corHMM joint histories and a lossless observed-state projection; no R on read."""
import csv
import json
import math
from pathlib import Path
from types import SimpleNamespace

from domain.models.corhmm_config import CORHMM_VERSION, CorHMMConfig, canonical_root_prior
from domain.models.corhmm_history_config import CorHMMHistoryConfig
from domain.models.trait_history_config import history_seed
from infrastructure.phytools.trait_history_reader import TraitHistoryReader, TIME_BASIS, close, sha256
from infrastructure.task_cancellation import check_cancelled


FORMAT = "rasp5-corhmm-histories"


class CorHMMHistoryReader(TraitHistoryReader):
    """Reuse structural table/tree checks, not phytools' backend or tip semantics."""
    def __init__(self, path, deep=True):
        self.path = Path(path).resolve()
        self.root = self.path.parent
        self.metadata = meta = json.loads(self.path.read_text(encoding="utf-8"))
        if (meta.get("format"), meta.get("version"), meta.get("status")) != (FORMAT, 1, "complete"):
            raise ValueError("Unknown or incomplete corHMM history format/version.")
        if (meta.get("time_basis") != TIME_BASIS or meta.get("uncertainty") != "histories_conditional_on_fitted_Q"
                or meta.get("fallback_policy") != "fail_without_substitution"):
            raise ValueError("Unsupported corHMM history time, uncertainty or fallback policy.")
        sampling = CorHMMHistoryConfig(**meta["config"])
        sampling.validate()
        fit_config = CorHMMConfig(**meta["fit_config"])
        fit_config.validate()
        self.config = SimpleNamespace(**dict(meta["fit_config"], **meta["config"]))
        self.config.root_prior = fit_config.root_prior
        self.files = {r["path"]: r for r in meta["files"]}
        if len(self.files) != len(meta["files"]):
            raise ValueError("Duplicate corHMM history file references.")
        for name, record in self.files.items():
            source = self.local(name)
            if source.stat().st_size != record["size"] or sha256(source) != record["sha256"]:
                raise ValueError("corHMM history source changed: " + name)
        required = {"tree.nwk", "traits.csv", "fit.json", "request.json", "corhmm_histories.R",
                    "nodes.tsv", "edges.tsv", "states.tsv", "samples.tsv"}
        # Old scripts are archive evidence only: this reader never executes R.
        required.add("strict_simmap.R" if meta.get("backend_version") == CORHMM_VERSION else "history_adapter.R")
        required.update("source/" + n for n in ("fit.rds", "corhmm_result.json", "request.json",
                                                "states.json", "tree.nwk", "traits.csv"))
        self._parts_by_sample = {}
        for part in meta["parts"]:
            required.update(part[k] for k in ("intervals", "events", "native", "raw"))
            for number in part["samples"]:
                if type(number) is not int or number in self._parts_by_sample:
                    raise ValueError("Invalid or repeated corHMM history shard sample.")
                self._parts_by_sample[number] = part
        if not required <= set(self.files):
            raise ValueError("Incomplete corHMM history source manifest.")
        self.fit = json.loads(self.local("fit.json").read_text(encoding="utf-8"))
        fit = self.fit
        if (fit.get("format"), fit.get("version"), fit.get("backend"), fit.get("backend_version")) not in [
                ("rasp5-corhmm-history-fit", 1, "corHMM::makeSimmap", version) for version in ("2.8", "2.8.0.1", CORHMM_VERSION)]:
            raise ValueError("Unknown corHMM history fit interface.")
        for key in ("backend", "backend_version", "r_version", "fit_config", "fallback_policy"):
            if meta[key] != fit[key]:
                raise ValueError("corHMM history provenance disagrees: " + key)
        if canonical_root_prior(fit["root_prior"]) != fit_config.root_prior:
            raise ValueError("corHMM history root prior differs from the fitted model.")
        self.nodes = self._dictionary("nodes", "node", "nodes.tsv")
        self.edges = self._dictionary("edges", "edge", "edges.tsv")
        self.states = self._dictionary("states", "state", "states.tsv")
        self.samples = self._dictionary("samples", "sample", "samples.tsv")
        for row in self.nodes.values():
            row["age"] = self.number(row["age"])
        for row in self.edges.values():
            row["parent"], row["child"] = int(row["parent"]), int(row["child"])
            row["length"] = self.number(row["length"])
        self.sample_count = sampling.histories
        if set(self.samples) != set(range(1, sampling.histories + 1)) or set(self._parts_by_sample) != set(self.samples):
            raise ValueError("corHMM history samples/shards are incomplete.")
        self._validate_tree()
        with self.local("traits.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.observations = {r["taxon"]: r["value"] for r in rows}
        if len(rows) != len(self.observations) or set(self.observations) != {r["label"] for r in self.nodes.values() if r["label"]}:
            raise ValueError("corHMM observations and history tips disagree.")
        self.dictionary = {r["state"]: r for r in fit["dictionary"]}
        labels = fit["observed_labels"]
        self.observed_states = {i+1: dict(state=i+1, label=label) for i, label in enumerate(labels)}
        pairs = [(r["observed_state"], r["category"]) for r in self.dictionary.values()]
        expected = {(i, c) for i in self.observed_states for c in range(1, fit_config.rate_categories + 1)}
        if (len(labels) < 2 or len(set(labels)) != len(labels) or len(pairs) != len(expected)
                or set(pairs) != expected or set(self.states) != set(self.dictionary)
                or set(self.states) != set(range(1, len(pairs)+1))):
            raise ValueError("Incomplete or ambiguous corHMM observed/hidden dictionary.")
        if any(self.states[i]["label"] != r["label"] for i, r in self.dictionary.items()):
            raise ValueError("corHMM joint state labels disagree.")
        self.Q = fit["Q"]
        if len(self.Q) != len(pairs) or any(len(row) != len(pairs) for row in self.Q):
            raise ValueError("Invalid corHMM Q dimensions.")
        for i, row in enumerate(self.Q):
            if (any(not math.isfinite(v) or (j != i and v < 0) for j, v in enumerate(row))
                    or abs(sum(row)) > 1e-10 * max(1, sum(abs(v) for v in row))):
                raise ValueError("Invalid corHMM rate matrix.")
        self.number(fit["log_likelihood"])
        source = json.loads(self.local("source/corhmm_result.json").read_text(encoding="utf-8"))
        if fit["backend_version"] == CORHMM_VERSION and (
                source.get("backend_version") != CORHMM_VERSION or
                source.get("fit_rds_sha256") != self.files["source/fit.rds"]["sha256"] or
                fit.get("sampling_method") != "rejection" or fit.get("conditioning") != "saved_native_fit" or
                [r["native"] for r in fit["dictionary"]] != [r["native"] for r in source["dictionary"]]):
            raise ValueError("History source engine, saved fit or sampling settings disagree.")
        request = json.loads(self.local("source/request.json").read_text(encoding="utf-8"))
        allowed = fit.get("allowed_observations")
        if request.get("version") == 2:
            expected_allowed = request["encoding"]["observations"]
            if (not isinstance(allowed, dict) or set(allowed) != set(self.observations)
                    or any(not isinstance(v, list) or not v or
                           any(type(i) is not int or i not in self.observed_states for i in v)
                           or len(v) != len(set(v)) for v in allowed.values())
                    or {k: sorted(v) for k, v in allowed.items()} !=
                       {k: sorted(v) for k, v in expected_allowed.items()}):
                raise ValueError("History allowed observations differ from the saved input encoding.")
        elif request.get("version") != 1:
            raise ValueError("Unknown corHMM source request version.")
        if source["config"] != meta["fit_config"] or source["Q"] != self.Q or not close(source["log_likelihood"], fit["log_likelihood"]):
            raise ValueError("Histories differ from their saved source fit.")
        if labels != json.loads(self.local("source/states.json").read_text(encoding="utf-8")) or [
                (r["observed_state"], r["category"]) for r in fit["dictionary"]] != [
                (r["state"], r["category"]) for r in source["dictionary"]]:
            raise ValueError("History joint/observed labels differ from the saved source dictionary.")
        prior = fit.get("sampling_root_prior")
        if fit_config.root_prior == "equal":
            if not isinstance(prior, list) or len(prior) != len(pairs) or any(not close(v, 1/len(pairs)) for v in prior):
                raise ValueError("Equal corHMM history root prior is not uniform over joint states.")
        elif fit_config.root_prior == "custom":
            if prior != source.get("root_prior_weights"):
                raise ValueError("Custom corHMM history root prior changed.")
        elif prior != fit_config.root_prior:
            raise ValueError("Effective corHMM history root prior changed.")
        self._cache = None
        if deep:
            ni, ne, no = 0, 0, 0
            durations = {i: 0.0 for i in self.states}
            for sample in sorted(self.samples):
                check_cancelled()
                data = self.sample(sample)
                ni += len(data["intervals"])
                ne += len(data["events"])
                no += len(self.project_observed(data)["events"])
                for row in data["intervals"]:
                    durations[row["state"]] += row["older_age"] - row["younger_age"]
            if (ni, ne, no) != (meta["interval_count"], meta["event_count"], meta["observed_event_count"]):
                raise ValueError("corHMM history totals disagree with saved records.")
            if any(not close(v / self.sample_count, meta["mean_state_durations"][str(k)]) for k, v in durations.items()):
                raise ValueError("corHMM state occupancy disagrees with intervals.")

    def sample(self, sample):
        if type(sample) is not int or sample not in self.samples:
            raise ValueError("Unknown corHMM history sample.")
        part = self._parts_by_sample[sample]
        if self._cache is None or self._cache[0] != part["intervals"]:
            data = {n: {"intervals": [], "events": []} for n in part["samples"]}
            for kind in ("intervals", "events"):
                for raw in self.rows(part[kind], kind):
                    row = {k: self.number(v) if k in ("age", "older_age", "younger_age") else int(v) for k, v in raw.items()}
                    if row["sample"] not in data:
                        raise ValueError("corHMM sample belongs to another shard.")
                    data[row["sample"]][kind].append(row)
            self._cache = part["intervals"], data
        data = self._cache[1][sample]
        spec = self.samples[sample]
        if int(spec["seed"]) != history_seed(self.config.seed, sample) or not close(spec["log_likelihood"], self.fit["log_likelihood"]):
            raise ValueError("corHMM history seed or source likelihood changed.")
        groups = {i: [] for i in self.edges}
        for row in data["intervals"]:
            if row["edge"] not in groups or row["state"] not in self.states:
                raise ValueError("Unknown branch or joint state in corHMM history.")
            groups[row["edge"]].append(row)
        node_states, events = {}, []
        for edge_id, edge in sorted(self.edges.items()):
            rows = groups[edge_id]
            if not rows or [r["segment"] for r in rows] != list(range(1, len(rows)+1)):
                raise ValueError("corHMM history omits a branch or has unordered intervals.")
            if not close(rows[0]["older_age"], self.nodes[edge["parent"]]["age"]) or not close(rows[-1]["younger_age"], self.nodes[edge["child"]]["age"]):
                raise ValueError("corHMM intervals do not cover the complete branch.")
            for i, row in enumerate(rows):
                if row["older_age"] < row["younger_age"]:
                    raise ValueError("Reversed corHMM history interval.")
                if i:
                    previous = rows[i-1]
                    if not close(previous["younger_age"], row["older_age"]) or previous["state"] == row["state"]:
                        raise ValueError("Discontinuous or duplicated corHMM history interval.")
                    events.append(dict(sample=sample, event=len(events)+1, edge=edge_id,
                        age=row["older_age"], from_state=previous["state"], to_state=row["state"]))
            for node, state in ((edge["parent"], rows[0]["state"]), (edge["child"], rows[-1]["state"])):
                if node in node_states and node_states[node] != state:
                    raise ValueError("corHMM joint states disagree at a shared node.")
                node_states[node] = state
        if len(events) != len(data["events"]) or any(any(
                not close(actual[k], v) if k == "age" else actual[k] != v for k, v in wanted.items())
                for actual, wanted in zip(data["events"], events)):
            raise ValueError("corHMM transitions disagree with interval boundaries.")
        for node, row in self.nodes.items():
            observed = self.dictionary[node_states[node]]["observed_state"]
            if row["label"]:
                allowed = self.fit.get("allowed_observations")
                matches = observed in allowed[row["label"]] if allowed is not None else self.observed_states[observed]["label"] == self.observations[row["label"]]
                if not matches:
                    raise ValueError("corHMM history contradicts an observed tip state.")
        return dict(data, node_states=node_states)

    def project_observed(self, data):
        intervals, events = [], []
        for source in sorted(data["intervals"], key=lambda row: (row["edge"], row["segment"])):
            row = dict(source, state=self.dictionary[source["state"]]["observed_state"])
            previous = intervals[-1] if intervals and intervals[-1]["edge"] == row["edge"] else None
            if previous and previous["state"] == row["state"]:
                previous["younger_age"] = row["younger_age"]
                continue
            row["segment"] = previous["segment"] + 1 if previous else 1
            if previous:
                events.append(dict(sample=row["sample"], event=len(events)+1, edge=row["edge"],
                    age=row["older_age"], from_state=previous["state"], to_state=row["state"]))
            intervals.append(row)
        return dict(intervals=intervals, events=events, node_states={
            n: self.dictionary[s]["observed_state"] for n, s in data["node_states"].items()})

    def observed_view(self):
        return ObservedCorHMMHistoryView(self)


class ObservedCorHMMHistoryView:
    def __init__(self, reader):
        self.joint_reader = reader
        self.states = reader.observed_states

    def __getattr__(self, name):
        return getattr(self.joint_reader, name)

    def sample(self, number):
        return self.joint_reader.project_observed(self.joint_reader.sample(number))
