"""Prespecified simple baseline controls, not an empirical inference engine."""
import csv
import io
import math

from infrastructure.phytools.trait_history_reader import validate_fixed_Q


def constant_Q(cfg):
    if len(cfg["periods"]) != 1:
        raise ValueError("Known-parameter reconstruction requires one constant period.")
    p = cfg["periods"][0]
    return validate_fixed_Q([[-p["q01"], p["q01"]], [p["q10"], -p["q10"]]])


def validate_baseline(cfg, mode, tail):
    if mode not in ("known", "refit") or tail not in ("upper", "lower"):
        raise ValueError("Predeclare known/refit parameters and upper/lower tail.")
    constant_Q(cfg)
    if cfg["model"] != "DEC" or cfg["j"] != 0 or cfg["include_null_range"] is not False:
        raise ValueError("Simple baseline is DEC, j=0, excluding null ranges.")
    if cfg["root_trait"] != [.5, .5]:
        raise ValueError("Simple baseline uses equal trait root probabilities.")
    states = {s for s in range(1, 2**len(cfg["areas"])) if bin(s).count("1") <= cfg["max_range_size"]}
    root = {r["bits"]: r["probability"] for r in cfg["root_range"]}
    if set(root) != states or any(not math.isclose(p, 1/len(states), rel_tol=0, abs_tol=1e-12) for p in root.values()):
        raise ValueError("Simple baseline requires equal probabilities on all legal root ranges.")
    multiplier = cfg["trait_multipliers"][1]
    if multiplier not in (1., 3., .3) or (multiplier > 1 and tail != "upper") or (multiplier < 1 and tail != "lower"):
        raise ValueError("Predeclared alternatives are m=3 upper and m=0.3 lower; m=1 allows either tail.")
    matrix = cfg["periods"][0]["dispersal"]
    if any(v != (0. if i == j else 1.) for i, row in enumerate(matrix) for j, v in enumerate(row)):
        raise ValueError("Simple baseline has constant unit off-diagonal dispersal weights.")


def fixed_geographic_table(table, cfg):
    """Keep the engine template and linked expressions; fix its free d/e rates."""
    stream = io.StringIO(table)
    if stream.readline().strip() != "biogeo-parameter-table-v1":
        raise ValueError("Unknown engine parameter table.")
    reader = csv.DictReader(stream, delimiter="\t")
    rows, fields = list(reader), reader.fieldnames
    if {r["name"] for r in rows if r["mode"] == "free"} != {"d", "e"}:
        raise ValueError("Expected only DEC d/e to be free; do not guess new template semantics.")
    for row in rows:
        if row["name"] in ("d", "e"):
            row.update(mode="fixed", value=repr(cfg[row["name"]]))
    out = io.StringIO()
    out.write("biogeo-parameter-table-v1\n")
    writer = csv.DictWriter(out, fieldnames=fields, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def contract(cfg, mode, tail):
    validate_baseline(cfg, mode, tail)
    return dict(format="rasp5-weave-simple-baseline-v1", parameter_mode=mode, tail=tail,
        statistic="S = arithmetic mean of U across K history pairs; not RR",
        null="trait independent of geographic process conditional on tree, constant settings and both tip trait states",
        root_joint_distribution="independent product of equal trait and equal legal-range priors",
        Q=constant_Q(cfg), geographic_rates={k: cfg[k] for k in ("d", "e", "j")},
        include_null_range=False, max_range_size=cfg["max_range_size"],
        multiplier=cfg["trait_multipliers"][1],
        target="conditional false-positive frequency" if cfg["trait_multipliers"][1] == 1 else "conditional power of separate reconstruction",
        known_parameters="known marginal Q and baseline d/e; multiplier is NOT supplied to independent BSM",
        observations="tree and tip observations only; no true ancestral states, paths or event times",
        scope="smoke runs establish execution only, not calibration or power; reconstructed RR is not an estimator certified for m")
