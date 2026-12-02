from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class DTTResult:
    config: object = None
    rows: List[Dict] = field(default_factory=list)
    per_tree: List[Dict] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    method: Dict = field(default_factory=dict)
    input_tree_count: int = 1
    run_directory: str = ""

    FORMAT = "rasp5_dtt_result_v1"

    @property
    def has_groups(self):
        return bool(self.config.partition and self.config.groups)

    @property
    def figure_modes(self):
        return ("total", "partition", "fractions", "groups") if self.has_groups else ("total",)

    @property
    def summary_columns(self):
        columns = [("Age", "time"), ("Total mean", "total_mean"),
                   ("Total lower", "total_lower"), ("Total upper", "total_upper")]
        if self.has_groups:
            columns += [("Within mean", "within_mean"), ("Between mean", "between_mean"),
                        ("Within fraction", "within_fraction"), ("Between fraction", "between_fraction")]
        return columns + [("Contributing trees", "tree_count"), ("Replicates", "replicate_count")]

    def payload(self):
        return {"format": self.FORMAT, "status": "completed", "config": self.config.to_preset_dict(),
                "rows": self.rows, "per_tree": self.per_tree, "warnings": self.warnings,
                "method": self.method, "input_tree_count": self.input_tree_count}
