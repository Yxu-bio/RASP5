"""Developer-only outer calibration experiments; never a GUI significance API."""
from copy import deepcopy
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

from application.services.weave_analysis_service import WeaveAnalysisService
from application.services.weave_null_service import WeaveNullService
from domain.models.state_matrix import StateMatrix
from domain.models.weave_null_config import WeaveNullConfig, null_seed
from infrastructure.phytools.trait_history_reader import TraitHistoryReader, sha256
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.task_cancellation import AnalysisCancelled, cancellable_run, check_cancelled
from infrastructure.weave.history_sources import RHistories, RustHistories


FORMAT = "rasp5_weave_calibration_v1"
DESIGN = "rasp5_weave_calibration_design_v1"
PAIRED_DESIGN = "rasp5_weave_q_comparison_design_v1"
PAIRED_FORMAT = "rasp5_weave_q_comparison_v1"
NOTE = ("Developer calibration experiment, not a calibrated significance test. "
        "Geographic histories and tree are fixed; outer traits are independent known-Q simulations "
        "conditional on both tip states. Candidate tail scores are diagnostics only. "
        "This does not assess geography reconstruction, hidden rates, power or other trees.")


def calibration_seed(seed, scenario, trial, phase):
    value = "weave-calibration-v1:%d:%s:%d:%s" % (seed, scenario, trial, phase)
    return int(hashlib.sha256(value.encode("utf-8")).hexdigest()[:16], 16) % 2147483647


