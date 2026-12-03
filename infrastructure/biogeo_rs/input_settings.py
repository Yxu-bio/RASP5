"""Stage explicit tree scaling and range constraints without changing source data."""
import csv
import json
import math
import shutil
from itertools import combinations
from pathlib import Path

from infrastructure.tree.tree_reader import TreeReader

RANGE_FORMAT = "rasp5-biogeo-rs-range-constraints-v1"
SCALED_TREE_FORMAT = "rasp5-biogeo-rs-tree-preparation-v2"
SCHEDULE_COLUMNS = ("oldest_age", "matrix", "distance_matrix", "environment_distance_matrix",
                    "area_sizes", "areas_allowed", "areas_adjacency", "allowed_ranges")
MAX_EXPLICIT_STATES = 100000


def write_engine_tree(tree, *, preserve_missing=False):
    """Serialize ETE's parsed topology with Rust-compatible single-quoted labels."""
    if preserve_missing and getattr(tree, "_rasp_missing_branch_length", None) is False:
        raise ValueError("biogeo-rs does not support a root branch length; remove the root edge explicitly.")
    parts = []
    for postorder, node in tree.iter_prepostorder():
        if not postorder:
            if node.up is not None and node is not node.up.children[0]:
                parts.append(",")
            if not node.is_leaf():
                parts.append("(")
                continue
        else:
            parts.append(")")
        name = str(node.name)
        if name:
            parts.append("'" + name.replace("'", "''") + "'")
        if not node.is_root() and not (preserve_missing and getattr(node, "_rasp_missing_branch_length", False)):
            parts.append(":" + format(node.dist, ".17g"))
    return "".join(parts) + ";"


def parse_engine_tree(text, preserve_missing=False, preserve_annotations=False):
    """Adapt standard escaped labels to ETE; ETE still parses the tree structure."""
    from infrastructure.tree.backend.ete3_vendor.ete3 import Tree
    from infrastructure.tree.backend.ete3_vendor.ete3.parser.newick import read_newick

    class ExplicitLengthTree(Tree):
        def __init__(self):
            super().__init__()
            self.dist = float("nan")

    prefix = "rasp_quoted_name_"
    while prefix in text:
        prefix += "_"
    labels, parts, index = {}, [], 0
    while index < len(text):
        char = text[index]
        if char == "[":
            start = index
            depth = 1
            index += 1
            while index < len(text) and depth:
                depth += (text[index] == "[") - (text[index] == "]")
                index += 1
            if depth:
                raise ValueError("Unterminated Newick comment.")
            if preserve_annotations and text.startswith("[&&NHX:", start):
                parts.append(text[start:index])
        elif char in ("'", '"'):
            quote, value = char, []
            index += 1
            while index < len(text):
                char = text[index]
                index += 1
                if char != quote:
                    value.append(char)
                elif index < len(text) and text[index] == quote:
                    value.append(quote)
                    index += 1
                else:
                    break
            else:
                raise ValueError("Unterminated quoted Newick label.")
            token = prefix + str(len(labels))
            labels[token] = "".join(value)
            parts.append(token)
        else:
            parts.append(char)
            index += 1
    tree = ExplicitLengthTree() if preserve_missing else Tree()
    read_newick("".join(parts), root_node=tree, format=1)
    for node in tree.traverse():
        if node.name in labels:
            node.name = labels[node.name]
    return tree


def validate_range_constraints(payload, maximum, expected_areas=None):
    if payload.get("format") != RANGE_FORMAT or payload.get("mode") not in ("allow", "exclude"):
        raise ValueError("Unknown biogeo-rs range constraints format or mode.")
    areas = payload.get("areas", [])
    if not areas or len(set(areas)) != len(areas):
        raise ValueError("Range constraints require unique area names.")
    if expected_areas is not None and areas != list(expected_areas):
        raise ValueError("Range constraint areas do not match the current matrix; edit the constraints.")
    seen = set()
    for members in payload.get("ranges", []):
        if (not isinstance(members, list) or not members or len(set(members)) != len(members)
                or not set(members) <= set(areas)):
            raise ValueError("Each range must contain known, distinct areas. Use Include null range for empty ranges.")
        if len(members) > maximum:
            raise ValueError("Range %s exceeds Maximum range size." % "+".join(members))
        key = frozenset(members)
        if key in seen:
            raise ValueError("Duplicate range: %s." % "+".join(members))
        seen.add(key)
    if not seen:
        raise ValueError("Add at least one range, or select Unrestricted.")
    return seen


