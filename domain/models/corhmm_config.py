import math
import os
from dataclasses import dataclass, field
from typing import List


CORHMM_VERSION = "2.10.5"


def history_unavailable_reason(version, fixed_nodes=False):
    if version != CORHMM_VERSION:
        return ("This saved corHMM %s result remains viewable. To sample new histories, fit the model "
                "with corHMM %s. No automatic refit was attempted." % (version or "unknown", CORHMM_VERSION))
    if fixed_nodes:
        return ("History sampling from node-constrained fits is not enabled: native history node clamps "
                "have not been verified to reproduce fitting with fixed ancestral nodes.")
    return ""


def same_settings(a, b):
    """R JSON numbers may differ by the last few decimal digits."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same_settings(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same_settings(x, y) for x, y in zip(a, b))
    if type(a) in (float, int) and type(b) in (float, int) and float in (type(a), type(b)):
        return math.isclose(a, b, rel_tol=1e-13)
    return type(a) is type(b) and a == b


def canonical_root_prior(value):
    # Read the former RASP alias without forwarding it as a native fitting flag.
    return "equal" if value == "flat" else value


@dataclass
class CorHMMConfig:
    trait_columns: List[str]
    trait_column: str = ""
    model: str = "ARD"
    rate_categories: int = 1
    root_prior: str = "yang"
    starts: int = 4
    threads: int = min(4, os.cpu_count() or 1)
    seed: int = 1
    lower_bound: float = 1e-9
    upper_bound: float = 100.0
    max_evaluations: int = 1000000
    relative_tolerance: float = 1.4901161193847656e-8
    lewis_ascertainment: bool = False
    selected_traits: List[str] = field(default_factory=list)
    collapse: bool = True
    dependence: str = "dependent"
    rate_matrix: list = field(default_factory=list)
    fixed_rates: list = field(default_factory=list)
    initial_rates: list = field(default_factory=list)
    root_weights: list = field(default_factory=list)
    node_method: str = "marginal"
    fixed_nodes: list = field(default_factory=list)

    def __post_init__(self):
        self.root_prior = canonical_root_prior(self.root_prior)

    @property
    def columns(self):
        return self.selected_traits or [self.trait_column]

    def validate_for_fit(self):
        self.validate()
        if self.lewis_ascertainment:
            raise ValueError("Lewis ascertainment correction is unavailable: corHMM 2.10.5 does not return the likelihood conditional on variable tips.")
        if self.fixed_nodes and (self.rate_categories != 1 or self.node_method != "none"):
            raise ValueError("Fixed nodes require one rate category and None (fit only). Native reconstruction does not reliably condition all nodes on these constraints.")

    def validate(self):
        self.root_prior = canonical_root_prior(self.root_prior)
        if not self.trait_column and self.trait_columns:
            self.trait_column = self.trait_columns[0]
        if self.trait_column not in self.trait_columns:
            raise ValueError("corHMM requires a selected trait column.")
        if self.model not in ("ER", "SYM", "ARD") or self.root_prior not in ("yang", "equal", "maddfitz", "custom"):
            raise ValueError("Unsupported corHMM model or root prior.")
        if len(set(self.columns)) != len(self.columns) or any(c not in self.trait_columns for c in self.columns):
            raise ValueError("Select unique trait columns present in the dataset.")
        if self.dependence not in ("dependent", "independent", "custom") or self.node_method not in ("marginal", "joint", "scaled", "none"):
            raise ValueError("Unsupported dependence or reconstruction mode.")
        if self.dependence == "independent" and (self.rate_categories != 1 or self.model != "ARD"):
            raise ValueError("Independent-character model uses native ARD constraints and one rate category; use a custom matrix for other constraints.")
        if self.dependence == "custom":
            n = len(self.rate_matrix)
            if n < 2 or n > 64 or any(len(row) != n for row in self.rate_matrix):
                raise ValueError("Custom rate-index matrix must be square (2-64 states).")
            if any(type(v) is not int or v < 0 for row in self.rate_matrix for v in row) or any(self.rate_matrix[i][i] != 0 for i in range(n)):
                raise ValueError("Rate indices must be nonnegative integers; diagonal is zero.")
            indices = set(v for row in self.rate_matrix for v in row) - {0}
            if not indices or indices != set(range(1, max(indices)+1)):
                raise ValueError("Positive rate indices must be consecutive from 1; equal indices share a rate.")
        elif self.rate_matrix:
            raise ValueError("A custom matrix requires Custom dependence mode.")
        for values in (self.fixed_rates, self.initial_rates, self.root_weights):
            if not isinstance(values, list) or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values):
                raise ValueError("Rates and root weights must be finite nonnegative numbers.")
        if self.fixed_rates and self.initial_rates:
            raise ValueError("Choose fixed rates or initial rates, not both.")
        if any(v <= 0 for v in self.fixed_rates + self.initial_rates):
            raise ValueError("Rates must be positive; disable a transition with matrix index 0.")
        if (self.fixed_rates or self.initial_rates) and self.starts != 1:
            raise ValueError("Fixed or explicit initial rates require one start.")
        if self.root_prior == "custom":
            if not self.root_weights or abs(sum(self.root_weights)-1) > 1e-10:
                raise ValueError("Custom root probabilities must sum to one.")
        elif self.root_weights:
            raise ValueError("Root weights require the Custom root prior.")
        clades = set()
        for row in self.fixed_nodes:
            if (not isinstance(row,dict) or set(row)!={"taxa","state"} or not isinstance(row["taxa"],list) or
                    len(row["taxa"])<2 or any(not isinstance(t,str) or not t for t in row["taxa"]) or
                    len(set(row["taxa"]))!=len(row["taxa"]) or type(row["state"]) is not int or row["state"]<1):
                raise ValueError("Fixed nodes need a descendant-taxa list and a positive joint-state index.")
            clade=tuple(sorted(row["taxa"]))
            if clade in clades:
                raise ValueError("Repeated fixed node.")
            clades.add(clade)
        for key, lo, hi in (("rate_categories", 1, 8), ("starts", 1, 128), ("threads", 1, 128),
                            ("seed", 0, 2147483646), ("max_evaluations", 1, 100000000)):
            value = getattr(self, key)
            if isinstance(value, bool) or int(value) != value or not lo <= value <= hi:
                raise ValueError("Invalid corHMM " + key)
        if not all(math.isfinite(x) for x in (self.lower_bound, self.upper_bound, self.relative_tolerance)):
            raise ValueError("corHMM bounds and tolerance must be finite.")
        if not 0 < self.lower_bound < self.upper_bound or not 0 < self.relative_tolerance < 1:
            raise ValueError("corHMM requires 0 < lower bound < upper bound and 0 < tolerance < 1.")


def start_seed(seed, index):
    return (int(seed) + 104729 * int(index)) % 2147483647
