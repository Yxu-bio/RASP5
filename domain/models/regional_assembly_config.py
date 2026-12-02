"""Persisted settings for regional assembly; no engine defaults are inferred."""
import math
from dataclasses import dataclass, field


METHOD = "Regional Assembly"
OBJECT_TYPE = "regional_assembly_result"
KINDS = ("in_situ", "immigration", "emigration", "unresolved")


def present_day_tolerance(source):
    value = source.get("present_day_tolerance_ma", 0.)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("Present-day tolerance must be a finite, non-negative Ma value.")
    return value


@dataclass
class RegionalAssemblyConfig:
    mode: str = "histories"
    sources: list = field(default_factory=list)
    regions: dict = field(default_factory=dict)
    event_file: str = ""
    bin_width: float = 1.0
    max_age: float = 0.0
    replicates: int = 20
    seed: int = 1
    smoothing_bins: int = 5

    def validate(self):
        if self.mode not in ("histories", "dated_events"):
            raise ValueError("Unknown regional assembly input mode.")
        if not isinstance(self.sources, list) or not isinstance(self.regions, dict) or not isinstance(self.event_file, str):
            raise ValueError("Invalid regional input collection.")
        for value, positive in ((self.bin_width, True), (self.max_age, False)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or (positive and value == 0):
                raise ValueError("Time settings must be finite; bin width must be positive.")
        if type(self.replicates) is not int or not 1 <= self.replicates <= 10000:
            raise ValueError("Joint histories must be between 1 and 10000.")
        if type(self.seed) is not int or not 0 <= self.seed <= 2147483646:
            raise ValueError("Invalid history pairing seed.")
        if type(self.smoothing_bins) is not int or not 1 <= self.smoothing_bins <= 101 or self.smoothing_bins % 2 != 1:
            raise ValueError("Smoothing requires an odd number of bins from 1 to 101.")
        if self.mode == "dated_events":
            if not self.event_file or self.sources or self.regions:
                raise ValueError("Select one dated-event CSV; do not mix it with BSM histories.")
            return
        if self.event_file or not self.sources or not self.regions:
            raise ValueError("Select saved histories and define at least one shared region.")
        ids, clades = set(), {}
        for source in self.sources:
            required = {"object_id", "clade", "group", "area_mapping", "ma_per_unit"}
            if not isinstance(source, dict) or not required <= set(source) or set(source)-required-{"weight", "present_day_tolerance_ma"}:
                raise ValueError("Unknown or incomplete regional history settings.")
            present_day_tolerance(source)
            if any(not isinstance(source[k], str) or source[k] != source[k].strip() for k in ("object_id", "clade", "group")):
                raise ValueError("Clade, group and object names must be unambiguous strings.")
            if not source["object_id"] or source["object_id"] in ids or not source["clade"].strip():
                raise ValueError("Each selected history pool needs a distinct result and an explicit clade name.")
            ids.add(source["object_id"])
            weight = source.get("weight", 1.)
            if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight <= 0:
                raise ValueError("History-pool weights must be positive finite numbers.")
            scale = source["ma_per_unit"]
            if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(scale) or scale <= 0:
                raise ValueError("Ma per tree unit must be positive and finite.")
            mapping = source["area_mapping"]
            if not isinstance(mapping, dict) or not mapping or any(not isinstance(v, str) or not v.strip() or v != v.strip() for v in list(mapping)+list(mapping.values())) or len(set(mapping.values())) != len(mapping):
                raise ValueError("Map each native area to a distinct shared area; merge areas in Regions instead.")
            definition = (source["group"], frozenset(mapping.values()))
            if source["clade"] in clades and clades[source["clade"]] != definition:
                raise ValueError("All history pools of a clade must use the same group and shared areas: " + source["clade"])
            clades[source["clade"]] = definition
        available = {value for source in self.sources for value in source["area_mapping"].values()}
        for name, members in self.regions.items():
            if not isinstance(name, str) or not name.strip() or name != name.strip() or not isinstance(members, list) or not members or any(not isinstance(m, str) for m in members) or len(members) != len(set(members)) or not set(members) <= available:
                raise ValueError("Region names and their shared-area membership must be explicit and valid.")
