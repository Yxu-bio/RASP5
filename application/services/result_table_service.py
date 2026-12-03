"""Read saved analysis outputs for the workspace, without activating any inputs."""
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
from time import sleep
from types import SimpleNamespace

from application.services.result_schema_adapter import ResultSchemaAdapterFactory
from application.services.export_service import ExportService


class ResultTableService:
    @staticmethod
    def table(title, headers, rows, note=""):
        return {"title": title, "headers": headers, "rows": rows, "note": note}

    def load(self, request):
        path = Path(request["path"])
        kind = request["type"]
        if kind == "regional_study_result":
            from application.services.regional_study_service import read_study, study_tables
            return study_tables(read_study(path))
        if kind == "regional_assembly_result":
            from application.services.regional_assembly_service import RegionalAssemblyService
            return RegionalAssemblyService.tables(RegionalAssemblyService.read(
                path, registered_sha256=request.get("registered_sha256")))
        if kind == "weave_state_state_result":
            from application.services.weave_state_state_service import WeaveStateStateService
            return self.weave_state_state_tables(WeaveStateStateService.read(path))
        if kind == "weave_null_result":
            from application.services.weave_null_service import WeaveNullService
            return self.weave_null_tables(WeaveNullService.read(path))
        if kind == "weave_result":
            from application.services.weave_analysis_service import WeaveAnalysisService
            return self.weave_tables(WeaveAnalysisService.read(path))
        if kind == "trait_history_set":
            from infrastructure.phytools.trait_history_reader import TraitHistoryReader
            return self.trait_history_tables(TraitHistoryReader(path))
        if kind == "corhmm_history_set":
            from infrastructure.corhmm.history_reader import CorHMMHistoryReader
            return self.corhmm_history_tables(CorHMMHistoryReader(path))
        if kind == "analysis_link":
            from application.services.analysis_link_service import AnalysisLinkService
            from application.services.project_service import ProjectService
            from domain.models.rasp_project import RASPProject
            service = AnalysisLinkService(ProjectService())
            manifest = Path(request["root"]) / service.projects.MANIFEST_FILENAME
            project = RASPProject.from_dict(json.loads(manifest.read_text(encoding="utf-8")), root_path=manifest.parent)
            payload = service.validate_saved(project, json.loads(path.read_text(encoding="utf-8")))
            event = payload["event"]
            return {"tables": [self.table("Linked event", ["Field", "Value"], [
                ["BSM result", payload["bsm_object_id"]], ["Trait result", payload["trait_object_id"]],
                ["Backend", payload["backend"]], ["Event", event["event_kind"]], ["Sample", event["sample"]],
                ["Age (tree units)", event["age"]], ["Youngest", payload["youngest"]], ["Oldest", payload["oldest"]],
                ["Selection", event["selection_basis"]], ["Descendants", ", ".join(event["taxa"])]], payload["note"])],
                "caption": "BSM / trait workflow link", "warnings": []}
        if kind == "dtt_result":
            from application.services.dtt_analysis_service import DTTAnalysisService
            result = DTTAnalysisService.read(path)
            fields = [field for name, field in result.summary_columns]
            return {"tables": [self.table("DTT time slices", [name for name, field in result.summary_columns],
                [[row[field] for field in fields] for row in result.rows], result.method["note"])],
                "caption": "DTT | %s | %s trees | %s" % (result.config.trait_column, result.input_tree_count, result.config.time_unit),
                "warnings": result.warnings}
        if kind == "bsm_event_set":
            return self._bsm(path, request.get("bsm_output_path"))
        if kind == "model_comparison":
            return self._comparison(path, request["root"])
        if kind == "biogeo_rs_ancestral_ranges":
            result = SimpleNamespace(model_average_path=path, criterion_used=request["criterion"])
            return {"tables": [self.biogeo_rs_ancestral_table(result)], "caption": "", "warnings": []}
        if kind == "biogeo_rs_bsm":
            return self._biogeo_rs_bsm(path)
        if kind == "biogeo_rs_sources":
            from infrastructure.biogeo_rs.cli import read_key_values, validate_schema_fields, stable_fingerprint
            from infrastructure.biogeo_rs.sources import FORMAT, PROBABILITY_FORMAT
            meta = read_key_values(path.read_text(encoding="utf-8-sig"))
            source_format = meta.get("format")
            if source_format not in (FORMAT, PROBABILITY_FORMAT):
                raise ValueError("Unsupported source attribution format: %s" % source_format)
            complete = read_key_values((path.parent / "complete.tsv").read_text(encoding="utf-8-sig"))
            from infrastructure.biogeo_rs.cli import BiogeoCLI
            schemas = BiogeoCLI.current().executable.parent / "schemas"
            validate_schema_fields(schemas, source_format, "metadata.tsv", "key", meta)
            validate_schema_fields(schemas, source_format, "complete.tsv", "key", complete)
            if complete["status"] != "completed" or stable_fingerprint(path.read_bytes()) != complete["metadata_fingerprint"]:
                raise ValueError("Incomplete or modified source attribution result.")
            probability = source_format == PROBABILITY_FORMAT
            states = (("probability_distribution", "state_transition", "undetermined", "not_applicable")
                      if probability else
                      ("weighted_sampled", "unique_candidate", "state_transition", "undetermined", "not_applicable"))
            note = ("Route candidates are conditional contributions, not additional original events. "
                    "Undetermined events contribute no network edge." if probability else
                    "Conditional allocation from saved histories. Undetermined events are excluded from network edges.")
            caption = (("biogeo-rs | Conditional route probabilities | %s original events | %s route candidates" %
                        (complete["events"], complete["route_rows"])) if probability else
                       "biogeo-rs | Source seed %s | %s events" % (meta["source_seed"], complete["events"]))
            return {"tables": [self.table("Source assignment counts", ["Assignment status", "Original events"],
                        [(state.replace("_", " "), int(complete.get("status." + state, 0))) for state in states],
                        note)],
                    "caption": caption, "exploration": "sources",
                    "warnings": []}
        if kind not in ("reconstruction_result", "trait_result"):
            raise ValueError("No result table is available for this output.")

        metadata = request["metadata"]
        method = metadata.get("method", "")
        tree = None
        if kind == "reconstruction_result" and method in ("DIVA", "DEC", "BioGeoBEARS"):
            from ete3 import Tree
            from infrastructure.tree.tree_reader import TreeReader
            if not request.get("tree_path"):
                raise ValueError("The result's reference tree is missing from this analysis.")
            tree = Tree(TreeReader().read_tree(request["tree_path"]), format=1)

        if method == "DIVA":
            from infrastructure.diva.diva_output_parser import DivaOutputParser
            # DIVA terminals use the same leaf order as DivaDatasetBuilder.
            dataset = SimpleNamespace(index_to_name=dict(enumerate(tree.get_leaf_names(), 1)))
            result = DivaOutputParser().parse_log_file(str(path), dataset)
        elif method == "DEC":
            from infrastructure.dec.dec_output_parser import DECOutputParser
            result = DECOutputParser().parse(reference_tree=tree,
                area_names=metadata.get("area_names", []), results_json_path=str(path),
                nodes_tree_path=request.get("nodes_tree_path", ""))
        elif method == "BioGeoBEARS":
            from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
            result = BioGeoBEARSOutputParser().parse(reference_tree=tree,
                output_json_path=str(path), area_names=metadata.get("area_names", []))
        elif kind == "trait_result":
            from application.services.trait_result_snapshot_service import TraitResultSnapshotService
            result = TraitResultSnapshotService().read(path, reference_tree=None, project_root=request["root"])
        else:
            from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
            result = BiogeographicResultSnapshotService().read(path, reference_tree=None, project_root=request["root"],
                reference_tree_path=request.get("tree_path"))

        return self.from_result(result, kind == "trait_result")

    @classmethod
    def weave_null_tables(cls, result):
        request = result["request"]
        complete, total = result["completed_replicates"], result["requested_replicates"]
        records = [result["observed"]] + result["replicates"]
        def label(row):
            return "Observed" if row["replicate"] == 0 else row["replicate"]
        counts = {}
        for row in result["replicates"]:
            counts[row["status"]] = counts.get(row["status"], 0) + 1
        summary = [["Calibration", "Not calibrated; no p value"], ["Audit status", result["status"]],
            ["Usable null replicates", "%d / %d" % (complete, total)], ["Observed S = mean(U)", result["observed"]["S"]],
            ["Focal state (X=1)", request["weave"]["state_one"]], ["Histories and pairs per dataset", request["weave"]["pairs"]],
            ["Trait model", result["generating_model"]["model"]],
            ["Reconstruction root", result["generating_model"]["reconstruction_root"]],
            ["Simulation root", request["null"]["simulation_root"]],
            ["Actual root probabilities", json.dumps(result["generating_model"]["simulation"]["root_probabilities"], ensure_ascii=False)],
            ["Simulation seed", request["null"]["seed"]], ["Pairing seed", request["weave"]["seed"]],
            ["Parallel workers", result["actual_threads"]], ["Geographic backend", result["geography"]["provenance"]["backend"]],
            ["Native optimizer convergence", "Not reported; completed is not proof of convergence"]]
        warnings = ["Research simulation only: not calibrated; no significance decision."]
        conditioning = result.get("conditioning")
        attempt_tables = []
        if conditioning is not None:
            summary.extend([["Acceptance condition", "Both tip states observed"],
                ["Maximum simulation attempts", conditioning["max_attempts"]],
                ["Simulation attempts", conditioning["attempted"]],
                ["Accepted datasets", conditioning["accepted"]],
                ["Rejected monomorphic attempts", conditioning["rejected_monomorphic"]],
                ["Acceptance rate", conditioning["acceptance_rate"]]])
            summary.extend(["Rejected: all tips = " + label, count]
                for label, count in sorted(conditioning["rejected_by_state"].items()))
            warnings.append("Conditional on both tip states being observed. Only monomorphic attempts are redrawn; accepted-data calculation failures are not replaced.")
            if conditioning["limit_reached"]:
                warnings.append("Simulation attempt limit reached: only %d/%d datasets satisfied the condition." % (conditioning["accepted"], total))
            attempt_tables.append(cls.table("Simulation attempts",
                ["Attempt", "Seed", "Decision", "Accepted dataset", "Tip states", "Reason"],
                [[r["attempt"], r["seed"], r["status"], r["replicate"] if r["replicate"] is not None else "Not accepted",
                  ", ".join(r["observed_states"]), "" if r["status"] == "accepted" else "All tips have one state"]
                 for r in result["generating_model"]["simulation"]["simulations"]]))
        else:
            warnings.append("Legacy v1 protocol: no rejection sampling; monomorphic datasets were retained as unavailable.")
        if complete != total:
            warnings.append("Only %d/%d null replicates are usable. This is not a complete null distribution; accepted-data failures are not replaced." % (complete, total))
        quantities = ("N0", "N1", "T0", "T1", "E0", "E1")
        states = result["generating_model"]["states"]
        return {"tables": [
            cls.table("Research summary", ["Quantity", "Value"], summary, result["note"]),
            cls.table("Null replicates", ["Dataset", "Status", "S = mean(U)", "Estimable pairs", "No-contrast pairs", "Reason"],
                [[label(r), r["status"], r["S"] if r["S"] is not None else "Unavailable",
                  r["summary"]["U_status_counts"].get("estimable", 0) if r["summary"] else 0,
                  r["summary"]["U_status_counts"].get("no_contrast", 0) if r["summary"] else 0, r.get("reason", "")]
                    for r in records], "One S per dataset. Individual history pairs are not independent null replicates."),
            cls.table("Replicate status", ["Status", "Replicates"], sorted(counts.items())),
            cls.table("Mean counts and exposures", ["Dataset"] + list(quantities),
                [[label(r)] + [r["summary"][q]["mean"] if r["summary"] else "Unavailable" for q in quantities] for r in records]),
            cls.table("Reconstruction fits", ["Dataset", "q(%s -> %s)" % tuple(states), "q(%s -> %s)" % tuple(reversed(states)),
                "Fit seed", "Pair seed", "Simulation seed", "Optimizer convergence"],
                [[label(r), r["fit_Q"][0][1] if r.get("fit_Q") else "Unavailable",
                  r["fit_Q"][1][0] if r.get("fit_Q") else "Unavailable", r["fit_seed"], r["pairing_seed"],
                  r["simulation_seed"], "Not reported" if r["status"] == "completed" else "Unavailable"] for r in records])] + attempt_tables,
            "caption": "PhyloWeave | Research null simulation | %d/%d usable" % (complete, total), "warnings": warnings}

    @classmethod
    def weave_state_state_tables(cls, result):
        summary, ds = result["summary"], result["dictionaries"]
        xs, ys = ds["trait"], ds["ranges"]
        fields = ("mean", "median", "q025", "q975")
        provenance = [["History pairs", summary["pairs"]], ["Unique pairs", result["unique_pairs"]],
            ["Mean D", summary["D"]["mean"]], ["Median D", summary["D"]["median"]],
            ["D 2.5%", summary["D"]["q025"]], ["D 97.5%", summary["D"]["q975"]],
            ["Estimable pairs", summary["status_counts"].get("estimable", 0)],
            ["No-contrast pairs", summary["status_counts"].get("no_contrast", 0)],
            ["Total lineage time", result["tree_total_time"]], ["Time basis", result["time_basis"]],
            ["Trait view", "Observed states"], ["Geographic view", "Complete ranges (not individual areas)"],
            ["Pairing seed", result["config"]["seed"]]]
        for key in ("trait_backend", "geography_backend"):
            provenance += [[key + ": " + name, value] for name, value in sorted(result[key].items())]
        cells = summary["cells"]
        names = lambda c: [xs[c["trait_index"]]["label"], ys[c["range_index"]]["label"]]
        marginal = [["Trait", x["label"]] + [summary["trait_marginal"][i][f] for f in fields] for i, x in enumerate(xs)]
        marginal += [["Range", y["label"]] + [summary["range_marginal"][j][f] for f in fields] for j, y in enumerate(ys)]
        pairs = result["history_pairs"]
        headers = ["Trait state", "Geographic range", "Mean", "Median", "2.5%", "97.5%"]
        warnings = []
        if summary["status_counts"].get("no_contrast"):
            warnings.append("Some pairs occupy only one trait or geographic state. D is retained, but these pairs provide no state contrast.")
        return dict(tables=[
            cls.table("Summary", ["Quantity", "Value"], provenance, result["note"]),
            cls.table("Joint occupancy time", headers, [names(c) + [c["joint_time"][f] for f in fields] for c in cells],
                      "Accumulated lineage time on the same branches. Each complete range is one state."),
            cls.table("Joint occupancy proportion", headers, [names(c) + [c["joint_proportion"][f] for f in fields] for c in cells]),
            cls.table("Marginal proportions", ["Process", "State", "Mean", "Median", "2.5%", "97.5%"], marginal),
            cls.table("State departures (Dij)", headers, [names(c) + [c["departure"][f] for f in fields] for c in cells],
                      "Dij is calculated within each history pair, then summarized. Marginal independence is not a calibrated null."),
            cls.table("History pairs", ["Pair", "Trait sample", "BSM sample", "Lineage time", "D", "Status"],
                [[r[k] for k in ("pair", "trait_sample", "bsm_sample", "total_time", "D", "status")] for r in pairs])],
            caption="PhyloWeave | Descriptive State x State | %d pairs" % summary["pairs"], warnings=warnings)

    @classmethod
    def weave_tables(cls, result):
        summary = result["summary"]
        quantity = [[name] + [summary[name][field] for field in ("mean", "median", "q025", "q975", "available")]
                    for name in ("N0", "N1", "T0", "T1", "E0", "E1", "U")]
        ratio = [[name, summary[name]["finite_median"], summary[name]["finite_q025"], summary[name]["finite_q975"],
                  summary[name]["fraction_above_one"], summary[name]["comparable"]] for name in ("RR_raw", "RR_adjusted")]
        statuses = [[name, status, count] for name in ("RR_raw", "RR_adjusted")
                    for status, count in sorted(summary[name]["status_counts"].items())]
        statuses += [["U", status, count] for status, count in sorted(summary["U_status_counts"].items())]
        fields = ["pair", "trait_sample", "bsm_sample", "N0", "N1", "T0", "T1", "E0", "E1", "RR_raw",
                  "RR_raw_status", "RR_adjusted", "RR_adjusted_status", "U", "U_status", "excluded_branch_events"]
        provenance = [["State 0", result["state_labels"]["0"]], ["State 1", result["state_labels"]["1"]],
            ["S = mean(U)", summary["S"]], ["History pairs", summary["pairs"]], ["Unique history pairs", result["unique_pairs"]],
            ["Pairing seed", result["config"]["seed"]], ["Scope", result["scope"]], ["Event", result["event_definition"]],
            ["Time basis", result["time_basis"]], ["Pairing", result["pair_sampling"]],
            ["Opportunity available", result["opportunity"]["available"]], ["Opportunity limitation", result["opportunity"]["reason"]]]
        for key in ("trait_backend", "geography_backend"):
            provenance += [[key + ": " + name, value] for name, value in sorted(result[key].items())]
        return {"tables": [
            cls.table("Summary", ["Quantity", "Value"], provenance, result["note"]),
            cls.table("Counts and exposures", ["Quantity", "Mean", "Median", "2.5%", "97.5%", "Available pairs"], quantity,
                "N: expansion counts; T: lineage time; E: weighted opportunity time. U=0 with no_contrast is retained in S."),
            cls.table("Rate ratios", ["Ratio", "Finite median", "Finite 2.5%", "Finite 97.5%", "Fraction > 1", "Comparable pairs"], ratio,
                "Finite quantiles omit infinite and unavailable ratios; counts are listed in Ratio status. Fraction > 1 includes positive infinity."),
            cls.table("Ratio status", ["Statistic", "Status", "Pairs"], statuses),
            cls.table("History pairs", fields, [[row[key] if key != "excluded_branch_events" else json.dumps(row[key], sort_keys=True)
                for key in fields] for row in result["history_pairs"]])],
            "caption": "PhyloWeave | Descriptive State x Event | %s pairs" % summary["pairs"],
            "warnings": [result["opportunity"]["reason"]] if result["opportunity"]["reason"] else []}

    @classmethod
    def trait_history_tables(cls, reader):
        config, meta = reader.config, reader.metadata
        summary = [["Trait", config.trait_column], ["Model", config.model], ["Root prior", config.root_prior],
            ["Histories", reader.sample_count], ["Transitions", meta["event_count"]],
            ["Mean transitions per history", meta["event_count"] / reader.sample_count],
            ["Backend", meta["backend"]], ["phytools version", meta["phytools_version"]],
            ["R version", meta["r_version"]], ["Seed", config.seed], ["Parallel workers", meta["actual_threads"]],
            ["Time basis", "Tree units before the most distant tip"],
            ["Uncertainty", "Histories conditional on one fitted Q; rate uncertainty not sampled"],
            ["Optimizer convergence", "Not reported by make.simmap"],
            ["Log likelihood", reader.fit["log_likelihood"]]]
        labels = [reader.states[state]["label"] for state in sorted(reader.states)]
        return {"tables": [
            cls.table("History summary", ["Field", "Value"], summary),
            cls.table("Fitted rate matrix Q", ["From / To"] + labels,
                      [[label] + row for label, row in zip(labels, reader.Q)]),
            cls.table("State occupancy", ["State", "Mean lineage duration per history"],
                      [[reader.states[state]["label"], meta["mean_state_durations"][str(state)]]
                       for state in sorted(reader.states)])],
            "caption": "Discrete trait histories | %s | %s | %d histories" % (
                config.trait_column, config.model, reader.sample_count), "warnings": []}

    @classmethod
    def corhmm_history_tables(cls, reader):
        meta, fit = reader.metadata, reader.fit
        summary = [["Trait", reader.config.trait_column], ["Model", reader.config.model],
            ["Hidden rate categories", reader.config.rate_categories], ["Root prior", reader.config.root_prior],
            ["Histories", reader.sample_count], ["Observed-state transitions", meta["observed_event_count"]],
            ["Joint-state transitions", meta["event_count"]], ["Backend", meta["backend"]],
            ["Backend version", meta["backend_version"]], ["R version", meta["r_version"]],
            ["Seed", reader.config.seed], ["Parallel workers", meta["actual_threads"]],
            ["Sampling steps per branch", reader.config.max_attempt], ["Fallback policy", "Fail; no shortest-path substitute"],
            ["Source fit lnL", fit["log_likelihood"]], ["Optimizer convergence", "Not applicable (fixed)" if fit["fit_config"].get("fixed_rates") else "Not reported by corHMM " + meta["backend_version"]],
            ["Uncertainty", "Histories conditional on saved Q; rate uncertainty not sampled"],
            ["Adjusted branches", fit["adjusted_branch_count"]]]
        if "branch_length_offset" in fit:
            summary.append(["Offset added to each branch", fit["branch_length_offset"]])
        elif "branch_length_floor" in fit:
            summary.append(["Branch floor", fit["branch_length_floor"]])
        labels = [reader.states[s]["label"] for s in sorted(reader.states)]
        return dict(tables=[cls.table("corHMM history summary", ["Field", "Value"], summary),
            cls.table("Fitted joint rate matrix Q", ["From / To"] + labels,
                      [[label] + row for label, row in zip(labels, reader.Q)]),
            cls.table("Joint state dictionary", ["Joint state", "Observed state", "Hidden category"],
                [[r["label"], reader.observed_states[r["observed_state"]]["label"], r["category"]]
                 for r in reader.fit["dictionary"]]),
            cls.table("Joint state occupancy", ["State", "Mean lineage duration per history"],
                [[reader.states[s]["label"], meta["mean_state_durations"][str(s)]] for s in sorted(reader.states)])],
            caption="corHMM histories | %s | %d histories" % (reader.config.trait_column, reader.sample_count), warnings=[])

    def from_result(self, result, trait=False):
        from domain.models.continuous_trait_result import ContinuousTraitResult
        from domain.models.trait_model_result import TraitModelResult
        if isinstance(result, TraitModelResult):
            summaries = result.model_statistics.get("numeric_summaries", {})
            rows = [(name, values.get("mean"), values.get("min"), values.get("max"), values.get("n"))
                    for name, values in summaries.items() if name not in ("Tree No", "Iteration")]
            return {"tables": [self.table("Model estimates", ["Quantity", "Mean", "Minimum", "Maximum", "Logged rows"],
                                          rows, self.trait_statistics_note(result))],
                    "caption": "Model fit | " + result.model_name, "warnings": result.parse_warnings}

        adapter = ResultSchemaAdapterFactory.create(result)
        standard = adapter.to_standard_result(result)
        payloads = sorted(standard.node_payloads.values(), key=ExportService()._node_sort_key)
        if isinstance(result, ContinuousTraitResult):
            table = self._continuous(result, payloads)
            tables = [table]
        elif standard.method_summary.method_type == "single_tree_ancestral_area":
            table = self.table("Optimal ranges", ["Node", "Equally optimal ranges"],
                [(self._node_id(p.display_node_id), ", ".join(p.state_labels)) for p in payloads],
                "Equally optimal alternatives, not statistical probabilities.")
            tables = [table]
        else:
            export = ExportService()
            rows = []
            summary_rows = []
            is_series = (standard.method_summary.is_tree_set or
                         bool(getattr(result, "metadata", {}).get("tree_set")) or
                         standard.method_summary.input_tree_count > 1)
            for p in payloads:
                node = result.get_node_result(p.clade_key)
                supporting = getattr(node, "supporting_tree_count", p.supporting_tree_count)
                total = getattr(node, "total_tree_count", p.total_tree_count)
                states = export._state_rows_for_payload(p, standard.state_order)
                states = [(state, p.state_supports.get(state, value), count, basis)
                          for state, value, count, basis in states]
                values = [float(value) for _state, value, _count, _basis in states if value != ""]
                highest = max(values) if values else None
                best = [state for state, value, _count, _basis in states
                        if value != "" and float(value) == highest]
                summary_row = [self._node_id(p.display_node_id), ", ".join(best or p.state_labels), highest]
                if is_series:
                    summary_row += [supporting, total]
                summary_rows.append(summary_row)
                for state, value, _count, _basis in states or [("", "", "", "")]:
                    row = [self._node_id(p.display_node_id), state, float(value) if value != "" else None]
                    if is_series:
                        row += [supporting, total]
                    rows.append(row)
            support = "State support (%)" if standard.method_summary.method_name == "S-DIVA" else "Probability (%)"
            headers = ["Node", "State" if trait else "Range", support]
            if is_series:
                headers += ["Supporting trees", "Total trees"]
            summary_headers = list(headers)
            summary_headers[1] = "Top state(s)" if trait else "Top range(s)"
            tables = [
                self.table("Node states" if trait else "Node ranges", summary_headers, summary_rows),
                self.table("All state probabilities" if trait else "All range supports" if support == "State support (%)"
                           else "All range probabilities", headers, rows),
            ]
        statistics = dict(getattr(result, "model_statistics", {}) or {})
        chains = statistics.get("bayestraits_chain_diagnostics", {})
        if chains.get("count", 0) > 1:
            for table in tables:
                table["note"] = "Estimates from chain 1 of %d; independent chains are not pooled." % chains["count"]
            tables.append(self.table("Chain diagnostics",
                ["Trace", "Split R-hat", "Minimum ESS", "Chain mean spread", "Constant chains", "Unavailable draws", "Status"],
                [[r["trace"], r["split_rhat"], r["min_ess"], r["mean_span"],
                  r.get("constant_chains"), r.get("unavailable_draws"), r["status"]]
                 for r in chains["traces"]],
                "Review: split R-hat > 1.05 or approximate effective samples < 100 in any chain. "
                "ESS excludes constant chains. Incomplete traces cannot be assessed. State probabilities here use the 0-1 scale."))
            traces = chains["traces"]
            if any("chain_means" in r for r in traces):
                node_rows = []
                for r in traces:
                    if not r["trace"].startswith("Node"):
                        continue
                    symbol = r["trace"].rsplit(" P(", 1)[-1][:-1]
                    values = [100 * v for v in r["chain_means"]] if "chain_means" in r else [None] * chains["count"]
                    node_rows.append([r["trace"], chains.get("state_labels", {}).get(symbol, symbol)] + values + [r["status"]])
                tables.append(self.table("Node probabilities by chain", ["Native trace", "State"] +
                    ["Chain %d (%%)" % (i + 1) for i in range(chains["count"])] + ["Status"],
                    node_rows,
                    "Mean native node-state probabilities in each independent chain. The result tree uses chain 1."))
        rate_ref = statistics.get("binary_rate_reference", {})
        if rate_ref.get("status") == "available":
            labels = chains.get("state_labels", {})
            rows = rate_ref["rates"]
            note = ("Rates per input branch-length unit. The integrated means use the same model and priors; "
                    "the node tree still uses chain 1.")
            if max(r["mean_fraction_above_sample_max"] for r in rows) >= .15:
                note += (" Above the largest sampled sum of rates: %.3g%% of posterior mass, accounting for "
                         "%s of the corresponding means (row order)." % (
                             100*rate_ref["probability_above_sample_max"],
                             " and ".join("%.1f%%" % (100*r["mean_fraction_above_sample_max"]) for r in rows)))
            tables.append(self.table(
                "Transition rate estimates", ["From", "To", "Integrated posterior mean"]
                + ["Chain %d mean" % (i+1) for i in range(len(rows[0]["chain_means"]))],
                [[labels.get(r["source"], r["source"]), labels.get(r["target"], r["target"]),
                  r["integrated_mean"]] + list(r["chain_means"]) for r in rows], note))
            if rate_ref.get("node_probabilities"):
                symbol = rate_ref["node_state"]
                label = labels.get(symbol, symbol)
                checks = []
                for n in result.node_results.values():
                    if n.display_node_id not in rate_ref["node_probabilities"]:
                        continue
                    integrated = 100 * rate_ref["node_probabilities"][n.display_node_id]
                    displayed = n.state_supports.get(label)
                    checks.append([self._node_id(n.display_node_id), label, displayed, integrated,
                                   abs(displayed - integrated) if displayed is not None else None])
                checks.sort(key=lambda row: -(row[-1] if row[-1] is not None else -1))
                tables.append(self.table("Node probability check",
                    ["Node", "State", "Chain 1 (%)", "Integrated (%)", "Absolute difference (pp)"], checks,
                    "Same binary model, rates integrated numerically. The other state's probability is the complement. "
                    "The tree still shows chain 1."))
        elif rate_ref.get("status") == "unavailable":
            tables.append(self.table("Transition rate estimates", ["Status"], [[rate_ref["reason"]]],
                                     "No integrated estimate is reported."))
        if statistics.get("backend") == "corHMM":
            mode = getattr(result.config, "node_method", "marginal")
            if mode in ("joint", "scaled"):
                meaning = "Assignment indicator (%)" if mode == "joint" else "Scaled likelihood (%)"
                for table in tables:
                    table["title"] = table["title"].replace("probabilities", "assignments" if mode == "joint" else "scaled likelihoods")
                    table["headers"] = [meaning if h == "Probability (%)" else h for h in table["headers"]]
                    table["note"] = result.result_note
            else:
                meaning = "Joint probability (%)"
            tables.append(self.table("Hidden state " + ("assignments" if mode == "joint" else "scaled likelihoods" if mode == "scaled" else "probabilities"),
                ["Node", "Observed state", "Hidden rate category", meaning],
                [[self._node_id(p.display_node_id), row["state"], row["category"], row["probability"]]
                 for p in payloads
                 for row in result.get_node_result(p.clade_key).raw_method_payload["hidden_state_probabilities"]],
                result.result_note))
            dictionary = statistics["state_dictionary"]
            names = [row["label"] + " / R" + str(row["category"]) for row in dictionary]
            tables.append(self.table("Fitted rate matrix Q", ["From / To"] + names,
                [[name] + values for name, values in zip(names, statistics["Q"])]))
            if statistics.get("tip_probabilities"):
                tables.append(self.table("Tip state reconstruction", ["Taxon"] + names,
                    [[row["taxon"]]+row["values"] for row in statistics["tip_probabilities"]],
                    "Native tip-state reconstruction; columns include hidden categories. " + result.result_note))
            if statistics.get("parameter_indices"):
                tables.append(self.table("Effective rate indices", ["From / To"]+names,
                    [[name]+row for name,row in zip(names,statistics["parameter_indices"])],
                    "Zero forbids a transition; equal positive indices share a parameter."))
            tables.append(self.table("Optimization starts",
                ["Start", "Seed", "Log likelihood", "Convergence"],
                [[row["start"], row["seed"], row["log_likelihood"], "Not applicable (fixed)" if getattr(result.config,"fixed_rates",[]) else "Not reported"]
                 for row in statistics["starts"]],
                "The saved fit does not report an optimizer convergence code."))
            fields = ("backend_version", "model", "rate_categories", "root_prior", "parameters",
                      "log_likelihood", "AIC", "AICc", "selected_start", "adjusted_branch_count",
                      "selected_traits", "dependence", "collapse", "node_method", "fixed_rates", "initial_rates")
            fields += tuple(k for k in ("branch_length_offset", "reconstruction_branch_floor") if k in statistics)
            if statistics.get("native_active_rate_indices"):
                fields += ("native_active_rate_indices",)
            values = dict(vars(result.config), **statistics)
            tables.append(self.table("Model fit", ["Field", "Value"], [[k, values.get(k)] for k in fields],
                "AICc is unavailable when the number of tips is not greater than parameters + 1."))
        if statistics.get("backend") == "biogeo-rs":
            groups = [(getattr(result, "model_name", ""), statistics.get("optimization_starts", []))]
            groups.extend(("Tree %s" % row["tree_index"], row.get("optimization_starts", []))
                          for row in statistics.get("per_tree_fits", []))
            tables.extend(self.optimization_tables(groups))
        if statistics.get("backend") == "biogeo-rs" and "per_tree_fits" in statistics:
            fits = statistics["per_tree_fits"]
            tables.append(self.table(
                "Tree fits", ["Tree", "Name", "Status", "Converged", "Log likelihood", "Error"],
                [[row["tree_index"], row["tree_name"], row["status"],
                  "Yes" if row.get("optimization_converged") else "", row.get("lnL"), row.get("error", "")]
                 for row in fits],
                "Only converged fits contribute. Node means are conditional on the exact clade "
                "being present; Supporting trees reports its denominator. Likelihoods across "
                "different trees are not pooled into a model comparison."))
        warnings = list(standard.method_summary.warnings)
        comparison = statistics.get("bayarea_distance_comparison")
        if getattr(result, "model_name", "") == "BayArea" and statistics.get("bayarea_chain_count") == 1:
            for t in tables[:2]:
                t["note"] = "One chain: between-chain agreement of node estimates was not assessed."
        if getattr(result, "model_name", "") == "BayArea" and statistics.get("bayarea_chain_count", 1) > 1:
            count = statistics["bayarea_chain_count"]
            try:
                chain_tables = self._bayarea_node_tables(result, payloads, count)
                detail = ("See Node agreement across chains for chain differences." if chain_tables else
                          "Per-chain node counts were not saved in this result.")
            except ValueError as exc:
                chain_tables, detail = [], str(exc)
                warnings.append(detail)
            note = ("Pooled retained draws from %d chains. " % count) + detail
            for t in tables[:2]:
                t["note"] = note
            tables.extend(chain_tables)
        if getattr(result, "model_name", "") == "BayArea" and comparison:
            tables.append(self.table("Distance effect", ["Alternative", "Null", "BF distance / no distance", "ln BF", "Status"],
                [[comparison.get("alternative_model", "Distance dependence"), comparison["null_model"],
                  comparison.get("bf_distance_null"), comparison.get("log_bf_distance_null"), comparison["status"]]],
                comparison["direction"] + ". " + " ".join(comparison.get("warnings", []))))
        likelihood = statistics.get("log_likelihood", statistics.get("loglik"))
        caption = "Log likelihood: %.6g" % likelihood if isinstance(likelihood, (int, float)) else ""
        return {"tables": tables, "caption": caption, "statistics": statistics,
                "warnings": warnings}

    def _bayarea_node_tables(self, result, payloads, count):
        summary, detail = [], []
        if not any("bayarea_counts_by_chain" in result.get_node_result(p.clade_key).raw_method_payload for p in payloads):
            return []  # Historical snapshots only contain pooled counts.
        for p in payloads:
            raw = result.get_node_result(p.clade_key).raw_method_payload
            chains = raw.get("bayarea_counts_by_chain")
            error = "Incomplete or inconsistent per-chain counts at node %s. Chain comparisons are unavailable." % p.display_node_id
            if not isinstance(chains, list) or len(chains) != count:
                raise ValueError(error)
            pooled = Counter()
            for c in chains:
                if not isinstance(c, dict) or not c or any(type(v) is not int or v <= 0 for v in c.values()):
                    raise ValueError(error)
                pooled.update(c)
            if dict(pooled) != raw.get("bayarea_counts") or sum(pooled.values()) != raw.get("bayarea_samples"):
                raise ValueError(error)
            totals = [sum(c.values()) for c in chains]
            states = sorted(set().union(*chains))
            node = self._node_id(p.display_node_id)
            percentages = [[100 * c.get(state, 0) / n for c, n in zip(chains, totals)] for state in states]
            detail.extend([node, state] + values for state, values in zip(states, percentages))
            pairs = combinations(range(count), 2)
            distance, pair = max(((0.5 * sum(abs(v[i] - v[j]) for v in percentages), (i, j))
                                  for i, j in pairs), key=lambda item: item[0])
            tops = []
            for counts in chains:
                best = max(counts.values())
                tops.append(", ".join(sorted(s for s, n in counts.items() if n == best)))
            summary.append([node, distance, "%d vs %d" % (pair[0] + 1, pair[1] + 1)] + tops)
        summary.sort(key=lambda row: -row[1])
        labels = ["Chain %d" % (i + 1) for i in range(count)]
        return [
            self.table("Node agreement across chains",
                       ["Node", "Max redistribution (%)", "Chains compared"] + [s + " top range(s)" for s in labels],
                       summary, "Largest difference between two chains across all ranges: 0% means identical proportions, "
                       "100% means no overlap. All ties are shown. This is not a convergence test."),
            self.table("Range probabilities by chain", ["Node", "Range"] + [s + " (%)" for s in labels],
                       detail, "Within each chain, retained draws in the range divided by all retained draws for that node. "
                       "0% means the range was not sampled in that chain, not that it is impossible."),
        ]

    def _continuous(self, result, payloads):
        metadata = result.metadata
        statistic = metadata.get("summary_statistic", "mean")
        uncertainty = metadata.get("uncertainty_kind", "point_estimate")
        interval = uncertainty != "point_estimate"
        interval_label = metadata.get("interval_label") or {
            "confidence_interval": "95% CI", "posterior_interval": "95% posterior interval",
            "across_tree_percentile_interval": "95% across-tree interval"}.get(uncertainty, "Interval")
        headers = ["Node", str(statistic).title()]
        across_trees = uncertainty == "across_tree_percentile_interval"
        mixture = metadata.get("aggregation") == "equal_tree_posterior_mixture"
        if interval:
            headers += (["Interval lower", "Interval upper"] if across_trees else
                        [interval_label + " lower", interval_label + " upper"])
        if across_trees:
            headers += ["Trees with clade", "Successful trees"]
        elif mixture:
            headers += ["Trees with clade", "Selected trees", "Posterior samples"]
        rows = []
        for p in payloads:
            raw = p.raw_method_payload
            row = [self._node_id(p.display_node_id), raw.get("display_" + statistic)]
            if interval:
                row += [raw.get("display_lower95"), raw.get("display_upper95")]
            if across_trees:
                source = result.get_node_result(p.clade_key).raw_method_payload
                row += [source.get("supporting_tree_count"), source.get("effective_tree_count")]
            elif mixture:
                row += [p.supporting_tree_count, p.total_tree_count, raw.get("sample_count")]
            rows.append(row)
        scale = metadata.get("display_scale") or (payloads[0].raw_method_payload.get("display_scale", "") if payloads else "")
        note = "Trait: " + result.trait_name
        if scale:
            note += " | Values: " + ("original scale" if scale == "none" else scale)
        if uncertainty == "point_estimate":
            note += ". Point estimates only; no uncertainty interval."
        elif across_trees:
            note += ". " + interval_label + " across tree-specific estimates for matching clades, not a pooled posterior or combined within-tree CI."
        elif uncertainty == "posterior_interval":
            note += ". Posterior intervals; convergence is not assessed by this summary."
            if mixture:
                note += " Equal-weight mixture of successful trees with each exact clade; not a single multi-tree MCMC chain."
            if (str(metadata.get("estimator", "")).startswith("BayesTraits") and
                    metadata.get("estimation_method") in ("CONTINUOUS_RANDOM_WALK", "CONTINUOUS_DIRECTIONAL")):
                if metadata.get("continuous_asr_root_source") == "model_build_alpha":
                    note += " Root: model-building Alpha samples; other nodes: loaded-model MCMC."
                else:
                    note += " This result predates the root-sampling fix. Rerun this analysis; saved values have not been corrected."
        return self.table("Node estimates", headers, rows, note)

    @staticmethod
    def trait_statistics_note(result):
        method = str(result.model_statistics.get("analysis_method", "")).upper()
        note = "Model parameters only; no full ancestral-node reconstruction. "
        if getattr(getattr(result, "config", None), "model", "") in (
                "CONTINUOUS_RANDOM_WALK", "CONTINUOUS_DIRECTIONAL"):
            note += "Alpha estimates the root value, not all internal nodes. "
        note += "Minimum/maximum are logged extrema, not 95% intervals. "
        if method == "MCMC":
            return note + "Logged rows are not effective sample sizes; convergence is not assessed by this summary."
        if method == "ML":
            return note + "ML summaries describe logged fits, not posterior samples."
        return note + "Counts refer to logged rows."

    @staticmethod
    def dependency_paths(request):
        if request["type"] == "regional_study_result":
            from application.services.regional_assembly_service import read_json
            root = Path(request["path"]).resolve().parent
            result = read_json(request["path"])
            return [root / record["path"] for record in result.get("files", []) if Path(record["path"]).name == record["path"]]
        if request["type"] == "regional_assembly_result":
            from application.services.regional_assembly_service import RegionalAssemblyService
            root = Path(request["path"]).resolve().parent
            return [root / n for n in RegionalAssemblyService.COMPANIONS + ("events.csv", "pool-allocations.csv")]
        if request["type"] == "weave_state_state_result":
            from application.services.weave_state_state_service import WeaveStateStateService
            root = Path(request["path"]).resolve().parent
            return [root / n for n in WeaveStateStateService.COMPANIONS + ("analysis-spec.json",)]
        if request["type"] == "weave_result":
            root = Path(request["path"]).resolve().parent
            # Include missing companions so deletion also invalidates a cached table.
            return [root / name for name in ("request.json", "opportunities.json", "history-pairs.csv", "analysis-spec.json")]
        if request["type"] in ("trait_history_set", "corhmm_history_set"):
            # Cache signatures run on the GUI thread; hash/deep validation stays
            # in load() on the existing background result-table worker.
            path = Path(request["path"]).resolve()
            try:
                metadata = json.loads(path.read_text(encoding="utf-8"))
                result = []
                for record in metadata.get("files", []):
                    source = (path.parent / record["path"]).resolve()
                    source.relative_to(path.parent)
                    result.append(source)
                return result
            except (OSError, ValueError, TypeError, KeyError):
                return []
        if request["type"] != "bsm_event_set":
            return []
        from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
        return BioGeoBEARSAnalysisService().bsm_provenance_source_paths(
            Path(request["path"]).parent, output_json_path=request.get("bsm_output_path"))

    def _bsm(self, path, output_json_path=None):
        if path.name != "rasp5_bsm_event_index.json":
            path = path.parent / "rasp5_bsm_event_index.json"
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if payload.get("format") != "rasp5_biogeobears_bsm_event_index" or payload.get("version") != 2:
            raise ValueError("The saved BSM summary is unavailable. Open Events to load the event files.")
        from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
        signatures = BioGeoBEARSAnalysisService()._bsm_index_source_signatures(
            path.parent, output_json_path=output_json_path)
        if payload.get("source_files") != signatures:
            raise ValueError("The BSM source files changed. Open Events to refresh the saved summary.")
        data = payload["data"]
        summary = data["computed_summary"]
        counts = []
        for key, value in sorted(data["event_type_counts"].items()):
            scope, _, code = key.partition(":")
            label = {"d": "d - dispersal", "a": "a - dispersal", "e": "e - extinction"}.get(code, code)
            counts.append((scope.title(), label, value))
        tables = [self.table("Event counts", ["Scope", "Event", "Count"], counts,
            "Normalized events across all saved maps; cladogenetic daughter rows are not counted twice.")]
        if data.get("network_edges_authoritative"):
            rows = [(r["source_area"], r["target_area"], r["total_count"], r["mean_per_map"],
                     r["anagenetic_count"], r["founder_count"])
                    for r in data["network_edges"]]
            tables.append(self.table("Dispersal routes", ["From", "To", "Total", "Mean / map",
                "Anagenetic", "Founder-event"], rows, "All saved routes, without a display threshold."))
        warnings = [] if data.get("network_edges_authoritative") else [
            "No complete route summary is saved. Open Events to load the event files."]
        return {"tables": tables, "caption": "%s stochastic maps" % summary.get("nummaps", ""),
                "warnings": warnings}

    def _comparison(self, path, root):
        from application.services.model_comparison_snapshot_service import ModelComparisonSnapshotService
        result = ModelComparisonSnapshotService().read(path, project_root=root)
        rust = getattr(result, "backend", "") == "biogeo-rs"
        def metric(value):
            return "Unavailable" if rust and value is None else value
        rows = [(r.display_name or r.model_name,
                 ("Eligible" if r.success else "Not eligible") if rust else
                 ("Completed" if r.success else "Failed"),
                 "" if r.converged is None else ("Yes" if r.converged else "No"),
                 r.converged_starts, r.log_likelihood, r.num_params, r.aic, metric(r.aicc),
                 r.delta_aic, metric(r.delta_aicc), metric(r.weight), r.error_message) for r in result.rows]
        tables = [self.table("Model comparison", ["Model", "Status", "Converged",
            "Converged starts", "Log likelihood", "Parameters", "AIC", "AICc",
            "Delta AIC", "Delta AICc", "Weight", "Error"], rows)]
        if result.lrt_entries:
            tables.append(self.table("Likelihood-ratio tests", ["Alternative", "Null", "LR", "df", "P", "Error"],
                [(r.alt_display_name, r.null_display_name, r.lrt_statistic, r.df, r.p_value, r.error_message)
                 for r in result.lrt_entries]))
        if rust and result.model_average_path:
            tables.append(self.biogeo_rs_ancestral_table(result))
        if rust:
            tables.extend(self.optimization_tables(
                [(row.model_name, row.optimization_starts) for row in result.rows]))
        caption = ("%s %s | " % (result.backend, result.engine_version) if rust else "")
        return {"tables": tables, "caption": caption + "Criterion: " + result.criterion_used,
                "warnings": result.warnings}

    @classmethod
    def optimization_tables(cls, groups):
        starts, parameters = [], []
        for label, diagnostics in groups:
            for item in diagnostics:
                stage = "Target model" if item["stage"] == "target" else "Auxiliary (j=0)"
                prefix = [label, stage, item["start"]]
                starts.append(prefix + ["Yes" if item["selected"] else "No",
                    item["stop_reason"].replace("_", " "), item["lnL"], item["iterations"],
                    item["evaluations"], item["failed_evaluations"]])
                for parameter in item["parameters"]:
                    parameters.append(prefix + [parameter["name"], parameter["initial"],
                        parameter["final"], "Yes" if parameter["at_boundary"] else "No"])
        if not starts:
            return []
        return [
            cls.table("Optimization starts", ["Model / tree", "Stage", "Start", "Selected",
                "Stop reason", "Log likelihood", "Iterations", "Evaluations", "Rejected evaluations"], starts,
                "One row per start. Auxiliary fits provide initial values; only the selected target "
                "start determines the fitted result. Rejected evaluations do not imply a failed start."),
            cls.table("Optimization parameters", ["Model / tree", "Stage", "Start", "Parameter",
                "Initial", "Final", "Near boundary"], parameters,
                "Values are in model units. Near a bound does not imply precise estimation; "
                "convergence does not establish a global maximum."),
        ]

    @classmethod
    def biogeo_rs_ancestral_table(cls, result):
        from urllib.parse import unquote
        from infrastructure.biogeo_rs.cli import BiogeoProtocolError, read_sectioned_tsv

        _header, sections = read_sectioned_tsv(
            result.model_average_path, "biogeo-model-averaged-ancestral-ranges-v2",
            ("model_weights", "nodes", "split_nodes", "areas", "states",
             "ancestral_state_probabilities", "split_scenarios",
             "cladogenetic_split_probabilities"),
            retain_sections=("nodes", "states", "ancestral_state_probabilities"),
            checkpoint=lambda: sleep(0.001), stop_after_retained=True)
        expected = {
            "nodes": ("node", "label", "kind", "clade"),
            "states": ("state_index", "range_bits", "range"),
            "ancestral_state_probabilities": ("criterion", "node", "state_index", "probability"),
        }
        for name, columns in expected.items():
            if tuple(sections[name][0]) != columns:
                raise BiogeoProtocolError("Unknown model-average %s columns." % name)
        nodes = {row["node"]: row for row in sections["nodes"][1]}
        states = {row["state_index"]: row for row in sections["states"][1]}
        rows = []
        for index, record in enumerate(sections["ancestral_state_probabilities"][1]):
            if index % 4096 == 0:
                sleep(0.001)
            if record["criterion"] != result.criterion_used:
                continue
            node = nodes.get(record["node"])
            state = states.get(record["state_index"])
            if node is None or state is None:
                raise BiogeoProtocolError("Model-average probability references an unknown node or state.")
            probability = float(record["probability"])
            if not 0 <= probability <= 1:
                raise BiogeoProtocolError("Invalid model-average ancestral probability.")
            rows.append((int(record["node"]), unquote(node["kind"]),
                         unquote(state["range"]), probability))
        rows.sort(key=lambda row: (row[0], -row[3]))
        payload = cls.table("Model-averaged ancestral ranges",
                            ["Node", "Kind", "Range", "Probability"], rows,
                            "Weighted by %s; branch-top posterior at each internal node." % result.criterion_used)
        payload["background_browse"] = len(rows) >= 10000
        return payload

    def _biogeo_rs_bsm(self, metadata_path):
        from infrastructure.biogeo_rs.cli import BiogeoProtocolError, read_key_values
        from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader

        metadata = read_key_values(metadata_path.read_text(encoding="utf-8-sig"))
        bundle = ("dev-bsm-v3-20260928" if str(metadata.get("format", "")).endswith("-v3")
                  else "v0.1.0")
        schemas = Path(__file__).resolve().parents[2] / "engines" / "biogeo-rs" / bundle / "schemas"
        reader = BiogeoRSBSMReader(metadata_path.parent, schemas)
        expected = ("sample", "anagenetic_total", "range_expansion", "local_extirpation",
                    "range_switching", "cladogenetic_total", "range_copying",
                    "subset_sympatry", "vicariance", "founder_event")
        from itertools import islice
        expected_count = int(metadata["completed_samples"])
        records = list(islice(reader.count_rows(), min(expected_count, 3000) + 1))
        if expected_count <= 3000 and len(records) != expected_count:
            raise BiogeoProtocolError("BSM event-count rows do not match completed samples.")
        if expected_count > 3000 and len(records) < 3000:
            raise BiogeoProtocolError("BSM event-count preview is shorter than expected.")
        rows = [tuple(int(record[key]) for key in expected) for record in records[:3000]]
        preview_note = (" Showing the first 3000 histories; the full table is saved in the BSM result directory."
                        if expected_count > len(rows) else "")
        return {"tables": [self.table("Events per stochastic history",
                ["History #", "Branch events\nTotal", "Expansion", "Local extirpation", "Switching",
                 "Split events\nTotal", "Copying", "Subset sympatry", "Vicariance", "Founder event"],
                rows, "Direct engine counts; no likelihood optimization was repeated." + preview_note)],
                "caption": "biogeo-rs | %s stochastic histories | seed %s" % (
                    metadata["completed_samples"], metadata["seed"]) + preview_note,
                "exploration": "histories" if reader.supports_events else "counts_only",
                "warnings": []}

    @staticmethod
    def _node_id(value):
        text = str(value)
        return int(text) if text.isdigit() else text
