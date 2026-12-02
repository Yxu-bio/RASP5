"""Real source-attribution subprocess and project checks; artifacts remain on D:."""
import csv
import hashlib
import json
import os
import shutil
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))
sys.path.insert(0, str(ROOT))

from application.services.biogeo_rs_source_service import BiogeoRSSourceService
from infrastructure.biogeo_rs.cli import BiogeoProtocolError
from infrastructure.biogeo_rs.sources import ASSIGNED, BiogeoRSSourceReader
from application.services.bsm_dispersal_network_service import BSMDispersalNetworkService


def hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def rejected(fn):
    try:
        fn()
    except (RuntimeError, ValueError, FileNotFoundError):
        return
    raise AssertionError("Invalid result/input was accepted")


def model_format_checks(output, package):
    from infrastructure.biogeo_rs.cli import read_key_values
    service = BiogeoRSSourceService()
    tested = []
    for preset in ("dec", "dec+j", "divalike", "divalike+j", "bayarealike", "bayarealike+j"):
        for include in (False, True):
            root = output / (preset + ("_include" if include else "_exclude"))
            root.mkdir()
            template = root / "input"
            service.cli.run(["analysis-template", "--preset", preset, "--mode", "evaluate",
                             "--output-dir", str(template)])
            original_input = package / "example-input"
            for p in original_input.iterdir():
                if p.is_file() and p.name not in ("parameters.tsv", "request.tsv"):
                    shutil.copy2(str(p), str(template / p.name))
            request = read_key_values((original_input / "request.tsv").read_text(encoding="utf-8"))
            request["include_null_range"] = str(include).lower()
            with (template / "analysis.tsv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
                writer.writerow(("key", "value"))
                writer.writerows(request.items())
            fit = root / "fit"
            service.cli.run(["--error-format", "tsv", "analysis-run", "--request",
                             str(template / "analysis.tsv"), "--output-dir", str(fit)])
            baseline = None
            for level, sharded in (("compact", False), ("full", False),
                                   ("compact", True), ("full", True)):
                name = level + ("_sharded" if sharded else "_plain")
                bsm = root / name
                args = ["--error-format", "tsv", "model-bsm", "--analysis-result", str(fit),
                        "--bsm-samples", "16", "--seed", "1234", "--bsm-threads", "auto",
                        "--bsm-output-level", level, "--bsm-output-dir", str(bsm)]
                if sharded:
                    args += ["--bsm-shard-samples", "5"]
                service.cli.run(args)
                run = root / ("source_" + name)
                run.mkdir()
                result = service.analyze(fitted_result=fit, bsm_result=bsm, project_root=root,
                                         run_directory=run, seed=29, threads="auto")
                records = {row["event_id"]: row for row in result["reader"].rows()}
                if baseline is None:
                    baseline = records
                assert records == baseline, (preset, include, name)
                counts = result["reader"].network_result().precomputed_bsm_network_edges
                assert sum(row["anagenetic_count"] + row["founder_count"] for row in counts) == sum(
                    row["assignment_status"] in ASSIGNED for row in records.values())
            tested.append({"preset": preset, "include_null_range": include, "events": len(baseline)})
            print("PASS source assignment:", preset, "include=" + str(include), "all 4 layouts", flush=True)
    (output / "model_formats.json").write_text(json.dumps(tested, indent=2), encoding="utf-8")


def main():
    package = next((Path.home() / "Documents").glob(
        "BGB */dist/biogeo-cli-0.1.2-dev.20260928-x86_64-pc-windows-msvc"))
    output = Path("D:/RASP5_source_checks") / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    project = output / "project Chinese \u6765\u6e90"
    (project / "runs").mkdir(parents=True)
    fit = project / "fit"
    bsm = project / "histories"
    shutil.copytree(str(package / "example-fit"), str(fit))
    shutil.copytree(str(package / "example-bsm"), str(bsm))
    before = hashes(fit), hashes(bsm)
    service = BiogeoRSSourceService()
    for invalid_run in (fit, bsm, project):
        rejected(lambda: service.analyze(
            fitted_result=fit, bsm_result=bsm, project_root=project,
            run_directory=invalid_run, seed=29))
        assert (hashes(fit), hashes(bsm)) == before, "Directory rejection modified an input"
    calls = []
    original = service.cli.run
    def recording(args, **kwargs):
        calls.append(list(args))
        return original(args, **kwargs)
    service.cli.run = recording
    def run(name, seed=29, threads="auto"):
        directory = project / "runs" / name
        directory.mkdir()
        return service.analyze(fitted_result=fit, bsm_result=bsm, project_root=project,
                               seed=seed, threads=threads, run_directory=directory)
    result = run("automatic")
    print("Assignment/deep inspection completed", result["events"], flush=True)
    reader = result["reader"]
    assert result["exe_sha256"] == service.cli.OPTIMIZATION_DEV_SHA256
    direct = output / "direct"
    original(["--error-format", "tsv", "bsm-assign-sources", "--analysis-result", str(fit),
              "--bsm-result", str(bsm), "--seed", "29", "--threads", "1", "--output-dir", str(direct)])
    assert hashes(reader.root) == hashes(direct), "RASP and direct single-thread output differs"
    assert hashes(reader.root) == hashes(package / "example-sources"), "Frozen example differs"
    rows = list(reader.rows())
    network = reader.network_result()
    assigned = sum(row["assignment_status"] in ASSIGNED for row in rows)
    assert sum(e["anagenetic_count"] + e["founder_count"]
               for e in network.precomputed_bsm_network_edges) == assigned
    assert assigned > 0 and any(row["assignment_status"] == "weighted_sampled" for row in rows)
    definitions = BSMDispersalNetworkService()._metric_definitions(reader.SOURCE_METHOD)
    assert "one count" in definitions["total_count"] and "equal allocation" in definitions["total_count"]
    different = run("different-seed", seed=30, threads="3")
    changed = list(different["reader"].rows())
    assert [r["event_id"] for r in rows] == [r["event_id"] for r in changed]
    assert any(a["source_area_index"] != b["source_area_index"] for a, b in zip(rows, changed))
    assert (hashes(fit), hashes(bsm)) == before, "Original inputs were changed"
    assert not any("analysis-run" in c or "model-bsm" in c or "model-workflow" in c for c in calls)
    opened = service.analyze(fitted_result=fit, bsm_result=bsm, project_root=project,
                             source_result=reader.root)
    assert opened["events"] == result["events"]
    print("CLI parity, threads, seeds, network counts and read-only reopen passed", flush=True)
    bad = project / "incomplete"
    shutil.copytree(str(reader.root), str(bad))
    (bad / "complete.tsv").unlink()
    rejected(lambda: service.analyze(fitted_result=fit, bsm_result=bsm,
                                     project_root=project, source_result=bad))
    rejected(lambda: run("negative", seed=-1))
    bad_bsm = project / "wrong-histories"
    shutil.copytree(str(bsm), str(bad_bsm))
    meta = bad_bsm / "metadata.tsv"
    meta.write_text(meta.read_text().replace("seed\t1234", "seed\t1235"), encoding="utf-8")
    assert hashes(bad_bsm) != before[1]
    rejected(lambda: service.analyze(fitted_result=fit, bsm_result=bad_bsm,
                                     project_root=project, source_result=reader.root))
    cancel_service = BiogeoRSSourceService()
    cancelled = []
    cancel_dir = project / "runs/cancelled"
    cancel_dir.mkdir()
    def cancel_run():
        try:
            cancel_service.analyze(fitted_result=fit, bsm_result=bsm, project_root=project,
                                   seed=29, run_directory=cancel_dir)
        except InterruptedError:
            cancelled.append(True)
    worker = threading.Thread(target=cancel_run)
    worker.start()
    deadline = time.monotonic() + 30
    while worker.is_alive() and time.monotonic() < deadline:
        process = cancel_service.cli._process
        if process and "bsm-assign-sources" in process.args:
            cancel_service.cli.cancel()
            break
        time.sleep(0.001)
    worker.join(30)
    assert not worker.is_alive() and cancelled, "Real subprocess cancellation failed"
    assert (hashes(fit), hashes(bsm)) == before
    print("Invalid inputs, wrong binding, incomplete output and cancellation passed", flush=True)
    (output / "checks.json").write_text(json.dumps({
        "engine_version": result["engine_version"], "exe_sha256": result["exe_sha256"],
        "events": result["events"], "assigned_events": assigned,
        "status_counts": result["status_counts"], "actual_workers": result["actual_workers"],
        "input_files_unchanged": True, "direct_cli_byte_parity": True,
        "original_histories_unchanged": True, "cancellation": True,
    }, indent=2), encoding="utf-8")
    model_format_checks(output, package)
    print("PASS: " + str(output), flush=True)
    return output


if __name__ == "__main__":
    main()
