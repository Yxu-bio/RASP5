"""Explicit history backends for Weave; corHMM is projected to observed states."""
import csv
import json

from infrastructure.phytools.trait_history_reader import TraitHistoryReader, sha256


TRAIT_HISTORY_TYPES = ("trait_history_set", "corhmm_history_set")


def read_trait_histories(links, project, object_id):
    item, path, unused = links._required(project, object_id, TRAIT_HISTORY_TYPES)
    if item.object_type == "corhmm_history_set":
        from infrastructure.corhmm.history_reader import CorHMMHistoryReader
        return CorHMMHistoryReader(path, deep=True).observed_view()
    return TraitHistoryReader(path, deep=True)


def trait_provenance(reader):
    if hasattr(reader, "joint_reader"):
        return dict(backend=reader.metadata["backend"], backend_version=reader.metadata["backend_version"],
                    r_version=reader.metadata["r_version"], state_view="observed",
                    hidden_categories=reader.config.rate_categories, fit_config=reader.metadata["fit_config"],
                    joint_state_dictionary=reader.fit["dictionary"],
                    observed_states=list(reader.states.values()),
                    uncertainty=reader.metadata["uncertainty"])
    return {key: reader.metadata[key] for key in ("backend", "phytools_version", "r_version")}


def trait_labels(path, kind):
    """Read only the small, hash-bound dictionary on Qt's thread, not all maps."""
    meta = json.loads(path.read_text(encoding="utf-8"))
    if kind == "corhmm_history_set":
        if (meta.get("format"), meta.get("version"), meta.get("status")) != ("rasp5-corhmm-histories", 1, "complete"):
            raise ValueError("Unknown or incomplete corHMM histories.")
        name = "fit.json"
    elif kind == "trait_history_set":
        name = "states.tsv"
    else:
        raise ValueError("Unsupported trait history backend.")
    entries = [r for r in meta["files"] if r["path"] == name]
    source = path.parent / name
    if len(entries) != 1 or sha256(source) != entries[0]["sha256"]:
        raise ValueError("Trait history state dictionary is missing or changed.")
    if kind == "corhmm_history_set":
        labels = json.loads(source.read_text(encoding="utf-8"))["observed_labels"]
    else:
        with source.open(encoding="utf-8-sig", newline="") as stream:
            labels = [r["label"] for r in csv.DictReader(stream, delimiter="\t")]
    if len(labels) < 2 or len(set(labels)) != len(labels) or any(not isinstance(s, str) or not s for s in labels):
        raise ValueError("Histories need at least two distinct labeled observed states.")
    return labels
