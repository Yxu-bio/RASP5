"""Verified links between saved BSM events and single-tree trait reconstructions.

No histories, likelihoods or trait estimates are calculated here. Clades are
matched by their complete descendant sets, never by display node numbers.
"""
import csv
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from application.services.trait_result_snapshot_service import TraitResultSnapshotService
from infrastructure.tree.tree_reader import TreeReader
from infrastructure.process_launch import no_console_creationflags
from infrastructure.task_cancellation import cancellable_run, check_cancelled


class AnalysisLinkService:
    FORMAT = "rasp5_analysis_link"
    VERSION = 1
    TIME_BASIS = "tree_units_before_most_distant_tip"
    NOTE = ("Event-associated descendants, not continuous residence in the target area. "
            "This is a workflow link, not a test of association or a dispersal-rate estimate.")

    def __init__(self, project_service):
        self.projects = project_service

    @staticmethod
    def _close(a, b):
        return math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-12)

    @classmethod
    def graph(cls, records, edges):
        """Validate an explicit rooted graph, retaining engine IDs separately."""
        nodes = {str(row["id"]): dict(row) for row in records}
        if not nodes or len(nodes) != len(records):
            raise ValueError("The effective tree has missing or duplicate node IDs.")
        children, parent, edge_map = {key: [] for key in nodes}, {}, {}
        for row in edges:
            key, source, target = (str(row[field]) for field in ("id", "parent", "child"))
            length = float(row["length"])
            if (key in edge_map or target in parent or source not in nodes or target not in nodes
                    or source == target or not math.isfinite(length) or length < 0):
                raise ValueError("The effective tree contains an invalid or duplicated branch.")
            edge_map[key] = target
            parent[target] = source
            children[source].append(target)
            nodes[target]["length"] = length
        roots = set(nodes) - set(parent)
        if len(roots) != 1:
            raise ValueError("The effective tree must have exactly one root.")
        root = next(iter(roots))
        order, stack, seen, distance = [], [root], set(), {root: 0.0}
        while stack:
            key = stack.pop()
            if key in seen:
                raise ValueError("The effective tree contains a cycle.")
            seen.add(key)
            order.append(key)
            for child in children[key]:
                distance[child] = distance[key] + nodes[child]["length"]
                stack.append(child)
        if seen != set(nodes):
            raise ValueError("The effective tree contains disconnected nodes.")
        height = max(distance[key] for key in nodes if not children[key])
        clades, by_clade, labels = {}, {}, set()
        for key in reversed(order):
            if not children[key]:
                label = str(nodes[key]["label"])
                if not label or label != label.strip() or "|" in label or label in labels:
                    raise ValueError("Taxon names must be unique, non-empty and unambiguous for tree selection.")
                labels.add(label)
                taxa = (label,)
            else:
                taxa = tuple(sorted(name for child in children[key] for name in clades[child]))
            if taxa in by_clade:
                raise ValueError("Unary/direct-ancestor nodes need an explicit GUI mapping; linking is unavailable.")
            clades[key], by_clade[taxa] = taxa, key
            age = height - distance[key]
            if "age" in nodes[key] and not cls._close(float(nodes[key]["age"]), age):
                raise ValueError("Recorded node ages and branch lengths use different time coordinates.")
            nodes[key]["age"] = age
        if len(labels) < 2 or height <= 0:
            raise ValueError("A linked tree requires at least two taxa and a positive time span.")
        signature = [dict(taxa=list(taxa), parent=list(clades[parent[key]]) if key in parent else None,
                          length=nodes[key].get("length", 0.0), age=nodes[key]["age"])
                     for taxa, key in sorted(by_clade.items())]
        fingerprint = hashlib.sha256(json.dumps(signature, sort_keys=True).encode("utf-8")).hexdigest()
        return SimpleNamespace(nodes=nodes, edges=edge_map, clades=clades, by_clade=by_clade,
                               parent=parent, root=root, height=height, fingerprint=fingerprint)

    @classmethod
    def tree_graph(cls, tree):
        node_list = list(tree.traverse("preorder"))
        ids = {node: str(i) for i, node in enumerate(node_list)}
        records = [dict(id=ids[node], label=str(node.name)) for node in node_list]
        edges = [dict(id=ids[node], parent=ids[node.up], child=ids[node], length=float(node.dist))
                 for node in node_list if node.up is not None]
        return cls.graph(records, edges)

    @classmethod
    def r_bsm_graph(cls, records, edges):
        # BioGeoBEARS::prt rounds time_bp to seven decimals, not edge.length.
        graph = cls.graph(records, edges)
        for node in graph.nodes.values():
            native = float(node["native_age"])
            age = node["age"]
            # R and Python can choose opposite neighbors at a binary half-way
            # value. Validate the decimal grid and half-quantum error instead.
            roundoff = 4 * sys.float_info.epsilon * max(1., abs(native), abs(age))
            rounded = (math.isfinite(native)
                       and abs(native - round(native, 7)) <= roundoff
                       and abs(native - age) <= 0.5e-7 + roundoff)
            if not (cls._close(native, age) or rounded):
                raise ValueError("R BSM node ages disagree with branch lengths beyond prt's seven-decimal rounding.")
        return graph

    @classmethod
    def r_event_elapsed(cls, row, node):
        required = ("event_time", "abs_event_time", "time_bp", "brlen")
        if any(key not in row for key in required):
            raise ValueError("R BSM lacks recorded branch-relative event time.")
        elapsed, absolute, native_age, length = (float(row[key]) for key in required)
        if (not all(math.isfinite(v) for v in (elapsed, absolute, native_age, length))
                or not 0 <= elapsed <= node["length"]
                or not cls._close(length, node["length"])
                or not cls._close(native_age, node["native_age"])
                or not cls._close(absolute, native_age + length - elapsed)):
            raise ValueError("R BSM absolute and branch-relative event times disagree.")
        return elapsed

    @classmethod
    def compatible(cls, left, right):
        if left.clades[left.root] != right.clades[right.root]:
            raise ValueError("Different taxon sets. No taxa will be silently dropped or intersected.")
        if set(left.by_clade) != set(right.by_clade):
            raise ValueError("Different rooted topology. Exact clades are required; MRCA substitution is disabled.")
        for taxa, a in left.by_clade.items():
            b = right.by_clade[taxa]
            if not cls._close(left.nodes[a].get("length", 0), right.nodes[b].get("length", 0)):
                raise ValueError("Different branch lengths at %s. Scaled or rounded trees cannot share a time window."
                                 % ", ".join(taxa[:3]))
        return True

    @staticmethod
    def read_tree(path):
        from ete3 import Tree
        return Tree(TreeReader().read_tree(str(path)), format=1)

    def _required(self, project, object_id, kinds):
        item = project.object_by_id(object_id)
        if item is None or item.object_type not in kinds:
            raise ValueError("The linked project object is missing or has the wrong type: %s" % object_id)
        path = self.projects.verify_object_path(project, item)
        run = project.run_by_id(item.generated_by_run_id)
        if run is None or run.status != "completed":
            raise ValueError("Only completed, saved analyses can be linked.")
        return item, path, run

    def bsm(self, project, object_id):
        item, path, run = self._required(project, object_id, ("bsm_event_set", "biogeo_rs_bsm", "biogeo_rs_sources"))
        paths = [path]
        inputs = [object_id]
        source_root, reader = None, None
        if item.object_type == "biogeo_rs_sources":
            source_root = path.parent
            paths += [p for p in source_root.rglob("*.tsv") if p.is_file()]
            actual = str(item.metadata.get("source_bsm_object_id", ""))
            item, path, run = self._required(project, actual, ("biogeo_rs_bsm",))
            paths.append(path)
            inputs.append(actual)
        if item.object_type == "biogeo_rs_bsm":
            from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader, _decode
            from infrastructure.biogeo_rs.cli import BiogeoCLI
            reader = BiogeoRSBSMReader(path.parent, BiogeoCLI.current().executable.parent / "schemas")
            if reader.version != 3 or reader.metadata.get("output_level") not in ("full", "compact"):
                raise ValueError("biogeo-rs linking requires BSM v3 full/compact histories with recorded node ages.")
            records = [dict(id=row["node"], label=_decode(row["label"]), age=float(row["age"]))
                       for row in reader.iter_rows("nodes.tsv")]
            edges = [dict(id=row["edge"], parent=row["parent"], child=row["child"], length=row["length"])
                     for row in reader.iter_rows("edges.tsv")]
            paths += [path.parent / name for name in ("nodes.tsv", "edges.tsv", "areas.tsv", "states.tsv", "periods.tsv")]
            paths += [directory / name for directory in reader._sample_directories()
                      for name in ("anagenetic_events.tsv", "cladogenetic_splits.tsv")]
            if (path.parent / "manifest.tsv").is_file():
                paths.append(path.parent / "manifest.tsv")
            backend = "biogeo-rs"
        else:
            directory = self.projects.resolve_relative_path(project, item.metadata["bsm_directory"])
            clado = directory / "bsm_clado_events.csv"
            # Every row in this table is a branch endpoint, including branches
            # with no anagenetic events. Only one complete history is needed.
            records, edges, first_sample = [], [], None
            with clado.open(encoding="utf-8-sig", newline="") as stream:
                table = csv.DictReader(stream)
                required = {"sample_id", "node", "label", "time_bp", "node.type", "parent_br", "ancestor", "edge.length"}
                if not required.issubset(table.fieldnames or []):
                    raise ValueError("BioGeoBEARS R BSM lacks the full branch endpoint table required for an exact tree link.")
                for row in table:
                    if first_sample is None:
                        first_sample = row["sample_id"]
                    if row["sample_id"] != first_sample:
                        break
                    records.append(dict(id=row["node"], label=row["label"], native_age=float(row["time_bp"])))
                    if row["node.type"] != "root":
                        edges.append(dict(id=row["parent_br"], parent=row["ancestor"], child=row["node"],
                                          length=row["edge.length"]))
            paths += [clado, directory / "bsm_ana_events.csv"]
            backend = "BioGeoBEARS R"
        graph = self.r_bsm_graph(records, edges) if backend == "BioGeoBEARS R" else self.graph(records, edges)
        return SimpleNamespace(item=item, object_id=object_id, input_ids=inputs, graph=graph,
                               paths=paths, backend=backend, reader=reader, source_root=source_root)

    def trait(self, project, object_id):
        item, path, run = self._required(project, object_id, ("trait_result",))
        if run.method not in ("phytools", "ape", "BayesTraits"):
            raise ValueError("Branch-level linking currently requires a single-tree trait result, not a tree-set summary.")
        trees = [project.object_by_id(key) for key in run.input_object_ids]
        trees = [obj for obj in trees if obj is not None and obj.object_type == "tree"]
        if len(trees) != 1:
            raise ValueError("The trait result must record exactly one reference tree.")
        reference_path = self.projects.verify_object_path(project, trees[0])
        tree = self.read_tree(reference_path)
        result = TraitResultSnapshotService().read(path, tree, project.root_path)
        if not getattr(result, "node_results", {}) or getattr(result, "input_tree_count", 1) != 1:
            raise ValueError("This result has no single-tree ancestral estimates. Model-fit statistics cannot be linked as a reconstruction.")
        paths = [path, reference_path]
        if run.method in ("phytools", "ape"):
            native = Path(result.model_statistics["tree_path"])
            self.projects.relative_path(project, native)
            effective_tree = self.read_tree(native)
            paths.append(native)
        else:
            analysis_log = Path(result.model_statistics["analysis_log_path"])
            self.projects.relative_path(project, analysis_log)
            manifest_path = analysis_log.parent / "bayestraits_manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            native = manifest_path.parent / "trait.trees"
            effective_tree = self.read_tree(native)
            mapping = dict(zip(manifest["taxon_ids"], manifest["taxon_names"]))
            if manifest["tree_count"] != 1 or len(mapping) != len(manifest["taxon_ids"]):
                raise ValueError("BayesTraits has no unambiguous single-tree taxon map.")
            for leaf in effective_tree.iter_leaves():
                if leaf.name not in mapping:
                    raise ValueError("BayesTraits effective tree has an unmapped taxon: %s" % leaf.name)
                leaf.name = mapping[leaf.name]
            paths += [manifest_path, native]
        graph = self.tree_graph(effective_tree)
        self.compatible(graph, self.tree_graph(tree))
        return SimpleNamespace(item=item, graph=graph, result=result, paths=paths)

    def event(self, bsm, row):
        raw = None
        if not isinstance(row, dict):
            raw = dict(row.raw)
            scope = row.event_scope
            node = raw.get("nodenum_at_top_of_branch") if scope == "anagenetic" else row.node
            event = dict(scope=scope, node_id=str(node or ""), edge=str(row.branch), age=row.time,
                         sample=str(row.sample_id), event_kind=row.event_type,
                         source_range=row.source_range, target_range=row.target_range)
        else:
            event = dict(row)
        graph = bsm.graph
        if event["scope"] == "anagenetic":
            key = graph.edges.get(str(event["edge"]))
            if bsm.backend == "BioGeoBEARS R" and key != event["node_id"]:
                raise ValueError("The R event's branch and child-node identifiers disagree.")
            basis = "branch_descendants"
        elif event["scope"] == "cladogenetic":
            key = str(event.get("node_id", ""))
            basis = "split_node_descendants"
        else:
            raise ValueError("Unsupported event scope.")
        if key not in graph.nodes:
            raise ValueError("The event has no exact effective-tree node mapping.")
        age = float(event["age"])
        young = graph.nodes[key]["age"]
        old = graph.nodes[graph.parent[key]]["age"] if basis == "branch_descendants" else young
        if bsm.backend == "BioGeoBEARS R" and raw is not None:
            if basis == "branch_descendants":
                age = old - self.r_event_elapsed(raw, graph.nodes[key])
            else:
                if not self._close(age, graph.nodes[key]["native_age"]):
                    raise ValueError("R BSM split time disagrees with its recorded node age.")
                age = young
        if not math.isfinite(age) or (age < young and not self._close(age, young)) or (age > old and not self._close(age, old)):
            raise ValueError("The event time lies outside its recorded branch or split node.")
        event.update(taxa=list(graph.clades[key]), selection_basis=basis, age=age)
        return event

    def build(self, project, bsm_id, trait_id, event, low, high):
        bsm, trait = self.bsm(project, bsm_id), self.trait(project, trait_id)
        self.compatible(bsm.graph, trait.graph)
        event = self.event(bsm, event)
        low, high = float(low), float(high)
        if not all(math.isfinite(x) for x in (low, high)) or not 0 <= low < high <= bsm.graph.height:
            raise ValueError("Use a non-empty time window within the effective tree, measured in tree units.")
        if not low <= event["age"] <= high:
            raise ValueError("The selected event is outside the shared time window.")
        for entry in bsm.item.metadata.get("source_file_manifest", []):
            self._verify_file(project, entry)
        self._validate_event_source(bsm, event)
        return dict(format=self.FORMAT, version=self.VERSION, bsm_object_id=bsm_id, trait_object_id=trait_id,
                    input_ids=list(dict.fromkeys(bsm.input_ids + [trait_id])), event=event,
                    time_basis=self.TIME_BASIS, youngest=low, oldest=high,
                    bsm_tree_sha256=bsm.graph.fingerprint, trait_tree_sha256=trait.graph.fingerprint,
                    backend=bsm.backend, note=self.NOTE,
                    source_files=self._manifest(project, bsm.paths + trait.paths))

    def _validate_event_source(self, bsm, event):
        """A cached GUI row is not evidence that the history still contains it."""
        if bsm.reader is not None:
            from infrastructure.biogeo_rs.cli import BiogeoCLI, read_key_values
            completed = cancellable_run([
                str(BiogeoCLI.current().executable), "--error-format", "tsv", "bsm-inspect",
                "--bsm-result", str(bsm.reader.root), "--deep"], stdin=subprocess.DEVNULL,
                capture_output=True, creationflags=no_console_creationflags())
            check_cancelled()
            if completed.returncode:
                raise RuntimeError("biogeo-rs history inspection failed: %s" %
                                   completed.stderr.decode("utf-8", errors="replace")[-1200:])
            inspected = read_key_values(completed.stdout.decode("utf-8"), "biogeo-bsm-inspection-v1")
            if (inspected.get("status") != "valid" or inspected.get("validation") != "deep"
                    or inspected.get("run_status") != "complete"):
                raise ValueError("biogeo-rs histories did not pass complete deep validation.")
            selected = event
            if bsm.source_root is not None:
                from infrastructure.biogeo_rs.sources import BiogeoRSSourceReader
                sources = BiogeoRSSourceReader(bsm.source_root, bsm.reader)
                found = False
                # Consume the complete iterator so chunk and aggregate validation
                # cannot be skipped after finding the selected source row.
                for row in sources.event_rows(None):
                    check_cancelled()
                    if self.event(bsm, row) == event:
                        found = True
                if not found:
                    raise ValueError("The selected event is no longer present in the source-allocation result.")
            found = False
            for row in bsm.reader.event_rows(event["scope"]):
                check_cancelled()
                actual = self.event(bsm, row)
                if bsm.source_root is None:
                    matches = actual == selected
                else:
                    location = "edge" if event["scope"] == "anagenetic" else "node_id"
                    fields = ("sample", "scope", "event_kind", location, "taxa")
                    matches = (all(actual[key] == selected[key] for key in fields)
                               and self._close(actual["age"], selected["age"]))
                if matches:
                    found = True
                    break
        else:
            from infrastructure.biogeobears.biogeobears_bsm_event_parser import BioGeoBEARSBSMEventParser
            parser = BioGeoBEARSBSMEventParser()
            name = "bsm_ana_events.csv" if event["scope"] == "anagenetic" else "bsm_clado_events.csv"
            path = next(path for path in bsm.paths if path.name == name)
            found = False
            with path.open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    check_cancelled()
                    parsed = parser._row_to_event(event["scope"], row)
                    if parsed is not None:
                        actual = self.event(bsm, parsed)
                        # Existing v1 links saved the parser's native time. Only
                        # accept that exact source value, not approximate events.
                        legacy = dict(actual, age=float(parsed.time))
                        if actual == event or legacy == event:
                            found = True
                            break
        if not found:
            raise ValueError("The selected event is no longer present in the original stochastic histories. Refresh the event table.")

    @staticmethod
    def _sha256(path):
        digest = hashlib.sha256()
        with Path(path).open("rb") as stream:
            while True:
                check_cancelled()
                block = stream.read(1024 * 1024)
                if not block:
                    return digest.hexdigest()
                digest.update(block)

    def _manifest(self, project, paths):
        records = {}
        for path in paths:
            relative = self.projects.relative_path(project, path)
            if relative not in records:
                records[relative] = dict(path=relative, size=Path(path).stat().st_size, sha256=self._sha256(path))
        return [records[key] for key in sorted(records)]

    def _verify_file(self, project, entry):
        path = self.projects.resolve_relative_path(project, entry["path"])
        if self._sha256(path).lower() != entry["sha256"].lower():
            raise ValueError("Analysis link source changed: %s" % entry["path"])

    def save(self, project, payload, validated=False):
        if not validated:
            self.validate_saved(project, payload)
        run = self.projects.begin_analysis_run(project, "Analysis link", payload["input_ids"],
                                               requested_config=payload)
        try:
            path = self.projects.resolve_relative_path(project, run.run_directory) / "analysis-link.json"
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
            item = self.projects.register_result_object(project, run.run_id, object_type="analysis_link",
                name="BSM / trait link: %s (%s taxa)" % (payload["event"]["event_kind"], len(payload["event"]["taxa"])),
                result_path=path, metadata={"method": "Analysis link", "source_file_manifest": payload["source_files"]})
            self.projects.complete_analysis_run(project, run.run_id, effective_parameters={
                "time_basis": self.TIME_BASIS, "youngest": payload["youngest"], "oldest": payload["oldest"],
                "selection_basis": payload["event"]["selection_basis"], "backend": payload["backend"]})
            return item
        except Exception as exc:
            self.projects.fail_analysis_run(project, run.run_id, str(exc))
            raise

    def validate_saved(self, project, payload):
        if (not isinstance(payload, dict) or payload.get("format") != self.FORMAT
                or type(payload.get("version")) is not int or payload.get("version") != self.VERSION):
            raise ValueError("Unknown analysis-link format or version.")
        if payload.get("time_basis") != self.TIME_BASIS:
            raise ValueError("Unsupported shared time coordinate system.")
        for entry in payload["source_files"]:
            self._verify_file(project, entry)
        current = self.build(project, payload["bsm_object_id"], payload["trait_object_id"],
                             payload["event"], payload["youngest"], payload["oldest"])
        if current != payload:
            raise ValueError("The saved analysis link no longer matches its recorded sources or effective trees.")
        return payload

    def read(self, project, item):
        path = self.projects.verify_object_path(project, item)
        return self.validate_saved(project, json.loads(path.read_text(encoding="utf-8")))
