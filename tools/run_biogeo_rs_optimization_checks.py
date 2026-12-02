"""Real six-model runs and persisted optimization diagnostics for the current CLI."""
import hashlib
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))

from ete3 import Tree
from application.services.biogeo_rs_model_service import BiogeoRSModelService
from application.services.model_comparison_snapshot_service import ModelComparisonSnapshotService
from application.services.result_table_service import ResultTableService
from infrastructure.biogeo_rs.cli import BiogeoCLI, BiogeoProtocolError, read_key_values, stable_fingerprint
from infrastructure.biogeo_rs.optimization import read_optimization_starts


def main():
    root = Path("D:/RASP5_Optimization_Integration_20260929") / datetime.now().strftime("%H%M%S_%f")
    root.mkdir(parents=True)
    (root / "tmp").mkdir()
    os.environ["TEMP"] = os.environ["TMP"] = str(root / "tmp")
    source = root / "tree.nwk"
    source.write_text("(((t1:1,t2:1):1,(t3:1,t4:1):1):1,((t5:1,t6:1):1,(t7:1,t8:1):1):1);", encoding="utf-8")
    tree = Tree(str(source), format=1)
    matrix = SimpleNamespace(state_columns=["State"], rows=[
        {"Name": "t%d" % (i + 1), "State": state}
        for i, state in enumerate(("A", "AB", "B", "C", "AC", "C", "BC", "A"))])
    service = BiogeoRSModelService()
    assert service.cli.handshake()[1] == BiogeoCLI.OPTIMIZATION_DEV_SHA256
    for include in (False, True):
        config = service.default_config(3)
        config.include_null_range = include
        run = root / ("\u4e2d\u6587 run " + str(include))
        result = service.analyze(tree=tree, matrix=matrix, source_tree_path=source,
                                 config=config, run_directory=run)
        assert result.engine_version == "0.1.3-dev.20260929"
        assert len(result.rows) == 6 and all(r.success and r.converged for r in result.rows)
        for row in result.rows:
            starts = row.optimization_starts
            assert starts and sum(s["selected"] for s in starts) == 1
            if "+J" in row.model_name:
                assert any(s["stage"] == "nested_j_zero" for s in starts)
            assert next(s for s in starts if s["selected"])["lnL"] == row.log_likelihood
        snapshot = ModelComparisonSnapshotService().write(result, run / "result.json", root)
        restored = ModelComparisonSnapshotService().read(snapshot, root)
        assert [r.optimization_starts for r in restored.rows] == [r.optimization_starts for r in result.rows]
        tables = ResultTableService()._comparison(snapshot, root)["tables"]
        summary = next(t for t in tables if t["title"] == "Optimization starts")
        parameters = next(t for t in tables if t["title"] == "Optimization parameters")
        assert len(summary["rows"]) == sum(len(r.optimization_starts) for r in result.rows)
        assert len(parameters["rows"]) > len(summary["rows"])
        direct = root / ("direct " + str(include))
        service.cli.run(["model-workflow", "--request", str(run / "biogeo-rs/workflow.tsv"),
                         "--output-dir", str(direct)])
        comparison = "model-batch/comparison.tsv"
        assert hashlib.sha256((direct / comparison).read_bytes()).digest() == hashlib.sha256(
            (run / "biogeo-rs/workflow-result" / comparison).read_bytes()).digest()
        print("PASS six models, diagnostics, reopen, direct CLI parity; include_null_range=%s" % include, flush=True)

    schemas = service.cli.executable.parent / "schemas"
    artifact = Path(result.rows[0].artifact_path)
    metadata = read_key_values((artifact / "metadata.tsv").read_text(encoding="utf-8"))
    bad = root / "bad-diagnostics"
    bad.mkdir()
    diag = bad / "optimization-starts.tsv"
    original = (artifact / diag.name).read_bytes()
    diag.write_bytes(original + b"\n")
    try:
        read_optimization_starts(bad, schemas, metadata)
    except BiogeoProtocolError as exc:
        assert "fingerprint" in str(exc)
    else:
        raise AssertionError("Changed diagnostics were accepted")
    diag.write_bytes(original.replace(b"biogeo-optimization-starts-v1", b"biogeo-optimization-starts-v999"))
    altered = dict(metadata, optimization_diagnostics_fingerprint=stable_fingerprint(diag.read_bytes()))
    try:
        read_optimization_starts(bad, schemas, altered)
    except BiogeoProtocolError:
        pass
    else:
        raise AssertionError("Unknown diagnostics format was accepted")
    old = root / "legacy-without-diagnostics"
    old.mkdir()
    assert read_optimization_starts(old, schemas, {"format": "biogeo-analysis-result-v2"}) == []
    relocated = root / "relocated"
    shutil.copytree(run, relocated)
    # Snapshots restore relative paths using the new project root.
    relative_snapshot = run.relative_to(root) / "result.json"
    restored_root = root / "copied-project"
    shutil.copytree(run, restored_root / run.relative_to(root))
    relocated_tables = ResultTableService()._comparison(restored_root / relative_snapshot, restored_root)
    assert next(t for t in relocated_tables["tables"] if t["title"] == "Optimization starts")["rows"] == summary["rows"]
    print("PASS unknown/tampered diagnostics, legacy absence, relocated result display", flush=True)
    print("Evidence:", root)


if __name__ == "__main__":
    main()
