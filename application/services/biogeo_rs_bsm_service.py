"""Sample biogeographic stochastic histories from a saved biogeo-rs fit."""
import json
from pathlib import Path

from infrastructure.biogeo_rs.cli import BiogeoCLI, BiogeoProtocolError, read_key_values, validate_schema_fields
from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader


class BiogeoRSBSMService:
    def __init__(self, cli=None):
        self.cli = cli or BiogeoCLI.current()

    def select_cli(self, fitted_result):
        metadata = read_key_values((Path(fitted_result) / "metadata.tsv").read_text(encoding="utf-8-sig"))
        version = metadata.get("format")
        if version not in ("biogeo-analysis-result-v2", "biogeo-analysis-result-v3"):
            raise BiogeoProtocolError("Unsupported fitted model result for biogeo-rs BSM.")
        return version

    def analyze(self, *, fitted_result, samples, seed, threads, run_directory, allow_fixed_evaluation=False):
        if type(allow_fixed_evaluation) is not bool:
            raise ValueError("allow_fixed_evaluation must be a boolean")
        if not 1 <= int(samples) <= 1000000:
            raise ValueError("BSM sample count must be between 1 and 1,000,000.")
        if not 0 <= int(seed) < 2 ** 64:
            raise ValueError("BSM seed is outside the unsigned 64-bit range.")
        if threads != "auto" and not 1 <= int(threads) <= 256:
            raise ValueError("BSM thread count must be auto or between 1 and 256.")
        root = Path(run_directory).resolve()
        project_root = root.parent.parent
        fit = Path(fitted_result).resolve()
        if project_root not in fit.parents:
            raise ValueError("The fitted result must belong to this RASP5 project.")
        if not fit.is_dir():
            raise FileNotFoundError("The saved fitted result is missing: %s" % fit)
        format_name = self.select_cli(fit)
        info, digest = self.cli.handshake()
        if digest not in (BiogeoCLI.BSM_V3_DEV_SHA256, BiogeoCLI.OPTIMIZATION_DEV_SHA256,
                          BiogeoCLI.JOINT_ROUTES_DEV_SHA256):
            raise BiogeoProtocolError("BSM v3 requires a reviewed BSM-capable development CLI.")
        fitted = read_key_values((fit / "metadata.tsv").read_text(encoding="utf-8-sig"),
                                 format_name)
        validate_schema_fields(self.cli.executable.parent / "schemas",
                               format_name, "metadata.tsv", "key", fitted)
        fixed_evaluation = (allow_fixed_evaluation and fitted.get("mode") == "evaluate"
                            and fitted.get("optimization_performed") == "false")
        if (fitted.get("status") != "complete" or (not fixed_evaluation and (
                fitted.get("optimization_converged") != "true" or
                int(fitted.get("optimization_converged_starts", 0)) < 1))):
            raise ValueError("BSM requires a complete, converged fitted-model result.")
        fit_stdout, _ = self.cli.run([
            "--error-format", "tsv", "analysis-result-inspect",
            "--analysis-result", str(fit), "--replay"])
        fitted_inspection = read_key_values(fit_stdout)
        if fitted_inspection.get("format") not in (
                "biogeo-analysis-result-inspection-v1",
                "biogeo-analysis-result-inspection-v2"):
            raise BiogeoProtocolError("Unknown biogeo-rs fit inspection format.")
        if fitted_inspection.get("status") != "valid":
            raise BiogeoProtocolError("The saved biogeo-rs fit could not be replayed.")
        directory = root / "biogeo-rs-bsm"
        directory.mkdir()
        request = {
            "format": "rasp5_biogeo_rs_bsm_request_v1",
            "source_fit": fit.relative_to(project_root).as_posix(),
            "samples": int(samples), "seed": int(seed), "threads": str(threads),
            "output_level": "compact", "result_format": "biogeo-bsm-compact-tsv-v3",
            "backend": "biogeo-rs",
            "engine_version": info["engine_version"], "exe_sha256": digest,
        }
        if fixed_evaluation:
            request.update(source_analysis_mode="evaluate", optimization_performed=False)
        request_path = directory / "request.json"
        request_path.write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
        output = directory / "result"
        self.cli.run([
            "--error-format", "tsv", "model-bsm",
            "--analysis-result", str(fit), "--bsm-samples", str(samples),
            "--bsm-output-dir", str(output), "--bsm-output-level", "compact",
            "--bsm-threads", str(threads), "--seed", str(seed),
        ], stdout_path=directory / "run.stdout.tsv", stderr_path=directory / "run.stderr.log")
        inspection, _ = self.cli.run([
            "--error-format", "tsv", "bsm-inspect", "--bsm-result", str(output), "--deep"],
            stdout_path=directory / "inspect.stdout.tsv",
            stderr_path=directory / "inspect.stderr.log")
        inspected = read_key_values(inspection, "biogeo-bsm-inspection-v1")
        reader = BiogeoRSBSMReader(output, self.cli.executable.parent / "schemas")
        metadata = reader.metadata
        if (inspected.get("status") != "valid" or inspected.get("validation") != "deep" or
                inspected.get("run_status") != "complete" or metadata.get("status") != "complete" or
                reader.format != "biogeo-bsm-compact-tsv-v3" or
                metadata.get("output_level") != "compact" or
                metadata.get("engine_version") != info["engine_version"] or
                metadata.get("analysis_result_fingerprint") != fitted_inspection.get("analysis_result_fingerprint") or
                metadata.get("seed") != str(seed) or
                int(metadata.get("completed_samples", -1)) != int(samples) or
                int(inspected.get("completed_samples", -1)) != int(samples)):
            raise BiogeoProtocolError("BSM did not pass deep inspection as a complete result.")
        if sum(1 for _ in reader.count_rows()) != samples:
            raise BiogeoProtocolError("BSM event-count rows do not match the sample count.")
        return {
            "metadata_path": str(output / "metadata.tsv"),
            "result_dir": str(output),
            "request_path": str(request_path),
            "log_paths": [str(directory / name) for name in (
                "run.stdout.tsv", "run.stderr.log", "inspect.stdout.tsv", "inspect.stderr.log")],
            "engine_version": info["engine_version"], "exe_sha256": digest,
            "completed_samples": int(samples),
            "completed_anagenetic_events": int(metadata["completed_anagenetic_events"]),
            "result_format": reader.format,
        }
