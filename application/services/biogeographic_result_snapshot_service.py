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

    def read(self, file_path, reference_tree, project_root):
        path = Path(file_path)
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if payload.get("format") != self.FORMAT:
            raise ValueError("Not a RASP5 biogeographic result snapshot: %s" % path)
        if int(payload.get("version", 0) or 0) != self.VERSION:
            raise ValueError("Unsupported biogeographic result snapshot version.")

        root = Path(project_root).resolve()
        result_type = str(payload.get("result_type", "biogeobears") or "biogeobears")
        result_class, node_class = self._result_classes(result_type)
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
