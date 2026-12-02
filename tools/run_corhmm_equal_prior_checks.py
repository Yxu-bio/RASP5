"""Official numeric equal roots and read-only compatibility for the old alias."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--legacy-root", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True, exist_ok=False)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from domain.models.corhmm_config import CorHMMConfig
    from domain.models.corhmm_history_config import CorHMMHistoryConfig
    from domain.models.state_matrix import StateMatrix
    from application.services.corhmm_analysis_service import CorHMMAnalysisService
    from application.services.corhmm_history_service import CorHMMHistoryService
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from infrastructure.corhmm.history_reader import CorHMMHistoryReader
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.phytools.trait_history_reader import sha256
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from infrastructure.process_launch import no_console_creationflags
    from ete3 import Tree
    checks = []
    def passed(message):
        checks.append(message)
        print("PASS " + message, flush=True)
    old_config = CorHMMConfig(["X"], "X", root_prior="flat")
    assert old_config.root_prior == asdict(old_config)["root_prior"] == "equal"
    old_config.root_prior = "flat"
    old_config.validate()
    assert old_config.root_prior == "equal"
    assert CorHMMConfig(["X"]).root_prior == "yang"
    passed("Legacy alias normalizes to equal; official Yang default unchanged")
    app = boot.build_qt_application()
    from gui.dialogs.corhmm_config_dialog import CorHMMConfigDialog
    from PyQt5.QtTest import QTest
    dialog = CorHMMConfigDialog(["X"], old_config)
    combo = dialog.controls["root_prior"]
    assert combo.currentText() == "Equal" and combo.currentData() == "equal"
    assert combo.findData("flat") == -1
    assert dialog._collect_config().root_prior == "equal"
    dialog.close()
    dialog.deleteLater()
    QTest.qWait(30)
    passed("GUI Equal emits equal, including restored legacy configuration")
    runner = PhytoolsRunner(root/"engines/R/bin/Rscript.exe", root/"engines/R/site-library")
    service, histories = CorHMMAnalysisService(runner), CorHMMHistoryService(runner)
    tree = Tree("(((a:1,b:1):1,(c:1,d:1):1):1,((e:1,f:1):1,(g:1,h:1):1):1);", format=1)
    matrix = StateMatrix([], list("abcdefgh"), ["X"],
        [dict(Name=n, X=v) for n,v in zip("abcdefgh", ["F","F","T","T","F","T","F","T"])], "")
    for categories in (1, 2):
        cfg = CorHMMConfig(["X"], "X", model="ER", rate_categories=categories,
            root_prior="equal", starts=2, threads=2, max_evaluations=3000)
        folder = work / ("equal-%d" % categories)
        result = service.analyze(tree=tree, matrix=matrix, config=cfg, directory=folder)
        for file in (folder/"request.json", folder/"corhmm_result.json", folder/"start_001/request.json"):
            data = json.loads(file.read_text(encoding="utf-8"))
            assert data["config"]["root_prior"] == "equal"
        weights = result.model_statistics["root_prior_weights"]
        assert weights == [1/(2*categories)]*(2*categories)
        for start in (1, 2):
            replay = subprocess.run([str(runner.resolve_rscript_path()), "--vanilla",
                str(root/"tools/corhmm_reference_check.R"), str(folder/("start_%03d/request.json" % start))],
                env=build_r_subprocess_environment(root/"engines/R/site-library"),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=no_console_creationflags(), timeout=180)
            (folder/("reference-%d.log" % start)).write_bytes(replay.stdout)
            assert replay.returncode == 0, replay.stdout.decode("utf-8", errors="replace")
        snapshot = work / ("equal-%d.snapshot.json" % categories)
        snapshots = TraitResultSnapshotService()
        snapshots.write(result, snapshot, project_root=work)
        restored = snapshots.read(snapshot, reference_tree=tree, project_root=work)
        assert restored.config.root_prior == "equal"
        reader = histories.analyze(source_directory=folder, config=CorHMMHistoryConfig(histories=2, threads=2),
            directory=work/("histories-%d" % categories), expected_statistics=result.model_statistics)
        assert reader.config.root_prior == "equal" and reader.fit["sampling_root_prior"] == weights
        passed("Equal %d category: two starts, direct native replay, snapshot and real histories" % categories)
    legacy_root = Path(args.legacy_root)
    source = legacy_root/"ER_2_flat-fit"
    payload = json.loads((source/"corhmm_result.json").read_text(encoding="utf-8"))
    assert payload["config"]["root_prior"] == "flat"
    legacy = CorHMMHistoryReader(legacy_root/"ER_2_flat-histories/corhmm-histories.json")
    assert legacy.config.root_prior == "equal"
    fingerprints = {p: sha256(p) for p in source.rglob("*") if p.is_file()}
    fingerprints.update({legacy.local(n): sha256(legacy.local(n)) for n in legacy.files})
    cfg = CorHMMHistoryConfig(**legacy.metadata["config"])
    cfg.histories, cfg.threads = 2, 2
    assert legacy.sample(1)["intervals"] and legacy.observed_view().sample(2)["intervals"]
    try:
        histories.analyze(source_directory=source, config=cfg, directory=work/"legacy-replay")
    except ValueError as exc:
        assert "No automatic refit" in str(exc)
    else:
        raise AssertionError("Retired fit was executed")
    assert not (work/"legacy-replay").exists()
    assert all(sha256(p) == h for p,h in fingerprints.items())
    passed("Archived histories reopen offline; sampling an old fit is rejected before creating files or launching R")
    (work/"report.json").write_text(json.dumps(dict(status="passed", checks=checks), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
