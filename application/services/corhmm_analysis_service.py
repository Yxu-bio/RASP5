"""corHMM subprocess adapter; likelihood computation stays in the native R package."""
import csv
import json
import math
import shutil
import subprocess
import threading
from concurrent.futures import as_completed
from dataclasses import asdict
from pathlib import Path

from application.services.phytools_dataset_builder import PhytoolsDatasetBuilder, MISSING_TRAIT_TOKENS
from application.services.phytools_analysis_service import PhytoolsAnalysisService
from domain.models.biogeobears_result import BioGeoBEARSNodeResult, BioGeoBEARSResult
from domain.models.corhmm_config import CORHMM_VERSION, CorHMMConfig, same_settings, start_seed
from infrastructure.phytools.trait_history_reader import sha256
from application.services.corhmm_dataset import encode
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.run_provenance import write_run_provenance
from infrastructure.task_cancellation import (CancellableThreadPoolExecutor, cancellable_popen,
                                            check_cancelled, terminate_process_tree)


class CorHMMAnalysisService:
    def __init__(self, runner):
        self.runner = runner

    @staticmethod
    def validate_inputs(tree, matrix, config):
        config.validate_for_fit()
        if tree is None or matrix is None:
            raise ValueError("corHMM requires a reference tree and a trait dataset.")
        names = tree.get_leaf_names()
        if len(names) < 3 or len(set(names)) != len(names) or any(not n or "|" in n for n in names):
            raise ValueError("corHMM requires at least three unique tip names without '|'.")
        for node in tree.traverse():
            if len(node.children) == 1:
                raise ValueError("corHMM direct-ancestor/unary nodes are not supported.")
            if node.up is not None and (not math.isfinite(float(node.dist)) or node.dist < 0):
                raise ValueError("corHMM requires finite, non-negative branch lengths.")
        encoded = encode(matrix, names, config)
        clades = {tuple(sorted(node.get_leaf_names())) for node in tree.traverse() if not node.is_leaf()}
        for row in config.fixed_nodes:
            if tuple(sorted(row["taxa"])) not in clades or row["state"] > len(encoded["labels"])*config.rate_categories:
                raise ValueError("Fixed node does not match an exact internal clade or state index.")
        return encoded

    def analyze(self, *, tree, matrix, config, directory, progress_callback=None):
        values = self.validate_inputs(tree, matrix, config)
        check_cancelled()
        site = self.runner.resolve_site_library_path()
        if site is None or not (site / "corHMM/DESCRIPTION").is_file():
            raise FileNotFoundError("corHMM is missing from the configured RASP R library. No fallback was attempted.")
        root = Path(directory).resolve()
        root.mkdir(parents=True, exist_ok=True)
        if (root / "request.json").exists():
            raise ValueError("corHMM requires a fresh run directory.")
        builder = PhytoolsDatasetBuilder()
        (root / "tree.nwk").write_text(builder._tree_to_newick(tree), encoding="utf-8")
        labels = values["labels"]
        with (root / "traits.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["taxon"] + ["character_%d" % (i+1) for i in range(len(config.columns))])
            writer.writerows(values["rows"])
        self._write(root / "states.json", labels)
        script = root / "corhmm_runner.R"
        shutil.copyfile(Path(__file__).resolve().parents[2] / "infrastructure/corhmm/corhmm_runner.R", script)
        request = dict(format="rasp5-corhmm-request", version=2, config=asdict(config), encoding=values,
                       tree=str(root / "tree.nwk"), traits=str(root / "traits.csv"))
        self._write(root / "request.json", request)
        write_run_provenance(root, analysis="corHMM",
            engine_paths={"rscript_executable": self.runner.resolve_rscript_path(), "corhmm_script": script,
                          "corhmm_description": site / "corHMM/DESCRIPTION",
                          "corhmm_code": site / "corHMM/R/corHMM.rdb"},
            extra={"config": asdict(config), "state_labels": labels})
        lock, processes, stopping = threading.Lock(), set(), threading.Event()

        def abort():
            with lock:
                stopping.set()
                active = list(processes)
            for process in active:
                terminate_process_tree(process)

        def run_start(index):
            check_cancelled()
            folder = root / ("start_%03d" % (index + 1))
            folder.mkdir()
            part = dict(request, seed=start_seed(config.seed, index), output=str(folder / "result.json"),
                        fit_rds=str(folder / "fit.rds"))
            self._write(folder / "request.json", part)
            env = build_r_subprocess_environment(self.runner.resolve_site_library_path())
            with lock:
                if stopping.is_set():
                    raise RuntimeError("corHMM start aborted after a sibling failure.")
                process = cancellable_popen([str(self.runner.resolve_rscript_path()), "--vanilla",
                    str(script), str(folder / "request.json")], cwd=str(folder), env=env,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=no_console_creationflags())
                processes.add(process)
            try:
                with process:
                    try:
                        stdout, stderr = process.communicate()
                    except BaseException:
                        terminate_process_tree(process)
                        raise
            finally:
                with lock:
                    processes.discard(process)
            (folder / "stdout.log").write_bytes(stdout or b"")
            (folder / "stderr.log").write_bytes(stderr or b"")
            check_cancelled()
            if process.returncode:
                raise RuntimeError("corHMM start %d failed:\n%s" %
                    (index + 1, (stderr or stdout).decode("utf-8", errors="replace")[-3000:]))
            payload = self.read_native(folder / "result.json", config, tree, labels)
            return index, payload

        fits = {}
        with CancellableThreadPoolExecutor(max_workers=min(config.threads, config.starts)) as pool:
            futures = [pool.submit(run_start, i) for i in range(config.starts)]
            try:
                for future in as_completed(futures):
                    index, payload = future.result()
                    fits[index] = payload
                    if progress_callback:
                        progress_callback(len(fits), config.starts, "corHMM: %d / %d starts" % (len(fits), config.starts))
            except BaseException:
                abort()
                for future in futures:
                    future.cancel()
                raise
        check_cancelled()
        best = max(sorted(fits), key=lambda i: fits[i]["log_likelihood"])
        payload = dict(fits[best], selected_start=best + 1,
                       fit_rds_sha256=sha256(root / ("start_%03d" % (best+1)) / "fit.rds"),
                       starts=[dict(start=i+1, seed=start_seed(config.seed, i),
                                    log_likelihood=fits[i]["log_likelihood"],
                                    optimization_status=fits[i]["optimization_status"]) for i in sorted(fits)])
        self._write(root / "corhmm_result.json", payload)
        return self.to_result(tree, config, root, payload, labels)

    @staticmethod
    def _write(path, payload):
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

    @staticmethod
    def read_native(path, config, tree, labels):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if (data.get("format"), data.get("version"), data.get("status"), data.get("backend"),
            data.get("backend_version")) != ("rasp5-corhmm-result", 2, "completed", "corHMM", CORHMM_VERSION):
            raise ValueError("Unknown or incomplete corHMM result format.")
        expected_config = asdict(config)
        actual_config = asdict(CorHMMConfig(**data.get("config", {})))
        if not same_settings(actual_config, expected_config):
            raise ValueError("corHMM effective settings do not match the request.")
        for key in ("log_likelihood", "AIC", "parameters"):
            if not isinstance(data.get(key), (int, float)) or not math.isfinite(data[key]):
                raise ValueError("Invalid corHMM statistic: " + key)
        if data["AICc"] is not None and not math.isfinite(data["AICc"]):
            raise ValueError("Invalid corHMM AICc.")
        dictionary = data["dictionary"]
        pairs = [(row["state"], row["category"]) for row in dictionary]
        expected = {(s, c) for s in range(1, len(labels)+1) for c in range(1, config.rate_categories+1)}
        if len(pairs) != len(expected) or set(pairs) != expected:
            raise ValueError("corHMM state dictionary is incomplete.")
        weights = data.get("root_prior_weights")
        if config.root_prior == "custom":
            total = sum(config.root_weights)
            ordered = [config.root_weights[(r["category"]-1)*len(labels)+r["state"]-1] / total for r in dictionary]
            if not isinstance(weights, list) or len(weights) != len(ordered) or any(
                    not math.isclose(a, b, rel_tol=1e-13) for a, b in zip(weights, ordered)):
                raise ValueError("Custom corHMM root weights changed.")
        elif config.root_prior == "equal":
            if not isinstance(weights, list) or len(weights) != len(dictionary) or any(
                    not math.isclose(w, 1.0 / len(dictionary), rel_tol=1e-13) for w in weights):
                raise ValueError("corHMM Equal root prior was not passed as uniform numeric weights.")
        elif weights is not None:
            raise ValueError("Unexpected corHMM root prior weights.")
        actual, expected_nodes = set(), {r["clade_key"] for r in PhytoolsDatasetBuilder().build_node_records(tree)} if config.node_method != "none" else set()
        for node in data["nodes"]:
            key = "|".join(sorted(node["taxa"]))
            probs = node["probabilities"]
            if key in actual or len(probs) != len(dictionary) or any(not math.isfinite(p) or p < 0 for p in probs):
                raise ValueError("Invalid corHMM node probabilities.")
            if abs(sum(probs) - 1) > 1e-6:
                raise ValueError("corHMM node probabilities do not sum to one.")
            actual.add(key)
        if actual != expected_nodes:
            raise ValueError("corHMM node mapping does not cover the reference tree, including its root.")
        q = data["Q"]
        if len(q) != len(dictionary) or any(len(row) != len(q) for row in q):
            raise ValueError("Invalid corHMM rate matrix dimensions.")
        for i, row in enumerate(q):
            if any(not math.isfinite(x) or (j != i and x < 0) for j, x in enumerate(row)) or abs(sum(row)) > 1e-6:
                raise ValueError("Invalid corHMM rate matrix.")
        if data["version"] == 2:
            index = data["parameter_indices"]
            if len(index)!=len(q) or any(len(row)!=len(q) for row in index):
                raise ValueError("Invalid effective corHMM parameter indices.")
            rates = {}
            for i,row in enumerate(index):
                for j,k in enumerate(row):
                    if type(k) is not int or k<0 or (i==j and k!=0):
                        raise ValueError("Invalid effective rate index.")
                    if i==j: continue
                    if not k and q[i][j]!=0:
                        raise ValueError("Forbidden corHMM transition has a nonzero rate.")
                    if k:
                        if k in rates and not math.isclose(rates[k],q[i][j],rel_tol=1e-10,abs_tol=1e-12):
                            raise ValueError("Linked corHMM rates disagree.")
                        rates[k]=q[i][j]
                        if config.fixed_rates and (k>len(config.fixed_rates) or not math.isclose(q[i][j],config.fixed_rates[k-1],rel_tol=1e-10,abs_tol=1e-12)):
                            raise ValueError("Fixed corHMM rate changed.")
            if config.dependence == "custom":
                order=[(r["category"]-1)*len(labels)+r["state"]-1 for r in dictionary]
                if index != [[config.rate_matrix[i][j] for j in order] for i in order]:
                    raise ValueError("Custom corHMM constraints changed.")
            if set(rates) != set(range(1, len(rates)+1)) or not rates:
                raise ValueError("Active corHMM rate indices must be consecutive and nonempty.")
            if config.dependence == "independent":
                order = data.get("native_active_rate_indices")
                if (not isinstance(order,list) or len(order)!=len(rates) or
                    any(type(k) is not int or k<1 for k in order) or order!=sorted(set(order))):
                    raise ValueError("Invalid mapping from native independent-model rates to active parameters.")
            if data["parameters"] != (0 if config.fixed_rates else len(rates)):
                raise ValueError("Incorrect fitted parameter count.")
            if not math.isclose(data["AIC"], -2*data["log_likelihood"]+2*data["parameters"], rel_tol=1e-12):
                raise ValueError("AIC disagrees with fitted parameter count.")
            k = data["parameters"]
            denom = len(tree.get_leaf_names()) - k - 1
            if ((denom <= 0 and data["AICc"] is not None) or (denom > 0 and
                    (data["AICc"] is None or not math.isclose(data["AICc"], data["AIC"] + 2*k*(k+1)/denom,
                                                              rel_tol=1e-12, abs_tol=1e-12)))):
                raise ValueError("AICc disagrees with tip and fitted parameter counts.")
        return data

    @staticmethod
    def to_result(tree, config, root, payload, labels):
        result = BioGeoBEARSResult(tree)
        result.config = config
        result.model_name = "corHMM %s %s (%d rate categories)" % (config.dependence, config.model, config.rate_categories)
        result.state_order = labels
        result.state_colors = {s: PhytoolsAnalysisService.PALETTE[i % 20] for i, s in enumerate(labels)}
        records = {r["clade_key"]: r for r in PhytoolsDatasetBuilder().build_node_records(tree)}
        for node in payload["nodes"]:
            key = "|".join(sorted(node["taxa"]))
            probabilities = {s: 0.0 for s in labels}
            joint = []
            for entry, probability in zip(payload["dictionary"], node["probabilities"]):
                label = labels[entry["state"]-1]
                probabilities[label] += probability * 100
                joint.append(dict(state=label, category=entry["category"], probability=probability*100))
            record = records[key]
            result.reference_node_ids[key] = record["display_node_id"]
            result.node_results[key] = BioGeoBEARSNodeResult(node_key=key, display_node_id=record["display_node_id"],
                states=labels, state_supports=probabilities, pie_labels=labels,
                pie_percents=[probabilities[s] for s in labels], pie_colors=[result.state_colors[s] for s in labels],
                raw_method_payload={"method": "corHMM", "trait_name": config.trait_column,
                    "ape_node": node["ape_node"], "hidden_state_probabilities": joint})
        result.metadata = dict(analysis_domain="trait", result_kind="trait_model_statistics" if config.node_method == "none" else "discrete_trait_nodes",
            trait_kind="categorical", node_estimates=config.node_method != "none", estimator="corHMM " + config.node_method,
            uncertainty_kind="joint_assignment" if config.node_method == "joint" else "likelihood_probability",
            trait_column=config.trait_column, trait_columns=config.columns, tree_set=False)
        result.model_statistics = {k: v for k, v in payload.items() if k not in ("nodes", "dictionary", "Q", "config")}
        result.model_statistics.update(result.metadata)
        result.model_statistics["Q"] = payload["Q"]
        result.model_statistics["state_dictionary"] = [
            dict(entry, label=labels[entry["state"]-1]) for entry in payload["dictionary"]]
        result.parse_warnings = list(payload["warnings"])
        if not config.fixed_rates:
            result.parse_warnings.append("Optimizer convergence is not reported by corHMM %s; completed does not mean converged." % payload["backend_version"])
        notes = {"marginal":"Marginal ancestral probabilities, summed over hidden categories.",
                 "scaled":"Scaled ancestral likelihoods, not marginal posterior probabilities.",
                 "joint":"Joint optimal state assignments; displayed 100% denotes assignment, not certainty.",
                 "none":"Model fit only; ancestral reconstruction was not requested."}
        result.result_note = "corHMM: " + notes[config.node_method] + " Hidden categories are model labels."
        if config.fixed_rates:
            result.result_note += " Rates fixed, no optimization; information criteria count zero fitted rate parameters."
        result.run_directory = str(root)
        result.results_json_path = str(root / "corhmm_result.json")
        result.generated_config_path = str(root / "request.json")
        result.log_paths = [str(p) for p in root.glob("start_*/*.log")]
        return result
