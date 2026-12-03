"""Reconcile an unfinished manifest entry with its last complete run record."""
from dataclasses import replace
import hashlib
import json
import re

from domain.models.rasp_project import AnalysisRun


def recover_record(service, project, run):
    directory = service.resolve_relative_path(project, run.run_directory)
    record = service.resolve_relative_path(project, run.run_directory + "/run.json")
    interrupted = replace(run, status="interrupted", finished_at=service._timestamp(),
                          error_message="The previous RASP5 session ended before this run reported completion.")
    try:
        raw = record.read_bytes()
    except FileNotFoundError:
        return interrupted
    try:
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid run record.")
        if data.get("status") == "running":
            return interrupted
        if data.get("status") not in ("completed", "failed", "cancelled", "interrupted"):
            raise ValueError("Missing or unknown final status.")
        expected = run.to_dict()
        for key in ("id", "method", "inputs", "outputs", "requested_config", "run_directory", "started_at"):
            if data.get(key) != expected[key]:
                raise ValueError("Run record does not match the project (%s)." % key)
        for key, kind in (("finished_at", str), ("effective_parameters", dict), ("engine", dict),
                          ("log_paths", list), ("generated_config_path", str), ("error_message", str)):
            if not isinstance(data.get(key), kind):
                raise ValueError("Invalid final record field: %s." % key)
        final = AnalysisRun.from_dict(data)
        if not final.finished_at or any(not isinstance(p, str) or not p for p in data["log_paths"]):
            raise ValueError("Incomplete final record.")
        final.display_name = run.display_name
        for path in final.log_paths + ([final.generated_config_path] if final.generated_config_path else []):
            service.resolve_relative_path(project, path)
        if final.status == "completed":
            _verify_outputs(service, project, final)
        return final
    except (ValueError, KeyError, TypeError, FileNotFoundError) as exc:
        # Do not destroy the only evidence of a damaged or mismatched final record.
        backup = directory / ("run-before-recovery-%s.json" % hashlib.sha256(raw).hexdigest())
        service._atomic_write(backup, raw)
        interrupted.error_message = "Completion could not be verified: %s Original record: %s" % (exc, backup.name)
        return interrupted


def _verify_outputs(service, project, run):
    if not run.output_object_ids:
        raise ValueError("No result objects were registered.")
    for identity in run.output_object_ids:
        item = project.object_by_id(identity)
        if item is None or item.generated_by_run_id != run.run_id:
            raise ValueError("Result %s is missing or belongs to another analysis." % identity)
        files = [(item.relative_path, item.sha256)]
        for entry in item.metadata.get("source_file_manifest", []):
            if not isinstance(entry, dict):
                raise ValueError("Invalid source file record.")
            files.append((entry.get("path"), entry.get("sha256")))
        if "nodes_tree_path" in item.metadata or "nodes_tree_sha256" in item.metadata:
            files.append((item.metadata.get("nodes_tree_path"), item.metadata.get("nodes_tree_sha256")))
        for path, digest in files:
            if not path or not isinstance(digest, str) or not re.fullmatch("[0-9a-fA-F]{64}", digest):
                raise ValueError("Missing file identity for result %s." % identity)
            service.verify_relative_file(project, path, expected_sha256=digest, label=path)
        path = service.resolve_object_path(project, item)
        if item.object_type == "regional_assembly_result":
            from application.services.regional_assembly_service import RegionalAssemblyService
            RegionalAssemblyService.read(path, registered_sha256=item.sha256)
        elif item.object_type == "reconstruction_result" and item.metadata.get("method") == "biogeo-rs":
            from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
            reader = BiogeographicResultSnapshotService()
            tree = next((source for source in (project.object_by_id(i) for i in run.input_object_ids)
                         if source and source.object_type == "tree"), None)
            result = reader.read(path, None, project.root_path, reference_tree_path=(
                service.resolve_object_path(project, tree) if tree else None))
            reader.verify_posterior_artifact(result.model_statistics, project.root_path)
