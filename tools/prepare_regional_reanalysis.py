"""Prepare public inputs for an independent regional reanalysis, not a paper replay.

Run with modern Python, pypdf and Biopython. Raw downloads remain on the supplied
data drive; this tool never changes application engines or distribution packages.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode


CLADES = ["Anthocoris", "Coelotinae", "Cryptocercus", "Gnaptorina_Agnaptoria",
          "Lycodon", "Natricidae", "Pareidae", "Gloydius", "Diploderma",
          "Scincella", "Ochotona", "Spalacidae", "Niviventer", "Talpidae",
          "Arvicolinae"]
ACCESSION = re.compile(r"\b(?:[A-Z]{1,2}\d{5,8}|[A-Z]{2}_\d{6,9})(?:\.\d+)?\b")
FROG_COMMIT = "f54f8cb9573657136857a5e067f264c4278a1b50"
SALAMANDER_COMMIT = "c3118ca901a2ceea0dfbc8ac2fd62166ee7bfe90"
TREES = [
    ("frog-best", "nhm-herpetology/frog-phylogeny", FROG_COMMIT,
     "Supplementary_File_S3_time_tree.tre", 1, "best_tree"),
    ("frog-bootstrap", "nhm-herpetology/frog-phylogeny", FROG_COMMIT,
     "Supplementary_File_S4_time_trees_boot.tre", 100, "dated_bootstrap_not_posterior"),
    ("salamander-best", "aast242/salamander-timetree", SALAMANDER_COMMIT,
     "_final_trees/newick_files/dated_best_ML_tree.tre", 1, "best_tree"),
    ("salamander-bootstrap", "aast242/salamander-timetree", SALAMANDER_COMMIT,
     "_final_trees/newick_files/dated_200bootstraps.tre", 200, "dated_bootstrap_not_posterior"),
]


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, data):
    temporary = path.with_suffix(path.suffix + '.part')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def download(url, path):
    """Use Windows certificate validation, immutable receipts and atomic downloads."""
    if not url.startswith("https://"):
        raise ValueError("HTTPS source required")
    receipt = path.with_suffix(path.suffix + ".receipt.json")
    if path.exists() or receipt.exists():
        if not (path.exists() and receipt.exists()):
            raise ValueError("Incomplete existing download: " + str(path))
        old = json.loads(receipt.read_text(encoding="utf-8"))
        if old["url"] != url or old["sha256"] != digest(path):
            raise ValueError("Source or cached file changed: " + str(path))
        return old
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    env = dict(os.environ, RASP_DOWNLOAD_URL=url, RASP_DOWNLOAD_TARGET=str(tmp))
    # The native PowerShell transport uses the machine's trusted certificates
    # and proxy configuration. URL and path are data, never interpolated code.
    cmd = ["pwsh.exe", "-NoProfile", "-NonInteractive", "-Command",
           "$ErrorActionPreference='Stop'; Invoke-WebRequest -Uri $env:RASP_DOWNLOAD_URL "
           "-OutFile $env:RASP_DOWNLOAD_TARGET -TimeoutSec 120"]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(cmd, check=True, creationflags=flags, env=env)
    if tmp.stat().st_size == 0:
        raise ValueError("Empty download: " + url)
    tmp.replace(path)
    record = dict(url=url, sha256=digest(path), bytes=path.stat().st_size,
                  retrieved_utc=datetime.now(timezone.utc).isoformat())
    write_json(receipt, record)
    return record


def split_tables(pages):
    text = "\n".join(pages)
    starts = list(re.finditer(r"Table S(\d+)\.\s+Species and GenBank", text))
    found = {int(m[1]): m for m in starts}
    if len(starts) != 15 or set(found) != set(range(1, 16)):
        raise ValueError("Expected exactly the 15 sequence tables")
    end = re.search(r"Table S16\.", text)
    if end is None:
        raise ValueError("Missing S16 boundary")
    if [int(m[1]) for m in starts] != list(range(1, 16)) or end.start() < starts[-1].start():
        raise ValueError("Sequence tables are out of order")
    return {n: text[found[n].start():found[n + 1].start() if n < 15 else end.start()]
            for n in range(1, 16)}


def pilot_rows(text):
    pattern = r"^\s*([A-Z][a-z]+)\s+([a-z]+)\s+([A-Z]{2}\d{6})\s+([A-Z]{2}\d{6})\s*$"
    rows = []
    for genus, species, rrna, coi in re.findall(pattern, text, re.M):
        for gene, accession in [("16S", rrna), ("COI", coi)]:
            rows.append(dict(taxon=genus + "_" + species, gene=gene, accession=accession,
                             role="ingroup" if genus == "Anthocoris" else "outgroup"))
    taxa = {r["taxon"] for r in rows}
    if len(rows) != 26 or len(taxa) != 13 or len({r["accession"] for r in rows}) != 26:
        raise ValueError("S1 must contain 13 taxa and 26 unique accessions")
    return rows


def tree_audit(path, expected_count):
    from Bio import Phylo
    rows, reference = [], None
    for i, tree in enumerate(Phylo.parse(str(path), "newick"), 1):
        tips, depths, zero = [], [], 0
        stack = [(tree.root, 0.0)]
        while stack:
            node, age = stack.pop()
            if not node.clades:
                if not node.name:
                    raise ValueError("Unlabelled tree tip")
                tips.append(node.name)
                depths.append(age)
            for child in node.clades:
                length = child.branch_length
                if length is None or not math.isfinite(length) or length < 0:
                    raise ValueError("Missing, non-finite or negative branch length")
                zero += int(length == 0)
                if not math.isfinite(age + length):
                    raise ValueError("Non-finite cumulative branch length")
                stack.append((child, age + length))
        if len(tips) != len(set(tips)) or len(tips) < 2:
            raise ValueError("Duplicate tips or undersized tree")
        labels = sorted(tips)
        if reference is not None and labels != reference:
            raise ValueError("Tree set changes tip membership")
        reference = labels
        spread = max(depths) - min(depths)
        rows.append(dict(tree=i, tips=len(tips), max_root_tip=max(depths),
                         min_root_tip=min(depths), root_tip_spread=spread,
                         ultrametric_within_1e_5=spread <= 1e-5 * max(1.0, max(depths)),
                         zero_length_edges=zero))
    if len(rows) != expected_count:
        raise ValueError("Unexpected tree count: " + str(len(rows)))
    return rows, reference


def read_genbank(xml_path):
    from Bio import Entrez
    # Set before importing Parser: its metaclass otherwise creates a C-drive cache.
    Entrez.local_cache = str(xml_path.parent / 'entrez-cache')
    from Bio.Entrez.Parser import DataHandler
    DataHandler.directory = Entrez.local_cache
    with xml_path.open("rb") as stream:
        return Entrez.read(stream)


def sequence_audit(xml_path, requested):
    from Bio.Seq import Seq
    records = read_genbank(xml_path)
    by_id = {r["GBSeq_primary-accession"]: r for r in records}
    if len(by_id) != len(records) or set(by_id) != {r["accession"] for r in requested}:
        raise ValueError("GenBank response does not match requested accession set")
    audit, fasta = [], {"16S": [], "COI": []}
    for row in requested:
        r = by_id[row["accession"]]
        seq = r["GBSeq_sequence"].upper()
        expected = row["taxon"].replace("_", " ")
        organism = r["GBSeq_organism"]
        problems = []
        if organism != expected:
            problems.append("organism_name_differs_review_required")
        if not seq or set(seq) - set("ACGTRYSWKMBDHVN"):
            raise ValueError("Invalid DNA record: " + row["accession"])
        if len(seq) != int(r["GBSeq_length"]):
            raise ValueError("Sequence length mismatch")
        features = r.get("GBSeq_feature-table", [])
        feature_text = json.dumps(features).lower()
        marker_ok = ((row["gene"] == "16S" and "16s" in feature_text) or
                     (row["gene"] == "COI" and any(x in feature_text for x in
                      ["cox1", "coi", "co1", "oxidase subunit i", "oxidase subunit 1"])))
        if not marker_ok:
            problems.append("gene_annotation_not_verified")
        if len(seq) > 4000:
            problems.append("long_record_requires_feature_extraction")
        item = dict(row, accession_version=r["GBSeq_accession-version"], organism=organism,
                    length=len(seq), ambiguous_bases=sum(b not in "ACGT" for b in seq),
                    definition=r["GBSeq_definition"], issues=problems)
        if row["gene"] == "COI":
            item["six_frame_internal_stop_counts_table5"] = [
                str((strand[frame:len(strand) - (len(strand) - frame) % 3]).translate(table=5)).rstrip("*").count("*")
                for strand in [Seq(seq), Seq(seq).reverse_complement()] for frame in range(3)]
            # Diagnostic only: the fewest stops do not justify automatically choosing a frame.
        audit.append(item)
        fasta[row["gene"]].append(">" + row["taxon"] + " accession=" + r["GBSeq_accession-version"] + "\n" + seq)
    return audit, fasta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplement", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    root = args.output.resolve()
    if root.drive.upper() == "C:":
        raise ValueError("Research outputs must not be stored on C:")
    root.mkdir(parents=True, exist_ok=True)
    # Invalidate success before parsing or changing any existing derived input.
    write_json(root / 'preparation-report.json', dict(
        schema='rasp.regional.reanalysis-inputs.v1', status='preparing_not_complete',
        generated_utc=datetime.now(timezone.utc).isoformat()))
    from pypdf import PdfReader
    pages = [p.extract_text() or "" for p in PdfReader(str(args.supplement)).pages]
    source = root / "sources"
    source.mkdir(exist_ok=True)
    saved = source / "jiang2026-sapp.pdf"
    if saved.exists() and digest(saved) != digest(args.supplement):
        raise ValueError("Supplement changed; use a new output directory")
    if not saved.exists():
        shutil.copyfile(args.supplement, saved)
    tables = split_tables(pages)
    inventory = []
    for n, clade in enumerate(CLADES, 1):
        text = tables[n]
        path = source / ("S%02d-%s.txt" % (n, clade))
        path.write_text(text, encoding="utf-8")
        inventory.append(dict(table="S%d" % n, clade=clade,
                              source_page=next(i + 1 for i, p in enumerate(pages) if text[:45] in p),
                              unique_accessions=len(set(ACCESSION.findall(text))),
                              gene_mapping_status="verified_S1" if n == 1 else "raw_only_not_column_mapped",
                              sha256=digest(path)))
    write_csv(root / "clade-inventory.csv", list(inventory[0]), inventory)
    (source / "calibrations-verbatim.txt").write_text("\n".join(pages[1:3]), encoding="utf-8")
    pilot = pilot_rows(tables[1])
    write_csv(root / "anthocoris-accessions.csv", list(pilot[0]), pilot)
    report = dict(schema="rasp.regional.reanalysis-inputs.v1", paper="10.1073/pnas.2602323123",
                  workflow_sha256=digest(Path(__file__)), python_version=sys.version,
                  supplement_sha256=digest(saved), generated_utc=datetime.now(timezone.utc).isoformat(),
                  scope="independent_reanalysis_not_exact_reproduction", clades=inventory,
                  status="inventory_only", downloads=[], tree_audits=[],
                  notes=["Raw labels retained; no outgroups removed; no distributions inferred.",
                         "Bootstrap trees are not Bayesian posterior samples.",
                         "GenBank whole records are not automatically gene-extracted or aligned."])
    # Remove the old success signal before doing any potentially failing online work.
    write_json(root / "preparation-report.json", report)
    if args.fetch:
        for name, repo, commit, rel, count, kind in TREES:
            path = source / (name + ".tre")
            receipt = download("https://raw.githubusercontent.com/" + repo + "/" + commit + "/" + rel, path)
            report["downloads"].append(dict(id=name, commit=commit, **receipt))
            rows, taxa = tree_audit(path, count)
            write_csv(root / (name + "-audit.csv"), list(rows[0]), rows)
            (root / (name + "-taxa.txt")).write_text("\n".join(taxa) + "\n", encoding="utf-8")
            report["tree_audits"].append(dict(id=name, trees=len(rows), tips=len(taxa), sample_kind=kind,
                 all_ultrametric=all(r["ultrametric_within_1e_5"] for r in rows),
                 zero_length_edges_max=max(r["zero_length_edges"] for r in rows)))
            print(name, len(rows), "trees", len(taxa), "tips", flush=True)
            write_json(root / "preparation-report.json", report)
        xml = source / "anthocoris-genbank.xml"
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + urlencode(dict(
            db="nuccore", id=",".join(r["accession"] for r in pilot), rettype="gb", retmode="xml",
            tool="RASP_regional_reanalysis"))
        report["downloads"].append(dict(id="anthocoris-genbank", **download(url, xml)))
        audit, fasta = sequence_audit(xml, pilot)
        write_json(root / "anthocoris-sequence-audit.json", audit)
        for gene, records in fasta.items():
            (root / ("anthocoris-" + gene + "-unaligned.fasta")).write_text("\n".join(records) + "\n", encoding="utf-8")
        report["sequence_records"] = len(audit)
        report["sequence_records_requiring_review"] = sum(bool(a["issues"]) for a in audit)
        report["status"] = "inputs_prepared_not_fitted"
        print("GenBank", len(audit), "records; review", report["sequence_records_requiring_review"], flush=True)
    write_json(root / "preparation-report.json", report)


if __name__ == "__main__":
    main()
