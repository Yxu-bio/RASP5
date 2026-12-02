"""Explicit settings for paper-style time-sliced trait variance."""
from dataclasses import asdict, dataclass, field
import math
from typing import List, Dict


@dataclass
class DTTConfig:
    trait_column: str = ""
    transform: str = "log10"
    split_method: str = "gradual_corrected"
    time_unit: str = "tree units"
    youngest_tip_age: float = 0.0
    time_step: float = 5.0
    oldest_slice: float = 0.0
    youngest_slice: float = 0.0
    bootstrap_count: int = 100
    seed: int = 1
    threads: int = 2
    dated_tree_confirmed: bool = False
    scope_taxa: List[str] = field(default_factory=list)
    scope_name: str = "Whole tree"
    partition: bool = True
    groups: List[Dict] = field(default_factory=list)

    def validate(self):
        if any(type(getattr(self, name)) is not int for name in ("bootstrap_count", "seed", "threads")):
            raise ValueError("DTT replicates, seed and threads must be integers.")
        if type(self.dated_tree_confirmed) is not bool or type(self.partition) is not bool:
            raise ValueError("DTT date confirmation and partition settings must be explicit booleans.")
        if not isinstance(self.scope_taxa, list) or len(set(self.scope_taxa)) != len(self.scope_taxa):
            raise ValueError("DTT lineage taxa must be a distinct list.")
        if not self.trait_column:
            raise ValueError("Select a continuous trait column for DTT.")
        if not self.dated_tree_confirmed:
            raise ValueError("DTT requires time-calibrated branch durations. Confirm the tree's time units.")
        if self.transform not in ("none", "log", "log10"):
            raise ValueError("Unsupported DTT trait transform.")
        if self.split_method not in ("gradual_corrected", "gradual", "equal"):
            raise ValueError("Unsupported DTT time-slicing method.")
        if self.time_unit not in ("Ma", "tree units"):
            raise ValueError("Unsupported DTT time unit.")
        for name in ("youngest_tip_age", "time_step", "oldest_slice", "youngest_slice"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError("DTT %s must be finite and non-negative." % name.replace("_", " "))
        if self.time_step <= 0 or self.oldest_slice <= self.youngest_slice:
            raise ValueError("DTT needs a positive slice interval and oldest slice > youngest slice.")
        if (self.oldest_slice - self.youngest_slice) / self.time_step > 5000:
            raise ValueError("DTT supports at most 5,001 time slices per run. Increase the slice interval.")
        if not 1 <= self.bootstrap_count <= 100000 or not 1 <= self.seed <= 2147483646:
            raise ValueError("DTT needs 1-100,000 replicates and a seed between 1 and 2147483646.")
        if not 1 <= self.threads <= 64:
            raise ValueError("DTT threads must be between 1 and 64.")
        seen, names = set(), set()
        for group in self.groups:
            taxa = frozenset(group.get("taxa", []))
            name = str(group.get("name", "")).strip()
            if not name or name == "Remaining lineages" or name in names or len(taxa) < 2 or taxa in seen:
                raise ValueError("DTT groups need unique names and distinct clades containing at least two taxa.")
            seen.add(taxa)
            names.add(name)

    def to_preset_dict(self):
        return asdict(self)
