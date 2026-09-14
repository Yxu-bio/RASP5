"""Real Qt routing comparisons, plus explicitly synthetic dense-network fixtures."""
import argparse
from copy import deepcopy
import faulthandler
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--project", required=True, type=Path)
    args = parser.parse_args()
    work = args.workdir.resolve()
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    faulthandler.enable()
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    import numpy as np
    from PyQt5.QtCore import QEvent, QObject, QPointF, Qt, QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QWidget
    from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
    from application.services.spatial_data_service import SpatialDataService
    from application.services.bsm_dispersal_network_service import BSMDispersalNetworkService
    from gui.dialogs.bsm_network_map_editor_dialog import BSMNetworkMapEditorDialog as Editor
    from gui.network_edge_layout import route_edge_offsets
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    app.installEventFilter(hidden)
    report = {"checks": [], "comparisons": {}}
    def fatal(kind, value, tb):
        report["error"] = "".join(traceback.format_exception(kind, value, tb))
        (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(report["error"], flush=True)
        os._exit(80)
    sys.excepthook = fatal
    spec = importlib.util.spec_from_file_location("before_network", str(args.before))
    before = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(before)
    Old = before.BSMNetworkMapEditorDialog
    manifest = json.loads((args.project / "rasp5-project.json").read_text(encoding="utf-8"))
    obj = next(o for o in manifest["objects"] if o["type"] == "bsm_event_set")
    run = next(r for r in manifest["analysis_runs"] if r["id"] == obj["generated_by_run_id"])
    if not (work / "run").exists():
        shutil.copytree(str(args.project / run["run_directory"]), str(work / "run"))
    area = next(o for o in manifest["objects"] if o["type"] == "area_definition")
    shutil.copy2(str(args.project / area["path"]), str(work / "areas.geojson"))
    shutil.copy2(str(root / "data/benchmarks/dore_ponerinae/Ponerinae_7_bioregions.geojson"), str(work / "seven_areas.geojson"))
    result = BioGeoBEARSAnalysisService(work_root=work / "unused_runs").load_existing_bsm_events(str(work / "run"))
    areas = SpatialDataService().import_area_geojson(str(work / "areas.geojson"))[0]
    seven = SpatialDataService().import_area_geojson(str(work / "seven_areas.geojson"))[0]
    owned = []

    def passed(text):
        report["checks"].append(text)
        print("PASS:", text, flush=True)

    def paths(editor):
        answer = {}
        for key, layout in editor.edge_layout.items():
            s, t = key.split("->")
            start = QPointF(editor.node_geometry[s]["x"], editor.node_geometry[s]["y"])
            end = QPointF(editor.node_geometry[t]["x"], editor.node_geometry[t]["y"])
            points = editor._cubic_samples(start, QPointF(*layout["c1"]), QPointF(*layout["c2"]), end, 151)
            answer[key] = np.array([(p.x(), p.y()) for p in points])
        return answer

    def quality(editor):
        curves = paths(editor)
        hits, overlap = 0, 0
        for key, points in curves.items():
            s, t = key.split("->")
            for code, node in editor.node_geometry.items():
                if code not in (s, t):
                    distances = np.linalg.norm(points - np.array([node["x"], node["y"]]), axis=-1)
                    hits += int(distances.min() < node["radius"] + 2)
        # Independent sampled length within 6 scene units of another curve,
        # outside endpoint bubbles. This measures long coincident lanes, not crossings.
        for index, key in enumerate(sorted(curves)):
            p = curves[key][15:-15]
            for other in sorted(curves)[index+1:]:
                q = curves[other][15:-15]
                d = np.linalg.norm(p[:, None] - q[None, :], axis=-1).min(axis=1)
                overlap += float((d < 6).sum()) / len(p) * np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
        return {"node_hits": hits, "near_line_length": round(overlap, 2)}

    def make(cls, mode, spatial, network=None):
        start = time.perf_counter()
        route_times = []
        def timed_route(*values):
            clock = time.perf_counter()
            answer = route_edge_offsets(*values)
            route_times.append(time.perf_counter()-clock)
            return answer
        with patch("gui.dialogs.bsm_network_map_editor_dialog.route_edge_offsets", side_effect=timed_route):
            if network is None:
                editor = cls(result, area_records=spatial)
            else:
                with patch.object(BSMDispersalNetworkService, "build_network", return_value=deepcopy(network)):
                    editor = cls(result, area_records=spatial)
            editor.layout_mode_combo.setCurrentIndex(editor.layout_mode_combo.findData(mode))
        owned.append(editor)
        editor._test_routing_seconds = route_times
        elapsed = time.perf_counter() - start
        editor.resize(1280, 820)
        editor.show()
        QTest.qWait(60)
        editor.view_fit()
        return editor, elapsed

    def compare(name, mode, spatial, network=None):
        old, _ = make(Old, mode, spatial, network)
        new, elapsed = make(Editor, mode, spatial, network)
        assert old.current_network == new.current_network
        assert old.node_geometry == new.node_geometry
        assert set(old.edge_items) == set(new.edge_items)
        for key, items in new.edge_items.items():
            assert items["arrow"] is not None, key
            s, t = key.split("->")
            node = new.node_geometry[t]
            tip = items["arrow"].polygon()[0]
            assert np.hypot(tip.x()-node["x"], tip.y()-node["y"]) > node["radius"], key
            start = items["path"].path().pointAtPercent(0)
            assert start == QPointF(new.node_geometry[s]["x"], new.node_geometry[s]["y"])
        for tag, editor in (("before", old), ("after", new)):
            assert editor.grab().save(str(work / (name + "_" + tag + ".png")))
        a, b = quality(old), quality(new)
        report["comparisons"][name] = {"before": a, "after": b, "open_and_switch_seconds": round(elapsed, 3),
                                       "routing_seconds": [round(t, 3) for t in new._test_routing_seconds]}
        assert max(new._test_routing_seconds or [0]) < 3.0, name + " routing stalled the GUI"
        assert b["node_hits"] <= a["node_hits"], (name, a, b)
        assert b["near_line_length"] < a["near_line_length"], (name, a, b)
        passed(name + ": same nodes, edges, values, arrows; less overlap, no extra node collisions")
        old.close()
        new.close()
        return new

    def exercise():
        for mode in ("map", "network"):
            editor = compare("anolis_" + mode, mode, areas)
            initial = deepcopy(editor.edge_layout)
            assert route_edge_offsets(editor.node_geometry, editor.current_network["edge_rows"]) == route_edge_offsets(
                dict(reversed(list(editor.node_geometry.items()))), list(reversed(editor.current_network["edge_rows"])))
            editor.show()
            editor.show_handles_check.setChecked(True)
            handle = editor.edge_items["B->A"]["handles"][0]
            handle.setPos(handle.pos() + QPointF(30, 15))
            manual = deepcopy(editor.edge_layout["B->A"])
            editor.width_scale_spin.setValue(2)
            editor.threshold_edit.setText("5")
            editor._apply_threshold()
            editor.threshold_edit.setText("0")
            editor._apply_threshold()
            assert editor.edge_layout["B->A"] == manual
            editor.show_values_check.setChecked(True)
            saved = work / (mode + "_manual.json")
            editor.save_layout_to_path(saved)
            editor.load_layout_from_path(saved)
            assert editor.edge_layout["B->A"]["c1"] == manual["c1"]
            QTest.mouseClick(editor.reset_layout_button, Qt.LeftButton)
            for key, layout in initial.items():
                assert editor.edge_layout[key]["c1"] == layout["c1"]
                assert editor.edge_layout[key]["c2"] == layout["c2"]
            # Changing coordinate systems must not rehydrate the old handle positions.
            editor.layout_mode_combo.setCurrentIndex(editor.layout_mode_combo.findData("network" if mode == "map" else "map"))
            reference, _ = make(Editor, "network" if mode == "map" else "map", areas)
            for key in reference.edge_layout:
                assert editor.edge_layout[key]["c1"] == reference.edge_layout[key]["c1"]
            reference.close()
            editor.close()
            passed(mode + ": deterministic; width/filter/save/load preserve edits; Reset and mode switches use fresh coordinates")

        base = BSMDispersalNetworkService().build_network(result, areas=seven, min_mean_per_map=0)
        # Display-only fixture: use real seven-area geography, synthetic 42 directed flows.
        nodes = [r for r in base["node_rows"] if r["area_code"] in [a.area_code for a in seven]]
        base["node_rows"] = nodes
        base["area_codes"] = [r["area_code"] for r in nodes]
        codes = sorted(base["area_codes"])
        rows = []
        for i, source in enumerate(codes):
            for j, target in enumerate(codes):
                if source != target:
                    row = deepcopy(base["edge_rows"][0])
                    row.update(source_area=source, target_area=target, mean_per_map=float(1+(i*5+j*3)%17))
                    rows.append(row)
        base["edge_rows"] = base["display_edge_rows"] = rows
        (work / "synthetic_42_edge_fixture.json").write_text(json.dumps(base, indent=2), encoding="utf-8")
        for mode in ("map", "network"):
            compare("synthetic_42_" + mode, mode, seven, base)
        assert route_edge_offsets({}, []) == {}
        small = {"A": {"x": 0, "y": 0, "radius": 12}, "B": {"x": 400, "y": 0, "radius": 12},
                 "C": {"x": 200, "y": 0, "radius": 28}}
        rows = [{"source_area": "A", "target_area": "B", "mean_per_map": 1}]
        assert abs(route_edge_offsets(small, rows)["A->B"]) >= 60
        assert route_edge_offsets(small, rows + [{"source_area": "X", "target_area": "A"}]) == route_edge_offsets(small, rows)
        passed("Empty, missing-coordinate and collinear obstacle fixtures")
        (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        for window in owned:
            window.close()
            window.deleteLater()
        QTimer.singleShot(100, app.quit)
    QTimer.singleShot(0, exercise)
    app.exec_()
    return 0


if __name__ == "__main__":
    sys.exit(main())
