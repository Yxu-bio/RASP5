"""Native multi-area founder and undetermined source accounting, not mocked events."""
import argparse
from collections import Counter
import math
import os
from pathlib import Path
import shutil
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--example", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(runtime)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.biogeo_rs_source_service import BiogeoRSSourceService
    from application.services.regional_assembly_service import RegionalAssemblyService, write_json, digest
    from application.services.regional_assembly_statistics import regional_event
    from infrastructure.regional_assembly.history_reader import load_pool
    from infrastructure.biogeo_rs.cli import BiogeoCLI
    from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader
    from domain.models.regional_assembly_config import RegionalAssemblyConfig
    projects = ProjectService()
    project = projects.create(work / "founder project")
    root = Path(project.root_path)
    cli = BiogeoCLI.current()
    info, sha = cli.handshake()
    source = root / "data/native-input"
    shutil.copytree(str(args.example), str(source))
    inputs = {p.name: digest(p) for p in args.example.iterdir() if p.is_file()}
    fit = root / "runs/fixed-fit"
    cli.run(["--error-format", "tsv", "analysis-run", "--request", str(source / "request.tsv"), "--output-dir", str(fit)],
            stdout_path=work / "fit.tsv", stderr_path=work / "fit.log")
    bsm = root / "runs/compact-shards"
    cli.run(["--error-format", "tsv", "model-bsm", "--analysis-result", str(fit), "--bsm-samples", "256",
             "--seed", "1234", "--bsm-threads", "auto", "--bsm-output-level", "compact",
             "--bsm-shard-samples", "31", "--bsm-output-dir", str(bsm)],
            stdout_path=work / "bsm.tsv", stderr_path=work / "bsm.log")
    def register(name, kind, path, metadata=None, request=""):
        run = projects.begin_analysis_run(project, name, [], requested_config=dict(validation="fixed-parameter native example"))
        item = projects.register_result_object(project, run.run_id, object_type=kind, name=name, result_path=path, metadata=metadata)
        projects.complete_analysis_run(project, run.run_id, generated_config_path=request)
        return item
    item = register("Native multi-area founder fixture", "biogeo_rs_bsm", bsm / "metadata.tsv")
    reader = BiogeoRSBSMReader(bsm, cli.executable.parent / "schemas")
    from infrastructure.biogeo_rs.bsm import _decode
    areas = [_decode(r["area"]) for r in reader.iter_rows("areas.tsv")]
    source_config = dict(object_id=item.object_id, clade="Fixture", group="", weight=1.,
                         area_mapping={a: a for a in areas}, ma_per_unit=1.)
    baseline = load_pool(projects, project, source_config, work / "read-baseline")
    multi = [(sample, event["id"]) for sample, events in baseline["histories"].items() for event in events
             if event["kind"] == "node" and len(event.get("dispersal_targets", [])) > 1]
    assert multi, "Fixture did not generate any multi-area founder events"
    checks = ["Native fixture has %s multi-area founder events in 256 histories" % len(multi)]
    detail = {}
    for mode in ("sample", "probabilities"):
        run = projects.begin_analysis_run(project, "Source " + mode, [item.object_id])
        directory = projects.resolve_relative_path(project, run.run_directory)
        result = BiogeoRSSourceService(cli).analyze(fitted_result=str(fit), bsm_result=str(bsm), project_root=root,
            run_directory=str(directory), allocation_mode=mode, seed=29 if mode == "sample" else None, threads="auto")
        allocated = projects.register_result_object(project, run.run_id, object_type="biogeo_rs_sources", name="Sources " + mode,
            result_path=result["metadata_path"], metadata=dict(source_bsm_object_id=item.object_id))
        projects.complete_analysis_run(project, run.run_id, generated_config_path=result["request_path"])
        selected = dict(source_config, object_id=allocated.object_id)
        pool = load_pool(projects, project, selected, work / ("read-" + mode))
        assert {s: len(e) for s, e in pool["histories"].items()} == {s: len(e) for s, e in baseline["histories"].items()}
        by_event = {(s, e["id"]): e for s, events in pool["histories"].items() for e in events}
        if mode == "sample":
            assert all(by_event[key]["allocation_undetermined"] for key in multi)
            assert all(by_event[key]["routes"] is None for key in multi)
        else:
            assert all(by_event[key]["routes"] and math.isclose(sum(r[2] for r in by_event[key]["routes"]), 1.) for key in multi)
        native = result["reader"].network_result().precomputed_bsm_network_edges
        for area in areas:
            expected = sum(r["anagenetic_count"]+r["founder_count"] for r in native if r["source_area"] == area)
            actual = sum(regional_event(e, {area})["emigration"] for e in by_event.values())
            assert math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10), (area, actual, expected)
        cfg = RegionalAssemblyConfig(sources=[selected], regions={a: [a] for a in areas}, replicates=256, bin_width=.5)
        cfg.regions["All"] = areas
        path = RegionalAssemblyService(projects).analyze(project, cfg, work / ("summary-" + mode))
        summary = RegionalAssemblyService.read(path)
        assert len(summary["pairings"]) == 256
        if mode == "sample":
            assert any(r["unresolved"] > 0 and r["emigration_per_source_lineage_ma"] is None for r in summary["joint_rows"])
            assert any("outgoing routes" in w for w in summary["warnings"])
        else:
            assert not any(r["unresolved"] for r in summary["joint_rows"])
        detail[mode] = dict(events=result["events"], routes=result["route_rows"],
            undetermined=result["undetermined_events"], reasons=dict(Counter(e.get("allocation_reason") for e in by_event.values() if e.get("allocation_undetermined"))))
        checks.append("%s: native route sums, unchanged event count, multi-area founder treatment and saved regional results" % mode)
        print("PASS " + checks[-1], file=sys.__stdout__, flush=True)
    assert inputs == {p.name: digest(p) for p in args.example.iterdir() if p.is_file()}
    write_json(work / "report.json", dict(checks=checks, details=detail, multi_area_founder=len(multi),
        engine_version=info["engine_version"], engine_sha256=sha, fixture_input_hashes=inputs,
        scope="Fixed-parameter native contract fixture, not biological parameter estimation"))


if __name__ == "__main__":
    main()
