from dataclasses import dataclass, field
import os
from typing import List


TRAIT_HISTORY_METHOD = "Discrete Trait Histories"


@dataclass
class TraitHistoryConfig:
    trait_columns: List[str] = field(default_factory=list)
    trait_column: str = ""
    model: str = "SYM"
    root_prior: str = "equal"
    histories: int = 100
    seed: int = 1
    threads: int = field(default_factory=lambda: min(4, os.cpu_count() or 1))

    def validate(self):
        if not self.trait_column or self.trait_column not in self.trait_columns:
            raise ValueError("Select a discrete trait column present in the dataset.")
        if self.model not in ("ER", "SYM", "ARD"):
            raise ValueError("Unsupported discrete trait transition model.")
        if self.root_prior not in ("equal", "estimated", "fitzjohn"):
            raise ValueError("Unsupported SIMMAP root prior.")
        for name, low, high in (("histories", 1, 1000000), ("seed", 0, 2147483646), ("threads", 1, 128)):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("%s must be an integer from %s to %s." % (name, low, high))


def history_seed(seed, sample):
    # Stable per-history seeds keep results unchanged by worker count or chunks.
    return (int(seed) + 104729 * int(sample)) % 2147483647
