"""Event accounting, joint history summaries and dated-interval support."""
import math
import random
import sys
from collections import defaultdict

from domain.models.regional_assembly_config import KINDS
from infrastructure.task_cancellation import check_cancelled


METRICS = ("in_situ", "immigration", "local_loss", "initial_residents", "sample_termination",
           "emigration", "unresolved", "residents_start", "residents_end",
           "cumulative_in_situ", "cumulative_immigration", "cumulative_local_loss",
           "cumulative_emigration", "in_situ_fraction", "in_situ_per_lineage_ma",
           "emigration_per_source_lineage_ma")


def quantiles(values):
    values = sorted(v for v in values if v is not None)
    def at(p):
        pos = (len(values)-1) * p
        lo = int(pos)
        hi = min(len(values)-1, lo+1)
        return values[lo] + (values[hi]-values[lo]) * (pos-lo)
    return dict(low=at(.05), median=at(.5), high=at(.95), available=len(values)) if values else dict(
        low=None, median=None, high=None, available=0)


def grid_position(age, width):
    value = age / width
    nearest = round(value)
    # Decimal grid boundaries can differ by a few binary rounding units.
    # Snap only round-off, not events meaningfully near a boundary.
    if abs(value-nearest) <= 8*sys.float_info.epsilon*max(1., abs(value)):
        return float(nearest)
    return value


def grid(width, oldest):
    n = max(1, int(math.ceil(grid_position(oldest, width))))
    if n > 5000:
        raise ValueError("More than 5000 time bins. Increase the bin width.")
    return [(i * width, (i+1) * width) for i in reversed(range(n))]


def regional_event(event, focal):
    """Count resident lineage changes separately from conditional route mass."""
    before = bool(focal.intersection(event["before"]))
    after = sum(bool(focal.intersection(state)) for state in event["after"])
    kind = event["kind"]
    out = dict.fromkeys(METRICS[:7], 0.0)
    if kind == "root":
        out["initial_residents"] = after
    elif kind == "termination":
        out["sample_termination"] = int(before)
    elif kind == "node":
        out["in_situ"] = max(0, after-1) if before else 0
        out["immigration"] = after if not before else 0
        out["local_loss"] = int(before and after == 0)
    elif kind == "branch":
        out["immigration"] = int(not before and after > 0)
        out["local_loss"] = int(before and after == 0)
    else:
        raise ValueError("Unknown normalized history event: " + str(kind))
    routes = event.get("routes")
    if routes is not None:
        out["emigration"] = math.fsum(weight for source, target, weight in routes
                                      if source in focal and target not in focal)
    elif event.get("dispersal_sources") and event.get("dispersal_targets"):
        source, target = set(event["dispersal_sources"]), set(event["dispersal_targets"])
        # Certainty about a composite region does not require certainty about
        # the particular member area. Never invent equal source weights.
        if event.get("allocation_undetermined"):
            if source.intersection(focal) and not target <= focal:
                out["unresolved"] = 1
        elif source <= focal and not target.intersection(focal):
            out["emigration"] = 1
        elif source.intersection(focal) and not target <= focal:
            out["unresolved"] = 1
    return out


def history_counts(events, regions, bins):
    result = {}
    width = bins[-1][1] - bins[-1][0]
    for region, members in regions.items():
        check_cancelled()
        focal = set(members)
        rows = [dict.fromkeys(METRICS[:7], 0.0) for _ in bins]
        initial = 0.0
        prior = dict.fromkeys(("in_situ", "immigration", "local_loss", "emigration"), 0.)
        for number, event in enumerate(events):
            if number % 256 == 0:
                check_cancelled()
            age = event["age"]
            if not math.isfinite(age) or age < -1e-10:
                raise ValueError("History age is not a finite non-negative Ma value.")
            counts = regional_event(event, focal)
            position = grid_position(max(0, age), width)
            if position > len(bins):
                initial += counts["initial_residents"] + counts["in_situ"] + counts["immigration"] - counts["local_loss"] - counts["sample_termination"]
                for key in prior:
                    prior[key] += counts[key]
                continue
            index = len(bins)-1-max(0, int(math.ceil(position))-1)
            for k, value in counts.items():
                rows[index][k] += value
        residents = initial
        rows[0]["prior_cumulative"] = prior
        for row in rows:
            row["residents_start"] = residents
            residents += row["initial_residents"] + row["in_situ"] + row["immigration"] - row["local_loss"] - row["sample_termination"]
            if residents < -1e-9:
                raise ValueError("Regional resident accounting became negative: " + region)
            row["residents_end"] = residents
        result[region] = rows
    return result


