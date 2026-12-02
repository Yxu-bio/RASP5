import os
import sys
from pathlib import Path

from app.version import __version__


class ApplicationBootstrap:
    def __init__(self) -> None:
        self.project_root = Path(__file__).resolve().parent.parent

    def inject_conda_dll_paths(self) -> None:
        """Make direct env-python launches find conda DLL dependencies."""
        prefix = Path(sys.prefix)
        candidates = [
            prefix / "Library" / "bin",
            prefix / "DLLs",
        ]

        existing = os.environ.get("PATH", "")
        candidate_paths = {
            os.path.normcase(os.path.normpath(str(candidate)))
            for candidate in candidates
        }
        existing_parts = [
            part
            for part in existing.split(os.pathsep)
            if part and os.path.normcase(os.path.normpath(part)) not in candidate_paths
        ]
        prepend = []
        for candidate in candidates:
            if not candidate.exists():
                continue
            candidate_str = str(candidate)
            prepend.append(candidate_str)
            add_dll_directory = getattr(os, "add_dll_directory", None)
            if callable(add_dll_directory):
                try:
                    add_dll_directory(candidate_str)
                except Exception:
                    pass

        if prepend:
            os.environ["PATH"] = os.pathsep.join(prepend + existing_parts)

    def inject_vendor_packages(self) -> None:
        vendor_root = (
            self.project_root
            / "infrastructure"
            / "tree"
            / "backend"
            / "ete3_vendor"
        )

        if not vendor_root.exists():
            raise FileNotFoundError(
                f"Bundled ete3 directory not found: {vendor_root}"
            )

        vendor_root_str = str(vendor_root)
        if vendor_root_str not in sys.path:
            sys.path.insert(0, vendor_root_str)

    def validate_ete3_import(self) -> None:
        try:
            import ete3  # noqa: F401
        except Exception as exc:
            raise ImportError(f"Failed to import bundled ete3: {exc}") from exc

    def configure_qt_paths(self) -> None:
        """Use the bundled PyQt plugin path without relying on a relocated Qt prefix."""
        try:
            import PyQt5
            from PyQt5.QtCore import QCoreApplication
        except Exception as exc:
            raise ImportError(f"Failed to import the PyQt5 runtime: {exc}") from exc

        qt_root = Path(PyQt5.__file__).resolve().parent / "Qt5"
        plugin_root = qt_root / "plugins"
        platform_plugins = plugin_root / "platforms"
        if not plugin_root.is_dir() or not platform_plugins.is_dir():
            raise FileNotFoundError(
                f"PyQt5 plugin directory not found: {plugin_root}"
            )

        os.environ["QT_PLUGIN_PATH"] = str(plugin_root)
        os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(platform_plugins)
        QCoreApplication.setLibraryPaths([str(plugin_root)])

    def build_qt_application(self):
        self.configure_qt_paths()
        try:
            from PyQt5.QtWidgets import QApplication
        except Exception as exc:
            raise ImportError(f"Failed to import PyQt5: {exc}") from exc

        app = QApplication(sys.argv)
        from gui.parameter_wheel_guard import install_parameter_wheel_guard
        install_parameter_wheel_guard(app)
        from gui.presentation import apply_interface_style, interface_font
        apply_interface_style(app)
        app.setFont(interface_font())
        from gui.icons import application_icon
        app.setWindowIcon(application_icon())
        app.setApplicationName("RASP5")
        app.setApplicationVersion(__version__)
        app.setOrganizationName("RASP5")
        return app

    def build_main_window(self):
        from gui.main_window import MainWindow

        return MainWindow()

    def run(self) -> int:
        self.inject_conda_dll_paths()
        self.inject_vendor_packages()
        self.configure_qt_paths()
        self.validate_ete3_import()

        app = self.build_qt_application()
        window = self.build_main_window()
        window.show()

        return app.exec_()
