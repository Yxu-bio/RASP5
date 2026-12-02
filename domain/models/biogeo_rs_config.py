from dataclasses import dataclass, field
import math
from typing import Dict


@dataclass
class BiogeoRSConfig:
    parallel_trees: int = 2
    selected_model: str = "DEC"
    max_range_size: int = 0
    include_null_range: bool = False
    root_prior: str = "flat"
    root_age: str = ""
    range_constraints: Dict = field(default_factory=dict)
    min_branch_length: float = 0.0
    missing_branch_length_fill: str = ""
    comparison_criterion: str = "aic"
    optimization_initial_step: float = 0.2
    optimization_tolerance: float = 1e-8
    optimization_max_iterations: int = 200
    parameter_tables: Dict[str, str] = field(default_factory=dict)
    modifier_paths: Dict[str, str] = field(default_factory=dict)
    visual_strata: Dict = field(default_factory=dict)
    visual_modifiers: Dict = field(default_factory=dict)

    def validate(self):
        if type(self.parallel_trees) is not int or not 1 <= self.parallel_trees <= 256:
            raise ValueError("Parallel trees must be an integer between 1 and 256.")
        if self.selected_model not in {"DEC", "DEC+J", "DIVALIKE", "DIVALIKE+J", "BAYAREALIKE", "BAYAREALIKE+J"}:
            raise ValueError("Select a supported biogeo-rs model.")
        if self.max_range_size < 1:
            raise ValueError("Maximum range size must be positive.")
        if self.root_prior not in ("flat", "equal"):
            raise ValueError("Root prior must be flat or equal.")
        if self.root_age and (not math.isfinite(float(self.root_age)) or float(self.root_age) <= 0):
            raise ValueError("Root age must be finite and positive, or blank to keep the original scale.")
        if self.range_constraints:
            from infrastructure.biogeo_rs.input_settings import validate_range_constraints
            validate_range_constraints(self.range_constraints, self.max_range_size)
        if self.comparison_criterion not in ("aic", "aicc"):
            raise ValueError("Comparison criterion must be AIC or AICc.")
        if not math.isfinite(self.min_branch_length) or self.min_branch_length < 0:
            raise ValueError("Minimum branch length cannot be negative.")
        if self.missing_branch_length_fill and (
                not math.isfinite(float(self.missing_branch_length_fill)) or
                float(self.missing_branch_length_fill) <= 0):
            raise ValueError("Missing branch length fill must be positive.")
        if (not math.isfinite(self.optimization_initial_step) or
                not math.isfinite(self.optimization_tolerance) or
                self.optimization_initial_step <= 0 or self.optimization_tolerance <= 0):
            raise ValueError("Optimization step and tolerance must be positive.")
        if self.optimization_max_iterations < 1:
            raise ValueError("Maximum iterations must be positive.")
        expected = {"DEC", "DEC+J", "DIVALIKE", "DIVALIKE+J", "BAYAREALIKE", "BAYAREALIKE+J"}
        if set(self.parameter_tables) != expected:
            raise ValueError("The six engine parameter templates are required.")
        for model, table in self.parameter_tables.items():
            if not str(table).startswith("biogeo-parameter-table-v1\n"):
                raise ValueError("Invalid parameter table for %s." % model)
        if self.visual_strata:
            from infrastructure.biogeo_rs.visual_strata import validate_visual_strata
            if self.modifier_paths.get("dispersal_strata"):
                raise ValueError("Choose visual time strata or an external strata file, not both.")
            validate_visual_strata(self.visual_strata)
        if self.visual_modifiers:
            from infrastructure.biogeo_rs.visual_strata import validate_visual_modifiers
            validate_visual_modifiers(self.visual_modifiers)
            for name in self.visual_modifiers["values"]:
                if self.modifier_paths.get(name):
                    raise ValueError("Choose visual or external %s, not both." % name)
        visual_values = self.visual_modifiers.get("values", {})
        static_fields = set(visual_values) | {
            name for name, path in self.modifier_paths.items() if path
        }
        period_to_static = {
            "matrix": "dispersal_multipliers",
            "distance_matrix": "distance_matrix",
            "environment_distance_matrix": "environment_distance_matrix",
            "area_sizes": "area_sizes",
        }
        for period in self.visual_strata.get("periods", []):
            for period_field, static_field in period_to_static.items():
                if period.get(period_field) is not None and static_field in static_fields:
                    raise ValueError(
                        "%s cannot be provided both statically and by time period." % static_field)
        has_extirpation = ("extirpation_multipliers" in visual_values or
                            bool(self.modifier_paths.get("extirpation_multipliers")))
        has_sizes = ("area_sizes" in visual_values or bool(self.modifier_paths.get("area_sizes")) or
                     any(period.get("area_sizes") is not None
                         for period in self.visual_strata.get("periods", [])))
        if has_extirpation and has_sizes:
            raise ValueError("Effective extirpation multipliers and raw area sizes are mutually exclusive.")

    def to_preset_dict(self):
        return {
            "backend": "biogeo-rs", "selected_model": self.selected_model,
            "parallel_trees": self.parallel_trees,
            "max_range_size": self.max_range_size,
            "include_null_range": self.include_null_range, "root_prior": self.root_prior,
            "root_age": self.root_age, "range_constraints": self.range_constraints,
            "min_branch_length": self.min_branch_length,
            "missing_branch_length_fill": self.missing_branch_length_fill,
            "comparison_criterion": self.comparison_criterion,
            "optimization_initial_step": self.optimization_initial_step,
            "optimization_tolerance": self.optimization_tolerance,
            "optimization_max_iterations": self.optimization_max_iterations,
            "parameter_tables": dict(self.parameter_tables),
            "modifier_paths": dict(self.modifier_paths),
            "visual_strata": self.visual_strata,
            "visual_modifiers": self.visual_modifiers,
        }

    @classmethod
    def from_preset_dict(cls, payload):
        values = dict(payload or {})
        values.pop("backend", None)
        values.pop("input_profile", None)
        values.pop("tree_set_profile", None)
        return cls(**values)
