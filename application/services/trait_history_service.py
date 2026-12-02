"""Generate complete histories through the existing bundled R runtime."""
import csv
import json
import math
import os
import shutil
import subprocess
import threading
import tempfile
from concurrent.futures import FIRST_COMPLETED, wait
from dataclasses import asdict
from pathlib import Path

from application.services.phytools_dataset_builder import PhytoolsDatasetBuilder, MISSING_TRAIT_TOKENS
from domain.models.trait_history_config import history_seed
from infrastructure.phytools.trait_history_reader import COLUMNS, FORMAT, TIME_BASIS, TraitHistoryReader, sha256, close, validate_fixed_Q
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.run_provenance import write_run_provenance
from infrastructure.task_cancellation import (CancellableThreadPoolExecutor, cancellable_popen,
                                              check_cancelled, terminate_process_tree)


class _ShardProcesses:
    """Stop sibling processes on failure without labelling it a user cancellation."""
    def __init__(self):
        self.lock = threading.Lock()
        self.stopped = False
        self.active = set()

    def start(self, *args, **kwargs):
        with self.lock:
            if self.stopped:
                raise RuntimeError("History shard aborted after another shard failed.")
            process = cancellable_popen(*args, **kwargs)
            self.active.add(process)
            return process

    def discard(self, process):
        with self.lock:
            self.active.discard(process)

    def abort(self):
        with self.lock:
            self.stopped = True
            active = list(self.active)
        for process in active:
            try:
                terminate_process_tree(process)
            except OSError:
                if process.poll() is None:
                    process.kill()
                    process.wait()