def read_effective_tree(source, config):
    # Preserve omitted lengths without mutating ETE's global defaults.
    tree = parse_engine_tree(TreeReader().read_tree(str(source)), preserve_missing=True)
    filled = 0
    for node in tree.traverse():
        if node.is_root():
            if math.isnan(node.dist):
                node.dist = 0.0
            else:
                raise ValueError("biogeo-rs does not support a root branch length; remove the root edge explicitly.")
            continue
        if math.isnan(node.dist):
            if not config.missing_branch_length_fill:
                raise ValueError("Root scaling/range constraints require branch lengths. "
                                 "Set Fill missing branch lengths explicitly.")
            node.dist = float(config.missing_branch_length_fill)
            filled += 1
        if not math.isfinite(node.dist) or node.dist < 0:
            raise ValueError("Branch lengths must be finite and non-negative.")
    depths = {}
    for node in tree.traverse("preorder"):
        depths[node] = 0.0 if node.is_root() else depths[node.up] + node.dist
    height = max(depths[n] for n in tree.iter_leaves())
    if not math.isfinite(height) or height <= 0:
        raise ValueError("Root scaling/range constraints require a positive, finite tree height.")
    return tree, height, filled


def stage_tree(source, inputs, config):
    source = Path(source).resolve()
    if not source.is_file():
        raise FileNotFoundError("Project tree is missing: %s" % source)
    target = inputs / ("tree" + source.suffix.lower())
    shutil.copy2(str(source), str(target))
    if not config.root_age:
        return target, config.min_branch_length
    tree, height, filled = read_effective_tree(target, config)
    factor = float(config.root_age) / height
    if not math.isfinite(factor) or factor <= 0:
        raise ValueError("Root age produces an invalid scaling factor.")
    threshold = config.min_branch_length * factor
    if not math.isfinite(threshold) or (config.min_branch_length > 0 and threshold == 0):
        raise ValueError("Root scaling overflowed or underflowed the short-branch threshold.")
    for node in tree.traverse():
        if not node.is_root():
            previous = node.dist
            node.dist *= factor
            if not math.isfinite(node.dist) or (previous > 0 and node.dist == 0):
                raise ValueError("Root scaling overflowed or underflowed a branch length.")
            if (previous < config.min_branch_length) != (node.dist < threshold):
                raise ValueError("Root scaling would change short-branch classification at floating-point precision.")
    # Keep the untouched input beside a high-precision Newick used by the engine.
    original = inputs / ("original-tree" + source.suffix.lower())
    target.rename(original)
    target = inputs / "tree-scaled.nwk"
    target.write_text(write_engine_tree(tree) + "\n", encoding="utf-8")
    (inputs / "tree-preparation.json").write_text(json.dumps({
        "format": SCALED_TREE_FORMAT,
        "original_tree": original.name, "engine_tree": target.name,
        "requested_root_age": float(config.root_age), "original_effective_height": height,
        "scale_factor": factor, "filled_branches": filled,
        "order": "fill_missing_then_scale_lengths_and_threshold",
        "input_min_branch_length": config.min_branch_length,
        "engine_min_branch_length": threshold,
        "time_strata_units": "target_root_age_units; boundaries_not_rescaled",
    }, indent=2) + "\n", encoding="utf-8")
    return target, threshold


