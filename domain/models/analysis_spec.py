"""Versioned effective contracts for the two implemented Weave estimands.

Definitions select registered algorithms, never executable formula strings.
The canonical JSON snapshot is immutable; accessors return detached values.
"""
import hashlib
import json
from dataclasses import asdict
from domain.models.weave_null_config import WeaveNullConfig

from domain.models.weave_config import WeaveConfig
from domain.models.weave_state_state_config import WeaveStateStateConfig


FORMAT = "rasp5_analysis_spec"
SCHEMA_VERSION = 1
PAIR_SAMPLING = "independent_uniform_with_replacement_python_random_v1"
TIME_BASIS = "tree_units_before_most_distant_tip"
KINDS = ("state_state", "state_event")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def statistical_definition(kind):
    common = dict(definition_id="weave." + kind, definition_version=1,
        comparison_unit="whole_tree_per_history_pair",
        weighting="lineage_duration_each_branch_once_no_stem",
        aggregation="compute_each_pair_then_summarize_equal_pair_weights",
        quantiles=dict(method="linear_at_n_minus_one_p", probabilities=[0.025, 0.5, 0.975]),
        branching="use_saved_branch_histories_no_extra_node_duration",
        repeated_events="not_applicable", censoring="not_applicable",
        alignment=dict(taxa="exact", topology="rooted_clades", relative_tolerance=1e-10,
                       absolute_tolerance=1e-12, pruning=False, rescaling=False))
    if kind == "state_state":
        common.update(
            statistics=dict(Tij="sum_branch_integrals_I(X=i,Y=j)", pij="Tij/sum(Tij)",
                Dij="pij-pi*pj", D="sum(abs(Dij))"),
            state_view=dict(trait="observed", geography="complete_range", null_range="distinct_if_in_dictionary"),
            risk_set="all_saved_branch_time", exposure="total_lineage_duration",
            event_filter="not_applicable", event_classification="not_applicable",
            boundary_rules=dict(zero_total_time="reject", unvisited_states="retain_zero_cells",
                single_occupied_state="retain_descriptive_values_no_contrast",
                tiny_negative_age="normalize_copy_if_greater_equal_minus_1e-12"),
            summaries="mean_median_q025_q975_per_cell_and_per_pair_D")
    elif kind == "state_event":
        common.update(
            statistics=dict(N="expansion_count_by_pre_event_trait_state",
                T="lineage_duration_by_trait_state", E="integral_trait_occupancy_times_geographic_opportunity",
                RR_raw="(N1/T1)/(N0/T0)", RR_adjusted="(N1/E1)/(N0/E0)",
                U="N1-(N0+N1)*E1/(E0+E1)", S="mean_available_U",
                log_RR="natural_log_of_positive_finite_RR_else_null"),
            state_view=dict(trait="observed_binary", geography="complete_range"),
            risk_set="legal_one_area_expansions_from_nonempty_range",
            exposure=dict(raw="lineage_time", adjusted="saved_effective_unit_d_expansion_opportunity"),
            event_filter="anagenetic_range_expansion_one_area",
            event_classification="exclude_extirpation_switching_and_all_cladogenetic_events",
            repeated_events="count_each_eligible_record_once_no_route_candidate_inflation",
            boundary_rules=dict(event_time="pre_change_at_shared_boundary",
                zero_duration="zero_exposure", pseudocount=0,
                ratio_status_order=["unavailable_opportunity", "no_exposure", "no_events", "positive_infinity", "finite"],
                zero_opportunity_with_events="reject", unavailable_opportunity="raw_only_U_null",
                U="zero_total_opportunity_gives_zero_no_contrast;positive_exposures_give_estimable"),
            summaries=dict(counts_time_exposure_U="available_mean_median_q025_q975_and_count",
                RR="finite_only_median_q025_q975_plus_all_status_counts",
                fraction_RR_above_one="finite_and_positive_infinity_only",
                no_contrast_U="retain_in_S"))
    else:
        raise ValueError("Unsupported AnalysisSpec relationship: " + str(kind))
    return common


