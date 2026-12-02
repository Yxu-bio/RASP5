"""Presentation order for saved settings; this does not reinterpret stored values."""


_GROUPS = (
    ("Model and priors", """
        model model_name model_type bayarea_model_type selected_model source_model
        method analysis_method comparison_criterion criterion dependence rate_categories
        rate_variation_model state_frequency_model rate_matrix_mode Q rate_matrix
        root_prior root_distribution custom_root_distribution root_weights root_prior_weights
        gain_prior loss_prior distance_power_prior dirichlet_alpha dirichlet_beta
        gamma_min gamma_max hyper_prior_all revjump_hp restrict_all use_fixed_rates fixed_rates initial_rates
        parameter_tables parameters dispersion extinction allow_extinction
    """),
    ("Ranges, geography and time", """
        area_names max_areas max_range_size min_max_areas max_areas_enabled
        include_null_range null_range_mode include_ranges exclude_ranges range_constraints
        include_splits coordinates geo_distance_power_positive geo_distance_truncate
        root_age scale_tree_to_root_age period_times time_matrix_kind period_matrices
        dispersal_matrices period_include_area_bits period_exclude_area_bits visual_strata
        visual_modifiers modifier_paths dated_tree_confirmed oldest_slice youngest_slice youngest_tip_age
        time_step time_unit
    """),
    ("Sampling and optimization", """
        rate_sampler chain_length chains independent_chains bayarea_chain_count iterations burnin
        discard_samples sample_frequency samples histories bootstrap_count stones temperature
        seed random_seed bsm_seed source_seed bayarea_chain_seeds use_auxiliary_sampling
        guess_initial_rates area_proposal_tuner rate_proposal_tuner distance_proposal_tuner
        opt_method starts max_evaluations lower_bound upper_bound relative_tolerance allocation_mode
        optimization_max_iterations optimization_tolerance optimization_initial_step ml_tries
        anc_ml_maxit bayes_iterations bayes_burnin bayes_sample_frequency test_j_models
    """),
    ("Data preparation", """
        input_profile tree_set_profile trait_column trait_columns selected_traits
        selected_trait_columns continuous_asr continuous_transform trait_transform transform
        auto_map_categorical allow_ambiguous collapse lewis_ascertainment
        min_branch_length missing_branch_length_fill fixed_nodes mrca_constraints
        fossil_states fossil_node_signature fossil_values selected_node_ids
        scope_name scope_taxa groups partition range_matrix taxon_ranges use_tree_collection
    """),
    ("Execution and files", """
        backend engine_version backend_version version R_version r_version phytools_version
        threads cores requested_threads actual_threads actual_workers parallel_chains
        parallel_trees per_tree_cores exe_sha256 output_level posterior_location
        save_original_results save_original_results_path generated
    """),
    ("Fit and diagnostics", """
        best_model lnL last_lnL log_likelihood AIC AICc native_AIC native_AICc
        optimization_converged optimizer_converged optimization_status selected_start
        effective_model_count failed_model_count input_tree_count effective_tree_count
        failed_tree_count unmatched_clade_count unmatched_tree_count result_node_count
        sample_count sampled_lnL_count bayarea_split_rhat bayarea_trace_diagnostics bayarea_trace_diagnostics_by_chain
        engine_reported return_code warnings
    """),
)

_LABELS = {
    "burnin": "Burn-in",
    "chain_length": "Chain length",
    "sample_frequency": "Sampling interval",
    "include_null_range": "Include null range",
    "max_areas": "Maximum number of areas",
    "max_range_size": "Maximum range size",
    "geo_distance_power_positive": "Positive distance exponent",
    "geo_distance_truncate": "Truncate distances",
    "bayarea_chain_count": "Number of chains",
    "bayarea_chain_seeds": "Chain seeds",
    "bayarea_model_type": "Model type",
    "bayarea_split_rhat": "Split R-hat",
    "bayarea_trace_diagnostics": "Trace diagnostics",
    "bayarea_trace_diagnostics_by_chain": "Trace diagnostics by chain",
    "input_profile": "Input matching",
    "tree_set_profile": "Tree-set matching",
    "lnL": "Log likelihood",
    "last_lnL": "Last sampled log likelihood",
    "exe_sha256": "Executable SHA-256",
    "R_version": "R version",
    "r_version": "R version",
}


def parameter_groups(values):
    assigned = set()
    groups = []
    for title, keys in _GROUPS:
        entries = [(key, values[key]) for key in keys.split() if key in values]
        if entries:
            groups.append((title, entries))
            assigned.update(key for key, _ in entries)
    remaining = [(key, value) for key, value in values.items() if key not in assigned]
    if remaining:
        groups.append(("Additional fields", remaining))
    return groups


def parameter_label(key):
    text = str(key).replace("_", " ")
    return _LABELS.get(key, text[:1].upper() + text[1:])


REGIONAL_ASSEMBLY_METHODS = {"Regional Assembly", "Regional Assembly Batch"}


def regional_parameter_groups(values):
    remaining = dict(values)
    mode = values.get("mode")
    is_batch = "clades" in values
    if mode == "histories" or is_batch:
        for key in ("event_file", "smoothing_bins"):
            remaining.pop(key, None)  # Only used by the dated-event calculation.
    elif mode == "dated_events":
        for key in ("sources", "seed", "replicates", "regions"):
            remaining.pop(key, None)

    groups = []
    for title, fields in (
        ("Regions and time", (("mode", "Input type"), ("event_file", "Event catalogue"),
                              ("regions", "Study regions"), ("bin_width", "Time bin (Ma)"),
                              ("max_age", "Oldest age (Ma)"), ("smoothing_bins", "Smoothing window (bins)"))),
        ("History sampling", (("histories_per_tree", "Histories per tree"), ("replicates", "Joint histories"),
                              ("seed", "Random seed"))),
        ("Computing resources", (("workers", "Parallel trees"), ("cores", "Total CPU budget"))),
        ("Per-clade settings", (("sources", "Input history pools"), ("clades", "Tree and matrix pairs"))),
    ):
        entries = []
        for key, label in fields:
            if key not in remaining:
                continue
            value = remaining.pop(key)
            if key == "mode":
                value = {"histories": "Reconstructed histories", "dated_events": "Dated events"}.get(value, value)
            if key == "max_age" and value == 0:
                value = "Full input span"
            entries.append((label, value))
        if entries:
            groups.append((title, entries))
    return groups + parameter_groups(remaining)
