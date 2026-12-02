"""Developer paired known-epoch/constant-Q conditional null experiment.

Geographic histories are fixed within each outer dataset, not regenerated in
the inner loop. Ordinary Mk/SIMMAP is the identical measurement pipeline in all
arms. This is not a new GUI inference mode or a fitted epoch model.
"""
import argparse
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, wait
import csv
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys
import threading
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from infrastructure.task_cancellation import (CancellationToken, cancellation_scope,
    check_cancelled, CancellableThreadPoolExecutor)
from infrastructure.weave.epoch_trait_simulator import (FORMAT as MODEL_FORMAT,
    simulate, intervals, time_average_model, validate_model)
from weave_forward import save, truth_inputs, load_design, run as forward_run
from run_weave_forward_reconstruction import inspect_forward, reconstruct, native_cli_cancellation

FORMAT = "rasp5-weave-epoch-experiment-v1"
ARMS = ("known_epochs", "known_time_average", "fitted_homogeneous")
ROUTES = ("truth_truth", "reconstructed_trait_truth_geo", "truth_trait_reconstructed_geo", "reconstructed_both")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while True:
            check_cancelled()
            block = stream.read(1024*1024)
            if not block:
                return h.hexdigest()
            h.update(block)


def receipt(root, exclude):
    result = {}
    for p in sorted(Path(root).rglob("*")):
        check_cancelled()
        if p.is_file() and p.relative_to(root).as_posix() not in exclude:
            result[p.relative_to(root).as_posix()] = digest(p)
    return result


def read_receipt(path, expected_format):
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    formats = (expected_format, "rasp5-weave-epoch-audit-v2") if expected_format == "rasp5-weave-epoch-audit-v1" else (expected_format,)
    if data.get("format") not in formats or data.get("status") != "complete":
        raise ValueError("Unknown or incomplete epoch experiment receipt")
    if not isinstance(data.get("files"), dict) or not data["files"]:
        raise ValueError("Missing epoch experiment file receipt")
    for relative, expected in data["files"].items():
        local = (path.parent / relative).resolve()
        if path.parent not in local.parents or digest(local) != expected:
            raise ValueError("Changed/unsafe epoch experiment companion: " + relative)
    if data.get("format") == "rasp5-weave-epoch-audit-v2":
        validate_audit_spec(data, path.parent)
    elif data.get("format") == "rasp5-weave-epoch-audit-v1" and "analysis_spec" in data:
        raise ValueError("Legacy audit cannot claim an unversioned contract")
    return data


def audit_spec(report, null):
    from domain.models.analysis_spec import AnalysisSpec
    from domain.models.weave_epoch_spec import payload
    return AnalysisSpec(payload(dict(null=asdict(null), pairs=report["K"], tail=report["tail"],
        parameter_mode=report["parameter_mode"], fixed_trait_Q=report["fixed_trait_Q"]),
        {name: arm["model"] for name, arm in report["arms"].items()},
        dict(forward_sha256=report["source_receipt"], reconstruction_files=report["source_files"],
             roots=report["roots"], replicate=report["replicate"]), report["model_snapshot"]))


def validate_audit_spec(report, root):
    from domain.models.analysis_spec import AnalysisSpec
    from domain.models.weave_null_config import WeaveNullConfig
    spec = AnalysisSpec(report["analysis_spec"])
    settings = spec.to_dict()["computation"]["settings"]
    null = WeaveNullConfig(**settings["null"])
    if (spec.digest != report["analysis_spec_sha256"] or spec.digest != audit_spec(report, null).digest or
            report["B"] != null.replicates or report["seed"] != null.seed or report["alpha"] != .05 or
            "analysis-spec.json" not in report["files"] or
            json.loads((root/"analysis-spec.json").read_text(encoding="utf-8")) != spec.to_dict()):
        raise ValueError("Epoch AnalysisSpec disagrees with saved audit")
    observed_path = root/"observed-routes.json"
    if ("observed-routes.json" not in report["files"] or
            json.loads(observed_path.read_text(encoding="utf-8")) != report["observed_routes"]):
        raise ValueError("Observed statistics disagree with saved artifact")
    for name, arm in report["arms"].items():
        request = json.loads((root/name/"simulation/request.json").read_text(encoding="utf-8"))
        if (request["model"] != arm["model"] or request["seed"] != null.seed or
                request["accepted_target"] != null.replicates or request["max_attempts"] != null.max_attempts or
                request["condition"] != "both_tip_states" or request["boundary"] != "younger" or
                request["direction"] != "row_to_column" or request["time_basis"] != "age_before_present"):
            raise ValueError("Epoch generator request disagrees with contract")
        for record in arm["records"]:
            relative = name + "/null-%06d/routes.json" % record["replicate"]
            if (relative not in report["files"] or
                    json.loads((root/relative).read_text(encoding="utf-8")) != record["routes"]):
                raise ValueError("Null statistics disagree with saved artifact")
        if arm["scores"] != scores(report["observed_routes"], arm["records"], null.replicates, report["tail"]):
            raise ValueError("Epoch scores disagree with contract tail or saved statistics")