class TraitHistoryService:
    def __init__(self, runner):
        self.runner = runner

    @staticmethod
    def validate_inputs(tree, matrix, config):
        config.validate()
        if tree is None or matrix is None:
            raise ValueError("Discrete trait histories require a reference tree and a trait dataset.")
        names = tree.get_leaf_names()
        if len(names) < 2 or any(not name for name in names) or len(set(names)) != len(names):
            raise ValueError("History tree needs at least two uniquely named tips.")
        for node in tree.traverse():
            if len(node.children) == 1:
                raise ValueError("Unary/direct-ancestor trees are not supported by the current history node mapping.")
            if node.up is not None and (not math.isfinite(float(node.dist)) or node.dist < 0):
                raise ValueError("Trait histories require finite, non-negative branch lengths.")
        if tree.get_farthest_leaf()[1] <= 0:
            raise ValueError("Trait history tree has no positive branch duration.")
        rows = list(matrix.rows)
        by_name = {str(row.get("Name", "")).strip(): row for row in rows}
        if len(by_name) != len(rows):
            raise ValueError("Trait dataset has duplicate taxon names.")
        values = {}
        for name in names:
            if name not in by_name:
                raise ValueError("Trait dataset is missing tree taxon: %s" % name)
            raw = by_name[name].get(config.trait_column)
            value = "" if raw is None else str(raw).strip()
            if value.upper() in MISSING_TRAIT_TOKENS:
                raise ValueError("Discrete trait histories require an observed state for %s (%s)." % (name, config.trait_column))
            values[name] = value
        if len(set(values.values())) < 2:
            raise ValueError("At least two observed states are needed to fit a transition matrix.")
        return values

    @staticmethod
    def write_table(path, kind, rows):
        with Path(path).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=COLUMNS[kind], delimiter="\t")
            writer.writeheader()
            for row in rows:
                writer.writerow({key: "%.17g" % value if isinstance(value, float) else value for key, value in row.items()})

    def _run(self, directory, request_file, label, processes=None):
        check_cancelled()
        start = processes.start if processes is not None else cancellable_popen
        process = start([
            str(self.runner.resolve_rscript_path()), "--vanilla", str(directory / "trait_histories.R"), str(request_file)],
            cwd=str(directory), env=build_r_subprocess_environment(self.runner.resolve_site_library_path()),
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
            if processes is not None:
                processes.discard(process)
        (directory / (label + ".stdout.log")).write_bytes(stdout or b"")
        (directory / (label + ".stderr.log")).write_bytes(stderr or b"")
        check_cancelled()
        if process.returncode:
            raise RuntimeError("Discrete trait history %s failed: %s" %
                               (label, (stderr or stdout).decode("utf-8", errors="replace")[-2500:]))

    @staticmethod
    def export_table(reader, kind, destination, progress_callback=None):
        if kind not in ("intervals", "events"):
            raise ValueError("Unknown trait history export table.")
        destination = Path(destination).resolve()
        protected = {reader.path} | {reader.local(name) for name in reader.files}
        if destination in protected:
            raise ValueError("Do not overwrite a saved history source with an export.")
        descriptor, temporary = tempfile.mkstemp(prefix=".rasp-history-", suffix=".tmp", dir=str(destination.parent))
        temporary = Path(temporary)
        try:
            labels = {key: row["label"] for key, row in reader.states.items()}
            with os.fdopen(descriptor, "w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(COLUMNS[kind])
                done = 0
                for part in reader.metadata["parts"]:
                    check_cancelled()
                    source = reader.local(part[kind])
                    if sha256(source) != reader.files[part[kind]]["sha256"]:
                        raise ValueError("Trait history source changed: %s" % part[kind])
                    for row in reader.rows(part[kind], kind):
                        check_cancelled()
                        writer.writerow([labels[int(row[key])] if key in ("state", "from_state", "to_state")
                                         else row[key] for key in COLUMNS[kind]])
                    done += len(part["samples"])
                    if progress_callback:
                        progress_callback(done, reader.sample_count, "Exporting history " + kind)
            check_cancelled()
            temporary.replace(destination)
            return destination
        finally:
            if temporary.exists():
                temporary.unlink()

    def analyze(self, *, tree, matrix, config, directory, progress_callback=None, fixed_Q=None):
        values = self.validate_inputs(tree, matrix, config)
        if fixed_Q is not None:
            validate_fixed_Q(fixed_Q)
            if set(values.values()) != {"0", "1"} or config.model != "ARD" or config.root_prior != "equal":
                raise ValueError("Developer fixed-Q control requires binary labels 0/1, ARD and equal root prior.")
        directory = Path(directory).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        manifest_path = directory / "trait-histories.json"
        if manifest_path.exists() or (directory / "request.json").exists():
            raise ValueError("Use a fresh, independent trait history run directory.")
        (directory / "tree.nwk").write_text(PhytoolsDatasetBuilder()._tree_to_newick(tree), encoding="utf-8")
        with (directory / "traits.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["taxon", "value"])
            writer.writerows(values.items())
        script = Path(__file__).resolve().parents[2] / "infrastructure/phytools/trait_histories.R"
        shutil.copy2(str(script), str(directory / script.name))
        request = dict(format="rasp5-trait-history-request", version=1, phase="fit", tree="tree.nwk",
                       traits="traits.csv", config=asdict(config))
        rate_mode = "empirical" if fixed_Q is None else "fixed_developer"
        if fixed_Q is not None:
            request["fixed_Q"] = fixed_Q
        (directory / "request.json").write_text(json.dumps(request, indent=2), encoding="utf-8")
        write_run_provenance(directory, "Discrete Trait Histories", engine_paths={
            "rscript_executable": self.runner.resolve_rscript_path(), "simmap_script": directory / script.name},
            extra={"config": asdict(config), "rate_matrix_mode": rate_mode, "fixed_Q": fixed_Q})
        if progress_callback:
            progress_callback(0, config.histories, "Evaluating fixed trait rates" if fixed_Q is not None else "Fitting discrete trait transition rates")
        self._run(directory, directory / "request.json", "fit")
        fit = json.loads((directory / "fit.json").read_text(encoding="utf-8"))
        if fit.get("format") != "rasp5-trait-history-fit" or fit.get("version") != 1:
            raise ValueError("Unknown native discrete trait fit format.")
        for kind, rows in (("nodes", fit["nodes"]), ("edges", fit["edges"]),
                           ("states", [dict(state=i + 1, label=label) for i, label in enumerate(fit["states"])])):
            self.write_table(directory / (kind + ".tsv"), kind, rows)
        nodes = {row["node"]: row for row in fit["nodes"]}
        edges = {row["edge"]: row for row in fit["edges"]}
        requests, parts = [], []
        for offset in range(0, config.histories, 16):
            chunk = "history-%05d" % (offset // 16 + 1)
            samples = [dict(sample=n, seed=history_seed(config.seed, n)) for n in range(offset + 1, min(offset + 17, config.histories + 1))]
            path = directory / (chunk + ".request.json")
            path.write_text(json.dumps(dict(request, phase="sample", chunk=chunk, samples=samples), indent=2), encoding="utf-8")
            requests.append((path, chunk, len(samples)))
            parts.append(dict(intervals=chunk + ".intervals.tsv", events=chunk + ".events.tsv",
                              native=chunk + ".rds", raw=chunk + ".json", samples=[row["sample"] for row in samples]))
        threads = min(config.threads, os.cpu_count() or 1, len(requests))
        completed_count = 0
        queue = iter(requests)
        processes = _ShardProcesses()
        with CancellableThreadPoolExecutor(max_workers=threads) as executor:
            pending = {}
            def submit_next():
                item = next(queue, None)
                if item is not None:
                    path, chunk, count = item
                    pending[executor.submit(self._run, directory, path, chunk, processes)] = (chunk, count)
            for unused in range(threads):
                submit_next()
            try:
                while pending:
                    check_cancelled()
                    done, unused = wait(list(pending), timeout=0.15, return_when=FIRST_COMPLETED)
                    for future in done:
                        chunk, count = pending.pop(future)
                        future.result()
                        completed_count += count
                        submit_next()
                    live_count = 0
                    for chunk, count in pending.values():
                        path = directory / (chunk + ".progress")
                        if path.exists():
                            live_count += min(count, len(path.read_text(encoding="ascii").splitlines()))
                    if progress_callback:
                        progress_callback(completed_count + live_count, config.histories, "Sampling discrete trait histories")
            except BaseException:
                processes.abort()
                for future in pending:
                    future.cancel()
                raise
        overview, interval_count, event_count = [], 0, 0
        state_durations = {i: 0.0 for i in range(1, len(fit["states"]) + 1)}
        for part in parts:
            check_cancelled()
            raw = json.loads((directory / part["raw"]).read_text(encoding="utf-8"))
            if (raw.get("format") != "rasp5-trait-history-chunk" or raw.get("version") != 1
                    or [sample["sample"] for sample in raw["samples"]] != part["samples"]):
                raise ValueError("Incomplete or unknown native trait history shard.")
            intervals, events = [], []
            for sample in raw["samples"]:
                if sample["seed"] != history_seed(config.seed, sample["sample"]) or len(sample["maps"]) != len(edges):
                    raise ValueError("Native history seed or branch coverage changed.")
                overview.append({key: sample[key] for key in COLUMNS["samples"]})
                event_index = 0
                for edge_id, segments in enumerate(sample["maps"], 1):
                    edge = edges[edge_id]
                    age = float(nodes[edge["parent"]]["age"])
                    young = float(nodes[edge["child"]]["age"])
                    if not segments or not close(sum(segment["duration"] for segment in segments), edge["length"]):
                        raise ValueError("Native state intervals do not cover their branch.")
                    previous = None
                    for index, segment in enumerate(segments, 1):
                        state, duration = segment["state"], segment["duration"]
                        if type(state) is not int or state not in state_durations or not math.isfinite(duration) or duration < 0:
                            raise ValueError("Invalid native state interval.")
                        younger = young if index == len(segments) else age - duration
                        intervals.append(dict(sample=sample["sample"], edge=edge_id, segment=index,
                                              older_age=age, younger_age=younger, state=state))
                        state_durations[state] += age - younger
                        if previous is not None:
                            event_index += 1
                            events.append(dict(sample=sample["sample"], event=event_index, edge=edge_id,
                                               age=age, from_state=previous, to_state=state))
                        previous, age = state, younger
            self.write_table(directory / part["intervals"], "intervals", intervals)
            self.write_table(directory / part["events"], "events", events)
            interval_count += len(intervals)
            event_count += len(events)
        self.write_table(directory / "samples.tsv", "samples", overview)
        if progress_callback:
            progress_callback(config.histories, config.histories, "Validating complete state intervals and events")
        files = [dict(path=path.name, size=path.stat().st_size, sha256=sha256(path))
                 for path in sorted(directory.iterdir()) if path.is_file()
                 and path.name not in ("run.json", "rasp.log", manifest_path.name)]
        metadata = dict(format=FORMAT, version=1, status="complete", config=asdict(config),
            time_basis=TIME_BASIS, height=fit["height"], root_node=fit["root"],
            backend=fit["backend"], phytools_version=fit["phytools_version"], r_version=fit["r_version"],
            uncertainty=fit["uncertainty"], rate_matrix_mode=rate_mode, optimizer_converged=None,
            actual_threads=threads, parts=parts, interval_count=interval_count, event_count=event_count,
            mean_state_durations={str(key): value / config.histories for key, value in state_durations.items()}, files=files)
        # Publish the completion marker only after every file and history validates.
        temporary = directory / "trait-histories.pending.json"
        temporary.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            reader = TraitHistoryReader(temporary)
            check_cancelled()
            temporary.replace(manifest_path)
            reader.path = manifest_path
            return reader
        except BaseException:
            if temporary.exists():
                temporary.unlink()
            raise
