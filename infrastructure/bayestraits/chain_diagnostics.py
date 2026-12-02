"""Compare retained native MultiState draws, never pooled node summaries."""
import csv
import math
from array import array

from infrastructure.bayestraits.bayestraits_output_parser import valid_state_probabilities, validate_iterations
from infrastructure.mcmc_diagnostics import approximate_ess, split_rhat


def read_chain(path, seed, nodes, states, config):
    groups = [["Node%s P(%s)" % (n, s) for s in states] for n in nodes]
    rates = ["q%s%s" % (a, b) for a in states for b in states if a != b]
    with path.open(encoding="utf-8-sig", newline="") as stream:
        seen_seed = None
        for line in stream:
            if line.startswith("Seed:"):
                seen_seed = int(line.split(":", 1)[1])
            if line.startswith("Iteration\t"):
                header = line.rstrip().split("\t")
                break
        else:
            raise ValueError("No retained MCMC table in " + str(path))
        if seen_seed is None or (seed is not None and seen_seed != seed):
            raise ValueError("BayesTraits did not use the requested independent seed in " + str(path))
        columns = ["Lh"] + rates + [name for name in header if name.startswith("q") and name not in rates]
        columns.extend(name for group in groups for name in group)
        if len(set(header)) != len(header):
            raise ValueError("Ambiguous MCMC column names in " + str(path))
        traces = {name: array("d") for name in columns}
        by_name = {name: i for i, name in enumerate(header)}
        indices = [(by_name[name], traces[name]) for name in columns if name in by_name]
        steps = array("q")
        for row in csv.reader(stream, delimiter="\t"):
            if not row or not row[0].strip():
                continue
            if row[0].startswith("Sec:"):
                break
            if not row[0].strip().isdigit():
                raise ValueError("Invalid MCMC iteration in " + str(path))
            step = int(row[0])
            if steps and step <= steps[-1]:
                raise ValueError("Non-increasing MCMC iterations in " + str(path))
            steps.append(step)
            for i, trace in indices:
                try:
                    trace.append(float(row[i]))
                except (IndexError, ValueError):
                    trace.append(float("nan"))
    validate_iterations(steps, config, path)
    for group in groups:
        vectors = [traces[name] for name in group]
        if any(len(v) != len(steps) for v in vectors):
            for name in group:
                traces[name] = ()
            continue
        for i, values in enumerate(zip(*vectors)):
            if not valid_state_probabilities(values):
                for vector in vectors:
                    vector[i] = float("nan")
    return steps, traces


def compare_chains(samples):
    steps = samples[0][0]
    if any(times != steps for times, _ in samples):
        raise ValueError("Retained iterations differ across independent BayesTraits chains.")
    rows = []
    for name in dict.fromkeys(k for _, trace in samples for k in trace):
        chains = [trace.get(name, ()) for _, trace in samples]
        unavailable = sum(len(steps) - sum(map(math.isfinite, c)) for c in chains)
        row = dict(trace=name, split_rhat=None, min_ess=None, mean_span=None,
                   constant_chains=None, unavailable_draws=unavailable, status="Incomplete")
        if not unavailable:
            bounds = [(min(c), max(c)) for c in chains]
            if name.startswith("Node") and any(lo < 0 or hi > 1 for lo, hi in bounds):
                rows.append(row)
                continue
            means = [sum(c) / len(c) for c in chains]
            row["chain_means"] = means
            row["mean_span"] = max(means) - min(means)
            if len(steps) < 4:
                row["status"] = "Too few draws"
            else:
                rhat = split_rhat(chains)
                row["constant_chains"] = sum(lo == hi for lo, hi in bounds)
                ess = min((approximate_ess(c) for c, (lo, hi) in zip(chains, bounds) if lo != hi), default=None)
                flagged = rhat > 1.05 or (ess is not None and ess < 100)
                row.update(split_rhat=rhat if math.isfinite(rhat) and not all(lo == hi for lo, hi in bounds) else None,
                           min_ess=ess, status="Review" if flagged else "Constant trace" if row["constant_chains"] else "No flag")
        rows.append(row)
    return rows
