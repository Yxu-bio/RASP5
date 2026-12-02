"""Use the user's actual Primates inputs without modifying the original project."""
import argparse
import csv
from dataclasses import replace
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use a dedicated D: test directory.")
    runtime = work / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from infrastructure.tree.tree_reader import TreeReader
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from application.services.phytools_analysis_service import PhytoolsAnalysisService
    from application.services.dtt_analysis_service import DTTAnalysisService as Service
    from gui.dialogs.dtt_result_dialog import DTTResultDialog
    from PyQt5.QtTest import QTest
    app = boot.build_qt_application()
    project = root / "Projects/New Project"
    before = {str(path.relative_to(project)): Service.sha256(path)
              for path in project.rglob("*") if path.is_file()}
    old = Service.read(project / "runs/run_20261008_152128_cf46e0d3/dtt_result.json")
    tree = Tree(TreeReader().read_tree(str(project / "data/trees/Primates.tree")), format=1)
    matrix = CsvMatrixReader().read(str(project / "data/traits/characters.csv"))
    runner = PhytoolsAnalysisService(rscript_path=root / "engines/R/bin/Rscript.exe",
        site_library_path=root / "engines/R/site-library", work_root=work / "unused").runner
    service = Service(runner, work / "runs")
    results = []
    for name, config in (("same_saved_weights", old.config),
                         ("corrected_proximity", replace(old.config, split_method="gradual_corrected"))):
        result = service.analyze(tree=tree, matrix=matrix, config=config, run_name=name)
        restored = service.read(Path(result.run_directory) / "dtt_result.json")
        assert restored.rows == result.rows
        with (Path(result.run_directory) / "figures/plotted_points.tsv").open(encoding="utf-8", newline="") as stream:
            points = list(csv.DictReader(stream, delimiter="\t"))
        assert len(points) == 42 and len({p["taxon"] for p in points}) == 42
        assert all("selected_node" not in p for p in points)
        expected_ages = service.lineage_time_window(tree, config.scope_taxa, config.youngest_tip_age)["tip_ages"]
        assert all(abs(float(p["age"]) - expected_ages[p["taxon"]]) < 1e-12 for p in points)
        if name == "same_saved_weights":
            assert result.rows == old.rows
            for new, original in zip(result.per_tree, old.per_tree):
                for key in ("replicates", "points"):
                    assert (Path(result.run_directory) / new[key]).read_bytes() == (
                        Path(old.run_directory) / original[key]).read_bytes()
        else:
            assert result.method["split_weights"] == "endpoint_proximity"
            assert result.rows != old.rows
        dialog = DTTResultDialog(restored)
        dialog.show()
        QTest.qWait(150)
        assert dialog.grab().save(str(work / (name + "_window.png")))
        dialog.close()
        results.append({"run": name, "points": len(points), "config": config.to_preset_dict(),
                        "tip_ages_match_unmodified_tree": True,
                        "maximum_tip_age": max(float(p["age"]) for p in points), "method": result.method})
        print("PASS: " + name + ": 42 observed species once, native R, saved/reopened", flush=True)
    after = {str(path.relative_to(project)): Service.sha256(path)
             for path in project.rglob("*") if path.is_file()}
    assert before == after
    Service.write_json(work / "report.json", {"checks": [
        "Actual Primates tree/matrix: 42 observed taxa only",
        "Display-only change: every saved variance summary and native draw unchanged",
        "Explicit proximity method changes numerical results and is persisted",
        "Corrected and original modes reopen with verified figures",
        "Original project remains byte-identical"], "results": results})
    app.quit()


if __name__ == "__main__":
    main()
