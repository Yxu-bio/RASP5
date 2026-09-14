"""Read saved analysis outputs for the workspace, without activating any inputs."""
import json
from pathlib import Path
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
        if kind == "bsm_event_set":
            return self._bsm(path, request.get("bsm_output_path"))
        if kind == "model_comparison":
            return self._comparison(path, request["root"])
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
        else:
            from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
            from application.services.trait_result_snapshot_service import TraitResultSnapshotService
            reader = TraitResultSnapshotService() if kind == "trait_result" else BiogeographicResultSnapshotService()
            result = reader.read(path, reference_tree=None, project_root=request["root"])

        return self.from_result(result, kind == "trait_result")

    def from_result(self, result, trait=False):
        from domain.models.continuous_trait_result import ContinuousTraitResult
        from domain.models.trait_model_result import TraitModelResult
        if isinstance(result, TraitModelResult):
            summaries = result.model_statistics.get("numeric_summaries", {})
            rows = [(name, values.get("mean"), values.get("min"), values.get("max"), values.get("n"))
                    for name, values in summaries.items() if name not in ("Tree No", "Iteration")]
            return {"tables": [self.table("Model estimates", ["Quantity", "Mean", "Minimum", "Maximum", "Logged rows"],
                                          rows, self.trait_statistics_note(result))],
                    "caption": result.model_name, "warnings": result.parse_warnings}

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
        likelihood = statistics.get("log_likelihood", statistics.get("loglik"))
        caption = "Log likelihood: %.6g" % likelihood if isinstance(likelihood, (int, float)) else ""
        return {"tables": tables, "caption": caption, "statistics": statistics,
                "warnings": list(standard.method_summary.warnings)}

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
        if interval:
            headers += (["Interval lower", "Interval upper"] if across_trees else
                        [interval_label + " lower", interval_label + " upper"])
        if across_trees:
            headers += ["Trees with clade", "Successful trees"]
        rows = []
        for p in payloads:
            raw = p.raw_method_payload
            row = [self._node_id(p.display_node_id), raw.get("display_" + statistic)]
            if interval:
                row += [raw.get("display_lower95"), raw.get("display_upper95")]
            if across_trees:
                source = result.get_node_result(p.clade_key).raw_method_payload
                row += [source.get("supporting_tree_count"), source.get("effective_tree_count")]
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
        note = "Model statistics, not ancestral-node estimates. Minimum/maximum are logged extrema, not 95% intervals. "
        if method == "MCMC":
            return note + "Logged rows are not effective sample sizes; convergence is not assessed by this summary."
        if method == "ML":
            return note + "ML summaries describe logged fits, not posterior samples."
        return note + "Counts refer to logged rows."

    @staticmethod
    def dependency_paths(request):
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
        rows = [(r.display_name or r.model_name, "Completed" if r.success else "Failed",
                 r.log_likelihood, r.num_params, r.aic, r.aicc, r.delta_aic, r.delta_aicc,
                 r.weight, r.error_message) for r in result.rows]
        tables = [self.table("Model comparison", ["Model", "Status", "Log likelihood", "Parameters",
            "AIC", "AICc", "Delta AIC", "Delta AICc", "Weight", "Error"], rows)]
        if result.lrt_entries:
            tables.append(self.table("Likelihood-ratio tests", ["Alternative", "Null", "LR", "df", "P", "Error"],
                [(r.alt_display_name, r.null_display_name, r.lrt_statistic, r.df, r.p_value, r.error_message)
                 for r in result.lrt_entries]))
        return {"tables": tables, "caption": "Criterion: " + result.criterion_used, "warnings": result.warnings}

    @staticmethod
    def _node_id(value):
        text = str(value)
        return int(text) if text.isdigit() else text
