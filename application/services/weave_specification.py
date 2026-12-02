"""Resolve, persist and validate Weave contracts without refitting sources."""
from dataclasses import asdict
import json

from domain.models.analysis_spec import AnalysisSpec, PAIR_SAMPLING, TIME_BASIS, canonical
from domain.models.weave_config import WeaveConfig
from domain.models.weave_state_state_config import WeaveStateStateConfig
from infrastructure.weave.trait_sources import trait_provenance


SPEC_FILE = "analysis-spec.json"


def source_snapshot(trait, geography):
    return dict(tree=dict(nodes=[dict(id=k, **v) for k, v in sorted(trait.nodes.items())],
                         edges=[dict(id=k, **v) for k, v in sorted(trait.edges.items())]),
        trait=dict(metadata=trait.metadata, fit=trait.fit),
        geography=geography.model_snapshot)


def resolve_spec(kind, config, trait, graph, geography, sources, states, opportunity):
    binding = dict(tree_fingerprint=graph.fingerprint, sources=sources,
        trait_backend=trait_provenance(trait), geography_backend=geography.provenance,
        states=states, opportunity=opportunity, snapshot=source_snapshot(trait, geography))
    return AnalysisSpec.create(kind, config, binding)


def source_identity(config, sources):
    """Receipt from source resolution, kept independent of the proposed spec."""
    return json.loads(canonical(dict(trait_history_id=config.trait_history_id,
        bsm_history_id=config.bsm_history_id, sources=sources)))


def validate_execution(spec, kind, trait, graph, geography, identity):
    config = spec.execution_config(kind)
    binding = spec.to_dict()["model_specification"]["binding"]
    if canonical(source_identity(config, binding["sources"])) != canonical(identity):
        raise ValueError("AnalysisSpec source identity or fingerprints differ from resolved inputs.")
    if (binding["tree_fingerprint"] != graph.fingerprint or
            canonical(binding["trait_backend"]) != canonical(trait_provenance(trait)) or
            canonical(binding["geography_backend"]) != canonical(geography.provenance) or
            canonical(binding["snapshot"]) != canonical(source_snapshot(trait, geography))):
        raise ValueError("AnalysisSpec is bound to different model or tree inputs.")
    if kind == "state_event":
        expected = dict(available=geography.opportunity is not None, reason=geography.reason,
                        weights=geography.opportunity, provenance=geography.provenance)
        if canonical(binding["opportunity"]) != canonical(expected):
            raise ValueError("AnalysisSpec opportunity differs from execution inputs.")
        labels = [row["label"] for row in trait.states.values()]
        if len(labels) != 2 or set(labels) != set(binding["states"].values()):
            raise ValueError("AnalysisSpec state dictionary differs from execution inputs.")
    return config


def attach_spec(result, spec):
    result["analysis_spec"] = spec.to_dict()
    result["analysis_spec_sha256"] = spec.digest


def read_spec(result, path, kind):
    """Version 1 is interpreted in memory only; no source engines are needed."""
    config_type = WeaveConfig if kind == "state_event" else WeaveStateStateConfig
    config = config_type(**result["config"])
    states = result["state_labels"] if kind == "state_event" else result["dictionaries"]
    opportunity = result["opportunity"] if kind == "state_event" else "not_applicable"
    if result["version"] == 1:
        if "analysis_spec" in result or "analysis_spec_sha256" in result:
            raise ValueError("Legacy results cannot contain an unversioned AnalysisSpec.")
        if (result.get("scope") != "whole_tree" or result.get("time_basis") != TIME_BASIS
                or result.get("pair_sampling") != PAIR_SAMPLING or (kind == "state_event" and
                    result.get("event_definition") != "anagenetic_range_expansion_one_area")):
            raise ValueError("Unsupported legacy Weave statistical definition.")
        binding = dict(tree_fingerprint=result["tree_fingerprint"], sources=result["sources"],
            trait_backend=result["trait_backend"], geography_backend=result["geography_backend"],
            states=states, opportunity=opportunity,
            snapshot=dict(status="unknown", reason="not_recorded_in_legacy_result"))
        spec = AnalysisSpec.create(kind, config, binding, origin="legacy_v1_read_only")
    else:
        spec = AnalysisSpec(result.get("analysis_spec"))
        if result.get("analysis_spec_sha256") != spec.digest:
            raise ValueError("AnalysisSpec fingerprint does not match the saved result.")
        if json.loads((path.parent / SPEC_FILE).read_text(encoding="utf-8")) != spec.to_dict():
            raise ValueError("AnalysisSpec companion and saved result disagree.")
        effective = spec.execution_config(kind)
        if asdict(effective) != result["config"]:
            raise ValueError("AnalysisSpec and saved request settings disagree.")
        binding = spec.to_dict()["model_specification"]["binding"]
        expected = dict(tree_fingerprint=result["tree_fingerprint"], sources=result["sources"],
            trait_backend=result["trait_backend"], geography_backend=result["geography_backend"],
            states=states, opportunity=opportunity)
        if any(canonical(binding[k]) != canonical(v) for k, v in expected.items()):
            raise ValueError("AnalysisSpec and result model metadata disagree.")
        if (result.get("scope") != "whole_tree" or result.get("time_basis") != TIME_BASIS
                or result.get("pair_sampling") != PAIR_SAMPLING or (kind == "state_event" and
                    result.get("event_definition") != spec.to_dict()["statistical_definition"]["event_filter"])):
            raise ValueError("AnalysisSpec and result statistical semantics disagree.")
    attach_spec(result, spec)
    return spec
