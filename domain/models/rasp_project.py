from dataclasses import dataclass, field
from typing import Dict, List, Optional


PROJECT_SCHEMA_VERSION = 1


@dataclass
class ProjectObject:
    object_id: str
    object_type: str
    name: str
    relative_path: str
    sha256: str = ""
    created_at: str = ""
    generated_by_run_id: str = ""
    metadata: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.object_id,
            "type": self.object_type,
            "name": self.name,
            "path": self.relative_path,
            "sha256": self.sha256,
            "created_at": self.created_at,
            "generated_by_run_id": self.generated_by_run_id,
            "metadata": dict(self.metadata or {}),
        }

    @classmethod
    def from_dict(cls, payload):
        data = dict(payload or {})
        return cls(
            object_id=str(data.get("id", "") or ""),
            object_type=str(data.get("type", "") or ""),
            name=str(data.get("name", "") or ""),
            relative_path=str(data.get("path", "") or ""),
            sha256=str(data.get("sha256", "") or ""),
            created_at=str(data.get("created_at", "") or ""),
            generated_by_run_id=str(data.get("generated_by_run_id", "") or ""),
            metadata=dict(data.get("metadata", {}) or {}),
        )


@dataclass
class AnalysisRun:
    run_id: str
    method: str
    status: str
    input_object_ids: List[str] = field(default_factory=list)
    output_object_ids: List[str] = field(default_factory=list)
    requested_config: Dict[str, object] = field(default_factory=dict)
    effective_parameters: Dict[str, object] = field(default_factory=dict)
    run_directory: str = ""
    generated_config_path: str = ""
    log_paths: List[str] = field(default_factory=list)
    engine: Dict[str, object] = field(default_factory=dict)
    started_at: str = ""
    finished_at: str = ""
    error_message: str = ""
    display_name: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.run_id,
            "method": self.method,
            "status": self.status,
            "inputs": list(self.input_object_ids or []),
            "outputs": list(self.output_object_ids or []),
            "requested_config": dict(self.requested_config or {}),
            "effective_parameters": dict(self.effective_parameters or {}),
            "run_directory": self.run_directory,
            "generated_config_path": self.generated_config_path,
            "log_paths": list(self.log_paths or []),
            "engine": dict(self.engine or {}),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error_message": self.error_message,
            "display_name": self.display_name,
        }

    @classmethod
    def from_dict(cls, payload):
        data = dict(payload or {})
        return cls(
            run_id=str(data.get("id", "") or ""),
            method=str(data.get("method", "") or ""),
            status=str(data.get("status", "") or ""),
            input_object_ids=[str(value) for value in list(data.get("inputs", []) or [])],
            output_object_ids=[str(value) for value in list(data.get("outputs", []) or [])],
            requested_config=dict(data.get("requested_config", {}) or {}),
            effective_parameters=dict(data.get("effective_parameters", {}) or {}),
            run_directory=str(data.get("run_directory", "") or ""),
            generated_config_path=str(data.get("generated_config_path", "") or ""),
            log_paths=[str(value) for value in list(data.get("log_paths", []) or [])],
            engine=dict(data.get("engine", {}) or {}),
            started_at=str(data.get("started_at", "") or ""),
            finished_at=str(data.get("finished_at", "") or ""),
            error_message=str(data.get("error_message", "") or ""),
            display_name=str(data.get("display_name", "") or ""),
        )


@dataclass
class RASPProject:
    project_id: str
    name: str
    root_path: str
    created_at: str
    updated_at: str
    schema_version: int = PROJECT_SCHEMA_VERSION
    objects: List[ProjectObject] = field(default_factory=list)
    runs: List[AnalysisRun] = field(default_factory=list)
    active_object_ids: Dict[str, str] = field(default_factory=dict)

    @property
    def workspace_identity(self):
        # A copied manifest keeps its project ID but belongs to a different folder.
        return self.project_id, self.root_path

    def object_by_id(self, object_id: str) -> Optional[ProjectObject]:
        target = str(object_id or "")
        for item in self.objects:
            if item.object_id == target:
                return item
        return None

    def run_by_id(self, run_id: str) -> Optional[AnalysisRun]:
        target = str(run_id or "")
        for item in self.runs:
            if item.run_id == target:
                return item
        return None

    def objects_of_type(self, *object_types) -> List[ProjectObject]:
        accepted = set(str(value) for value in object_types)
        return [item for item in self.objects if item.object_type in accepted]

    def to_dict(self) -> Dict[str, object]:
        return {
            "format": "rasp5_project",
            "schema_version": int(self.schema_version),
            "project": {
                "id": self.project_id,
                "name": self.name,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
            },
            "active_objects": dict(self.active_object_ids or {}),
            "objects": [item.to_dict() for item in self.objects],
            "analysis_runs": [item.to_dict() for item in self.runs],
        }

    @classmethod
    def from_dict(cls, payload, root_path):
        data = dict(payload or {})
        project_data = dict(data.get("project", {}) or {})
        return cls(
            project_id=str(project_data.get("id", "") or ""),
            name=str(project_data.get("name", "") or ""),
            root_path=str(root_path),
            created_at=str(project_data.get("created_at", "") or ""),
            updated_at=str(project_data.get("updated_at", "") or ""),
            schema_version=int(data.get("schema_version", PROJECT_SCHEMA_VERSION) or PROJECT_SCHEMA_VERSION),
            objects=[ProjectObject.from_dict(item) for item in list(data.get("objects", []) or [])],
            runs=[AnalysisRun.from_dict(item) for item in list(data.get("analysis_runs", []) or [])],
            active_object_ids={
                str(key): str(value)
                for key, value in dict(data.get("active_objects", {}) or {}).items()
            },
        )