def validate_design(design):
    fields = {"format", "seed", "outer_replicates", "outer_max_attempts", "inner_replicates",
              "inner_max_attempts", "pairs", "threads", "tail", "alpha", "simulation_root",
              "reconstruction_root", "scenarios"}
    if set(design) != fields or design["format"] not in (DESIGN, PAIRED_DESIGN):
        raise ValueError("Unknown or incomplete calibration design.")
    if design["format"] == PAIRED_DESIGN and (design["simulation_root"] != "equal" or design["reconstruction_root"] != "equal"):
        raise ValueError("Paired Q comparison currently fixes both root settings to equal.")
    for prefix in ("outer", "inner"):
        WeaveNullConfig(design[prefix + "_replicates"], design["seed"], design["threads"],
            design["simulation_root"], design[prefix + "_max_attempts"]).validate()
    if type(design["pairs"]) is not int or not 1 <= design["pairs"] <= 100000:
        raise ValueError("Invalid number of history pairs.")
    if design["tail"] not in ("upper", "lower", "absolute"):
        raise ValueError("Predeclare upper, lower or absolute-S tail.")
    if (type(design["alpha"]) not in (float, int) or not math.isfinite(design["alpha"]) or
            not 0 < design["alpha"] < 1 or 1. / (design["inner_replicates"] + 1) > design["alpha"]):
        raise ValueError("Alpha must be in (0,1) and reachable at the chosen inner Monte Carlo resolution.")
    if design["reconstruction_root"] not in ("equal", "estimated", "fitzjohn"):
        raise ValueError("Unknown reconstruction root prior.")
    scenarios = design["scenarios"]
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("At least one predeclared scenario is required.")
    names = set()
    reserved = {"con", "prn", "aux", "nul"} | {prefix + str(i) for prefix in ("com", "lpt") for i in range(1, 10)}
    for row in scenarios:
        if (set(row) != {"name", "q01", "q10", "fit_model"} or
                not isinstance(row["name"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", row["name"]) or
                row["name"].lower() in names | reserved or row["fit_model"] not in ("ER", "SYM", "ARD")):
            raise ValueError("Invalid or duplicate scenario name/model.")
        names.add(row["name"].lower())
        for key in ("q01", "q10"):
            if type(row[key]) not in (float, int) or not math.isfinite(row[key]) or row[key] < 0:
                raise ValueError("Known rates must be finite and nonnegative.")
        if row["q01"] + row["q10"] <= 0:
            raise ValueError("A zero-rate process cannot produce polymorphic tips.")


def candidate_tail_score(observed, simulated, tail):
    """Prespecified +1 empirical tail rank; not an exact composite-null p value."""
    if tail not in ("upper", "lower", "absolute") or not simulated:
        raise ValueError("A known tail and complete nonempty null sample are required.")
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in [observed] + list(simulated)):
        raise ValueError("Nonfinite or missing statistic in candidate tail score.")
    if tail == "upper":
        count = sum(v >= observed for v in simulated)
    elif tail == "lower":
        count = sum(v <= observed for v in simulated)
    else:
        count = sum(abs(v) >= abs(observed) for v in simulated)
    return dict(extreme_count=count, null_count=len(simulated), score=(count + 1.) / (len(simulated) + 1),
                tail=tail, ties="inclusive", formula="(1 + extreme_count) / (B + 1)")


def binomial_cp95(successes, trials):
    """Invert binomial tails for the equal-tail Clopper-Pearson interval."""
    if type(trials) is not int or type(successes) is not int or not 0 <= successes <= trials or trials < 1:
        raise ValueError("Invalid binomial counts.")
    def lower(k):
        if k == 0:
            return 0.
        lo, hi = 0., 1.
        coefficients = [math.lgamma(trials + 1) - math.lgamma(j + 1) - math.lgamma(trials - j + 1)
                        for j in range(k, trials + 1)]
        for unused in range(64):
            p = (lo + hi) / 2.
            logs = [c + j * math.log(p) + (trials - j) * math.log1p(-p)
                    for j, c in zip(range(k, trials + 1), coefficients)]
            peak = max(logs)
            tail = math.exp(peak) * math.fsum(math.exp(v - peak) for v in logs)
            if tail < .025:
                lo = p
            else:
                hi = p
        return (lo + hi) / 2.
    return [lower(successes), 1. - lower(trials - successes)]


def summarize_trials(rows, planned):
    n = len(rows)
    evaluated = [r for r in rows if r["status"] == "evaluable"]
    m = len(evaluated)
    rejected = sum(r["candidate_reject"] for r in evaluated)
    interval = None if not m else binomial_cp95(rejected, m)
    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return dict(planned_outer=planned, accepted_outer=n, not_generated=planned - n,
        evaluable=m, unavailable=n - m, statuses=counts, candidate_rejections=rejected,
        rejection_fraction_evaluable=None if not m else rejected / float(m),
        cp95_among_evaluable=interval,
        interval_note="Clopper-Pearson Monte Carlo interval among evaluable trials, not a biological interval; missing fits may select this subset.",
        rejection_fraction_bounds_all_accepted=None if not n else [rejected / float(n), (rejected + n - m) / float(n)],
        bounds_note="Descriptive missing-outcome bounds, NOT a confidence interval.")


def summarize_paired(rows, planned):
    oracle = [r["oracle"] for r in rows]
    complete = [r for r in rows if r["status"] == "evaluable" and r["oracle"]["status"] == "evaluable"]
    cells = {key: 0 for key in ("neither", "plugin_only", "oracle_only", "both")}
    for row in complete:
        p, o = row["candidate_reject"], row["oracle"]["candidate_reject"]
        cells["both" if p and o else "plugin_only" if p else "oracle_only" if o else "neither"] += 1
    discordant = cells["plugin_only"] + cells["oracle_only"]
    return dict(plugin=summarize_trials(rows, planned), oracle=summarize_trials(oracle, planned),
        complete_pairs=len(complete), unavailable_pairs=len(rows) - len(complete), cells=cells,
        plugin_minus_oracle=None if not complete else (cells["plugin_only"] - cells["oracle_only"]) / float(len(complete)),
        discordant_pairs=discordant,
        plugin_only_fraction_among_discordant=None if not discordant else cells["plugin_only"] / float(discordant),
        discordant_direction_cp95=None if not discordant else binomial_cp95(cells["plugin_only"], discordant),
        note="Paired difference uses complete pairs only; CP95 describes direction conditional on discordance, NOT a CI for the rejection-rate difference. Missing arms are unavailable, never non-rejections.")


class WeaveCalibrationService:
    def __init__(self, projects, runner):
        self.projects, self.runner = projects, runner
        self.null = WeaveNullService(projects, runner)

    @staticmethod
    def manifest(paths):
        return [dict(path=str(p), size=p.stat().st_size, sha256=sha256(p))
                for p in sorted(set(Path(p).resolve() for p in paths))]

    def generate(self, source, scenario, design, output):
        directory = output / "simulation"
        directory.mkdir(parents=True)
        shutil.copy2(str(source.local("tree.nwk")), str(output / "tree.nwk"))
        labels = [source.states[i]["label"] for i in sorted(source.states)]
        Q = [[-scenario["q01"], scenario["q01"]], [scenario["q10"], -scenario["q10"]]]
        seed = calibration_seed(design["seed"], scenario["name"], 0, "outer-generation")
        config = WeaveNullConfig(design["outer_replicates"], seed, 1, design["simulation_root"], design["outer_max_attempts"])
        request = dict(format="rasp5-weave-null-simulation-v2", generating_model_origin="known_fixed_Q",
            tree=str(output / "tree.nwk"), Q=Q, states=labels, root=config.simulation_root,
            acceptance_condition="both_tip_states", replicates=config.replicates, max_attempts=config.max_attempts,
            attempts=[dict(attempt=i, seed=null_seed(seed, i, "simulate")) for i in range(1, config.max_attempts + 1)])
        WeaveAnalysisService.write_json(directory / "request.json", request)
        script = Path(__file__).resolve().parents[2] / "infrastructure/weave/simulate_trait_calibration.R"
        shutil.copy2(str(script), str(directory / script.name))
        with (directory / "native.log").open("wb") as stream:
            process = cancellable_run([str(self.runner.resolve_rscript_path()), "--vanilla",
                str(directory / script.name), str(directory / "request.json")], cwd=str(directory),
                env=build_r_subprocess_environment(self.runner.resolve_site_library_path()),
                stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                creationflags=no_console_creationflags())
        check_cancelled()
        if process.returncode:
            raise RuntimeError("Outer native generation failed; see " + str(directory / "native.log"))
        data = json.loads((directory / "simulations.json").read_text(encoding="utf-8"))
        accepted, counts = self.null.validate_simulations(output, data, config, Q, labels, source.observations)
        return data, accepted, counts

    def trial(self, source, geography, weave, design, scenario, attempt, output, progress):
        from ete3 import Tree
        index = attempt["replicate"]
        directory = output / ("trial-%06d" % index)
        directory.mkdir()
        record = dict(trial=index, attempt=attempt["attempt"], simulation_seed=attempt["seed"],
            status="source_fit_failed", reason="", candidate=None, candidate_reject=None,
            setup_seed=calibration_seed(design["seed"], scenario["name"], index, "source-fit"),
            inner_seed=calibration_seed(design["seed"], scenario["name"], index, "inner-null"),
            pair_seed=calibration_seed(design["seed"], scenario["name"], index, "pair"))
        try:
            values = self.null.table(output / "simulation" / attempt["tips"])
            config = deepcopy(source.config)
            config.model, config.root_prior = scenario["fit_model"], design["reconstruction_root"]
            config.histories, config.threads, config.seed = 1, 1, record["setup_seed"]
            config.trait_columns, config.trait_column = ["State"], "State"
            matrix = StateMatrix([], list(values), ["State"], [dict(Name=k, State=v) for k, v in values.items()], "")
            fitted = self.null.histories.analyze(tree=Tree(str(output / "tree.nwk"), format=1),
                matrix=matrix, config=config, directory=directory / "source-fit")
            record["fitted_Q"] = fitted.Q
            if design["format"] == PAIRED_DESIGN:
                record["fit_diagnostics"] = dict(optimizer_converged=fitted.metadata["optimizer_converged"],
                    rate_bound_status="not_reported", rate_fit_log_likelihood=fitted.fit["rate_fit_log_likelihood"])
            record["status"] = "inner_failed"
            inner_weave = deepcopy(weave)
            inner_weave.trait_history_id = "calibration:%s:%d" % (scenario["name"], index)
            inner_weave.pairs, inner_weave.seed = design["pairs"], record["pair_seed"]
            inner = WeaveNullConfig(design["inner_replicates"], record["inner_seed"], design["threads"],
                                   design["simulation_root"], design["inner_max_attempts"])
            inner_dir = directory / "inner"
            inner_dir.mkdir()
            paths = [fitted.path] + [fitted.local(name) for name in fitted.files] + geography.paths
            manifests = self.manifest(paths)
            audit_path = self.null._analyze_prepared(fitted, geography, inner_weave, inner, inner_dir,
                progress, manifests, lambda: self.manifest(paths))
            audit = self.null.read(audit_path)
            record.update(audit=str(audit_path.relative_to(output)), audit_status=audit["status"],
                inner_conditioning=audit["conditioning"], observed_S=audit["observed"]["S"],
                observed_pair_statuses=audit["observed"]["summary"]["U_status_counts"])
            if audit["status"] != "completed":
                record.update(status="inner_incomplete", reason="Inner audit incomplete; no tail score or replacement.")
            else:
                score = candidate_tail_score(audit["observed"]["S"], [r["S"] for r in audit["replicates"]], design["tail"])
                record.update(status="evaluable", candidate=score, candidate_reject=score["score"] <= design["alpha"])
        except AnalysisCancelled:
            raise
        except Exception as exc:
            record["reason"] = "%s: %s" % (type(exc).__name__, exc)
        if design["format"] == PAIRED_DESIGN:
            record["oracle"] = self.oracle_arm(record, geography, weave, design, scenario, directory, progress)
        check_cancelled()
        WeaveAnalysisService.write_json(directory / "trial.json", record)
        return record

    def oracle_arm(self, record, geography, weave, design, scenario, directory, progress):
        result = dict(status="shared_observed_unavailable", reason="Plugin audit did not retain a validated shared observation.",
                      candidate=None, candidate_reject=None)
        if record["status"] not in ("evaluable", "inner_incomplete"):
            return result
        result.update(status="inner_failed", reason="")
        try:
            fitted = TraitHistoryReader(directory / "source-fit/trait-histories.json", deep=True)
            inner_weave = deepcopy(weave)
            inner_weave.trait_history_id = "calibration:%s:%d" % (scenario["name"], record["trial"])
            inner_weave.pairs, inner_weave.seed = design["pairs"], record["pair_seed"]
            null = WeaveNullConfig(design["inner_replicates"], record["inner_seed"], design["threads"],
                                  design["simulation_root"], design["inner_max_attempts"])
            oracle_dir = directory / "oracle"
            oracle_dir.mkdir()
            paths = [fitted.path] + [fitted.local(name) for name in fitted.files] + geography.paths
            shared = directory / "inner/null-audit.json"
            paths += [shared] + list((directory / "inner/observed").rglob("*"))
            paths = [p for p in paths if p.is_file()]
            Q = [[-scenario["q01"], scenario["q01"]], [scenario["q10"], -scenario["q10"]]]
            def oracle_progress(done, total, message):
                progress(done, total, "known-Q | " + message)
            path = self.null._analyze_prepared(fitted, geography, inner_weave, null, oracle_dir, oracle_progress,
                self.manifest(paths), lambda: self.manifest(paths), generating_Q=Q, shared_observed=shared)
            audit = self.null.read(path)
            result.update(audit="trial-%06d/oracle/null-audit.json" % record["trial"],
                audit_status=audit["status"], inner_conditioning=audit["conditioning"], observed_S=audit["observed"]["S"],
                status="inner_incomplete", reason="Known-Q audit incomplete; no score or replacement.")
            if audit["status"] == "completed":
                score = candidate_tail_score(audit["observed"]["S"], [r["S"] for r in audit["replicates"]], design["tail"])
                result.update(status="evaluable", reason="", candidate=score, candidate_reject=score["score"] <= design["alpha"])
        except AnalysisCancelled:
            raise
        except Exception as exc:
            result["reason"] = "%s: %s" % (type(exc).__name__, exc)
        return result

    def analyze(self, project, weave, design, directory, progress=None):
        validate_design(design)
        weave.validate()
        output = Path(directory).resolve()
        output.mkdir(parents=True, exist_ok=True)
        if any(output.iterdir()):
            raise ValueError("Use a new empty calibration directory.")
        progress = progress or (lambda message: None)
        WeaveAnalysisService.write_json(output / "design.json", design)
        unused, path, unused_run = self.null.links._required(project, weave.trait_history_id, ("trait_history_set",))
        source = TraitHistoryReader(path, deep=True)
        labels = [source.states[i]["label"] for i in sorted(source.states)]
        if len(labels) != 2 or weave.state_one not in labels:
            raise ValueError("Calibration requires a binary source dictionary and valid focal label.")
        context = self.null.links.bsm(project, weave.bsm_history_id)
        self.null.links.compatible(self.null.graph(source), context.graph)
        geo_dir = output / "geography"
        geo_dir.mkdir()
        geography = (RustHistories(project, self.projects, context, geo_dir) if context.backend == "biogeo-rs"
            else RHistories(project, self.projects, context, geo_dir,
                self.runner.resolve_rscript_path(), self.runner.resolve_site_library_path()))
        if geography.opportunity is None:
            raise ValueError("Calibration needs validated geographic opportunity: " + geography.reason)
        sources = [source.path] + [source.local(n) for n in source.files] + geography.paths
        source_manifest = self.manifest(sources)
        paired = design["format"] == PAIRED_DESIGN
        report = dict(format=PAIRED_FORMAT if paired else FORMAT, status="running", calibration_status="not_calibrated", note=NOTE,
            design=deepcopy(design), states=labels, state_one=weave.state_one,
            taxa=sorted(source.observations), source_tree_sha256=sha256(source.local("tree.nwk")),
            tree_fingerprint=context.graph.fingerprint, geographic_provenance=geography.provenance,
            sources=source_manifest, scenarios=[],
            source_project=str(project.root_path), source_ids=dict(trait=weave.trait_history_id, geography=weave.bsm_history_id),
            rscript_sha256=sha256(self.runner.resolve_rscript_path()),
            implementation=self.manifest([Path(__file__), Path(__file__).with_name("weave_null_service.py"),
                                          Path(__file__).with_name("weave_statistics.py"),
                                          Path(__file__).resolve().parents[2] / "infrastructure/weave/simulate_trait_null.R"]))
        for scenario in design["scenarios"]:
            check_cancelled()
            name = scenario["name"]
            progress(name + ": native outer simulation with fixed known Q")
            scenario_dir = output / name
            data, accepted, counts = self.generate(source, scenario, design, scenario_dir)
            entry = dict(name=name, generating_Q=data["Q"], generation=data, conditioning=counts, trials=[])
            report["scenarios"].append(entry)
            for attempt in accepted:
                trial_id = attempt["replicate"]
                def update(done, total, message):
                    progress("%s outer %d/%d | %d/%d %s" % (name, trial_id, design["outer_replicates"], done, total, message))
                entry["trials"].append(self.trial(source, geography, weave, design, scenario, attempt, scenario_dir, update))
                entry["summary"] = summarize_trials(entry["trials"], design["outer_replicates"])
                if paired:
                    entry["paired_summary"] = summarize_paired(entry["trials"], design["outer_replicates"])
                WeaveAnalysisService.write_json(output / "calibration.partial.json", report)
            entry["summary"] = summarize_trials(entry["trials"], design["outer_replicates"])
            if paired:
                entry["paired_summary"] = summarize_paired(entry["trials"], design["outer_replicates"])
        if source_manifest != self.manifest(sources):
            raise ValueError("Source files changed during calibration.")
        report["status"] = "finished" if all(s["summary"]["evaluable"] == design["outer_replicates"] for s in report["scenarios"]) else "finished_with_unavailable"
        if paired and any(s["paired_summary"]["complete_pairs"] != design["outer_replicates"] for s in report["scenarios"]):
            report["status"] = "finished_with_unavailable"
        self.export_summary(report, output / "summary.csv")
        if paired:
            WeaveAnalysisService.write_json(output / "paired-summary.json", {s["name"]: s["paired_summary"] for s in report["scenarios"]})
            self.export_pairs(report, output / "paired-trials.csv")
        report["files"] = [dict(path=str(p.relative_to(output)).replace("\\", "/"), sha256=sha256(p))
            for p in sorted(output.rglob("*")) if p.is_file() and p.name != "calibration.partial.json"]
        pending = output / "calibration.pending.json"
        WeaveAnalysisService.write_json(pending, report)
        self.read(pending)
        check_cancelled()
        pending.replace(str(output / "calibration.json"))
        return output / "calibration.json"

    @staticmethod
    def export_pairs(report, path):
        fields = ["scenario", "trial", "q01_true", "q10_true", "q01_fitted", "q10_fitted", "observed_S",
                  "plugin_status", "oracle_status", "plugin_score", "oracle_score", "plugin_reject", "oracle_reject"]
        with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            for scenario in report["scenarios"]:
                Q = scenario["generating_Q"]
                for row in scenario["trials"]:
                    fitted = row.get("fitted_Q", [[None, None], [None, None]])
                    oracle = row["oracle"]
                    writer.writerow([scenario["name"], row["trial"], Q[0][1], Q[1][0], fitted[0][1], fitted[1][0],
                        row.get("observed_S"), row["status"], oracle["status"],
                        (row["candidate"] or {}).get("score"), (oracle["candidate"] or {}).get("score"),
                        row["candidate_reject"], oracle["candidate_reject"]])

    @staticmethod
    def export_summary(report, path):
        fields = ["scenario", "planned", "accepted", "evaluable", "unavailable", "candidate_rejections",
                  "fraction_evaluable", "cp95_low", "cp95_high", "missing_bound_low", "missing_bound_high"]
        with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            for entry in report["scenarios"]:
                s = entry["summary"]
                writer.writerow([entry["name"], s["planned_outer"], s["accepted_outer"], s["evaluable"], s["unavailable"],
                    s["candidate_rejections"], s["rejection_fraction_evaluable"]] + (s["cp95_among_evaluable"] or [None, None]) +
                    (s["rejection_fraction_bounds_all_accepted"] or [None, None]))

    @classmethod
    def read(cls, path):
        path = Path(path).resolve()
        def reject(value):
            raise ValueError("Nonfinite calibration value: " + value)
        report = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject)
        if report.get("format") not in (FORMAT, PAIRED_FORMAT) or report.get("status") not in ("finished", "finished_with_unavailable") or report.get("calibration_status") != "not_calibrated":
            raise ValueError("Unknown, partial or mislabelled calibration result.")
        design = report["design"]
        validate_design(design)
        paired = design["format"] == PAIRED_DESIGN
        if paired != (report["format"] == PAIRED_FORMAT):
            raise ValueError("Paired design/result version mismatch.")
        if json.loads((path.parent / "design.json").read_text(encoding="utf-8")) != design:
            raise ValueError("Calibration design changed.")
        if (len(report["states"]) != 2 or len(set(report["states"])) != 2 or
                report["state_one"] not in report["states"] or len(set(report["taxa"])) != len(report["taxa"])):
            raise ValueError("Invalid calibration labels or taxa.")
        names = {r["path"] for r in report["files"]}
        expected = {"design.json", "summary.csv"}
        if paired:
            expected.add("paired-summary.json")
            expected.add("paired-trials.csv")
        if len(names) != len(report["files"]):
            raise ValueError("Duplicate calibration manifest entries.")
        for file in report["files"]:
            check_cancelled()
            local = (path.parent / file["path"]).resolve()
            if path.parent not in local.parents or sha256(local) != file["sha256"]:
                raise ValueError("Changed/unsafe calibration companion: " + file["path"])
        if [s["name"] for s in report["scenarios"]] != [s["name"] for s in design["scenarios"]]:
            raise ValueError("Calibration scenarios disagree with design.")
        for scenario, specification in zip(report["scenarios"], design["scenarios"]):
            name = scenario["name"]
            directory = path.parent / name
            expected.update(name + "/" + p for p in ("tree.nwk", "simulation/request.json", "simulation/simulations.json",
                                                      "simulation/simulate_trait_calibration.R", "simulation/native.log"))
            if sha256(directory / "tree.nwk") != report["source_tree_sha256"]:
                raise ValueError("Outer simulation tree changed.")
            Q = [[-specification["q01"], specification["q01"]], [specification["q10"], -specification["q10"]]]
            cfg = WeaveNullConfig(design["outer_replicates"], calibration_seed(design["seed"], name, 0, "outer-generation"),
                                 1, design["simulation_root"], design["outer_max_attempts"])
            generation = json.loads((directory / "simulation/simulations.json").read_text(encoding="utf-8"))
            request = json.loads((directory / "simulation/request.json").read_text(encoding="utf-8"))
            if (generation != scenario["generation"] or scenario["generating_Q"] != Q or
                    request.get("generating_model_origin") != "known_fixed_Q" or request.get("Q") != Q or
                    request.get("states") != report["states"]):
                raise ValueError("Calibration generating model changed.")
            observations = {taxon: report["states"][0] for taxon in report["taxa"]}
            accepted, counts = WeaveNullService.validate_simulations(directory, generation, cfg, Q, report["states"], observations)
            expected.update(name + "/simulation/" + row[key] for row in generation["simulations"] for key in ("tips", "true_history"))
            if counts != scenario["conditioning"] or len(accepted) != len(scenario["trials"]):
                raise ValueError("Calibration acceptance counts disagree.")
            for attempt, row in zip(accepted, scenario["trials"]):
                index = attempt["replicate"]
                stem = name + "/trial-%06d" % index
                trial_dir = path.parent / stem
                expected.add(stem + "/trial.json")
                if (json.loads((trial_dir / "trial.json").read_text(encoding="utf-8")) != row or row["trial"] != index or
                        row["attempt"] != attempt["attempt"] or row["simulation_seed"] != attempt["seed"]):
                    raise ValueError("Calibration trial binding changed.")
                for field, phase in (("setup_seed", "source-fit"), ("inner_seed", "inner-null"), ("pair_seed", "pair")):
                    if row[field] != calibration_seed(design["seed"], name, index, phase):
                        raise ValueError("Calibration seed schedule changed.")
                if row["status"] not in ("evaluable", "source_fit_failed", "inner_failed", "inner_incomplete"):
                    raise ValueError("Unknown calibration trial status.")
                if row["status"] != "source_fit_failed":
                    fitted = TraitHistoryReader(trial_dir / "source-fit/trait-histories.json", deep=True)
                    expected.add(stem + "/source-fit/trait-histories.json")
                    expected.update(stem + "/source-fit/" + p for p in fitted.files)
                    if (fitted.Q != row["fitted_Q"] or fitted.config.seed != row["setup_seed"] or
                            fitted.config.model != specification["fit_model"] or fitted.config.root_prior != design["reconstruction_root"] or
                            fitted.observations != WeaveNullService.table(directory / "simulation" / attempt["tips"]) or
                            WeaveNullService.graph(fitted).fingerprint != report["tree_fingerprint"]):
                        raise ValueError("Outer fitted source disagrees with simulated dataset or design.")
                if row["status"] in ("evaluable", "inner_incomplete"):
                    audit = WeaveNullService.read(trial_dir / "inner/null-audit.json")
                    expected.add(stem + "/inner/null-audit.json")
                    expected.update(stem + "/inner/" + f["path"] for f in audit["files"])
                    req = audit["request"]
                    if (req["null"]["seed"] != row["inner_seed"] or req["weave"]["seed"] != row["pair_seed"] or
                            req["null"]["replicates"] != design["inner_replicates"] or req["weave"]["pairs"] != design["pairs"] or
                            req["null"]["max_attempts"] != design["inner_max_attempts"] or req["null"]["simulation_root"] != design["simulation_root"] or
                            req["weave"]["state_one"] != report["state_one"] or audit["generating_model"]["Q"] != fitted.Q or
                            audit["generating_model"]["model"] != specification["fit_model"] or
                            audit["generating_model"]["reconstruction_root"] != design["reconstruction_root"] or
                            row["audit_status"] != audit["status"] or row["observed_S"] != audit["observed"]["S"] or
                            row["observed_pair_statuses"] != audit["observed"]["summary"]["U_status_counts"] or
                            row["audit"].replace("\\", "/") != "trial-%06d/inner/null-audit.json" % index or
                            req["null"]["threads"] != design["threads"] or
                            row["inner_conditioning"] != audit["conditioning"]):
                        raise ValueError("Inner audit settings disagree with predeclared calibration design.")
                    if row["status"] == "evaluable":
                        if audit["status"] != "completed":
                            raise ValueError("Incomplete inner audit used to compute tail score.")
                        score = candidate_tail_score(audit["observed"]["S"], [r["S"] for r in audit["replicates"]], design["tail"])
                        if score != row["candidate"] or row["candidate_reject"] != (score["score"] <= design["alpha"]):
                            raise ValueError("Calibration tail score changed.")
                    elif audit["status"] == "completed":
                        raise ValueError("Completed inner audit cannot be discarded as incomplete.")
                if row["status"] != "evaluable" and (row["candidate"] is not None or row["candidate_reject"] is not None or not row["reason"]):
                    raise ValueError("Unavailable trial must not be treated as a non-rejection.")
                if paired:
                    if row["status"] != "source_fit_failed" and row.get("fit_diagnostics") != dict(
                            optimizer_converged=fitted.metadata["optimizer_converged"], rate_bound_status="not_reported",
                            rate_fit_log_likelihood=fitted.fit["rate_fit_log_likelihood"]):
                        raise ValueError("Paired source fit diagnostics changed.")
                    cls.validate_oracle(row, trial_dir, design, Q, expected, stem)
            if summarize_trials(scenario["trials"], design["outer_replicates"]) != scenario["summary"]:
                raise ValueError("Calibration summary or denominator changed.")
            if paired and summarize_paired(scenario["trials"], design["outer_replicates"]) != scenario["paired_summary"]:
                raise ValueError("Paired summary changed.")
        status = "finished" if all(s["summary"]["evaluable"] == design["outer_replicates"] for s in report["scenarios"]) else "finished_with_unavailable"
        if paired:
            if any(s["paired_summary"]["complete_pairs"] != design["outer_replicates"] for s in report["scenarios"]):
                status = "finished_with_unavailable"
            if json.loads((path.parent / "paired-summary.json").read_text(encoding="utf-8")) != {s["name"]: s["paired_summary"] for s in report["scenarios"]}:
                raise ValueError("Paired summary companion disagrees.")
        if not expected <= names or status != report["status"]:
            raise ValueError("Incomplete calibration manifest or incorrect final status.")
        return report

    @classmethod
    def validate_oracle(cls, row, trial_dir, design, Q, expected, stem):
        oracle = row["oracle"]
        if oracle["status"] not in ("evaluable", "inner_incomplete", "inner_failed", "shared_observed_unavailable"):
            raise ValueError("Unknown oracle arm status.")
        if (row["status"] not in ("evaluable", "inner_incomplete")) != (oracle["status"] == "shared_observed_unavailable"):
            raise ValueError("Incorrect shared observation availability.")
        if oracle["status"] in ("evaluable", "inner_incomplete"):
            plugin_path = trial_dir / "inner/null-audit.json"
            plugin = WeaveNullService.read(plugin_path)
            audit = WeaveNullService.read(trial_dir / "oracle/null-audit.json")
            expected.add(stem + "/oracle/null-audit.json")
            expected.update(stem + "/oracle/" + f["path"] for f in audit["files"])
            if (audit["format"] not in (WeaveNullService.ORACLE_FORMAT, WeaveNullService.PRE_SPEC_ORACLE_FORMAT) or
                    audit["request"]["shared_audit_sha256"] != sha256(plugin_path) or
                    audit["request"]["known_Q"] != Q or audit["generating_model"]["Q"] != Q or
                    audit["request"]["null"] != plugin["request"]["null"] or
                    audit["request"]["weave"] != plugin["request"]["weave"] or
                    audit["observed"] != plugin["observed"] or audit["geography"] != plugin["geography"] or
                    audit["tree_fingerprint"] != plugin["tree_fingerprint"] or
                    oracle["observed_S"] != row["observed_S"] or oracle["audit_status"] != audit["status"] or
                    oracle["inner_conditioning"] != audit["conditioning"] or
                    oracle["audit"] != "trial-%06d/oracle/null-audit.json" % row["trial"]):
                raise ValueError("Paired arms changed more than the generating Q or shared observation.")
            for f in plugin["files"]:
                if f["path"].startswith("observed/") or f["path"].startswith("inputs/"):
                    if sha256(trial_dir / "oracle" / f["path"]) != f["sha256"]:
                        raise ValueError("Paired observed reconstruction or fitted input differs.")
            if oracle["status"] == "evaluable":
                if audit["status"] != "completed":
                    raise ValueError("Incomplete oracle audit used for scoring.")
                score = candidate_tail_score(audit["observed"]["S"], [r["S"] for r in audit["replicates"]], design["tail"])
                if score != oracle["candidate"] or oracle["candidate_reject"] != (score["score"] <= design["alpha"]):
                    raise ValueError("Oracle tail score changed.")
            elif audit["status"] == "completed":
                raise ValueError("Completed oracle incorrectly excluded.")
        if oracle["status"] != "evaluable" and (oracle["candidate"] is not None or oracle["candidate_reject"] is not None or not oracle["reason"]):
            raise ValueError("Failed oracle treated as a non-rejection.")
