"""Publish auditable paper inputs, not test fixtures or private local paths."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
import shutil


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--animal-source", type=Path, required=True)
    parser.add_argument("--plant-pdf", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    from pypdf import PdfReader
    reader = PdfReader(str(args.plant_pdf))
    page = reader.pages[1].extract_text()
    if "10.1073/pnas.1616063114" not in page or not all(re.search(r"\b" + value + r"\b", page) for value in ("508", "335", "192", "411", "0.603", "0.318")):
        raise ValueError("The supplied plant PDF does not contain the expected page-2 published benchmarks.")
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    animal, plant, templates = [root / s for s in ("Jiang2026", "Xing2017", "templates")]
    for folder in (animal, plant, templates):
        folder.mkdir()
    source = json.loads((args.animal_source / "source-tables.json").read_text(encoding="utf-8"))
    source["source_pdf"] = Path(source["source_pdf"]).name
    source["data_status"] = "Derived from supplied SI tables, not raw trees or histories."
    source["preparation"] = "prepare_jiang2026_regional_example.py --omit-inconsistent-central-ages; prepare_regional_paper_tutorial.py"
    assert len(source["tables"]["16"]) == 367 and len(source["tables"]["17"]) == 191
    assert len(source["reference_s18"]) == 64 and len(source["issues"]) == 2
    (animal / "source-tables.json").write_text(json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(str(args.animal_source / "jiang-regional-events.csv"), str(animal / "jiang-regional-events.csv"))
    for table in ("16", "17"):
        write_csv(animal / ("source-S" + table + ".csv"), list(source["tables"][table][0]), source["tables"][table])
    columns = ["age_ma"] + [r + "_" + k for r in ("QTP", "TP", "HDM", "HIM") for k in ("in_situ", "immigration", "emigration")]
    write_csv(animal / "reference-S18.csv", columns, [dict(zip(columns, r)) for r in source["reference_s18"]])
    issues = [dict(table="S" + r["table"], source_id=r["source_row"]["id"], age_ma=r["source_row"]["age"],
                   lower_ma=r["source_row"]["lower"], upper_ma=r["source_row"]["upper"], action=r["action"]) for r in source["issues"]]
    write_csv(animal / "source-issues.csv", list(issues[0]), issues)
    # These verified page-2 medians are transcribed references, not event inputs.
    benchmarks = [dict(region="Hengduan Mountains", in_situ_median=508, colonization_median=335, reported_in_situ_fraction=.603),
                  dict(region="Himalayas-QTP", in_situ_median=192, colonization_median=411, reported_in_situ_fraction=.318)]
    write_csv(plant / "published-benchmarks.csv", list(benchmarks[0]), benchmarks)
    provenance = dict(doi="10.1073/pnas.1616063114", source_pdf=args.plant_pdf.name,
        sha256=hashlib.sha256(args.plant_pdf.read_bytes()).hexdigest(), page=2,
        status="Published reference values only; NOT a RASP run or importable event table.",
        missing_inputs=["19 clade dated posterior tree sets", "Per-clade geographic distributions and region definitions", "Original reconstructed histories or node-event mappings"])
    (plant / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    fields = ("event_id", "clade", "group", "event_kind", "region", "age_ma", "lower_ma", "upper_ma")
    for name, cols in (("dated-events.csv", fields), ("node-mapped-events.csv", fields + ("node_id",)),
                       ("candidate-nodes.csv", ("clade", "node_id", "age_ma", "lower_ma", "upper_ma")),
                       ("geographic-predictors.csv", ("clade", "taxon", "region", "immigration", "emigration", "area", "isolation", "total_branch_length", "perimeter"))):
        write_csv(templates / name, cols, [])
    manifest = [dict(file=p.relative_to(root).as_posix(), bytes=p.stat().st_size,
                     sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(root.rglob("*")) if p.is_file()]
    (root / "paper-data-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(files=len(manifest), output=str(root))))


if __name__ == "__main__":
    main()
