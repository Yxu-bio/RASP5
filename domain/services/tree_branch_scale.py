"""Branch-length semantics are declared from the data source, not inferred from shape."""
import math


BRANCH_UNITS = {"unknown": "Not specified", "non_time": "Non-temporal lengths",
                "Ma": "Time-calibrated: Ma", "years": "Time-calibrated: years"}
TIME_UNITS = ("Ma", "years")
TREE_MODES = ("cladogram", "phylogram", "chronogram")


def branch_length_span(tree):
    depths = {}
    span = 0.0
    for node in tree.traverse("preorder"):
        if node is tree:
            depths[node] = 0.0
            continue
        if (getattr(node, "_rasp_missing_branch_length", False)
                or not math.isfinite(node.dist) or node.dist < 0):
            return 0.0
        depths[node] = depths[node.up] + node.dist
        if node.is_leaf():
            span = max(span, depths[node])
    return span if math.isfinite(span) else 0.0


def require_time_tree(unit, tree=None, *, confirmed=False):
    if unit not in TIME_UNITS and not (unit == "unknown" and confirmed):
        raise ValueError("This analysis requires time-calibrated branch durations. "
                         "Set Branch units on the input tree; a display layout does not date it.")
    if tree is not None and not branch_length_span(tree):
        raise ValueError("A dated tree needs explicit, finite, nonnegative durations and a positive time span.")


def aligned_cladogram_lengths(tree):
    # A real edge counts once, even if split into several gradient strokes.
    heights = {}
    for node in tree.traverse("postorder"):
        heights[node] = max((heights[c] + (not getattr(c, "_rasp_dummy", False))
                             for c in node.children), default=0)
    lengths = {tree: 0.0}
    for parent in tree.traverse("preorder"):
        if getattr(parent, "_rasp_dummy", False):
            continue
        for end in parent.children:
            chain = [end]
            while getattr(end, "_rasp_dummy", False):
                end = end.children[0]
                chain.append(end)
            step = (heights[parent] - heights[end]) / len(chain)
            lengths.update((node, step) for node in chain)
    return heights[tree], lengths


def input_tree_units(project, item, *, effective=False):
    """Follow actual run inputs, never the currently selected project tree."""
    units, visited, pending = set(), set(), [(item, False)]
    while pending:
        obj, rescaled = pending.pop()
        if obj is None or (obj.object_id, rescaled) in visited:
            continue
        visited.add((obj.object_id, rescaled))
        if obj.object_type in ("tree", "tree_set"):
            source_id = obj.metadata.get("source_tree_object_id")
            if source_id and "branch_unit" not in obj.metadata:
                pending.append((project.object_by_id(source_id), rescaled))
            else:
                unit = obj.metadata.get("branch_unit", "unknown")
                # A numeric target root age has no unit tag. Only the user can
                # confirm the conversion of these fitted history times to Ma.
                units.add("unknown" if rescaled and unit in TIME_UNITS else unit)
        elif obj.generated_by_run_id:
            run = project.run_by_id(obj.generated_by_run_id)
            if run:
                changed = effective and bool(run.requested_config.get("root_age"))
                pending.extend((project.object_by_id(i), rescaled or changed) for i in run.input_object_ids)
    return units or {"unknown"}


def check_regional_units(units, ma_per_unit):
    for unit in units:
        require_time_tree(unit, confirmed=True)
        expected = {"years": 1.e-6, "Ma": 1.0}.get(unit)
        if expected is not None and not math.isclose(ma_per_unit, expected):
            raise ValueError("The Ma conversion must be %g for branch durations in %s." % (expected, unit))


def has_time_periods(config):
    return (len(getattr(config, "period_times", [])) > 2 or
            bool(getattr(config, "visual_strata", {})) or
            bool(getattr(config, "modifier_paths", {}).get("dispersal_strata")))


def validate_time_series(config, reference, entries, extract):
    if has_time_periods(config):
        require_time_tree(getattr(reference, "_rasp_branch_unit", "unknown"), reference, confirmed=True)
        for index, entry in enumerate(entries, 1):
            tree = extract(entry)
            try:
                require_time_tree(getattr(tree, "_rasp_branch_unit", "unknown"), tree, confirmed=True)
            except ValueError as exc:
                raise ValueError("Tree %d: %s" % (index, exc)) from exc
