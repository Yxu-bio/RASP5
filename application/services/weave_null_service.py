"""Research-only parametric null pipeline, reusing native fits and Weave statistics."""
import csv
import json
import math
import os
import shutil
import subprocess
from concurrent.futures import FIRST_COMPLETED, wait
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

from application.services.analysis_link_service import AnalysisLinkService
from application.services.trait_history_service import TraitHistoryService
from application.services.weave_analysis_service import WeaveAnalysisService
from application.services.weave_statistics import summarize
from application.services.weave_specification import resolve_spec, attach_spec, SPEC_FILE
from domain.models.analysis_spec import AnalysisSpec, canonical
from domain.models.state_matrix import StateMatrix
from domain.models.weave_config import WeaveConfig
from domain.models.weave_null_config import WeaveNullConfig, null_seed
from infrastructure.phytools.trait_history_reader import TraitHistoryReader, sha256
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.task_cancellation import (AnalysisCancelled, CancellableThreadPoolExecutor,
    cancellable_run, check_cancelled)
from infrastructure.weave.history_sources import RHistories, RustHistories


class WeaveNullService:
    LEGACY_FORMAT = "rasp5_weave_conditional_null_audit_v1"
    PRE_SPEC_FORMAT = "rasp5_weave_conditional_null_audit_v2"
    PRE_SPEC_ORACLE_FORMAT = "rasp5_weave_known_q_null_audit_v1"
    FORMAT = "rasp5_weave_conditional_null_audit_v3"
    ORACLE_FORMAT = "rasp5_weave_known_q_null_audit_v2"
    NOTE = ("Research-only conditional null simulation. Geographic histories are held fixed. "
            "No calibrated p value or significance decision. Homogeneous fitted Mk Q does not "
            "model hidden rate heterogeneity. Condition: both tip states must be observed. Only monomorphic "
            "simulation attempts are rejected and redrawn; all attempts are saved. Accepted datasets with "
            "fit/sampling failures are retained without replacement. Ordinary Mk refitting is unchanged; "
            "this is not an ascertainment-corrected likelihood. "
            "Native trait optimizer convergence is not certified by a successful process exit.")

    def __init__(self, projects, runner):
        self.projects, self.runner = projects, runner
        self.links = AnalysisLinkService(projects)
        self.histories = TraitHistoryService(runner)

    @staticmethod
    def project_summary(report):
        """Bounded project metadata; full histories stay in the analysis folder."""
        keys = ("format", "status", "note", "calibration_status", "request", "completed_replicates",
                "requested_replicates", "actual_threads", "tree_fingerprint", "protocol", "engine")
        result = {key: report[key] for key in keys}
        for key in ("analysis_spec", "analysis_spec_sha256"):
            if key in report:
                result[key] = report[key]
        if "conditioning" in report:
            result["conditioning"] = report["conditioning"]
        result["observed_S"] = report["observed"]["S"]
        result["generating_model"] = {key: report["generating_model"][key]
            for key in ("Q", "states", "model", "reconstruction_root")}
        return result

    @staticmethod
    def graph(reader):
        return AnalysisLinkService.graph(
            [dict(id=k, label=v["label"], age=v["age"]) for k, v in reader.nodes.items()],
            [dict(id=k, parent=v["parent"], child=v["child"], length=v["length"]) for k, v in reader.edges.items()])

    @staticmethod
    def table(path):
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        values = {row["taxon"]: row["value"] for row in rows}
        if len(values) != len(rows):
            raise ValueError("Duplicate taxa in simulated tip data.")
        return values

    def simulate(self, source, config, output, generating_Q=None):
        inputs = output / "inputs"
        inputs.mkdir()
        for name in ("fit.rds", "fit.json", "tree.nwk", "traits.csv"):
            shutil.copy2(str(source.local(name)), str(inputs / name))
            if sha256(inputs / name) != source.files[name]["sha256"]:
                raise ValueError("Saved trait input changed before simulation: " + name)
        directory = output / "simulation"
        directory.mkdir()
        script = Path(__file__).resolve().parents[2] / "infrastructure/weave/simulate_trait_null.R"
        shutil.copy2(str(script), str(directory / script.name))
        config.validate()
        request = dict(format="rasp5-weave-null-simulation-v2", root=config.simulation_root,
            acceptance_condition="both_tip_states", replicates=config.replicates, max_attempts=config.max_attempts,
            fit_rds=str(inputs / "fit.rds"), fit_json=str(inputs / "fit.json"), traits=str(inputs / "traits.csv"), attempts=[
                dict(attempt=i, seed=null_seed(config.seed, i, "simulate")) for i in range(1, config.max_attempts + 1)])
        if generating_Q is not None:
            self.validate_known_Q(generating_Q)
            request["known_Q"] = generating_Q
        WeaveAnalysisService.write_json(directory / "request.json", request)
        process = cancellable_run([str(self.runner.resolve_rscript_path()), "--vanilla",
            str(directory / script.name), str(directory / "request.json")], cwd=str(directory),
            env=build_r_subprocess_environment(self.runner.resolve_site_library_path()),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=no_console_creationflags())
        (directory / "stdout.log").write_bytes(process.stdout or b"")
        (directory / "stderr.log").write_bytes(process.stderr or b"")
        check_cancelled()
        if process.returncode:
            raise RuntimeError("Trait-null simulation failed: " + (process.stderr or process.stdout).decode("utf-8", errors="replace")[-2500:])
        data = json.loads((directory / "simulations.json").read_text(encoding="utf-8"))
        self.validate_simulations(output, data, config, source.Q if generating_Q is None else generating_Q,
            [source.states[i]["label"] for i in sorted(source.states)], source.observations)
        return data

    @staticmethod
    def validate_known_Q(Q):
        if (not isinstance(Q, list) or len(Q) != 2 or
                any(not isinstance(row, list) or len(row) != 2 for row in Q) or
                any(type(v) not in (int, float) or not math.isfinite(v) for row in Q for v in row) or
                Q[0][1] < 0 or Q[1][0] < 0 or Q[0][1] + Q[1][0] <= 0 or
                any(abs(sum(row)) > 1e-12 for row in Q)):
            raise ValueError("Known generating Q must be a finite nonzero binary rate matrix.")

    @classmethod
    def validate_simulations(cls, output, data, config, Q, labels, observations):
        """Check rejection decisions against saved tips, not a claimed status."""
        if (data.get("format") != "rasp5-weave-null-simulations-v2" or data.get("Q") != Q or
                data.get("states") != labels or data.get("Q_direction") != "row_to_column" or
                data.get("acceptance_condition") != "both_tip_states"):
            raise ValueError("Unknown simulation format or changed generating model/condition.")
        if config.simulation_root == "stationary":
            rate_sum = Q[0][1] + Q[1][0]
            if rate_sum <= 0:
                raise ValueError("Zero Q has no unique stationary simulation root.")
            probabilities = [Q[1][0] / rate_sum, Q[0][1] / rate_sum]
        else:
            probabilities = [.5, .5]
        roots = data.get("root_probabilities", {})
        if set(roots) != set(labels) or any(not math.isclose(roots[label], value, rel_tol=1e-12, abs_tol=1e-12)
                for label, value in zip(labels, probabilities)):
            raise ValueError("Simulation root probabilities disagree with effective settings.")
        request = json.loads((output / "simulation/request.json").read_text(encoding="utf-8"))
        seeds = [dict(attempt=i, seed=null_seed(config.seed, i, "simulate"))
                 for i in range(1, config.max_attempts + 1)]
        if (request.get("format") != "rasp5-weave-null-simulation-v2" or
                request.get("acceptance_condition") != "both_tip_states" or
                request.get("root") != config.simulation_root or request.get("replicates") != config.replicates or
                request.get("max_attempts") != config.max_attempts or request.get("attempts") != seeds):
            raise ValueError("Simulation request disagrees with condition, limits or seed schedule.")
        rows, accepted = data["simulations"], []
        if not 1 <= len(rows) <= config.max_attempts:
            raise ValueError("Invalid number of simulation attempts.")
        rejected = {label: 0 for label in labels}
        for index, row in enumerate(rows, 1):
            check_cancelled()
            stem = "attempt-%06d" % index
            if (len(accepted) == config.replicates or row["attempt"] != index or
                    row["seed"] != seeds[index - 1]["seed"] or row["tips"] != stem + ".csv" or
                    row["true_history"] != stem + ".rds"):
                raise ValueError("Simulation attempt order, seeds or paths disagree.")
            values = cls.table(output / "simulation" / (stem + ".csv"))
            states = set(values.values())
            if (set(values) != set(observations) or not states or not states <= set(labels) or
                    len(row["observed_states"]) != len(states) or set(row["observed_states"]) != states):
                raise ValueError("Simulated tip observations disagree with recorded taxa or states.")
            if len(states) == 2:
                if row["status"] != "accepted" or row["replicate"] != len(accepted) + 1:
                    raise ValueError("A polymorphic dataset must be accepted in attempt order.")
                accepted.append(row)
            else:
                if row["status"] != "rejected_monomorphic" or row["replicate"] is not None:
                    raise ValueError("Only monomorphic datasets may be rejected.")
                rejected[next(iter(states))] += 1
        if len(accepted) < config.replicates and len(rows) != config.max_attempts:
            raise ValueError("Simulation stopped before its target or attempt limit.")
        summary = dict(condition="both_tip_states", target_accepted=config.replicates,
            max_attempts=config.max_attempts, attempted=len(rows), accepted=len(accepted),
            rejected_monomorphic=len(rows) - len(accepted), rejected_by_state=rejected,
            acceptance_rate=len(accepted) / float(len(rows)),
            limit_reached=len(accepted) < config.replicates)
        return accepted, summary

    def replicate(self, index, tips, source, tree, geography, weave, null, output, attempt=None, fixed_Q=None):
        from ete3 import Tree
        directory = output / ("observed" if index == 0 else "null-%06d" % index)
        directory.mkdir()
        record = dict(replicate=index, fit_seed=null_seed(null.seed, index, "fit"),
            pairing_seed=null_seed(weave.seed, index, "pair"),
            simulation_seed=None if index == 0 else null_seed(null.seed, attempt or index, "simulate"),
            simulation_attempt=None if index == 0 else (attempt or index),
            status="failed", S=None, history_pairs=[], summary=None)
        try:
            values = self.table(tips)
            if set(values) != set(source.observations) or not set(values.values()) <= set(source.observations.values()):
                raise ValueError("Simulated taxa or trait labels do not match source data.")
            if len(set(values.values())) == 1:
                raise ValueError("An accepted dataset violates the both-tip-states condition.")
            else:
                cfg = deepcopy(source.config)
                cfg.histories, cfg.threads, cfg.seed = weave.pairs, 1, record["fit_seed"]
                cfg.trait_columns, cfg.trait_column = ["State"], "State"
                matrix = StateMatrix([], list(values), ["State"], [dict(Name=k, State=v) for k, v in values.items()], "")
                options = {} if fixed_Q is None else {"fixed_Q": fixed_Q}
                reader = self.histories.analyze(tree=Tree(str(tree), format=1), matrix=matrix,
                    config=cfg, directory=directory / "histories", **options)
                graph = self.graph(reader)
                self.links.compatible(graph, geography.graph)
                rows = WeaveAnalysisService.compare_readers(reader, graph, geography,
                    weave.state_one, weave.pairs, record["pairing_seed"])
                summary = summarize(rows)
                record.update(status="completed", S=summary["S"], history_pairs=rows, summary=summary,
                    history_manifest=str(reader.path.relative_to(output)).replace("\\", "/"),
                    fit_Q=reader.Q, optimizer_converged=reader.metadata["optimizer_converged"])
                if fixed_Q is not None:
                    record.update(parameter_mode="known", fixed_Q=fixed_Q)
        except AnalysisCancelled:
            raise
        except Exception as exc:
            record.update(reason="%s: %s" % (type(exc).__name__, exc))
        check_cancelled()
        WeaveAnalysisService.write_json(directory / "replicate.json", record)
        if index == 0 and record["status"] != "completed":
            raise ValueError("Observed-data reconstruction failed: " + record.get("reason", record["status"]))
        return record

    def analyze(self, project, weave, null, directory, progress_callback=None):
        weave.validate()
        null.validate()
        output = Path(directory).resolve()
        output.mkdir(parents=True, exist_ok=True)
        if any(output.iterdir()):
            raise ValueError("Use an empty independent directory for a null audit.")
        progress = progress_callback or (lambda *args: None)
        request = dict(format=self.FORMAT, weave=asdict(weave), null=asdict(null))
        WeaveAnalysisService.write_json(output / "request.json", request)
        unused, path, unused_run = self.links._required(project, weave.trait_history_id, ("trait_history_set",))
        source = TraitHistoryReader(path, deep=True)
        labels = [r["label"] for r in source.states.values()]
        if len(labels) != 2 or weave.state_one not in labels:
            raise ValueError("Conditional null audit requires a binary trait and valid focal state.")
        context = self.links.bsm(project, weave.bsm_history_id)
        self.links.compatible(self.graph(source), context.graph)
        geo_dir = output / "geography"
        geo_dir.mkdir()
        progress(0, null.replicates + 2, "Validating fixed geographic histories and opportunity")
        if context.backend == "biogeo-rs":
            geography = RustHistories(project, self.projects, context, geo_dir)
        else:
            geography = RHistories(project, self.projects, context, geo_dir,
                self.runner.resolve_rscript_path(), self.runner.resolve_site_library_path())
        if geography.opportunity is None:
            raise ValueError("Conditional null audit requires validated opportunity: " + geography.reason)
        paths = [source.path] + [source.local(name) for name in source.files] + geography.paths
        manifests = self.links._manifest(project, paths)
        return self._analyze_prepared(source, geography, weave, null, output, progress,
            manifests, lambda: self.links._manifest(project, paths))

    def _analyze_prepared(self, source, geography, weave, null, output, progress, manifests, verify_sources,
                          generating_Q=None, shared_observed=None):
        """Shared inner workflow for GUI runs and developer calibration trials."""
        weave.validate()
        null.validate()
        self.links.compatible(self.graph(source), geography.graph)
        labels = [r["label"] for r in source.states.values()]
        if len(labels) != 2 or weave.state_one not in labels or geography.opportunity is None:
            raise ValueError("Conditional null requires binary histories and validated geographic opportunity.")
        oracle = generating_Q is not None
        if oracle != (shared_observed is not None):
            raise ValueError("Developer known-Q arm requires a shared observed audit.")
        fmt = self.ORACLE_FORMAT if oracle else self.FORMAT
        request = dict(format=fmt, weave=asdict(weave), null=asdict(null))
        if oracle:
            self.validate_known_Q(generating_Q)
            shared_observed = Path(shared_observed)
            shared = self.read(shared_observed)
            if (shared["format"] not in (self.FORMAT, self.PRE_SPEC_FORMAT) or shared["request"]["weave"] != asdict(weave) or
                    shared["request"]["null"] != asdict(null) or
                    shared["generating_model"]["Q"] != source.Q or
                    shared["geography"]["opportunity"] != json.loads(json.dumps(geography.opportunity)) or
                    shared["tree_fingerprint"] != geography.graph.fingerprint):
                raise ValueError("Shared observed audit does not match paired settings.")
            request.update(known_Q=generating_Q, shared_audit_sha256=sha256(shared_observed))
        opportunity = dict(available=True, reason=geography.reason, weights=geography.opportunity,
                           provenance=geography.provenance)
        states = {"1": weave.state_one, "0": next(label for label in labels if label != weave.state_one)}
        spec = resolve_spec("state_event", weave, source, self.graph(source), geography, manifests, states, opportunity)
        spec = spec.with_null(null, generating_Q if oracle else source.Q, request.get("shared_audit_sha256"))
        weave, null = spec.null_configs()
        if oracle:
            generating_Q = spec.to_dict()["inference"]["generating_Q"]
        WeaveAnalysisService.write_json(output / SPEC_FILE, spec.to_dict())
        WeaveAnalysisService.write_json(output / "request.json", request)
        simulations = self.simulate(source, null, output, generating_Q) if oracle else self.simulate(source, null, output)
        effective_Q = generating_Q if oracle else source.Q
        accepted, conditioning = self.validate_simulations(output, simulations, null, effective_Q, labels, source.observations)
        progress(1, null.replicates + 2, "Reusing paired observed histories" if oracle else "Refitting observed tips and reconstructing K histories")
        tree = output / "inputs/tree.nwk"
        if oracle:
            shutil.copytree(str(shared_observed.parent / "observed"), str(output / "observed"))
            observed = deepcopy(shared["observed"])
        else:
            observed = self.replicate(0, output / "inputs/traits.csv", source, tree, geography, weave, null, output)
        results = [None] * len(accepted)
        threads = min(null.threads, len(accepted), os.cpu_count() or 1)
        progress(2, null.replicates + 2, "Refitting independent null replicates")
        # Parallelism is across replicates; each native fit/history job uses one
        # worker. Stable per-replicate seeds do not depend on completion order.
        with CancellableThreadPoolExecutor(max_workers=max(1, threads)) as executor:
            queue = iter(range(1, len(accepted) + 1))
            pending = {}
            def submit():
                index = next(queue, None)
                if index is not None:
                    simulation = accepted[index - 1]
                    tips = output / "simulation" / simulation["tips"]
                    pending[executor.submit(self.replicate, index, tips, source, tree,
                        geography, weave, null, output, simulation["attempt"])] = index
            for unused in range(threads):
                submit()
            done_count = 0
            while pending:
                check_cancelled()
                done, unused = wait(list(pending), timeout=.15, return_when=FIRST_COMPLETED)
                for future in done:
                    index = pending.pop(future)
                    results[index - 1] = future.result()
                    done_count += 1
                    progress(done_count + 2, null.replicates + 2, "Null replicate %d/%d recorded" % (done_count, null.replicates))
                    submit()
        if manifests != verify_sources():
            raise ValueError("Source files changed during the null audit; no result was published.")
        available = sum(row["status"] == "completed" for row in results)
        report = dict(format=fmt, status="attempt_limit_reached" if conditioning["limit_reached"] else
            "completed" if available == null.replicates else "incomplete_replicates", conditioning=conditioning,
            note=self.NOTE, calibration_status="not_calibrated", request=request, observed=observed,
            replicates=results, completed_replicates=available, requested_replicates=null.replicates,
            actual_threads=threads, tree_fingerprint=geography.graph.fingerprint, sources=manifests,
            protocol="both_tip_states_rejection_refit_reconstruct_K_pair_K_v2",
            generating_model=dict(Q=effective_Q, states=labels, model=source.config.model,
                reconstruction_root=source.config.root_prior, simulation=simulations),
            geography=dict(opportunity=geography.opportunity, provenance=geography.provenance),
            engine=dict(rscript_sha256=sha256(self.runner.resolve_rscript_path()),
                source_phytools_version=source.metadata["phytools_version"]))
        if oracle:
            report["note"] = "Developer-only known-Q generation control; observed histories are copied unchanged from the paired fitted-Q audit. " + self.NOTE
        attach_spec(report, spec)
        report["files"] = [dict(path=str(path.relative_to(output)).replace("\\", "/"), sha256=sha256(path))
            for path in sorted(output.rglob("*")) if path.is_file()]
        check_cancelled()
        pending_path = output / "null-audit.pending.json"
        WeaveAnalysisService.write_json(pending_path, report)
        self.read(pending_path)
        check_cancelled()
        pending_path.replace(str(output / "null-audit.json"))
        return output / "null-audit.json"

    @classmethod
    def read(cls, path):
        path = Path(path).resolve()
        def reject_constant(value):
            raise ValueError("Non-finite null audit JSON: " + value)
        report = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)
        legacy = report.get("format") == cls.LEGACY_FORMAT
        oracle = report.get("format") in (cls.ORACLE_FORMAT, cls.PRE_SPEC_ORACLE_FORMAT)
        contracted = report.get("format") in (cls.FORMAT, cls.ORACLE_FORMAT)
        if report.get("format") not in (cls.LEGACY_FORMAT, cls.FORMAT, cls.ORACLE_FORMAT, cls.PRE_SPEC_FORMAT, cls.PRE_SPEC_ORACLE_FORMAT) or report.get("status") not in (
                "completed", "incomplete_replicates", "attempt_limit_reached"):
            raise ValueError("Unknown or unfinished null audit format.")
        request = report["request"]
        if request.get("format") != report["format"]:
            raise ValueError("Null audit request version disagrees.")
        weave, null = WeaveConfig(**request["weave"]), WeaveNullConfig(**request["null"])
        weave.validate()
        null.validate()
        accepted = []
        if not legacy:
            if report.get("protocol") != "both_tip_states_rejection_refit_reconstruct_K_pair_K_v2":
                raise ValueError("Unknown conditional null protocol.")
            data = json.loads((path.parent / "simulation/simulations.json").read_text(encoding="utf-8"),
                              parse_constant=reject_constant)
            generating = report["generating_model"]
            fit = json.loads((path.parent / "inputs/fit.json").read_text(encoding="utf-8"), parse_constant=reject_constant)
            if oracle:
                cls.validate_known_Q(request.get("known_Q"))
                sim_request = json.loads((path.parent / "simulation/request.json").read_text(encoding="utf-8"))
                if (request["known_Q"] != generating["Q"] or sim_request.get("known_Q") != request["known_Q"] or
                        not isinstance(request.get("shared_audit_sha256"), str) or len(request["shared_audit_sha256"]) != 64):
                    raise ValueError("Known-Q audit generation or shared observation binding changed.")
            elif "known_Q" in request or "known_Q" in json.loads((path.parent / "simulation/request.json").read_text(encoding="utf-8")):
                raise ValueError("Ordinary null audit must use the fitted Q.")
            if data != generating["simulation"] or (not oracle and fit["Q"] != generating["Q"]) or fit["states"] != generating["states"]:
                raise ValueError("Saved simulation and generating model records disagree.")
            observations = cls.table(path.parent / "inputs/traits.csv")
            if set(observations.values()) != set(generating["states"]):
                raise ValueError("Observed data must contain both trait states.")
            accepted, conditioning = cls.validate_simulations(path.parent, data, null,
                generating["Q"], generating["states"], observations)
            if report.get("conditioning") != conditioning:
                raise ValueError("Conditional simulation attempt counts disagree.")
        records = [report["observed"]] + report["replicates"]
        if len(records) != (null.replicates if legacy else len(accepted)) + 1 or report.get("calibration_status") != "not_calibrated":
            raise ValueError("Null audit is incomplete or incorrectly claims calibration.")
        expected = {"request.json", "inputs/fit.rds", "inputs/fit.json", "inputs/tree.nwk", "inputs/traits.csv",
                    "simulation/request.json", "simulation/simulations.json", "simulation/simulate_trait_null.R"}
        if contracted:
            expected.add(SPEC_FILE)
            spec = AnalysisSpec(report.get("analysis_spec"))
            sw, sn = spec.null_configs()
            value = spec.to_dict()
            binding = value["model_specification"]["binding"]
            if (spec.digest != report.get("analysis_spec_sha256") or
                    json.loads((path.parent / SPEC_FILE).read_text(encoding="utf-8")) != value or
                    asdict(sw) != request["weave"] or asdict(sn) != request["null"] or
                    value["inference"]["generating_Q"] != generating["Q"] or
                    value["inference"]["shared_observed_sha256"] != request.get("shared_audit_sha256") or
                    (value["inference"]["generating_mode"] == "known_Q") != oracle or
                    set(binding["states"].values()) != set(generating["states"]) or
                    binding["states"] != {"1": weave.state_one, "0": next(s for s in generating["states"] if s != weave.state_one)} or
                    binding["tree_fingerprint"] != report["tree_fingerprint"] or
                    binding["sources"] != report["sources"] or
                    canonical(binding["opportunity"]["weights"]) != canonical(report["geography"]["opportunity"]) or
                    binding["geography_backend"] != report["geography"]["provenance"] or
                    binding["snapshot"]["trait"]["fit"] != fit):
                raise ValueError("Null AnalysisSpec and effective audit settings disagree.")
        elif "analysis_spec" in report or "analysis_spec_sha256" in report:
            raise ValueError("Legacy null audit cannot claim an unversioned AnalysisSpec.")
        if not legacy:
            expected.update("simulation/" + row[key] for row in data["simulations"] for key in ("tips", "true_history"))
        for index, row in enumerate(records):
            stem = "observed" if index == 0 else "null-%06d" % index
            expected.add(stem + "/replicate.json")
            if index and legacy:
                expected.update("simulation/simulation-%06d.%s" % (index, suffix) for suffix in ("csv", "rds"))
            attempt = index if legacy or not index else accepted[index - 1]["attempt"]
            seeds = (null_seed(null.seed, index, "fit"), null_seed(weave.seed, index, "pair"),
                     None if index == 0 else null_seed(null.seed, attempt, "simulate"))
            if not legacy and row.get("simulation_attempt") != (attempt if index else None):
                raise ValueError("Accepted replicate is bound to the wrong simulation attempt.")
            if row["replicate"] != index or tuple(row[key] for key in ("fit_seed", "pairing_seed", "simulation_seed")) != seeds:
                raise ValueError("Null audit replicate IDs or seeds disagree.")
            saved = json.loads((path.parent / stem / "replicate.json").read_text(encoding="utf-8"), parse_constant=reject_constant)
            if row != saved:
                raise ValueError("Null audit replicate records disagree.")
            if row["status"] == "completed":
                if len(row["history_pairs"]) != weave.pairs or summarize(row["history_pairs"]) != row["summary"] or row["S"] != row["summary"]["S"]:
                    raise ValueError("Null audit K-pair summaries disagree.")
                manifest = stem + "/histories/trait-histories.json"
                if row["history_manifest"] != manifest:
                    raise ValueError("Unexpected null history path.")
                expected.add(manifest)
                reader = TraitHistoryReader(path.parent / manifest, deep=True)
                expected.update(stem + "/histories/" + name for name in reader.files)
                if reader.sample_count != weave.pairs or reader.config.seed != row["fit_seed"] or reader.Q != row["fit_Q"]:
                    raise ValueError("Null reconstruction settings disagree.")
                if not legacy:
                    tips = path.parent / "simulation" / accepted[index - 1]["tips"] if index else path.parent / "inputs/traits.csv"
                    if (reader.observations != cls.table(tips) or reader.config.model != generating["model"] or
                            reader.config.root_prior != generating["reconstruction_root"]):
                        raise ValueError("Reconstruction changed the accepted dataset or trait model.")
            elif index == 0 or row["status"] not in (("monomorphic_tips", "failed") if legacy else ("failed",)) or row["S"] is not None or row["history_pairs"] or not row.get("reason"):
                raise ValueError("Invalid failed or observed null audit replicate.")
        count = sum(row["status"] == "completed" for row in report["replicates"])
        expected_status = "attempt_limit_reached" if not legacy and conditioning["limit_reached"] else (
            "completed" if count == null.replicates else "incomplete_replicates")
        if (report["completed_replicates"] != count or report["requested_replicates"] != null.replicates or
                report["status"] != expected_status):
            raise ValueError("Null audit completion counts disagree.")
        entries = report["files"]
        names = {row["path"] for row in entries}
        if len(names) != len(entries) or not expected <= names:
            raise ValueError("Incomplete null audit manifest.")
        for entry in entries:
            target = (path.parent / entry["path"]).resolve()
            if path.parent not in target.parents or sha256(target) != entry["sha256"]:
                raise ValueError("Changed or unsafe null audit companion: " + entry["path"])
        if json.loads((path.parent / "request.json").read_text(encoding="utf-8")) != request:
            raise ValueError("Null audit request disagrees with effective settings.")
        return report
