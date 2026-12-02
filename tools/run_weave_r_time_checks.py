"""Regression checks for BioGeoBEARS prt rounding and branch-relative events."""
import argparse
from copy import deepcopy
import csv
import importlib.util
import json
import math
from pathlib import Path
import sys
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from application.services.analysis_link_service import AnalysisLinkService


class TimeChecks(unittest.TestCase):
    def setUp(self):
        self.records = [dict(id=k, label=k if k in ("a", "b", "c") else "")
                        for k in ("r", "n", "a", "b", "c")]
        self.edges = [dict(id=str(i), parent=p, child=c, length=v) for i, (p, c, v) in enumerate([
            ("r", "n", 1.234567891), ("n", "a", 0.876543219),
            ("n", "b", 0.876543197), ("r", "c", 1.654321987)])]
        self.exact = AnalysisLinkService.graph(self.records, self.edges)
        for row in self.records:
            row["native_age"] = round(self.exact.nodes[row["id"]]["age"], 7)
        self.graph = AnalysisLinkService.r_bsm_graph(self.records, self.edges)

    def test_r_only_rounding(self):
        self.assertEqual(self.graph.fingerprint, self.exact.fingerprint)
        strict = [dict(id=r["id"], label=r["label"], age=r["native_age"]) for r in self.records]
        with self.assertRaises(ValueError):
            AnalysisLinkService.graph(strict, self.edges)
        self.assertGreater(self.graph.nodes["b"]["age"], 0)
        self.assertEqual(self.graph.nodes["b"]["native_age"], 0)

    def test_corrupt_times_and_branches_rejected(self):
        for value in (0.01, float("nan"), float("inf")):
            records = deepcopy(self.records)
            records[0]["native_age"] += value
            with self.assertRaises(ValueError):
                AnalysisLinkService.r_bsm_graph(records, self.edges)
        edges = deepcopy(self.edges)
        edges[0]["length"] += 0.001
        with self.assertRaises(ValueError):
            AnalysisLinkService.r_bsm_graph(self.records, edges)

    def test_native_halfway_rounding_and_off_grid_rejection(self):
        records = [dict(id="r", label="", native_age=1.0000002),
                   dict(id="a", label="a", native_age=0), dict(id="b", label="b", native_age=0)]
        edges = [dict(id=k, parent="r", child=k, length=1.00000015) for k in ("a", "b")]
        self.assertNotEqual(round(1.00000015, 7), records[0]["native_age"])
        AnalysisLinkService.r_bsm_graph(records, edges)
        for value in (1.00000017, 1.0000003):
            records[0]["native_age"] = value
            with self.assertRaises(ValueError):
                AnalysisLinkService.r_bsm_graph(records, edges)

    def event_row(self, elapsed):
        node = self.graph.nodes["a"]
        return dict(event_time=elapsed, abs_event_time=node["native_age"]+node["length"]-elapsed,
                    time_bp=node["native_age"], brlen=node["length"])

    def test_elapsed_endpoints_and_invalid_fields(self):
        node = self.graph.nodes["a"]
        for elapsed in (0, node["length"]/2, node["length"]):
            self.assertEqual(AnalysisLinkService.r_event_elapsed(self.event_row(elapsed), node), elapsed)
        for key, value in (("event_time", -0.01), ("event_time", node["length"]+0.01),
                           ("abs_event_time", 20), ("time_bp", 0.01), ("brlen", 20),
                           ("event_time", float("nan"))):
            row = self.event_row(0.1)
            row[key] = value
            with self.assertRaises(ValueError):
                AnalysisLinkService.r_event_elapsed(row, node)
        row = self.event_row(0.1)
        del row["event_time"]
        with self.assertRaises(ValueError):
            AnalysisLinkService.r_event_elapsed(row, node)

    def test_gui_event_and_split_use_same_exact_tree(self):
        context = SimpleNamespace(graph=self.graph, backend="BioGeoBEARS R")
        service = AnalysisLinkService(None)
        raw = self.event_row(0.1)
        raw["nodenum_at_top_of_branch"] = "a"
        event = SimpleNamespace(raw=raw, event_scope="anagenetic", node="a", branch="1",
            time=raw["abs_event_time"], sample_id=1, event_type="d", source_range="A", target_range="AB")
        saved = service.event(context, event)
        self.assertAlmostEqual(saved["age"], self.graph.nodes["n"]["age"]-0.1, places=14)
        self.assertEqual(service.event(context, saved), saved)
        event.event_scope = "cladogenetic"
        event.node = "n"
        event.time = self.graph.nodes["n"]["native_age"]
        self.assertEqual(service.event(context, event)["age"], self.graph.nodes["n"]["age"])


