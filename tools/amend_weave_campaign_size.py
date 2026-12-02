"""Record a user-requested sample-plan reduction without dropping executed IDs."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"tools"))
import run_weave_epoch_campaign as coordinator


def amend(root, outer, reason):
    path = root/"campaign.json"
    original = path.read_bytes()
    data = json.loads(original)
    if data["status"] not in ("cancelled", "checkpoint", "checkpoint_with_failures"):
        raise ValueError("Stop the campaign at a saved checkpoint before amending its plan")
    options = data["options"]
    coordinator.initialize(root, options, True)
    if not reason.strip() or type(outer) is not int or not options["chunk"] <= outer < options["outer"]:
        raise ValueError("An explicit reason and a smaller valid target are required")
    plan = coordinator.make_plan(outer, options["chunk"], options.get("profile", "epoch"))
    allowed = {r["id"] for r in plan}
    if any(p.name not in allowed for p in (root/"chunks").iterdir() if p.is_dir()):
        raise ValueError("The amendment would discard an executed or interrupted sample block")
    previous = {r["id"]: r for r in data["plan"]}
    if any(r != previous.get(r["id"]) for r in plan):
        raise ValueError("The amendment must preserve all retained block seeds and boundaries")
    archive = root/("campaign-before-target-%d.json" % outer)
    receipt = root/("plan-amendment-target-%d.json" % outer)
    if archive.exists() or receipt.exists():
        raise ValueError("Amendment evidence already exists; inspect it before proceeding")
    archive.write_bytes(original)
    record = dict(format="rasp5-weave-user-plan-amendment-v1", time_unix=time.time(),
        prior_manifest=archive.name, prior_sha256=coordinator.digest(archive),
        old_target=options["outer"], new_target=outer, reason=reason,
        prior_verified_blocks=sorted(data["chunks"]),
        selection="user-requested resource allocation, not selection by statistical significance",
        prior_results="First 30-dataset results were already known when this amendment was requested")
    coordinator.save(receipt, record)
    data["options"]["outer"] = outer
    data["plan"], data["through"] = plan, outer
    data.setdefault("plan_amendments", []).append(dict(path=receipt.name, sha256=coordinator.digest(receipt)))
    data["summary"] = coordinator.summarize(data)
    coordinator.save(path, data)
    if (root/"CANCEL").exists():
        (root/"CANCEL").rename(root/("CANCEL-acknowledged-target-%d" % outer))
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", required=True)
    parser.add_argument("--outer", type=int, required=True)
    parser.add_argument("--reason", required=True)
    args = parser.parse_args()
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    root = Path(args.campaign).resolve()
    if root.drive.upper() != "D:":
        parser.error("Evidence must remain on D:")
    with coordinator.campaign_lock(root):
        print(json.dumps(amend(root, args.outer, args.reason), indent=2))


if __name__ == "__main__":
    main()
