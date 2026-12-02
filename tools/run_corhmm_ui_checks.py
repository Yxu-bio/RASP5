"""Fast editor/state-contract checks, independent of native optimization."""
import argparse
import ast
import os
from pathlib import Path
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=False)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from PyQt5.QtGui import QFontDatabase, QFont
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QTabWidget, QMessageBox
    from PyQt5.QtTest import QTest
    font = QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(font)[0], 10))
    from domain.models.state_matrix import StateMatrix
    from domain.models.corhmm_config import CorHMMConfig
    from gui.dialogs.corhmm_config_dialog import CorHMMConfigDialog
    matrix = StateMatrix(ids=list("abcd"), taxa_names=list("abcd"), state_columns=["X", "Y"],
        rows=[dict(Name=n, X=x, Y=y) for n,x,y in
              zip("abcd", ["F", "F", "T", "T"], ["low", "high", "low", "high"])], source_path="")
    rates = [[0,1,2,0], [1,0,0,2], [2,0,0,1], [0,2,1,0]]
    cfg = CorHMMConfig(["X", "Y"], "X", selected_traits=["X", "Y"],
        dependence="custom", rate_matrix=rates, root_prior="custom", root_weights=[.25]*4,
        starts=1, node_method="none", fixed_rates=[.1,.2], fixed_nodes=[dict(taxa=["a","b"],state=1)])
    dialog = CorHMMConfigDialog(matrix.state_columns, cfg, matrix=matrix)
    assert dialog._collect_config() == cfg
    assert dialog.rate_table.horizontalHeaderItem(0).text() == "1"
    assert dialog.rate_table.horizontalHeaderItem(0).toolTip().startswith("1:")
    dialog.show()
    tabs = dialog.findChild(QTabWidget)
    assert not dialog.ascertainment.isEnabled() and tabs.isTabEnabled(2)
    for i in range(tabs.count()):
        tabs.setCurrentIndex(i)
        QTest.qWait(30)
        assert dialog.grab().save(str(work / ("tab-%d.png" % i)))
    dialog.traits.item(1).setCheckState(Qt.Unchecked)
    try:
        dialog._collect_config()
    except ValueError as exc:
        assert "state definition changed" in str(exc)
    else:
        raise AssertionError("Stale constraints accepted")
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        dialog.refresh_states()
    assert dialog.rate_table.rowCount() == 2
    assert dialog.node_table.rowCount() == 0
    dialog.controls["node_method"].setCurrentIndex(dialog.controls["node_method"].findData("marginal"))
    assert not tabs.isTabEnabled(2)
    assert all(not w.text() for w in dialog.vectors.values())
    invalid = [dict(dependence="custom", rate_matrix=[[0,2],[2,0]]),
               dict(dependence="custom", rate_matrix=[[1,1],[1,0]]),
               dict(root_prior="custom", root_weights=[.1,.1]),
               dict(fixed_rates=[.1], initial_rates=[.2], starts=1),
               dict(dependence="independent", rate_categories=2)]
    for values in invalid:
        try:
            CorHMMConfig(["X"], "X", **values).validate()
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid configuration accepted: " + str(values))
    paths = ["domain/models/corhmm_config.py", "application/services/corhmm_dataset.py",
        "application/services/corhmm_analysis_service.py", "application/services/corhmm_history_service.py",
        "infrastructure/corhmm/history_reader.py", "gui/dialogs/corhmm_config_dialog.py",
        "application/services/result_table_service.py", "application/services/result_schema_adapter.py",
        "gui/corhmm.py", "gui/dialogs/analysis_parameter_editor.py", "gui/main_window.py",
        "tools/run_corhmm_expanded_checks.py", "tools/run_corhmm_history_checks.py"]
    for path in paths:
        ast.parse((root / path).read_text(encoding="utf-8-sig"), filename=path)
    dialog.close()
    dialog.deleteLater()
    QTest.qWait(50)
    print("PASS: editor round trip, state-order reset, invalid constraints, 13 Python syntax checks", flush=True)


if __name__ == "__main__":
    main()
