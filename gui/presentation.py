"""Desktop chrome only; figure palettes and typography stay independent."""
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QPalette


COLORS = {
    "text": "#263338", "muted": "#647176", "accent": "#176c73",
    "tree": "#337b62", "matrix": "#326caa", "spatial": "#258185",
    "trait": "#936822", "success": "#28744c", "warning": "#966719",
    "error": "#b43e3e", "disabled": "#929b9e",
}


def apply_interface_style(app):
    app.setStyle("Fusion")
    palette = QPalette(app.palette())
    for role, color in (
        (QPalette.Window, "#f4f6f7"), (QPalette.WindowText, COLORS["text"]),
        (QPalette.Base, "#ffffff"), (QPalette.AlternateBase, "#f5f8f9"),
        (QPalette.Text, COLORS["text"]), (QPalette.Button, "#f9fafb"),
        (QPalette.ButtonText, COLORS["text"]), (QPalette.Highlight, "#dceef0"),
        (QPalette.HighlightedText, "#154c53"), (QPalette.Link, COLORS["matrix"]),
        (QPalette.ToolTipBase, "#ffffff"), (QPalette.ToolTipText, COLORS["text"]),
    ):
        palette.setColor(role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(COLORS["disabled"]))
    palette.setColor(QPalette.Disabled, QPalette.Button, QColor("#eef1f2"))
    app.setPalette(palette)
    app.setStyleSheet("""
        QMenuBar { background: #ffffff; border-bottom: 1px solid #d6dfe2; }
        QMenuBar::item { padding: 6px 10px; background: transparent; }
        QMenuBar::item:selected { background: #e4eff1; }
        QMenu { background: #ffffff; border: 1px solid #c8d3d7; }
        QMenu::item { padding: 5px 26px 5px 26px; }
        QMenu::item:selected { background: #dceef0; color: #154c53; }
        QMenu::item:disabled { color: #929b9e; }
        QMenu::separator { height: 1px; background: #dde4e7; margin: 4px 8px; }
        QDockWidget::title { background: #edf1f3; padding: 5px 8px; color: #4d5e65; }
        MainWindow::separator:vertical { background: #f4f6f7; border-left: 1px solid #bac8cc; }
        MainWindow::separator:vertical:hover { border-left-color: #397e85; }
        QToolBar { background: #f8fafb; border: 0; border-bottom: 1px solid #d6dfe2; spacing: 3px; }
        QToolBar QToolButton { padding: 4px; border: 1px solid transparent; border-radius: 3px; }
        QToolBar QToolButton:hover { background: #e9f1f3; border-color: #c2d4d8; }
        QToolBar QToolButton:checked { background: #dceef0; border-color: #7aafb5; }
        QPushButton { padding: 4px 9px; border: 1px solid #c4cfd3; border-radius: 3px; background: #fafcfc; }
        QPushButton:hover { background: #edf4f5; border-color: #8eacb4; }
        QPushButton:pressed, QPushButton:checked { background: #dcecef; border-color: #61929c; }
        QPushButton:default, QPushButton:focus { border: 1px solid #176c73; }
        QPushButton[primary="true"] { background: #176c73; color: #ffffff; border-color: #176c73; }
        QPushButton[primary="true"]:hover { background: #125a60; border-color: #125a60; }
        QPushButton[primary="true"]:pressed { background: #0e494e; border-color: #0e494e; }
        QPushButton[primary="true"]:focus { border: 1px solid #06393d; }
        QPushButton:disabled, QPushButton[primary="true"]:disabled { background: #edf1f2; color: #929b9e; border-color: #d9e0e3; }
        QPushButton[danger="true"] { color: #a33737; }
        QPushButton[danger="true"]:disabled { color: #929b9e; }
        QPushButton#projectPicker { text-align: left; font-weight: 600; padding: 4px 25px 4px 8px; }
        QPushButton#projectPicker::menu-indicator { subcontrol-position: right center; right: 7px; }
        QHeaderView::section { background: #edf2f4; color: #40535d; border: 0; border-right: 1px solid #dce4e8; border-bottom: 1px solid #d1dce1; padding: 4px 6px; }
        QTableView { gridline-color: #e0e7ea; }
        QTabWidget::pane { border: 1px solid #d2dce0; }
        QTabBar::tab { background: #ecf1f3; padding: 6px 10px; border: 1px solid #d2dce0; border-bottom: 2px solid transparent; }
        QTabBar::tab:selected { background: #ffffff; color: #176c73; border-bottom-color: #176c73; }
        QTabBar::tab:disabled { color: #929b9e; }
        QTabBar::tab:hover:!selected { background: #e2ecef; }
        QTreeWidget#projectObjects { border: 1px solid #d6dfe2; }
        QTreeWidget#projectObjects:focus { border-color: #176c73; }
        QTreeWidget#projectObjects::item { padding: 3px 0; }
        QTreeWidget#projectObjects::item:selected { background: #dceef0; color: #154c53; }
        QLabel#workspaceSubtitle { color: #647176; }
        QProgressBar { border: 1px solid #c5d6da; border-radius: 3px; text-align: center; background: #ffffff; }
        QProgressBar::chunk { background: #a5cfd2; }
        QScrollBar:vertical { width: 16px; margin: 0; background: #edf1f3; border: 0; }
        QScrollBar:horizontal { height: 16px; margin: 0; background: #edf1f3; border: 0; }
        QScrollBar::handle { background: #71858c; border: 2px solid #edf1f3; border-radius: 5px; }
        QScrollBar::handle:vertical { min-height: 32px; }
        QScrollBar::handle:horizontal { min-width: 32px; }
        QScrollBar::handle:hover { background: #486b73; }
        QScrollBar::handle:pressed { background: #176c73; }
        QScrollBar::handle:disabled { background: #bac5c9; }
        QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: 0; background: transparent; }
        QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
        QScrollBar::up-arrow, QScrollBar::down-arrow, QScrollBar::left-arrow, QScrollBar::right-arrow { width: 0; height: 0; }
    """)


def button_style(button, icon_name=None, tone="muted", primary=False):
    from gui.icons import icon
    if icon_name:
        button.setIcon(icon(icon_name, "white" if primary else tone))
    if primary:
        button.setProperty("primary", True)
    button.style().unpolish(button)
    button.style().polish(button)


def interface_font():
    font = QFont("Segoe UI", 10)
    font.setStyleHint(QFont.SansSerif)
    return font


def code_font():
    font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    font.setPointSize(10)
    return font


def heading_font():
    font = interface_font()
    font.setPointSize(11)
    font.setWeight(QFont.DemiBold)
    return font
