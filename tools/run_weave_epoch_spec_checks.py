"""Replay a saved small native audit through the versioned experiment contract."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root), str(root/"tools")]
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from run_weave_epoch_experiment import audit, read_receipt, digest, receipt
    from weave_forward import save
    from domain.models.analysis_spec import AnalysisSpec
    old_path = Path(args.audit)
    old_hash = digest(old_path)
    old = read_receipt(old_path, "rasp5-weave-epoch-audit-v1")
    reconstruction = Path(old["source_reconstruction"])
    source = json.loads((reconstruction/"report.json").read_text(encoding="utf-8"))
    request = json.loads((old_path.parent/next(iter(old["arms"]))/"simulation/request.json").read_text(encoding="utf-8"))
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    new = audit(Path(source["source"]), reconstruction, output/"native", old["replicate"],
        old["B"], old["K"], 2, request["max_attempts"], old["seed"],
        tail=old.get("tail", "upper"), parameter_mode=old.get("parameter_mode", "refit"), arms=tuple(old["arms"]))
    assert new["observed_routes"] == old["observed_routes"]
    for name in old["arms"]:
        for key in ("scores", "generation", "model"):
            assert new["arms"][name][key] == old["arms"][name][key], (name, key)
        for a, b in zip(new["arms"][name]["records"], old["arms"][name]["records"]):
            assert a["routes"] == b["routes"]
    path = output/"native/audit.json"
    before = receipt(path.parent, set())
    with patch("subprocess.Popen", side_effect=AssertionError("offline engine launch")):
        read_receipt(path, "rasp5-weave-epoch-audit-v1")
        read_receipt(old_path, "rasp5-weave-epoch-audit-v1")
    assert before == receipt(path.parent, set()) and digest(old_path) == old_hash
    def rejects(call):
        try:
            call()
        except ValueError:
            return
        raise AssertionError("Invalid contract accepted")
    spec = AnalysisSpec(new["analysis_spec"])
    assert AnalysisSpec(spec.to_dict()).digest == spec.digest
    rejects(lambda: spec.execution_config("state_event"))
    for key, value in (("tail", "two-sided"), ("score", "RR"), ("failures", "replace")):
        bad = spec.to_dict()
        bad["inference"][key] = value
        rejects(lambda: AnalysisSpec(bad))
    bad = deepcopy(new)
    bad["tail"] = "lower" if new["tail"] == "upper" else "upper"
    save(path, bad)
    rejects(lambda: read_receipt(path, "rasp5-weave-epoch-audit-v1"))
    save(path, new)
    from run_weave_epoch_experiment import scores
    bad = deepcopy(new)
    route = "reconstructed_both"
    bad["observed_routes"][route]["summary"]["S"] = 1e99
    for arm in bad["arms"].values():
        arm["scores"] = scores(bad["observed_routes"], arm["records"], bad["B"], bad["tail"])
    save(path, bad)
    rejects(lambda: read_receipt(path, "rasp5-weave-epoch-audit-v1"))
    save(path, new)
    bad_spec = spec.to_dict()
    del bad_spec["model_specification"]["snapshot"]
    rejects(lambda: AnalysisSpec(bad_spec))
    save(output/"report.json", dict(status="passed", checks=["native_exact_old_regression",
        "offline_new_and_legacy_no_write", "contract_roundtrip_and_rejections"]))
    print("PASS native old/new exact statistics, offline compatibility and strict contract", flush=True)


if __name__ == "__main__":
    main()
