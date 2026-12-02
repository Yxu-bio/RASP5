"""Read inspected, versioned conditional BSM source allocations."""
import csv
import math
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from infrastructure.biogeo_rs.bsm import _decode
from infrastructure.biogeo_rs.cli import (
    BiogeoProtocolError, read_key_values, stable_fingerprint, validate_schema_fields,
)

FORMAT = "biogeo-bsm-source-attribution-v1"
PROBABILITY_FORMAT = "biogeo-bsm-source-attribution-v2"
ASSIGNED = {"weighted_sampled", "unique_candidate", "state_transition"}


class BiogeoRSSourceReader:
    """The caller must bind and inspect the fit/BSM/source trio before displaying it."""

    SOURCE_METHOD = "rust_effective_dmat_conditional_sampled"
    PROBABILITY_METHOD = "rust_effective_dmat_joint_conditional_probabilities"
    source_attribution = True

    def __init__(self, root, bsm_reader):
        self.root = Path(root).resolve()
        self.bsm = bsm_reader
        self.schemas = bsm_reader.schemas
        self.sample_count = bsm_reader.sample_count
        self.format = read_key_values((self.root / "metadata.tsv").read_text(encoding="utf-8-sig")).get("format")
        if self.format not in (FORMAT, PROBABILITY_FORMAT):
            raise BiogeoProtocolError("Unsupported source attribution format: %s" % self.format)
        self.probability_allocation = self.format == PROBABILITY_FORMAT
        with (self.schemas / (self.format + ".schema.tsv")).open(encoding="utf-8-sig") as stream:
            if stream.readline().strip() != "biogeo-schema-contract-v1":
                raise BiogeoProtocolError("Unknown source attribution schema.")
            self.contract = list(csv.DictReader(stream, delimiter="\t"))
        self.metadata = self._keys("metadata.tsv")
        self.complete = self._keys("complete.tsv")
        for name in (("metadata", "files", "route-files") if self.probability_allocation
                     else ("metadata", "files")):
            key = "route_files_fingerprint" if name == "route-files" else name + "_fingerprint"
            if stable_fingerprint((self.root / (name + ".tsv")).read_bytes()) != self.complete[key]:
                raise BiogeoProtocolError("Source attribution %s fingerprint mismatch." % name)
        self.files = list(self._table(self.root / "files.tsv", "files.tsv"))
        if len(self.files) != int(self.complete["chunks"]):
            raise BiogeoProtocolError("Source attribution chunk count mismatch.")
        for index, entry in enumerate(self.files):
            if (int(entry["chunk"]) != index or
                    entry["file"] != "shards/sources-%08d.tsv" % index or
                    not 1 <= int(entry["rows"]) <= (256 if self.probability_allocation else 4096)):
                raise BiogeoProtocolError("Invalid source attribution file inventory.")
        if sum(int(entry["rows"]) for entry in self.files) != int(self.complete["events"]):
            raise BiogeoProtocolError("Source attribution event count mismatch.")
        self.route_files = []
        if self.probability_allocation:
            self.route_files = list(self._table(self.root / "route-files.tsv", "route-files.tsv"))
            if len(self.route_files) != len(self.files):
                raise BiogeoProtocolError("Source route inventory has a different chunk count.")
            for index, entry in enumerate(self.route_files):
                if (int(entry["chunk"]) != index or
                        entry["file"] != "shards/route-candidates-%08d.tsv" % index):
                    raise BiogeoProtocolError("Invalid source route file inventory.")
            if sum(int(entry["rows"]) for entry in self.route_files) != int(self.complete["route_rows"]):
                raise BiogeoProtocolError("Source route count mismatch.")
        if self.metadata["analysis_result_fingerprint"] != bsm_reader.metadata.get("analysis_result_fingerprint"):
            raise BiogeoProtocolError("Sources are bound to a different fitted model.")
        self.areas = {int(row["area_index"]): _decode(row["area"])
                      for row in bsm_reader.iter_rows("areas.tsv")}
        self.states = {int(row["state_index"]): int(row["range_bits"])
                       for row in bsm_reader.iter_rows("states.tsv")}
        self.nodes = {int(row["node"]): _decode(row["label"])
                      for row in bsm_reader.iter_rows("nodes.tsv")}

    def _validate(self, location, values):
        for field in self.contract:
            if field["location"] != location or field["name"] not in values:
                continue
            value = values[field["name"]]
            kind = field["value_type"]
            if value is None:
                raise BiogeoProtocolError("Missing source field: %s." % field["name"])
            valid = True
            if kind == "literal":
                valid = value == field["constraint"]
            elif kind == "enum":
                valid = value in field["constraint"].split("|")
            elif kind.startswith("na_or_") and value == "NA":
                continue
            elif kind.replace("na_or_", "") in ("u64", "usize"):
                valid = value.isdecimal() and 0 <= int(value) < 2 ** 64
            elif kind.replace("na_or_", "") == "f64":
                try:
                    valid = math.isfinite(float(value))
                except ValueError:
                    valid = False
            elif kind == "hex16":
                valid = len(value) == 16 and all(c in "0123456789abcdef" for c in value)
            if not valid:
                raise BiogeoProtocolError("Unsupported source field %s=%s." % (field["name"], value))

    def _keys(self, name):
        values = read_key_values((self.root / name).read_text(encoding="utf-8-sig"))
        validate_schema_fields(self.schemas, self.format, name, "key", values)
        self._validate(name, values)
        return values

    def _table(self, path, location):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            validate_schema_fields(self.schemas, self.format, location, "column", reader.fieldnames or [])
            for row in reader:
                if None in row or any(v is None for v in row.values()):
                    raise BiogeoProtocolError("Invalid source attribution row width.")
                self._validate(location, row)
                yield row

    def rows(self, progress_callback=None):
        if self.probability_allocation:
            for row, _candidates in self._probability_rows(progress_callback):
                yield row
            return
        counts, reasons = Counter(), Counter()
        scanned = 0
        for entry in self.files:
            path = (self.root / entry["file"]).resolve()
            if self.root not in path.parents or not path.is_file():
                raise BiogeoProtocolError("Source chunk is missing or outside its result directory.")
            data = path.read_bytes()
            if len(data) != int(entry["bytes"]) or stable_fingerprint(data) != entry["fingerprint"]:
                raise BiogeoProtocolError("Source chunk fingerprint mismatch.")
            chunk_rows = list(self._table(path, "shards/sources-*.tsv"))
            if len(chunk_rows) != int(entry["rows"]):
                raise BiogeoProtocolError("Source chunk row count mismatch.")
            for row in chunk_rows:
                if int(row["sample"]) >= self.sample_count:
                    raise BiogeoProtocolError("Source row references an unknown history.")
                status = row["assignment_status"]
                if status in ASSIGNED:
                    if (row["source_area_index"] == "NA" or row["target_area_index"] == "NA" or
                            int(row["source_area_index"]) not in self.areas or
                            int(row["target_area_index"]) not in self.areas or
                            row["source_area_index"] == row["target_area_index"] or
                            row["conditional_probability"] == "NA" or
                            not 0 < float(row["conditional_probability"]) <= 1 or
                            row["event_kind"] not in ("range_expansion", "range_switching", "founder_event")):
                        raise BiogeoProtocolError("Invalid assigned source/target or conditional probability.")
                counts[status] += 1
                reasons[row["reason"]] += 1
                scanned += 1
                if progress_callback and scanned % 2000 == 0:
                    progress_callback(scanned)
                yield row
        for key, value in self.complete.items():
            if key.startswith("status.") and counts[key[7:]] != int(value):
                raise BiogeoProtocolError("Source assignment status count mismatch.")
            if key.startswith("reason.") and reasons[key[7:]] != int(value):
                raise BiogeoProtocolError("Source assignment reason count mismatch.")
        if progress_callback:
            progress_callback(scanned)

    def _chunk_table(self, entry, location):
        path = (self.root / entry["file"]).resolve()
        if self.root not in path.parents or not path.is_file():
            raise BiogeoProtocolError("Source chunk is missing or outside its result directory.")
        data = path.read_bytes()
        if len(data) != int(entry["bytes"]) or stable_fingerprint(data) != entry["fingerprint"]:
            raise BiogeoProtocolError("Source chunk fingerprint mismatch: %s" % entry["file"])
        return self._table(path, location)

    def _probability_rows(self, progress_callback=None):
        counts, reasons = Counter(), Counter()
        scanned = route_count = 0
        for source_file, route_file in zip(self.files, self.route_files):
            source_rows = list(self._chunk_table(source_file, "shards/sources-*.tsv"))
            if len(source_rows) != int(source_file["rows"]):
                raise BiogeoProtocolError("Source chunk row count mismatch.")
            routes = iter(self._chunk_table(route_file, "shards/route-candidates-*.tsv"))
            chunk_routes = 0
            seen_events = set()
            for row in source_rows:
                key = (row["sample"], row["event_id"])
                if int(row["sample"]) >= self.sample_count or key in seen_events:
                    raise BiogeoProtocolError("Duplicate or out-of-range source event.")
                seen_events.add(key)
                status = row["assignment_status"]
                expected = int(row["positive_candidates"])
                if (status in ("probability_distribution", "state_transition")) != (expected > 0):
                    raise BiogeoProtocolError("Source event status and route count disagree.")
                if expected and row["event_kind"] not in ("range_expansion", "range_switching", "founder_event"):
                    raise BiogeoProtocolError("A non-dispersal event has route candidates.")
                candidates = []
                previous_pair = None
                probability_sum = 0.0
                for _ in range(expected):
                    candidate = next(routes, None)
                    if candidate is None or (candidate["sample"], candidate["event_id"]) != key:
                        raise BiogeoProtocolError("Source route does not match its original event.")
                    pair = (int(candidate["source_area_index"]), int(candidate["target_area_index"]))
                    probability = float(candidate["conditional_probability"])
                    if (pair[0] not in self.areas or pair[1] not in self.areas or
                            pair[0] == pair[1] or (previous_pair is not None and pair <= previous_pair) or
                            not 0 < probability <= 1):
                        raise BiogeoProtocolError("Invalid source route probability or area pair.")
                    previous_pair = pair
                    probability_sum += probability
                    candidates.append(candidate)
                if expected and abs(probability_sum - 1.0) > 1e-12:
                    raise BiogeoProtocolError("Source route probabilities do not sum to one event.")
                chunk_routes += expected
                route_count += expected
                counts[status] += 1
                reasons[row["reason"]] += 1
                scanned += 1
                if progress_callback and scanned % 2000 == 0:
                    progress_callback(scanned)
                yield row, candidates
            if chunk_routes != int(route_file["rows"]) or next(routes, None) is not None:
                raise BiogeoProtocolError("Source route chunk row count mismatch.")
        if scanned != int(self.complete["events"]) or route_count != int(self.complete["route_rows"]):
            raise BiogeoProtocolError("Source event or route total mismatch.")
        for key, value in self.complete.items():
            if key.startswith("status.") and counts[key[7:]] != int(value):
                raise BiogeoProtocolError("Source assignment status count mismatch.")
            if key.startswith("reason.") and reasons[key[7:]] != int(value):
                raise BiogeoProtocolError("Source assignment reason count mismatch.")
        if progress_callback:
            progress_callback(scanned)

    def _range(self, index):
        if index == "NA":
            return ""
        bits = self.states[int(index)]
        return "+".join(self.areas[i] for i in sorted(self.areas) if bits & (1 << i)) or "null"

    def event_rows(self, scope):
        source_rows = (self._probability_rows() if self.probability_allocation
                       else ((row, ()) for row in self.rows()))
        for row, candidates in source_rows:
            if scope is not None and row["event_scope"] != scope:
                continue
            event = dict(row)
            node = row["node"]
            event.update(
                scope=row["event_scope"], age=float(row["age_before_present"]), node_id=node,
                node=self.nodes.get(int(node), node) if node != "NA" else "",
                source_range=self._range(row["source_state_index"]),
                target_range=self._range(row["target_state_index"]),
                source_area=self.areas[int(row["source_area_index"])] if row["source_area_index"] != "NA" else "",
                target_area=self.areas[int(row["target_area_index"])] if row["target_area_index"] != "NA" else "",
                source_status=row["assignment_status"],
            )
            if self.probability_allocation:
                event["route_candidates"] = [
                    (self.areas[int(c["source_area_index"])], self.areas[int(c["target_area_index"])],
                     c["conditional_probability"]) for c in candidates]
                event["route_probabilities"] = "; ".join(
                    "%s -> %s: %.17g" % (
                        self.areas[int(candidate["source_area_index"])],
                        self.areas[int(candidate["target_area_index"])],
                        float(candidate["conditional_probability"]))
                    for candidate in candidates)
            yield event

    def network_result(self, progress_callback=None):
        edges = defaultdict(lambda: [0.0, 0.0])
        statuses = Counter()
        undetermined_reasons = Counter()
        source_rows = (self._probability_rows(progress_callback) if getattr(self, "probability_allocation", False)
                       else ((row, ()) for row in self.rows(progress_callback)))
        route_rows = 0
        for row, candidates in source_rows:
            status = row["assignment_status"]
            statuses[status] += 1
            if status == "undetermined":
                undetermined_reasons[row["reason"]] += 1
            if self.probability_allocation:
                component = 1 if row["event_kind"] == "founder_event" else 0
                for candidate in candidates:
                    pair = (self.areas[int(candidate["source_area_index"])],
                            self.areas[int(candidate["target_area_index"])])
                    edges[pair][component] += float(candidate["conditional_probability"])
                    route_rows += 1
                continue
            if status not in ASSIGNED:
                continue
            pair = (self.areas[int(row["source_area_index"])], self.areas[int(row["target_area_index"])])
            component = 1 if row["event_kind"] == "founder_event" else 0
            edges[pair][component] += 1
        return SimpleNamespace(
            summary={"nummaps": self.sample_count,
                     "network_source_assignment_method": (self.PROBABILITY_METHOD if self.probability_allocation
                                                          else self.SOURCE_METHOD),
                     "source_allocation_mode": "probabilities" if self.probability_allocation else "sample",
                     "source_seed": self.metadata["source_seed"],
                     "source_assignment_counts": dict(statuses),
                     "source_reason_counts": dict(undetermined_reasons),
                     "source_route_rows": route_rows},
            precomputed_bsm_network_available=True,
            precomputed_bsm_network_edges=[
                dict(source_area=s, target_area=t, anagenetic_count=n[0], founder_count=n[1])
                for (s, t), n in sorted(edges.items())],
            precomputed_bsm_node_rows=[dict(area_code=a, name=a) for a in self.areas.values()],
            parse_warnings=[(
                "Conditional route probabilities from saved histories: %d original events have %d route "
                "candidate rows. Each assignable original event contributes a total of one across its routes; "
                "%d undetermined events contribute no edge. These are expected contributions, not sampled routes."
                % (sum(statuses.values()), route_rows, statuses["undetermined"])
                if self.probability_allocation else
                "Conditional source allocation from saved histories; source seed %s. "
                "%d undetermined events are not drawn; %d events have no dispersal source. "
                "Each assigned event contributes once, without probability weighting." % (
                    self.metadata["source_seed"], statuses["undetermined"], statuses["not_applicable"]))],
        )
