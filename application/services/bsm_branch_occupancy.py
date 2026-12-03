"""Branch residence fractions across complete, matched stochastic histories."""
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from application.services.analysis_link_service import AnalysisLinkService


def linked_histories(project, source_id):
    if not project or not source_id:
        return []
    fields = {"biogeo_rs_bsm": "source_object_id", "bsm_event_set": "source_reconstruction_object_id"}
    source = project.object_by_id(source_id)
    meta = (source.metadata or {}) if source and source.object_type == "reconstruction_result" else {}
    comparison_id = meta.get("source_comparison_object_id") if meta.get("method") == "biogeo-rs" else None
    posterior_run = project.run_by_id(source.generated_by_run_id) if comparison_id else None
    if not posterior_run or comparison_id not in posterior_run.input_object_ids:
        comparison_id = None
    matches = []
    for item in project.objects:
        field = fields.get(item.object_type)
        data = item.metadata or {}
        if not field:
            continue
        direct = data.get(field) == source_id
        same_fit = (comparison_id and item.object_type == "biogeo_rs_bsm" and data.get(field) == comparison_id
                    and meta.get("source_model") and data.get("source_model") == meta["source_model"]
                    and data.get("source_posterior_object_id") in (None, source_id))
        if direct or same_fit:
            run = project.run_by_id(item.generated_by_run_id)
            if run and run.status == "completed" and (direct or (
                    comparison_id in run.input_object_ids and run.requested_config.get("source_model") == meta["source_model"]
                    and (not data.get("source_posterior_object_id") or source_id in run.input_object_ids))):
                matches.append(item)
    return matches


class Residence:
    def __init__(self, graph, areas):
        self.areas = list(areas)
        self.index = {area: i for i, area in enumerate(areas)}
        if not self.areas or len(self.index) != len(self.areas):
            raise ValueError("Missing or repeated BSM area names.")
        self.lengths = {graph.clades[c]: graph.nodes[c]["length"] for c in graph.parent}
        self.elapsed = {key: 0. for key in self.lengths}
        self.occupied = {key: [0.] * len(areas) for key in self.lengths}

    def add(self, key, duration, areas):
        if not math.isfinite(duration) or duration < 0:
            raise ValueError("Invalid residence time in a BSM history.")
        self.elapsed[key] += duration
        for area in areas:
            self.occupied[key][self.index[area]] += duration

    def finish(self, samples):
        if not samples:
            raise ValueError("No complete BSM histories.")
        edges = {}
        for key, length in self.lengths.items():
            total = self.elapsed[key]
            if not math.isclose(total, samples*length, rel_tol=1e-8, abs_tol=1e-12*samples):
                raise ValueError("BSM residence times do not cover the branch to %s." % key[0])
            if length and not total:
                raise ValueError("Positive branch has no measurable BSM residence time.")
            edges["|".join(key)] = [min(1., t/total) for t in self.occupied[key]] if length else None
        return dict(areas=self.areas, samples=samples, edges=edges)


def read_occupancy(projects, project, source_id, bsm_id, tree, runner, progress):
    from infrastructure.regional_assembly.history_reader import _RReader, _RustReader
    from infrastructure.regional_assembly.r_stratified import bsm_context, load_stratified_pool
    if bsm_id not in {item.object_id for item in linked_histories(project, source_id)}:
        raise ValueError("These histories do not belong to this reconstruction.")
    ctx = bsm_context(projects, project, bsm_id)
    AnalysisLinkService.compatible(AnalysisLinkService.tree_graph(tree), ctx.graph)
    cache = Path(project.root_path) / "cache"
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="branch-residence-", dir=str(cache)) as tmp:
        out = Path(tmp)
        reader = (_RustReader(ctx, out) if ctx.backend == "biogeo-rs" else
                  _RReader(ctx, projects, project, out, runner.resolve_rscript_path(), runner.resolve_site_library_path()))
        areas = reader.areas
        if any(bits < 0 or bits >= 1 << len(areas) for bits in reader.states.values()):
            raise ValueError("BSM range contains an unknown area.")
        residence = Residence(ctx.graph, areas)
        count = len(reader.sample_ids)
        if hasattr(ctx, "stratified_signatures"):
            source = dict(clade="", group="", ma_per_unit=1., area_mapping={a:a for a in areas})
            load_stratified_pool(ctx, reader, source, progress, residence.add)
        else:
            members = {bits: [a for i, a in enumerate(areas) if bits & (1 << i)]
                       for bits in reader.states.values()}
            n = 0
            for n, (_, history) in enumerate(reader.histories(), 1):
                for key, intervals in history["intervals"].items():
                    for row in intervals:
                        residence.add(key, row["older"]-row["younger"], members[row["state"]])
                progress(n, count)
            if n != count:
                raise ValueError("Incomplete BSM history set.")
        data = residence.finish(count)
        data["refit"] = ctx.item.metadata.get("source_usage") == "configuration_and_inputs_refit_before_bsm"
        return data