def summarize_joint(pools, regions, width, oldest, replicates, seed, progress=None):
    if not pools or replicates > min(len(p["histories"]) for p in pools):
        raise ValueError("Joint histories exceed the smallest input pool; sampling is without replacement.")
    if len({p["clade"] for p in pools}) != len(pools):
        raise ValueError("Do not count several analyses of the same clade as separate clades.")
    bins = grid(width, oldest)
    if len(bins) * len(regions) * replicates * (len(pools)+1) > 2000000:
        raise ValueError("Too many regional history cells. Reduce bins, regions or joint histories.")
    rng = random.Random(seed)
    chosen = []
    for pool in pools:
        ids = sorted(pool["histories"])
        chosen.append(rng.sample(ids, replicates))
    return _summarize_selected(pools, chosen, regions, bins, replicates, progress)


def summarize_ensemble(pools, regions, width, oldest, replicates, seed, progress=None):
    """Balance tree-pool weights, then select distinct histories inside each pool."""
    if not pools or len({p["object_id"] for p in pools}) != len(pools):
        raise ValueError("Each weighted input pool must have one distinct saved object ID.")
    by_clade = {}
    for pool in pools:
        by_clade.setdefault(pool["clade"], []).append(pool)
    bins = grid(width, oldest)
    if len(bins)*len(regions)*replicates*(len(by_clade)+1) > 2000000:
        raise ValueError("Too many regional history cells. Reduce bins, regions or joint histories.")
    rng = random.Random(seed)
    combined, selections, allocations = [], [], []
    for clade, members in by_clade.items():
        check_cancelled()
        if len({p["group"] for p in members}) != 1:
            raise ValueError("History pools of one clade disagree on its group.")
        maximum = max(p["weight"] for p in members)
        scaled = [p["weight"]/maximum for p in members]
        total = math.fsum(scaled)
        weights = [w/total for w in scaled]
        if any(not math.isfinite(w) or w <= 0 for w in weights):
            raise ValueError("Pool weights differ too greatly to normalize without loss of precision.")
        for pool, weight in zip(members, weights):
            required = int(math.ceil(grid_position(replicates*weight, 1.)))
            if not pool["histories"] or required > len(pool["histories"]):
                raise ValueError("%s / %s needs up to %s distinct histories at its requested weight, but has %s. Reduce joint histories or explicitly change the weights." % (
                    clade, pool.get("name", pool["object_id"]), required, len(pool["histories"])))
        # A randomized systematic allocation gives each pool floor(R*w) or
        # ceil(R*w) slots. Uniformly shuffle slots before cross-clade pairing.
        quotas = [0]*len(members)
        offset, index, cumulative = rng.random(), 0, weights[0]
        for draw in range(replicates):
            position = (draw+offset)/replicates
            while index < len(members)-1 and position >= cumulative:
                index += 1
                cumulative = math.fsum(weights[:index+1])
            quotas[index] += 1
        histories, labels, selected = {}, {}, []
        for pool, weight, quota in zip(members, weights, quotas):
            ids = rng.sample(sorted(pool["histories"]), quota)
            for sample in ids:
                key = (pool["object_id"], sample)
                histories[key] = pool["histories"][sample]
                labels[key] = dict(pool_object_id=pool["object_id"], sample=sample)
                selected.append(key)
            allocations.append(dict(clade=clade, pool_object_id=pool["object_id"], requested_weight=pool["weight"],
                pool_name=pool.get("name", pool["object_id"]),
                normalized_weight=weight, available_histories=len(pool["histories"]), selected_histories=quota,
                realized_weight=quota/float(replicates)))
        rng.shuffle(selected)
        selections.append(selected)
        combined.append(dict(clade=clade, group=members[0]["group"], histories=histories, pairing_labels=labels))
    result = _summarize_selected(combined, selections, regions, bins, replicates, progress)
    result["pool_allocations"] = allocations
    return result