def _allowed_states(config, areas, rows):
    selected = validate_range_constraints(config.range_constraints, config.max_range_size, areas)
    if config.range_constraints["mode"] == "allow":
        allowed = selected
    else:
        # Bound enumeration before allocating an exponential state list.
        count, term = 0, 1
        for size in range(1, config.max_range_size + 1):
            term = term * (len(areas) - size + 1) // size
            count += term
        if count > MAX_EXPLICIT_STATES:
            raise ValueError("Exclude-list expansion exceeds 100,000 ranges. "
                             "Reduce Maximum range size or use an explicit allow list.")
        allowed = {frozenset(combo) for size in range(1, config.max_range_size + 1)
                   for combo in combinations(areas, size)} - selected
    if not allowed:
        raise ValueError("Range constraints exclude every non-empty range.")
    if config.include_null_range:
        allowed = allowed | {frozenset()}
    for taxon, bits in rows:
        state = frozenset(area for area, bit in zip(areas, bits) if str(bit) == "1")
        if state not in allowed:
            raise ValueError("Range constraints exclude observed range %s for taxon %s."
                             % ("+".join(a for a in areas if a in state) or "_", taxon))
    return allowed


def _read_allowed(path, areas):
    text = Path(path).read_text(encoding="utf-8-sig")
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines or lines[0].split() != ["#", "format", "biogeo-allowed-ranges-v1"]:
        raise ValueError("Unknown allowed-ranges format: %s" % path)
    records = [line.split() for line in lines if not line.lstrip().startswith("#")]
    if not records or records[0] != ["range"] + list(areas):
        raise ValueError("Allowed-range areas do not match the matrix: %s" % path)
    states = set()
    for row in records[1:]:
        if len(row) != len(areas) + 1 or any(bit not in ("0", "1") for bit in row[1:]):
            raise ValueError("Invalid allowed-range row in %s" % path)
        state = frozenset(a for a, bit in zip(areas, row[1:]) if bit == "1")
        if row[0] != ("+".join(a for a in areas if a in state) or "_") or state in states:
            raise ValueError("Invalid or duplicate allowed-range label in %s" % path)
        states.add(state)
    if not states:
        raise ValueError("Empty allowed-ranges file: %s" % path)
    return states


def apply_range_constraints(config, areas, rows, tree_path, inputs, schedule=None):
    if not config.range_constraints:
        return schedule
    allowed = _allowed_states(config, areas, rows)
    if schedule is None:
        directory = inputs / "range-constraints"
        directory.mkdir()
        schedule = directory / "strata.tsv"
        _tree, height, _filled = read_effective_tree(tree_path, config)
        records = [dict(zip(SCHEDULE_COLUMNS, [repr(height)] + ["-"] * 7))]
    else:
        directory = schedule.parent
        with schedule.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader((line for line in stream if line.strip()
                                    and not line.lstrip().startswith("#")), delimiter="\t")
            records = list(reader)
            if tuple(reader.fieldnames or ()) not in (SCHEDULE_COLUMNS[:5], SCHEDULE_COLUMNS[:7],
                                                      SCHEDULE_COLUMNS):
                raise ValueError("Unknown time-strata columns; range constraints were not applied.")
        if not records:
            raise ValueError("The time-strata schedule is empty.")
    for index, record in enumerate(records):
        effective = allowed
        previous = record.get("allowed_ranges", "-")
        if previous and previous.lower() not in ("-", "none"):
            effective = effective & _read_allowed(directory / previous, areas)
        if not effective:
            raise ValueError("Range constraints leave no allowed states in period %d." % (index + 1))
        # Exclusive creation prevents overwriting an externally supplied dependency.
        target = directory / ("rasp-range-constraints-%04d.tsv" % index)
        with target.open("x", encoding="utf-8", newline="") as stream:
            stream.write("# format\tbiogeo-allowed-ranges-v1\n")
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["range"] + list(areas))
            for state in sorted(effective, key=lambda s: (len(s), tuple(a in s for a in areas))):
                writer.writerow(["+".join(a for a in areas if a in state) or "_"] +
                                [int(a in state) for a in areas])
        record["allowed_ranges"] = target.name
    with schedule.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=SCHEDULE_COLUMNS, restval="-",
                                delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    (inputs / "range-constraints.json").write_text(
        json.dumps(config.range_constraints, indent=2) + "\n", encoding="utf-8")
    return schedule