def inference_definition():
    return dict(mode="descriptive", target="distribution_of_history_pair_statistics",
        summaries="conditional_sample_summaries", null_hypothesis="not_applicable",
        uncertainty="variation_across_separately_reconstructed_history_pairs",
        interpretation="not_joint_parameter_intervals_not_independent_biological_replicates_no_p_value",
        mechanism_parameter="not_estimated")


def null_inference(settings, Q, shared_hash):
    settings.validate()
    if (not isinstance(Q, list) or len(Q) != 2 or any(not isinstance(r, list) or len(r) != 2 for r in Q)
            or any(type(v) not in (int, float) for r in Q for v in r)
            or any(abs(sum(r)) > 1e-12 for r in Q) or Q[0][1] < 0 or Q[1][0] < 0):
        raise ValueError("Invalid null generating Q.")
    if shared_hash is not None and (not isinstance(shared_hash, str) or len(shared_hash) != 64 or
                                    any(c not in "0123456789abcdef" for c in shared_hash)):
        raise ValueError("Invalid shared observed audit fingerprint.")
    return dict(mode="conditional_null_audit", definition_version=1, settings=asdict(settings),
        generating_Q=Q, generating_mode="known_Q" if shared_hash is not None else "fitted_Q",
        shared_observed_sha256=shared_hash, target="S_mean_available_U_not_RR",
        null_hypothesis="trait_process_independent_of_fixed_geographic_histories_given_tree_and_model",
        conditioning="both_tip_states_reject_only_monomorphic_record_all_attempts",
        refit="ordinary_Mk_no_ascertainment_correction_then_K_histories_and_K_pairs",
        geography="held_fixed_no_refit", failed_replicates="retain_without_replacement",
        observed="reuse_shared_reconstruction" if shared_hash is not None else "refit_and_reconstruct",
        seed_schedule="rasp5-weave-null-v1_sha256_phase_index_mod2147483647",
        inference_output="observed_and_null_S_no_calibrated_p_value_or_significance_decision",
        optimizer="process_success_does_not_certify_convergence")


