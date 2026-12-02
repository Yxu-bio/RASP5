"""Power profiles on the existing campaign queue, preserving the frozen null runner."""
import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"tools"))
import run_weave_epoch_campaign as coordinator
from weave_baseline_protocol import contract
from weave_simple_null_profile import summarize as paired_summary

ORIGINAL_SOURCES = coordinator.source_files
ORIGINAL_PLAN = coordinator.make_plan
ORIGINAL_COMMAND = coordinator.command
PROFILES = {"simple-power-3": (3., "upper", 202610252000, 800000000),
            "simple-power-0p3": (.3, "lower", 202610253000, 900000000)}


def sources():
    result = ORIGINAL_SOURCES()
    path = Path(__file__).resolve()
    result[path.as_posix()] = coordinator.digest(path)
    return result


def plan(outer, chunk, profile):
    ORIGINAL_PLAN(outer, chunk, "simple-null")
    if profile not in PROFILES:
        raise ValueError("Unknown power profile")
    _, _, forward, audit = PROFILES[profile]
    rows = []
    for first in range(1, outer+1, chunk):
        block = (first-1)//chunk
        for mode in ("known", "refit"):
            rows.append(dict(id="%s-b%03d" % (mode,block+1), scenario=mode,
                first=first, count=min(chunk,outer-first+1),
                forward_seed=forward+block, audit_seed_base=audit+1000*block))
    return rows


def declaration(profile):
    multiplier, tail, _, _ = PROFILES[profile]
    return dict(target="conditional power of separate reconstruction", multiplier=multiplier,
        primary_route="reconstructed_both", tail=tail, alpha=.05,
        score="(1 + inclusive extreme count)/(B + 1)", threshold="score <= 0.05",
        unit="independent outer dataset; known/refit are paired on identical forward data",
        conditioning="fixed tree, constant settings, independent equal root priors and both observed tip states",
        reconstruction="marginal trait model and independent DEC; neither receives true ancestral paths or multiplier",
        alternative="generator trait-dependent dispersal is deliberately absent from independent geographic reconstruction",
        parameters="known fixes Q and baseline d/e; refit estimates Q and d/e",
        replacement="none for monomorphic outer data, failed fits or incomplete tests",
        interval="marginal exact 95% Clopper-Pearson over analyzable outer datasets",
        stopping="fixed outer target; no score-dependent stopping or tail selection")


def initialize(root, options, resume):
    profile = options["profile"]
    expected_plan = plan(options["outer"], options["chunk"], profile)
    manifest = root/"campaign.json"
    if resume:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if (data.get("format") != coordinator.FORMAT or data.get("options") != options
                or data.get("plan") != expected_plan or data.get("declaration") != declaration(profile)):
            raise ValueError("Power resume requires the identical scientific plan and declaration")
        if data["implementation"] != sources():
            raise ValueError("Power implementation changed; do not mix versions")
        for name, expected in data["inputs"].items():
            path = (root/name).resolve()
            if root not in path.parents or coordinator.digest(path) != expected:
                raise ValueError("Changed power input: "+name)
        return data
    root.mkdir(parents=True, exist_ok=False)
    if coordinator.shutil.disk_usage(str(root)).free < 2*1024**3:
        raise ValueError("Reserve at least 2 GiB for evidence")
    inputs = root/"inputs"
    inputs.mkdir()
    (inputs/"n8.nwk").write_text(coordinator.balanced_tree(8),encoding="ascii")
    base = coordinator.load_design(ROOT/"tools/weave_forward_designs/constant-equal-null.json")
    multiplier, tail, _, _ = PROFILES[profile]
    for row in expected_plan:
        cfg = deepcopy(base)
        cfg.update(tree="n8.nwk",replicates=row["count"],seed=row["forward_seed"],
                   threads=options["threads"],trait_multipliers=[1.,multiplier])
        coordinator.validate_design(cfg)
        contract(cfg,row["scenario"],tail)
        coordinator.save(inputs/(row["id"]+".json"),cfg)
    data = dict(format=coordinator.FORMAT,status="prepared",options=options,
        plan=expected_plan,chunks={},implementation=sources(),declaration=declaration(profile),
        inputs={p.relative_to(root).as_posix():coordinator.digest(p) for p in inputs.iterdir()})
    coordinator.save(manifest,data)
    return data


def command(root, row, options, destination):
    mode = row["scenario"]
    cmd = ORIGINAL_COMMAND(root,row,options,destination)
    return cmd + ["--simple-baseline","--parameter-mode",mode,"--arms",
                  "known_epochs" if mode == "known" else "fitted_homogeneous",
                  "--tail",PROFILES[options["profile"]][1]]


