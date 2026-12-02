"""Descriptive State x Event statistics on validated complete histories."""
import math
from collections import Counter

from infrastructure.task_cancellation import check_cancelled


def state_at(intervals, age):
    # Intervals run old to young. A shared boundary uses the pre-change state.
    for row in intervals:
        if row["older"] >= age >= row["younger"]:
            return row["state"]
    raise ValueError("An event has no covering trait interval.")


def overlaps(left, right):
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = left[i], right[j]
        duration = min(a["older"], b["older"]) - max(a["younger"], b["younger"])
        if duration > 0:
            yield a, b, duration
        if a["younger"] >= b["younger"]:
            i += 1
        else:
            j += 1


def ratio(n0, n1, e0, e1):
    if e0 is None or e1 is None:
        return None, "unavailable_opportunity"
    if min(e0, e1) <= 0:
        return None, "no_exposure"
    if n0 == n1 == 0:
        return None, "no_events"
    if n0 == 0:
        return None, "positive_infinity"
    return (n1 / e1) / (n0 / e0), "finite"


def compare_histories(trait, geography, state_one, opportunity):
    if set(trait) != set(geography["intervals"]):
        raise ValueError("The two histories do not cover the same branches.")
    counts, durations, exposure = [0, 0], [0.0, 0.0], [0.0, 0.0]
    for edge, intervals in trait.items():
        check_cancelled()
        covered = 0.0
        for row in intervals:
            durations[int(row["state"] == state_one)] += row["older"] - row["younger"]
        for a, b, duration in overlaps(intervals, geography["intervals"][edge]):
            covered += duration
            if opportunity is not None:
                exposure[int(a["state"] == state_one)] += duration * opportunity[b["period"]][b["state"]]
        total = sum(row["older"] - row["younger"] for row in intervals)
        if not math.isclose(covered, total, rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError("Trait and geographic intervals leave an uncovered branch segment.")
    ignored = Counter()
    for event in geography["events"]:
        check_cancelled()
        if event["kind"] != "range_expansion":
            ignored[event["kind"]] += 1
            continue
        counts[int(state_at(trait[event["edge"]], event["age"]) == state_one)] += 1
    if opportunity is None:
        exposure = [None, None]
        score, score_status = None, "unavailable_opportunity"
    else:
        if any(e == 0 and n > 0 for n, e in zip(counts, exposure)):
            raise ValueError("Expansion events have zero corresponding opportunity; check the model/history binding.")
        score = counts[1] - sum(counts) * exposure[1] / sum(exposure) if sum(exposure) else 0.0
        score_status = "estimable" if min(exposure) > 0 else "no_contrast"
    result = {}
    for name, values in (("N", counts), ("T", durations), ("E", exposure)):
        result.update({name + str(i): value for i, value in enumerate(values)})
    for name, values in (("raw", durations), ("adjusted", exposure)):
        value, status = ratio(counts[0], counts[1], *values)
        result["RR_" + name], result["RR_" + name + "_status"] = value, status
        result["log_RR_" + name] = math.log(value) if value is not None and value > 0 else None
    result.update(U=score, U_status=score_status, excluded_branch_events=dict(ignored))
    return result


def quantile(values, probability):
    values = sorted(values)
    if not values:
        return None
    position = (len(values) - 1) * probability
    low = int(position)
    return values[low] + (values[min(low + 1, len(values) - 1)] - values[low]) * (position - low)


def summarize(rows):
    if not rows:
        raise ValueError("No history pairs were analyzed.")
    summary = {"pairs": len(rows)}
    for key in ("N0", "N1", "T0", "T1", "E0", "E1", "U"):
        values = [row[key] for row in rows if row[key] is not None]
        summary[key] = dict(mean=math.fsum(values) / len(values) if values else None,
                            median=quantile(values, .5), q025=quantile(values, .025),
                            q975=quantile(values, .975), available=len(values))
    summary["S"] = summary["U"]["mean"]
    summary["U_status_counts"] = dict(Counter(row["U_status"] for row in rows))
    for key in ("RR_raw", "RR_adjusted"):
        statuses = Counter(row[key + "_status"] for row in rows)
        finite = [row[key] for row in rows if row[key + "_status"] == "finite"]
        comparable = len(finite) + statuses["positive_infinity"]
        summary[key] = dict(finite_median=quantile(finite, .5), finite_q025=quantile(finite, .025),
            finite_q975=quantile(finite, .975), status_counts=dict(statuses), comparable=comparable,
            fraction_above_one=(sum(value > 1 for value in finite) + statuses["positive_infinity"]) / comparable
            if comparable else None)
    return summary