def known_model(cfg):
    return validate_model(dict(format=MODEL_FORMAT, root=list(cfg["root_trait"]), periods=[
        dict(younger=p["younger"], older=p["older"], Q=[[-p["q01"], p["q01"]], [p["q10"], -p["q10"]]])
        for p in cfg["periods"]]))


def require_equal_roots(cfg, prepared):
    import math
    states = set(prepared["periods"][0]["omega"])
    root = {r["bits"]: r["probability"] for r in cfg["root_range"]}
    if (cfg["root_trait"] != [.5, .5] or set(root) != states or
            any(not math.isclose(v, 1./len(states), abs_tol=1e-12, rel_tol=0) for v in root.values())):
        raise ValueError("This matched-root experiment requires equal binary trait and equal legal-range root priors; retain fixed-A designs as separate experiments")


def generate(prepared, model, output, count, max_attempts, seed):
    from domain.models.weave_null_config import null_seed
    output.mkdir(parents=True, exist_ok=False)
    save(output/"request.json", dict(format=MODEL_FORMAT, model=model, seed=seed,
        accepted_target=count, max_attempts=max_attempts, condition="both_tip_states",
        direction="row_to_column", time_basis="age_before_present", boundary="younger"))
    accepted, attempts = [], []
    for attempt in range(1, max_attempts+1):
        check_cancelled()
        s = null_seed(seed, attempt, "epoch-simulate")
        history = simulate(prepared["nodes"], prepared["root"], model, s)
        stem = "attempt-%06d" % attempt
        save(output/(stem+".json"), history)
        with (output/(stem+".csv")).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["taxon", "value"])
            writer.writerows(sorted(history["tips"].items()))
        row = dict(attempt=attempt, seed=s, accepted=history["both_tip_states"],
                   tips=stem+".csv", history=stem+".json")
        attempts.append(row)
        if row["accepted"]:
            accepted.append(row)
        if len(accepted) == count:
            break
    result = dict(attempts=attempts, accepted=len(accepted), rejected=len(attempts)-len(accepted),
                  requested=count, limit_reached=len(accepted) < count)
    save(output/"generation.json", result)
    return accepted, result


def reconstructed_intervals(reader, graph):
    result = {}
    for sample in sorted(reader.samples):
        paths = defaultdict(list)
        for row in reader.sample(sample)["intervals"]:
            label = reader.states[row["state"]]["label"]
            if label not in ("0", "1"):
                raise ValueError("Unknown trait label")
            clade = graph.clades[graph.edges[str(row["edge"])]]
            paths[clade].append(dict(older=row["older_age"], younger=row["younger_age"], state=int(label)))
        result[sample] = dict(paths)
    return result


def route_summaries(xtrue, ytrue, omega, geo, native_record, reader=None, graph=None):
    from application.services.weave_statistics import compare_histories, summarize
    rows = {
        ROUTES[0]: [compare_histories(xtrue, ytrue, 1, omega)],
        ROUTES[2]: [compare_histories(xtrue, y, 1, geo.opportunity) for _, y in geo.histories()]}
    if native_record["status"] == "completed":
        xmaps = reconstructed_intervals(reader, graph)
        rows[ROUTES[1]] = [compare_histories(x, ytrue, 1, omega) for x in xmaps.values()]
        rows[ROUTES[3]] = native_record["history_pairs"]
    return {name: dict(summary=summarize(pair_rows), pairs=pair_rows) for name, pair_rows in rows.items()}


