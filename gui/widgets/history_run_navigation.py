"""Presentation-only grouping of saved biogeographic history runs."""
from collections import defaultdict


HISTORY_OUTPUTS = {"biogeo_rs_bsm", "bsm_event_set"}
SOURCE_OUTPUT = "biogeo_rs_sources"


def history_navigation(project, history_kinds):
    """Return (run id, parent run id, label) in explorer display order."""
    if not history_kinds:
        return []
    objects = {item.object_id: item for item in project.objects}
    runs = {run.run_id: run for run in project.runs}
    order = {key: i for i, key in enumerate(runs)}
    children = defaultdict(list)
    labels = {}

    def items(ids):
        return [objects[key] for key in ids if key in objects]

    def recency(key):
        run = runs[key]
        return (max(run.finished_at or "", run.started_at or ""), order[key])

    def tree_label(item):
        meta = item.metadata or {}
        index = meta.get("source_tree_index")
        source = objects.get(meta.get("source_tree_object_id"))
        suffix = " | selected tree %s" % index
        if source and index is not None and item.name.endswith(suffix):
            name = item.name[:-len(suffix)]
            return name if source.object_type == "tree" and index == 1 else "%s #%s" % (name, index)
        return item.name

    for key, kind in history_kinds.items():
        run = runs[key]
        inputs = items(run.input_object_ids)
        outputs = items(run.output_object_ids)
        config = dict(run.requested_config or {})
        config.update(run.effective_parameters or {})
        parent = None
        if kind == SOURCE_OUTPUT:
            refs = {item.object_id for item in inputs if item.object_type in HISTORY_OUTPUTS}
            outputs = [item for item in outputs if item.object_type == SOURCE_OUTPUT]
            refs.update((item.metadata or {}).get("source_bsm_object_id") for item in outputs)
            refs.update((params or {}).get("source_bsm_object_id")
                        for params in (run.requested_config, run.effective_parameters))
            refs.discard(None)
            refs.discard("")
            if len(refs) == 1:
                obj = objects.get(next(iter(refs)))
                if (obj and obj.object_type in HISTORY_OUTPUTS
                        and history_kinds.get(obj.generated_by_run_id) == "bsm_event_set"):
                    parent = obj.generated_by_run_id
            meta = outputs[0].metadata if outputs else {}
            mode = meta.get("allocation_mode") or config.get("allocation_mode")
            seed = config.get("source_seed", meta.get("source_seed"))
            label = {"probabilities": "Route probabilities", "sample": "Sampled sources"}.get(
                mode, "Source attribution")
            if mode == "sample" and seed is not None:
                label += " (seed %s)" % seed
            if parent is None:
                label += " (unlinked)"
        else:
            output = next((item for item in outputs if item.object_type in HISTORY_OUTPUTS), None)
            meta = output.metadata if output else {}
            fit_types = {"reconstruction_result", "model_comparison"}
            fit_ids = [item.object_id for item in inputs if item.object_type in fit_types]
            fit_ids.extend([meta.get("source_object_id"), meta.get("source_reconstruction_object_id")])
            tree_names = {item.object_id: tree_label(item) for item in inputs
                          if item.object_type in ("tree", "tree_set")}
            for fit in items(fit_ids):
                producer = runs.get(fit.generated_by_run_id)
                if producer and fit.object_type in fit_types:
                    tree_names.update({item.object_id: tree_label(item) for item in items(producer.input_object_ids)
                                       if item.object_type in ("tree", "tree_set")})
            model = meta.get("source_model") or config.get("source_model") or meta.get("source_model_name")
            if not model and run.method.startswith("BioGeoBEARS-") and run.method.endswith("-BSM"):
                model = run.method[len("BioGeoBEARS-"):-len("-BSM")]
            count = next((meta[k] for k in ("completed_samples", "nummaps") if meta.get(k) is not None), None)
            bsm = "Imported BSM" if run.method.lower().startswith("import") else "BSM"
            if count is not None:
                bsm += " (%s)" % count
            label = " · ".join(filter(None, [", ".join(tree_names.values()),
                                         model if isinstance(model, str) else "", bsm]))
        labels[key] = run.display_name or label
        children[parent].append(key)

    for siblings in children.values():
        duplicates = defaultdict(list)
        for key in siblings:
            duplicates[labels[key]].append(key)
        for group in duplicates.values():
            if len(group) > 1:
                stamps = defaultdict(list)
                for key in group:
                    stamps[(runs[key].started_at or "")[:16].replace("T", " ")].append(key)
                for stamp, keys in stamps.items():
                    for i, key in enumerate(sorted(keys, key=order.get), 1):
                        if stamp:
                            labels[key] += " | " + stamp
                        if len(keys) > 1:
                            labels[key] += " #%d" % i

    def latest_activity(key):
        return max(recency(member) for member in [key, *children.get(key, ())])

    rows = []
    for key in sorted(children[None], key=latest_activity, reverse=True):
        rows.append((key, None, labels[key]))
        for child in sorted(children.get(key, ()), key=recency, reverse=True):
            rows.append((child, key, labels[child]))
    return rows
