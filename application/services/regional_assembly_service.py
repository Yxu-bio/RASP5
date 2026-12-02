"""Independent, persistent regional assembly runs in the existing project system."""
import csv
import hashlib
import json
import math
import shutil
from dataclasses import asdict
from pathlib import Path

from application.services.regional_assembly_statistics import dated_curves, summarize_joint, summarize_ensemble
from domain.models.regional_assembly_config import KINDS, RegionalAssemblyConfig, present_day_tolerance
from infrastructure.task_cancellation import check_cancelled


EVENT_COLUMNS = ("event_id", "clade", "group", "event_kind", "region", "age_ma", "lower_ma", "upper_ma")
SUMMARY_COLUMNS = ("group", "region", "younger_ma", "older_ma", "metric", "median", "low", "high", "available")


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            check_cancelled()
            value.update(block)
    return value.hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def read_json(path, expected_sha256=None):
    def invalid(value):
        raise ValueError("Non-finite saved regional value: " + value)
    if not expected_sha256:
        return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=invalid)
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256.lower():
        raise ValueError("Saved regional result differs from the registered project file: " + Path(path).name)
    return json.loads(data, parse_constant=invalid)


def present_day_pools(pools, sources):
    """Extend explicitly selected near-present tips only; retain raw normalized events."""
    adjusted, audit = [], []
    for pool, source in zip(pools, sources):
        tolerance = present_day_tolerance(source)
        if not tolerance:
            adjusted.append(pool)
            continue
        histories, tips = {}, None
        for sample, events in pool["histories"].items():
            check_cancelled()
            selected = sorted((e["id"], e["age"]) for e in events
                              if e["kind"] == "termination" and 0 < e["age"] <= tolerance)
            if tips is not None and tips != selected:
                raise ValueError("Near-present tip identities or ages differ across histories of one tree.")
            tips = selected
            ids = {name for name, age in selected}
            histories[sample] = [e for e in events if not (e["kind"] == "termination" and e["id"] in ids)]
        adjusted.append(dict(pool, histories=histories))
        audit.append(dict(object_id=source["object_id"], clade=source["clade"],
                          tolerance_ma=tolerance, tips=[dict(id=name, original_age_ma=age) for name, age in (tips or [])]))
    return adjusted, audit


def read_events(path):
    result, seen, definitions = [], set(), {}
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(EVENT_COLUMNS):
            raise ValueError("Dated-event CSV columns must be: " + ",".join(EVENT_COLUMNS))
        for row in reader:
            line = reader.line_num
            check_cancelled()
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed dated-event CSV at line %s." % line)
            row = {k: v.strip() for k, v in row.items()}
            key = (row["event_id"], row["region"], row["event_kind"])
            if not row["event_id"] or not row["region"] or key in seen or row["event_kind"] not in KINDS:
                raise ValueError("Missing/duplicate event or unknown event kind at line %s." % line)
            seen.add(key)
            for k in ("age_ma", "lower_ma", "upper_ma"):
                if k == "age_ma" and not row[k]:
                    row[k] = None
                    continue
                try:
                    row[k] = float(row[k])
                except ValueError:
                    raise ValueError("Invalid %s at line %s." % (k, line))
                if not math.isfinite(row[k]) or row[k] < 0:
                    raise ValueError("%s at line %s must be a finite, non-negative Ma value." % (k, line))
            if row["lower_ma"] > row["upper_ma"] or (row["age_ma"] is not None and not row["lower_ma"] <= row["age_ma"] <= row["upper_ma"]):
                raise ValueError("Age must lie inside its interval at line %s." % line)
            definition = tuple(row[k] for k in ("clade", "group", "age_ma", "lower_ma", "upper_ma"))
            if row["event_id"] in definitions and definitions[row["event_id"]] != definition:
                raise ValueError("Event %s at line %s has inconsistent clade, group or ages across regional roles. "
                                 "Use one globally unique ID for each original event." % (row["event_id"], line))
            definitions[row["event_id"]] = definition
            result.append(row)
            if len(result) > 100000:
                raise ValueError("More than 100000 regional event records.")
    if not result:
        raise ValueError("The dated-event CSV contains no events.")
    return result