def scores(observed, records, target, tail="upper"):
    from application.services.weave_calibration_service import candidate_tail_score
    if tail not in ("upper", "lower"):
        raise ValueError("Predeclare upper or lower tail before generating data")
    result = {}
    for route in ROUTES:
        s = observed.get(route, {}).get("summary", {}).get("S")
        values = [r.get("routes", {}).get(route, {}).get("summary", {}).get("S") for r in records]
        if s is None or len(values) != target or any(v is None for v in values):
            result[route] = dict(status="unavailable", requested=target,
                                 available=sum(v is not None for v in values))
        else:
            value = candidate_tail_score(s, values, tail)
            result[route] = dict(status="complete", observed_S=s, trigger_5pct=value["score"] <= .05, **value)
    return result


def finish_arms(report, observed, target):
    for arm in report["arms"].values():
        arm["records"].sort(key=lambda r: r["replicate"])
        arm["scores"] = scores(observed, arm["records"], target, report.get("tail", "upper"))
        arm["fit_failures"] = sum(r["status"] != "completed" for r in arm["records"])
    report["inner_fit_failures"] = sum(a["fit_failures"] for a in report["arms"].values())
    report["test_status"] = "complete" if all(s["status"] == "complete"
        for a in report["arms"].values() for s in a["scores"].values()) else "incomplete"


def experiment_exit_code(report):
    return int(any(r.get("reconstruction_status") == "failed" or r.get("audit_status") == "failed"
                   or r.get("inner_fit_failures", 0) or r.get("test_status") == "incomplete"
                   for r in report["records"]))


def audit(forward, reconstruction, output, replicate, count, pairs, threads, max_attempts, seed, token=None,
          tail="upper", parameter_mode="refit", arms=ARMS):
    if output.exists():
        raise FileExistsError(str(output))
    owns_token = token is None
    token = token or CancellationToken()
    try:
        with cancellation_scope(token), native_cli_cancellation(token):
            return _audit(forward, reconstruction, output, replicate, count, pairs, threads, max_attempts, seed, token,
                          tail, parameter_mode, arms)
    except BaseException as exc:
        if output.exists():
            path = output/"audit.json"
            report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else dict(format="rasp5-weave-epoch-audit-v1")
            report.pop("files", None)
            report.update(status="cancelled" if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else "failed",
                          error=str(exc), traceback=traceback.format_exc())
            save(path, report)
        raise
    finally:
        if owns_token:
            token.close()


