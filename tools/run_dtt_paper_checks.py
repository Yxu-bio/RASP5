"""Native two-tree DTT smoke check with published skull-length observations."""
import argparse
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace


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
    from application.services.dtt_analysis_service import DTTAnalysisService
    from domain.models.dtt_config import DTTConfig
    from gui.dialogs.dtt_result_dialog import DTTResultDialog
    from PyQt5.QtCore import QCoreApplication, QEvent
    from PyQt5.QtTest import QTest
    app = boot.build_qt_application()
    trees = [Tree(TreeReader().read_tree(str(work / ("tree_%d.nex" % index))), format=1) for index in (1, 2)]
    matrix = CsvMatrixReader().read(str(work / "observed_skull_length.csv"))
    groups = [{"name": "Basal clade %d" % index, "taxa": node.get_leaf_names()}
              for index, node in enumerate(trees[0].children, 1) if len(node.get_leaf_names()) > 1]
    service = DTTAnalysisService(PhytoolsAnalysisService(rscript_path=root / "engines/R/bin/Rscript.exe",
        site_library_path=root / "engines/R/site-library", work_root=work / "unused").runner, work / "runs")
    config = DTTConfig(trait_column="Skull length (mm)", transform="log10", time_unit="Ma",
        youngest_tip_age=273.01, oldest_slice=410, youngest_slice=280, time_step=10,
        bootstrap_count=2, seed=37, threads=2, dated_tree_confirmed=True, groups=groups)
    result = service.analyze(tree=trees[0], matrix=matrix, config=config,
        tree_entries=[SimpleNamespace(parsed_tree=t) for t in trees], run_name="published_two_trees",
        progress_callback=lambda done, total, msg: print("%d/%d %s" % (done, total, msg), flush=True))
    assert result.input_tree_count == 2 and len(trees[0].get_leaf_names()) == 338
    assert all(row["tree_count"] == 2 for row in result.rows)
    directory = Path(result.run_directory)
    restored = service.read(directory / "dtt_result.json")
    assert restored.rows == result.rows
    window = DTTResultDialog(restored)
    window.show()
    QTest.qWait(250)
    assert window.grab().save(str(work / "published_dtt_window.png"))
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    report = {"status": "passed", "taxa_per_tree": 338, "trees": 2,
        "time_slices": len(result.rows), "replicates": sum(r["replicate_count"] for r in result.rows),
        "config": config.to_preset_dict(), "method": result.method,
        "note": "Smoke test of published raw SL(mm), not a reproduction of the authors' corrected CSL figure. Two bootstrap repeats per rarefaction size, two dated trees."}
    service.write_json(work / "report.json", report)
    print("PASS: native published-data DTT, exact decomposition, saved/reopened figures: %s" % report["replicates"])


if __name__ == "__main__":
    main()
