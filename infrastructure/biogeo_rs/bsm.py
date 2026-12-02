"""Strict reader and visualization-only network allocation for biogeo-rs BSM."""
import csv
import re
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from infrastructure.biogeo_rs.cli import (
    BiogeoProtocolError, read_key_values, validate_schema_fields,
)


_ESCAPES = {"%25": "%", "%09": "\t", "%0D": "\r", "%0A": "\n"}
_FORMATS = {
    "biogeo-bsm-full-tsv-v2": "biogeo-bsm-full-v2",
    "biogeo-bsm-full-sharded-tsv-v2": "biogeo-bsm-full-v2",
    "biogeo-bsm-compact-tsv-v2": "biogeo-bsm-compact-summary-v2",
    "biogeo-bsm-compact-sharded-tsv-v2": "biogeo-bsm-compact-summary-v2",
    "biogeo-bsm-summary-tsv-v2": "biogeo-bsm-compact-summary-v2",
    "biogeo-bsm-summary-sharded-tsv-v2": "biogeo-bsm-compact-summary-v2",
    "biogeo-bsm-compact-tsv-v3": "biogeo-bsm-compact-summary-v3",
    "biogeo-bsm-compact-sharded-tsv-v3": "biogeo-bsm-compact-summary-v3",
    "biogeo-bsm-full-tsv-v3": "biogeo-bsm-full-v3",
    "biogeo-bsm-full-sharded-tsv-v3": "biogeo-bsm-full-v3",
    "biogeo-bsm-summary-tsv-v3": "biogeo-bsm-compact-summary-v3",
    "biogeo-bsm-summary-sharded-tsv-v3": "biogeo-bsm-compact-summary-v3",
}
_DICTIONARIES = {"areas.tsv", "states.tsv", "nodes.tsv", "edges.tsv", "periods.tsv"}
_SAMPLED_TABLES = {
    "sample_event_counts.tsv", "anagenetic_events.tsv", "cladogenetic_splits.tsv",
    "node_states.tsv", "branch_segments.tsv", "sample_period_event_counts.tsv",
    "sample_state_occupancy.tsv", "sample_period_state_occupancy.tsv",
}


def _decode(value):
    return re.sub(r"%25|%09|%0D|%0A", lambda match: _ESCAPES[match.group()], value)


