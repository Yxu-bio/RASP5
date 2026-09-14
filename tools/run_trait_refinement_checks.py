"""Native GUI checks for trait purpose, result interpretation and real saved outputs."""
import argparse
from copy import deepcopy
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import traceback
from uuid import uuid4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = args.workdir.resolve()
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    b = ApplicationBootstrap()
    b.inject_conda_dll_paths()
    b.inject_vendor_packages()
    from PyQt5.QtCore import QPoint, QPointF, Qt, QTimer
    from PyQt5.QtGui import QWheelEvent
    from PyQt5.QtWidgets import QApplication, QTableWidget
    from PyQt5.QtTest import QTest
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = b.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
    from gui.dialogs.phytools_config_dialog import PhytoolsConfigDialog
    from gui.dialogs.bayestraits_config_dialog import BayesTraitsConfigDialog
    from gui.dialogs.trait_model_statistics_dialog import TraitModelStatisticsDialog
    from gui.widgets.analysis_result_summary import AnalysisResultSummary
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from application.services.result_table_service import ResultTableService
    from domain.models.phytools_config import PHYTOOLS_CONTINUOUS_METHODS, PHYTOOLS_DISCRETE_METHODS, PhytoolsConfig
    from domain.models.bayestraits_config import BayesTraitsConfig
    from domain.models.trait_model_result import TraitModelResult
    owned, checks = [], []

    def passed(text):
        checks.append(text)
        print("PASS: " + text, flush=True)
        (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")

    def capture(widget, name):
        widget.show()
        QTest.qWait(100)
        assert widget.grab().save(str(work / (name + ".png")))

    def label_fits(label):
        needed = label.heightForWidth(label.width())
        assert label.height() >= needed, (label.text(), label.size(), needed)

    def exercise():
        host = MainWindow()
        owned.append(host)
        project = host.project_service.create(work / ("project_" + uuid4().hex[:8]))
        host._set_current_project(project, restore=False)
        dialog = ProjectAnalysisInputsDialog(host, method="phytools")
        owned.append(dialog)
        dialog.show()
        for method in dialog.TRAIT_PURPOSES:
            dialog.method_combo.setCurrentText(method)
            QTest.qWait(30)
            assert dialog.method_note.isVisible() and dialog.method_note.text()
            assert dialog._matrix_role == "trait_dataset"
            assert dialog.tree_set_row.isVisible() == method.startswith("S-")
            label_fits(dialog.method_note)
        capture(dialog, "analysis_purpose")
        dialog.method_combo.setCurrentText("DEC")
        assert dialog.method_note.isHidden()
        dialog.close()
        passed("Trait method purpose updates without changing method keys, input types or tree-set requirements")

        columns = ["Value", "Sociality"]
        for title, keys in (("phytools", list(PHYTOOLS_CONTINUOUS_METHODS)), ("ape", list(PHYTOOLS_DISCRETE_METHODS)),
                            ("S-phytools", ["FASTANC", "FASTANC_CI"]), ("S-ape", list(PHYTOOLS_DISCRETE_METHODS))):
            cfg = PhytoolsConfig(columns)
            original = asdict(cfg)
            d = PhytoolsConfigDialog(columns, config=cfg, title=title, method_keys=keys,
                                    show_threads=title.startswith("S-"))
            owned.append(d)
            d.show()
            assert d.threads_spin.isVisible() == title.startswith("S-")
            for method in keys:
                d._set_combo_data(d.method_combo, method)
                QTest.qWait(40)
                assert d.result_note.text()
                label_fits(d.result_note)
                assert d.bayes_iterations_spin.isVisible() == (method == "ANC_BAYES")
                assert d.experimental_note.isVisible() == method.startswith("ANC_ML")
                if title == "S-phytools":
                    assert "not a pooled posterior" in d.result_note.text()
            assert asdict(cfg) == original
            capture(d, title + "_config")
            if title == "phytools":
                d._set_combo_data(d.method_combo, "ANC_BAYES")
                d.resize(460, 350)
                QTest.qWait(100)
                label_fits(d.result_note)
                bar = d._model_scroll.verticalScrollBar()
                assert bar.maximum() > 0
                assert d._model_scroll.horizontalScrollBar().maximum() == 0
                for control in (d.method_combo, d.bayes_iterations_spin):
                    control.clearFocus()
                    before = d._collect_config()
                    bar.setValue(0)
                    point = control.rect().center()
                    event = QWheelEvent(QPointF(point), QPointF(control.mapToGlobal(point)),
                                        QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier,
                                        Qt.NoScrollPhase, False)
                    QApplication.sendEvent(control, event)
                    assert asdict(d._collect_config()) == asdict(before)
                    assert bar.value() > 0
                bar.setValue(0)
                capture(d, "phytools_mcmc_small")
            d.close()
        passed("Continuous, discrete, Bayesian, experimental and tree-set explanations follow the selected method; defaults unchanged")

        cfg = BayesTraitsConfig.default_for_columns(columns, ["3"])
        original = asdict(cfg)
        d = BayesTraitsConfigDialog(columns, [{"display_node_id": "3", "clade_key": "a|b"}], config=cfg)
        owned.append(d)
        d.show()
        assert "selected nodes" in d.result_note.text()
        d._set_combo_data(d.model_combo, "CONTINUOUS_RANDOM_WALK")
        assert "Model-level statistics only" in d.result_note.text()
        d._set_combo_data(d.output_mode_combo, "INTERNAL_NODES")
        assert d.analysis_combo.currentData() == "MCMC" and not d.analysis_combo.isEnabled()
        assert "model-building Alpha" in d.result_note.text() and d.analysis_combo.toolTip()
        capture(d, "bayes_node_validation_note")
        d._set_combo_data(d.model_combo, "INDEPENDENT_CONTRAST_CORRELATION")
        assert "Model-level statistics only" in d.result_note.text() and "model-building Alpha" not in d.result_note.text()
        d._set_combo_data(d.model_combo, "FAT_TAIL")
        assert not d.analysis_combo.isEnabled() and "MCMC only" in d.analysis_combo.toolTip()
        assert asdict(cfg) == original
        d.close()
        passed("BayesTraits outputs and forced-MCMC explanation update without changing stored settings")

        service = ResultTableService()
        widget = AnalysisResultSummary()
        widget.resize(1000, 620)
        owned.append(widget)
        for name in ("fastanc_ci", "s_fastanc_ci", "ace_er", "s_ace_er", "bayes_chain_1"):
            result = TraitResultSnapshotService().read(args.case / (name + ".json"), reference_tree=None, project_root=args.case)
            before = deepcopy([asdict(n) for n in result.node_results.values()])
            data = service.from_result(result, trait=True)
            widget._show_data(data)
            if name == "s_fastanc_ci":
                table = data["tables"][0]
                assert table["headers"][-2:] == ["Trees with clade", "Successful trees"]
                assert all(0 < row[-2] <= row[-1] == 3 for row in table["rows"])
                assert "not a pooled posterior" in table["note"]
            if name == "bayes_chain_1":
                note = data["tables"][0]["note"]
                if result.metadata.get("continuous_asr_root_source") == "model_build_alpha":
                    assert "Root: model-building Alpha" in note
                else:
                    assert "predates the root-sampling fix" in note
            capture(widget, name + "_result")
            assert before == [asdict(n) for n in result.node_results.values()]
        passed("Real 42-tip and three-tree results show values, interval meaning and clade counts without changing results")

        for mode in ("ML", "MCMC"):
            result = TraitModelResult(reference_tree=None)
            result.model_statistics = {"analysis_method": mode, "sample_count": 100,
                "trait_columns": ["Value"], "numeric_summaries": {
                "Alpha": {"mean": 1.2, "min": 0.8, "max": 2.0, "n": 100},
                "Iteration": {"mean": 1000, "n": 100}}}
            before = deepcopy(result.model_statistics)
            d = TraitModelStatisticsDialog(result)
            owned.append(d)
            capture(d, mode + "_statistics")
            assert "Logged rows: 100" in d._summary_text()
            label_fits(d.interpretation_note)
            note = d.interpretation_note.text()
            assert "not 95% intervals" in note
            assert ("not effective sample sizes" in note) == (mode == "MCMC")
            table = d.findChild(QTableWidget)
            assert table.horizontalHeaderItem(4).text() == "Logged rows"
            summary = service.from_result(result)["tables"][0]
            assert len(summary["rows"]) == 1 and summary["note"] == note
            assert result.model_statistics == before
            result.model_statistics.pop("sample_count")
            assert "Logged rows: Not reported" in d._summary_text()
            result.model_statistics["sample_count"] = 0
            assert "Logged rows: 0" in d._summary_text()
            result.model_statistics = before
            d.close()
        passed("ML log summaries and MCMC samples are distinguished; extrema are not labelled as intervals or ESS")
        for w in owned:
            w.close()
            w.deleteLater()
        (work / "report.json").write_text(json.dumps({"checks": checks, "scale": args.scale,
            "completed": True}, indent=2), encoding="utf-8")
        QTimer.singleShot(100, app.quit)

    def fatal(kind, value, tb):
        text = "".join(traceback.format_exception(kind, value, tb))
        (work / "failure.txt").write_text(text, encoding="utf-8")
        print(text, flush=True)
        os._exit(80)

    sys.excepthook = fatal
    QTimer.singleShot(0, exercise)
    app.exec_()


if __name__ == "__main__":
    main()
