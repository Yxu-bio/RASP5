"""Verify the published example catalog or the opt-in historical local collection."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from build_demo_data_catalog import REPO, dataset_files, digest, read_json, resolve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--local-catalog", action="store_true", help="Check the private 2026-11-09 catalog instead")
    args = parser.parse_args()
    root = Path(args.catalog).resolve()
    catalog = read_json(root / "catalog.json")
    datasets = {row["id"]: row for row in catalog["datasets"]}
    passed = []

    expected_datasets, expected_copies = (71, 243) if args.local_catalog else (6, 41)
    assert len(datasets) == len(catalog["datasets"]) == catalog["summary"]["datasets"] == expected_datasets
    assert dict(Counter(row["section"] for row in datasets.values())) == catalog["summary"]["sections"]
    assert dict(Counter(row["checks"]["status"] for row in datasets.values())) == catalog["summary"]["input_status"]
    passed.append("Unique dataset versions and summary counts reconcile")

    destinations = set()
    for item in catalog["files"]:
        target = (root / item["relative_path"]).resolve()
        assert root in target.parents and target not in destinations
        destinations.add(target)
        assert target.stat().st_size == item["bytes"]
        if not args.local_catalog:
            assert not Path(item["source_path"]).is_absolute() and REPO in resolve(item["source_path"]).resolve().parents
        assert digest(target) == digest(resolve(item["source_path"])) == item["sha256"]
        assert item["role"] in {"tree", "tree_set", "range_matrix", "trait_dataset", "occurrence", "area_definition", "support", "source_attribution"}
    assert len(destinations) == catalog["summary"]["copied_input_files"] == expected_copies
    assert sum(x["bytes"] for x in catalog["files"]) == catalog["summary"]["input_bytes"]
    passed.append("All %d copies match source bytes and SHA256" % expected_copies)

    for row in datasets.values():
        base = root / row["folder"]
        assert (base / "README.md").is_file()
        for name, _ in dataset_files(row):
            assert (base / name).is_file()
        for name, expected in row.get("expected_sha256", {}).items():
            assert digest(base / name) == expected
        assert row["source"] and row["license"] and row["notes"]
    assert not list(root.rglob("*.exe")) and not list(root.rglob("*.log"))
    assert not list(root.rglob("rasp5-project.json"))
    passed.append("Per-dataset sources, notes, historical hashes and files present; no bundled runtimes/logs/projects")

    if not args.local_catalog:
        tips = {key: row["checks"]["tree"]["tips"] for key, row in datasets.items()}
        assert tips == {"Psychotria19": 19, "Primates42": 42, "Anolis36": 36, "Butterflies48": 48,
                        "corHMM_Primates": 60, "Ponerinae1534": 1534}
        assert not catalog["saved_projects"]
        collections = [s for row in datasets.values() for s in row["checks"]["tree_sets"].values()]
        assert sorted(s["count"] for s in collections) == [100, 100, 100, 1001]
        assert all(not any(s[key] for key in ("invalid", "taxon_mismatches", "duplicate_taxa_trees", "invalid_branch_trees")) for s in collections)
        passed.append("Six published datasets; 1301 trees in four collections; no private project references")
        print(json.dumps({"groups_passed": len(passed), "checks": passed}, indent=2))
        return

    tetrapods = [row for row in datasets.values() if row["section"] == "02_tetrapods"]
    assert len(tetrapods) == 56 and len({row["source"] for row in tetrapods}) == 1
    assert sum(row["checks"]["tree"]["tips"] for row in tetrapods) == 7009
    assert all(row["checks"]["status"] == "input_checks_passed" for row in tetrapods)
    assert datasets["Cirsium"]["section"] == "05_validation_only"
    assert datasets["Cirsium_matched62"]["section"] == "04_local_only"
    passed.append("56 tetrapod clades remain one study; Cirsium variants are separate and not double-counted")

    assert datasets["Primates42"]["checks"]["matrices"]["characters.csv"]["missing_by_column"]["Brain size female mean"] == 3
    assert datasets["Primates42"]["checks"]["matrices"]["characters.csv"]["missing_by_column"]["Brain size species mean"] == 0
    assert datasets["corHMM_Primates"]["checks"]["tree"]["polytomies"] == 1
    assert datasets["Psychotria_polytomy"]["checks"]["tree"]["polytomies"] == 0
    assert len(datasets["Psychotria_polytomy"]["checks"]["matrices"]["distribution.csv"]["missing_taxa"]) == 19
    assert datasets["Ponerinae1534"]["checks"]["status"] == "needs_review"
    assert len(datasets["Ponerinae1534"]["checks"]["matrices"]["taxa_bioregions_7areas_matrix.csv"]["missing_taxa"]) == 788
    assert len(datasets["Ponerinae1534"]["checks"]["matrices"]["taxa_bioregions_7areas_matrix.csv"]["extra_taxa"]) == 788
    assert datasets["Testudinidae"]["checks"]["tree"]["tips"] == 35
    assert "contains spaces" in datasets["Ponerinae1534"]["checks"]["matrices"]["taxa_bioregions_7areas_matrix.csv"]["range_adapter_error"]
    assert datasets["Kawahara_spatial"]["checks"]["status"] == "reference_files_only"
    passed.append("Known defects and reference-only material are not mislabeled ready")

    sets = [info for row in datasets.values() for info in row["checks"]["tree_sets"].values()]
    assert len(sets) == 13 and sum(info["count"] for info in sets) == 3101
    assert all(not any(info[key] for key in ("invalid", "taxon_mismatches", "duplicate_taxa_trees", "invalid_branch_trees")) for info in sets)
    assert datasets["Anolis36"]["checks"]["occurrences"]["records"] == 369
    assert datasets["Butterflies48"]["checks"]["occurrences"]["records"] == 563
    passed.append("All 3101 trees in 13 collections accounted for, with sampled-record counts preserved")

    assert len(catalog["saved_projects"]) == 59
    assert all(row["status"] == "manifest_and_object_paths_checked" for row in catalog["saved_projects"])
    assert all(Path(row["path"], "rasp5-project.json").is_file() for row in catalog["saved_projects"])
    assert (root / "SAVED-PROJECTS.md").is_file()
    passed.append("59 historical projects are indexed, not copied or represented as fresh fits")

    tool = REPO / "tools/build_demo_data_catalog.py"
    for command in (["--output", str(root), "--audit", "D:/RASP5-Demo-Audit-20261109/input03"],
                    ["--output", "C:/forbidden-tutorial-output", "--audit", "D:/RASP5-Demo-Audit-20261109/input03"]):
        process = subprocess.run([sys.executable, "-B", str(tool)] + command,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert process.returncode == 2, process.stderr
    passed.append("Existing output is never overwritten; C: generation is rejected")
    print(json.dumps({"groups_passed": len(passed), "checks": passed}, indent=2))


if __name__ == "__main__":
    main()
