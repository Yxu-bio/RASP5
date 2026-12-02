"""Check that R backend input trees retain their parsed branch lengths."""

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.bootstrap import ApplicationBootstrap

ApplicationBootstrap().inject_vendor_packages()

from ete3 import Tree

from application.services.biogeobears_dataset_builder import BioGeoBEARSDatasetBuilder
from application.services.dec_dataset_builder import DECDatasetBuilder
from infrastructure.tree.tree_reader import TreeReader


def branch_lengths(tree):
    return {
        tuple(sorted(node.get_leaf_names())): node.dist
        for node in tree.traverse()
        if not node.is_root()
    }


def check_export(original, exported):
    actual = Tree(exported.read_text(encoding="utf-8"), format=1)
    expected_branches = branch_lengths(original)
    actual_branches = branch_lengths(actual)
    assert actual_branches == expected_branches, (expected_branches, actual_branches)
    return len(actual_branches)


def main():
    tree = Tree(
        "((a:0.12345678901234566,b:0.000000123456789012345):0.9876543210987654,"
        "(c:1.2345678901234567,d:0.33333333333333331):0.22222222222222221);",
        format=1,
    )
    matrix = SimpleNamespace(
        state_columns=["A", "B"],
        rows=[
            {"Name": name, "A": int(name in "ac"), "B": int(name in "bd")}
            for name in ("a", "b", "c", "d")
        ],
    )

    with tempfile.TemporaryDirectory(prefix="rasp5_r_tree_precision_", dir="D:/") as temp_dir:
        workdir = Path(temp_dir)
        dec_files = DECDatasetBuilder().build(
            tree=tree, matrix=matrix, output_dir=workdir,
            run_name="dec", max_areas=2,
        )
        assert check_export(tree, dec_files.tree_path) == 6

        bgb_files = BioGeoBEARSDatasetBuilder().build(
            tree=tree, matrix=matrix, output_dir=workdir, run_name="bgb",
            model_name="DEC", max_range_size=2, include_null_range=False,
            null_range_mode="exclude", cores=1, include_ranges=[],
            exclude_ranges=[], period_times=[], time_matrix_kind="none",
            period_matrices=[], root_age=None,
        )
        assert check_export(tree, bgb_files.tree_path) == 6

        psychotria_path = (
            PROJECT_ROOT / "examples" / "Psychotria" / "Trees_States" / "Psychotria.tree"
        )
        psychotria = Tree(TreeReader().read_tree(str(psychotria_path)), format=1)
        psychotria_export = workdir / "psychotria.nwk"
        DECDatasetBuilder()._write_tree(psychotria, psychotria_export)
        assert check_export(psychotria, psychotria_export) == 36

    print("R tree precision: DEC 6, BioGeoBEARS 6, Psychotria 36 branches preserved")


if __name__ == "__main__":
    main()