def _audit(forward, reconstruction, output, replicate, count, pairs, threads, max_attempts, seed, token,
           tail="upper", parameter_mode="refit", arms=ARMS):
    from application.services.project_service import ProjectService
    from application.services.weave_null_service import WeaveNullService
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.phytools.trait_history_reader import TraitHistoryReader
    from infrastructure.weave.history_sources import RustHistories
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_null_config import WeaveNullConfig
    cfg, prepared = inspect_forward(forward)
    require_equal_roots(cfg, prepared)
    if tail not in ("upper", "lower") or parameter_mode not in ("known", "refit"):
        raise ValueError("Invalid prespecified tail or parameter mode")
    if not arms or len(set(arms)) != len(arms) or not set(arms) <= set(ARMS):
        raise ValueError("Invalid null-generator arms")
    fixed_Q = None
    if parameter_mode == "known":
        from weave_baseline_protocol import constant_Q, validate_baseline
        validate_baseline(cfg, parameter_mode, tail)
        fixed_Q = constant_Q(cfg)
    output.mkdir(parents=True, exist_ok=False)
    saved = json.loads((reconstruction/"report.json").read_text(encoding="utf-8"))
    if saved["status"] != "complete" or saved["replicate"] != replicate or Path(saved["source"]).resolve() != forward.resolve():
        raise ValueError("Reconstruction does not bind the requested completed forward replicate")
    if saved.get("parameter_mode", "refit") != parameter_mode:
        raise ValueError("Audit and reconstruction parameter modes disagree")
    source_hashes = receipt(reconstruction, set())
    projects = ProjectService()
    project = projects.open(saved["project"])
    runner = PhytoolsRunner(ROOT/"engines/R/bin/Rscript.exe", ROOT/"engines/R/site-library")
    service = WeaveNullService(projects, runner)
    trait_item = next(o for o in project.objects if o.object_type == "trait_history_set")
    geo_item = next(o for o in project.objects if o.object_type == "biogeo_rs_bsm")
    source = TraitHistoryReader(projects.verify_object_path(project, trait_item), deep=True)
    graph = service.graph(source)
    validation = output/"geography-validation"
    validation.mkdir()
    geo = RustHistories(project, projects, service.links.bsm(project, geo_item.object_id), validation)
    service.links.compatible(graph, geo.graph)
    if geo.opportunity is None or len(geo.sample_ids) != pairs:
        raise ValueError("Expected validated epoch opportunity and exactly K geographic histories")
    if source.config.root_prior != "equal" or source.config.histories != pairs:
        raise ValueError("Matched trait root and history count required")
    if fixed_Q is not None and (source.Q != fixed_Q or source.metadata["rate_matrix_mode"] != "fixed_developer"):
        raise ValueError("Known-Q source was refitted or changed")
    truth = json.loads((forward/("sample-%06d" % replicate)/"truth.json").read_text(encoding="utf-8"))
    xt, yt = truth_inputs(truth)
    if source.observations != {r["taxon"]: str(r["trait"]) for r in truth["tips"]}:
        raise ValueError("Observed tips disagree with their forward truth")
    omega = {i: p["omega"] for i, p in enumerate(prepared["periods"])}
    if set(omega) != set(geo.opportunity):
        raise ValueError("Truth and reconstructed geographic period dictionaries differ")
    import math
    if any(set(omega[i]) != set(geo.opportunity[i]) or
           any(not math.isclose(v, geo.opportunity[i][s], rel_tol=2e-6, abs_tol=1e-8) for s,v in omega[i].items()) for i in omega):
        raise ValueError("Truth and reconstructed geographic opportunities differ")
    wc = WeaveConfig(trait_item.object_id, geo_item.object_id, "1", pairs, seed)
    null = WeaveNullConfig(count, seed, threads, "equal", max_attempts)
    null.validate()
    observed = service.replicate(0, source.local("traits.csv"), source, source.local("tree.nwk"),
                                 geo, wc, null, output, **({"fixed_Q": fixed_Q} if fixed_Q is not None else {}))
    obs_reader = TraitHistoryReader(output/observed["history_manifest"], deep=True)
    observed_routes = route_summaries(xt, yt, omega, geo, observed, obs_reader, service.graph(obs_reader))
    save(output/"observed-routes.json", observed_routes)
    matched = known_model(cfg)
    models = {ARMS[0]: matched, ARMS[1]: time_average_model(prepared["nodes"], prepared["root"], matched),
        ARMS[2]: dict(format=MODEL_FORMAT, root=[.5, .5], periods=[dict(
            younger=0., older=matched["periods"][-1]["older"], Q=observed["fit_Q"])])}
    report = dict(format="rasp5-weave-epoch-audit-v2", status="running", replicate=replicate,
        seed=seed, B=count, K=pairs, alpha=.05, tail=tail, parameter_mode=parameter_mode,
        fixed_trait_Q=fixed_Q, source_receipt=digest(forward/"run.json"),
        source_reconstruction=str(reconstruction), source_files=source_hashes, arms={},
        roots=dict(trait=cfg["root_trait"], geography=cfg["root_range"]),
        hypothesis="trait independent of fixed geography conditional on specified environmental schedule and both observed tip states",
        reconstruction=("known fixed homogeneous Q plus SIMMAP" if fixed_Q is not None else "homogeneous fitted Mk plus SIMMAP") + "; same procedure for observed and null",
        inference="developer conditional rank experiment; not calibrated for arbitrary empirical data",
        implementation={str(p.relative_to(ROOT)): digest(p) for p in (
            Path(__file__).resolve(), ROOT/"infrastructure/weave/epoch_trait_simulator.py",
            ROOT/"infrastructure/weave/history_sources.py", ROOT/"application/services/weave_null_service.py",
            ROOT/"application/services/weave_statistics.py")})
    from application.services.weave_specification import attach_spec, source_snapshot
    report["model_snapshot"] = dict(sources=source_snapshot(source, geo), trait_config=asdict(source.config),
                                   opportunity=geo.opportunity, forward_design=cfg)
    report["arms"] = {name: dict(model=models[name], records=[]) for name in arms}
    spec = audit_spec(report, null)
    attach_spec(report, spec)
    save(output/"analysis-spec.json", spec.to_dict())
    effective = spec.to_dict()
    settings = effective["computation"]["settings"]
    null = WeaveNullConfig(**settings["null"])
    count, seed, threads, max_attempts = null.replicates, null.seed, null.threads, null.max_attempts
    pairs, tail, fixed_Q = settings["pairs"], settings["tail"], settings["fixed_trait_Q"]
    wc = WeaveConfig(wc.trait_history_id, wc.bsm_history_id, wc.state_one, pairs, seed)
    models = effective["model_specification"]["generators"]
    from domain.models.trait_history_config import TraitHistoryConfig
    source.config = TraitHistoryConfig(**effective["model_specification"]["snapshot"]["trait_config"])
    arms = tuple(name for name in ARMS if name in models)
    save(output/"audit.json", report)
    jobs = []
    for name in arms:
        base = output/name
        base.mkdir()
        accepted, generation = generate(prepared, models[name], base/"simulation", count, max_attempts, seed)
        report["arms"][name] = dict(model=models[name], generation=generation, records=[])
        jobs.extend((name, i, row) for i, row in enumerate(accepted, 1))
    def fit_one(job):
        name, index, attempt = job
        base = output/name
        record = service.replicate(index, base/"simulation"/attempt["tips"], source,
            source.local("tree.nwk"), geo, wc, null, base, attempt["attempt"],
            **({"fixed_Q": fixed_Q} if fixed_Q is not None else {}))
        # The reused service records its homogeneous generator's seed phase.
        # Bind this experiment to the actual epoch generator, including on disk.
        record["simulation_seed"] = attempt["seed"]
        record["simulation_protocol"] = MODEL_FORMAT
        save(base/("null-%06d" % index)/"replicate.json", record)
        actual = json.loads((base/"simulation"/attempt["history"]).read_text(encoding="utf-8"))
        reader = TraitHistoryReader(base/record["history_manifest"], deep=True) if record["status"] == "completed" else None
        record["routes"] = route_summaries(intervals(actual), yt, omega, geo, record, reader,
                                           service.graph(reader) if reader else None)
        save(base/("null-%06d" % index)/"routes.json", record["routes"])
        return name, record
    pool = CancellableThreadPoolExecutor(max_workers=threads)
    pending, iterator = set(), iter(jobs)
    try:
        while True:
            check_cancelled()
            while len(pending) < threads*2:
                job = next(iterator, None)
                if job is None:
                    break
                pending.add(pool.submit(fit_one, job))
            if not pending:
                break
            done, pending = wait(pending, timeout=.2, return_when=FIRST_COMPLETED)
            for future in done:
                name, record = future.result()
                report["arms"][name]["records"].append(record)
                save(output/"audit.json", report)
                print("replicate %d: %d/%d inner reconstructions" % (replicate,
                      sum(len(a["records"]) for a in report["arms"].values()), len(jobs)), flush=True)
    except BaseException as exc:
        if token is not None and isinstance(exc, (KeyboardInterrupt, InterruptedError)):
            token.cancel()
        for future in pending:
            future.cancel()
        raise
    finally:
        pool.shutdown(wait=True)
    finish_arms(report, observed_routes, count)
    if receipt(reconstruction, set()) != source_hashes:
        raise ValueError("Reconstruction source changed during null experiment")
    inspect_forward(forward)
    report["observed_routes"] = observed_routes
    report["files"] = receipt(output, {"audit.json"})
    check_cancelled()
    report["status"] = "complete"
    save(output/"audit.json", report)
    read_receipt(output/"audit.json", "rasp5-weave-epoch-audit-v1")
    return report


