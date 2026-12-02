"""Local tutorials and working projects for the shipped examples."""
import csv
from pathlib import Path

from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QMessageBox


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = (
    ("Biogeography", "Psychotria", "Network", "03-geography.html"),
    ("Traits", "Primates", "Dna", "12-continuous-traits.html"),
    ("Regional Assembly", "Ding2020", "Map", "26-regional-ding2020.html"),
)


def open_guide(owner, page="index.html"):
    path = ROOT / "docs" / "tutorials" / "guide" / page
    if not path.is_file():
        QMessageBox.warning(owner, "Tutorial Not Available", "The local tutorial is missing:\n%s" % path)
        return False
    opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    if not opened:
        QMessageBox.warning(owner, "Cannot Open Tutorial", "Open this file in a browser:\n%s" % path)
    return opened


def open_example(owner, name):
    if owner._project_switch_blocked():
        return False
    if name in ("Psychotria", "Primates"):
        if name == "Psychotria":
            base = ROOT / "data/benchmarks/psychotria"
            files = (("Psychotria.tree", "tree"), ("distribution.csv", "range_matrix"))
        else:
            base = ROOT / "data/benchmarks/primate/Trees_States"
            files = (("Primates.tree", "tree"), ("characters.csv", "trait_dataset"))
        inputs = [{"source_path": str(base / filename), "object_type": role} for filename, role in files]
        if not all(Path(item["source_path"]).is_file() for item in inputs):
            QMessageBox.warning(owner, "Example Not Available", "Example inputs are missing:\n%s" % base)
            return False
        return owner._create_project_for_import(inputs, name + " example")
    if name != "Ding2020":
        raise ValueError("Unknown example: %s" % name)
    from application.services.regional_example import ding2020_inputs
    source = ROOT / "examples/tutorials/RegionalAssembly/Ding2020"
    try:
        inputs = ding2020_inputs(source)
    except (OSError, ValueError, csv.Error) as exc:
        QMessageBox.warning(owner, "Example Not Available", str(exc))
        return False
    if not owner._create_project_for_import(inputs, "Ding2020 example", protected_root=source):
        return False
    owner.regional_assembly.run_extended("batch")
    return True


def show_about(owner):
    from app.version import DISPLAY_VERSION
    QMessageBox.about(owner, "About RASP5", "RASP5\nVersion %s\n\nApplication folder:\n%s" % (DISPLAY_VERSION, ROOT))
