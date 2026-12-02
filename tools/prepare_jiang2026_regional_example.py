"""Extract the supplied Jiang et al. SI tables; retain uncertain regional routes."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplement", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--omit-inconsistent-central-ages", action="store_true")
    args = parser.parse_args()
    from pypdf import PdfReader
    text = "\n".join(page.extract_text() for page in PdfReader(str(args.supplement)).pages)
    pattern = r"^\s*(\d+)\s+(Invertebrates|Amphibians|Reptiles|Birds|Mammals)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+(\S+)\s*$"
    tables = {}
    for number, count in ((16, 367), (17, 191)):
        section = text.split("Table S%d." % number)[1].split("Table S%d." % (number+1))[0]
        rows = re.findall(pattern, section, re.M)
        if [int(r[0]) for r in rows] != list(range(1, count+1)):
            raise ValueError("Table S%d does not have the expected contiguous source rows." % number)
        tables[str(number)] = [dict(id=int(r[0]), group=r[1], age=float(r[2]), lower=float(r[3]), upper=float(r[4]), region_or_route=r[5]) for r in rows]
    reference = []
    for line in text.split("Table S18.")[1].split("Table S19.")[0].splitlines():
        fields = line.split()
        if len(fields) == 13 and fields[0].isdigit():
            reference.append(list(map(float, fields)))
    if len(reference) != 64:
        raise ValueError("Incomplete S18 reference table.")
    records, issues = [], []
    for table, rows in tables.items():
        for row in rows:
            if not row["lower"] <= row["age"] <= row["upper"]:
                issues.append(dict(table=table, source_row=dict(row), action="central age omitted; interval retained"))
                if not args.omit_inconsistent_central_ages:
                    raise ValueError("S%s row %s: central age outside its interval. Review the source; use --omit-inconsistent-central-ages to retain only its interval." % (table, row["id"]))
    def add(table, row, region, kind):
        records.append(dict(event_id="S%s-%03d" % (table, row["id"]), clade="", group=row["group"],
            event_kind=kind, region=region, age_ma=row["age"] if row["lower"] <= row["age"] <= row["upper"] else "", lower_ma=row["lower"], upper_ma=row["upper"]))
    for row in tables["16"]:
        if row["region_or_route"] not in ("QTP", "HDM", "HIM", "TP"):
            raise ValueError("Unknown S16 region.")
        add(16, row, "QTP", "in_situ")
        if row["region_or_route"] != "QTP":
            add(16, row, row["region_or_route"], "in_situ")
    # QTP in a route denotes the collective plateau, not a fourth atomic area.
    areas = {name: {name} for name in ("HDM", "HIM", "TP", "CNA", "EA", "SEA", "RW", "SC", "SA")}
    areas["QTP"] = {"HDM", "HIM", "TP"}
    focals = {key: areas[key] for key in ("QTP", "HDM", "HIM", "TP")}
    def decode(value):
        tokens = re.findall("HDM|HIM|QTP|CNA|SEA|EA|TP|RW|SC|SA", value)
        if not tokens or "".join(tokens) != value:
            raise ValueError("Unknown route area encoding: " + value)
        return set().union(*(areas[t] for t in tokens))
    for row in tables["17"]:
        source, target = map(decode, row["region_or_route"].split("\u2192"))
        for name, focal in focals.items():
            if source <= focal and not target.intersection(focal):
                add(17, row, name, "emigration")
            elif not source.intersection(focal) and target <= focal:
                add(17, row, name, "immigration")
            elif ((source.intersection(focal) and not target <= focal) or
                  (not source <= focal and target.intersection(focal))):
                add(17, row, name, "unresolved")
    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "jiang-regional-events.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("event_id", "clade", "group", "event_kind", "region", "age_ma", "lower_ma", "upper_ma"))
        writer.writeheader()
        writer.writerows(records)
    provenance = dict(doi="10.1073/pnas.2602323123", source_pdf=str(args.supplement.resolve()),
        sha256=hashlib.sha256(args.supplement.read_bytes()).hexdigest(), tables=tables, issues=issues, reference_s18=reference,
        interpretation="QTP is the composite of HDM/HIM/TP. S16 QTP-only events are not assigned to a subregion. Set-valued routes are not split into fabricated source-target pairs. Missing original clade IDs remain blank.")
    (args.output / "source-tables.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Extracted S16=%s, S17=%s, regional records=%s" % (len(tables["16"]), len(tables["17"]), len(records)))
    print("Inconsistent source rows: " + str(issues))


if __name__ == "__main__":
    main()
