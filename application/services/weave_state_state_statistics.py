"""Joint lineage-time occupancy, not node-probability overlap or a null test."""
import math
from collections import Counter

from application.services.weave_statistics import overlaps, quantile
from infrastructure.task_cancellation import check_cancelled


MAX_PAIR_CELLS = 2000000


def normalized_path(path):
    # Subtracting decimal branch lengths can place a terminal endpoint just
    # below zero. Match the history adapters' absolute time tolerance only.
    return [dict(row, **{k: 0.0 if -1e-12 <= row[k] < 0 else row[k]
                         for k in ("older", "younger")}) for row in path]


def occupancy_statistics(times):
    if (not times or not times[0] or any(len(r) != len(times[0]) for r in times)
            or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for r in times for v in r)):
        raise ValueError("Invalid joint occupancy durations.")
    total = math.fsum(v for r in times for v in r)
    if total <= 0:
        raise ValueError("State x State requires positive total lineage time.")
    p = [[v / total for v in r] for r in times]
    px = [math.fsum(r) for r in p]
    py = [math.fsum(r[j] for r in p) for j in range(len(p[0]))]
    d = [[v - px[i] * py[j] for j, v in enumerate(r)] for i, r in enumerate(p)]
    return dict(total_time=total, joint_time=times, joint_proportion=p, trait_marginal=px, range_marginal=py,
                departure=d, D=math.fsum(abs(v) for r in d for v in r),
                status="estimable" if sum(v > 0 for v in px) > 1 and sum(v > 0 for v in py) > 1 else "no_contrast")


def _path_bounds(path, states):
    if not path:
        raise ValueError("A history branch has no state intervals.")
    for i, row in enumerate(path):
        if (row["state"] not in states or not all(math.isfinite(row[k]) for k in ("older", "younger"))
                or row["younger"] < 0 or row["older"] < row["younger"]):
            raise ValueError("Unknown state or invalid interval in state coexistence input.")
        if i and not math.isclose(path[i-1]["younger"], row["older"], rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError("State intervals overlap, are unordered or leave a gap.")
    return path[0]["older"], path[-1]["younger"]


def compare_states(trait, geography, trait_states, range_states):
    if set(trait) != set(geography) or not trait:
        raise ValueError("The two histories do not cover the same branches.")
    xs, ys = {s: i for i, s in enumerate(trait_states)}, {s: i for i, s in enumerate(range_states)}
    if len(xs) != len(trait_states) or len(ys) != len(range_states):
        raise ValueError("Duplicate state identifiers.")
    times = [[0.0 for _ in ys] for _ in xs]
    for edge, left in trait.items():
        check_cancelled()
        left, right = normalized_path(left), normalized_path(geography[edge])
        a, b = _path_bounds(left, xs), _path_bounds(right, ys)
        if not all(math.isclose(x, y, rel_tol=1e-10, abs_tol=1e-12) for x, y in zip(a, b)):
            raise ValueError("State histories have different branch time bounds.")
        covered = 0.0
        for x, y, duration in overlaps(left, right):
            check_cancelled()
            times[xs[x["state"]]][ys[y["state"]]] += duration
            covered += duration
        if not math.isclose(covered, a[0] - a[1], rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError("State histories leave an uncovered branch segment.")
    return occupancy_statistics(times)


def distribution(values):
    return dict(mean=math.fsum(values) / len(values), median=quantile(values, .5),
                q025=quantile(values, .025), q975=quantile(values, .975))


def summarize_states(rows):
    if not rows:
        raise ValueError("No state history pairs were analyzed.")
    cells = []
    for i, row in enumerate(rows[0]["joint_time"]):
        for j in range(len(row)):
            check_cancelled()
            cells.append(dict(trait_index=i, range_index=j,
                joint_time=distribution([r["joint_time"][i][j] for r in rows]),
                joint_proportion=distribution([r["joint_proportion"][i][j] for r in rows]),
                departure=distribution([r["departure"][i][j] for r in rows])))
    return dict(pairs=len(rows), D=distribution([r["D"] for r in rows]), cells=cells,
                total_time=distribution([r["total_time"] for r in rows]),
                status_counts=dict(Counter(r["status"] for r in rows)),
                trait_marginal=[distribution([r["trait_marginal"][i] for r in rows])
                                for i in range(len(rows[0]["trait_marginal"]))],
                range_marginal=[distribution([r["range_marginal"][j] for r in rows])
                                for j in range(len(rows[0]["range_marginal"]))])
