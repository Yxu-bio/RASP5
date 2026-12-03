import csv
import json
from dataclasses import asdict, fields, is_dataclass
from pathlib import Path

from domain.models.biogeobears_result import (
    BioGeoBEARSNodeResult,
    BioGeoBEARSResult,
)
from domain.models.sdec_result import SDECNodeResult, SDECResult
from domain.models.sdiva_result import SDivaNodeResult, SDivaResult


class BiogeographicResultSnapshotService:
    FORMAT = "rasp5_biogeographic_result"
    VERSION = 1
    PROJECT_PATH_KEY = "__rasp5_project_path__"

    RESULT_FIELDS = (
        "parse_warnings",
        "state_order",
        "state_colors",
        "independent_state_colors",
        "biogeobears_state_colors",
        "area_order",
        "area_colors",
        "state_area_members",
        "reference_node_ids",
        "model_name",
        "result_note",
        "input_tree_count",
        "effective_tree_count",
        "failed_tree_count",
        "unmatched_tree_count",
        "unmatched_clade_count",
        "tree_failure_reasons",
        "model_statistics",
        "metadata",
        "information_text",
        "time_summary_text",
        "requested_config",
        "effective_parameters",
        "tree_count_total",
        "config_text",
        "config_path",
        "reference_diva_node_ids",
        "run_dir",
        "proc_file",
        "proc_files",
        "console_log",
        "analysis_log_path",
        "per_tree_result_paths",
        "per_tree_engine_result_paths",
        "run_directory",
        "results_json_path",
        "generated_config_path",
        "log_paths",
        "engine_paths",
    )

    def write(self, result, file_path, project_root):
        root = Path(project_root).resolve()
        payload = {
            "format": self.FORMAT,
            "version": self.VERSION,
            "result_type": self._result_type(result),
        }
        if (dict(getattr(result, "model_statistics", {}) or {}).get("backend") == "biogeo-rs"
                and getattr(result, "reference_tree", None) is not None):
            from infrastructure.biogeo_rs.input_settings import write_engine_tree
            payload["biogeo_rs_reference_newick"] = write_engine_tree(result.reference_tree)
        if hasattr(result, "node_results"):
            payload["node_results"] = {
                str(key): self._portable_value(
                    asdict(value) if is_dataclass(value) else dict(vars(value)),
                    root,
                )
                for key, value in dict(getattr(result, "node_results", {}) or {}).items()
            }
        for name in self.RESULT_FIELDS:
            if hasattr(result, name):
                payload[name] = self._portable_value(getattr(result, name), root)

        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return path

    @staticmethod
    def verify_posterior_artifact(statistics, project_root):
        from infrastructure.biogeo_rs.cli import BiogeoProtocolError
        from infrastructure.biogeo_rs.posteriors import artifact_sha256_files
        artifact = Path(str(statistics.get("artifact_path", "")))
        if (not artifact.is_dir() or Path(project_root).resolve() not in artifact.resolve().parents or
                not (artifact / "posteriors" / "metadata.tsv").is_file()):
            raise ValueError("The saved biogeo-rs posterior artifact is missing.")
        expected = statistics.get("artifact_sha256")
        try:
            valid = expected and artifact_sha256_files(artifact) == expected
        except BiogeoProtocolError as exc:
            raise ValueError(str(exc)) from exc
        if not valid:
            raise ValueError("The saved biogeo-rs posterior artifact changed after the result tree was created.")

    def read(self, file_path, reference_tree, project_root, *, reference_tree_path=None):
        path = Path(file_path)
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if payload.get("format") != self.FORMAT:
            raise ValueError("Not a RASP5 biogeographic result snapshot: %s" % path)
        if int(payload.get("version", 0) or 0) != self.VERSION:
            raise ValueError("Unsupported biogeographic result snapshot version.")

        root = Path(project_root).resolve()
        result_type = str(payload.get("result_type", "biogeobears") or "biogeobears")
        result_class, node_class = self._result_classes(result_type)
        statistics = payload.get("model_statistics") or {}
        rust_posterior = statistics.get("backend") == "biogeo-rs" and "artifact_path" in statistics
        if "biogeo_rs_reference_newick" in payload:
            from infrastructure.biogeo_rs.input_settings import parse_engine_tree
            saved_tree = parse_engine_tree(payload["biogeo_rs_reference_newick"])
            from infrastructure.tree.clade_node_identity import CladeNodeIdentityService
            if reference_tree is not None and not CladeNodeIdentityService.same_rooted_topology(saved_tree, reference_tree):
                raise ValueError("The saved biogeo-rs result tree does not match its reference topology.")
            reference_tree = saved_tree
        elif rust_posterior and reference_tree is None:
            reference_tree = self._recover_rust_reference(statistics, root, reference_tree_path)
        if result_class is SDivaResult:
            result = result_class(
                reference_tree=reference_tree,
                tree_count_total=int(payload.get("tree_count_total", 0) or 0),
            )
        else:
            result = result_class(reference_tree=reference_tree)
        if node_class is not None:
            node_field_names = {item.name for item in fields(node_class)}
            for key, raw in dict(payload.get("node_results", {}) or {}).items():
                data = self._restore_value(dict(raw or {}), root)
                data = dict((name, value) for name, value in data.items() if name in node_field_names)
                data["node_key"] = str(data.get("node_key", key) or key)
                if node_class is SDivaNodeResult:
                    data.setdefault("supporting_tree_count", 0)
                    data.setdefault("total_tree_count", 0)
                result.node_results[str(key)] = node_class(**data)

        for name in self.RESULT_FIELDS:
            if name in payload:
                setattr(result, name, self._restore_value(payload[name], root))
        config = payload.get("requested_config") or {}
        if (statistics.get("backend") == "biogeo-rs" and not statistics.get("tree_preparation_format")
                and config.get("root_age") and float(config.get("min_branch_length", 0)) > 0):
            note = ("Legacy root scaling used a branch-length floor and disabled the engine's short-branch "
                    "threshold. Short tips may have been treated differently. Saved results are unchanged; "
                    "rerun to apply the threshold in the tree's scaled units.")
            if note not in result.parse_warnings:
                result.parse_warnings.append(note)
        if getattr(result, "model_name", "") == "BBM" and "bbm_state_frequencies" not in statistics:
            note = ("Legacy BBM result: the old Fixed (JC) option did not fix state frequencies. "
                    "Saved probabilities are unchanged; rerun if fixed equal frequencies are required.")
            if note not in result.parse_warnings:
                result.parse_warnings.append(note)
        if rust_posterior:
            if result.reference_tree is None:
                result.reference_node_ids = {}
                for key, node in result.node_results.items():
                    node.display_node_id = "Clade: " + key.replace("|", ", ")
                result.parse_warnings.append(
                    "Reference tree unavailable. Rows show descendant tips instead of reference node numbers.")
            else:
                from infrastructure.biogeo_rs.posteriors import apply_reference_node_ids
                apply_reference_node_ids(result)
        analysis_log_path = str(
            dict(getattr(result, "model_statistics", {}) or {}).get(
                "analysis_log_path",
                "",
            )
            or ""
        )
        if analysis_log_path:
            result.analysis_log_path = analysis_log_path
        result.results_json_path = str(path)
        return result

    def _recover_rust_reference(self, statistics, root, reference_tree_path):
        from infrastructure.biogeo_rs.input_settings import parse_engine_tree
        from infrastructure.biogeo_rs.posteriors import read_archived_reference_tree
        from infrastructure.tree.backend.ete3_vendor.ete3.parser.newick import NewickError
        from infrastructure.tree.tree_reader import TreeReader

        artifact = self._restore_value(statistics["artifact_path"], root)
        if isinstance(artifact, str) and artifact:
            path = Path(artifact).resolve()
            if root in path.parents:
                try:
                    return read_archived_reference_tree(path)
                except (OSError, ValueError, KeyError, TypeError, csv.Error, NewickError):
                    pass
        if reference_tree_path:
            try:
                return parse_engine_tree(TreeReader().read_tree(str(reference_tree_path)))
            except (OSError, ValueError, NewickError):
                pass
        return None

    def _result_type(self, result):
        if isinstance(result, SDivaResult):
            return "sdiva"
        if isinstance(result, SDECResult):
            return "sdec"
        return "biogeobears"

    def _result_classes(self, result_type):
        if result_type == "sdiva":
            return SDivaResult, SDivaNodeResult
        if result_type == "sdec":
            return SDECResult, SDECNodeResult
        if result_type == "biogeobears":
            return BioGeoBEARSResult, BioGeoBEARSNodeResult
        raise ValueError("Unsupported biogeographic result snapshot type: %s" % result_type)

    def _portable_value(self, value, root):
        if is_dataclass(value):
            value = asdict(value)
        if isinstance(value, Path):
            value = str(value)
        if isinstance(value, dict):
            return {
                self._portable_key(key, root): self._portable_value(item, root)
                for key, item in value.items()
            }
        if isinstance(value, (list, tuple, set)):
            return [self._portable_value(item, root) for item in value]
        if isinstance(value, str):
            candidate = Path(value)
            if candidate.is_absolute():
                try:
                    relative = candidate.resolve().relative_to(root)
                except (OSError, ValueError):
                    pass
                else:
                    return {self.PROJECT_PATH_KEY: relative.as_posix()}
            root_text = str(root)
            return value.replace(root_text, "${PROJECT_ROOT}")
        return value

    def _portable_key(self, value, root):
        text = str(value)
        return text.replace(str(root), "${PROJECT_ROOT}")

    def _restore_value(self, value, root):
        if isinstance(value, dict):
            if set(value.keys()) == {self.PROJECT_PATH_KEY}:
                return str((root / str(value[self.PROJECT_PATH_KEY])).resolve())
            return {
                self._restore_key(key, root): self._restore_value(item, root)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [self._restore_value(item, root) for item in value]
        if isinstance(value, str):
            return value.replace("${PROJECT_ROOT}", str(root))
        return value

    def _restore_key(self, value, root):
        return str(value).replace("${PROJECT_ROOT}", str(root))
