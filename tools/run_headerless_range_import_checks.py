import argparse
from pathlib import Path
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from application.services.dec_dataset_builder import DECDatasetBuilder
from infrastructure.io.csv_matrix_reader import CsvMatrixReader


def check_csv(folder, filename, content, expected_ids, expected_states):
    path = folder / filename
    path.write_text(content, encoding="utf-8")
    matrix = CsvMatrixReader().read(str(path))
    assert matrix.ids == expected_ids, matrix.ids
    assert matrix.state_columns == ["State"], matrix.state_columns
    assert [row["State"] for row in matrix.rows] == expected_states, matrix.rows
    return matrix


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scratch-dir", required=True, type=Path)
    parser.add_argument("--matrix", type=Path)
    parser.add_argument("--tree", type=Path)
    parser.add_argument("--expected-taxa", type=int)
    args = parser.parse_args()
    if bool(args.matrix) != bool(args.tree):
        parser.error("--matrix and --tree must be supplied together")
    args.scratch_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="rasp-range-import-", dir=str(args.scratch_dir)) as temp:
        folder = Path(temp)
        headerless = check_csv(
            folder, "headerless.csv", "1,taxon_f,F\n2,taxon_ab,AB\n",
            ["1", "2"], ["F", "AB"],
        )
        assert DECDatasetBuilder()._collect_area_names_and_rows(headerless) == (
            ["A", "B", "F"], [("taxon_f", "001"), ("taxon_ab", "110")]
        )
        check_csv(
            folder, "headed.csv", "ID,Name,State\n1,taxon_f,F\n2,taxon_ab,AB\n",
            ["1", "2"], ["F", "AB"],
        )
        invalid = folder / "not_range.csv"
        invalid.write_text("1,taxon_a,?\n2,taxon_b,A\n", encoding="utf-8")
        try:
            CsvMatrixReader().read(str(invalid))
        except ValueError:
            pass
        else:
            raise AssertionError("Unsupported headerless input was accepted")

    if args.matrix:
        from app.bootstrap import ApplicationBootstrap

        ApplicationBootstrap().inject_vendor_packages()
        from ete3 import Tree
        from infrastructure.tree.tree_reader import TreeReader

        matrix = CsvMatrixReader().read(str(args.matrix))
        tree = Tree(TreeReader().read_tree(str(args.tree)))
        tip_names = tree.get_leaf_names()
        assert len(tip_names) == len(matrix.rows)
        assert len(tip_names) == len(set(tip_names))
        assert set(tip_names) == set(matrix.taxa_names)
        if args.expected_taxa is not None:
            assert len(tip_names) == args.expected_taxa
        area_names, ranges = DECDatasetBuilder()._collect_area_names_and_rows(matrix)
        assert len(ranges) == len(tip_names)
        assert {taxon for taxon, _ in ranges} == set(tip_names)
        assert area_names

    print("Headerless range import checks passed")


if __name__ == "__main__":
    main()
