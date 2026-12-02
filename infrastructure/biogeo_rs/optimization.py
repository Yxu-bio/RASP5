"""Read the engine's optional, fingerprinted per-start optimization diagnostics."""
import math
from pathlib import Path

from infrastructure.biogeo_rs.cli import (
    BiogeoProtocolError, read_sectioned_tsv, stable_fingerprint, validate_schema_fields,
)


def read_optimization_starts(artifact, schemas, metadata):
    path = Path(artifact) / "optimization-starts.tsv"
    format_id = metadata.get("optimization_diagnostics_format")
    fingerprint = metadata.get("optimization_diagnostics_fingerprint")
    if format_id is None and fingerprint is None and not path.exists():
        return []
    if format_id != "biogeo-optimization-starts-v1" or not fingerprint or not path.is_file():
        raise BiogeoProtocolError("Incomplete or unsupported optimization diagnostics.")
    if stable_fingerprint(path.read_bytes()) != fingerprint:
        raise BiogeoProtocolError("Optimization diagnostics fingerprint mismatch.")
    header, sections = read_sectioned_tsv(path, format_id, ("starts",))
    validate_schema_fields(schemas, format_id, "preamble", "key", header)
    columns, rows = sections["starts"]
    validate_schema_fields(schemas, format_id, "starts", "column", columns)

    def boolean(value):
        if value not in ("true", "false"):
            raise BiogeoProtocolError("Invalid optimization diagnostic boolean.")
        return value == "true"

    def integer(value):
        if not value.isdigit():
            raise BiogeoProtocolError("Invalid optimization diagnostic count.")
        return int(value)

    def number(value):
        try:
            result = float(value)
        except (ValueError, TypeError) as exc:
            raise BiogeoProtocolError("Invalid optimization diagnostic number.") from exc
        if not math.isfinite(result):
            raise BiogeoProtocolError("Non-finite optimization diagnostic number.")
        return result

    groups = {}
    for row in rows:
        stage = row["stage"]
        start = integer(row["start"])
        reason = row["stop_reason"]
        if stage not in ("target", "nested_j_zero") or start < 1 or reason not in (
                "converged", "iteration_limit", "numerical_failure"):
            raise BiogeoProtocolError("Invalid optimization stage or stop reason.")
        summary = {"stage": stage, "start": start, "selected": boolean(row["selected"]),
                   "stop_reason": reason, "lnL": None if row["lnL"] == "NA" else number(row["lnL"])}
        for field in ("iterations", "evaluations", "failed_evaluations"):
            summary[field] = integer(row[field])
        if summary["selected"] and (stage != "target" or summary["lnL"] is None):
            raise BiogeoProtocolError("An auxiliary or non-finite optimization start was selected.")
        key = (stage, start)
        group = groups.setdefault(key, dict(summary, parameters=[]))
        if any(group[field] != value for field, value in summary.items()):
            raise BiogeoProtocolError("Repeated optimization start diagnostics disagree.")
        parameter = row["parameter"]
        if not parameter or any(p["name"] == parameter for p in group["parameters"]):
            raise BiogeoProtocolError("Missing or duplicate optimization parameter.")
        group["parameters"].append({"name": parameter, "initial": number(row["initial"]),
                                    "final": number(row["final"]),
                                    "at_boundary": boolean(row["at_boundary"])})

    starts = list(groups.values())
    selected = [start for start in starts if start["selected"]]
    target = [start for start in starts if start["stage"] == "target"]
    if len(selected) != 1:
        raise BiogeoProtocolError("Optimization diagnostics must select exactly one target start.")
    best = selected[0]
    if (metadata.get("optimization_converged") != str(best["stop_reason"] == "converged").lower()
            or not math.isclose(best["lnL"], number(metadata.get("lnL")), rel_tol=1e-10, abs_tol=1e-10)):
        raise BiogeoProtocolError("Selected optimization start disagrees with the fitted result.")
    counts = {"optimization_starts": len(target),
              "optimization_converged_starts": sum(s["stop_reason"] == "converged" for s in target)}
    for field, expected in counts.items():
        if integer(metadata.get(field, "")) != expected:
            raise BiogeoProtocolError("Optimization start count disagrees with the fitted result.")
    return starts