class AnalysisSpec:
    __slots__ = ("_json",)

    def __init__(self, payload):
        # Round-trip also normalizes table keys to JSON strings before hashing.
        encoded = canonical(payload)
        value = json.loads(encoded)
        self._validate(value)
        object.__setattr__(self, "_json", canonical(value))

    def __setattr__(self, name, value):
        raise AttributeError("AnalysisSpec is an immutable effective snapshot.")

    @classmethod
    def create(cls, kind, config, binding, origin="resolved"):
        config.validate()
        if kind not in KINDS:
            raise ValueError("Unsupported AnalysisSpec relationship.")
        question = dict(relationship=kind,
            objects=dict(X=dict(kind="observed_trait_history", object_id=config.trait_history_id),
                         Y=dict(kind="geographic_history", object_id=config.bsm_history_id)),
            scope=dict(tree="whole_tree", time="all_saved_branch_time", geography="all_saved_ranges",
                       selection="fixed_by_definition", time_basis=TIME_BASIS))
        if kind == "state_event":
            question["contrast"] = dict(state_one=config.state_one, state_zero="other_observed_state")
        return cls(dict(format=FORMAT, schema_version=SCHEMA_VERSION, origin=origin,
            question=question, statistical_definition=statistical_definition(kind),
            model_specification=dict(dependence="product_of_separate_conditional_history_distributions",
                tree_uncertainty="single_saved_tree", parameter_uncertainty="as_recorded_in_source_snapshots",
                binding=binding),
            computation=dict(method="stochastic_mapping", operation="reuse_saved_paths_no_refit",
                algorithm="weave." + kind + ".v1", pair_sampling=PAIR_SAMPLING,
                pairs=config.pairs, seed=config.seed), inference=inference_definition()))

    @staticmethod
    def _config(value):
        q, c = value["question"], value["computation"]
        args = dict(trait_history_id=q["objects"]["X"]["object_id"],
                    bsm_history_id=q["objects"]["Y"]["object_id"], pairs=c["pairs"], seed=c["seed"])
        for name in ("trait_history_id", "bsm_history_id"):
            if not isinstance(args[name], str) or not args[name]:
                raise ValueError("AnalysisSpec needs saved source object identifiers.")
        if q["relationship"] == "state_event":
            args["state_one"] = q["contrast"]["state_one"]
            if not isinstance(args["state_one"], str):
                raise ValueError("AnalysisSpec focal state must be a label.")
            config = WeaveConfig(**args)
        else:
            config = WeaveStateStateConfig(**args)
        config.validate()
        return config

    @classmethod
    def _validate(cls, value):
        try:
            if isinstance(value, dict) and type(value.get("schema_version")) is int and value["schema_version"] == 3:
                from domain.models.weave_epoch_spec import payload
                expected = payload(value["computation"]["settings"], value["model_specification"]["generators"],
                                   value["model_specification"]["provenance"], value["model_specification"]["snapshot"])
                if canonical(value) != canonical(expected):
                    raise ValueError("Unsupported epoch AnalysisSpec definition")
                return
            if isinstance(value, dict) and type(value.get("schema_version")) is int and value["schema_version"] == 2:
                inf = value["inference"]
                expected = null_inference(WeaveNullConfig(**inf["settings"]), inf["generating_Q"], inf["shared_observed_sha256"])
                if canonical(inf) != canonical(expected) or value["question"]["relationship"] != "state_event" or value["origin"] != "resolved":
                    raise ValueError("Unsupported null AnalysisSpec inference.")
                base = json.loads(canonical(value))
                if base["computation"]["operation"] != "simulate_refit_reconstruct_fixed_geography":
                    raise ValueError("Unsupported null AnalysisSpec computation.")
                base["schema_version"] = 1
                base["computation"]["operation"] = "reuse_saved_paths_no_refit"
                base["inference"] = inference_definition()
                cls._validate(base)
                return
            if (set(value) != {"format", "schema_version", "origin", "question", "statistical_definition",
                              "model_specification", "computation", "inference"}
                    or value["format"] != FORMAT or type(value["schema_version"]) is not int
                    or value["schema_version"] != SCHEMA_VERSION
                    or value["origin"] not in ("resolved", "legacy_v1_read_only")):
                raise ValueError("Unknown AnalysisSpec schema or origin.")
            kind = value["question"]["relationship"]
            if kind not in KINDS:
                raise ValueError("Unsupported AnalysisSpec relationship.")
            config = cls._config(value)
            q = value["question"]
            expected_q = dict(relationship=kind, objects=dict(
                X=dict(kind="observed_trait_history", object_id=config.trait_history_id),
                Y=dict(kind="geographic_history", object_id=config.bsm_history_id)),
                scope=dict(tree="whole_tree", time="all_saved_branch_time", geography="all_saved_ranges",
                           selection="fixed_by_definition", time_basis=TIME_BASIS))
            if kind == "state_event":
                expected_q["contrast"] = dict(state_one=config.state_one, state_zero="other_observed_state")
            expected_c = dict(method="stochastic_mapping", operation="reuse_saved_paths_no_refit",
                algorithm="weave." + kind + ".v1", pair_sampling=PAIR_SAMPLING,
                pairs=config.pairs, seed=config.seed)
            for actual, expected in ((q, expected_q), (value["computation"], expected_c),
                    (value["statistical_definition"], statistical_definition(kind)),
                    (value["inference"], inference_definition())):
                if canonical(actual) != canonical(expected):
                    raise ValueError("Unsupported AnalysisSpec definition, computation or inference combination.")
            model = value["model_specification"]
            if (set(model) != {"dependence", "tree_uncertainty", "parameter_uncertainty", "binding"}
                    or model["dependence"] != "product_of_separate_conditional_history_distributions"
                    or model["tree_uncertainty"] != "single_saved_tree"
                    or model["parameter_uncertainty"] != "as_recorded_in_source_snapshots"):
                raise ValueError("Unsupported AnalysisSpec model semantics.")
            binding = model["binding"]
            if (set(binding) != {"tree_fingerprint", "sources", "trait_backend", "geography_backend",
                                "states", "opportunity", "snapshot"}
                    or not isinstance(binding["tree_fingerprint"], str) or not binding["tree_fingerprint"]
                    or not isinstance(binding["sources"], list)
                    or not all(isinstance(binding[k], dict) for k in
                               ("trait_backend", "geography_backend", "states", "snapshot"))):
                raise ValueError("Incomplete AnalysisSpec model binding.")
            if kind == "state_state" and binding["opportunity"] != "not_applicable":
                raise ValueError("Coexistence does not use expansion opportunity.")
            if not binding["sources"] or any(set(row) != {"path", "size", "sha256"} or
                    not isinstance(row["path"], str) or not row["path"] or
                    type(row["size"]) is not int or row["size"] < 0 or
                    not isinstance(row["sha256"], str) or len(row["sha256"]) != 64 or
                    any(c not in "0123456789abcdef" for c in row["sha256"])
                    for row in binding["sources"]):
                raise ValueError("AnalysisSpec requires a hashed source manifest.")
            if kind == "state_state" and (set(binding["states"]) != {"trait", "areas", "ranges"} or
                    not all(isinstance(v, list) and v for v in binding["states"].values())):
                raise ValueError("AnalysisSpec needs complete trait and geographic dictionaries.")
            if kind == "state_event":
                if (not isinstance(binding["opportunity"], dict) or
                        set(binding["opportunity"]) != {"available", "reason", "weights", "provenance"} or
                        type(binding["opportunity"]["available"]) is not bool or
                        binding["opportunity"]["available"] != (binding["opportunity"]["weights"] is not None) or
                        binding["states"].get("1") != config.state_one or
                        set(binding["states"]) != {"0", "1"} or
                        binding["states"]["0"] == config.state_one):
                    raise ValueError("AnalysisSpec states or opportunity disagree with contrast.")
            snapshot = binding["snapshot"]
            if value["origin"] == "resolved":
                if set(snapshot) != {"tree", "trait", "geography"} or not all(
                        isinstance(snapshot[k], dict) for k in snapshot):
                    raise ValueError("Effective AnalysisSpec needs model and tree snapshots.")
                if (set(snapshot["tree"]) != {"nodes", "edges"} or
                        not all(isinstance(v, list) and v for v in snapshot["tree"].values()) or
                        set(snapshot["trait"]) != {"metadata", "fit"} or
                        not all(isinstance(v, dict) and v for v in snapshot["trait"].values()) or
                        snapshot["geography"].get("status") not in ("native_snapshot", "saved_history_metadata")):
                    raise ValueError("Effective AnalysisSpec model snapshot is incomplete.")
            elif snapshot != {"status": "unknown", "reason": "not_recorded_in_legacy_result"}:
                raise ValueError("Legacy model snapshots cannot be invented from current defaults.")
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("Malformed AnalysisSpec: %s" % exc) from exc

    def to_dict(self):
        return json.loads(self._json)

    @property
    def digest(self):
        return hashlib.sha256(self._json.encode("utf-8")).hexdigest()

    @property
    def kind(self):
        return self.to_dict()["question"]["relationship"]

    def execution_config(self, kind):
        if self.kind != kind or self.to_dict()["origin"] != "resolved" or self.to_dict()["schema_version"] != 1:
            raise ValueError("AnalysisSpec is not executable for this relationship; resolve saved inputs first.")
        return self._config(self.to_dict())

    def with_null(self, settings, Q, shared_hash=None):
        self.execution_config("state_event")
        value = self.to_dict()
        value["schema_version"] = 2
        value["computation"]["operation"] = "simulate_refit_reconstruct_fixed_geography"
        value["inference"] = null_inference(settings, Q, shared_hash)
        return AnalysisSpec(value)

    def null_configs(self):
        value = self.to_dict()
        if value["schema_version"] != 2:
            raise ValueError("Expected a conditional null AnalysisSpec.")
        return self._config(value), WeaveNullConfig(**value["inference"]["settings"])
