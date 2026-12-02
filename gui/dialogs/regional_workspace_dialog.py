"""One regional research workspace over the existing project objects and workers."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                            QPushButton, QStackedWidget, QVBoxLayout, QWidget)
from gui.presentation import button_style, heading_font


class RegionalWorkspaceDialog(QDialog):
    def __init__(self, controller):
        super().__init__(controller.window)
        self.controller = controller
        self.setWindowTitle('Regional Assembly')
        self.resize(1040, 700)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMinMaxButtonsHint)
        outer = QVBoxLayout(self)
        self.project_label = QLabel()
        self.project_label.setFont(heading_font())
        outer.addWidget(self.project_label)
        self.status = QLabel()
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        self.steps = QListWidget()
        self.steps.setMaximumWidth(245)
        self.steps.addItems(['1  Study data', '2  Assembly history', '3  Statistical tests', '4  Geographic associations'])
        self.pages = QStackedWidget()
        body.addWidget(self.steps)
        body.addWidget(self.pages, 1)
        self.steps.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.buttons = []
        data = self.page('Multi-clade regional study',
            'Shared regions and Ma time units; non-overlapping clades. Alternative trees belong to the same clade, not additional clades.')
        self.inventory = QLabel()
        self.inventory.setWordWrap(True)
        data.addWidget(self.inventory)
        self.command(data, 'Import trees and distribution matrices...', controller.window.import_data_files, 'Upload')
        self.command(data, 'Build histories from trees and matrices...', lambda: controller.run_extended('batch'), 'Play')
        self.command(data, 'Assemble existing complete histories...', lambda: controller.run(source_mode='histories'), 'Network')
        self.command(data, 'Analyze a dated event catalogue...', lambda: controller.run(source_mode='dated_events'), 'Table2')
        data.addStretch()
        history = self.page('Assembly through time',
            'Local resident-lineage gain, immigration and outgoing contributions are separate quantities. Resident-lineage counts and exposure-normalized frequencies require complete histories.')
        self.results = QListWidget()
        self.results.setAccessibleName('Saved regional assembly analyses')
        self.results.itemActivated.connect(self.open_result)
        self.results.currentItemChanged.connect(self._select_result)
        history.addWidget(self.results, 1)
        self.open_button = self.command(history, 'Open selected assembly result', self.open_result, 'FolderOpen')
        self.command(history, 'New assembly analysis...', lambda: controller.run(), 'Play')
        tests = self.page('Are events concentrated in particular periods?',
            'The node-randomization test compares node-mapped events against all eligible internal nodes on their original clade trees. It is not a general significance test for every assembly curve; branch events are not eligible node events.')
        factors = self.page('Which geographic factors are associated with regional differences?',
            'The R-INLA models use clade-region observations, migration contributions, geographic covariates and probability-weighted lineage time. Associations do not establish causal drivers; resident counts are not lineage-time exposure.')
        self.source_combos = []
        for pane, kind, command in ((tests, 'node_randomization', 'Configure node-randomization test...'),
                                    (factors, 'geographic_predictors', 'Configure geographic association model...')):
            pane.addWidget(QLabel('Related assembly analysis'))
            combo = QComboBox()
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(20)
            pane.addWidget(combo)
            self.source_combos.append(combo)
            self.command(pane, command, lambda checked=False, k=kind, c=combo:
                         controller.run_extended(k, source_object_id=c.currentData()), 'Play')
            pane.addWidget(QLabel('Saved tests' if kind == 'node_randomization' else 'Saved geographic models'))
            result_list = QListWidget()
            result_list.itemActivated.connect(self.open_study)
            pane.addWidget(result_list, 1)
            setattr(self, kind + '_results', result_list)
        self.steps.setCurrentRow(0)
        self.refresh()

    def page(self, title, definition):
        page = QWidget()
        layout = QVBoxLayout(page)
        heading = QLabel(title)
        heading.setWordWrap(True)
        heading.setFont(heading_font())
        layout.addWidget(heading)
        note = QLabel(definition)
        note.setWordWrap(True)
        layout.addWidget(note)
        self.pages.addWidget(page)
        return layout

    def command(self, layout, text, callback, symbol):
        button = QPushButton(text)
        button_style(button, symbol)
        button.clicked.connect(callback)
        layout.addWidget(button, 0, Qt.AlignLeft)
        self.buttons.append(button)
        return button

    def refresh(self):
        host = self.controller.window
        project = host.current_project
        self.project_label.setText(project.name if project else 'No project open')
        objects = list(project.objects) if project else []
        completed = [obj for obj in objects if project.run_by_id(obj.generated_by_run_id) and project.run_by_id(obj.generated_by_run_id).status == 'completed']
        histories = [obj for obj in completed if obj.object_type in ('biogeo_rs_bsm', 'bsm_event_set')]
        assemblies = [obj for obj in completed if obj.object_type == 'regional_assembly_result']
        self.inventory.setText('%s trees | %s distribution matrices | %s completed history pools' % (
            sum(obj.object_type == 'tree' for obj in objects), sum(obj.object_type == 'range_matrix' for obj in objects), len(histories)))
        busy = host._project_reconstruction_running()
        self.status.setText('Analysis in progress' if busy else '%s assembly results | No analysis running' % len(assemblies))
        for button in self.buttons:
            button.setEnabled(bool(project) and not busy)
        selected = self.results.currentItem().data(Qt.UserRole) if self.results.currentItem() else None
        self.results.clear()
        for obj in assemblies:
            run = project.run_by_id(obj.generated_by_run_id)
            entry = QListWidgetItem(host.project_explorer.run_label(run) + '\n' + str(obj.metadata.get('mode', '')) + ' | ' + run.started_at[:16])
            entry.setData(Qt.UserRole, obj.object_id)
            self.results.addItem(entry)
            if obj.object_id == selected:
                self.results.setCurrentItem(entry)
        for combo in self.source_combos:
            old = combo.currentData()
            combo.clear()
            combo.addItem('Independent supplied study tables', None)
            for obj in assemblies:
                combo.addItem(host.project_explorer.run_label(project.run_by_id(obj.generated_by_run_id)), obj.object_id)
            combo.setCurrentIndex(max(0, combo.findData(old or selected)))
        for kind in ('node_randomization', 'geographic_predictors'):
            listing = getattr(self, kind + '_results')
            listing.clear()
            for obj in completed:
                if obj.object_type == 'regional_study_result' and obj.metadata.get('mode') == kind:
                    entry = QListWidgetItem(host.project_explorer.run_label(project.run_by_id(obj.generated_by_run_id)))
                    entry.setData(Qt.UserRole, obj.object_id)
                    listing.addItem(entry)
        self.open_button.setEnabled(not busy and self.results.currentItem() is not None)

    def _select_result(self, item, *_):
        self.open_button.setEnabled(item is not None and not self.controller.window._project_reconstruction_running())
        if item:
            for combo in self.source_combos:
                combo.setCurrentIndex(max(0, combo.findData(item.data(Qt.UserRole))))

    def open_result(self, *_):
        self.open_study(self.results.currentItem())

    def open_study(self, item):
        host = self.controller.window
        if item is not None and not host._project_reconstruction_running():
            source = host.current_project.object_by_id(item.data(Qt.UserRole))
            if source:
                self.controller.open_saved(source)
