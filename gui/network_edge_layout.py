"""Deterministic routing of editable cubic edges with fixed node positions."""
import math

import numpy as np


def _samples(start, end, offset):
    delta = end - start
    length = float(np.linalg.norm(delta)) or 1.0
    normal = np.array([-delta[1], delta[0]]) / length
    c1 = start + delta * 0.34 + normal * offset
    c2 = start + delta * 0.68 + normal * offset
    t = np.linspace(0, 1, 21)[:, None]
    points = (1-t)**3 * start + 3*(1-t)**2*t*c1 + 3*(1-t)*t*t*c2 + t**3*end
    return points, c1, c2, normal


def _point_segment_distances(points, starts, ends):
    delta = ends - starts
    x = points[..., 0, None] - starts[..., 0]
    y = points[..., 1, None] - starts[..., 1]
    dx, dy = delta[..., 0], delta[..., 1]
    t = np.clip((x*dx + y*dy) / np.maximum(dx*dx + dy*dy, 1e-12), 0, 1)
    return np.hypot(x-t*dx, y-t*dy)


def _path_geometry(paths, radii):
    # Ignore the unavoidable convergence inside each endpoint bubble.
    valid = ((np.linalg.norm(paths - paths[..., :1, :], axis=-1) > radii[0] + 8) &
             (np.linalg.norm(paths - paths[..., -1:, :], axis=-1) > radii[1] + 8))
    delta = np.diff(paths, axis=-2)
    return {"valid": valid, "delta": delta, "length": np.linalg.norm(delta, axis=-1).sum(axis=-1)}


def _edge_cost(paths, geometry, other, gap):
    own_valid = geometry["valid"]
    old = other["points"]
    old_valid = other["geometry"]["valid"][:-1] & other["geometry"]["valid"][1:]
    distances = _point_segment_distances(paths, old[:-1], old[1:])
    distances[..., ~old_valid] = np.inf
    nearest = distances.min(axis=-1)
    crowding = np.maximum(0, 1 - nearest/gap)**2 * own_valid
    cost = crowding.sum(axis=-1) * geometry["length"] / (paths.shape[1]-1) * 3.0
    delta = geometry["delta"]
    bx, by = delta[..., 0, None], delta[..., 1, None]
    dx, dy = other["geometry"]["delta"].T
    cx = old[:-1, 0] - paths[:, :-1, 0, None]
    cy = old[:-1, 1] - paths[:, :-1, 1, None]
    turn = bx*dy - by*dx
    orient1 = bx*cy - by*cx
    orient3 = dy*cx - dx*cy
    crosses = ((orient1*(orient1+turn) < -1e-8) &
               (orient3*(orient3-turn) < -1e-8))
    crosses &= own_valid[:, :-1, None] & old_valid[None, None, :]
    return cost + crosses.sum(axis=(1, 2)) * 22.0


def route_edge_offsets(node_geometry, edge_rows, fixed_layouts=None):
    """Route reciprocal edges on opposite sides, avoiding bubbles and crowding.

    Return initial offsets only; never move nodes or overwrite saved curves.
    Two bounded relaxation passes improve the initial greedy assignment.
    """
    fixed_layouts = fixed_layouts or {}
    rows = {"%s->%s" % (r["source_area"], r["target_area"]): r for r in edge_rows
            if r.get("source_area") in node_geometry and r.get("target_area") in node_geometry
            and r["source_area"] != r["target_area"]}
    order = sorted(rows, key=lambda k: (-float(rows[k].get("mean_per_map", 0) or 0), k))
    maximum = max([float(r.get("mean_per_map", 0) or 0) for r in rows.values()] or [1]) or 1
    candidates, selected, offsets = {}, {}, {}
    for key in order:
        row = rows[key]
        source, target = row["source_area"], row["target_area"]
        start = np.array([node_geometry[source][axis] for axis in ("x", "y")], dtype=float)
        end = np.array([node_geometry[target][axis] for axis in ("x", "y")], dtype=float)
        length = float(np.linalg.norm(end-start))
        radii = (node_geometry[source]["radius"], node_geometry[target]["radius"])
        width = 0.8 + 7*math.sqrt(max(0, float(row.get("mean_per_map", 0) or 0)) / maximum)
        fixed = fixed_layouts.get(key)
        if fixed and "c1" in fixed and "c2" in fixed:
            t = np.linspace(0, 1, 21)[:, None]
            points = (1-t)**3*start + 3*(1-t)**2*t*np.array(fixed["c1"]) + 3*(1-t)*t*t*np.array(fixed["c2"]) + t**3*end
            selected[key] = {"points": points, "width": width, "geometry": _path_geometry(points, radii)}
            continue
        limit = min(260.0, max(70.0, length*0.55))
        reciprocal = "%s->%s" % (target, source) in rows
        minimum = min(40.0, max(18.0, length*0.10)) if reciprocal else 0.0
        values = sorted(set([minimum, limit] + [v for v in (12., 24., 40., 60., 85., 115., 150., 195., 230.) if minimum <= v <= limit]))
        if not reciprocal:
            values = sorted(set(values + [-v for v in values]))
        paths = np.array([_samples(start, end, value)[0] for value in values])
        base = 16 * (np.array(values) / max(length, 40.0))**2
        for code, node in node_geometry.items():
            if code in (source, target):
                continue
            center = np.array([node["x"], node["y"]])
            distance = _point_segment_distances(center, paths[:, :-1], paths[:, 1:]).min(axis=-1)
            clearance = float(node["radius"]) + width*0.5 + 9
            base += 10000 * np.maximum(0, 1 - distance/clearance)**2
        candidates[key] = (values, paths, base, width, _path_geometry(paths, radii))
    for iteration in range(3):
        changed = False
        for key in order:
            if key not in candidates:
                continue
            values, paths, base, width, geometry = candidates[key]
            score = base.copy()
            for other_key, other in selected.items():
                if other_key != key:
                    score += _edge_cost(paths, geometry, other, (width+other["width"])*0.5 + 7)
            best = int(np.argmin(score))
            changed |= offsets.get(key) != values[best]
            offsets[key] = values[best]
            selected[key] = {"points": paths[best], "width": width,
                             "geometry": {name: value[best] for name, value in geometry.items()}}
        if not changed:
            break
    return offsets
