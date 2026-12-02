"""Native icon rendering and identity checks; evidence goes to --workdir."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from PyQt5.QtCore import QRect, QSize, Qt
    from PyQt5.QtGui import QColor, QFont, QIcon, QImage, QPainter
    from PyQt5.QtSvg import QSvgRenderer
    from PyQt5.QtWidgets import QPushButton, QToolBar, QVBoxLayout, QWidget
    from gui._lucide_data import SVG
    from gui._operation_icon_data import NODES
    from gui.icons import _svg_bytes, application_icon, icon, object_icon, status_icon
    from gui.presentation import button_style

    checks = []
    folder = root / "resources/branding"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for filename, field in (("rasp5-source.png", "source_sha256"), ("rasp5.ico", "icon_sha256")):
        assert hashlib.sha256((folder / filename).read_bytes()).hexdigest() == manifest[field]
    source = QImage(str(folder / "rasp5-source.png"))
    assert not source.isNull() and source.hasAlphaChannel() and source.pixelColor(0, 0).alpha() == 0
    ico = QIcon(str(folder / "rasp5.ico"))
    assert {(s.width(), s.height()) for s in ico.availableSizes()} == {(n, n) for n in manifest["sizes"]}
    assert not app.windowIcon().isNull()
    for n in manifest["sizes"]:
        frame = application_icon().pixmap(n, n).toImage()
        assert frame.size() == QSize(n, n)
        # Downsampling can leave one alpha level at the smallest frame corner.
        assert frame.pixelColor(0, 0).alpha() <= 2
        assert frame.pixelColor(n // 2, n // 2).alpha() > 240
    checks.append("Approved asset fingerprints, alpha corners, nine ICO frames and application startup identity")

    names = sorted(set(SVG) | set(NODES))
    for name in names:
        for tone in ("muted", "accent", "white", "error"):
            for disabled in (False, True):
                assert QSvgRenderer(_svg_bytes(name, tone, disabled)).isValid(), name
        for size in (16, 20, 24, 32, 48):
            for mode in (QIcon.Normal, QIcon.Active, QIcon.Selected, QIcon.Disabled):
                for state in (QIcon.Off, QIcon.On):
                    frame = icon(name).pixmap(size, size, mode, state).toImage()
                    pixels = [frame.pixelColor(x, y) for y in range(size) for x in range(size)]
                    assert sum(p.alpha() > 128 for p in pixels) > 3, (name, size, mode)
                    if mode == QIcon.Disabled:
                        assert all(max(p.red(), p.green(), p.blue()) - min(p.red(), p.green(), p.blue()) < 25
                                   for p in pixels if p.alpha() > 128), name
        white = icon(name, "white").pixmap(24, 24).toImage()
        assert all(min(white.pixelColor(x, y).red(), white.pixelColor(x, y).green(), white.pixelColor(x, y).blue()) > 245
                   for y in range(24) for x in range(24) if white.pixelColor(x, y).alpha() > 128), name
    checks.append("All %s vector icons: 16/20/24/32/48 px, normal/active/selected/disabled, on/off, monochrome primary" % len(names))

    for mode in (QIcon.Normal, QIcon.Disabled):
        folder_plus = icon("FolderPlus").pixmap(24, 24, mode).toImage()
        assert folder_plus.pixelColor(12, 13).lightness() + 15 < folder_plus.pixelColor(17, 13).lightness()
    white_plus = icon("FolderPlus", "white").pixmap(24, 24).toImage()
    assert white_plus.pixelColor(12, 13).alpha() > 240
    assert white_plus.pixelColor(17, 13).alpha() < 10
    checks.append("FolderPlus symbol remains visible over fill in normal/disabled/primary states")

    for status in ("running", "completed", "failed", "cancelled", "pending"):
        assert not status_icon(status).isNull()
    for kind in ("tree", "range_matrix", "trait_dataset", "occurrence", "regional_assembly_result"):
        assert not object_icon(kind).isNull()

    board = QImage(1000, 190 + ((len(names) + 7) // 8) * 100, QImage.Format_ARGB32)
    board.fill(QColor("#f4f6f7"))
    p = QPainter(board)
    p.setFont(QFont("Segoe UI", 10))
    p.setPen(QColor("#263338"))
    application_icon().paint(p, QRect(24, 16, 128, 128))
    p.drawText(180, 30, "RASP5 | Native icon preview")
    for i, size in enumerate((16, 20, 24, 32, 48, 64)):
        application_icon().paint(p, QRect(190 + i * 85, 52, size, size))
        p.drawText(190 + i * 85, 135, str(size) + " px")
    for i, name in enumerate(names):
        x, y = 20 + (i % 8) * 123, 180 + (i // 8) * 100
        for offset, size, mode in ((0, 16, QIcon.Normal), (24, 24, QIcon.Normal), (58, 24, QIcon.Disabled)):
            icon(name).paint(p, QRect(x + offset, y, size, size), Qt.AlignCenter, mode)
        p.drawText(QRect(x, y + 34, 120, 42), Qt.TextWordWrap, name)
    p.end()
    assert board.save(str(work / "icon-sheet.png"))

    host = QWidget()
    host.setAttribute(Qt.WA_DontShowOnScreen)
    layout = QVBoxLayout(host)
    toolbar = QToolBar()
    toolbar.setIconSize(QSize(20, 20))
    for name in ("FolderOpen", "Save", "Download", "Upload", "Play", "Square", "Undo2", "Redo2", "ZoomIn", "Scan", "SlidersHorizontal", "Pencil"):
        action = toolbar.addAction(icon(name), name)
        action.setToolTip(name)
    layout.addWidget(toolbar)
    for primary, enabled in ((False, True), (True, True), (False, False), (True, False)):
        button = QPushButton("Run analysis")
        button_style(button, "Play", primary=primary)
        button.setEnabled(enabled)
        layout.addWidget(button)
    host.resize(760, 270)
    host.show()
    app.processEvents()
    assert host.windowIcon().cacheKey() == app.windowIcon().cacheKey()
    assert host.grab().save(str(work / "toolbar.png"))
    host.close()
    checks.append("Native toolbar/primary/disabled previews; child windows inherit application identity")
    installer = (root / "release/windows/RASP5.iss").read_text(encoding="utf-8")
    assert installer.count("resources\\branding\\rasp5.ico") == 4
    checks.append("Future installer setup/uninstall/start-menu/desktop icon references (no installer built)")
    (work / "report.json").write_text(json.dumps({"status": "passed", "checks": checks}, indent=2), encoding="utf-8")
    for check in checks:
        print("PASS: " + check, flush=True)
    app.quit()


if __name__ == "__main__":
    main()
