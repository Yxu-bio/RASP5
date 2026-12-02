"""Select a scientific quantity independently from its temporal summary."""
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel
from domain.models.regional_analysis_definition import QUESTIONS, SUMMARIES, metric_definition


class RegionalMeasureSelector(QWidget):
    def __init__(self, viewer):
        super().__init__(viewer)
        self.viewer = viewer
        self._updating = False
        self.definitions = [metric_definition(viewer.metric.itemData(i), viewer.result['config']['mode'], viewer.result['config'].get('smoothing_bins'))
                            for i in range(viewer.metric.count())]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.question, self.quantity, self.summary = QComboBox(), QComboBox(), QComboBox()
        for control in (self.question, self.quantity, self.summary):
            control.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            control.setMinimumContentsLength(14)
        questions = {d['question'] for d in self.definitions}
        for key, label in QUESTIONS:
            if key in questions:
                if not viewer.history_view and key == 'diagnostics':
                    label = 'Which event directions are unresolved?'
                self.question.addItem(label, key)
        row = QHBoxLayout()
        row.addWidget(QLabel('Question'))
        row.addWidget(self.question, 1)
        layout.addLayout(row)
        self.question_row = row
        self.options = QWidget()
        row = QHBoxLayout(self.options)
        self.options_row = row
        row.setContentsMargins(0, 0, 0, 0)
        self.option_labels = []
        for label, control in (('Measure', self.quantity), ('Show as', self.summary)):
            caption = QLabel(label)
            self.option_labels.append(caption)
            row.addWidget(caption)
            row.addWidget(control, 1)
        self.definition = QLabel()
        self.definition.setWordWrap(True)
        self.question.currentIndexChanged.connect(self._question_changed)
        self.quantity.currentIndexChanged.connect(self._quantity_changed)
        self.summary.currentIndexChanged.connect(self._apply)
        viewer.metric.currentIndexChanged.connect(self.sync)
        if viewer.history_view:
            viewer.view_mode.currentIndexChanged.connect(self.sync)
            viewer.process_measure.currentIndexChanged.connect(self.sync)
        self.sync()

    def _question_changed(self, *_):
        if self._updating:
            return
        self._updating = True
        self.quantity.clear()
        if self.viewer.history_view and self.question.currentData() == 'assembly':
            self.quantity.addItem('All three processes', 'processes')
        seen = set()
        for d in self.definitions:
            if d['question'] == self.question.currentData() and d['quantity'] not in seen:
                self.quantity.addItem(d['quantity_label'], d['quantity'])
                seen.add(d['quantity'])
        self._updating = False
        if self.question.currentData() == 'diversity' and self.quantity.findData('residents_end') >= 0:
            self.quantity.blockSignals(True)
            self.quantity.setCurrentIndex(self.quantity.findData('residents_end'))
            self.quantity.blockSignals(False)
        self._quantity_changed(preserve_summary=False)

    def _quantity_changed(self, *_, preserve_summary=True):
        if self._updating:
            return
        self._updating = True
        previous = self.summary.currentText() if preserve_summary else ''
        self.summary.clear()
        if self.quantity.currentData() == 'processes':
            for key, family in (('count', 'events'), ('cumulative', 'cumulative'), ('rate', 'rates')):
                self.summary.addItem(SUMMARIES[key], family)
        else:
            for d in self.definitions:
                if d['quantity'] == self.quantity.currentData():
                    self.summary.addItem(d['summary_label'], d['metric'])
        same = self.summary.findText(previous)
        if same >= 0:
            self.summary.setCurrentIndex(same)
        self._updating = False
        self._apply()

    def _apply(self, *_):
        if self._updating or self.summary.currentIndex() < 0:
            return
        self._updating = True
        viewer = self.viewer
        combined = self.quantity.currentData() == 'processes'
        if viewer.history_view:
            viewer.view_mode.blockSignals(True)
            viewer.view_mode.setCurrentIndex(viewer.view_mode.findData('processes' if combined else 'regions'))
            viewer.view_mode.blockSignals(False)
        control = viewer.process_measure if combined else viewer.metric
        control.blockSignals(True)
        control.setCurrentIndex(control.findData(self.summary.currentData()))
        control.blockSignals(False)
        self._updating = False
        self._definition()
        viewer.refresh()

    def _definition(self):
        metrics = (['in_situ', 'immigration', 'emigration'] if self.summary.currentData() == 'events' else
                   ['cumulative_in_situ', 'cumulative_immigration', 'cumulative_emigration'] if self.summary.currentData() == 'cumulative' else
                   ['in_situ_per_lineage_ma', 'immigration_per_resident_ma', 'emigration_per_source_lineage_ma']) if self.quantity.currentData() == 'processes' else [self.summary.currentData()]
        text = '\n\n'.join('%s (%s)\n%s' % (entry['quantity_label'], entry['unit'], entry['definition'])
                           for entry in (metric_definition(m, self.viewer.result['config']['mode'], self.viewer.result['config'].get('smoothing_bins')) for m in metrics))
        self.definition.setText(text)
        for label, control in zip(self.option_labels, (self.quantity, self.summary)):
            label.setVisible(control.count() > 1)
            control.setVisible(control.count() > 1)
        primary = self.quantity.count() > 1 and (not self.viewer.history_view or self.question.currentData() == 'accounting')
        src, dst = (self.options_row, self.question_row) if primary else (self.question_row, self.options_row)
        if src.indexOf(self.quantity) >= 0:
            for widget in (self.option_labels[0], self.quantity):
                src.removeWidget(widget)
            if primary:
                dst.addWidget(self.option_labels[0])
                dst.addWidget(self.quantity, 1)
            else:
                dst.insertWidget(0, self.quantity, 1)
                dst.insertWidget(0, self.option_labels[0])
            self.quantity.setVisible(self.quantity.count() > 1)
            self.option_labels[0].setVisible(self.quantity.count() > 1)
        has_options = (not primary and self.quantity.count() > 1) or self.summary.count() > 1
        self.options.setVisible(has_options)
        if not self.viewer.history_view:
            self.viewer.settings_toggle.setVisible(has_options)
            if not has_options:
                self.viewer.settings_toggle.setChecked(False)

    def sync(self, *_):
        if self._updating:
            return
        viewer = self.viewer
        combined = viewer.history_view and viewer.view_mode.currentData() == 'processes'
        d = metric_definition(viewer.metric.currentData(), viewer.result['config']['mode'])
        question = 'assembly' if combined else d['question']
        # Rebuild without changing the underlying saved-statistic selection.
        self._updating = True
        self.question.setCurrentIndex(self.question.findData(question))
        self.quantity.clear()
        if viewer.history_view and question == 'assembly':
            self.quantity.addItem('All three processes', 'processes')
        for entry in self.definitions:
            if entry['question'] == question and self.quantity.findData(entry['quantity']) < 0:
                self.quantity.addItem(entry['quantity_label'], entry['quantity'])
        self.quantity.setCurrentIndex(self.quantity.findData('processes' if combined else d['quantity']))
        self.summary.clear()
        if combined:
            for key, family in (('count', 'events'), ('cumulative', 'cumulative'), ('rate', 'rates')):
                self.summary.addItem(SUMMARIES[key], family)
            self.summary.setCurrentIndex(self.summary.findData(viewer.process_measure.currentData()))
        else:
            for entry in self.definitions:
                if entry['quantity'] == d['quantity']:
                    self.summary.addItem(entry['summary_label'], entry['metric'])
            self.summary.setCurrentIndex(self.summary.findData(d['metric']))
        self._updating = False
        self._definition()
