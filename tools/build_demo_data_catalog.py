"""Collect existing tutorial inputs without altering sources or running engines."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys


REPO = Path(__file__).resolve().parents[1]
REAL = REPO / "_weave_evidence/real-data-20261021"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def resolve(path):
    path = Path(path)
    return path if path.is_absolute() else REPO / path


def local_link(path, label=None):
    return "[%s](<%s>)" % (label or Path(path).name, Path(path).as_posix())


def csv_write(path, rows, fields):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def dataset_files(spec):
    result = []
    for key, role in (("tree", "tree"), ("ranges", "range_matrix"),
                      ("areas", "area_definition"), ("occurrences", "occurrence")):
        if spec.get(key):
            result.append((spec[key], role))
    result.extend((name, "trait_dataset") for name in spec.get("traits", []))
    result.extend((name, "tree_set") for name in spec.get("tree_sets", []))
    result.extend((name, "support") for name in spec.get("support", []))
    return result


def collect_specs(local_catalog=None):
    specs = read_json(local_catalog or REPO / "docs/tutorials/demo-datasets.json")["datasets"]
    if not local_catalog:
        return specs
    with (REAL / "datasets-tested.csv").open(encoding="utf-8-sig", newline="") as stream:
        tested = {row["dataset"]: row for row in csv.DictReader(stream)}
    for original in read_json(REAL / "catalog.json"):
        plant = original["id"].startswith("Cirsium")
        negative = original["status"] != "ready"
        historical = tested.get(original["id"], {})
        specs.append({
            "id": original["id"], "title": original["id"],
            "section": "05_validation_only" if negative else "04_local_only" if plant else "02_tetrapods",
            "base": original["prepared_directory"], "tree": "tree.nwk", "ranges": "ranges.csv",
            "traits": ["traits.csv"], "source": original["source"],
            "license": "No explicit redistribution license found; local use only." if plant else
                       "CC BY 4.0; Weil et al., DOI 10.6084/m9.figshare.21897003.v1; verified 2026-11-09.",
            "uses": ["Multi-state traits; descriptive coexistence"] if plant else
                    ["Biogeography", "Discrete traits", "Trait histories", "Descriptive coexistence"],
            "notes": list(original["transformations"]) + [
                "Historical test evidence is from 2026-10-23, not a new engine run.",
                "No event-association or null-test tutorial: those GUI entries are withdrawn."],
            "source_metadata": original, "expected_sha256": original["normalized_sha256"],
            "evidence": [historical["report"]] if historical else [],
            "saved_project": historical.get("project", ""), "historical_run": historical,
        })
        if plant:
            specs[-1]["notes"].append(
                "Matched62 explicitly prunes Cirsium_markaguntense and omits the off-tree Cirsium_vulgare; "
                "original63 is retained as a missing-trait example, not a fitted dataset.")
    ids = [spec["id"] for spec in specs]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate dataset IDs")
    return specs


def tree_profile(tree):
    names = tree.get_leaf_names()
    branches = [node.dist for node in tree.traverse() if not node.is_root()]
    depths = [tree.get_distance(node) for node in tree.iter_leaves()]
    return {
        "tips": len(names), "duplicate_taxa": [k for k, n in Counter(names).items() if n > 1],
        "polytomies": sum(len(node.children) > 2 for node in tree.traverse()),
        "unary_nodes": sum(len(node.children) == 1 for node in tree.traverse()),
        "negative_or_nonfinite_branches": sum(not math.isfinite(x) or x < 0 for x in branches),
        "zero_branches": sum(x == 0 for x in branches),
        "root_tip_min": min(depths), "root_tip_max": max(depths),
        "root_tip_spread": max(depths) - min(depths),
    }


def inspect_inputs(spec, root):
    from ete3 import Tree
    from infrastructure.tree.tree_reader import TreeReader
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from application.services.dec_dataset_builder import DECDatasetBuilder

    reader, matrices = TreeReader(), CsvMatrixReader()
    report = {"errors": [], "warnings": [], "matrices": {}, "tree_sets": {}}
    tree = None
    expected = None
    if spec.get("tree"):
        try:
            tree = Tree(reader.read_tree(str(root / spec["tree"])), format=1)
            report["tree"] = tree_profile(tree)
            expected = set(tree.get_leaf_names())
            for field in ("duplicate_taxa", "negative_or_nonfinite_branches"):
                if report["tree"][field]:
                    report["errors"].append("Reference tree: " + field)
            for field in ("polytomies", "unary_nodes", "zero_branches"):
                if report["tree"][field]:
                    report["warnings"].append("Reference tree %s: %s" % (field, report["tree"][field]))
        except Exception as exc:
            report["errors"].append("Reference tree: " + str(exc))
    for name in spec.get("tree_sets", []):
        try:
            collection = reader.read_tree_collection(str(root / name))
            info = {"count": len(collection.entries), "invalid": 0, "nonbinary": 0,
                    "taxon_mismatches": 0, "duplicate_taxa_trees": 0, "invalid_branch_trees": 0}
            if not collection.entries:
                raise ValueError("Empty tree set")
            for entry in collection.entries:
                if entry.parse_error or entry.parsed_tree is None:
                    info["invalid"] += 1
                    continue
                current = entry.parsed_tree
                info["nonbinary"] += int(not entry.is_bifurcating)
                profile = tree_profile(current)
                info["duplicate_taxa_trees"] += bool(profile["duplicate_taxa"])
                info["invalid_branch_trees"] += bool(profile["negative_or_nonfinite_branches"])
                if expected is None:
                    expected = set(current.get_leaf_names())
                info["taxon_mismatches"] += set(current.get_leaf_names()) != expected
            report["tree_sets"][name] = info
            if any(info[k] for k in ("invalid", "taxon_mismatches", "duplicate_taxa_trees", "invalid_branch_trees")):
                report["errors"].append("Tree set needs review: " + name)
            if info["nonbinary"]:
                report["warnings"].append("Nonbinary sampled trees: " + name)
        except Exception as exc:
            report["errors"].append("Tree set %s: %s" % (name, exc))
    for name in ([spec["ranges"]] if spec.get("ranges") else []) + spec.get("traits", []):
        try:
            matrix = matrices.read(str(root / name))
            taxa = set(matrix.taxa_names)
            info = {"rows": len(matrix.rows), "columns": matrix.state_columns,
                    "duplicates": [k for k, n in Counter(matrix.taxa_names).items() if n > 1],
                    "missing_taxa": sorted(expected - taxa) if expected is not None else [],
                    "extra_taxa": sorted(taxa - expected) if expected is not None else [],
                    "missing_by_column": {}, "states_by_column": {}}
            for column in matrix.state_columns:
                values = [str(row.get(column, "")).strip() for row in matrix.rows]
                missing = {"", "?", "NA", "N/A", "NaN", "nan"}
                info["missing_by_column"][column] = sum(v in missing for v in values)
                distinct = sorted(set(values) - missing)
                info["states_by_column"][column] = distinct if len(distinct) <= 16 else {"distinct": len(distinct)}
            report["matrices"][name] = info
            if info["duplicates"] or info["missing_taxa"] or info["extra_taxa"]:
                report["errors"].append("Taxon mismatch/duplicates: " + name)
            if any(info["missing_by_column"].values()):
                report["warnings"].append("Missing trait cells: " + name)
            if name == spec.get("ranges"):
                try:
                    areas, rows = DECDatasetBuilder()._collect_area_names_and_rows(matrix)
                    info["areas"] = areas
                    info["max_tip_range"] = max(bits.count("1") for _, bits in rows)
                    info["empty_tip_ranges"] = sum("1" not in bits for _, bits in rows)
                except ValueError as exc:
                    info["range_adapter_error"] = str(exc)
                    report["errors"].append("Range adapter %s: %s" % (name, exc))
        except Exception as exc:
            report["errors"].append("Matrix %s: %s" % (name, exc))
    if spec.get("areas"):
        geometry = read_json(root / spec["areas"])
        features = geometry.get("features", [])
        report["spatial_areas"] = {"features": len(features), "geometry_types":
            sorted({str(f.get("geometry", {}).get("type")) for f in features})}
        if geometry.get("type") != "FeatureCollection" or not features:
            report["errors"].append("Invalid/empty GeoJSON FeatureCollection")
    if spec.get("occurrences"):
        with (root / spec["occurrences"]).open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        report["occurrences"] = {"records": len(rows), "columns": list(rows[0]) if rows else []}
    has_model_input = any(spec.get(key) for key in ("tree", "tree_sets", "ranges", "traits"))
    report["status"] = "needs_review" if report["errors"] else "readable_with_notes" if report["warnings"] else (
        "input_checks_passed" if has_model_input else "reference_files_only")
    return report


def project_index(path):
    from domain.models.rasp_project import RASPProject
    path = Path(path)
    manifest = path / "rasp5-project.json"
    if not manifest.is_file():
        return {"path": str(path), "status": "not_found"}
    payload = read_json(manifest)
    project = RASPProject.from_dict(payload, root_path=path)
    absent = [item.relative_path for item in project.objects if not (path / item.relative_path).is_file()]
    return {"path": str(path), "status": "manifest_and_object_paths_checked" if not absent else "missing_object_paths",
            "missing_paths": absent, "objects": len(project.objects),
            "methods": [row.get("method", "") for row in payload.get("analysis_runs", [])],
            "note": "Index only; existing fit versions and GUI result switching were not rerun."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--audit", required=True)
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--local-catalog", type=Path, help="Opt into a private curation catalog and its local validation evidence.")
    args = parser.parse_args()
    output, audit = Path(args.output).resolve(), Path(args.audit).resolve()
    if output.drive.upper() != "D:" or audit.drive.upper() != "D:":
        parser.error("Use dedicated D: paths; never put generated assets on C:.")
    if output == audit or output in audit.parents or audit in output.parents:
        parser.error("Keep audit evidence separate from tutorial assets.")
    if args.verify_only:
        manifest = read_json(output / "catalog.json")
        for item in manifest["files"]:
            if digest(output / item["relative_path"]) != item["sha256"]:
                raise ValueError("Copy integrity failure: " + item["relative_path"])
            if digest(resolve(item["source_path"])) != item["sha256"]:
                raise ValueError("Original source changed: " + item["source_path"])
        print(json.dumps({"verified_files": len(manifest["files"]), "sources_unchanged": True}))
        return
    if output.exists() or audit.exists():
        parser.error("Output and audit directories must both be new; no overwriting.")
    specs = collect_specs(args.local_catalog)
    for spec in specs:
        base = resolve(spec["base"]).resolve()
        for name, _ in dataset_files(spec):
            source = (base / name).resolve()
            if base not in source.parents or not source.is_file():
                raise ValueError("Missing/out-of-scope source: " + str(source))
            expected = spec.get("expected_sha256", {}).get(name)
            if expected and digest(source) != expected:
                raise ValueError("Historical source fingerprint changed: " + str(source))
    sys.path.insert(0, str(REPO))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    output.mkdir(parents=True)
    audit.mkdir(parents=True)
    files, datasets, projects = [], [], []
    for spec in specs:
        root = output / spec["section"] / spec["id"]
        root.mkdir(parents=True)
        for name, role in dataset_files(spec):
            source = resolve(spec["base"]) / name
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            before = digest(source)
            shutil.copy2(str(source), str(target))
            if digest(target) != before or digest(source) != before:
                raise ValueError("Copy altered file bytes: " + str(source))
            files.append({"dataset": spec["id"], "role": role, "source_path": str(source.resolve()) if args.local_catalog else source.relative_to(REPO).as_posix(),
                          "relative_path": target.relative_to(output).as_posix(),
                          "bytes": target.stat().st_size, "sha256": before})
        source_note = resolve(spec["base"]) / "README.md"
        if not args.local_catalog and source_note.is_file():
            target = root / "SOURCE.md"
            shutil.copy2(str(source_note), str(target))
            files.append({"dataset": spec["id"], "role": "source_attribution",
                          "source_path": source_note.relative_to(REPO).as_posix(),
                          "relative_path": target.relative_to(output).as_posix(),
                          "bytes": target.stat().st_size, "sha256": digest(source_note)})
        checks = inspect_inputs(spec, root)
        record = dict(spec, folder=root.relative_to(output).as_posix(), checks=checks)
        datasets.append(record)
        lines = ["# " + spec["title"], "", "## 用途", "", "、".join(spec["uses"]), "",
                 "## 输入文件", "", "| 文件 | 类型 |", "| --- | --- |"]
        lines += ["| [%s](%s) | %s |" % (name, name, role) for name, role in dataset_files(spec)]
        lines += ["", "## 来源与分发", "", spec["source"], "", spec["license"], "",
                  "## 使用前确认", ""] + ["- " + note for note in spec["notes"]]
        if (root / "SOURCE.md").is_file():
            lines += ["", "[原数据来源和处理说明](SOURCE.md)"]
        lines += ["", "## 本次检查", "", "输入检查：`%s`。只检查读取、物种对应和文件完整性；没有重新拟合所有模型。" % checks["status"],
                  "", "具体缺失与树集合统计见总目录 catalog.json；历史运行记录与本次输入检查分开。", ""]
        if checks["errors"] or checks["warnings"]:
            lines += ["- " + item for item in checks["errors"] + checks["warnings"]]
        (root / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if spec.get("saved_project"):
            projects.append(dict(dataset=spec["id"], **project_index(spec["saved_project"])))
        print("%s: %s" % (spec["id"], checks["status"]), flush=True)
    summary = {"datasets": len(datasets), "copied_input_files": len(files),
               "input_bytes": sum(f["bytes"] for f in files),
               "sections": dict(Counter(row["section"] for row in datasets)),
               "input_status": dict(Counter(row["checks"]["status"] for row in datasets)),
               "indexed_saved_projects": len(projects),
               "tetrapod_tip_records": sum(row["checks"].get("tree", {}).get("tips", 0)
                                           for row in datasets if row["section"] == "02_tetrapods")}
    catalog = {"schema_version": 1, "date": "2026-11-09", "scope": "Local tutorial inputs, not an installer or a public redistribution package",
               "summary": summary, "datasets": datasets, "files": files,
               "saved_projects": projects}
    write_json(output / "catalog.json", catalog)
    csv_write(output / "datasets.csv", [{"id": row["id"], "title": row["title"], "folder": row["folder"],
        "tips": row["checks"].get("tree", {}).get("tips", ""),
        "areas": (len(row["checks"]["matrices"][row["ranges"]]["areas"])
                  if "areas" in row["checks"].get("matrices", {}).get(row.get("ranges", ""), {}) else ""),
        "tree_count": sum(item["count"] for item in row["checks"]["tree_sets"].values()),
        "status": row["checks"]["status"], "uses": "; ".join(row["uses"]),
        "license": row["license"], "source": row["source"]} for row in datasets],
        ["id", "title", "folder", "tips", "areas", "tree_count", "status", "uses", "license", "source"])
    csv_write(output / "file-manifest.csv", files, ["dataset", "role", "relative_path", "source_path", "bytes", "sha256"])
    write_json(audit / "input-checks.json", {row["id"]: row["checks"] for row in datasets})
    write_json(audit / "project-checks.json", {"existing_project_index": projects})
    write_json(audit / "summary.json", summary)
    project_lines = ["# 已有结果项目索引", "", "这些是以前的项目，未重新计算，也没有复制整批实验输出。",
                     "打开时选择含 rasp5-project.json 的目录。旧 ape 结果仅供读取，不作为新建分析入口。", "",
                     "| 数据 | 已有项目 | 方法记录 | 本次检查 |", "| --- | --- | --- | --- |"]
    project_lines += ["| %s | %s | %s | %s |" % (p["dataset"], local_link(p["path"], "打开所在文件夹"),
                      ", ".join(p.get("methods", [])), p["status"]) for p in projects]
    (output / "SAVED-PROJECTS.md").write_text("\n".join(project_lines) + "\n", encoding="utf-8")
    if args.local_catalog:
        guide = args.local_catalog.parent / "demo-data-guide-20261109.md"
        if guide.is_file():
            shutil.copy2(str(guide), str(output / "START-HERE.md"))
    index_lines = ["# 数据目录", "", "共 %d 套输入版本；不同子集/反例不能相加当成独立研究数。" % len(datasets), "",
                   "| 数据 | 末端数 | 输入检查 |", "| --- | ---: | --- |"]
    index_lines += ["| [%s](%s/README.md) | %s | %s |" % (row["title"], row["folder"],
                    row["checks"].get("tree", {}).get("tips", "-"), row["checks"]["status"]) for row in datasets]
    (output / "DATASETS.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