class BiogeoRSBSMReader:
    SOURCE_METHOD = "rust_candidate_equal_allocation_not_sampled"

    def __init__(self, result_directory, schema_dir):
        self.root = Path(result_directory).resolve()
        self.schemas = Path(schema_dir)
        self.metadata = read_key_values((self.root / "metadata.tsv").read_text(encoding="utf-8-sig"))
        self.format = self.metadata.get("format", "")
        self.schema_format = _FORMATS.get(self.format)
        if self.schema_format is None:
            raise BiogeoProtocolError("Unsupported biogeo-rs BSM format: %s" % self.format)
        validate_schema_fields(self.schemas, self.schema_format, "metadata.tsv", "key", self.metadata)
        if self.metadata.get("status") != "complete":
            raise BiogeoProtocolError("The biogeo-rs stochastic histories are incomplete.")
        self.sample_count = int(self.metadata["completed_samples"])
        self.version = 3 if self.format.endswith("-v3") else 2
        self._shard_directories = None

    def _sample_directories(self):
        if self._shard_directories is not None:
            return self._shard_directories
        if self.metadata.get("manifest_file") != "manifest.tsv":
            self._shard_directories = [self.root]
            return self._shard_directories
        with (self.root / "manifest.tsv").open("r", encoding="utf-8-sig", newline="") as stream:
            rows = [row for row in csv.reader(stream, delimiter="\t") if row]
        section = next((index for index, row in enumerate(rows) if row == ["shards"]), -1)
        if section < 1 or section + 1 >= len(rows):
            raise BiogeoProtocolError("BSM shard manifest has no shards section.")
        header = read_key_values(
            "\n".join("\t".join(row) for row in rows[:section]),
            "biogeo-bsm-shard-manifest-v1",
        )
        columns = rows[section + 1]
        records = []
        for row in rows[section + 2:]:
            if len(row) != len(columns):
                raise BiogeoProtocolError("Invalid BSM shard manifest row width.")
            records.append(dict(zip(columns, row)))
        validate_schema_fields(self.schemas, self.schema_format,
                               "manifest.tsv:shards", "column", columns)
        if (header.get("run_fingerprint") != self.metadata.get("run_fingerprint") or
                int(header.get("completed_samples", -1)) != self.sample_count):
            raise BiogeoProtocolError("BSM shard manifest disagrees with metadata.")
        directories = []
        next_sample = 0
        for row in records:
            if (int(row["sample_start"]) != next_sample or
                    int(row["sample_end_exclusive"]) <= next_sample):
                raise BiogeoProtocolError("BSM shards are not ordered and contiguous.")
            next_sample = int(row["sample_end_exclusive"])
            directory = (self.root / row["directory"]).resolve()
            if self.root not in directory.parents or not directory.is_dir():
                raise BiogeoProtocolError("BSM shard is missing or outside its result directory.")
            directories.append(directory)
        if next_sample != self.sample_count:
            raise BiogeoProtocolError("BSM shard manifest does not cover all samples.")
        self._shard_directories = directories
        return directories

    def iter_rows(self, name):
        if name not in _DICTIONARIES | _SAMPLED_TABLES:
            raise BiogeoProtocolError("Unknown biogeo-rs BSM table: %s" % name)
        directories = [self.root] if name in _DICTIONARIES else self._sample_directories()
        for directory in directories:
            with (directory / name).open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, delimiter="\t")
                validate_schema_fields(self.schemas, self.schema_format, name, "column",
                                       reader.fieldnames or [])
                for row in reader:
                    if None in row or any(value is None for value in row.values()):
                        raise BiogeoProtocolError("Invalid biogeo-rs BSM row in %s." % name)
                    yield row

    def count_rows(self):
        return self.iter_rows("sample_event_counts.tsv")

    @property
    def supports_events(self):
        return self.version == 3 and self.metadata.get("output_level") != "summary"

    def event_rows(self, scope):
        if not self.supports_events:
            raise BiogeoProtocolError("BSM event browsing requires a v3 full or compact result.")
        if scope not in ("anagenetic", "cladogenetic"):
            raise ValueError("Unknown BSM event scope.")
        areas = {int(row["area_index"]): _decode(row["area"])
                 for row in self.iter_rows("areas.tsv")}
        states = {int(row["state_index"]): int(row["range_bits"])
                  for row in self.iter_rows("states.tsv")}
        nodes = {int(row["node"]): {"label": _decode(row["label"]), "age": float(row["age"])}
                 for row in self.iter_rows("nodes.tsv")}
        edges = {int(row["edge"]): int(row["parent"])
                 for row in self.iter_rows("edges.tsv")}

        def range_label(index):
            bits = states[int(index)]
            return "+".join(areas[area] for area in sorted(areas) if bits & (1 << area)) or "null"

        if scope == "anagenetic":
            for row in self.iter_rows("anagenetic_events.tsv"):
                edge = int(row["edge"])
                parent = edges[edge]
                yield {
                    "sample": row["sample"], "scope": scope,
                    "event_kind": row["event_kind"],
                    "age": nodes[parent]["age"] - float(row["time_from_parent"]),
                    "node": nodes[parent]["label"] or str(parent), "node_id": str(parent), "edge": str(edge),
                    "source_range": range_label(row["from_state_index"]),
                    "target_range": range_label(row["to_state_index"]),
                    "source_area": (areas[int(row["source_area_index"])]
                                    if row["source_area_index"] != "NA" else "undetermined"),
                    "target_area": (areas[int(row["target_area_index"])]
                                    if row["target_area_index"] != "NA" else ""),
                    "source_status": row["source_status"],
                }
        else:
            for row in self.iter_rows("cladogenetic_splits.tsv"):
                node = int(row["node"])
                founder = row["founder_daughter_order"]
                target_state = (row["left_state_index"] if founder == "0" else
                                row["right_state_index"] if founder == "1" else "")
                target_bits = states[int(target_state)] if target_state else 0
                single_target = (range_label(target_state)
                                 if target_bits and not target_bits & (target_bits - 1) else "")
                yield {
                    "sample": row["sample"], "scope": scope,
                    "event_kind": row["event_kind"], "age": nodes[node]["age"],
                    "node": nodes[node]["label"] or str(node), "node_id": str(node), "edge": "",
                    "source_range": range_label(row["ancestor_state_index"]),
                    "target_range": range_label(target_state) if target_state else "",
                    "source_area": "undetermined" if founder != "NA" else "",
                    "target_area": single_target,
                    "source_status": row["source_status"],
                }

    def network_result(self, progress_callback=None):
        if not self.supports_events:
            raise BiogeoProtocolError(
                "A BSM v3 full or compact result with sampled event kinds is required for the network.")
        if (self.metadata.get("dispersal_source_sampling") != "not_sampled" or
                self.metadata.get("split_event_kind_basis") != "selected_cladogenetic_scenario"):
            raise BiogeoProtocolError("Unknown biogeo-rs BSM event or source semantics.")
        areas = {}
        for row in self.iter_rows("areas.tsv"):
            index = int(row["area_index"])
            if index in areas:
                raise BiogeoProtocolError("Duplicate BSM area index.")
            areas[index] = _decode(row["area"])
        if sorted(areas) != list(range(len(areas))) or len(set(areas.values())) != len(areas):
            raise BiogeoProtocolError("BSM area indices or names are invalid.")
        states = {}
        for row in self.iter_rows("states.tsv"):
            index = int(row["state_index"])
            if index in states:
                raise BiogeoProtocolError("Duplicate BSM state index.")
            bits = int(row["range_bits"])
            if bits < 0 or bits >> len(areas):
                raise BiogeoProtocolError("BSM state references an unknown area.")
            states[index] = bits

        edge_counts = defaultdict(lambda: [0.0, 0.0])
        skipped = 0

        def candidates(bits):
            return [index for index in areas if bits & (1 << index)]

        def allocate(sources, targets, component):
            nonlocal skipped
            if any(index not in areas for index in sources + targets):
                raise BiogeoProtocolError("BSM event references an unknown area.")
            pairs = {(source, target) for source in sources for target in targets
                     if source != target}
            if not pairs:
                skipped += 1
                return
            weight = 1.0 / len(pairs)
            for source, target in pairs:
                edge_counts[(areas[source], areas[target])][component] += weight

        scanned = 0
        for row in self.iter_rows("anagenetic_events.tsv"):
            scanned += 1
            if progress_callback is not None and scanned % 2000 == 0:
                progress_callback(scanned)
            kind = row["event_kind"]
            if kind == "range_expansion":
                if (row["source_status"] != "undetermined" or row["source_area_index"] != "NA" or
                        row["target_area_index"] == "NA"):
                    raise BiogeoProtocolError("Invalid Rust BSM expansion source semantics.")
                target = int(row["target_area_index"])
                allocate(candidates(states[int(row["from_state_index"])]), [target], 0)
            elif kind == "range_switching":
                if (row["source_status"] != "state_transition" or
                        "NA" in (row["source_area_index"], row["target_area_index"])):
                    raise BiogeoProtocolError("Invalid Rust BSM switching source semantics.")
                allocate([int(row["source_area_index"])], [int(row["target_area_index"])], 0)
            elif kind != "local_extirpation":
                raise BiogeoProtocolError("Unknown Rust BSM anagenetic event kind: %s" % kind)

        for row in self.iter_rows("cladogenetic_splits.tsv"):
            scanned += 1
            if progress_callback is not None and scanned % 2000 == 0:
                progress_callback(scanned)
            kind = row["event_kind"]
            if kind != "founder_event":
                if kind not in ("range_copying", "subset_sympatry", "vicariance"):
                    raise BiogeoProtocolError("Unknown Rust BSM split event kind: %s" % kind)
                continue
            daughter = row["founder_daughter_order"]
            if (daughter not in ("0", "1") or row["source_status"] != "undetermined" or
                    row["source_area_index"] != "NA"):
                raise BiogeoProtocolError("Invalid Rust BSM founder source semantics.")
            target_state = row["left_state_index" if daughter == "0" else "right_state_index"]
            allocate(candidates(states[int(row["ancestor_state_index"])]),
                     candidates(states[int(target_state)]), 1)

        if progress_callback is not None:
            progress_callback(scanned)
        edge_rows = [
            {"source_area": source, "target_area": target,
             "anagenetic_count": counts[0], "founder_count": counts[1]}
            for (source, target), counts in sorted(edge_counts.items())
        ]
        warnings = [
            "biogeo-rs did not sample dispersal source areas. Network links for expansions "
            "and founder events are equal allocations among candidate source/target pairs, "
            "not sampled routes or route posterior probabilities. Switching uses the "
            "recorded single-area state transition."
        ]
        if skipped:
            warnings.append("%d event(s) had no distinct candidate source/target pair and are absent from the network." % skipped)
        return SimpleNamespace(
            summary={"nummaps": self.sample_count,
                     "network_source_assignment_method": self.SOURCE_METHOD},
            precomputed_bsm_network_edges=edge_rows,
            precomputed_bsm_node_rows=[{"area_code": value, "name": value}
                                       for value in areas.values()],
            precomputed_bsm_network_available=True,
            parse_warnings=warnings,
        )
