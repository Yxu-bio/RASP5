"""Evaluate a saved biogeo-rs fit once to publish its single-model tree posteriors."""
import csv
import hashlib
import json
import math
import shutil
from pathlib import Path

from application.services.biogeo_rs_model_service import BiogeoRSModelService
from infrastructure.biogeo_rs.cli import BiogeoCLI, BiogeoProtocolError, read_key_values
from infrastructure.biogeo_rs.posteriors import (
    BiogeoRSSingleModelPosteriorParser, artifact_sha256_files,
)
from infrastructure.tree.tree_reader import TreeReader
from infrastructure.biogeo_rs.optimization import read_optimization_starts
from infrastructure.biogeo_rs.input_settings import SCHEDULE_COLUMNS, parse_engine_tree


class BiogeoRSPosteriorService:
    def __init__(self, cli=None):
        self.cli = cli or BiogeoCLI.current()

    @staticmethod
    def _replay_inputs(artifact):
        with (Path(artifact) / "inputs.tsv").open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        if not rows or any(not {"role", "required_for_replay", "bytes", "fingerprint"} <= set(row)
                           for row in rows):
            raise BiogeoProtocolError("Invalid fitted-model input manifest.")
        required = []
        artifact = Path(artifact).resolve()
        for row in rows:
            if row["required_for_replay"] != "true":
                continue
            if row["role"] != "dispersal_strata":
                required.append((row["role"], row["bytes"], row["fingerprint"]))
                continue
            # Engine bundles number dependencies by input position. Batch and request-mode
            # evaluation use different filenames; compare schedule contents and dependency bytes.
            path = BiogeoRSModelService._inside(artifact, row["path"])
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, delimiter="\t")
                periods = list(reader)
                columns = tuple(reader.fieldnames or ())
            if columns not in (SCHEDULE_COLUMNS[:5], SCHEDULE_COLUMNS[:7], SCHEDULE_COLUMNS):
                raise BiogeoProtocolError("Unsupported bundled strata columns.")
            for period in periods:
                for field in columns[1:]:
                    relative = period[field]
                    if relative.lower() not in ("-", "none"):
                        dependency = (path.parent / relative).resolve()
                        if artifact not in dependency.parents or not dependency.is_file():
                            raise BiogeoProtocolError("Bundled strata dependency escapes the fitted result.")
                        period[field] = hashlib.sha256(dependency.read_bytes()).hexdigest()
            canonical = json.dumps([columns, periods], sort_keys=True).encode("utf-8")
            required.append((row["role"], str(len(canonical)), hashlib.sha256(canonical).hexdigest()))
        required.sort()
        if not required or not any(role == "tree" for role, _size, _digest in required):
            raise BiogeoProtocolError("The fitted model has no replayable tree input.")
        return required

    def analyze(self, *, comparison_directory, fitted_result, model_name, run_directory):
        info, digest = self.cli.handshake()
        comparison = Path(comparison_directory).resolve() / "biogeo-rs"
        fitted = Path(fitted_result).resolve()
        if comparison not in fitted.parents or not fitted.is_dir():
            raise BiogeoProtocolError("The fitted model is outside its saved comparison run.")
        old = read_key_values((fitted / "metadata.tsv").read_text(encoding="utf-8-sig"))
        if old.get("format") not in ("biogeo-analysis-result-v2", "biogeo-analysis-result-v3"):
            raise BiogeoProtocolError("Unsupported source fitted-result format.")
        if old.get("status") != "complete" or old.get("optimization_converged") != "true":
            raise BiogeoProtocolError("Only a completed, converged fitted model can generate a result tree.")
        source = comparison / "inputs"
        config_path = comparison / "model-config.tsv"
        with config_path.open("r", encoding="utf-8-sig", newline="") as stream:
            if stream.readline().strip() != "biogeo-model-batch-config-v1":
                raise BiogeoProtocolError("Unknown saved model-batch configuration.")
            options = dict((row["option"], row["value"])
                           for row in csv.DictReader(stream, delimiter="\t"))
        known = {"--tree", "--ranges", "--max-range-size", "--include-null-range",
                 "--root-prior", "--min-branch-length", "--initial-step", "--tolerance",
                 "--max-iterations", "--fill-missing-branch-length"}
        known.update(BiogeoRSModelService.MODIFIERS.values())
        if set(options) - known:
            raise BiogeoProtocolError("Unsupported saved model setting: %s" %
                                       ", ".join(sorted(set(options) - known)))
        if not source.is_dir() or "--tree" not in options or "--ranges" not in options:
            raise BiogeoProtocolError("The saved comparison inputs are incomplete.")
        root = Path(run_directory).resolve()
        root.mkdir(parents=True, exist_ok=True)
        request_root = root / "biogeo-rs-posterior"
        request_root.mkdir()
        source_inspection, _ = self.cli.run(
            ["--error-format", "tsv", "analysis-result-inspect",
             "--analysis-result", str(fitted), "--replay"],
            stdout_path=request_root / "source-inspection.stdout.tsv",
            stderr_path=request_root / "source-inspection.stderr.log")
        inspection_fields = read_key_values(source_inspection)
        if (inspection_fields.get("format") not in
                ("biogeo-analysis-result-inspection-v1", "biogeo-analysis-result-inspection-v2") or
                inspection_fields.get("status") != "valid"):
            raise BiogeoProtocolError("The source fitted result failed replay inspection.")
        shutil.copytree(source, request_root / "inputs")
        parameters = request_root / "parameters.tsv"
        shutil.copy2(fitted / "resolved-parameters.tsv", parameters)

        def copied_path(option):
            relative = Path(options[option].replace("/", "\\"))
            candidate = (request_root / relative).resolve()
            if request_root not in candidate.parents or not candidate.is_file():
                raise BiogeoProtocolError("Saved input is outside this run: %s" % option)
            return relative.as_posix()

        request = [
            ("format", "biogeo-analysis-request-v1"), ("mode", "evaluate"),
            ("tree", copied_path("--tree")), ("observation", "exact_ranges"),
            ("ranges", copied_path("--ranges")), ("parameters", parameters.name),
            ("max_range_size", old["max_range_size"]),
            ("include_null_range", old["include_null_range"]),
            ("root_prior", old["root_prior"]),
            ("min_branch_length", old["min_branch_length"]),
            ("ancestral_probabilities", "true"), ("split_probabilities", "true"),
        ]
        if "--fill-missing-branch-length" in options:
            request.append(("missing_branch_length_fill", options["--fill-missing-branch-length"]))
        for field, option in BiogeoRSModelService.MODIFIERS.items():
            if option in options:
                request.append((field, copied_path(option)))
        request_path = request_root / "analysis.tsv"
        BiogeoRSModelService._write_kv(request_path, request)
        plan, _ = self.cli.run(["--error-format", "tsv", "analysis-plan", "--request", str(request_path)],
                               stdout_path=request_root / "plan.stdout.tsv",
                               stderr_path=request_root / "plan.stderr.log")
        if read_key_values(plan, "biogeo-analysis-plan-v1").get("status") != "valid":
            raise BiogeoProtocolError("biogeo-rs rejected the saved fitted-model evaluation.")
        output = request_root / "result"
        summary, _ = self.cli.run(["--error-format", "tsv", "analysis-run", "--request",
                                   str(request_path), "--output-dir", str(output)],
                                  stdout_path=request_root / "run.stdout.tsv",
                                  stderr_path=request_root / "run.stderr.log")
        run = read_key_values(summary, "biogeo-analysis-run-v3")
        if run.get("status") != "complete" or run.get("analysis_result_format") != "biogeo-analysis-result-v3":
            raise BiogeoProtocolError("The single-model posterior run did not complete as v3.")
        inspection, _ = self.cli.run(["--error-format", "tsv", "analysis-result-inspect",
                                      "--analysis-result", str(output), "--replay"],
                                     stdout_path=request_root / "inspection.stdout.tsv",
                                     stderr_path=request_root / "inspection.stderr.log")
        if read_key_values(inspection, "biogeo-analysis-result-inspection-v2").get("status") != "valid":
            raise BiogeoProtocolError("The single-model posterior artifact failed replay inspection.")
        new = read_key_values((output / "metadata.tsv").read_text(encoding="utf-8-sig"),
                              "biogeo-analysis-result-v3")
        if (new.get("model_fingerprint") != old.get("model_fingerprint") or
                new.get("include_null_range") != old.get("include_null_range") or
                self._replay_inputs(output) != self._replay_inputs(fitted) or
                not math.isclose(float(new["lnL"]), float(old["lnL"]), rel_tol=1e-9, abs_tol=1e-8)):
            raise BiogeoProtocolError("Fixed-parameter evaluation differs from the saved fit or its inputs.")
        reference = parse_engine_tree(TreeReader().read_tree(str(request_root / copied_path("--tree"))))
        result = BiogeoRSSingleModelPosteriorParser(self.cli.executable.parent / "schemas").parse(
            output, reference, model_name)
        result.model_statistics["artifact_sha256"] = artifact_sha256_files(output)
        result.model_statistics["optimization_starts"] = read_optimization_starts(
            fitted, self.cli.executable.parent / "schemas", old)
        result.run_directory = str(root)
        result.generated_config_path = str(request_path)
        result.log_paths = [str(request_root / name) for name in
                            ("source-inspection.stderr.log", "plan.stderr.log",
                             "run.stderr.log", "inspection.stderr.log")]
        result.engine_paths = {"biogeo_cli": str(self.cli.executable)}
        result.requested_config = {"backend": "biogeo-rs", "model": model_name,
                                   "source_fitted_result": str(fitted)}
        result.effective_parameters = {"backend": "biogeo-rs", "model": model_name,
                                       "engine_version": info["engine_version"],
                                       "exe_sha256": digest, "lnL": float(new["lnL"]),
                                       "posterior_location": "branch_top_at_node"}
        return result