def real_rows_check(directory):
    clado = list(csv.DictReader((directory/"bsm_clado_events.csv").open(encoding="utf-8-sig", newline="")))
    first = [r for r in clado if r["sample_id"] == clado[0]["sample_id"]]
    records = [dict(id=r["node"], label=r["label"], native_age=float(r["time_bp"])) for r in first]
    edges = [dict(id=r["parent_br"], parent=r["ancestor"], child=r["node"], length=r["edge.length"])
             for r in first if r["node.type"] != "root"]
    graph = AnalysisLinkService.r_bsm_graph(records, edges)
    deltas = [abs(n["age"]-n["native_age"]) for n in graph.nodes.values()]
    assert 1e-10 < max(deltas) < 5.001e-8, max(deltas)
    for row in clado:
        assert AnalysisLinkService._close(float(row["time_bp"]), graph.nodes[row["node"]]["native_age"])
    events = 0
    with (directory/"bsm_ana_events.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            child = graph.nodes[row["nodenum_at_top_of_branch"]]
            elapsed = AnalysisLinkService.r_event_elapsed(row, child)
            assert math.isclose(elapsed, float(row["event_time"]), rel_tol=0, abs_tol=0)
            events += 1
    return dict(status="passed", samples=len({r["sample_id"] for r in clado}),
                nodes=len(records), events=events, max_age_rounding=max(deltas))


def legacy_link_check(project_path, baseline, destination):
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from infrastructure.biogeobears.biogeobears_bsm_event_parser import BioGeoBEARSBSMEventParser
    spec = importlib.util.spec_from_file_location("pre_time_fix_analysis_links", str(baseline))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    projects = ProjectService()
    project = projects.open(project_path)
    old, current = module.AnalysisLinkService(projects), AnalysisLinkService(projects)
    y = next(item for item in project.objects if item.object_type == "bsm_event_set")
    x = next(item for item in project.objects if item.object_type == "trait_result")
    prior, now = old.bsm(project, y.object_id), current.bsm(project, y.object_id)
    native = next(path for path in prior.paths if path.name == "bsm_ana_events.csv")
    parser = BioGeoBEARSBSMEventParser()
    chosen, changed, count = None, 0, 0
    with native.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            parsed = parser._row_to_event("anagenetic", row)
            if parsed is None:
                continue
            count += 1
            previous, normalized = old.event(prior, parsed), current.event(now, parsed)
            if previous != normalized:
                changed += 1
                if chosen is None:
                    chosen = previous
    assert chosen is not None, "Fixture must expose a saved-age compatibility difference"
    payload = old.build(project, y.object_id, x.object_id, chosen, 0, prior.graph.height)
    old.validate_saved(project, payload)
    destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    reopened = projects.open(project_path)
    saved = json.loads(destination.read_text(encoding="utf-8"))
    with patch("subprocess.Popen", side_effect=AssertionError("Reopening a saved R link must be offline")):
        assert current.validate_saved(reopened, saved) == payload
        for field, value in (("age", chosen["age"] + 1e-11), ("event_kind", "invented"),
                             ("sample", "9999999"), ("source_range", "invented")):
            damaged = deepcopy(saved)
            damaged["event"][field] = value
            try:
                current.validate_saved(reopened, damaged)
            except (ValueError, KeyError):
                pass
            else:
                raise AssertionError("Altered legacy event accepted: " + field)
    return dict(status="passed", source_project=str(project_path), baseline=str(baseline),
                saved_link=str(destination), native_events=count, changed_event_ages=changed,
                rejected_changes=["age", "event_kind", "sample", "source_range"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bsm", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--legacy-project")
    parser.add_argument("--baseline")
    args = parser.parse_args()
    if bool(args.legacy_project) != bool(args.baseline):
        parser.error("--legacy-project and --baseline must be supplied together")
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TimeChecks))
    if not result.wasSuccessful():
        return 1
    evidence = real_rows_check(Path(args.bsm))
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from infrastructure.process_launch import no_console_creationflags
    root = Path(__file__).resolve().parents[1]
    runner = PhytoolsRunner(root/"engines/R/bin/Rscript.exe", root/"engines/R/site-library")
    contract_path = Path(args.report).with_name("r-time-native-contract.json")
    subprocess.check_call([str(runner.resolve_rscript_path()), "--vanilla",
        str(Path(__file__).with_name("weave_r_time_reference.R")), "--contract", str(contract_path)],
        env=build_r_subprocess_environment(runner.resolve_site_library_path()),
        creationflags=no_console_creationflags())
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    assert contract["node_time_rounding_digits"] == 7
    differences = 0
    for fixture in contract["rounding_fixtures"]:
        graph = AnalysisLinkService.r_bsm_graph(fixture["nodes"], fixture["edges"])
        differences += sum(n["native_age"] != round(n["age"], 7) for n in graph.nodes.values())
    assert differences > 0, "Native fixtures must exercise R/Python rounding differences"
    evidence["native_rounding_fixtures"] = len(contract["rounding_fixtures"])
    evidence["r_python_rounding_differences"] = differences
    if args.legacy_project:
        evidence["legacy_link"] = legacy_link_check(Path(args.legacy_project), Path(args.baseline),
            Path(args.report).with_name("baseline-saved-r-link.json"))
    evidence["native_contract"] = str(contract_path.resolve())
    evidence["unit_tests"] = result.testsRun
    evidence["source_bsm"] = str(Path(args.bsm).resolve())
    Path(args.report).write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
