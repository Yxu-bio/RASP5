"""Run existing GUI suites with all generated data redirected to --workdir."""
import argparse
import os
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    for name in ("runtime", "runs", "workspace"):
        (work / name).mkdir(parents=True, exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["RASP5_DATA_HOME"] = str(work / "runtime")
    os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    from PyQt5.QtCore import QSettings
    from PyQt5.QtWidgets import QApplication
    from gui import file_dialog_paths
    from tools import run_gui_audit_regression_checks as previous
    from tools import run_project_workspace_checks as workspace
    from tools import run_window_behavior_checks as windows

    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with patch.object(file_dialog_paths, "_settings", side_effect=lambda:
                      QSettings(str(work / "file_dialogs.ini"), QSettings.IniFormat)):
        with patch.object(sys, "argv", ["previous", "--workdir", str(work / "F01_F05"), "--visible"]):
            previous.main()
        windows.main()

        # The existing workspace suite includes a real DEC worker and 1534-tip previews.
        data_root = work / "data/benchmarks"
        shutil.copytree(ROOT / "data/benchmarks/psychotria", data_root / "psychotria")
        dore = data_root / "dore_ponerinae"
        (dore / "final_inputs").mkdir(parents=True)
        for relative in ("taxa_bioregions_7areas_matrix.csv", "final_inputs/Ponerinae_phylogeny_MCC_1534t.tree"):
            shutil.copy2(ROOT / "data/benchmarks/dore_ponerinae" / relative, dore / relative)
        with patch.object(workspace, "ROOT", work), \
             patch.object(workspace, "DATA", data_root / "psychotria"), \
             patch.object(workspace, "ARTIFACTS", work / "workspace"):
            workspace.main()
    print("Extended GUI suites passed: F01-F05, window behavior, real DEC/project workflow.", flush=True)


if __name__ == "__main__":
    main()
