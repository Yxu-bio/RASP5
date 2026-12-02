from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bootstrap import ApplicationBootstrap

ApplicationBootstrap().inject_vendor_packages()

from ete3 import Tree

from application.services.biogeobears_dataset_builder import BioGeoBEARSDatasetBuilder
from application.services.bayarea_dataset_builder import BayAreaDatasetBuilder
from application.services.bbm_dataset_builder import BBMDatasetBuilder
from application.services.dec_dataset_builder import DECDatasetBuilder
from application.services.diva_dataset_builder import DivaDatasetBuilder
from gui.main_window import MainWindow
from infrastructure.io.csv_matrix_reader import CsvMatrixReader


class RangeProfileHarness:
    _detect_range_profile = MainWindow._detect_range_profile
    _binary_range_profile = MainWindow._binary_range_profile
    _encoded_range_profile = MainWindow._encoded_range_profile
    _column_looks_numeric = MainWindow._column_looks_numeric
    _area_code_sequence = MainWindow._area_code_sequence
    _is_single_area_code = MainWindow._is_single_area_code
    _build_area_code_mapping = MainWindow._build_area_code_mapping
    _coded_taxon_ranges = MainWindow._coded_taxon_ranges
    _make_coded_range_matrix = MainWindow._make_coded_range_matrix

    def __init__(self):
        self.dec_service = SimpleNamespace(dataset_builder=DECDatasetBuilder())


def matrix(columns, rows):
    return SimpleNamespace(state_columns=columns, rows=rows, source_path="")


def main():
    source = matrix(
        ["state columns"],
        [
            {"Name": "taxon_a", "state columns": "A"},
            {"Name": "taxon_f", "state columns": "F"},
            {"Name": "taxon_af", "state columns": "AF"},
            {"Name": "taxon_n", "state columns": "N"},
        ],
    )
    harness = RangeProfileHarness()
    profile = harness._detect_range_profile(source, preferred_column="state columns")
    assert profile["mode"] == "encoded", profile
    assert profile["area_names"] == ["A", "F", "N"], profile
    assert profile["rows"] == [
        ("taxon_a", "100"),
        ("taxon_f", "010"),
        ("taxon_af", "110"),
        ("taxon_n", "001"),
    ], profile

    coded = harness._make_coded_range_matrix(profile, source_matrix=source)
    assert coded.state_columns == ["A", "F", "N"]
    assert DECDatasetBuilder()._collect_area_names_and_rows(coded)[1] == profile["rows"]
    assert BioGeoBEARSDatasetBuilder()._dec_builder._collect_area_names_and_rows(source)[1] == profile["rows"]
    assert BioGeoBEARSDatasetBuilder()._dec_builder._collect_area_names_and_rows(coded)[1] == profile["rows"]
    assert BayAreaDatasetBuilder()._dec_builder._collect_area_names_and_rows(source)[1] == profile["rows"]
    assert BBMDatasetBuilder()._dec_builder._collect_area_names_and_rows(source)[1] == profile["rows"]

    tree = Tree("(taxon_a,(taxon_f,(taxon_af,taxon_n)));")
    expected = ["A", "F", "AF", "N"]
    assert DivaDatasetBuilder().build(tree, source).distributions == expected
    assert DivaDatasetBuilder().build(tree, coded).distributions == expected

    only_f_n = matrix(
        ["State"],
        [
            {"Name": "taxon_f", "State": "F"},
            {"Name": "taxon_n", "State": "N"},
        ],
    )
    assert DECDatasetBuilder()._collect_area_names_and_rows(only_f_n) == (
        ["F", "N"], [("taxon_f", "10"), ("taxon_n", "01")]
    )
    assert harness._detect_range_profile(only_f_n)["area_names"] == ["F", "N"]
    assert harness._detect_range_profile(only_f_n, preferred_column="State")["area_names"] == ["F", "N"]
    assert DivaDatasetBuilder().build(Tree("(taxon_f,taxon_n);"), only_f_n).distributions == ["F", "N"]
    assert BioGeoBEARSDatasetBuilder()._dec_builder._collect_area_names_and_rows(only_f_n)[1] == [
        ("taxon_f", "10"), ("taxon_n", "01")
    ]

    binary = matrix(
        ["A", "F"],
        [
            {"Name": "taxon_a", "A": "1", "F": "F"},
            {"Name": "taxon_f", "A": "0", "F": "1"},
        ],
    )
    assert DECDatasetBuilder()._collect_area_names_and_rows(binary)[1] == [
        ("taxon_a", "10"), ("taxon_f", "01")
    ]
    assert DivaDatasetBuilder().build(Tree("(taxon_a,taxon_f);"), binary).distributions == ["A", "F"]

    root = Path(__file__).resolve().parents[1]
    reader = CsvMatrixReader()
    public = reader.read(str(root / "examples/Psychotria/Trees_States/distribution.csv"))
    benchmark = reader.read(str(root / "data/benchmarks/psychotria/distribution.csv"))
    assert public.rows == benchmark.rows and public.state_columns == benchmark.state_columns
    psychotria = reader.read(str(root / "data/fixtures/range_input/psychotria_f_and_multiarea.csv"))
    psychotria_profile = harness._detect_range_profile(psychotria, preferred_column="State")
    assert psychotria_profile["mode"] == "encoded"
    assert dict(psychotria_profile["rows"])["P._greenwelliae_07_Kauai1"] == "00001"

    invalid = matrix(
        ["state columns"],
        [
            {"Name": "taxon_a", "state columns": "A"},
            {"Name": "taxon_bad", "state columns": "false"},
        ],
    )
    try:
        DECDatasetBuilder()._collect_area_names_and_rows(invalid)
    except ValueError as exc:
        assert "empty or invalid range" in str(exc), exc
        assert "DEC" not in str(exc) and "Lagrange" not in str(exc), exc
    else:
        raise AssertionError("The explicit false token must not become an area code")

    for builder in (
        BioGeoBEARSDatasetBuilder()._dec_builder,
        BayAreaDatasetBuilder()._dec_builder,
        BBMDatasetBuilder()._dec_builder,
    ):
        try:
            builder._collect_area_names_and_rows(invalid)
        except ValueError as exc:
            assert "DEC" not in str(exc) and "Lagrange" not in str(exc), exc
        else:
            raise AssertionError("An invalid encoded range was accepted")

    print("PASS: encoded F/N, binary F=false, and neutral errors across DEC, BGB, DIVA, BayArea, BBM")


if __name__ == "__main__":
    main()
