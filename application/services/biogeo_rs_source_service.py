"""Run conditional source attribution using saved fits and BSM, without refitting."""
import json
from pathlib import Path

from infrastructure.biogeo_rs.cli import (
    BiogeoCLI, BiogeoProtocolError, read_key_values, validate_schema_fields,
)
from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader
from infrastructure.biogeo_rs.sources import BiogeoRSSourceReader


class BiogeoRSSourceService:
    def __init__(self, cli=None):
        self.cli = cli or BiogeoCLI.current()

    @staticmethod
    def resolve_input(project_root, relative):
        root = Path(project_root).resolve()
        path = (root / relative).resolve()
        if root not in path.parents or not path.is_dir():
            raise ValueError("The saved source input is missing or outside this project: %s" % relative)
        return path

    def analyze(self, *, fitted_result, bsm_result, project_root, seed=None,
                threads="auto", run_directory=None, source_result=None,
                allocation_mode="sample"):
        if allocation_mode not in ("sample", "probabilities"):
            raise ValueError("Unknown source allocation mode: %s" % allocation_mode)
        root = Path(project_root).resolve()
        fit = self.resolve_input(root, fitted_result)
        bsm = self.resolve_input(root, bsm_result)
        directory = None
        request_path = None
        logs = []
        if source_result is None:
            if allocation_mode == "sample":
                if seed is None or not 0 <= int(seed) < 2 ** 64:
                    raise ValueError("Source seed must be an unsigned 64-bit integer.")
            elif seed is not None:
                raise ValueError("Probability allocation does not use a source seed.")
            if threads != "auto" and not 1 <= int(threads) <= 4096:
                raise ValueError("Source threads must be auto or between 1 and 4096.")
            run = self.resolve_input(root, run_directory)
            if (run in (fit, bsm) or run in fit.parents or run in bsm.parents or
                    fit in run.parents or bsm in run.parents):
                raise ValueError("Source attribution needs an independent run directory.")
            directory = run / "biogeo-rs-sources"
            directory.mkdir()
            output = directory / "result"
        else:
            output = self.resolve_input(root, source_result)
        info, digest = self.cli.handshake()
        if digest not in (BiogeoCLI.SOURCES_DEV_SHA256, BiogeoCLI.OPTIMIZATION_DEV_SHA256,
                          BiogeoCLI.JOINT_ROUTES_DEV_SHA256):
            raise BiogeoProtocolError("Source attribution requires a reviewed source-capable development CLI.")
        if allocation_mode == "probabilities" and digest != BiogeoCLI.JOINT_ROUTES_DEV_SHA256:
            raise BiogeoProtocolError("Joint route probabilities require the reviewed 0.1.7 CLI.")
        reader = BiogeoRSBSMReader(bsm, self.cli.executable.parent / "schemas")
        if reader.version != 3 or reader.metadata.get("output_level") not in ("full", "compact"):
            raise ValueError("Sources require saved v3 full or compact histories. Generate new histories from the saved fit.")
        if not reader.metadata.get("analysis_result_fingerprint"):
            raise ValueError("These histories are not bound to a saved fitted model.")
        run_result = None
        if directory:
            request_path = directory / "request.json"
            request = {
                "format": ("rasp5_biogeo_rs_sources_request_v2" if allocation_mode == "probabilities"
                           else "rasp5_biogeo_rs_sources_request_v1"),
                "source_fit": fit.relative_to(root).as_posix(),
                "source_bsm": bsm.relative_to(root).as_posix(),
                "source_seed": int(seed) if seed is not None else None,
                "allocation_mode": allocation_mode, "threads": str(threads),
                "backend": "biogeo-rs", "engine_version": info["engine_version"],
                "exe_sha256": digest,
            }
            request_path.write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
            logs = [str(directory / name) for name in (
                "run.stdout.tsv", "run.stderr.log", "inspect.stdout.tsv", "inspect.stderr.log")]
            args = [
                "--error-format", "tsv", "bsm-assign-sources",
                "--analysis-result", str(fit), "--bsm-result", str(bsm),
            ]
            if allocation_mode == "probabilities":
                args += ["--allocation-mode", "probabilities"]
            else:
                args += ["--seed", str(seed)]
            args += ["--threads", str(threads), "--output-dir", str(output)]
            stdout, _ = self.cli.run(args, stdout_path=logs[0], stderr_path=logs[1])
            expected_version = "v2" if allocation_mode == "probabilities" else "v1"
            run_result = read_key_values(stdout, "biogeo-bsm-source-attribution-run-" + expected_version)
            validate_schema_fields(self.cli.executable.parent / "schemas",
                                   run_result["format"], "stdout", "key", run_result)
            expected_seed = "NA" if seed is None else str(seed)
            if run_result.get("status") != "completed" or run_result.get("source_seed") != expected_seed:
                raise BiogeoProtocolError("Source assignment did not report a completed run.")
            if int(run_result["actual_workers"]) < 1 or run_result["deep"] not in ("true", "false"):
                raise BiogeoProtocolError("Invalid source run controls.")
        # Reopening also checks all input bindings off the GUI thread. Inspection does
        # not modify the fit, the histories, or the source artifact.
        stdout, _ = self.cli.run([
            "--error-format", "tsv", "bsm-sources-inspect",
            "--analysis-result", str(fit), "--bsm-result", str(bsm),
            "--source-result", str(output), "--deep",
        ], stdout_path=logs[2] if logs else None, stderr_path=logs[3] if logs else None)
        expected_version = "v2" if allocation_mode == "probabilities" else "v1"
        inspection = read_key_values(stdout, "biogeo-bsm-source-inspection-" + expected_version)
        validate_schema_fields(self.cli.executable.parent / "schemas",
                               inspection["format"], "stdout", "key", inspection)
        if inspection.get("status") != "valid" or inspection.get("deep") != "true":
            raise BiogeoProtocolError("Source attribution did not pass deep inspection.")
        sources = BiogeoRSSourceReader(output, reader)
        if (sources.probability_allocation != (allocation_mode == "probabilities") or
                inspection.get("source_seed") != sources.metadata["source_seed"] or
                int(inspection.get("events", -1)) != int(sources.complete["events"]) or
                int(inspection.get("undetermined_events", -1)) != int(
                    sources.complete.get("status.undetermined", 0))):
            raise BiogeoProtocolError("Source inspection and completed result disagree.")
        if run_result and (run_result["events"] != inspection["events"] or
                           run_result["source_seed"] != inspection["source_seed"]):
            raise BiogeoProtocolError("Source run and inspection disagree.")
        if self.cli.cancel_requested:
            raise InterruptedError("Source attribution cancelled before registration.")
        return {
            "reader": sources, "metadata_path": str(output / "metadata.tsv"),
            "request_path": str(request_path) if request_path else "", "log_paths": logs,
            "engine_version": info["engine_version"], "exe_sha256": digest,
            "actual_workers": run_result.get("actual_workers") if run_result else None,
            "source_seed": int(sources.metadata["source_seed"]) if allocation_mode == "sample" else None,
            "allocation_mode": allocation_mode,
            "route_rows": int(sources.complete.get("route_rows", 0)),
            "completed_samples": reader.sample_count,
            "events": int(sources.complete["events"]),
            "undetermined_events": int(sources.complete.get("status.undetermined", 0)),
            "status_counts": {key[7:]: int(value) for key, value in sources.complete.items()
                              if key.startswith("status.")},
        }
