"""Project start and overview surfaces, separate from data/result inspection."""
from pathlib import Path

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                            QListWidget, QListWidgetItem, QPushButton, QScrollArea,
                            QToolButton, QVBoxLayout, QWidget)

from app.version import DISPLAY_VERSION
from gui.file_dialog_paths import recent_projects, update_recent_project
from gui.icons import application_icon, icon
from gui.presentation import button_style, heading_font
from gui.project_home_resources import EXAMPLES, open_example, open_guide, show_about


class ProjectHome(QScrollArea):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer = QWidget()
        outer_layout = QVBoxLayout(outer)
        self._outer_layout = outer_layout
        outer_layout.setContentsMargins(12, 22, 12, 22)
        self.body = QWidget()
        self.body.setMaximumWidth(1060)
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(18)
        outer_layout.addWidget(self.body, 1, Qt.AlignHCenter)
        self.setWidget(outer)

        self.brand = QWidget()
        brand_row = QHBoxLayout(self.brand)
        brand_row.setContentsMargins(0, 0, 0, 0)
        logo = QLabel()
        logo.setPixmap(application_icon().pixmap(72, 72))
        logo.setFixedSize(72, 72)
        brand_row.addWidget(logo)
        brand_row.addSpacing(12)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(3)
        brand_name = QLabel("RASP5")
        font = QFont(brand_name.font())
        font.setPointSize(25)
        font.setBold(True)
        brand_name.setFont(font)
        brand_text.addWidget(brand_name)
        release, separator, build = DISPLAY_VERSION.partition("-dev.")
        dev_build = bool(release and separator and len(build) == 8 and all("0" <= digit <= "9" for digit in build))
        version_row = QHBoxLayout()
        version_row.setSpacing(8)
        self.version_badge = QLabel("v" + release + "  DEV" if dev_build else "v" + DISPLAY_VERSION)
        self.version_badge.setToolTip("Version " + DISPLAY_VERSION)
        self.version_badge.setAccessibleName("Version " + DISPLAY_VERSION)
        self.version_badge.setStyleSheet(
            "color: #15545a; background: #e2eff0; border: 1px solid #bfd5d8;"
            "border-radius: 4px; padding: 1px 6px; font-weight: 600;")
        version_row.addWidget(self.version_badge)
        if dev_build:
            build_label = QLabel("%s-%s-%s" % (build[:4], build[4:6], build[6:]))
            build_label.setObjectName("workspaceSubtitle")
            build_label.setAccessibleName("Build date " + build_label.text())
            version_row.addWidget(build_label)
        version_row.addStretch()
        brand_text.addLayout(version_row)
        brand_row.addLayout(brand_text)
        brand_row.addStretch()
        body.addWidget(self.brand)

        self.start_actions = QWidget()
        start_row = QHBoxLayout(self.start_actions)
        start_row.setContentsMargins(0, 0, 0, 0)
        self.project_buttons = {}
        for title, callback, symbol in (("New Project...", host.create_rasp_project, "FolderPlus"),
                                         ("Open Project...", host.open_rasp_project, "FolderOpen")):
            button = QPushButton(title)
            button_style(button, symbol, primary=title.startswith("New"))
            button.clicked.connect(callback)
            start_row.addWidget(button)
            self.project_buttons[title] = button
        start_row.addStretch()
        body.addWidget(self.start_actions)


        self.columns = QGridLayout()
        self.columns.setHorizontalSpacing(32)
        self.recent_panel = QWidget()
        recent_layout = QVBoxLayout(self.recent_panel)
        recent_layout.setContentsMargins(0, 0, 0, 0)
        recent_layout.setSpacing(10)
        recent_header = QHBoxLayout()
        self.recent_label = self.heading("Recent Projects")
        recent_header.addWidget(self.recent_label)
        recent_header.addStretch()
        self.pin_button = QToolButton()
        self.pin_button.setIcon(icon("MapPin"))
        self.pin_button.setToolTip("Pin or unpin selected project")
        self.pin_button.setAccessibleName("Pin or unpin selected project")
        self.pin_button.clicked.connect(self._pin_recent)
        recent_header.addWidget(self.pin_button)
        self.remove_button = QToolButton()
        self.remove_button.setIcon(icon("X"))
        self.remove_button.setToolTip("Remove from recent projects; files are not deleted")
        self.remove_button.setAccessibleName("Remove from recent projects")
        self.remove_button.clicked.connect(self._remove_recent)
        recent_header.addWidget(self.remove_button)
        recent_layout.addLayout(recent_header)
        self.recent_list = QListWidget()
        self.recent_list.setAccessibleName("Recent projects")
        self.recent_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent_list.setTextElideMode(Qt.ElideMiddle)
        self.recent_list.setIconSize(QSize(24, 24))
        self.recent_list.setSpacing(3)
        self.recent_list.setMinimumHeight(240)
        self.recent_list.itemActivated.connect(lambda item: host._open_rasp_project_path(item.data(Qt.UserRole)))
        self.recent_list.itemSelectionChanged.connect(self._recent_selection)
        recent_layout.addWidget(self.recent_list, 1)
        self.empty_recent = QLabel("No recent projects")
        recent_layout.addWidget(self.empty_recent, 1, Qt.AlignTop)

        self.examples_panel = QWidget()
        examples_layout = QVBoxLayout(self.examples_panel)
        examples_layout.setContentsMargins(0, 0, 0, 0)
        examples_layout.setSpacing(10)
        examples_layout.addWidget(self.heading("Examples and Tutorials"))
        self.example_buttons = {}
        for title, name, symbol, page in EXAMPLES:
            row = QWidget()
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 6, 0, 10)
            heading = QHBoxLayout()
            badge = QLabel()
            badge.setPixmap(icon(symbol).pixmap(24, 24))
            heading.addWidget(badge)
            label = self.heading(title)
            heading.addWidget(label, 1)
            row_layout.addLayout(heading)
            dataset = QLabel(name if name != "Ding2020" else "Tibet - Himalaya - Hengduan plants")
            dataset.setWordWrap(True)
            row_layout.addWidget(dataset)
            commands = QHBoxLayout()
            sample = QPushButton("Create Example Project...")
            button_style(sample, "FolderPlus")
            sample.setAccessibleName("Create %s example project" % name)
            sample.setToolTip("Create a working copy; original example files remain unchanged")
            sample.clicked.connect(lambda checked=False, key=name: open_example(host, key))
            commands.addWidget(sample)
            self.example_buttons[name] = sample
            tutorial = QPushButton("Tutorial")
            button_style(tutorial, "FileText")
            tutorial.clicked.connect(lambda checked=False, value=page: open_guide(host, value))
            commands.addWidget(tutorial)
            commands.addStretch()
            row_layout.addLayout(commands)
            examples_layout.addWidget(row)
        examples_layout.addStretch()
        self.columns.addWidget(self.recent_panel, 0, 0)
        self.columns.addWidget(self.examples_panel, 0, 1)
        self.columns.setColumnStretch(0, 3)
        self.columns.setColumnStretch(1, 2)
        body.addLayout(self.columns, 1)

        self.footer = QWidget()
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch()
        guide = QPushButton("All Tutorials")
        button_style(guide, "FileText")
        guide.clicked.connect(lambda: open_guide(host))
        footer.addWidget(guide)
        about = QToolButton()
        about.setIcon(icon("Info"))
        about.setToolTip("About RASP5")
        about.setAccessibleName("About RASP5")
        about.clicked.connect(lambda: show_about(host))
        footer.addWidget(about)
        body.addWidget(self.footer)
        self._stacked = False

    @staticmethod
    def heading(text):
        label = QLabel(text)
        label.setFont(heading_font())
        label.setWordWrap(True)
        return label

    def refresh_recent(self):
        current = self.recent_list.currentItem()
        path = current.data(Qt.UserRole) if current else None
        self.recent_list.clear()
        for entry in recent_projects():
            stamp = entry.get("opened_at", "").replace("T", " ")[:16]
            name = ("Pinned | " if entry.get("pinned") else "") + entry["name"]
            exists = (Path(entry["path"]) / self.host.project_service.MANIFEST_FILENAME).is_file()
            text = name + "\n" + entry["path"] + "\n" + (stamp or "Previously opened")
            if not exists:
                text += " | Unavailable"
            item = QListWidgetItem(icon("FolderOpen"), text)
            item.setData(Qt.UserRole, entry["path"])
            item.setData(Qt.UserRole + 1, bool(entry.get("pinned")))
            item.setToolTip(entry["path"])
            self.recent_list.addItem(item)
            if entry["path"] == path:
                self.recent_list.setCurrentItem(item)
        self.recent_list.setVisible(self.recent_list.count() > 0)
        self.empty_recent.setVisible(self.recent_list.count() == 0)
        self._recent_selection()

    def _recent_selection(self):
        selected = self.recent_list.currentItem()
        self.pin_button.setEnabled(selected is not None)
        self.remove_button.setEnabled(selected is not None)
        self.pin_button.setToolTip("Unpin project" if selected and selected.data(Qt.UserRole + 1) else "Pin project")

    def _pin_recent(self):
        item = self.recent_list.currentItem()
        if item:
            update_recent_project(item.data(Qt.UserRole), pinned=not item.data(Qt.UserRole + 1))
            self.refresh_recent()

    def _remove_recent(self):
        item = self.recent_list.currentItem()
        if item:
            update_recent_project(item.data(Qt.UserRole), remove=True)
            self.refresh_recent()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.body.setFixedWidth(max(0, min(1060, self.viewport().width() - 24)))
        stacked = self.viewport().width() < 760
        if stacked != self._stacked:
            self.columns.removeWidget(self.examples_panel)
            self.columns.addWidget(self.examples_panel, 1 if stacked else 0, 0 if stacked else 1)
            self.columns.setColumnStretch(1, 0 if stacked else 2)
            self._stacked = stacked
