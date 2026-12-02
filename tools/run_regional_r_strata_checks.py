"""Read real time-stratified R BSM without refitting in the regional postprocessor."""
import argparse
import csv
import inspect
import os
from pathlib import Path
import subprocess
import socket
import sys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workdir", type=Path, required=True)
    p.add_argument("--tree", type=Path)
    p.add_argument("--matrix", type=Path)
    p.add_argument("--integer-fixture", action="store_true")
    p.add_argument("--heterochronous-fixture", action="store_true")
    a = p.parse_args()
    a.workdir.mkdir(parents=True, exist_ok=True)
    runtime = a.workdir / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(runtime)
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.regional_assembly_service import RegionalAssemblyService, write_json
    from domain.models.regional_assembly_config import RegionalAssemblyConfig
    from infrastructure.regional_assembly.history_reader import load_pool
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from infrastructure.process_launch import no_console_creationflags
    from run_biogeo_rs_r_parity import RUNTIME, configure_r, r_service
    from infrastructure.biogeo_rs.input_settings import parse_engine_tree
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
    if a.integer_fixture:
        a.tree, a.matrix = a.workdir / "integer.tree", a.workdir / "integer.csv"
        a.tree.write_text("((a:1,b:1):1,(c:1,d:1):1);", encoding="utf-8")
        a.matrix.write_text("Name,A,B\na,1,0\nb,0,1\nc,1,0\nd,0,1\n", encoding="utf-8")
    if a.heterochronous_fixture:
        a.tree, a.matrix = a.workdir / "older-tip.tree", a.workdir / "older-tip.csv"
        a.tree.write_text("((a:1,b:0.25):2,(c:1.5,d:1.5):1.5);", encoding="utf-8")
        a.matrix.write_text("Name,A,B\na,1,0\nb,0,1\nc,1,0\nd,0,1\n", encoding="utf-8")
    if a.tree is None or a.matrix is None:
        p.error("Supply --tree and --matrix, or --integer-fixture")
    projects = ProjectService()
    root = a.workdir / "R strata project"
    project = projects.open(root) if (root / projects.MANIFEST_FILENAME).exists() else projects.create(root)
    tree = parse_engine_tree(a.tree.read_text(encoding="utf-8"))
    matrix = CsvMatrixReader().read(str(a.matrix))
    areas, rows = BiogeoRSSingleModelService().inputs.dataset_builder._collect_area_names_and_rows(matrix)
    height = tree.get_farthest_leaf()[1]
    config = configure_r(areas, rows, "DEC", False, len(areas))
    config.cores = 4
    config.period_times = [0., height/2., height+1.]
    rates = (.5, 1.5)
    if a.heterochronous_fixture:
        config.period_times = [0., .5, 1.25, height+1.]
        rates = (.5, 1.5, 1.)
    config.period_matrices = [[[1. if i == j else v for j in areas] for i in areas] for v in rates]
    service = r_service(root / "runs")
    args = config.engine_kwargs()
    files = service.build_run_files(tree=tree, matrix=matrix, run_name="native-r",
        **{k: v for k, v in args.items() if k in inspect.signature(service.build_run_files).parameters})
    bsm = files.workdir / "bsm"
    fixed = a.workdir / "fixed.json"
    write_json(fixed, dict(d=.05, e=.02, j=0.))
    command = [str(RUNTIME / "bin/Rscript.exe"), "--vanilla", str(repo / "tools/biogeo_rs_r_parity_probe.R"),
        "--tree", str(files.tree_path), "--geog", str(files.geog_path), "--areas", str(files.areas_json_path),
        "--model", "DEC", "--max_range_size", str(len(areas)), "--include_null_range", "FALSE", "--null_range_mode", "exclude",
        "--lib", str(RUNTIME / "site-library"), "--out", str(files.output_json_path), "--fixed", str(fixed),
        "--cores", "4", "--bsm_outdir", str(bsm), "--bsm_nummaps", "12", "--bsm_seed", "73", "--bsm_maxnum_maps_to_try", "24"]
    if not (bsm / "bsm_summary.json").is_file():
        env = build_r_subprocess_environment(RUNTIME / "site-library")
        env["RASP_PARITY_WRAPPER"] = str(repo / "engines/biogeobears/bgb_runner.R")
        # Avoid Windows reserved port ranges used by R's random low-port default.
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            env["R_PARALLEL_PORT"] = str(probe.getsockname()[1])
        with (a.workdir / "R.log").open("wb") as log:
            completed = subprocess.run(command, stdout=log, stderr=log, env=env,
                                       creationflags=no_console_creationflags(), timeout=600)
        if a.integer_fixture:
            log_text = (a.workdir / "R.log").read_text(encoding="utf-8", errors="replace")
            assert completed.returncode != 0 and "exactly at a node boundary" in log_text
            assert not (bsm / "bsm_summary.json").exists()
            write_json(a.workdir / "report.json", dict(checks=["Native R rejects an exact node/period boundary before BSM output; no history or time adjustment invented"],
                limitation="BioGeoBEARS section_the_tree requires separation from a node; original times were not changed"))
            print("PASS R exact-node boundary rejection remains explicit", file=sys.__stdout__, flush=True)
            return
        assert completed.returncode == 0, (a.workdir / "R.log").read_text(encoding="utf-8", errors="replace")[-5000:]
    run = projects.begin_analysis_run(project, "Fixed evaluation native R BSM", [], requested_config=config.to_preset_dict())
    item = projects.register_result_object(project, run.run_id, object_type="bsm_event_set", name="Anolis seven, two R periods",
        result_path=bsm / "bsm_summary.json", metadata=dict(bsm_directory=projects.relative_path(project, bsm)))
    projects.complete_analysis_run(project, run.run_id, generated_config_path=files.areas_json_path)
    source = dict(object_id=item.object_id, clade="Anolis seven", group="", ma_per_unit=1., weight=1., area_mapping={s: s for s in areas})
    pool = load_pool(projects, project, source, a.workdir / "read", RUNTIME / "bin/Rscript.exe", RUNTIME / "site-library")
    assert len(pool["histories"]) == 12
    for events in pool["histories"].values():
        assert sum(e["kind"] == "node" for e in events) == len(tree)-1
    def reject_corruption(filename, change, message, label):
        path = bsm / filename
        original = path.read_bytes()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            table = csv.DictReader(stream)
            fields, records = table.fieldnames, list(table)
        change(records)
        try:
            with path.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(records)
            try:
                load_pool(projects, project, source, a.workdir / ("corrupt-"+label), RUNTIME / "bin/Rscript.exe", RUNTIME / "site-library")
            except ValueError as exc:
                assert message in str(exc), str(exc)
            else:
                raise AssertionError("Corrupt R history accepted: " + label)
        finally:
            path.write_bytes(original)
    reject_corruption("bsm_clado_events.csv", lambda rows: rows[0].update(sampled_states_AT_brbots="99999"), "Unknown state", "state")
    reject_corruption("bsm_ana_events.csv", lambda rows: rows[0].update(event_time="99999"), "event times disagree", "time")
    reject_corruption("bsm_clado_events.csv", lambda rows: rows.insert(0, dict(rows[0])), "Duplicate", "piece")
    if a.heterochronous_fixture:
        def corrupt_placeholder(rows):
            row = next(r for r in rows if r["label"] == "b" and r["stratum"] == "1")
            row["anagenetic_events_txt_below_node"] = "unexpected event"
        reject_corruption("bsm_clado_events.csv", corrupt_placeholder, "post-sampling branch content", "placeholder")
        assert pool["provenance"]["ignored_empty_post_sampling_placeholders"] == 12
    cfg = RegionalAssemblyConfig(sources=[source], regions=dict(All=areas), replicates=12, bin_width=.5 if a.heterochronous_fixture else 2.)
    cfg.regions.update({area: [area] for area in areas})
    output = projects.resolve_relative_path(project, run.run_directory) / "regional"
    result_path = RegionalAssemblyService(projects, lambda: RUNTIME / "bin/Rscript.exe", lambda: RUNTIME / "site-library").analyze(project, cfg, output)
    result = RegionalAssemblyService.read(result_path)
    assert all(r["cumulative_in_situ"] == len(tree)-1 for r in result["joint_rows"] if r["younger_ma"] == 0 and r["region"] == "All")
    assert all(r["immigration"] == 0 and r["emigration"] == 0 for r in result["joint_rows"] if r["region"] == "All")
    with (bsm / "bsm_clado_events.csv").open(encoding="utf-8-sig", newline="") as stream:
        native_clado = list(csv.DictReader(stream))
    with (bsm / "bsm_ana_events.csv").open(encoding="utf-8-sig", newline="") as stream:
        native_ana = list(csv.DictReader(stream))
    sample_for_replicate = {r["replicate"]: str(r["sample"]) for r in result["pairings"]}
    # Independent occupancy oracle: directly inspect native piece ranges at
    # each old bin edge, without normalized regional events or their counters.
    for row in result["joint_rows"]:
        sample, age = sample_for_replicate[row["replicate"]], row["older_ma"]
        pieces = [r for r in native_clado if r["sample_id"] == sample]
        native_ages = {r["node"]: float(r["time_bp"]) for r in pieces}
        residents = 0
        for piece in pieces:
            if piece["node.type"] == "root":
                continue
            old = min(native_ages[piece["ancestor"]], float(piece["time_bot"]))
            young = max(native_ages[piece["node"]], float(piece["time_top"]))
            if not young <= age < old:
                continue
            state = piece["sampled_states_AT_brbots_txt"]
            events = sorted([r for r in native_ana if r["sample_id"] == sample and
                             all(r[k] == piece[k] for k in ("node", "stratum", "piecenum"))], key=lambda r: -float(r["abs_event_time"]))
            for e in events:
                if float(e["abs_event_time"]) > age:
                    state = e["new_rangetxt"]
            assert all(len(s) == 1 for s in areas), "This independent fixture oracle uses one-letter native area labels"
            residents += bool(set(state).intersection(cfg.regions[row["region"]]))
        assert row["residents_start"] == residents, (sample, age, row["region"], row["residents_start"], residents)
    if a.heterochronous_fixture:
        assert all(sum(e["kind"] == "termination" for e in events) == 1 for events in pool["histories"].values())
        assert all(r["residents_end"] == 3 for r in result["joint_rows"] if r["younger_ma"] == 0 and r["region"] == "All")
    write_json(a.workdir / "report.json", dict(checks=["R-native %s-period BSM reads all 12 histories" % len(rates), "Whole-archipelago residents and %s splits conserved" % (len(tree)-1),
        "Unknown states, inconsistent piece times and duplicate native pieces rejected; original bytes restored", "Saved result replays without R"],
        independently_checked_occupancy_cells=len(result["joint_rows"]), older_tip_fixture=a.heterochronous_fixture,
        event_count=sum(len(e) for e in pool["histories"].values()), result=str(result_path), provenance=pool["provenance"]))
    print("PASS R-native stratified histories, regional balance and persistence", file=sys.__stdout__, flush=True)


if __name__ == "__main__":
    main()