def validate_chunk(root, row, options, design):
    from infrastructure.biogeo_rs.cli import read_key_values
    from infrastructure.phytools.trait_history_reader import TraitHistoryReader
    result = coordinator.read_receipt(root/"experiment.json",coordinator.EXPERIMENT)
    cfg = coordinator.load_design(root/"forward/design.json")
    expected = coordinator.load_design(design)
    if coordinator.digest(root/"forward/tree.nwk") != coordinator.digest(expected["tree"]):
        raise ValueError("Power tree differs from its frozen input")
    cfg.pop("tree")
    expected.pop("tree")
    mode, tail = row["scenario"], PROFILES[options["profile"]][1]
    arm = "known_epochs" if mode == "known" else "fitted_homogeneous"
    spec = contract(cfg,mode,tail)
    if (cfg != expected or result.get("baseline") != spec or result.get("parameter_mode") != mode
            or result.get("tail") != tail or result.get("arms") != [arm]
            or (result["requested"],result["B"],result["K"],result["audit_seed_base"]) !=
               (row["count"],options["inner"],options["histories"],row["audit_seed_base"])):
        raise ValueError("Power result differs from its prespecified settings")
    checked = coordinator.verify(root)
    convergence, samples = Counter(), []
    for rec in result["records"]:
        truth = root/"forward"/("sample-%06d" % rec["replicate"])/"truth.json"
        eligible = json.loads(truth.read_text(encoding="utf-8"))["eligibility"]["both_tip_traits"]
        if (rec["reconstruction_status"] == "ineligible_monomorphic") != (not eligible):
            raise ValueError("Power outer eligibility disagrees with its forward data")
        sample = dict(replicate=rec["replicate"],eligible=eligible,truth_sha256=coordinator.digest(truth),
            scores={"upper":{},"lower":{}},reconstruction_status=rec["reconstruction_status"],
            audit_status=rec.get("audit_status"))
        samples.append(sample)
        if not eligible:
            convergence["not_attempted"] += 1
            continue
        report_path = (root/rec["reconstruction_report"]).resolve()
        if root.resolve() not in report_path.parents:
            raise ValueError("Unsafe power reconstruction path")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        native = list(report_path.parent.glob("reconstruction project/runs/*/biogeo-rs-single/result/metadata.tsv"))
        if len(native) > 1:
            raise ValueError("Multiple geographic fits for a power replicate")
        if native:
            metadata = read_key_values(native[0].read_text(encoding="utf-8-sig"),"biogeo-analysis-result-v3")
            if mode == "known":
                if metadata.get("mode") != "evaluate" or metadata.get("optimization_performed") != "false":
                    raise ValueError("Known geographic parameters were optimized")
                if report["status"] == "complete" and report.get("fixed_geographic_rates") != spec["geographic_rates"]:
                    raise ValueError("Known geographic rates changed")
                convergence["fixed_evaluation"] += 1
            else:
                raw = metadata.get("optimization_converged")
                if metadata.get("mode") != "optimize" or raw not in ("true","false"):
                    raise ValueError("Unexpected geographic optimization metadata")
                convergence["converged" if raw == "true" else "not_converged"] += 1
        else:
            convergence["unavailable"] += 1
        if rec.get("audit_status") != "complete":
            continue
        audit_path = (root/rec["audit"]).resolve()
        if root.resolve() not in audit_path.parents:
            raise ValueError("Unsafe power audit path")
        audit = coordinator.read_receipt(audit_path,"rasp5-weave-epoch-audit-v1")
        if audit.get("parameter_mode") != mode or audit.get("tail") != tail or set(audit["arms"]) != {arm}:
            raise ValueError("Power audit uses an unexpected parameter mode or tail")
        for manifest in audit_path.parent.rglob("trait-histories.json"):
            reader = TraitHistoryReader(manifest,deep=True)
            if reader.config.model != "ARD" or reader.config.root_prior != "equal":
                raise ValueError("Power trait model or root prior changed")
            if mode == "known":
                if reader.Q != spec["Q"] or reader.metadata["rate_matrix_mode"] != "fixed_developer":
                    raise ValueError("Known power Q was refitted")
            elif reader.metadata["rate_matrix_mode"] != "empirical":
                raise ValueError("Refit power Q was not estimated")
        # verify() independently recomputed these ranks from saved U and S values.
        sample["scores"][tail] = deepcopy(audit["arms"][arm]["scores"])
    checked.update(geographic_convergence=convergence,directional_samples=samples)
    return result, checked


def summarize(data):
    result = paired_summary(data)
    tail = PROFILES[data["options"]["profile"]][1]
    for mode in result["modes"].values():
        mode["tails"] = {tail:mode["tails"][tail]}
    result["paired"] = {tail:result["paired"][tail]}
    result.update(declaration=declaration(data["options"]["profile"]))
    return result


@contextmanager
def profile_scope():
    # Reuse the exact queue/resume/cancellation implementation while leaving the
    # already frozen null campaign's source files and fingerprints unchanged.
    with ExitStack() as stack:
        for name, function in dict(source_files=sources,make_plan=plan,initialize=initialize,
                command=command,validate_chunk=validate_chunk,summarize=summarize).items():
            stack.enter_context(patch.object(coordinator,name,function))
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True)
    parser.add_argument("--multiplier",type=float,choices=(3.,.3),required=True)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--through",type=int)
    for name, default in (("outer",100),("chunk",5),("inner",19),("histories",8),
                          ("threads",4),("jobs",2),("max-attempts",1000)):
        parser.add_argument("--"+name,type=int,default=default)
    args = parser.parse_args()
    options = {k:getattr(args,k) for k in ("outer","chunk","inner","histories","threads","jobs","max_attempts")}
    options["profile"] = "simple-power-3" if args.multiplier == 3 else "simple-power-0p3"
    coordinator.stage_plan(plan(args.outer,args.chunk,options["profile"]),args.outer,args.through)
    if not (1 <= args.inner <= args.max_attempts <= 100000 and 2 <= args.histories <= 10000
            and 1 <= args.threads <= 8 and 1 <= args.jobs <= 4 and args.jobs*args.threads <= 8):
        parser.error("Invalid limits or more than eight native workers")
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    root = Path(args.output).resolve()
    if root.drive.upper() != "D:":
        parser.error("Power evidence must be on D:")
    with profile_scope(), coordinator.campaign_lock(root):
        return coordinator.run(root,options,args.resume,args.through)


if __name__ == "__main__":
    sys.exit(main())
