"""Two-level method selection while retaining method keys and direct selection."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QComboBox


class AnalysisMethodCombo(QComboBox):
    def __init__(self, groups, purposes=None, parent=None):
        super().__init__(parent)
        self.groups = tuple(groups)
        self.purposes = dict(purposes or {})
        self._last_methods = {}
        self._preferred_method = ""
        self.category_combo = QComboBox(parent)
        self.category_combo.addItems([name for name, _ in self.groups])
        self.category_combo.currentIndexChanged.connect(self._category_changed)
        self.currentTextChanged.connect(self._remember_method)
        self._category_changed(0)
        self.question_combo = QComboBox(parent)
        self.scope_combo = QComboBox(parent)
        self.engine_combo = QComboBox(parent)
        self._syncing = False
        self.questions = (
            ('Reconstruct ancestral distributions', (0, 1)),
            ('Compare biogeographic models', (2,)),
            ('Analyze ancestral traits', (3, 4)),
            ('Generate discrete trait histories', (5,)),
            ('Analyze disparity through time', (6,)),
        )
        self.question_combo.addItems([name for name, _ in self.questions])
        self.question_combo.currentIndexChanged.connect(self._question_changed)
        self.scope_combo.currentIndexChanged.connect(self._scope_changed)
        self.engine_combo.currentIndexChanged.connect(self._engine_changed)
        self.currentTextChanged.connect(self._sync_task_controls)
        self._sync_task_controls()

    @staticmethod
    def engine_label(method):
        base = method[2:] if method.startswith('S-') else method
        return {
            'DEC': 'DEC | Lagrange-NG', 'DIVA': 'DIVA | parsimony',
            'BioGeoBEARS': 'DEC / DIVALIKE / BAYAREALIKE | BioGeoBEARS (R)',
            'biogeo-rs': 'DEC / DIVALIKE / BAYAREALIKE | biogeo-rs (Rust)',
            'BioGeoBEARS Model Test': 'Six-model comparison | BioGeoBEARS (R)',
            'biogeo-rs Model Test': 'Six-model comparison | biogeo-rs (Rust)',
            'phytools': 'Continuous traits | phytools (R)',
            'corHMM': 'Discrete traits, optional hidden rates | corHMM (R)',
            'BayesTraits': 'Discrete / continuous traits | BayesTraits',
            'Discrete Trait Histories': 'Discrete stochastic mapping | phytools (R)',
            'DTT': 'Continuous trait disparity | phytools (R)',
        }.get(base, base)

    def _sync_task_controls(self, *_):
        if not hasattr(self, 'question_combo'):
            return
        self._syncing = True
        try:
            group = self.category_combo.currentIndex()
            question = next(i for i, (_, indices) in enumerate(self.questions) if group in indices)
            self.question_combo.setCurrentIndex(question)
            self.scope_combo.clear()
            for index in self.questions[question][1]:
                self.scope_combo.addItem('Tree set' if index in (1, 4, 6) else 'Single tree', index)
            self.scope_combo.setCurrentIndex(self.scope_combo.findData(group))
            self.engine_combo.clear()
            for method in self.groups[group][1]:
                self.engine_combo.addItem(self.engine_label(method), method)
            self.engine_combo.setCurrentIndex(self.engine_combo.findData(self.currentText()))
        finally:
            self._syncing = False

    def _question_changed(self, index):
        if not self._syncing:
            self.category_combo.setCurrentIndex(self.questions[index][1][0])
            self._sync_task_controls()

    def _scope_changed(self, index):
        if not self._syncing and index >= 0:
            self.category_combo.setCurrentIndex(self.scope_combo.itemData(index))

    def _engine_changed(self, index):
        if not self._syncing and index >= 0:
            self.setCurrentText(self.engine_combo.itemData(index))

    def _remember_method(self, method):
        if method:
            self._last_methods[self.category_combo.currentIndex()] = method

    def _category_changed(self, index):
        if not 0 <= index < len(self.groups):
            return
        previous = self.currentText()
        methods = self.groups[index][1]
        preferred = self._preferred_method or self._last_methods.get(index, "")
        blocked = self.blockSignals(True)
        self.clear()
        self.addItems(methods)
        for row, method in enumerate(methods):
            if self.purposes.get(method):
                self.setItemData(row, self.purposes[method], Qt.ToolTipRole)
        self.setCurrentIndex(max(0, self.findText(preferred)))
        self.blockSignals(blocked)
        self._remember_method(self.currentText())
        if not blocked and self.currentText() != previous:
            self.currentIndexChanged.emit(self.currentIndex())
            self.currentTextChanged.emit(self.currentText())

    def setCurrentText(self, method):
        # Existing menu shortcuts and restored drafts select the correct category.
        for index, (_, methods) in enumerate(self.groups):
            if method in methods:
                if self.category_combo.currentIndex() != index:
                    self._preferred_method = method
                    try:
                        self.category_combo.setCurrentIndex(index)
                    finally:
                        self._preferred_method = ""
                else:
                    super().setCurrentText(method)
                return
        super().setCurrentText(method)
