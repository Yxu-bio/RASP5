"""Run one biogeo-rs preset and import its versioned ancestral posteriors."""
import csv
import io
import json
from pathlib import Path

from application.services.biogeo_rs_model_service import BiogeoRSModelService
from infrastructure.biogeo_rs.cli import BiogeoCLI, BiogeoProtocolError, read_key_values
from infrastructure.biogeo_rs.posteriors import (
    BiogeoRSSingleModelPosteriorParser, artifact_sha256_files,
)
from infrastructure.biogeo_rs.input_settings import SCALED_TREE_FORMAT, stage_tree, parse_engine_tree
from infrastructure.tree.tree_reader import TreeReader


class BiogeoRSSingleModelService:
    PRESETS = BiogeoRSModelService.PRESETS

    def __init__(self, cli=None):
        self.cli = cli or BiogeoCLI.current()
        self.inputs = BiogeoRSModelService(self.cli)

    def default_config(self, area_count):
        return self.inputs.default_config(area_count)

    def _prepare_request(self, tree, matrix, source_tree_path, config, root, evaluate_only=False):
        config.validate()
        if evaluate_only:
            table = io.StringIO(config.parameter_tables[config.selected_model])
            table.readline()
            if any(row["mode"] == "free" for row in csv.DictReader(table, delimiter="\t")):
                raise ValueError("Fixed evaluation requires all rates fixed or linked, not free.")
        inputs = root / "inputs"
        inputs.mkdir()
        tree_path, threshold = stage_tree(source_tree_path, inputs, config)
        area_names, rows = self.inputs.dataset_builder._collect_area_names_and_rows(matrix)
        self.inputs.dataset_builder._validate_tree_and_matrix(tree, rows)
        if config.max_range_size > len(area_names):
            raise ValueError("Maximum range size exceeds the number of areas.")
        ranges = inputs / "ranges.tsv"
        with ranges.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["tip"] + area_names)
            for taxon, bits in rows:
                writer.writerow([taxon] + list(bits))
        parameters = root / "parameters.tsv"
        parameters.write_text(config.parameter_tables[config.selected_model], encoding="utf-8")
        request = [
            ("format", "biogeo-analysis-request-v1"), ("mode", "evaluate" if evaluate_only else "optimize"),
            ("tree", tree_path.relative_to(root).as_posix()),
            ("observation", "exact_ranges"), ("ranges", ranges.relative_to(root).as_posix()),
            ("parameters", parameters.name),
            ("max_range_size", str(config.max_range_size)),
            ("include_null_range", str(config.include_null_range).lower()),
            ("root_prior", config.root_prior),
            ("min_branch_length", repr(threshold)),
            ("ancestral_probabilities", "true"), ("split_probabilities", "true"),
            ("optimization_initial_step", repr(config.optimization_initial_step)),
            ("optimization_tolerance", repr(config.optimization_tolerance)),
            ("optimization_max_iterations", str(config.optimization_max_iterations)),
        ]
        if evaluate_only:
            request = [(key, value) for key, value in request if not key.startswith("optimization_")]
        if config.missing_branch_length_fill and not config.root_age:
            request.append(("missing_branch_length_fill", config.missing_branch_length_fill))
        for field, target in self.inputs._stage_modifiers(
                config, area_names, rows, tree_path, inputs).items():
            request.append((field, target.relative_to(root).as_posix()))
        request_path = root / "analysis.tsv"
        BiogeoRSModelService._write_kv(request_path, request)
        return request_path, tree_path

    def analyze(self, *, tree, matrix, source_tree_path, config, run_directory, evaluate_only=False):
        if type(evaluate_only) is not bool:
            raise ValueError("evaluate_only must be a boolean")
        info, digest = self.cli.handshake()
        root = Path(run_directory).resolve()
        root.mkdir(parents=True, exist_ok=True)
        work = root / "biogeo-rs-single"
        work.mkdir()
        request, tree_path = self._prepare_request(tree, matrix, source_tree_path, config, work,
                                                  **({"evaluate_only": True} if evaluate_only else {}))
        (work / "engine-info.json").write_text(json.dumps(
            {"capabilities": info, "exe_sha256": digest}, indent=2) + "\n", encoding="utf-8")
        plan, _ = self.cli.run(
            ["--error-format", "tsv", "analysis-plan", "--request", str(request)],
            stdout_path=work / "plan.stdout.tsv", stderr_path=work / "plan.stderr.log")
        if read_key_values(plan, "biogeo-analysis-plan-v1").get("status") != "valid":
            raise BiogeoProtocolError("biogeo-rs rejected the single-model analysis plan.")
        output = work / "result"
        summary, _ = self.cli.run(
            ["--error-format", "tsv", "--progress-format", "tsv", "analysis-run",
             "--request", str(request), "--output-dir", str(output)],
            stdout_path=work / "run.stdout.tsv", stderr_path=work / "run.stderr.log")
        run = read_key_values(summary, "biogeo-analysis-run-v3")
        if run.get("status") != "complete" or run.get("analysis_result_format") != "biogeo-analysis-result-v3":
            raise BiogeoProtocolError("biogeo-rs did not produce a complete v3 single-model result.")
        inspection, _ = self.cli.run(
            ["--error-format", "tsv", "analysis-result-inspect", "--analysis-result", str(output), "--replay"],
            stdout_path=work / "inspection.stdout.tsv", stderr_path=work / "inspection.stderr.log")
        if read_key_values(inspection, "biogeo-analysis-result-inspection-v2").get("status") != "valid":
            raise BiogeoProtocolError("biogeo-rs result did not pass replay inspection.")
        metadata = read_key_values((output / "metadata.tsv").read_text(encoding="utf-8-sig"),
                                   "biogeo-analysis-result-v3")
        if evaluate_only and (metadata.get("mode") != "evaluate" or metadata.get("optimization_performed") != "false"):
            raise BiogeoProtocolError("Fixed evaluation unexpectedly performed optimization.")
        if not evaluate_only and metadata.get("optimization_converged") != "true":
            raise BiogeoProtocolError("The single-model optimization did not converge; inspect the saved run logs.")
        submitted = read_key_values(request.read_text(encoding="utf-8-sig"), "biogeo-analysis-request-v1")
        if (metadata.get("include_null_range") != str(config.include_null_range).lower() or
                metadata.get("max_range_size") != str(config.max_range_size) or
                metadata.get("root_prior") != config.root_prior or
                float(metadata.get("min_branch_length", "nan")) != float(submitted["min_branch_length"])):
            raise BiogeoProtocolError("The fitted model settings differ from the submitted request.")
        reader = TreeReader()
        reference = parse_engine_tree(reader.read_tree(str(tree_path)))
        result = BiogeoRSSingleModelPosteriorParser(self.cli.executable.parent / "schemas").parse(
            output, reference, config.selected_model)
        result.model_statistics["artifact_sha256"] = artifact_sha256_files(output)
        if config.root_age:
            result.model_statistics["tree_preparation_format"] = SCALED_TREE_FORMAT
        result.run_directory = str(root)
        result.generated_config_path = str(request)
        result.log_paths = [str(work / name) for name in
                            ("plan.stdout.tsv", "plan.stderr.log", "run.stdout.tsv",
                             "run.stderr.log", "inspection.stdout.tsv", "inspection.stderr.log")]
        result.engine_paths = {"biogeo_cli": str(self.cli.executable)}
        result.requested_config = config.to_preset_dict()
        result.effective_parameters = {
            "backend": "biogeo-rs", "model": config.selected_model,
            "engine_version": info["engine_version"], "exe_sha256": digest,
            "lnL": float(metadata["lnL"]), "optimization_converged": None if evaluate_only else True,
            "posterior_location": "branch_top_at_node",
            "engine_short_branch_threshold": float(metadata["min_branch_length"]),
            "root_age": config.root_age, "range_constraints": config.range_constraints,
        }
        if evaluate_only:
            result.effective_parameters.update(optimization_performed=False, analysis_mode="evaluate")
            result.result_note = "Single-model posterior conditional on fixed parameters; no optimization performed."
        return result
