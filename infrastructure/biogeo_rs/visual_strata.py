"""Versioned, project-persisted visual geography for the biogeo-rs CLI."""
import csv
import math
from pathlib import Path


FORMAT = "rasp5-biogeo-rs-visual-strata-v1"
STATIC_FORMAT = "rasp5-biogeo-rs-visual-modifiers-v1"
STATIC_FIELDS = (
    "dispersal_multipliers", "distance_matrix", "environment_distance_matrix",
    "extirpation_multipliers", "area_sizes",
)
SQUARE_FIELDS = (
    "matrix", "distance_matrix", "environment_distance_matrix",
    "areas_allowed", "areas_adjacency",
)
FIELDS = SQUARE_FIELDS + ("area_sizes",)
SCHEDULE_COLUMNS = ("oldest_age", "matrix", "distance_matrix",
                    "environment_distance_matrix", "area_sizes",
                    "areas_allowed", "areas_adjacency")


def _finite(value, label, positive=False):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("%s must be a number." % label)
    if not math.isfinite(number) or number < 0 or (positive and number == 0):
        raise ValueError("%s must be %sfinite." % (
            label, "positive and " if positive else "non-negative and "))
    return number


def validate_visual_strata(payload, area_names=None):
    data = dict(payload or {})
    if data.get("format") != FORMAT:
        raise ValueError("Unknown visual time-strata format.")
    areas = list(data.get("areas") or [])
    if not areas or any(not isinstance(area, str) or not area.strip() for area in areas):
        raise ValueError("Visual time strata require named areas.")
    if len(set(areas)) != len(areas):
        raise ValueError("Visual time strata contain duplicate areas.")
    if area_names is not None and areas != list(area_names):
        raise ValueError("Time-strata areas must match the selected range matrix in order.")
    periods = list(data.get("periods") or [])
    if not periods:
        raise ValueError("Add at least one time period.")
    previous = 0.0
    for period_index, period in enumerate(periods, 1):
        if not isinstance(period, dict) or set(period) - set(FIELDS) - {"oldest_age"}:
            raise ValueError("Unknown time-strata period field.")
        age = _finite(period.get("oldest_age"), "Period %d oldest age" % period_index,
                      positive=True)
        if age <= previous:
            raise ValueError("Period oldest ages must strictly increase from recent to old.")
        previous = age
        active = False
        for field in FIELDS:
            values = period.get(field)
            if values is None:
                continue
            active = True
            if field == "area_sizes":
                if not isinstance(values, list) or len(values) != len(areas):
                    raise ValueError("Period %d area sizes must match the areas." % period_index)
                for area, value in zip(areas, values):
                    _finite(value, "Period %d size for %s" % (period_index, area), positive=True)
                continue
            if (not isinstance(values, list) or len(values) != len(areas) or
                    any(not isinstance(row, list) or len(row) != len(areas) for row in values)):
                raise ValueError("Period %d %s must be a square area matrix." % (period_index, field))
            for row_index, row in enumerate(values):
                for column_index, value in enumerate(row):
                    number = _finite(value, "Period %d %s %s to %s" % (
                        period_index, field, areas[row_index], areas[column_index]))
                    if field in ("areas_allowed", "areas_adjacency") and number not in (0, 1):
                        raise ValueError("%s accepts only 0 or 1." % field)
        if not active:
            raise ValueError("Period %d has no geographic modifier." % period_index)
    return data


def write_visual_strata(payload, area_names, destination):
    data = validate_visual_strata(payload, area_names)
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    areas = data["areas"]
    schedule = root / "strata.tsv"
    with schedule.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(SCHEDULE_COLUMNS)
        for index, period in enumerate(data["periods"], 1):
            row = {name: "-" for name in SCHEDULE_COLUMNS}
            row["oldest_age"] = str(period["oldest_age"])
            for field in FIELDS:
                values = period.get(field)
                if values is None:
                    continue
                name = "period_%03d_%s.tsv" % (index, field)
                target = root / name
                with target.open("w", encoding="utf-8", newline="") as table_stream:
                    table = csv.writer(table_stream, delimiter="\t", lineterminator="\n")
                    if field == "area_sizes":
                        table.writerow(("area", "size"))
                        table.writerows(zip(areas, values))
                    else:
                        table.writerow(("from",) + tuple(areas))
                        for area, numbers in zip(areas, values):
                            table.writerow((area,) + tuple(numbers))
                row[field] = name
            writer.writerow([row[name] for name in SCHEDULE_COLUMNS])
    return schedule


def validate_visual_modifiers(payload, area_names=None):
    data = dict(payload or {})
    if data.get("format") != STATIC_FORMAT:
        raise ValueError("Unknown visual geographic modifier format.")
    areas = list(data.get("areas") or [])
    if not areas or any(not isinstance(area, str) or not area.strip() for area in areas):
        raise ValueError("Visual geographic modifiers require named areas.")
    if len(set(areas)) != len(areas):
        raise ValueError("Visual geographic modifiers contain duplicate areas.")
    if area_names is not None and areas != list(area_names):
        raise ValueError("Geographic modifier areas must match the selected range matrix in order.")
    values = data.get("values")
    if not isinstance(values, dict) or not values or set(values) - set(STATIC_FIELDS):
        raise ValueError("Select at least one supported geographic modifier.")
    for field, table in values.items():
        if field in ("area_sizes", "extirpation_multipliers"):
            if not isinstance(table, list) or len(table) != len(areas):
                raise ValueError("%s must provide one value per area." % field)
            for area, value in zip(areas, table):
                _finite(value, "%s for %s" % (field, area), positive=field == "area_sizes")
        else:
            if (not isinstance(table, list) or len(table) != len(areas) or
                    any(not isinstance(row, list) or len(row) != len(areas) for row in table)):
                raise ValueError("%s must be a square area matrix." % field)
            for row_index, row in enumerate(table):
                for column_index, value in enumerate(row):
                    _finite(value, "%s %s to %s" % (
                        field, areas[row_index], areas[column_index]))
    return data


def write_visual_modifiers(payload, area_names, destination):
    data = validate_visual_modifiers(payload, area_names)
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    paths = {}
    for field, values in data["values"].items():
        target = root / (field + ".tsv")
        with target.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            if field in ("area_sizes", "extirpation_multipliers"):
                writer.writerow(("area", "size" if field == "area_sizes" else "multiplier"))
                writer.writerows(zip(data["areas"], values))
            else:
                writer.writerow(("from",) + tuple(data["areas"]))
                for area, row in zip(data["areas"], values):
                    writer.writerow((area,) + tuple(row))
        paths[field] = target
    return paths
