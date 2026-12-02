"""Check what 'Fixed (JC)' actually fits, using a paired Psychotria native run."""
import argparse
import csv
import json
import re
from pathlib import Path
from statistics import mean

import run_bbm_legacy_case_checks as bbm


def read_chain(path, burn_gen, expected):
    with path.open(newline="") as handle:
        header = next(line for line in handle if line.startswith("Gen\t"))
        rows = list(csv.DictReader(handle, fieldnames=header.rstrip().split("\t"), delimiter="\t"))
    if [int(row["Gen"]) for row in rows] != expected:
        raise ValueError("Incomplete generations: " + str(path))
    return [row for row in rows if int(row["Gen"]) > burn_gen]


def fit(folder, text, config, records):
    folder.mkdir()
    path = folder / "audit.nex"
    path.write_text(bbm.inject_seed(text), encoding="utf-8")
    native = bbm.run_nexus(bbm.CURRENT_ENGINE, path)
    if native["warnings"]:
        raise ValueError(native["warnings"])
    expected = list(range(0, config.chain_length + 1, config.sample_frequency))
    chains = [read_chain(Path(native["outputs"][run]), config.discard_samples * config.sample_frequency,
                         expected) for run in ("run1", "run2")]
    rows = chains[0] + chains[1]
    log = Path(native["stdout_path"]).read_text()
    declarations = sorted(set(re.findall(r"State frequencies (?:have a [^\n]+|are fixed[^\n]*)", log)))
    if not declarations:
        raise ValueError("MrBayes did not identify the effective state-frequency model")
    pi = [float(row["pi(1)"]) for row in rows] if "pi(1)" in rows[0] else []
    states = {}
    for record in records:
        def marginal(state, area):
            name = "p(%d){%d@c%d}" % (state, area, record["node_index"])
            return mean(float(row[name]) for row in rows)
        marginals = [(marginal(0, a), marginal(1, a)) for a in range(1, len(config.area_names) + 1)]
        states[record["display_node_id"]] = bbm.raw_range_probabilities(marginals, config, config.area_names)
    return {"engine_declarations": declarations, "logged_pi1_range": [min(pi), max(pi)] if pi else None,
            "retained_per_run": [len(c) for c in chains], "node_states_percent": states}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="New output directory")
    out = cli.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    tree, matrix = bbm.load_inputs()
    builder = bbm.BBMDatasetBuilder()
    areas, rows = builder._dec_builder._collect_area_names_and_rows(matrix)
    records = builder.build_node_records(tree, builder._collect_taxon_ids(matrix, [t for t, _ in rows]))
    cfg = bbm.BBMConfig.default_for_areas(areas, node_ids=[r["display_node_id"] for r in records])
    files = builder.build(tree=tree, matrix=matrix, config=cfg, output_dir=out, run_name="input")
    baseline = files.nexus_path.read_text()
    anchor = "report ancstates=yes;"
    if baseline.count(anchor) != 1:
        raise ValueError("Cannot place control immediately before sampling")
    control = baseline.replace(anchor, "prset statefreqpr=fixed(equal);\n" + anchor)
    a = fit(out / "as_configured", baseline, cfg, records)
    b = fit(out / "explicit_equal", control, cfg, records)
    if not any("fixed to be equal" in msg for msg in b["engine_declarations"]):
        raise ValueError("The native positive control did not fix state frequencies")
    x, y = a["node_states_percent"], b["node_states_percent"]
    delta, node, state = max((abs(x[i][k] - y[i][k]), i, k) for i in x for k in x[i])
    fixed = any("fixed to be equal" in msg for msg in a["engine_declarations"])
    report = {"ui_fixed_verified": fixed, "seeds": [bbm.SEED, bbm.SWAP_SEED],
              "executable_sha256": bbm.sha256(bbm.CURRENT_ENGINE), "as_configured": a,
              "explicit_equal": b, "largest_change": {"percentage_points": delta, "node": node,
              "range": state, "as_configured": x[node][state], "explicit_equal": y[node][state]}}
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(a["engine_declarations"], b["engine_declarations"], report["largest_change"])
    return 0 if fixed else 2


if __name__ == "__main__":
    raise SystemExit(main())
