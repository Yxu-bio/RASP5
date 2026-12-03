"""Project-facing six-model comparison using one biogeo-rs workflow request."""
import csv
import json
import math
import shutil
import tempfile
from pathlib import Path
from time import sleep

from application.services.dec_dataset_builder import DECDatasetBuilder
from domain.models.biogeo_rs_config import BiogeoRSConfig
from domain.models.biogeobears_model_test_result import (
    BioGeoBEARSModelTestLRTEntry, BioGeoBEARSModelTestResult, BioGeoBEARSModelTestRow,
)
from infrastructure.biogeo_rs.cli import (
    BiogeoCLI, BiogeoProtocolError, read_key_values, read_sectioned_comparison,
    read_sectioned_tsv, stable_file_fingerprint, validate_schema_fields,
)
from infrastructure.biogeo_rs.visual_strata import write_visual_modifiers, write_visual_strata
from infrastructure.biogeo_rs.optimization import read_optimization_starts
from infrastructure.biogeo_rs.input_settings import stage_tree, apply_range_constraints


class BiogeoRSModelService:
    PRESETS = {
        "DEC": "dec", "DEC+J": "dec+j", "DIVALIKE": "divalike",
        "DIVALIKE+J": "divalike+j", "BAYAREALIKE": "bayarealike",
        "BAYAREALIKE+J": "bayarealike+j",
    }
    MODIFIERS = {
        "dispersal_strata": "--dispersal-strata",
        "dispersal_multipliers": "--dispersal-multipliers",
        "distance_matrix": "--distance-matrix",
        "environment_distance_matrix": "--environment-distance-matrix",
        "extirpation_multipliers": "--extirpation-multipliers",
        "area_sizes": "--area-sizes",
    }
    COMPARISON_COLUMNS = (
        "model_id", "analysis_result", "converged", "converged_starts", "numparams",
        "tips", "lnL", "eligible", "AIC", "delta_AIC", "AIC_weight", "AIC_rank",
        "AICc", "delta_AICc", "AICc_weight", "AICc_rank",
    )

    def __init__(self, cli=None):
        self.cli = cli or BiogeoCLI.current()
        self.dataset_builder = DECDatasetBuilder()

    def default_config(self, area_count):
        self.cli.handshake()
        tables = {}
        with tempfile.TemporaryDirectory(prefix="rasp-biogeo-template-") as temporary:
            for model, preset in self.PRESETS.items():
                directory = Path(temporary) / preset
                stdout, _stderr = self.cli.run([
                    "--error-format", "tsv", "analysis-template", "--preset", preset,
                    "--mode", "optimize", "--output-dir", str(directory),
                ])
                read_key_values(stdout, "biogeo-analysis-template-v1")
                request = read_key_values((directory / "analysis.tsv").read_text(encoding="utf-8-sig"),
                                          "biogeo-analysis-request-v1")
                tables[model] = (directory / request["parameters"]).read_text(encoding="utf-8-sig")
            defaults = read_key_values((Path(temporary) / "dec" / "analysis.tsv").read_text(encoding="utf-8-sig"),
                                       "biogeo-analysis-request-v1")
        return BiogeoRSConfig(
            max_range_size=int(area_count), include_null_range=defaults["include_null_range"] == "true",
            root_prior=defaults["root_prior"], min_branch_length=float(defaults["min_branch_length"]),
            comparison_criterion="aic",
            optimization_initial_step=float(defaults["optimization_initial_step"]),
            optimization_tolerance=float(defaults["optimization_tolerance"]),
            optimization_max_iterations=int(defaults["optimization_max_iterations"]),
            parameter_tables=tables,
        )

    @staticmethod
    def _write_kv(path, values):
        with Path(path).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["key", "value"])
            writer.writerows(values)

    @staticmethod
    def _number(value):
        if value == "NA":
            return None
        number = float(value)
        if not math.isfinite(number):
            raise BiogeoProtocolError("Non-finite biogeo-rs comparison number.")
        return number

    @staticmethod
    def _inside(root, relative):
        candidate = (root / relative).resolve()
        if candidate == root.resolve() or root.resolve() not in candidate.parents:
            raise BiogeoProtocolError("biogeo-rs artifact path escapes its run directory.")
        return candidate

    def _copy_modifier(self, name, source, destination):
        source = Path(source).resolve()
        if not source.is_file():
            raise FileNotFoundError("Geographic modifier does not exist: %s" % source)
        target_dir = destination / name
        target_dir.mkdir()
        target = target_dir / source.name
        shutil.copy2(str(source), str(target))
        if name == "dispersal_strata":
            with source.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader((line for line in stream if line.strip()
                                        and not line.lstrip().startswith("#")), delimiter="\t")
                records = list(reader)
                columns = reader.fieldnames
            for record in records:
                for field in ("matrix", "distance_matrix", "environment_distance_matrix",
                              "area_sizes", "areas_allowed", "areas_adjacency", "allowed_ranges"):
                    dependency = str(record.get(field, "")).strip()
                    if not dependency or dependency.lower() in ("-", "none"):
                        continue
                    dep_path = (source.parent / dependency).resolve()
                    if dep_path.parent != source.parent or not dep_path.is_file():
                        raise ValueError("Strata dependency must be a sibling file: %s" % dependency)
                    if dep_path.name == source.name:
                        raise ValueError("Strata dependency cannot overwrite its source file.")
                    shutil.copy2(str(dep_path), str(target_dir / dep_path.name))
                    record[field] = dep_path.name
            # The staged schedule must refer to staged files, including absolute sibling inputs.
            with target.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=columns, delimiter="\t", lineterminator="\n")
                writer.writeheader()
                writer.writerows(records)
        return target

    def _stage_modifiers(self, config, area_names, rows, tree_path, inputs):
        paths = (write_visual_modifiers(config.visual_modifiers, area_names,
                                       inputs / "visual-modifiers")
                 if config.visual_modifiers else {})
        if config.visual_strata:
            paths["dispersal_strata"] = write_visual_strata(
                config.visual_strata, area_names, inputs / "visual-strata")
        for name in self.MODIFIERS:
            if config.modifier_paths.get(name):
                paths[name] = self._copy_modifier(name, config.modifier_paths[name], inputs)
        schedule = apply_range_constraints(config, area_names, rows, tree_path, inputs,
                                           paths.get("dispersal_strata"))
        if schedule is not None:
            paths["dispersal_strata"] = schedule
        return paths

    def _prepare_request(self, tree, matrix, source_tree_path, config, run_root):
        config.validate()
        inputs = run_root / "inputs"
        parameters = run_root / "parameters"
        inputs.mkdir()
        parameters.mkdir()
        tree_path, threshold = stage_tree(source_tree_path, inputs, config)
        area_names, rows = self.dataset_builder._collect_area_names_and_rows(matrix)
        self.dataset_builder._validate_tree_and_matrix(tree, rows)
        if config.max_range_size > len(area_names):
            raise ValueError("Maximum range size exceeds the number of areas.")
        range_path = inputs / "ranges.tsv"
        with range_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["tip"] + area_names)
            for taxon, bits in rows:
                writer.writerow([taxon] + list(bits))
        manifest = run_root / "models.tsv"
        with manifest.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["biogeo-model-batch-manifest-v1"])
            writer.writerow(["model_id", "parameters"])
            for model in self.PRESETS:
                path = parameters / (self.PRESETS[model].replace("+", "j") + ".tsv")
                path.write_text(config.parameter_tables[model], encoding="utf-8")
                writer.writerow([model, "parameters/" + path.name])
        config_lines = [
            ["--tree", "inputs/" + tree_path.name],
            ["--ranges", "inputs/ranges.tsv"],
            ["--max-range-size", str(config.max_range_size)],
            ["--root-prior", config.root_prior],
            ["--min-branch-length", repr(threshold)],
            ["--initial-step", repr(config.optimization_initial_step)],
            ["--tolerance", repr(config.optimization_tolerance)],
            ["--max-iterations", str(config.optimization_max_iterations)],
        ]
        if config.include_null_range:
            config_lines.append(["--include-null-range", "true"])
        if config.missing_branch_length_fill and not config.root_age:
            config_lines.append(["--fill-missing-branch-length", config.missing_branch_length_fill])
        for name, path in self._stage_modifiers(config, area_names, rows, tree_path, inputs).items():
            config_lines.append([self.MODIFIERS[name], path.relative_to(run_root).as_posix()])
        model_config = run_root / "model-config.tsv"
        with model_config.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["biogeo-model-batch-config-v1"])
            writer.writerow(["option", "value"])
            writer.writerows(config_lines)
        request = run_root / "workflow.tsv"
        self._write_kv(request, [
            ("format", "biogeo-model-workflow-request-v1"),
            ("models", manifest.name), ("config", model_config.name),
            ("comparison_criterion", config.comparison_criterion),
            ("bsm_selection", "none"),
        ])
        return request

    def analyze(self, *, tree, matrix, source_tree_path, config, run_directory, progress_callback=None):
        info, digest = self.cli.handshake()
        root = Path(run_directory).resolve()
        root.mkdir(parents=True, exist_ok=True)
        rust = root / "biogeo-rs"
        rust.mkdir()
        request = self._prepare_request(tree, matrix, source_tree_path, config, rust)
        plan_stdout, _ = self.cli.run(
            ["--error-format", "tsv", "model-workflow-plan", "--request", str(request)],
            stdout_path=rust / "plan.stdout.tsv", stderr_path=rust / "plan.stderr.log")
        plan = read_key_values(plan_stdout, "biogeo-model-workflow-plan-v1")
        if plan.get("status") != "valid" or int(plan.get("candidate_models", -1)) != 6:
            raise BiogeoProtocolError("biogeo-rs did not accept the six-model plan.")
        (rust / "engine-info.json").write_text(json.dumps(
            {"capabilities": info, "exe_sha256": digest}, indent=2) + "\n", encoding="utf-8")

        def on_progress(line):
            fields = line.split("\t")
            if len(fields) != 14:
                raise BiogeoProtocolError("Unsupported biogeo-rs progress row.")
            if progress_callback and fields[2] in ("unit_started", "unit_completed", "unit_failed"):
                progress_callback(int(fields[6] or 0), int(fields[7] or 6),
                                  "%s: %s" % (fields[5], fields[2]))

        output = rust / "workflow-result"
        stdout, _ = self.cli.run(
            ["--error-format", "tsv", "--progress-format", "tsv", "model-workflow",
             "--request", str(request), "--output-dir", str(output)],
            stdout_path=rust / "run.stdout.tsv", stderr_path=rust / "run.stderr.log",
            progress=on_progress)
        run = read_key_values(stdout, "biogeo-model-workflow-run-v1")
        if run.get("status") != "complete" or run.get("candidate_models") != "6":
            raise BiogeoProtocolError("biogeo-rs workflow did not report complete six-model output.")
        if progress_callback:
            progress_callback(0, 0, "Validating comparison files")
        result = self._import_result(output, config)
        result.run_directory = str(root)
        result.generated_config_path = str(request)
        result.log_paths = [str(rust / "plan.stderr.log"), str(rust / "run.stderr.log"),
                            str(rust / "run.stdout.tsv")]
        result.engine_paths = {"biogeo_cli": str(self.cli.executable)}
        result.engine_version = info["engine_version"]
        result.engine_sha256 = digest
        result.backend = "biogeo-rs"
        return result

    def _import_result(self, root, config):
        schemas = self.cli.executable.parent / "schemas"
        submitted = root.parent
        for generated, requested in (
                ("source-request.tsv", "workflow.tsv"),
                ("source-models.tsv", "models.tsv"),
                ("source-model-config.tsv", "model-config.tsv")):
            if (root / generated).read_bytes() != (submitted / requested).read_bytes():
                raise BiogeoProtocolError("Engine saved a different workflow request: %s" % generated)
        with (submitted / "model-config.tsv").open(encoding="utf-8-sig", newline="") as stream:
            if stream.readline().strip() != "biogeo-model-batch-config-v1":
                raise BiogeoProtocolError("Unknown submitted model-batch configuration.")
            options = {row["option"]: row["value"] for row in csv.DictReader(stream, delimiter="\t")}
        expected_threshold = float(options["--min-branch-length"]) if config.root_age else config.min_branch_length
        metadata = read_key_values((root / "metadata.tsv").read_text(encoding="utf-8-sig"),
                                   "biogeo-model-workflow-result-v1")
        complete = read_key_values((root / "complete.tsv").read_text(encoding="utf-8-sig"),
                                   "biogeo-model-workflow-completion-v1")
        validate_schema_fields(schemas, "biogeo-model-workflow-result-v1",
                               "metadata.tsv", "key", metadata)
        validate_schema_fields(schemas, "biogeo-model-workflow-result-v1",
                               "complete.tsv", "key", complete)
        if (complete.get("status") != "complete" or
                metadata.get("request_fingerprint") != complete.get("request_fingerprint") or
                metadata.get("comparison_criterion") != config.comparison_criterion or
                complete.get("candidate_models") != "6" or complete.get("bsm_status") != "skipped"):
            raise BiogeoProtocolError("Incomplete or inconsistent biogeo-rs workflow result.")
        comparison_path = self._inside(root, complete["comparison_file"])
        average_path = self._inside(root, complete["model_average_file"])
        selection_path = self._inside(root, complete["selection_file"])
        def checkpoint():
            if self.cli.cancel_requested:
                raise InterruptedError("Cancelled while validating comparison files.")
            # A CPU-bound Python worker can otherwise starve Qt's callbacks.
            sleep(0.001)

        for path, field in ((comparison_path, "comparison_fingerprint"),
                            (average_path, "model_average_fingerprint"),
                            (selection_path, "selection_fingerprint")):
            if stable_file_fingerprint(path, checkpoint) != complete.get(field):
                raise BiogeoProtocolError("biogeo-rs completion fingerprint mismatch: %s" % field)
        header, sections = read_sectioned_comparison(comparison_path)
        validate_schema_fields(schemas, "biogeo-model-comparison-v3", "preamble", "key", header)
        for name, (section_columns, _section_rows) in sections.items():
            validate_schema_fields(schemas, "biogeo-model-comparison-v3",
                                   name, "column", section_columns)
        columns, records = sections["model_comparison"]
        if tuple(columns) != self.COMPARISON_COLUMNS or int(header["models"]) != 6 or len(records) != 6:
            raise BiogeoProtocolError("Unknown biogeo-rs comparison columns or row count.")
        result = BioGeoBEARSModelTestResult()
        result.backend = "biogeo-rs"
        result.result_note = "biogeo-rs six-model comparison; criteria and weights are engine outputs."
        result.criterion_used = "AICc" if config.comparison_criterion == "aicc" else "AIC"
        result.model_average_path = str(average_path)
        average_header, average_sections = read_sectioned_tsv(
            average_path, "biogeo-model-averaged-ancestral-ranges-v2",
            ("model_weights", "nodes", "split_nodes", "areas", "states",
             "ancestral_state_probabilities", "split_scenarios",
             "cladogenetic_split_probabilities"), retain_sections=(), checkpoint=checkpoint)
        validate_schema_fields(schemas, "biogeo-model-averaged-ancestral-ranges-v2",
                               "preamble", "key", average_header)
        for name, (section_columns, _section_rows) in average_sections.items():
            validate_schema_fields(schemas, "biogeo-model-averaged-ancestral-ranges-v2",
                                   name, "column", section_columns)
        if average_header.get("source_model_comparison_format") != "biogeo-model-comparison-v3":
            raise BiogeoProtocolError("Model average does not match the comparison format.")
        if average_header.get("status") not in ("available", "unavailable"):
            raise BiogeoProtocolError("Unknown model-average availability status.")
        if average_header["status"] == "unavailable":
            result.warnings.append("Engine model-averaged ancestral probabilities are unavailable.")
        result.teststable_path = str(comparison_path)
        by_id = {}
        for record in records:
            model = record["model_id"]
            if model not in self.PRESETS or model in by_id:
                raise BiogeoProtocolError("Unknown or duplicate biogeo-rs model ID: %s" % model)
            artifact = self._inside(root / "model-batch", record["analysis_result"])
            submitted_table = submitted / "parameters" / (
                self.PRESETS[model].replace("+", "j") + ".tsv")
            if (artifact / "source-parameters.tsv").read_bytes() != submitted_table.read_bytes():
                raise BiogeoProtocolError("Engine saved different model parameters: %s" % model)
            model_meta = read_key_values((artifact / "metadata.tsv").read_text(encoding="utf-8-sig"))
            model_format = model_meta.get("format")
            if model_format not in ("biogeo-analysis-result-v2", "biogeo-analysis-result-v3"):
                raise BiogeoProtocolError("Unsupported fitted-model result format: %s" % model_format)
            validate_schema_fields(schemas, model_format, "metadata.tsv", "key", model_meta)
            if (model_meta.get("status") != "complete" or
                    model_meta.get("include_null_range") != str(config.include_null_range).lower() or
                    model_meta.get("max_range_size") != str(config.max_range_size) or
                    model_meta.get("root_prior") != config.root_prior or
                    float(model_meta.get("min_branch_length", "nan")) != expected_threshold):
                raise BiogeoProtocolError("Model artifact settings differ from the submitted request: %s" % model)
            inspect, _ = self.cli.run([
                "--error-format", "tsv", "analysis-result-inspect", "--analysis-result", str(artifact), "--replay"])
            inspected = read_key_values(inspect)
            expected_inspection = ("biogeo-analysis-result-inspection-v2" if model_format.endswith("-v3")
                                   else "biogeo-analysis-result-inspection-v1")
            if inspected.get("format") != expected_inspection or inspected.get("status") != "valid":
                raise BiogeoProtocolError("biogeo-rs model replay failed: %s" % model)
            row = BioGeoBEARSModelTestRow(model_name=model, display_name="biogeo-rs " + model)
            row.success = record["eligible"] == "true"
            row.converged = record["converged"] == "true"
            if row.success and not row.converged:
                raise BiogeoProtocolError("Engine marked a nonconverged model eligible.")
            row.converged_starts = int(record["converged_starts"])
            row.log_likelihood = self._number(record["lnL"])
            if (model_meta.get("optimization_converged") != str(row.converged).lower() or
                    int(model_meta.get("optimization_converged_starts", -1)) != row.converged_starts or
                    not math.isclose(float(model_meta["lnL"]), row.log_likelihood,
                                     rel_tol=1e-10, abs_tol=1e-10)):
                raise BiogeoProtocolError("Comparison and fitted model diagnostics disagree: %s" % model)
            row.num_params = int(record["numparams"])
            row.sample_size = int(record["tips"])
            row.aic = self._number(record["AIC"])
            row.aicc = self._number(record["AICc"])
            row.delta_aic = self._number(record["delta_AIC"])
            row.delta_aicc = self._number(record["delta_AICc"])
            row.weight = self._number(record["AICc_weight" if config.comparison_criterion == "aicc"
                                              else "AIC_weight"])
            row.workdir = str(artifact)
            row.artifact_path = str(artifact)
            row.parameters = self._read_parameters(artifact / "resolved-parameters.tsv")
            row.optimization_starts = read_optimization_starts(artifact, schemas, model_meta)
            if not row.converged:
                result.warnings.append("%s did not converge; it is not eligible for model weight." % model)
            result.rows.append(row)
            by_id[model] = row
        if set(by_id) != set(self.PRESETS):
            raise BiogeoProtocolError("The comparison omitted candidate models.")
        result.effective_model_count = sum(row.success for row in result.rows)
        result.failed_model_count = 6 - result.effective_model_count
        rank_field = "AICc_rank" if config.comparison_criterion == "aicc" else "AIC_rank"
        winners = [record["model_id"] for record in records
                   if record["eligible"] == "true" and record[rank_field] == "1"]
        if len(winners) == 1:
            result.best_model_name = winners[0]
            result.best_display_name = by_id[winners[0]].display_name
        elif len(winners) > 1:
            result.warnings.append("The engine reports a rank-1 tie; no single model is recommended.")
        elif config.comparison_criterion == "aicc" and not any(
                row.weight is not None for row in result.rows if row.success):
            result.warnings.append(
                "AICc weights and ranking are unavailable for these data. "
                "Completed model fits and available AICc scores remain valid; no best model is selected.")
        else:
            result.warnings.append("No eligible rank-1 model for the selected criterion.")
        for record in sections["likelihood_ratio_tests"][1]:
            reduced, full = record["reduced_model"], record["full_model"]
            if reduced not in by_id or full not in by_id:
                raise BiogeoProtocolError("LRT references an unknown model.")
            entry = BioGeoBEARSModelTestLRTEntry(
                alt_model_name=full, null_model_name=reduced,
                alt_display_name=by_id[full].display_name,
                null_display_name=by_id[reduced].display_name)
            entry.success = record["status"] == "available"
            entry.alt_log_likelihood = by_id[full].log_likelihood
            entry.null_log_likelihood = by_id[reduced].log_likelihood
            entry.alt_num_params = by_id[full].num_params
            entry.null_num_params = by_id[reduced].num_params
            entry.df = int(record["df"])
            entry.lrt_statistic = self._number(record["LR_statistic"])
            entry.p_value = self._number(record["p_value_chi_square"])
            entry.error_message = record["note"]
            result.lrt_entries.append(entry)
        return result

    @staticmethod
    def _read_parameters(path):
        with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
            if stream.readline().strip() != "biogeo-parameter-table-v1":
                raise BiogeoProtocolError("Unknown biogeo-rs parameter table.")
            return {row["name"]: row["value"] for row in csv.DictReader(stream, delimiter="\t")}
