"""Real Anolis clades, posterior trees, stratified native layouts and GUI persistence."""
import argparse
from collections import Counter
from copy import deepcopy
import csv
import math
import os
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_FONT_DPI"] = "96"
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import Qt, QCoreApplication, QEvent
    from PyQt5.QtGui import QFont, QFontDatabase
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from application.services.project_service import ProjectService
    from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
    from application.services.biogeo_rs_source_service import BiogeoRSSourceService
    from application.services.regional_assembly_service import RegionalAssemblyService, read_json, write_json, digest
    from application.services.regional_assembly_statistics import regional_event
    from infrastructure.regional_assembly.history_reader import load_pool
    from infrastructure.biogeo_rs.cli import BiogeoCLI, read_key_values
    from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader
    from infrastructure.biogeo_rs.input_settings import write_engine_tree
    from infrastructure.biogeo_rs.visual_strata import FORMAT
    from infrastructure.tree.tree_reader import TreeReader
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from domain.models.regional_assembly_config import RegionalAssemblyConfig
    from gui.main_window import MainWindow
    from gui.regional_assembly import RegionalAssemblyConfigDialog

    checks, details = [], {}
    check_root = work / ("checks-%s" % int(time.time()*1000000))
    check_root.mkdir()
    def passed(name):
        checks.append(name)
        print("PASS " + name, file=sys.__stdout__, flush=True)
        write_json(work / "report.json", dict(checks=checks, details=details))
    def reject(call, text):
        try:
            call()
        except ValueError as exc:
            assert text in str(exc), str(exc)
        else:
            raise AssertionError("Expected rejection: " + text)

    projects = ProjectService()
    root = work / "Anolis regional project \u591a\u6811"
    project = projects.open(root) if (root / projects.MANIFEST_FILENAME).exists() else projects.create(root)
    cli = BiogeoCLI.current()
    info, sha = cli.handshake()
    details["engine"] = dict(version=info["engine_version"], sha256=sha)
    help_text, _ = cli.run(["model-bsm", "--help"])
    (work / "model-bsm-help.txt").write_text(help_text, encoding="utf-8")
    data = repo / "examples/tutorials/Anolis36"
    original_hashes = {p.name: digest(p) for p in data.iterdir() if p.is_file()}
    trees = TreeReader()
    mcc = trees._parse_ete_tree(trees.read_tree(str(data / "reference_MCC.tree")))
    subtrees = sorted(mcc.children, key=len)
    assert [len(t) for t in subtrees] == [7, 29]
    posterior = trees.read_tree_collection(str(data / "posterior_100.trees")).entries[0].parsed_tree.copy()
    posterior.prune(subtrees[0].get_leaf_names(), preserve_branch_length=True)
    samples = 24
    source_ids = []
    mapping = {"A": "Cuba", "B": "Hispaniola", "C": "Jamaica", "D": "Puerto Rico"}
    def register(name, kind, metadata_path, requested=None, request_path="", metadata=None, logs=None):
        found = next((o for o in project.objects if o.name == name and o.object_type == kind), None)
        if found:
            projects.verify_object_path(project, found)
            return found
        run = projects.begin_analysis_run(project, "Regional validation: " + name, [], requested_config=requested)
        item = projects.register_result_object(project, run.run_id, object_type=kind, name=name,
                                               result_path=metadata_path, metadata=metadata)
        projects.complete_analysis_run(project, run.run_id, generated_config_path=request_path,
                                       log_paths=logs, engine=details["engine"])
        return item
    for tag, tree, clade, weight in (("seven-mcc", subtrees[0].copy(), "Anolis seven", 1.),
                                    ("seven-posterior-1", posterior, "Anolis seven", 3.),
                                    ("twenty-nine-mcc", subtrees[1].copy(), "Anolis twenty-nine", 1.)):
        tree.detach()
        tree.dist = 0.
        tree_path = root / "data/trees" / (tag + ".tree")
        tree_path.write_text(write_engine_tree(tree), encoding="utf-8")
        matrix_path = root / "data/range_matrices" / (tag + ".csv")
        with (data / "ranges_4_regions.csv").open(encoding="utf-8-sig", newline="") as stream:
            table = list(csv.reader(stream))
        taxa = set(tree.get_leaf_names())
        with matrix_path.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows([table[0]] + [r for r in table[1:] if r[0] in taxa])
        fit_run = root / "runs" / ("fit-" + tag)
        fitted = fit_run / "biogeo-rs-single/result"
        single = BiogeoRSSingleModelService(cli)
        cfg = single.default_config(4)
        cfg.selected_model, cfg.root_prior = "DEC", "equal"
        cfg.optimization_max_iterations = 1000
        height = tree.get_farthest_leaf()[1]
        # Deliberate non-constant geography for a format/accounting stress test,
        # not a claim about the actual Caribbean connectivity history.
        cfg.visual_strata = dict(format=FORMAT, areas=list("ABCD"), periods=[
            dict(oldest_age=height/2., matrix=[[1. if a == b else .5 for b in range(4)] for a in range(4)]),
            dict(oldest_age=math.ceil(height), matrix=[[1. if a == b else 1.5 for b in range(4)] for a in range(4)])])
        if not fitted.exists():
            print("FITTING " + tag, file=sys.__stdout__, flush=True)
            single.analyze(tree=tree, matrix=CsvMatrixReader().read(str(matrix_path)), source_tree_path=tree_path,
                           config=cfg, run_directory=fit_run)
        fit_meta = read_key_values((fitted / "metadata.tsv").read_text(encoding="utf-8"))
        assert fit_meta["optimization_converged"] == "true"
        details[tag] = dict(taxa=sorted(taxa), height=height, lnL=fit_meta["lnL"], weights=weight, layouts=[])
        layouts = [("compact", False), ("compact", True), ("full", False), ("full", True)] if tag == "seven-mcc" else [("compact", True)]
        baseline = None
        for level, sharded in layouts:
            name = tag + "-" + level + ("-shards" if sharded else "-plain")
            directory = root / "runs" / name
            directory.mkdir(exist_ok=True)
            bsm = directory / "bsm"
            if not bsm.exists():
                command = ["--error-format", "tsv", "model-bsm", "--analysis-result", str(fitted),
                    "--bsm-samples", str(samples), "--seed", "71", "--bsm-threads", "auto",
                    "--bsm-output-level", level, "--bsm-output-dir", str(bsm)]
                if sharded:
                    command += ["--bsm-shard-samples", "7"]
                cli.run(command, stdout_path=directory / "run.tsv", stderr_path=directory / "run.log")
            native = BiogeoRSBSMReader(bsm, cli.executable.parent / "schemas")
            assert native.sample_count == samples
            assert len(list(native.iter_rows("periods.tsv"))) == 2
            item = register(name, "biogeo_rs_bsm", bsm / "metadata.tsv")
            source = dict(object_id=item.object_id, clade=clade, group="Anolis", area_mapping=mapping,
                          ma_per_unit=1., weight=weight)
            pool = load_pool(projects, project, source, work / ("read-" + name))
            if baseline is None:
                baseline = pool["histories"]
            assert pool["histories"] == baseline, "Native layouts changed event identity or timing"
            details[tag]["layouts"].append(dict(level=level, sharded=sharded,
                events=sum(len(v) for v in pool["histories"].values())))
        # The last layout is used for actual weighted GUI integration.
        source_ids.append(source)
        passed("Real %s: converged DEC, two time periods and %s native layouts" % (tag, len(layouts)))
    assert not set(details["seven-mcc"]["taxa"]).intersection(details["twenty-nine-mcc"]["taxa"])
    assert original_hashes == {p.name: digest(p) for p in data.iterdir() if p.is_file()}
    passed("Two disjoint real clades and an alternative posterior tree; original public inputs unchanged")

    base_source = source_ids[0]
    base_item = project.object_by_id(base_source["object_id"])
    bsm = projects.resolve_object_path(project, base_item).parent
    fitted = root / "runs/fit-seven-mcc/biogeo-rs-single/result"
    for mode in ("sample", "probabilities"):
        source_run = root / "runs" / ("sources-" + mode)
        source_run.mkdir(exist_ok=True)
        target = source_run / "biogeo-rs-sources/result"
        service = BiogeoRSSourceService(cli)
        kwargs = dict(fitted_result=str(fitted), bsm_result=str(bsm), project_root=root, allocation_mode=mode)
        result = service.analyze(**dict(kwargs, source_result=str(target))) if target.exists() else service.analyze(
            **dict(kwargs, run_directory=str(source_run), seed=29 if mode == "sample" else None, threads="auto"))
        item = register("Anolis source " + mode, "biogeo_rs_sources", target / "metadata.tsv",
            request_path=source_run / "biogeo-rs-sources/request.json", metadata=dict(source_bsm_object_id=base_item.object_id))
        source = dict(base_source, object_id=item.object_id)
        pool = load_pool(projects, project, source, work / ("read-sources-" + mode))
        native_routes = result["reader"].network_result().precomputed_bsm_network_edges
        for area in mapping:
            expected = sum(r["anagenetic_count"] + r["founder_count"] for r in native_routes if r["source_area"] == area)
            actual = sum(regional_event(e, {mapping[area]})["emigration"] for events in pool["histories"].values() for e in events)
            assert math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10), (area, actual, expected)
        details["sources-" + mode] = dict(events=result["events"], undetermined=result["undetermined_events"])
        if mode == "probabilities":
            source_ids[0] = source
        passed("Native %s sources: each regional outgoing total equals the engine route table" % mode)

    cfg = RegionalAssemblyConfig(sources=source_ids, regions={a: [a] for a in mapping.values()}, replicates=samples,
                                bin_width=2., seed=13)
    cfg.regions["All islands"] = list(mapping.values())
    service = RegionalAssemblyService(projects)
    bad = deepcopy(cfg)
    bad.sources[1]["clade"] = "Different label for overlapping taxa"
    reject(lambda: service.analyze(project, bad, check_root / "reject-overlap"), "overlap")
    bad = deepcopy(cfg)
    bad.sources[2]["clade"] = bad.sources[0]["clade"]
    reject(lambda: service.analyze(project, bad, check_root / "reject-different-taxa"), "same taxa")
    bad = deepcopy(cfg)
    bad.sources.append(dict(base_source))
    reject(lambda: service.analyze(project, bad, check_root / "reject-duplicate-bsm"), "same BSM")
    passed("Real project rejects overlapping clades, unequal taxa inside one clade and the same BSM with/without sources")
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.resize(1280, 850)
    window.show()
    window._set_current_project(project, restore=False)
    errors = []
    def exception_hook(kind, exc, tb):
        message = "".join(traceback.format_exception(kind, exc, tb))
        errors.append(message)
        (work / "failure.log").write_text(message, encoding="utf-8")
        print(message, file=sys.__stderr__, flush=True)
    sys.excepthook = exception_hook
    def wait():
        deadline = time.monotonic()+120
        while window.regional_assembly_worker is not None:
            assert time.monotonic() < deadline
            QTest.qWait(20)
        assert not errors, errors
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a))):
        dialog = RegionalAssemblyConfigDialog(project, projects, window)
        by_id = {s["object_id"]: s for s in source_ids}
        for row, s in enumerate(dialog.sources):
            if s["object_id"] in by_id:
                chosen = by_id[s["object_id"]]
                s["area_mapping"] = mapping
                dialog.source_table.item(row, 0).setCheckState(Qt.Checked)
                dialog.source_table.item(row, 2).setText(chosen["clade"])
                dialog.source_table.item(row, 3).setText(chosen["group"])
                dialog.source_table.cellWidget(row, 5).setValue(chosen["weight"])
        dialog.add_region("All islands", list(mapping.values()))
        dialog.replicates.setValue(samples)
        dialog.bin_width.setValue(2.)
        dialog.seed.setValue(13)
        selected = dialog.config
        # Table order may differ from the explicitly prepared request.
        assert {s["object_id"] for s in selected.sources} == set(by_id)
        dialog.show()
        QTest.qWait(150)
        assert dialog.grab().save(str(work / "multitree-config.png"))
        dialog.close()
        window.regional_assembly.run(cfg)
        wait()
        run = project.runs[-1]
        assert run.status == "completed", run.error_message
        saved = project.object_by_id(run.output_object_ids[0])
        path = projects.verify_object_path(project, saved)
        combined = RegionalAssemblyService.read(path)
        quotas = [a["selected_histories"] for a in combined["pool_allocations"]]
        assert quotas == [6, 18, 24], quotas
        assert len(combined["pairings"]) == 48
        assert len({p["tree_fingerprint"] for p in read_json(path.parent / "normalized-input.json")["pools"]}) == 3
        # Independent total-accounting oracle: integrate all events directly,
        # without the production binning or aggregation function.
        pools = {p["object_id"]: p for p in read_json(path.parent / "normalized-input.json")["pools"]}
        pairs = {(r["replicate"], r["clade"]): r for r in combined["pairings"]}
        for replicate in range(1, samples+1):
            count = Counter()
            for clade in ("Anolis seven", "Anolis twenty-nine"):
                pair = pairs[replicate, clade]
                events = pools[pair["pool_object_id"]]["histories"][str(pair["sample"])]
                for e in events:
                    if e["kind"] == "root":
                        count["initial_residents"] += 1
                    elif e["kind"] == "node":
                        count["in_situ"] += 1
                    elif e["kind"] == "termination":
                        count["sample_termination"] += 1
            rows = [r for r in combined["joint_rows"] if r["replicate"] == replicate and r["region"] == "All islands" and r["group"] == "All clades"]
            for metric in ("initial_residents", "in_situ", "sample_termination"):
                assert sum(r[metric] for r in rows) == count[metric]
            assert count["in_situ"] == 34 and count["initial_residents"] == 2
            assert all(r["immigration"] == 0 and r["emigration"] == 0 for r in rows)
        figure = window.regional_assembly.dialogs[-1]
        QTest.qWait(150)
        for ext in ("svg", "pdf", "png", "csv"):
            figure.export_to(work / ("multitree." + ext), ext)
        assert figure.grab().save(str(work / "multitree-result.png"))
        for i in range(figure.tabs.count()):
            if figure.tabs.tabText(i) == "History pools":
                figure.tabs.setCurrentIndex(i)
        figure.export_to(work / "pool-allocation-export.csv", "csv")
        QTest.qWait(100)
        assert figure.grab().save(str(work / "multitree-pools.png"))
        figure.close()
        def load_tables():
            window.workspace.show_run(run.run_id)
            deadline = time.monotonic()+60
            while window.workspace.result_text.loading:
                assert time.monotonic() < deadline
                QTest.qWait(20)
        load_tables()
        assert len(window.workspace.result_text._tables) == 3
        allocation_file = path.parent / "pool-allocations.csv"
        allocation_bytes = allocation_file.read_bytes()
        try:
            allocation_file.write_bytes(allocation_bytes+b"tampered")
            load_tables()
            assert not window.workspace.result_text._tables
            assert "pool-allocations.csv" in window.workspace.result_text.message.text()
            allocation_file.write_bytes(allocation_bytes)
            load_tables()
            assert len(window.workspace.result_text._tables) == 3
            allocation_file.unlink()
            load_tables()
            assert not window.workspace.result_text._tables
            assert "pool-allocations.csv" in window.workspace.result_text.message.text()
        finally:
            allocation_file.write_bytes(allocation_bytes)
        load_tables()
        assert len(window.workspace.result_text._tables) == 3
        passed("Loaded result-table cache rejects changed and deleted pool allocation files, then recovers after restoration")
        window.close()
        fresh = MainWindow()
        fresh.show()
        with patch.object(BiogeoCLI, "run", side_effect=AssertionError("Reopen must be offline")):
            reopened = projects.open(root)
            fresh._set_current_project(reopened, restore=False)
            fresh._activate_project_object(saved.object_id)
            deadline = time.monotonic()+120
            while fresh.regional_assembly_worker is not None:
                assert time.monotonic() < deadline
                QTest.qWait(20)
            assert fresh.regional_assembly.dialogs and not errors
            assert fresh.regional_assembly.dialogs[-1].result == combined
            fresh.regional_assembly.dialogs[-1].close()
        fresh.close()
        for owned in (window, fresh):
            owned.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        assert not errors, errors
    details["joint_result"] = str(path)
    details["quotas"] = quotas
    passed("Weighted two-clade GUI run: 24 replicates, 34 splits not 40, all exports and fresh offline reopen")
    passed("All native regional checks completed")


if __name__ == "__main__":
    main()
