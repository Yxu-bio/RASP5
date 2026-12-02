"""Registered contract for developer four-route conditional experiments."""
from domain.models.weave_null_config import WeaveNullConfig
from infrastructure.weave.epoch_trait_simulator import validate_model

ARMS = ("known_epochs", "known_time_average", "fitted_homogeneous")
ROUTES = ("truth_truth", "reconstructed_trait_truth_geo", "truth_trait_reconstructed_geo", "reconstructed_both")


def payload(settings, models, provenance, snapshot):
    from domain.models.analysis_spec import FORMAT, statistical_definition
    if set(settings) != {"null", "pairs", "tail", "parameter_mode", "fixed_trait_Q"}:
        raise ValueError("Unknown epoch execution settings")
    null = WeaveNullConfig(**settings["null"])
    null.validate()
    if (type(settings["pairs"]) is not int or settings["pairs"] < 1 or
            settings["tail"] not in ("upper", "lower") or settings["parameter_mode"] not in ("known", "refit") or
            null.simulation_root != "equal"):
        raise ValueError("Unsupported epoch execution settings")
    if not models or not set(models) <= set(ARMS):
        raise ValueError("Unknown epoch generator arm")
    for model in models.values():
        validate_model(model)
        if model["root"] != [.5, .5]:
            raise ValueError("Epoch experiments require equal trait roots")
    fixed = settings["fixed_trait_Q"]
    if settings["parameter_mode"] == "known":
        if fixed is None:
            raise ValueError("Known reconstruction needs fixed Q")
        for model in models.values():
            if any(p["Q"] != fixed for p in model["periods"]):
                raise ValueError("Known baseline requires the same constant Q")
    elif fixed is not None:
        raise ValueError("Refitted reconstruction cannot specify fixed Q")
    if (set(provenance) != {"forward_sha256", "reconstruction_files", "roots", "replicate"} or
            type(provenance["replicate"]) is not int or provenance["replicate"] < 1 or
            not provenance["reconstruction_files"] or provenance["roots"]["trait"] != [.5, .5]):
        raise ValueError("Incomplete experiment provenance")
    for value in [provenance["forward_sha256"]] + list(provenance["reconstruction_files"].values()):
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("Invalid experiment source fingerprint")
    from domain.models.trait_history_config import TraitHistoryConfig
    if (set(snapshot) != {"sources", "trait_config", "opportunity", "forward_design"} or
            set(snapshot["sources"]) != {"tree", "trait", "geography"} or
            set(snapshot["sources"]["tree"]) != {"nodes", "edges"} or
            not snapshot["sources"]["tree"]["nodes"] or not snapshot["sources"]["tree"]["edges"] or
            not snapshot["opportunity"] or not snapshot["forward_design"]):
        raise ValueError("Incomplete effective experiment model snapshot")
    config = TraitHistoryConfig(**snapshot["trait_config"])
    config.validate()
    if config.root_prior != "equal" or config.histories != settings["pairs"]:
        raise ValueError("Reconstruction snapshot disagrees with experiment settings")
    return dict(format=FORMAT, schema_version=3, origin="resolved",
        question=dict(relationship="state_event", scope="fixed_tree_four_route_validation", routes=list(ROUTES)),
        statistical_definition=statistical_definition("state_event"),
        model_specification=dict(generators=models, provenance=provenance, snapshot=snapshot,
            reconstruction="constant_Q_SIMMAP_known_or_refitted;independent_geography_omits_trait_multiplier",
            uncertainty="fixed_tree_and_parameters;conditional_history_sampling"),
        computation=dict(method="stochastic_mapping", operation="epoch_four_route_audit", settings=settings,
            pairing="truth_truth_one;single_reconstruction_K;both_independent_uniform_with_replacement_K",
            seed_schedule="null_seed_epoch-simulate_attempt;existing_replicate_refit_schedule"),
        inference=dict(mode="developer_conditional_rank", target="S_mean_available_U_not_RR",
            hypothesis="trait_independent_of_fixed_geography_given_environment_and_both_tip_states",
            conditioning="reject_only_monomorphic_record_all_attempts", failures="retain_without_replacement",
            tail=settings["tail"], ties="inclusive", score="(1+extreme_count)/(B+1)", alpha=.05,
            trigger="score<=alpha", missing="any_missing_S_or_incomplete_B_no_score",
            multiplicity="separate_route_diagnostics_no_joint_adjustment",
            interpretation="research_validation_not_calibrated_for_arbitrary_empirical_data"))
