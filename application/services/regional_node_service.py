"""Jiang 2026 internal-node randomization, not a stochastic-history null model."""
from collections import defaultdict
import random

from application.services.regional_assembly_service import EVENT_COLUMNS
from application.services.regional_assembly_statistics import dated_curves
from application.services.regional_study_service import read_csv, number, stage_inputs, save_study, validate_related_assembly
from infrastructure.task_cancellation import check_cancelled


NODE_COLUMNS = ("clade", "node_id", "age_ma", "lower_ma", "upper_ma")
MAPPED_EVENT_COLUMNS = EVENT_COLUMNS + ("node_id",)


def inputs(nodes_path, events_path):
    nodes, lookup = [], {}
    for line, node in read_csv(nodes_path, NODE_COLUMNS, include_lines=True):
        key = (node["clade"], node["node_id"])
        if not all(key) or key in lookup:
            raise ValueError("Candidate nodes at line %s require unique (clade, node_id) identifiers." % line)
        for field in NODE_COLUMNS[2:]:
            node[field] = number(node[field], "%s at candidate-node line %s" % (field, line))
        if not node["lower_ma"] <= node["age_ma"] <= node["upper_ma"]:
            raise ValueError("Candidate node age lies outside its interval at line %s." % line)
        lookup[key] = node
        nodes.append(node)
    events = []
    identifiers, roles, used_nodes, groups = {}, set(), {}, {}
    for line, row in read_csv(events_path, MAPPED_EVENT_COLUMNS, include_lines=True):
        key = (row["clade"], row["node_id"])
        if key not in lookup or not row["event_id"] or not row["region"] or row["event_kind"] not in ("in_situ", "immigration", "emigration"):
            raise ValueError("Event %s at line %s must map to a candidate internal node and a known regional role." % (row["event_id"], line))
        group = row["group"]
        if row["clade"] in groups and groups[row["clade"]] != group:
            raise ValueError("A clade must have one taxonomic group.")
        groups[row["clade"]] = group
        for field in NODE_COLUMNS[2:]:
            row[field] = number(row[field], "%s at event line %s" % (field, line))
            if row[field] != lookup[key][field]:
                raise ValueError("Observed event ages must match their original candidate node: " + row["event_id"])
        category = "in_situ" if row["event_kind"] == "in_situ" else "dispersal"
        definition = (row["clade"], row["node_id"], category)
        if row["event_id"] in identifiers and identifiers[row["event_id"]] != definition:
            raise ValueError("One original event ID must identify one node and event category.")
        identifiers[row["event_id"]] = definition
        node_key = (row["clade"], category, row["node_id"])
        if node_key in used_nodes and used_nodes[node_key] != row["event_id"]:
            raise ValueError("Duplicate observed node under different event IDs.")
        used_nodes[node_key] = row["event_id"]
        role = (row["event_id"], row["region"], row["event_kind"])
        if role in roles:
            raise ValueError("Duplicate regional event role.")
        roles.add(role)
        events.append(row)
    return nodes, events


def validate_controls(replicates, seed, bin_width, max_age, smoothing):
    if type(replicates) is not int or not 2 <= replicates <= 10000 or type(seed) is not int or not 0 <= seed <= 2147483646:
        raise ValueError("Use 2-10000 randomizations and a non-negative 32-bit seed.")
    bin_width = number(bin_width, "Time bin", True)
    max_age = number(max_age, "Maximum age")
    if type(smoothing) is not int or not 1 <= smoothing <= 101 or smoothing % 2 == 0:
        raise ValueError("Smoothing needs an odd number of bins from 1 to 101.")
    return bin_width, max_age