class RegionalAssemblyService:
    FORMAT = "rasp5_regional_assembly"
    VERSION = 2
    COMPANIONS = ("request.json", "normalized-input.json", "summary.csv", "joint-histories.csv", "history-pairings.csv")

    @staticmethod
    def pairing(mode, version):
        if mode != "histories":
            return "not_applicable"
        return "uniform_without_replacement_per_clade" if version == 1 else "balanced_weighted_pools_without_replacement_v1"

    @classmethod
    def companions(cls, mode, version):
        return cls.COMPANIONS + (("events.csv",) if mode == "dated_events" else ()) + (
            ("pool-allocations.csv",) if mode == "histories" and version == 2 else ())

    @staticmethod
    def request(config, version):
        return dict(format="rasp5_regional_assembly_request_v%s" % version, **asdict(config))

    def __init__(self, projects, rscript_resolver=None, site_library_resolver=None):
        self.projects = projects
        self.rscript_resolver, self.site_library_resolver = rscript_resolver, site_library_resolver

    @staticmethod
    def calculate(config, normalized, progress=None, version=2):
        if config.mode == "dated_events":
            events = normalized["events"]
            oldest = config.max_age or max(e["upper_ma"] for e in events) + config.bin_width
            return dated_curves(events, config.bin_width, oldest, config.smoothing_bins)
        pools = [dict(p, histories={int(k): v for k, v in p["histories"].items()}) for p in normalized["pools"]]
        if len(pools) != len(config.sources):
            raise ValueError("Saved input pools and selected source settings disagree.")
        if version == 1 and any(present_day_tolerance(s) for s in config.sources):
            raise ValueError("Legacy regional results do not define present-day tolerance.")
        pools, adjustments = present_day_pools(pools, config.sources)
        oldest = config.max_age or max(p["oldest"] for p in pools)
        if version == 1:
            return summarize_joint(pools, config.regions, config.bin_width, oldest, config.replicates, config.seed, progress)
        result = summarize_ensemble(pools, config.regions, config.bin_width, oldest, config.replicates, config.seed, progress)
        if adjustments:
            result["present_day_adjustments"] = adjustments
        return result

    def analyze(self, project, config, directory, progress_callback=None):
        config.validate()
        output = Path(directory)
        output.mkdir(parents=True, exist_ok=True)
        if (output / "request.json").exists():
            raise ValueError("Use a new directory for a regional assembly run.")
        progress = progress_callback or (lambda *args: None)
        write_json(output / "request.json", self.request(config, self.VERSION))
        progress(0, 100, "Reading regional assembly inputs...")
        warnings, inputs = [], []
        if config.mode == "dated_events":
            original = Path(config.event_file)
            before = digest(original)
            copied = output / "events.csv"
            shutil.copy2(str(original), str(copied))
            if digest(copied) != before or digest(original) != before:
                raise ValueError("The event file changed while it was copied.")
            events = read_events(copied)
            normalized = dict(events=events)
            inputs.append(dict(path=str(original), sha256=before, role="dated_events"))
            warnings.append("Interval support counts possible timing overlap, not a probability density or a dispersal rate. No bootstrap or significance test.")
            if any(not e["clade"] for e in events):
                warnings.append("Some events have no original clade identifier. Taxonomic groups are labels, not independent phylogenetic replicates.")
            missing = len({e["event_id"] for e in events if e["age_ma"] is None})
            if missing:
                warnings.append("%s original events have no usable central age. They contribute to interval support only; central-age counts are incomplete." % missing)
            if any(e["event_kind"] == "unresolved" for e in events):
                warnings.append("Unresolved records are shown separately, not silently counted as immigration or emigration.")
        else:
            from infrastructure.regional_assembly.history_reader import load_pool
            from infrastructure.regional_assembly.r_stratified import bsm_context
            pools, clade_taxa, used_roots = [], {}, set()
            total_events = 0
            for index, source in enumerate(config.sources):
                from domain.services.tree_branch_scale import input_tree_units, check_regional_units
                check_regional_units(input_tree_units(project, project.object_by_id(source["object_id"]), effective=True),
                                     source["ma_per_unit"])
                context = bsm_context(self.projects, project, source["object_id"])
                identity = self.projects.resolve_object_path(project, context.item).resolve()
                taxa = set(context.graph.clades[context.graph.root])
                if identity in used_roots:
                    raise ValueError("The same BSM is selected twice. Do not count it again with a different source-allocation result.")
                if source["clade"] in clade_taxa and clade_taxa[source["clade"]] != taxa:
                    raise ValueError("All trees of one clade must have exactly the same taxa: " + source["clade"])
                if any(taxa.intersection(others) for name, others in clade_taxa.items() if name != source["clade"]):
                    raise ValueError("Different clades overlap in sampled taxa. Alternative trees belong to the same clade, not separate clades.")
                used_roots.add(identity)
                clade_taxa[source["clade"]] = taxa
                paths = list(context.paths)
                if context.backend == "biogeo-rs":
                    paths += list(context.reader.root.rglob("*.tsv"))
                else:
                    root = self.projects.resolve_relative_path(project, context.item.metadata["bsm_directory"])
                    paths += [root / n for n in ("BSM_inputs_file.Rdata", "bsm_summary.json", "bsm_ana_events.csv", "bsm_clado_events.csv")]
                paths = sorted(set(p.resolve() for p in paths))
                before = {p: digest(p) for p in paths}
                pool = load_pool(self.projects, project, source, output / ("clade-%03d" % index),
                    self.rscript_resolver() if context.backend != "biogeo-rs" and self.rscript_resolver else None,
                    self.site_library_resolver() if context.backend != "biogeo-rs" and self.site_library_resolver else None,
                    lambda done, total: progress(int(65*(index+done/float(total))/len(config.sources)), 100, "Reading " + source["clade"]))
                if before != {p: digest(p) for p in paths}:
                    raise ValueError("A saved geographic input changed during regional assembly.")
                for path, sha in before.items():
                    inputs.append(dict(path=path.relative_to(Path(project.root_path).resolve()).as_posix(), sha256=sha, role=source["clade"]))
                pool.pop("paths")
                pool.update(object_id=source["object_id"], weight=source.get("weight", 1.),
                            name=project.object_by_id(source["object_id"]).name)
                total_events += sum(len(events) for events in pool["histories"].values())
                if total_events > 1000000:
                    raise ValueError("More than one million normalized events across the selected pools. Select smaller saved history pools.")
                terminations = [e["age"] for e in next(iter(pool["histories"].values())) if e["kind"] == "termination"]
                if terminations:
                    warnings.append("%s: raw branch lengths place %s tips before 0 Ma (ages %.8g-%.8g Ma). Without an explicit present-day tolerance these terminate observation at their recorded ages. Check whether this reflects dated older tips or tree precision." % (
                        source["clade"], len(terminations), min(terminations), max(terminations)))
                if present_day_tolerance(source):
                    warnings.append("%s: explicit present-day tolerance %.8g Ma; tips ending within this tolerance remain resident to 0 Ma in regional summaries. Original trees and normalized events are unchanged; adjusted tips are recorded in present_day_adjustments. Do not use this option for genuinely older tips within the tolerance." % (source["clade"], present_day_tolerance(source)))
                pools.append(pool)
            normalized = dict(pools=pools)
            warnings.append("5%-95% bands describe saved model-conditioned histories, not independent studies or sampling-corrected diversification parameters.")
            warnings.append("One history per clade enters each joint replicate. Alternative trees share a clade's contribution; root occupancy is not immigration and older tips terminate observation rather than implying extinction.")
            warnings.append("Pool weights are explicit relative weights, not inferred model support. Histories are sampled without replacement inside each pool; realized allocations are recorded.")
        write_json(output / "normalized-input.json", normalized)
        result = self.calculate(config, normalized, lambda done, total: progress(65+int(25*done/total), 100, "Combining one history per clade..."))
        result.update(format=self.FORMAT, version=self.VERSION, status="completed", config=asdict(config),
            semantics="regional_assembly_v2", inputs=inputs, warnings=warnings, time_unit="Ma",
            history_pairing=self.pairing(config.mode, self.VERSION))
        if config.mode == "histories" and any(r["unresolved"] > 0 for r in result["joint_rows"]):
            result["warnings"].append("Some outgoing routes are undetermined. Emigration is the known contribution; its per-lineage rate is unavailable in affected bins.")
        tables = [("summary.csv", result["summary"], SUMMARY_COLUMNS),
                ("joint-histories.csv", result["joint_rows"], tuple(result["joint_rows"][0]) if result["joint_rows"] else ("replicate",)),
                ("history-pairings.csv", result["pairings"], ("replicate", "clade", "pool_object_id", "sample"))]
        if config.mode == "histories":
            allocations = result["pool_allocations"]
            tables.append(("pool-allocations.csv", allocations, tuple(allocations[0])))
        for name, records, fields in tables:
            with (output / name).open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                for row in records:
                    check_cancelled()
                    writer.writerow({k: "NA" if v is None else v for k, v in row.items()})
        files = self.companions(config.mode, self.VERSION)
        result["files"] = [dict(path=n, sha256=digest(output/n)) for n in files]
        pending = output / "regional-assembly.pending.json"
        write_json(pending, result)
        progress(95, 100, "Checking saved regional assembly...")
        self.read(pending)
        check_cancelled()
        path = output / "regional-assembly.json"
        pending.replace(str(path))
        progress(100, 100, "Regional assembly saved")
        return path

    @classmethod
    def read(cls, path, *, registered_sha256=None, progress=None):
        """Replay unregistered results; browse registered, byte-identical outputs without reanalysis."""
        path = Path(path)
        result = read_json(path, registered_sha256)
        version = result.get("version")
        if type(version) is not int or version not in (1, 2) or (result.get("format"), result.get("status"), result.get("semantics"), result.get("time_unit")) != (
                cls.FORMAT, "completed", "regional_assembly_v%s" % version, "Ma"):
            raise ValueError("Unknown or incomplete regional assembly result.")
        config = RegionalAssemblyConfig(**result["config"])
        config.validate()
        if version == 1 and any("weight" in source for source in config.sources):
            raise ValueError("Legacy regional results do not define weighted history pools.")
        if result.get("history_pairing") != cls.pairing(config.mode, version):
            raise ValueError("Unknown regional history pairing semantics.")
        names = cls.companions(config.mode, version)
        files = result["files"]
        if len(files) != len(names) or {f["path"] for f in files} != set(names):
            raise ValueError("Incomplete regional assembly manifest.")
        for i, entry in enumerate(files):
            if progress:
                progress(i+1, len(files)+2, "Checking saved file: " + entry["path"])
            target = (path.parent / entry["path"]).resolve()
            if target.parent != path.parent.resolve() or digest(target) != entry["sha256"]:
                raise ValueError("Regional companion file is missing or changed: " + entry["path"])
        if read_json(path.parent / "request.json") != cls.request(config, version):
            raise ValueError("Regional assembly settings disagree with the saved request.")
        if registered_sha256:
            # The project pins this result, which in turn pins every audited companion.
            return result
        normalized = read_json(path.parent / "normalized-input.json")
        if config.mode == "dated_events" and normalized != dict(events=read_events(path.parent / "events.csv")):
            raise ValueError("Normalized events disagree with the saved input CSV.")
        if config.mode == "histories" and version == 2:
            pools = normalized["pools"]
            if len(pools) != len(config.sources):
                raise ValueError("Saved input pools and selected source settings disagree.")
            for source, pool in zip(config.sources, pools):
                if any(pool[k] != source[k] for k in ("object_id", "clade", "group")) or pool["weight"] != source.get("weight", 1.):
                    raise ValueError("Saved pool identity or weight differs from the request.")
        expected = cls.calculate(config, normalized, version=version)
        keys = ("summary", "joint_rows", "pairings") + (("pool_allocations",) if config.mode == "histories" and version == 2 else ())
        if any(result[k] != expected[k] for k in keys):
            raise ValueError("Saved regional statistics disagree with their normalized inputs.")
        if result.get("present_day_adjustments") != expected.get("present_day_adjustments"):
            raise ValueError("Saved present-day adjustments disagree with the request and original tip ages.")
        return result

    @staticmethod
    def tables(result):
        from application.services.result_table_service import ResultTableService
        fields = ["replicate", "clade"] + (["pool_object_id"] if result["version"] == 2 else []) + ["sample"]
        tables = [ResultTableService.table("Regional time series", SUMMARY_COLUMNS,
                [[r[k] for k in SUMMARY_COLUMNS] for r in result["summary"]], "Time in Ma; NA means unavailable, not zero."),
                ResultTableService.table("History pairing", fields, [[r[k] for k in fields] for r in result["pairings"]])]
        if "pool_allocations" in result:
            fields = list(result["pool_allocations"][0])
            tables.append(ResultTableService.table("Tree / history-pool allocation", fields,
                [[r[k] for k in fields] for r in result["pool_allocations"]], "One selected history per clade and replicate; alternative trees are not added as extra clades."))
        warning_summary = ""
        if "present_day_adjustments" in result:
            fields = ("clade", "pool_object_id", "tolerance_ma", "tip_id", "original_age_ma")
            rows = [[pool["clade"], pool["object_id"], pool["tolerance_ma"], tip["id"], tip["original_age_ma"]]
                    for pool in result["present_day_adjustments"] for tip in pool["tips"]]
            tables.append(ResultTableService.table("Present-day tip adjustments", fields, rows,
                "Explicit regional-summary setting only. Original tree, fit and normalized history ages are retained; tips outside the tolerance still terminate observation."))
            if rows:
                warning_summary = "{:,} tip-age adjustments at 0 Ma".format(len(rows))
        return dict(caption="Regional Assembly | " + ("Joint histories" if result["config"]["mode"] == "histories" else "Dated events"),
            warnings=result["warnings"], warning_summary=warning_summary, tables=tables)
