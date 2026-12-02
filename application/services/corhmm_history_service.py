"""Sample the selected saved corHMM fit, without running any optimizer."""
import csv
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import FIRST_COMPLETED, wait
from dataclasses import asdict
from pathlib import Path

from application.services.corhmm_analysis_service import CorHMMAnalysisService
from application.services.trait_history_service import TraitHistoryService, _ShardProcesses
from domain.models.corhmm_config import CORHMM_VERSION, CorHMMConfig, history_unavailable_reason, same_settings
from domain.models.trait_history_config import history_seed
from infrastructure.corhmm.history_reader import CorHMMHistoryReader, FORMAT
from infrastructure.phytools.trait_history_reader import COLUMNS, TIME_BASIS, close, sha256
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.run_provenance import write_run_provenance
from infrastructure.task_cancellation import CancellableThreadPoolExecutor, check_cancelled, terminate_process_tree


class CorHMMHistoryService:
    def __init__(self, runner):
        self.runner = runner

    @staticmethod
    def source_files(directory):
        from ete3 import Tree
        root = Path(directory).resolve()
        payload = json.loads((root / "corhmm_result.json").read_text(encoding="utf-8"))
        reason = history_unavailable_reason(payload.get("backend_version"), payload.get("config", {}).get("fixed_nodes"))
        if reason:
            raise ValueError(reason)
        config = CorHMMConfig(**payload["config"])
        config.validate_for_fit()
        labels = json.loads((root / "states.json").read_text(encoding="utf-8"))
        tree = Tree((root / "tree.nwk").read_text(encoding="utf-8"), format=1)
        CorHMMAnalysisService.read_native(root / "corhmm_result.json", config, tree, labels)
        selected = payload["selected_start"]
        if type(selected) is not int or not 1 <= selected <= config.starts:
            raise ValueError("Invalid selected corHMM start.")
        paths = {n: root / n for n in ("corhmm_result.json", "request.json", "states.json", "tree.nwk", "traits.csv")}
        paths["fit.rds"] = root / ("start_%03d" % selected) / "fit.rds"
        if any(not p.is_file() for p in paths.values()):
            raise ValueError("The saved corHMM fit is incomplete. Restore its original run files; no refit was attempted.")
        if sha256(paths["fit.rds"]) != payload.get("fit_rds_sha256"):
            raise ValueError("The selected corHMM fit.rds differs from its saved fingerprint.")
        request = json.loads(paths["request.json"].read_text(encoding="utf-8"))
        requested = request.get("config", {})
        actual = payload["config"]
        if (request.get("format"), request.get("version")) != ("rasp5-corhmm-request", 2) or not same_settings(requested, actual):
            raise ValueError("Saved corHMM request and selected result disagree.")
        return paths, payload

    @staticmethod
    def write(path, value):
        Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

    @staticmethod
    def verify_snapshot(payload, labels, expected):
        if expected is None:
            return
        for key in ("Q", "selected_start", "log_likelihood", "backend_version", "root_prior_weights", "fit_rds_sha256"):
            if payload.get(key) != expected.get(key):
                raise ValueError("The saved corHMM fit differs from its project result: " + key)
        dictionary = [dict(row, label=labels[row["state"]-1]) for row in payload["dictionary"]]
        if dictionary != expected.get("state_dictionary"):
            raise ValueError("The saved corHMM state dictionary differs from its project result.")

    def _run(self, directory, request_path, label, processes):
        check_cancelled()
        process = processes.start([str(self.runner.resolve_rscript_path()), "--vanilla",
            str(directory / "corhmm_histories.R"), str(request_path)], cwd=str(directory),
            env=build_r_subprocess_environment(self.runner.resolve_site_library_path()),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=no_console_creationflags())
        try:
            with process:
                try:
                    stdout, stderr = process.communicate()
                except BaseException:
                    terminate_process_tree(process)
                    raise
        finally:
            processes.discard(process)
        (directory / (label + ".stdout.log")).write_bytes(stdout or b"")
        (directory / (label + ".stderr.log")).write_bytes(stderr or b"")
        check_cancelled()
        if process.returncode:
            failure = directory / (label + ".failure.json")
            detail = (stderr or stdout).decode("utf-8", errors="replace")[-3000:]
            if failure.exists():
                record = json.loads(failure.read_text(encoding="utf-8"))
                if (record.get("format"), record.get("version")) == ("rasp5-corhmm-history-failure", 1):
                    detail = "History %s, seed %s: %s" % (record["sample"], record["seed"], record["message"])
            raise RuntimeError("corHMM histories failed: " + detail)

    def analyze(self, *, source_directory, config, directory, progress_callback=None, expected_statistics=None):
        config.validate()
        check_cancelled()
        sources, source_result = self.source_files(source_directory)
        self.verify_snapshot(source_result, json.loads(sources["states.json"].read_text(encoding="utf-8")), expected_statistics)
        root = Path(directory).resolve()
        root.mkdir(parents=True, exist_ok=True)
        if (root / "request.json").exists() or (root / "source").exists():
            raise ValueError("corHMM histories require a fresh independent directory.")
        (root / "source").mkdir()
        source_manifest = []
        for name, source in sources.items():
            fingerprint = sha256(source)
            shutil.copyfile(str(source), str(root / "source" / name))
            if fingerprint != sha256(root / "source" / name):
                raise ValueError("corHMM source changed during copying: " + name)
            source_manifest.append(dict(path="source/" + name, sha256=fingerprint))
        self.verify_snapshot(json.loads((root / "source/corhmm_result.json").read_text(encoding="utf-8")),
            json.loads((root / "source/states.json").read_text(encoding="utf-8")), expected_statistics)
        scripts = Path(__file__).resolve().parents[2] / "infrastructure/corhmm"
        for name in ("corhmm_histories.R", "strict_simmap.R"):
            shutil.copyfile(str(scripts / name), str(root / name))
        request = dict(format="rasp5-corhmm-history-request", version=1, phase="prepare",
                       config=asdict(config), sources=source_manifest)
        self.write(root / "request.json", request)
        site = self.runner.resolve_site_library_path()
        write_run_provenance(root, "corHMM Histories", engine_paths={
            "rscript_executable": self.runner.resolve_rscript_path(),
            "history_script": root / "corhmm_histories.R", "sampler_guard": root / "strict_simmap.R",
            "corhmm_code": site / "corHMM/R/corHMM.rdb", "corhmm_description": site / "corHMM/DESCRIPTION"},
            extra={"sampling_config": asdict(config), "fit_config": source_result["config"], "sources": source_manifest})
        processes = _ShardProcesses()
        if progress_callback:
            progress_callback(0, config.histories, "Checking saved corHMM fit (no optimization)")
        try:
            self._run(root, root / "request.json", "prepare", processes)
        except BaseException:
            processes.abort()
            raise
        fit = json.loads((root / "fit.json").read_text(encoding="utf-8"))
        if (fit.get("format"), fit.get("version"), fit.get("backend_version")) != ("rasp5-corhmm-history-fit", 1, CORHMM_VERSION):
            raise ValueError("Unknown native corHMM history fit.")
        write_table = TraitHistoryService.write_table
        for kind, rows in (("nodes", fit["nodes"]), ("edges", fit["edges"]),
                           ("states", [dict(state=r["state"], label=r["label"]) for r in fit["dictionary"]])):
            write_table(root / (kind + ".tsv"), kind, rows)
        parts, requests = [], []
        for offset in range(0, config.histories, 16):
            check_cancelled()
            chunk = "history-%05d" % (offset // 16 + 1)
            samples = [dict(sample=i, seed=history_seed(config.seed, i))
                       for i in range(offset+1, min(offset+17, config.histories+1))]
            part = dict(intervals=chunk+".intervals.tsv", events=chunk+".events.tsv",
                        raw=chunk+".json", native=chunk+".rds", samples=[r["sample"] for r in samples])
            path = root / (chunk+".request.json")
            self.write(path, dict(request, phase="sample", chunk=chunk, samples=samples))
            requests.append((path, chunk, len(samples)))
            parts.append(part)
        threads = min(config.threads, len(requests), os.cpu_count() or 1)
        queue, completed = iter(requests), 0
        with CancellableThreadPoolExecutor(max_workers=threads) as pool:
            pending = {}
            def submit():
                item = next(queue, None)
                if item is not None:
                    path, chunk, count = item
                    pending[pool.submit(self._run, root, path, chunk, processes)] = (chunk, count)
            try:
                for unused in range(threads):
                    submit()
                while pending:
                    check_cancelled()
                    done, unused = wait(list(pending), timeout=0.15, return_when=FIRST_COMPLETED)
                    for future in done:
                        chunk, count = pending.pop(future)
                        future.result()
                        completed += count
                        submit()
                    live = 0
                    for chunk, count in pending.values():
                        path = root / (chunk+".progress")
                        if path.exists():
                            live += min(count, len(path.read_text(encoding="ascii").splitlines()))
                    if progress_callback:
                        progress_callback(completed+live, config.histories, "Sampling corHMM histories")
            except BaseException:
                processes.abort()
                for future in pending:
                    future.cancel()
                raise
        nodes = {r["node"]: r for r in fit["nodes"]}
        dictionary = {r["state"]: r for r in fit["dictionary"]}
        durations = {s: 0.0 for s in dictionary}
        overview, ni, ne, no = [], 0, 0, 0
        for part in parts:
            check_cancelled()
            raw = json.loads((root / part["raw"]).read_text(encoding="utf-8"))
            if (raw.get("format"), raw.get("version"), raw.get("status")) != (
                    "rasp5-corhmm-history-chunk", 1, "complete") or [s["sample"] for s in raw["samples"]] != part["samples"]:
                raise ValueError("Unknown or incomplete corHMM history shard.")
            intervals, events = [], []
            for sample in raw["samples"]:
                check_cancelled()
                if len(sample["maps"]) != len(fit["edges"]):
                    raise ValueError("Native corHMM history branch count changed.")
                overview.append({k: sample[k] for k in COLUMNS["samples"]})
                event_id = 0
                for edge, segments in zip(fit["edges"], sample["maps"]):
                    age = nodes[edge["parent"]]["age"]
                    previous = None
                    if not segments or not close(sum(s["duration"] for s in segments), edge["length"]):
                        raise ValueError("Native corHMM history does not cover a branch.")
                    for index, segment in enumerate(segments, 1):
                        state = segment["state"]
                        if type(state) is not int or state not in dictionary or segment["duration"] < 0:
                            raise ValueError("Invalid native corHMM interval.")
                        young = nodes[edge["child"]]["age"] if index == len(segments) else age-segment["duration"]
                        intervals.append(dict(sample=sample["sample"], edge=edge["edge"], segment=index,
                                              older_age=age, younger_age=young, state=state))
                        durations[state] += age-young
                        if previous is not None:
                            event_id += 1
                            events.append(dict(sample=sample["sample"], event=event_id, edge=edge["edge"],
                                               age=age, from_state=previous, to_state=state))
                            no += dictionary[previous]["observed_state"] != dictionary[state]["observed_state"]
                        previous, age = state, young
            write_table(root / part["intervals"], "intervals", intervals)
            write_table(root / part["events"], "events", events)
            ni, ne = ni+len(intervals), ne+len(events)
        write_table(root / "samples.tsv", "samples", overview)
        marker = root / "corhmm-histories.json"
        pending_marker = root / "corhmm-histories.pending.json"
        meta = dict(format=FORMAT, version=1, status="complete", config=asdict(config), fit_config=fit["fit_config"],
            time_basis=TIME_BASIS, height=fit["height"], root_node=fit["root"], backend=fit["backend"],
            backend_version=fit["backend_version"], r_version=fit["r_version"],
            uncertainty="histories_conditional_on_fitted_Q", fallback_policy="fail_without_substitution",
            actual_threads=threads, parts=parts, interval_count=ni, event_count=ne, observed_event_count=no,
            mean_state_durations={str(s): v/config.histories for s, v in durations.items()},
            files=[dict(path=p.relative_to(root).as_posix(), size=p.stat().st_size, sha256=sha256(p))
                   for p in sorted(root.rglob("*")) if p.is_file() and p.name not in ("run.json", "rasp.log")])
        self.write(pending_marker, meta)
        try:
            if progress_callback:
                progress_callback(config.histories, config.histories, "Validating joint histories and observed-state projection")
            reader = CorHMMHistoryReader(pending_marker)
            check_cancelled()
            pending_marker.replace(marker)
            reader.path = marker
            return reader
        finally:
            if pending_marker.exists():
                pending_marker.unlink()

    @staticmethod
    def export_table(reader, kind, destination, progress_callback=None):
        if kind not in ("intervals", "events"):
            raise ValueError("Unknown corHMM history export table.")
        destination = Path(destination).resolve()
        if destination == reader.path or destination in {reader.local(n) for n in reader.files}:
            raise ValueError("Do not overwrite saved history sources.")
        # Validate again before exporting, including sources already in the viewer cache.
        verified = CorHMMHistoryReader(reader.path)
        if hasattr(reader, "joint_reader"):
            verified = verified.observed_view()
        descriptor, temporary = tempfile.mkstemp(prefix=".corhmm-export-", dir=str(destination.parent))
        temporary = Path(temporary)
        try:
            with os.fdopen(descriptor, "w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow(COLUMNS[kind])
                for number in range(1, verified.sample_count+1):
                    check_cancelled()
                    for row in verified.sample(number)[kind]:
                        writer.writerow([verified.states[row[k]]["label"] if k in ("state", "from_state", "to_state")
                                         else row[k] for k in COLUMNS[kind]])
                    if progress_callback:
                        progress_callback(number, verified.sample_count, "Exporting corHMM " + kind)
            check_cancelled()
            temporary.replace(destination)
        finally:
            if temporary.exists():
                temporary.unlink()