def campaign(design_path, output, args, token):
    cfg = load_design(design_path)
    cfg["replicates"], cfg["threads"] = args.outer, args.threads
    tail = getattr(args, "tail", "upper")
    parameter_mode = getattr(args, "parameter_mode", "refit")
    arms = tuple(getattr(args, "arms", ARMS))
    baseline = None
    if getattr(args, "simple_baseline", False):
        from weave_baseline_protocol import contract
        baseline = contract(cfg, parameter_mode, tail)
        if arms != (("known_epochs",) if parameter_mode == "known" else ("fitted_homogeneous",)):
            raise ValueError("Simple baseline must use the prespecified known or fitted null generator")
    if parameter_mode == "known" and baseline is None:
        raise ValueError("Known-parameter control requires the simple baseline contract")
    if tail not in ("upper", "lower") or not arms or len(set(arms)) != len(arms) or not set(arms) <= set(ARMS):
        raise ValueError("Invalid tail or null-generator arms")
    output.mkdir(parents=True, exist_ok=False)
    report = dict(format=FORMAT, status="running", requested=args.outer, B=args.inner, K=args.histories,
        threads=args.threads, audit_seed_base=getattr(args, "audit_seed_base", 10000),
        tail=tail, parameter_mode=parameter_mode, arms=list(arms), baseline=baseline,
        multiplier=cfg["trait_multipliers"][1], records=[],
        note="Prespecified outer IDs, no replacement. Pilot rates have binomial uncertainty; not a general power estimate.")
    save(output/"experiment.json", report)
    stop = threading.Event()
    def watch():
        while not stop.wait(.1):
            if (output/"CANCEL").exists():
                token.cancel()
                (output/"forward/CANCEL").touch() if (output/"forward").exists() else None
                return
    monitor = threading.Thread(target=watch, daemon=True)
    monitor.start()
    try:
        forward = forward_run(cfg, output/"forward")
        _, prepared = inspect_forward(forward)
        require_equal_roots(cfg, prepared)
        for index in range(1, args.outer+1):
            check_cancelled()
            recdir = output/"reconstructions"/("sample-%06d" % index)
            record = reconstruct(forward, recdir, index, args.histories, min(2, args.threads), "ARD", token=token,
                                 **({"parameter_mode": parameter_mode} if parameter_mode != "refit" else {}))
            if record["status"] == "cancelled":
                raise InterruptedError(record.get("error", "Cancelled"))
            row = dict(replicate=index, reconstruction_status=record["status"],
                       reconstruction_report=recdir.relative_to(output).as_posix()+"/report.json")
            report["records"].append(row)
            if record["status"] == "complete":
                try:
                    base = output/"audits"/("sample-%06d" % index)
                    result = audit(forward, recdir, base, index, args.inner, args.histories,
                                   args.threads, args.max_attempts, report["audit_seed_base"]+index, token=token,
                                   tail=tail, parameter_mode=parameter_mode, arms=arms)
                    row.update(audit_status="complete", audit=base.relative_to(output).as_posix()+"/audit.json",
                               inner_fit_failures=result["inner_fit_failures"], test_status=result["test_status"],
                               scores={name: result["arms"][name]["scores"] for name in arms})
                except (KeyboardInterrupt, InterruptedError):
                    raise
                except Exception as exc:
                    row.update(audit_status="failed", error=str(exc), traceback=traceback.format_exc())
            save(output/"experiment.json", report)
        from application.services.weave_calibration_service import binomial_cp95
        summary = {}
        for name in arms:
            summary[name] = {}
            for route in ROUTES:
                available = [r["scores"][name][route] for r in report["records"]
                             if r.get("audit_status") == "complete" and r["scores"][name][route]["status"] == "complete"]
                n, k = len(available), sum(r["trigger_5pct"] for r in available)
                summary[name][route] = dict(analyzable=n, triggered=k, requested=args.outer,
                    proportion=k/float(n) if n else None, cp95=binomial_cp95(k, n) if n else None)
        report["summary"] = summary
        report["files"] = receipt(output, {"experiment.json"})
        check_cancelled()
        report["status"] = "complete"
        save(output/"experiment.json", report)
    except BaseException as exc:
        token.cancel()
        report.pop("files", None)
        report.update(status="cancelled" if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else "failed", error=str(exc))
        save(output/"experiment.json", report)
        raise
    finally:
        stop.set()
        monitor.join()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--outer", type=int, default=8)
    parser.add_argument("--inner", type=int, default=19)
    parser.add_argument("--histories", type=int, default=8)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-attempts", type=int, default=1000)
    parser.add_argument("--audit-seed-base", type=int, default=10000)
    parser.add_argument("--tail", choices=("upper", "lower"), default="upper")
    parser.add_argument("--parameter-mode", choices=("known", "refit"), default="refit")
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS)
    parser.add_argument("--simple-baseline", action="store_true")
    args = parser.parse_args()
    if not (1 <= args.outer <= 100000 and 1 <= args.inner <= args.max_attempts <= 1000000 and
            2 <= args.histories <= 10000 and 1 <= args.threads <= 64 and
            0 <= args.audit_seed_base <= 2147483646-args.outer):
        parser.error("Invalid replicate, history, worker or attempt limits")
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    token = CancellationToken()
    try:
        with cancellation_scope(token):
            report = campaign(Path(args.design), Path(args.output).resolve(), args, token)
    except (KeyboardInterrupt, InterruptedError):
        return 130
    finally:
        token.close()
    return experiment_exit_code(report)


if __name__ == "__main__":
    sys.exit(main())
