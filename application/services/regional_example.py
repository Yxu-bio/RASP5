"""Prepare the bundled Ding2020 teaching case without running an analysis."""
import csv
from dataclasses import asdict
import os
from pathlib import Path


DATASET = "Ding2020"


def ding2020_inputs(source):
    source = Path(source).resolve()
    with (source / "clades.csv").open(encoding="utf-8-sig", newline="") as stream:
        manifest = csv.DictReader(stream)
        if not {"clade", "tree", "ranges", "included"} <= set(manifest.fieldnames or []):
            raise ValueError("The Ding2020 clade manifest is missing required columns.")
        included = [row for row in manifest if row["included"] == "True"]
    if not included:
        raise ValueError("The Ding2020 clade manifest contains no included clades.")

    inputs = []
    names = set()
    for row in included:
        clade = (row["clade"] or "").strip()
        if not clade or clade in names:
            raise ValueError("Empty or repeated clade in the Ding2020 manifest: " + clade)
        names.add(clade)
        for column, role, name in (("tree", "tree", clade), ("ranges", "range_matrix", clade + " ranges")):
            path = (source / (row[column] or "")).resolve()
            if source not in path.parents or not path.is_file():
                raise ValueError("Missing Ding2020 %s for %s: %s" % (column, clade, path))
            inputs.append(dict(source_path=str(path), object_type=role, name=name, metadata={
                "regional_example": DATASET, "example_clade": clade, "example_clade_count": len(included),
                **({"branch_unit": "Ma"} if role == "tree" else {}),
            }))
    return inputs


def ding2020_batch_config(project, default_model):
    pairs = {}
    counts = set()
    roles = {"tree": "tree_object_id", "range_matrix": "matrix_object_id"}
    for item in project.objects:
        if item.metadata.get("regional_example") != DATASET or item.object_type not in roles:
            continue
        name = item.metadata.get("example_clade")
        role = roles[item.object_type]
        count = item.metadata.get("example_clade_count")
        if not isinstance(name, str) or not name or type(count) is not int or role in pairs.get(name, {}):
            return None
        pairs.setdefault(name, {})[role] = item.object_id
        counts.add(count)
    if not pairs or counts != {len(pairs)} or any(len(pair) != 2 for pair in pairs.values()):
        return None

    columns = "HYTO"
    model = default_model(len(columns))
    model.selected_model = "DEC"
    model.max_range_size = len(columns)
    model.include_null_range = False
    model.root_prior = "equal"
    model.optimization_max_iterations = 1000
    clades = [
        dict(pair, clade=name, group="THH flora", columns=list(columns),
             area_mapping={area: area for area in columns}, ma_per_unit=1.0, burnin=0,
             thin=1, tree_count=0, model_config=asdict(model))
        for name, pair in pairs.items()
    ]
    cores = min(12, os.cpu_count() or 1)
    return dict(clades=clades, regions={
        "THH": list("HYT"), "Hengduan": ["H"], "Himalaya": ["Y"], "Tibetan Plateau": ["T"],
    }, bin_width=1.0, max_age=0.0, replicates=100, histories_per_tree=100,
        seed=20261114, workers=min(4, cores), cores=cores)
