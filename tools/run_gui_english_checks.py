"""English UI and Unicode-data regression checks; all artifacts use --workdir."""
import argparse
import ast
import json
import os
import re
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'infrastructure/tree/backend/ete3_vendor'))
HAN = re.compile('[\u3400-\u9fff]')
LEGACY = {'<\u5185\u90e8\u8282\u70b9>', '\u65e0\u4e8b\u4ef6\u6458\u8981', '\u4e0d\u9002\u7528'}


def check_literals():
    checked = 0
    for folder in ('gui', 'app', 'application', 'domain', 'infrastructure'):
        for path in (ROOT / folder).rglob('*.py'):
            if 'ete3_vendor' in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding='utf-8-sig'))
            docs = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Str):
                        docs.add(id(node.body[0].value))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Str) or id(node) in docs or not HAN.search(node.s):
                    continue
                assert path.name in ('node_info_panel.py', 'result_view_window.py') and node.s in LEGACY, (str(path), node.lineno, node.s)
            checked += 1
    return checked


def check_non_ui_structure(baseline):
    class MaskText(ast.NodeTransformer):
        def visit_Str(self, node):
            return ast.copy_location(ast.Str(s='<text>'), node)

    count = 0
    for folder in ('application', 'domain', 'infrastructure', 'app'):
        for path in (ROOT / folder).rglob('*.py'):
            if 'ete3_vendor' in path.parts:
                continue
            original = baseline / path.relative_to(ROOT)
            before, after = original.read_text(encoding='utf-8-sig'), path.read_text(encoding='utf-8-sig')
            if before == after:
                continue
            assert ast.dump(MaskText().visit(ast.parse(before))) == ast.dump(MaskText().visit(ast.parse(after))), str(path)
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workdir', type=Path, required=True)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--source-project', type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    for folder in ('runtime', 'screenshots', 'inputs'):
        (work / folder).mkdir(parents=True, exist_ok=True)
    os.environ['QT_QPA_PLATFORM'] = 'windows'
    os.environ['RASP5_DATA_HOME'] = str(work / 'runtime')
    os.environ['TEMP'] = os.environ['TMP'] = str(work / 'runtime')
    from PyQt5.QtCore import QSettings
    from PyQt5.QtGui import QTextDocument
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QAction, QAbstractButton, QComboBox, QDialog, QGroupBox, QLabel, QMessageBox, QTabWidget, QTableWidget, QVBoxLayout, QWidget
    from app.bootstrap import ApplicationBootstrap
    from gui import file_dialog_paths
    from gui.main_window import MainWindow
    from gui.widgets.tree_collection_info_panel import TreeCollectionInfoPanel
    from gui.dialogs.project_import_dialog import ProjectImportDialog
    from gui.dialogs.dec_config_dialog import DECConfigDialog
    from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog
    from gui.dialogs.sdiva_config_dialog import SDivaConfigDialog
    from gui.dialogs.bayarea_config_dialog import BayAreaConfigDialog
    from gui.dialogs.bbm_config_dialog import BBMConfigDialog
    from gui.dialogs.bayestraits_config_dialog import BayesTraitsConfigDialog
    from domain.models.biogeobears_model_test_result import BioGeoBEARSModelTestResult, BioGeoBEARSModelTestRow
    from infrastructure.tree.tree_reader import TreeReader

    report = {'source_files_checked': check_literals(), 'screenshots': []}
    if args.baseline:
        report['non_ui_files_with_text_only_changes'] = check_non_ui_structure(args.baseline)
    app = ApplicationBootstrap().build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    def shot(widget, name):
        QTest.qWait(160)
        path = work / 'screenshots' / (name + '.png')
        assert widget.grab().save(str(path))
        report['screenshots'].append(str(path))

    def english_controls(widget):
        texts = [widget.windowTitle()]
        for child in widget.findChildren(QWidget):
            if isinstance(child, (QLabel, QAbstractButton)):
                texts.append(child.text())
            if isinstance(child, QGroupBox):
                texts.append(child.title())
            if isinstance(child, QComboBox):
                texts.extend(child.itemText(i) for i in range(child.count()))
            if isinstance(child, QTabWidget):
                texts.extend(child.tabText(i) for i in range(child.count()))
            if isinstance(child, QTableWidget):
                texts.extend(child.horizontalHeaderItem(i).text() for i in range(child.columnCount()) if child.horizontalHeaderItem(i))
        texts.extend(action.text() for action in widget.findChildren(QAction))
        assert not [text for text in texts if HAN.search(text)], [text for text in texts if HAN.search(text)]

    with patch.object(file_dialog_paths, '_settings', side_effect=lambda: QSettings(str(work / 'settings.ini'), QSettings.IniFormat)):
        host = MainWindow()
        host.resize(1280, 800)
        host.show()
        english_controls(host)
        assert host.progress_panel.label.text() == 'Idle'
        shot(host, 'main_empty')

        plan = SimpleNamespace(consensus_tree_candidates=[], tree_collection_candidates=[], matrix_candidates=[])
        dialogs = [ProjectImportDialog(plan), TreeCollectionInfoPanel(), DECConfigDialog(['A', 'B']),
                   SBGBConfigDialog(['A', 'B']), SDivaConfigDialog(['A', 'B'], show_fossils=False, title='DIVA'),
                   BayAreaConfigDialog(['A', 'B']), BBMConfigDialog(['A', 'B'], []), BayesTraitsConfigDialog(['Trait'], [])]
        for dialog in dialogs:
            dialog.show()
            english_controls(dialog)
            shot(dialog, type(dialog).__name__)
            dialog.close()

        # Synthetic rows exercise translated comparison text, not an engine benchmark.
        comparison = BioGeoBEARSModelTestResult(rows=[
            BioGeoBEARSModelTestRow('DEC', 'DEC', success=True, log_likelihood=-30, num_params=2, aic=64, aicc=65, delta_aic=0, delta_aicc=0, weight=0.9),
            BioGeoBEARSModelTestRow('DEC+J', 'DEC+J', success=False, error_message='Test engine failure.')],
            best_model_name='DEC', best_display_name='DEC', effective_model_count=1, failed_model_count=1)
        comparison_window = QDialog()
        comparison_window.setWindowTitle('BioGeoBEARS Model Comparison')
        layout = QVBoxLayout(comparison_window)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        for title, builder in [('Overview', host._build_bgb_model_test_overview_tab), ('Model Comparison', host._build_bgb_model_test_table_tab),
                               ('Model Guide', host._build_bgb_model_test_explain_tab), ('Diagnostics', host._build_bgb_model_test_diagnostics_tab)]:
            tabs.addTab(builder(comparison), title)
        comparison_window.resize(1000, 720)
        comparison_window.show()
        english_controls(comparison_window)
        guide_text = []
        for label in tabs.widget(2).findChildren(QLabel):
            document = QTextDocument()
            document.setHtml(label.text())
            guide_text.append(document.toPlainText())
        assert '2 < \u0394 \u2264 4: moderate support.' in guide_text
        assert '4 < \u0394 \u2264 10: weak support.' in guide_text
        for index in range(tabs.count()):
            tabs.setCurrentIndex(index)
            shot(comparison_window, 'comparison_%s' % index)
        comparison_window.close()

        shutil.copytree(str(args.source_project), str(work / 'project'))
        project = host.project_service.open(work / 'project')
        host._set_current_project(project, restore=False)
        run = next(item for item in project.runs if item.method == 'DEC')
        host.project_explorer.select_run(run.run_id)
        host.project_explorer.open_button.click()
        result = host.current_result_window
        result.resize(1280, 800)
        result.splitter.setSizes([860, 420])
        result.node_info_panel.top_tabs.setCurrentIndex(0)
        result.node_info_panel.list_table.setCurrentCell(0, 0)
        QTest.qWait(200)
        for index in range(result.node_info_panel.top_tabs.count()):
            result.node_info_panel.top_tabs.setCurrentIndex(index)
            shot(result, 'result_tab_%s' % index)
        english_controls(result)
        assert 'Proportion (%)' in [result.node_info_panel.legend_table.horizontalHeaderItem(i).text() for i in range(result.node_info_panel.legend_table.columnCount())]
        result.resize(1000, 700)
        shot(result, 'result_small')
        result.showMaximized()
        shot(result, 'result_maximized')

        # User text is not translated, even if it contains Chinese words used by old UI text.
        name = '\u6d4b\u8bd5\u7269\u79cd_\u5b8c\u6210'
        result.node_info_panel.show_basic_node_info({'name': name, 'clade_signature': name})
        assert name in result.node_info_panel.selected_node_title.text()
        result._display_payload_only({'name': '<\u5185\u90e8\u8282\u70b9>', 'clade_signature': 'A|B'})
        assert not HAN.search(result.statusBar().currentMessage())
        assert not HAN.search(result.node_info_panel.selected_node_title.text())
        result.close()

        empty_tree = work / 'inputs' / '\u7a7a\u6811.tree'
        empty_tree.write_text('', encoding='utf-8')
        reader = TreeReader()
        try:
            reader.read_newick(str(empty_tree))
        except ValueError as error:
            assert str(error) == 'The tree file is empty.'
            warning = QMessageBox(QMessageBox.Warning, 'Tree Import Failed', str(error), QMessageBox.Ok, host)
            warning.show()
            english_controls(warning)
            shot(warning, 'empty_tree_warning')
            warning.accept()
        else:
            raise AssertionError('Empty tree was accepted')
        host.close()
    report['checks'] = 'English application controls, comparison pages, real DEC node legend and result tabs, error text, legacy node marker and unchanged Unicode user text passed.'
    (work / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'screenshots'}, indent=2))


if __name__ == '__main__':
    main()