def calculate(nodes, events, replicates, seed, bin_width, max_age, smoothing, progress=None):
    from application.services.regional_assembly_statistics import quantiles
    bin_width, max_age = validate_controls(replicates, seed, bin_width, max_age, smoothing)
    # Include all possible pseudo-event ages, not only the observed event span.
    oldest = max_age or max(n["upper_ma"] for n in nodes) + bin_width
    extent = max(n["upper_ma"] for n in nodes)
    observed = dated_curves(events, bin_width, oldest, smoothing, support_extent=extent)["summary"]
    observed = [r for r in observed if r["metric"].startswith("interval_support_") and not r["metric"].endswith("unresolved")]
    if len(observed)*replicates > 20000000:
        raise ValueError("More than 20 million randomization cells; use wider time bins or fewer repetitions.")
    pools, blocks = defaultdict(list), defaultdict(dict)
    for node in nodes:
        pools[node["clade"]].append(node)
    for row in events:
        category = "in_situ" if row["event_kind"] == "in_situ" else "dispersal"
        blocks[(row["clade"], category)].setdefault(row["event_id"], []).append(row)
    if sum(len(v) for v in blocks.values()) * replicates > 2000000:
        raise ValueError("More than two million node assignments; reduce the randomization count.")
    rng, values, assignments = random.Random(seed), defaultdict(list), []
    key = lambda r: (r["group"], r["region"], r["metric"], r["younger_ma"], r["older_ma"])
    for replicate in range(1, replicates+1):
        check_cancelled()
        pseudo = []
        for (clade, category), by_event in sorted(blocks.items()):
            chosen = rng.sample(sorted(pools[clade], key=lambda n: n["node_id"]), len(by_event))
            for event_id, node in zip(sorted(by_event), chosen):
                assignments.append(dict(replicate=replicate, clade=clade, category=category,
                                        event_id=event_id, node_id=node["node_id"]))
                for row in by_event[event_id]:
                    pseudo.append(dict(row, **{f: node[f] for f in NODE_COLUMNS[2:]}))
        for row in dated_curves(pseudo, bin_width, oldest, smoothing, support_extent=extent)["summary"]:
            if row["median"] is not None:
                values[key(row)].append(row["median"])
        if progress:
            progress(replicate, replicates, "Randomizing internal nodes: %s/%s" % (replicate, replicates))
    rows, charts = [], []
    for row in observed:
        samples = sorted(values[key(row)])
        q = quantiles(samples)
        rows.append(dict(row, observed=row["median"], null_median=q["median"],
                         null_low=q["low"], null_high=q["high"]))
    for group, region, metric in sorted({(r["group"], r["region"], r["metric"]) for r in rows}):
        selected = [r for r in rows if (r["group"], r["region"], r["metric"]) == (group, region, metric)]
        charts.append(dict(title="%s | %s | %s" % (group, region, metric.replace("interval_support_", "")),
                           kind="time", ylabel="Interval overlap", note="Observed versus randomized nodes; pointwise 5%-95% envelope, not a global significance test",
                           series=[dict(name="Observed", rows=[dict(r, low=None, high=None) for r in selected]),
                                   dict(name="Randomized nodes", rows=[dict(r, median=r["null_median"], low=r["null_low"], high=r["null_high"]) for r in selected])]))
    return rows, assignments, charts


def analyze(config, directory, progress=None):
    required = {"nodes_file", "events_file", "replicates", "seed", "bin_width", "max_age", "smoothing_bins"}
    if set(config) - {'related_assembly'} != required:
        raise ValueError("Unknown or incomplete node randomization settings.")
    validate_related_assembly(config)
    root, records = stage_inputs(directory, config, {"nodes.csv": config["nodes_file"], "mapped-events.csv": config["events_file"]})
    nodes, events = inputs(root/"nodes.csv", root/"mapped-events.csv")
    rows, assignments, charts = calculate(nodes, events, config["replicates"], config["seed"], config["bin_width"], config["max_age"], config["smoothing_bins"], progress)
    tables = [dict(name="node-curves", title="Observed and randomized interval curves", columns=list(rows[0]), rows=rows),
              dict(name="node-assignments", title="Randomized node assignments", columns=list(assignments[0]), rows=assignments)]
    return save_study(root, "node_randomization", config, records, tables, charts,
        "Jiang et al. 2026, Methods p.11. Internal nodes sampled uniformly without replacement within each clade and event category. "
        "Original event counts and regional roles are retained; immigration/emigration of one event share one pseudo-node. "
        "Node age intervals are carried intact. Candidate CSV must contain ALL eligible internal nodes, not only event nodes. "
        "5%-95% envelopes are pointwise descriptive comparisons, not corrected significance thresholds. "
        "This analysis requires node-mapped events; branch events from BSM are not silently converted to node events.")
