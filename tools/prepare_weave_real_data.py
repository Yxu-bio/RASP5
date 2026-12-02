"""Prepare auditable real-data Weave fixtures; never infer missing biology."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sys
import urllib.request


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def phylip(path):
    lines = [s.strip() for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    if not lines:
        raise ValueError("Empty PHYLIP input: " + str(path))
    header = re.fullmatch(r"(\d+)\s+(\d+)\s+\((.+)\)", lines[0])
    if not header:
        raise ValueError("Unsupported PHYLIP header: " + str(path))
    n, k = int(header[1]), int(header[2])
    labels = header[3].split()
    if len(labels) == 1 and len(labels[0]) == k:
        labels = list(labels[0])
    if len(labels) != k or len(set(labels)) != k:
        raise ValueError("Unknown or duplicate state dictionary")
    records = {}
    for line in lines[1:]:
        name, bits = line.split()
        if name in records or len(bits) != k or set(bits) - {"0", "1"}:
            raise ValueError("Duplicate taxon, ambiguous state or malformed range: " + line)
        records[name] = bits
    if len(records) != n:
        raise ValueError("PHYLIP row count mismatch")
    return labels, records


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--download-cirsium", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from infrastructure.tree.tree_reader import TreeReader
    from application.services.analysis_link_service import AnalysisLinkService
    from application.services.dec_dataset_builder import DECDatasetBuilder
    source = root / "sources"
    cirsium = source / "cirsium"
    if args.download_cirsium:
        cirsium.mkdir(parents=True, exist_ok=True)
        commit = "c925d4af86160064448f794a9715f70b917a2786"
        receipt_path = cirsium / "receipt.json"
        prior = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else {"files": []}
        prior_files = {r["path"]: r for r in prior["files"]}
        receipt = dict(repository="https://github.com/carol-siniscalchi/cirsium", commit=commit,
                       license="No explicit repository license found; local validation only, not bundled",
                       files=list(prior["files"]))
        for name in ("README.md", "biogeography/new.cirsium.tre", "biogeography/geo.areas.data",
                     "biogeography/geo.biome.data", "biogeography/bgb_allmodels_areas.R",
                     "traits/traits.csv", "traits/cirsium_binary.csv", "traits/poll.csv",
                     "traits/cirsium.trait.rec.R", "traits/cirsium.phyluce95p.ultrametric.tre"):
            path = cirsium / name
            url = "https://raw.githubusercontent.com/carol-siniscalchi/cirsium/" + commit + "/" + name
            if not path.exists():
                with urllib.request.urlopen(url, timeout=60) as response:
                    data = response.read(2000001)
                if len(data) > 2000000:
                    raise ValueError("Unexpectedly large source file")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            elif (name not in prior_files or prior_files[name]["url"] != url
                  or prior_files[name]["sha256"] != digest(path)):
                raise ValueError("Existing Cirsium input does not match its source receipt: " + name)
            receipt["files"] = [row for row in receipt["files"] if row["path"] != name]
            receipt["files"].append(dict(path=name, url=url, sha256=digest(path)))
            receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    prepared = root / "prepared"
    prepared.mkdir(exist_ok=True)
    catalog = []

    def prepare(name, tree_path, geography_path, trait_files, provenance, drop_taxa=()):
        record = dict(id=name, source=provenance, tree_source=str(tree_path), range_source=str(geography_path),
                      status="failed", trait_files=[str(p) for p in trait_files])
        try:
            tree = Tree(TreeReader().read_tree(str(tree_path)), format=1)
            if drop_taxa:
                if not set(drop_taxa) <= set(tree.get_leaf_names()):
                    raise ValueError("Declared complete-case exclusion is absent from the source tree")
                tree.prune([n for n in tree.get_leaf_names() if n not in drop_taxa], preserve_branch_length=True)
                record["explicit_complete_case_exclusions"] = list(drop_taxa)
            taxa = tree.get_leaf_names()
            if len(taxa) != len(set(taxa)):
                raise ValueError("Tree contains duplicate tips")
            areas, ranges = phylip(geography_path)
            ranges = {n: bits for n,bits in ranges.items() if n not in drop_taxa}
            if set(taxa) != set(ranges):
                raise ValueError("Tree/range taxa mismatch: missing=%s extra=%s" %
                                 (sorted(set(taxa)-set(ranges)), sorted(set(ranges)-set(taxa))))
            traits, exclusions = {}, {}
            for path in trait_files:
                if path.suffix == ".data":
                    states, values = phylip(path)
                    key = "LifeHistory" if "LH_med" in path.name else "BodySize"
                    if set(values) != set(taxa) or any(bits.count("1") != 1 for bits in values.values()):
                        exclusions[key] = "Requires ambiguous/missing states or unmatched taxa; not guessed"
                        continue
                    traits[key] = {n: states[bits.index("1")] for n, bits in values.items()}
                else:
                    with path.open(encoding="utf-8-sig", newline="") as stream:
                        table = list(csv.DictReader(stream))
                    if len({row["Species"] for row in table}) != len(table):
                        raise ValueError("Duplicate trait taxa")
                    for key in table[0]:
                        if key == "Species":
                            continue
                        values = {row["Species"]: row[key] for row in table}
                        missing = set(taxa)-set(values)
                        if missing or any(values[n] in ("", "NA", "?") for n in taxa):
                            exclusions[key] = "Missing tip values; no imputation or pruning"
                        else:
                            traits[key] = {n: values[n] for n in taxa}
                            if set(values)-set(taxa):
                                record["extra_trait_rows_not_on_tree"] = sorted(set(values)-set(taxa))
            dest = prepared / name
            dest.mkdir(exist_ok=True)
            if drop_taxa:
                (dest / "tree.nwk").write_text(tree.write(format=1, dist_formatter="%.17g"), encoding="utf-8")
            else:
                shutil.copyfile(str(tree_path), str(dest / "tree.nwk"))
            # Preserve the publisher's numeric or letter area identifiers exactly.
            write_csv(dest / "ranges.csv", ["Name"] + areas, [[n]+list(ranges[n]) for n in taxa])
            write_csv(dest / "traits.csv", ["Name"]+list(traits), [[n]+[v[n] for v in traits.values()] for n in taxa])
            matrix = CsvMatrixReader().read(str(dest / "ranges.csv"))
            names, rows = DECDatasetBuilder()._collect_area_names_and_rows(matrix)
            assert names == areas and dict(rows) == ranges, "Production range parser changed the input"
            lengths = [n.dist for n in tree.traverse() if not n.is_root()]
            record.update(status="ready" if traits else "no_complete_trait", tips=len(taxa), areas=len(areas),
                          max_tip_range=max(bits.count("1") for bits in ranges.values()),
                          empty_tip_ranges=sum(bits.count("1") == 0 for bits in ranges.values()),
                          polytomies=sum(len(n.children)>2 for n in tree.traverse()),
                          zero_branches=sum(x == 0 for x in lengths), min_branch=min(lengths),
                          trait_states={k: sorted(set(v.values())) for k,v in traits.items()},
                          excluded_traits=exclusions, prepared_directory=str(dest),
                          normalized_sha256={n:digest(dest/n) for n in ("tree.nwk","ranges.csv","traits.csv")},
                          transformations=["Explicit complete-case tree pruning, retaining branch distances" if drop_taxa else
                                           "Exact taxon join; no pruning or fuzzy name matching",
                                           "Publisher PHYLIP to CSV; original state and area dictionary retained",
                                           "No branch rescaling, no trait imputation, no geography merging"])
            if any(not math.isfinite(x) or x < 0 for x in lengths):
                record["status"] = "invalid_branches"
            try:
                AnalysisLinkService.tree_graph(tree)
                record["weave_graph"] = "accepted"
            except ValueError as exc:
                record["weave_graph"] = str(exc)
        except Exception as exc:
            record["error"] = str(exc)
        catalog.append(record)
        print(record["status"].upper(), name, record.get("tips"), record.get("areas"), record.get("error", ""), flush=True)

    data = source / "tetrapods/inputs/Meta_analysis_for_publication/Data"
    for folder in sorted((data / "BioGeoBEARS").glob("*")):
        name = folder.name
        binary = folder / (name + "_tree_final_binary.nwk")
        tree = binary if binary.exists() else folder / (name + "_phylogeny.nwk")
        trait_files = [p for p in (data/"Traits"/name/(name+"_traits_body.data"),
                                 data/"Traits"/name/(name+"_traits_LH_med.data")) if p.exists()]
        prepare(name, tree, data/"Geographies"/name/(name+"_geography.data"), trait_files,
                "https://doi.org/10.6084/m9.figshare.21897003.v1")
    if (cirsium / "traits/traits.csv").exists():
        prepare("Cirsium", cirsium/"biogeography/new.cirsium.tre", cirsium/"biogeography/geo.areas.data",
                [cirsium/"traits/traits.csv"], "https://github.com/carol-siniscalchi/cirsium/tree/c925d4af86160064448f794a9715f70b917a2786")
        prepare("Cirsium_matched62", cirsium/"biogeography/new.cirsium.tre", cirsium/"biogeography/geo.areas.data",
                [cirsium/"traits/traits.csv"], "https://github.com/carol-siniscalchi/cirsium/tree/c925d4af86160064448f794a9715f70b917a2786",
                drop_taxa=("Cirsium_markaguntense",))
    (root / "catalog.json").write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    print("CATALOG %d input variants; %d ready (Cirsium and Cirsium_matched62 are one clade)" %
          (len(catalog), sum(r["status"]=="ready" for r in catalog)), flush=True)


if __name__ == "__main__":
    main()
