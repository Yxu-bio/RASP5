import hashlib
import json
import os
import re
import shutil
import uuid
import zipfile
from dataclasses import asdict, is_dataclass, replace
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from application.services.run_recovery import recover_record

from domain.models.rasp_project import (
    AnalysisRun,
    PROJECT_SCHEMA_VERSION,
    ProjectObject,
    RASPProject,
)


class ProjectService:
    MANIFEST_FILENAME = "rasp5-project.json"
    RUN_PACKAGE_FILENAME = "rasp5-run-package.json"
    RUN_PACKAGE_FORMAT = "rasp5_run_package"
    CACHE_DIRECTORY = "cache"
    DELETION_JOURNAL_FILENAME = "deletion.json"

    DATA_DIRECTORIES = {
        "tree": "data/trees",
        "tree_set": "data/tree_sets",
        "range_matrix": "data/range_matrices",
        "occurrence": "data/occurrences",
        "area_definition": "data/area_definitions",
        "trait_dataset": "data/traits",
    }

    def rename_analysis(self, project, run_id, name):
        run = project.run_by_id(run_id)
        name = str(name).strip()
        if run is None or not name or len(name) > 160 or any(ord(c) < 32 for c in name):
            raise ValueError('Use an analysis name of 1-160 characters without control characters.')
        previous = run.display_name
        run.display_name = name
        try:
            self.save(project)
        except Exception:
            run.display_name = previous
            raise

    def create(self, root_path, name=None, require_new_directory=False):
        root = Path(root_path).resolve()
        root.mkdir(parents=not require_new_directory, exist_ok=not require_new_directory)
        manifest = root / self.MANIFEST_FILENAME
        if manifest.exists():
            raise ValueError("This folder already contains a RASP5 project: %s" % manifest)

        now = self._timestamp()
        project = RASPProject(
            project_id="project_%s" % uuid.uuid4().hex,
            name=str(name or root.name or "RASP5 Project"),
            root_path=str(root),
            created_at=now,
            updated_at=now,
        )
        for relative in list(self.DATA_DIRECTORIES.values()) + [
            "runs",
            "derived",
            self.CACHE_DIRECTORY,
        ]:
            (root / relative).mkdir(parents=True, exist_ok=True)
        self.save(project)
        return project

    def open(self, path):
        candidate = Path(path).resolve()
        manifest = candidate / self.MANIFEST_FILENAME if candidate.is_dir() else candidate
        if not manifest.is_file():
            raise FileNotFoundError("RASP5 project manifest was not found: %s" % manifest)
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        if str(payload.get("format", "") or "") != "rasp5_project":
            raise ValueError("Not a RASP5 project manifest: %s" % manifest)
        schema_version = int(payload.get("schema_version", 0) or 0)
        if schema_version != PROJECT_SCHEMA_VERSION:
            raise ValueError(
                "Unsupported RASP5 project schema %s; this version supports schema %s."
                % (schema_version, PROJECT_SCHEMA_VERSION)
            )
        project = RASPProject.from_dict(payload, root_path=manifest.parent)
        if not project.project_id or not project.name:
            raise ValueError("RASP5 project manifest is missing project identity fields.")
        self._recover_deletion_stages(project)
        return project

    def create_with_inputs(self, root_path, inputs, name=None, *, active_types=None):
        """Publish a new project only after its first input files are saved."""
        root = Path(root_path).resolve()
        if root.exists() or root.is_symlink():
            raise ValueError("The project folder already exists: %s" % root)
        if not inputs:
            raise ValueError("Select at least one input file.")
        with TemporaryDirectory(prefix=".rasp-import-", dir=str(root.parent)) as temporary:
            stage = Path(temporary) / root.name
            project = self.create(stage, name=name or root.name, require_new_directory=True)
            for source in inputs:
                item = self.import_data_object(
                    project, source["source_path"], source["object_type"],
                    name=source.get("name"), metadata=source.get("metadata"))
                if active_types is None or item.object_type in active_types:
                    project.active_object_ids[item.object_type] = item.object_id
            self.save(project)
            # Stage and destination stay under the explicitly chosen parent folder.
            stage.rename(root)
            project.root_path = str(root)
        return project

    def save(self, project):
        root = Path(project.root_path).resolve()
        root.mkdir(parents=True, exist_ok=True)
        project.root_path = str(root)
        project.updated_at = self._timestamp()
        pending = getattr(project, "_pending_final_ids", set())
        for identity in list(pending):
            run = self._required_run(project, identity)
            self._write_run_summary(project, run)
            self._save_run_record(project, run)
        payload = self._json_value(project.to_dict())
        manifest = root / self.MANIFEST_FILENAME
        self._write_json(manifest, payload)
        pending.clear()
        return manifest

    @staticmethod
    def _atomic_write(path, data):
        # Publish only after the entire sibling file is closed (including on Windows).
        tmp = NamedTemporaryFile(dir=str(path.parent), prefix=".rasp5-write-", suffix=".tmp", delete=False)
        try:
            with tmp:
                tmp.write(data)
            os.replace(tmp.name, str(path))
        finally:
            try:
                os.unlink(tmp.name)
            except FileNotFoundError:
                pass

    def _write_json(self, path, payload):
        self._atomic_write(path, (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"))

    def recover_interrupted_runs(self, project):
        pending = [run for run in project.runs if run.status == "running"]
        if not pending:
            return []
        finals = [recover_record(self, project, run) for run in pending]
        for final in finals:
            self._save_run_record(project, final)
            self._write_run_summary(project, final)
        previous = [vars(run).copy() for run in pending]
        quarantined = []
        active = dict(project.active_object_ids)
        try:
            for run, final in zip(pending, finals):
                vars(run).update(vars(final))
                if final.status == "interrupted":
                    for identity in final.output_object_ids:
                        item = project.object_by_id(identity)
                        if item and item.generated_by_run_id == run.run_id and item.object_type != "unverified_output":
                            quarantined.append((item, item.object_type, item.metadata))
                            item.metadata = dict(item.metadata, unverified_original_type=item.object_type)
                            item.object_type = "unverified_output"
                            for role, selected in active.items():
                                if selected == identity:
                                    project.active_object_ids.pop(role, None)
            self.save(project)
        except Exception:
            for run, old in zip(pending, previous):
                vars(run).update(old)
            for item, kind, metadata in quarantined:
                item.object_type, item.metadata = kind, metadata
            project.active_object_ids = active
            raise
        return pending

    def import_data_object(self, project, source_path, object_type, name=None, metadata=None):
        source = Path(source_path).resolve()
        if not source.is_file():
            raise FileNotFoundError("Data file does not exist: %s" % source)
        object_type = str(object_type or "").strip()
        if object_type not in self.DATA_DIRECTORIES:
            raise ValueError("Unsupported project data object type: %s" % object_type)

        digest = self.sha256(source)
        for item in project.objects:
            if item.object_type == object_type and item.sha256 == digest:
                if metadata and metadata.get("source_file_sha256") and metadata.get("source_tree_index") is not None:
                    # Two posterior draws may have identical Newick but different positions in the sample.
                    if any(item.metadata.get(key) != metadata[key] for key in ("source_file_sha256", "source_tree_index")):
                        continue
                destination = self.resolve_object_path(project, item)
                if destination.is_file() and self.sha256(destination) == digest:
                    return item
                destination.parent.mkdir(parents=True, exist_ok=True)
                if source != destination:
                    shutil.copy2(str(source), str(destination))
                item.metadata["repaired_at"] = self._timestamp()
                self.save(project)
                return item

        root = Path(project.root_path).resolve()
        destination_dir = root / self.DATA_DIRECTORIES[object_type]
        destination_dir.mkdir(parents=True, exist_ok=True)
        cache_root = (root / self.CACHE_DIRECTORY).resolve()
        if self._is_inside(source, root) and not self._is_inside(source, cache_root):
            destination = source
        else:
            destination = self._available_destination(destination_dir, source.name)
            shutil.copy2(str(source), str(destination))

        item = ProjectObject(
            object_id=self._new_object_id(object_type),
            object_type=object_type,
            name=str(name or source.stem),
            relative_path=self.relative_path(project, destination),
            sha256=digest,
            created_at=self._timestamp(),
            metadata=dict(metadata or {}),
        )
        item.metadata.setdefault("imported_from", str(source))
        project.objects.append(item)
        try:
            self.save(project)
        except Exception:
            project.objects.remove(item)
            if source != destination and destination.is_file():
                destination.unlink()
            raise
        return item

    def begin_analysis_run(self, project, method, input_object_ids, requested_config=None):
        input_ids = [str(value) for value in list(input_object_ids or []) if str(value)]
        missing = [value for value in input_ids if project.object_by_id(value) is None]
        if missing:
            raise ValueError("Analysis inputs are not registered in the project: %s" % ", ".join(missing))
        run_id = "run_%s_%s" % (
            datetime.now().strftime("%Y%m%d_%H%M%S"),
            uuid.uuid4().hex[:8],
        )
        relative_run_dir = "runs/%s" % run_id
        (Path(project.root_path) / relative_run_dir).mkdir(parents=True, exist_ok=True)
        run = AnalysisRun(
            run_id=run_id,
            method=str(method or "Analysis"),
            status="running",
            input_object_ids=input_ids,
            requested_config=self._json_value(dict(requested_config or {})),
            run_directory=relative_run_dir,
            started_at=self._timestamp(),
        )
        project.runs.append(run)
        self._save_run_record(project, run)
        self.save(project)
        return run

    def complete_analysis_run(
        self,
        project,
        run_id,
        *,
        effective_parameters=None,
        generated_config_path="",
        log_paths=None,
        engine=None,
    ):
        current = self._required_run(project, run_id)
        run = replace(current)
        relative_config = self._relative_if_present(project, generated_config_path)
        relative_logs = [
            self._relative_if_present(project, value)
            for value in list(log_paths or [])
            if str(value or "")
        ]
        run.status = "completed"
        run.effective_parameters = self._json_value(dict(effective_parameters or {}))
        run.generated_config_path = relative_config
        run.log_paths = relative_logs
        run.engine = self._json_value(dict(engine or {}))
        run.finished_at = self._timestamp()
        run.error_message = ""
        return self._publish_final(project, current, run)

    def _publish_final(self, project, current, final):
        # Keep the intended outcome across transient I/O errors. Every save
        # retries the run files before committing that outcome in the manifest.
        if not hasattr(project, "_pending_final_ids"):
            project._pending_final_ids = set()
        project._pending_final_ids.add(current.run_id)
        vars(current).update(vars(final))
        self.save(project)
        return current

    def fail_analysis_run(
        self, project, run_id, error_message, **kwargs,
    ):
        return self._end_unsuccessful_analysis_run(
            project, run_id, error_message, status="failed", **kwargs)

    def _end_unsuccessful_analysis_run(
        self,
        project,
        run_id,
        error_message,
        *,
        status,
        effective_parameters=None,
        generated_config_path="",
        log_paths=None,
        engine=None,
    ):
        current = self._required_run(project, run_id)
        if current.status == "completed":
            # An error in a later save or view update is not a failed engine run.
            return current
        run = replace(current)
        relative_config = (
            self._relative_if_present(project, generated_config_path)
            if generated_config_path
            else None
        )
        relative_logs = (
            [
                self._relative_if_present(project, value)
                for value in list(log_paths or [])
                if str(value or "")
            ]
            if log_paths is not None
            else None
        )
        run.status = status
        if effective_parameters is not None:
            run.effective_parameters = self._json_value(dict(effective_parameters or {}))
        if relative_config is not None:
            run.generated_config_path = relative_config
        if relative_logs is not None:
            run.log_paths = relative_logs
        if engine is not None:
            run.engine = self._json_value(dict(engine or {}))
        run.finished_at = self._timestamp()
        run.error_message = str(error_message or "Analysis failed")
        return self._publish_final(project, current, run)

    def cancel_analysis_run(self, project, run_id, message, **kwargs):
        return self._end_unsuccessful_analysis_run(
            project, run_id, message, status="cancelled", **kwargs)

    def register_result_object(
        self,
        project,
        run_id,
        *,
        object_type,
        name,
        result_path,
        metadata=None,
    ):
        run = self._required_run(project, run_id)
        result_file = Path(result_path).resolve()
        cache_root = (
            Path(project.root_path).resolve() / self.CACHE_DIRECTORY
        ).resolve()
        if self._is_inside(result_file, cache_root):
            raise ValueError(
                "Project result objects cannot be stored in the cache directory: %s"
                % result_file
            )
        relative_path = self.relative_path(project, result_file)
        normalized_metadata = self._json_value(dict(metadata or {}))
        for record in list(normalized_metadata.get("source_file_manifest", []) or []):
            if not isinstance(record, dict) or not str(record.get("path", "") or ""):
                raise ValueError("A source file manifest record is incomplete.")
            source_path = self.resolve_relative_path(project, record["path"])
            if self._is_inside(source_path, cache_root):
                raise ValueError(
                    "Project source files cannot be registered from the cache directory: %s"
                    % source_path
                )
        item = ProjectObject(
            object_id=self._new_object_id(object_type),
            object_type=str(object_type),
            name=str(name or result_file.stem),
            relative_path=relative_path,
            sha256=self.sha256(result_file),
            created_at=self._timestamp(),
            generated_by_run_id=run.run_id,
            metadata=normalized_metadata,
        )
        project.objects.append(item)
        run.output_object_ids.append(item.object_id)
        try:
            self._save_run_record(project, run)
            self.save(project)
        except Exception:
            run.output_object_ids.remove(item.object_id)
            project.objects.remove(item)
            raise
        return item

    def set_active_object(self, project, role, object_id):
        role = str(role or "").strip()
        object_id = str(object_id or "").strip()
        if object_id and project.object_by_id(object_id) is None:
            raise ValueError("Project object does not exist: %s" % object_id)
        if object_id:
            project.active_object_ids[role] = object_id
        else:
            project.active_object_ids.pop(role, None)
        self.save(project)

    def resolve_object_path(self, project, item):
        return self.resolve_relative_path(project, item.relative_path)

    def verify_object_path(self, project, item):
        if item.object_type == "unverified_output":
            raise ValueError("This output belongs to an interrupted analysis and is unavailable for reuse.")
        return self.verify_relative_file(
            project,
            item.relative_path,
            expected_sha256=item.sha256,
            label=item.name or item.object_id,
        )

    def verify_relative_file(self, project, relative_path, expected_sha256="", label="Project file"):
        path = self.resolve_relative_path(project, relative_path)
        if not path.is_file():
            raise FileNotFoundError("%s is missing: %s" % (label, path))
        expected = str(expected_sha256 or "").strip().lower()
        if expected and self.sha256(path).lower() != expected:
            raise ValueError(
                "%s has changed since it was registered in the project. "
                "Import the changed file as a new object before using it in an analysis: %s"
                % (label, path)
            )
        return path

    def resolve_relative_path(self, project, relative_path):
        root = Path(project.root_path).resolve()
        candidate = (root / str(relative_path or "")).resolve()
        if not self._is_inside(candidate, root):
            raise ValueError("Project path escapes the project folder: %s" % relative_path)
        return candidate

    def relative_path(self, project, path):
        root = Path(project.root_path).resolve()
        candidate = Path(path).resolve()
        try:
            return candidate.relative_to(root).as_posix()
        except ValueError:
            raise ValueError("Project artifacts must be stored inside the project folder: %s" % candidate)

    def sha256(self, path):
        digest = hashlib.sha256()
        with Path(path).open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()

    def build_file_manifest(self, project, paths):
        records = []
        seen = set()
        cache_root = (
            Path(project.root_path).resolve() / self.CACHE_DIRECTORY
        ).resolve()
        for value in list(paths or []):
            path = Path(value).resolve()
            if self._is_inside(path, cache_root):
                raise ValueError(
                    "Project source files cannot be registered from the cache directory: %s"
                    % path
                )
            relative = self.relative_path(project, path)
            if relative in seen:
                continue
            seen.add(relative)
            if not path.is_file():
                raise FileNotFoundError("Project artifact is missing: %s" % path)
            records.append(
                {
                    "path": relative,
                    "size": int(path.stat().st_size),
                    "sha256": self.sha256(path),
                }
            )
        records.sort(key=lambda record: record["path"])
        return records

    def verify_file_manifest(self, project, records, current_paths, label="Project artifact set"):
        manifest = list(records or [])
        if not manifest:
            raise ValueError("%s has no recorded file manifest." % label)
        for record in manifest:
            if not isinstance(record, dict):
                raise ValueError("%s contains an invalid file record." % label)
            relative = str(record.get("path", "") or "").strip()
            expected_hash = str(record.get("sha256", "") or "").strip()
            if not relative or len(expected_hash) != 64:
                raise ValueError("%s contains an incomplete file record." % label)
            if int(record.get("size", -1) or 0) < 0:
                raise ValueError("%s contains an incomplete file record." % label)
        manifest.sort(key=lambda record: record["path"])
        current = self.build_file_manifest(project, current_paths)
        if current != manifest:
            raise ValueError(
                "%s files have changed since this project object was registered. "
                "Import or generate the result again before using it." % label
            )
        return [self.resolve_relative_path(project, record["path"]) for record in current]

    def package_analysis_run(self, project, run_id, destination_path):
        selected_run = self._required_run(project, run_id)
        if selected_run.status == "running":
            raise ValueError("A running analysis cannot be packaged.")

        destination = Path(destination_path).resolve()
        if destination.suffix.lower() != ".zip":
            destination = Path(str(destination) + ".zip")
        if self._is_inside(destination, Path(project.root_path).resolve()):
            raise ValueError(
                "Save the exported run package outside the RASP5 project folder."
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.save(project)

        run_ids, object_ids = self._analysis_run_dependency_closure(
            project,
            selected_run.run_id,
        )
        paths_by_relative = {}
        for dependency_run_id in run_ids:
            dependency_run = self._required_run(project, dependency_run_id)
            run_dir = self.resolve_relative_path(project, dependency_run.run_directory)
            if not run_dir.is_dir():
                raise FileNotFoundError(
                    "Project run folder is missing: %s" % run_dir
                )
            for path in sorted(run_dir.rglob("*")):
                if path.name.startswith(".rasp5-write-") and path.suffix == ".tmp":
                    continue
                if path.is_file():
                    relative = self.relative_path(project, path)
                    paths_by_relative[relative] = path
            recorded_paths = [dependency_run.generated_config_path] + list(
                dependency_run.log_paths or []
            )
            for relative in recorded_paths:
                relative = str(relative or "").strip()
                if not relative:
                    continue
                path = self.verify_relative_file(
                    project,
                    relative,
                    label="%s run artifact" % dependency_run.run_id,
                )
                paths_by_relative[relative] = path

        for object_id in object_ids:
            item = project.object_by_id(object_id)
            if item is None:
                raise ValueError(
                    "Run package references a missing project object: %s" % object_id
                )
            path = self.verify_object_path(project, item)
            paths_by_relative[self.relative_path(project, path)] = path
            for record in list(
                dict(item.metadata or {}).get("source_file_manifest", []) or []
            ):
                relative = str(dict(record or {}).get("path", "") or "")
                source_path = self.verify_relative_file(
                    project,
                    relative,
                    expected_sha256=dict(record or {}).get("sha256", ""),
                    label="%s source file" % (item.name or item.object_id),
                )
                expected_size = int(dict(record or {}).get("size", -1))
                if expected_size < 0 or int(source_path.stat().st_size) != expected_size:
                    raise ValueError(
                        "%s source file size no longer matches the project manifest: %s"
                        % (item.name or item.object_id, source_path)
                    )
                paths_by_relative[relative] = source_path

        destination_key = str(destination).lower()
        files = []
        for relative, path in sorted(paths_by_relative.items()):
            if str(path.resolve()).lower() == destination_key:
                continue
            files.append(
                {
                    "path": relative,
                    "size": int(path.stat().st_size),
                    "sha256": self.sha256(path),
                }
            )

        package_payload = {
            "format": self.RUN_PACKAGE_FORMAT,
            "schema_version": 1,
            "created_at": self._timestamp(),
            "project": {
                "id": project.project_id,
                "name": project.name,
            },
            "selected_run_id": selected_run.run_id,
            "analysis_runs": [
                project.run_by_id(value).to_dict() for value in run_ids
            ],
            "objects": [
                project.object_by_id(value).to_dict() for value in object_ids
            ],
            "files": files,
        }

        temporary = destination.with_name(destination.name + ".tmp")
        if temporary.exists():
            temporary.unlink()
        try:
            with zipfile.ZipFile(
                str(temporary),
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
            ) as archive:
                archive.writestr(
                    self.RUN_PACKAGE_FILENAME,
                    json.dumps(
                        self._json_value(package_payload),
                        ensure_ascii=False,
                        indent=2,
                        sort_keys=True,
                    ) + "\n",
                )
                for record in files:
                    archive.write(
                        str(paths_by_relative[record["path"]]),
                        arcname="project/%s" % record["path"],
                    )
            temporary.replace(destination)
        except Exception:
            if temporary.exists():
                temporary.unlink()
            raise

        return {
            "path": str(destination),
            "run_count": len(run_ids),
            "object_count": len(object_ids),
            "file_count": len(files),
            "size": int(destination.stat().st_size),
        }

    def data_object_deletion_blockers(self, project, object_id):
        item = project.object_by_id(object_id)
        if item is None or item.object_type not in self.DATA_DIRECTORIES:
            raise ValueError("Select an imported data object to delete.")

        def references(value):
            if isinstance(value, dict):
                return any(references(part) for part in value.values())
            if isinstance(value, (list, tuple)):
                return any(references(part) for part in value)
            return value == object_id

        blockers = []
        for run in project.runs:
            if (object_id in run.input_object_ids or object_id in run.output_object_ids
                    or run.run_id == item.generated_by_run_id
                    or references(run.requested_config) or references(run.effective_parameters)):
                blockers.append("%s (%s)" % (run.method, run.run_id))
        for other in project.objects:
            source_files = dict(other.metadata or {}).get("source_file_manifest", []) or []
            source_dependency = any(
                self.resolve_relative_path(project, record["path"]) == self.resolve_object_path(project, item)
                for record in source_files if isinstance(record, dict) and record.get("path"))
            if other.object_id != object_id and (references(other.metadata) or source_dependency):
                blockers.append(other.name or other.object_id)
        return blockers

    def delete_data_object(self, project, object_id):
        blockers = self.data_object_deletion_blockers(project, object_id)
        if blockers:
            raise ValueError("This data is used by:\n%s\n\nRemove the dependent records or detach their links first."
                             % "\n".join(blockers))
        item = project.object_by_id(object_id)
        path = self.resolve_object_path(project, item)
        data_root = self.resolve_relative_path(project, "data")
        # Only the imported project copy is ours to delete, never an external
        # source, an analysis directory, or a file shared with another object.
        shared = any(self.resolve_object_path(project, other) == path
                     for other in project.objects if other is not item)
        delete_copy = self._is_inside(path, data_root) and path != data_root and not shared
        if delete_copy and path.exists() and not path.is_file():
            raise ValueError("The imported data path is not a file: %s" % path)
        original_objects = project.objects
        original_active = project.active_object_ids
        cleared_roles = [role for role, identity in original_active.items() if identity == object_id]
        project.objects = [other for other in original_objects if other is not item]
        project.active_object_ids = {role: identity for role, identity in original_active.items()
                                    if identity != object_id}
        try:
            self.save(project)
        except Exception:
            project.objects = original_objects
            project.active_object_ids = original_active
            raise
        # Commit the record first: a locked file can safely remain as an unused
        # copy, whereas deleting it before a failed save would break the project.
        undeleted_paths = []
        if delete_copy and path.exists():
            try:
                path.unlink()
            except OSError:
                undeleted_paths.append(str(path))
        return {"removed_object_ids": [object_id], "cleared_active_roles": cleared_roles,
                "undeleted_paths": undeleted_paths}

    def delete_analysis_run(self, project, run_id):
        run = self._required_run(project, run_id)
        if run.status == "running":
            raise ValueError("A running analysis cannot be deleted.")

        output_ids = set(str(value) for value in list(run.output_object_ids or []))
        output_ids.update(
            item.object_id
            for item in project.objects
            if item.generated_by_run_id == run.run_id
        )
        dependent_runs = [
            candidate
            for candidate in project.runs
            if candidate.run_id != run.run_id
            and output_ids.intersection(candidate.input_object_ids)
        ]
        if dependent_runs:
            labels = [
                "%s (%s)" % (candidate.method, candidate.run_id)
                for candidate in dependent_runs
            ]
            raise ValueError(
                "This run cannot be deleted because its outputs are used by: %s. "
                "Delete those downstream runs first."
                % ", ".join(labels)
            )

        run_dir = self.resolve_relative_path(project, run.run_directory)
        runs_root = (Path(project.root_path).resolve() / "runs").resolve()
        if run_dir == runs_root or not self._is_inside(run_dir, runs_root):
            raise ValueError(
                "The recorded run folder is not a deletable project run: %s"
                % run.run_directory
            )

        output_items = [
            item for item in project.objects if item.object_id in output_ids
        ]
        remaining_items = [
            item for item in project.objects if item.object_id not in output_ids
        ]
        remaining_runs = [
            candidate for candidate in project.runs if candidate.run_id != run.run_id
        ]
        remaining_run_dirs = [
            self.resolve_relative_path(project, candidate.run_directory)
            for candidate in remaining_runs
            if str(candidate.run_directory or "").strip()
        ]
        remaining_path_owners = {}
        for item in remaining_items:
            if str(item.relative_path or "").strip():
                remaining_path_owners[
                    self.resolve_object_path(project, item)
                ] = item.name or item.object_id
            for record in list(
                dict(item.metadata or {}).get("source_file_manifest", []) or []
            ):
                if not isinstance(record, dict) or not str(record.get("path", "") or ""):
                    raise ValueError(
                        "Project object %s has an incomplete source file manifest."
                        % (item.name or item.object_id)
                    )
                remaining_path_owners[
                    self.resolve_relative_path(project, record["path"])
                ] = "%s source manifest" % (item.name or item.object_id)
        for candidate in remaining_runs:
            if str(candidate.run_directory or "").strip():
                remaining_path_owners[
                    self.resolve_relative_path(project, candidate.run_directory)
                ] = "%s run %s" % (candidate.method, candidate.run_id)
            for relative in [candidate.generated_config_path] + list(
                candidate.log_paths or []
            ):
                if str(relative or "").strip():
                    remaining_path_owners[
                        self.resolve_relative_path(project, relative)
                    ] = "%s run %s" % (candidate.method, candidate.run_id)

        shared_run_owners = sorted(
            set(
                owner
                for path, owner in remaining_path_owners.items()
                if path == run_dir or self._is_inside(path, run_dir)
            )
        )
        if shared_run_owners:
            raise ValueError(
                "This run folder still contains files registered to other project records: %s"
                % ", ".join(shared_run_owners)
            )

        external_artifact_paths = set()

        def retained_by_another_record(path):
            return bool(
                path in remaining_path_owners
                or any(self._is_inside(path, directory) for directory in remaining_run_dirs)
            )

        for item in output_items:
            path = self.resolve_object_path(project, item)
            if not self._is_inside(path, run_dir) and not retained_by_another_record(path):
                external_artifact_paths.add(path)
        for relative in [run.generated_config_path] + list(run.log_paths or []):
            if not str(relative or "").strip():
                continue
            path = self.resolve_relative_path(project, relative)
            if not self._is_inside(path, run_dir) and not retained_by_another_record(path):
                external_artifact_paths.add(path)

        cache_root = self.resolve_relative_path(project, self.CACHE_DIRECTORY)
        stage_root = (
            cache_root
            / "deletions"
            / ("%s_%s" % (run.run_id, uuid.uuid4().hex[:8]))
        )
        stage_root.mkdir(parents=True, exist_ok=False)
        (stage_root / self.DELETION_JOURNAL_FILENAME).write_text(
            json.dumps(
                {
                    "format": "rasp5_run_deletion",
                    "run_id": run.run_id,
                    "run_directory": run.run_directory,
                    "external_artifacts": [
                        self.relative_path(project, path)
                        for path in sorted(external_artifact_paths)
                    ],
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            ) + "\n",
            encoding="utf-8",
        )
        moved_paths = []
        try:
            if run_dir.exists():
                staged_run_dir = stage_root / "run"
                shutil.move(str(run_dir), str(staged_run_dir))
                moved_paths.append((run_dir, staged_run_dir))
            for path in sorted(external_artifact_paths):
                if not path.exists():
                    continue
                staged_path = stage_root / "external" / self.relative_path(
                    project,
                    path,
                )
                staged_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(staged_path))
                moved_paths.append((path, staged_path))
        except Exception:
            self._restore_staged_paths(moved_paths)
            if stage_root.exists():
                shutil.rmtree(str(stage_root), ignore_errors=True)
            raise

        original_objects = project.objects
        original_runs = project.runs
        original_active_ids = project.active_object_ids
        cleared_roles = sorted(
            role
            for role, object_id in dict(original_active_ids or {}).items()
            if object_id in output_ids
        )
        project.objects = [
            item for item in original_objects if item.object_id not in output_ids
        ]
        project.runs = [
            candidate for candidate in original_runs if candidate.run_id != run.run_id
        ]
        project.active_object_ids = {
            role: object_id
            for role, object_id in dict(original_active_ids or {}).items()
            if object_id not in output_ids
        }
        try:
            self.save(project)
        except Exception:
            project.objects = original_objects
            project.runs = original_runs
            project.active_object_ids = original_active_ids
            self._restore_staged_paths(moved_paths)
            if stage_root.exists():
                shutil.rmtree(str(stage_root), ignore_errors=True)
            raise

        undeleted = []
        try:
            shutil.rmtree(str(stage_root))
        except OSError:
            undeleted.append(str(stage_root))

        return {
            "run_id": run.run_id,
            "removed_object_ids": sorted(output_ids),
            "cleared_active_roles": cleared_roles,
            "undeleted_paths": undeleted,
        }

    def clear_project_cache(self, project):
        self._recover_deletion_stages(project)
        cache_root = self.resolve_relative_path(project, self.CACHE_DIRECTORY)
        cache_root.mkdir(parents=True, exist_ok=True)
        protected = []
        for item in project.objects:
            paths = [item.relative_path]
            paths.extend(
                str(record.get("path", "") or "")
                for record in list(
                    dict(item.metadata or {}).get("source_file_manifest", []) or []
                )
                if isinstance(record, dict)
            )
            for relative in paths:
                if not str(relative or "").strip():
                    continue
                path = self.resolve_relative_path(project, relative)
                if path == cache_root or self._is_inside(path, cache_root):
                    protected.append("%s: %s" % (item.name or item.object_id, relative))
        for run in project.runs:
            paths = [run.run_directory, run.generated_config_path] + list(
                run.log_paths or []
            )
            for relative in paths:
                if not str(relative or "").strip():
                    continue
                path = self.resolve_relative_path(project, relative)
                if path == cache_root or self._is_inside(path, cache_root):
                    protected.append("%s: %s" % (run.run_id, relative))
        if protected:
            raise ValueError(
                "Project cache cleanup was stopped because the manifest still references: %s"
                % "; ".join(sorted(set(protected)))
            )
        file_count = 0
        byte_count = 0
        for path in cache_root.rglob("*"):
            if path.is_file():
                file_count += 1
                byte_count += int(path.stat().st_size)
        for child in list(cache_root.iterdir()):
            if child.is_dir():
                shutil.rmtree(str(child))
            else:
                child.unlink()
        return {"file_count": file_count, "byte_count": byte_count}

    def _recover_deletion_stages(self, project):
        cache_root = self.resolve_relative_path(project, self.CACHE_DIRECTORY)
        deletion_root = cache_root / "deletions"
        if not deletion_root.is_dir():
            return
        for stage_root in list(deletion_root.iterdir()):
            if not stage_root.is_dir():
                continue
            journal_path = stage_root / self.DELETION_JOURNAL_FILENAME
            if not journal_path.is_file():
                if any(stage_root.iterdir()):
                    raise ValueError(
                        "An incomplete project deletion cache needs manual inspection: %s"
                        % stage_root
                    )
                stage_root.rmdir()
                continue
            journal = json.loads(journal_path.read_text(encoding="utf-8"))
            if str(journal.get("format", "") or "") != "rasp5_run_deletion":
                raise ValueError(
                    "Invalid project deletion cache record: %s" % journal_path
                )
            run_id = str(journal.get("run_id", "") or "")
            run = project.run_by_id(run_id)
            if run is None:
                shutil.rmtree(str(stage_root))
                continue

            staged_run_dir = stage_root / "run"
            target_run_dir = self.resolve_relative_path(project, run.run_directory)
            if staged_run_dir.exists():
                if target_run_dir.exists():
                    raise ValueError(
                        "Both active and staged copies of project run %s exist."
                        % run_id
                    )
                target_run_dir.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(staged_run_dir), str(target_run_dir))

            external_root = stage_root / "external"
            if external_root.is_dir():
                for staged_path in sorted(external_root.rglob("*")):
                    if not staged_path.is_file():
                        continue
                    relative = staged_path.relative_to(external_root).as_posix()
                    target_path = self.resolve_relative_path(project, relative)
                    if target_path.exists():
                        raise ValueError(
                            "Both active and staged copies of a project artifact exist: %s"
                            % target_path
                        )
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(staged_path), str(target_path))
            shutil.rmtree(str(stage_root))

    def _analysis_run_dependency_closure(self, project, run_id):
        pending = [str(run_id)]
        run_ids = []
        object_ids = set()
        while pending:
            current_id = pending.pop(0)
            if current_id in run_ids:
                continue
            run = self._required_run(project, current_id)
            run_ids.append(current_id)
            referenced_ids = list(run.input_object_ids or []) + list(
                run.output_object_ids or []
            )
            for object_id in referenced_ids:
                object_id = str(object_id)
                item = project.object_by_id(object_id)
                if item is None:
                    raise ValueError(
                        "Analysis run %s references a missing project object: %s"
                        % (run.run_id, object_id)
                    )
                object_ids.add(object_id)
                upstream_run_id = str(item.generated_by_run_id or "")
                if upstream_run_id and upstream_run_id not in run_ids:
                    pending.append(upstream_run_id)

        ordered_objects = [
            item.object_id for item in project.objects if item.object_id in object_ids
        ]
        return run_ids, ordered_objects

    def _restore_staged_paths(self, moved_paths):
        errors = []
        for original, staged in reversed(list(moved_paths or [])):
            if not staged.exists():
                continue
            try:
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(staged), str(original))
            except OSError as exc:
                errors.append("%s: %s" % (original, exc))
        if errors:
            raise OSError(
                "Could not restore staged project files: %s" % "; ".join(errors)
            )

    def _save_run_record(self, project, run):
        run_dir = self.resolve_relative_path(project, run.run_directory)
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / "run.json"
        self._write_json(path, self._json_value(run.to_dict()))

    def _write_run_summary(self, project, run):
        run_dir = self.resolve_relative_path(project, run.run_directory)
        lines = [
            "RASP5 analysis run",
            "Method: %s" % run.method,
            "Status: %s" % run.status,
            "Started: %s" % run.started_at,
            "Finished: %s" % run.finished_at,
            "Inputs: %s" % ", ".join(run.input_object_ids),
            "Outputs: %s" % ", ".join(run.output_object_ids),
        ]
        if run.generated_config_path:
            lines.append("Generated configuration: %s" % run.generated_config_path)
        if run.log_paths:
            lines.append("Logs: %s" % ", ".join(run.log_paths))
        if run.error_message:
            lines.extend(["", "Error:", run.error_message])
        self._atomic_write(run_dir / "summary.txt", ("\n".join(lines) + "\n").encode("utf-8"))

    def _required_run(self, project, run_id):
        run = project.run_by_id(run_id)
        if run is None:
            raise ValueError("Project analysis run does not exist: %s" % run_id)
        return run

    def _relative_if_present(self, project, path):
        text = str(path or "").strip()
        if not text:
            return ""
        candidate = Path(text).resolve()
        cache_root = (
            Path(project.root_path).resolve() / self.CACHE_DIRECTORY
        ).resolve()
        if self._is_inside(candidate, cache_root):
            raise ValueError(
                "Persistent run configuration and logs cannot be stored in the project cache: %s"
                % candidate
            )
        return self.relative_path(project, candidate)

    def _available_destination(self, directory, filename):
        clean_name = re.sub(r"[^A-Za-z0-9._ -]+", "_", str(filename or "data"))
        candidate = directory / clean_name
        index = 2
        while candidate.exists():
            candidate = directory / ("%s_%s%s" % (Path(clean_name).stem, index, Path(clean_name).suffix))
            index += 1
        return candidate

    def _new_object_id(self, object_type):
        prefix = re.sub(r"[^a-z0-9]+", "_", str(object_type or "object").lower()).strip("_")
        return "%s_%s" % (prefix or "object", uuid.uuid4().hex[:12])

    def _is_inside(self, path, root):
        try:
            Path(path).resolve().relative_to(Path(root).resolve())
            return True
        except ValueError:
            return False

    def _json_value(self, value):
        if is_dataclass(value):
            return self._json_value(asdict(value))
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {str(key): self._json_value(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [self._json_value(item) for item in value]
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        return str(value)

    def _timestamp(self):
        return datetime.now().isoformat(timespec="seconds")
