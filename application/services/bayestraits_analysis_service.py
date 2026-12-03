from datetime import datetime
from dataclasses import replace
from pathlib import Path
from secrets import randbelow

from application.services.bayestraits_dataset_builder import BayesTraitsDatasetBuilder
from infrastructure.bayestraits.bayestraits_output_parser import BayesTraitsOutputParser
from infrastructure.bayestraits.bayestraits_runner import BayesTraitsRunner
from infrastructure.bayestraits.chain_diagnostics import compare_chains, read_chain
from infrastructure.bayestraits.binary_rate_reference import TIP_LIMIT, VERIFIED_ENGINES, rate_reference


class BayesTraitsAnalysisService:
    def __init__(self, executable_path=None, work_root=None):
        self.dataset_builder = BayesTraitsDatasetBuilder()
        self.output_parser = BayesTraitsOutputParser()
        self.runner = BayesTraitsRunner(executable_path=executable_path)
        self.work_root = Path(work_root) if work_root else Path("runs") / "bayestraits"

    def set_executable_path(self, executable_path):
        self.runner.set_executable_path(executable_path)

    def analyze(self, *, reference_tree, matrix, config, tree_entries=None, run_name=None, progress_callback=None):
        if config is None:
            raise ValueError("BayesTraits config is required.")
        if run_name is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            run_name = "bayestraits_%s" % stamp

        if config.use_tree_collection and config.continuous_asr:
            from application.services.sbayestraits_continuous_service import SBayesTraitsContinuousService
            return SBayesTraitsContinuousService(self).analyze(
                reference_tree=reference_tree, matrix=matrix, config=config,
                tree_entries=tree_entries, run_name=run_name, progress_callback=progress_callback)

        config.validate()
        discrete_mcmc = (config.model == "MULTISTATE" and config.analysis_method == "MCMC"
                         and not config.use_tree_collection)
        count = config.independent_chains
        samples, records = [], []
        expected_engine = None
        seed = config.random_seed or (1 + randbelow(2147483647) if count > 1 else 0)
        for i in range(count):
            chain_seed = (seed - 1 + i) % 2147483647 + 1 if count > 1 else seed
            current = replace(config, random_seed=chain_seed) if count > 1 else config
            folder = Path(run_name) if not i else Path(run_name) / "chains" / ("chain_%02d" % (i + 1))
            if count > 1 and progress_callback:
                progress_callback(i, count, "Sampling independent chain %d of %d" % (i + 1, count))
            files, output = self._run_once(reference_tree, matrix, tree_entries, current, folder, progress_callback,
                                           expected_engine)
            parsed = self.output_parser.parse(reference_tree=reference_tree, run_files=files, run_output=output)
            if not i:
                result = parsed
                expected_engine = (current.rate_sampler, output.executable_path, files.executable_sha256)
                result.model_statistics["executable_sha256"] = files.executable_sha256
                if discrete_mcmc:
                    result.model_statistics["rate_sampler"] = current.rate_sampler
            if count > 1:
                log = Path(output.output_log_path)
                steps, traces = read_chain(log, chain_seed, files.selected_node_ids, files.state_symbols, current)
                samples.append((steps, traces))
                constant = parsed.model_statistics["bayestraits_constant_rates_and_likelihood"]
                records.append(dict(seed=chain_seed, log=log.relative_to(self.work_root / run_name).as_posix(),
                                    retained=len(steps), constant_rates_and_likelihood=constant))
        if discrete_mcmc:
            rows = compare_chains(samples) if count > 1 else []
            result.model_statistics["bayestraits_chain_diagnostics"] = dict(
                count=count, reported_chain=1, chains=records, traces=rows, state_labels=dict(files.state_display_labels))
            if count == 1:
                result.parse_warnings.append("Only one MCMC chain was run; between-chain agreement was not checked.")
            else:
                result.result_note += " Node probabilities and any marginal likelihood are from chain 1; chains are not pooled."
                constant_chains = [str(i) for i, record in enumerate(records, 1)
                                   if record["constant_rates_and_likelihood"]]
                if constant_chains:
                    result.parse_warnings.append(
                        "No visible change in transition rates or likelihood in chain(s): %s. "
                        "Do not use the agreement of these chains as evidence of convergence."
                        % ", ".join(constant_chains))
                flagged = sum(row["status"] == "Review" for row in rows)
                unavailable = sum(row["status"] not in ("No flag", "Review") for row in rows)
                if flagged or unavailable:
                    result.parse_warnings.append(
                        "Independent chains: %d flagged traces; %d could not be assessed. "
                        "Check Chain diagnostics before interpreting chain 1." % (flagged, unavailable))
                if progress_callback:
                    progress_callback(count, count, "Independent chains checked")
            # The numerical reference assumes the 5.0.2 native model, not just a
            # binary trait. Do not apply it to an arbitrary configured executable.
            verified = files.executable_sha256.lower() == VERIFIED_ENGINES.get(config.rate_sampler)
            if not verified and config.rate_sampler == "mixed_binary":
                result.model_statistics["binary_rate_reference"] = dict(status="unavailable",
                    reason="Numerical integration has not been verified for this engine build.")
            if (verified and not config.mixed_sampler_limitation(len(files.state_symbols))
                    and (config.rate_sampler == "mixed_binary" or len(reference_tree) <= TIP_LIMIT)):
                if progress_callback:
                    progress_callback(count, count, "Checking rates and node estimates by numerical integration")
                observations = dict(line.split() for line in files.data_path.read_text(encoding="ascii").splitlines())
                rate_samples = [traces for _, traces in samples]
                if count == 1 and len(observations) <= TIP_LIMIT:
                    _, traces = read_chain(Path(output.output_log_path), chain_seed or None, [],
                                           files.state_symbols, current)
                    rate_samples.append(traces)
                selected = set(files.selected_node_ids)
                clades = {frozenset(r["leaf_ids"]): r["display_node_id"] for r in files.node_records
                          if r["display_node_id"] in selected}
                reference = rate_reference(files.numeric_reference_tree_text, observations, files.state_symbols,
                                           rate_samples, selected_clades=clades)
                result.model_statistics["binary_rate_reference"] = reference
                if reference["status"] == "available" and any(
                        abs(r["chain_means"][0] / r["integrated_mean"] - 1) > .15 for r in reference["rates"]):
                    result.parse_warnings.append("A chain 1 rate mean differs from numerical integration by over 15%. "
                                                 "For posterior mean rates, see Transition rate estimates.")
                if reference["status"] == "available":
                    symbol = reference["node_state"]
                    label = files.state_display_labels.get(symbol, symbol)
                    differences = [abs(n.state_supports[label] - 100 * reference["node_probabilities"][n.display_node_id])
                                   for n in result.node_results.values() if label in n.state_supports]
                    discrepant = sum(d > 5 for d in differences)
                    if discrepant:
                        result.parse_warnings.append("Chain 1 differs from the integrated estimate by over 5 percentage "
                                                     "points at %d node(s). See Node probability check." % discrepant)
        result.config = config
        return result

    def _run_once(self, reference_tree, matrix, tree_entries, config, run_name, progress_callback, expected_engine):
        run_files = self.dataset_builder.build(
            reference_tree=reference_tree,
            matrix=matrix,
            tree_entries=tree_entries,
            config=config,
            output_dir=self.work_root,
            run_name=run_name,
        )

        try:
            run_output = self.runner.run(run_files, progress_callback=progress_callback, expected_engine=expected_engine)
        except Exception as exc:
            raise RuntimeError(
                "BayesTraits run failed.\n"
                "workdir: {workdir}\n"
                "trees: {trees}\n"
                "data: {data}\n"
                "commands: {commands}\n"
                "{msg}".format(
                    workdir=run_files.workdir,
                    trees=run_files.trees_path,
                    data=run_files.data_path,
                    commands=run_files.commands_path,
                    msg=str(exc),
                )
            )

        return run_files, run_output
