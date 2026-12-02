import json
from dataclasses import fields
from pathlib import Path

from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
from domain.models.biogeobears_model_test_result import (
    BioGeoBEARSModelTestLRTEntry,
    BioGeoBEARSModelTestResult,
    BioGeoBEARSModelTestRow,
)


class ModelComparisonSnapshotService:
    FORMAT = "rasp5_model_comparison"
    VERSION = 1
    FIELDS = tuple(item.name for item in fields(BioGeoBEARSModelTestResult) if item.name != "model_results")

    def __init__(self):
        self.paths = BiogeographicResultSnapshotService()

    def write(self, result, file_path, project_root):
        root = Path(project_root).resolve()
        payload = {"format": self.FORMAT, "version": self.VERSION}
        for name in self.FIELDS:
            payload[name] = self.paths._portable_value(getattr(result, name), root)
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def read(self, file_path, project_root):
        payload = json.loads(Path(file_path).read_text(encoding="utf-8-sig"))
        if payload.get("format") != self.FORMAT or payload.get("version") != self.VERSION:
            raise ValueError("Unsupported RASP5 model comparison snapshot.")
        root = Path(project_root).resolve()
        defaults = BioGeoBEARSModelTestResult()
        data = {
            name: self.paths._restore_value(payload.get(name, getattr(defaults, name)), root)
            for name in self.FIELDS
        }
        data["rows"] = [BioGeoBEARSModelTestRow(**row) for row in data["rows"]]
        data["lrt_entries"] = [BioGeoBEARSModelTestLRTEntry(**row) for row in data["lrt_entries"]]
        return BioGeoBEARSModelTestResult(**data)