def _summarize_selected(pools, chosen, regions, bins, replicates, progress):
    summaries, pairs = [], []
    grouping = ["All clades"] + sorted({p["group"] for p in pools if p["group"] and p["group"] != "All clades"})
    cells = defaultdict(list)
    details = []
    for replicate in range(replicates):
        check_cancelled()
        for i, pool in enumerate(pools):
            label = pool.get("pairing_labels", {}).get(chosen[i][replicate], dict(sample=chosen[i][replicate]))
            pairs.append(dict(replicate=replicate+1, clade=pool["clade"], **label))
        selected_counts = [history_counts(p["histories"][chosen[i][replicate]], regions, bins)
                           for i, p in enumerate(pools)]
        for group in grouping:
            counts = [selected_counts[i]
                      for i, p in enumerate(pools) if group == "All clades" or p["group"] == group]
            for region in regions:
                cumulative = {k: math.fsum(c[region][0]["prior_cumulative"][k] for c in counts)
                              for k in ("in_situ", "immigration", "local_loss", "emigration")}
                for j, (young, old) in enumerate(bins):
                    row = {k: math.fsum(c[region][j][k] for c in counts) for k in METRICS[:9]}
                    for k in cumulative:
                        cumulative[k] += row[k]
                        row["cumulative_"+k] = cumulative[k]
                    total = cumulative["in_situ"] + cumulative["immigration"]
                    row["in_situ_fraction"] = cumulative["in_situ"] / total if total else None
                    exposure = row["residents_start"] * (old-young)
                    row["in_situ_per_lineage_ma"] = row["in_situ"] / exposure if exposure else None
                    row["emigration_per_source_lineage_ma"] = row["emigration"] / exposure if exposure and not row["unresolved"] else None
                    details.append(dict(replicate=replicate+1, group=group, region=region, younger_ma=young, older_ma=old, **row))
                    for metric, value in row.items():
                        cells[(group, region, young, old, metric)].append(value)
        if progress:
            progress(replicate+1, replicates)
    for key, values in sorted(cells.items()):
        group, region, young, old, metric = key
        summaries.append(dict(group=group, region=region, younger_ma=young, older_ma=old, metric=metric, **quantiles(values)))
    return dict(summary=summaries, joint_rows=details, pairings=pairs)


def dated_curves(events, width, oldest, smoothing_bins, support_extent=None):
    """Range support is not a probability density or an expected event count."""
    bins = grid(width, oldest)
    groups = ["All clades"] + sorted({e["group"] for e in events if e["group"] and e["group"] != "All clades"})
    regions = sorted({e["region"] for e in events})
    half = smoothing_bins // 2
    summaries = []
    extent = max(e["upper_ma"] for e in events)
    if support_extent is not None:
        extent = max(extent, support_extent)
    raw_count = max(1, int(math.floor(grid_position(extent, width)))+1)
    if raw_count > 10000 or len(bins)*len(groups)*len(regions) > 100000:
        raise ValueError("Too many dated-event bins. Increase the bin width.")
    grouped = defaultdict(list)
    for event in events:
        check_cancelled()
        grouped[("All clades", event["region"], event["event_kind"])].append(event)
        if event["group"] and event["group"] != "All clades":
            grouped[(event["group"], event["region"], event["event_kind"])].append(event)
    for group in groups:
        for region in regions:
            check_cancelled()
            for kind in KINDS:
                selected = grouped[(group, region, kind)]
                cumulative, central = 0, defaultdict(int)
                difference = [0] * (raw_count+1)
                for event in selected:
                    check_cancelled()
                    lo, hi = event["lower_ma"], event["upper_ma"]
                    first, last = int(math.floor(grid_position(lo, width))), int(math.floor(grid_position(hi, width)))
                    # An interval ending exactly at a bin start still intersects
                    # that bin; a point event belongs only to that one bin.
                    difference[first] += 1
                    difference[last+1] -= 1
                    if event["age_ma"] is not None:
                        index = int(math.floor(grid_position(event["age_ma"], width)))
                        central[index] += 1
                        if index >= len(bins):
                            cumulative += 1
                support_prefix, active = [0], 0
                for i in range(raw_count):
                    if i % 256 == 0:
                        check_cancelled()
                    active += difference[i]
                    support_prefix.append(support_prefix[-1]+active)
                for number, (young, old) in enumerate(bins):
                    if number % 128 == 0:
                        check_cancelled()
                    index = len(bins)-1-number
                    count = central[index]
                    cumulative += count
                    smooth = ((support_prefix[index+half+1]-support_prefix[index-half])/float(smoothing_bins)
                              if index >= half and index+half < raw_count else None)
                    for metric, value in ((kind, count), ("cumulative_"+kind, cumulative), ("interval_support_"+kind, smooth)):
                        summaries.append(dict(group=group, region=region, younger_ma=young, older_ma=old, metric=metric,
                                              low=None, median=value, high=None, available=int(value is not None)))
    return dict(summary=summaries, joint_rows=[], pairings=[])
