"""Strict, versioned subprocess boundary for the Windows biogeo-rs release."""
import csv
import hashlib
import os
import subprocess
from infrastructure.task_cancellation import cancellable_popen, check_cancelled
import threading
from pathlib import Path

from infrastructure.process_launch import no_console_creationflags


class BiogeoProtocolError(RuntimeError):
    pass


def _update_fingerprint(value, data):
    for byte in data:
        value = ((value ^ byte) * 0x100000001b3) & 0xffffffffffffffff
    return value


def stable_fingerprint(data):
    return "%016x" % _update_fingerprint(0xcbf29ce484222325, data)


def stable_file_fingerprint(path, checkpoint=None):
    value = 0xcbf29ce484222325
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(256 * 1024), b""):
            if checkpoint is not None:
                checkpoint()
            value = _update_fingerprint(value, block)
    return "%016x" % value


def read_key_values(text, expected_format=None):
    rows = list(csv.reader(str(text).splitlines(), delimiter="\t"))
    if rows and rows[0] == ["key", "value"]:
        rows.pop(0)
    if not rows or any(len(row) != 2 for row in rows):
        raise BiogeoProtocolError("Invalid biogeo-rs key/value TSV.")
    values = {}
    for key, value in rows:
        if key in values:
            raise BiogeoProtocolError("Duplicate biogeo-rs field: %s" % key)
        values[key] = value
    if expected_format and values.get("format") != expected_format:
        raise BiogeoProtocolError("Unsupported biogeo-rs format: %s" % values.get("format"))
    return values


def read_sectioned_tsv(path, expected_format, expected_sections, *, retain_sections=None,
                       checkpoint=None, stop_after_retained=False):
    """Stream a native artifact. A targeted view can stop once its own sections are read."""
    if stop_after_retained and (not retain_sections or set(retain_sections) - set(expected_sections)):
        raise ValueError("An early read must name nonempty sections of the artifact.")
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return _scan_sectioned_tsv(stream, expected_format, expected_sections, retain_sections,
                                   checkpoint, stop_after_retained)


def _scan_sectioned_tsv(stream, expected_format, expected_sections, retain_sections,
                        checkpoint, stop_after_retained):
    sections = {name: None for name in expected_sections}
    remaining = set(retain_sections or ()) if stop_after_retained else None
    preamble = []
    for line in stream:
        if not line.strip():
            break
        preamble.append(line)
    header = read_key_values("".join(preamble), expected_format)
    reader = csv.reader(stream, delimiter="\t")
    for fields in reader:
        if not fields or not any(value.strip() for value in fields):
            continue
        name = fields[0].strip() if len(fields) == 1 else ""
        if name not in sections or sections[name] is not None:
            raise BiogeoProtocolError("Unknown or duplicate comparison section: %s" % name)
        columns = next(reader, None)
        if not columns:
            raise BiogeoProtocolError("Missing comparison table header: %s" % name)
        records = []
        retain = retain_sections is None or name in retain_sections
        for index, fields in enumerate(reader):
            if checkpoint is not None and index % 4096 == 0:
                checkpoint()
            if not fields or (len(fields) == 1 and not fields[0].strip()):
                break
            if len(fields) != len(columns):
                raise BiogeoProtocolError("Invalid comparison row width in %s" % name)
            if retain:
                records.append(dict(zip(columns, fields)))
        else:
            if remaining is not None:
                raise BiogeoProtocolError("Unterminated comparison section: %s" % name)
        sections[name] = (columns, records)
        if remaining is not None:
            remaining.discard(name)
            if not remaining:
                return header, sections
    if any(value is None for value in sections.values()):
        raise BiogeoProtocolError("Incomplete biogeo-rs sectioned result.")
    return header, sections


def read_sectioned_comparison(path):
    return read_sectioned_tsv(path, "biogeo-model-comparison-v3",
                              ("model_comparison", "nested_model_relationships",
                               "likelihood_ratio_tests"))


def validate_schema_fields(schema_dir, format_id, location, record_kind, fields):
    schema = Path(schema_dir) / (format_id + ".schema.tsv")
    with schema.open("r", encoding="utf-8-sig", newline="") as stream:
        if stream.readline().strip() != "biogeo-schema-contract-v1":
            raise BiogeoProtocolError("Unknown biogeo-rs schema contract.")
        records = list(csv.DictReader(stream, delimiter="\t"))
    relevant = [row for row in records
                if row["record_kind"] == record_kind and row["location"] == location]
    if not relevant:
        raise BiogeoProtocolError("Missing biogeo-rs schema for %s/%s." % (format_id, location))
    names = [row["name"] for row in relevant]
    received = list(fields)
    required = {row["name"] for row in relevant if row["requirement"] == "required"}
    if not required <= set(received) or not set(received) <= set(names) or len(received) != len(set(received)):
        raise BiogeoProtocolError("Unknown or missing biogeo-rs fields in %s/%s." % (format_id, location))
    if record_kind == "column" and received != names:
        raise BiogeoProtocolError("Unexpected biogeo-rs column order in %s/%s." % (format_id, location))


class BiogeoCLI:
    RELEASE_SHA256 = "049b23e8bc29469652739b45cca71f3da76171c7843e79ef320190a6ca16a7be"
    POSTERIORS_DEV_SHA256 = "46d773a33000751d5ff48cd4c9b9853f0238f871d53daa39b2fadecddc161c88"
    BSM_V3_DEV_SHA256 = "144e16efaffe35bd98c7cb8efd3e8a4a4020ea26be45678d254898a332fa1c9f"
    SOURCES_DEV_SHA256 = "1c633af2801dc194f1be0f72bd8af1eca20501ee7d47f6be7ea75b51d62748f1"
    OPTIMIZATION_DEV_SHA256 = "7760410f5c9209abab0f0e17322740abdfbf81813c188827dbdb94c7db4414db"
    JOINT_ROUTES_DEV_SHA256 = "8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9"
    CURRENT_BUNDLE = "dev-joint-routes-20260930"

    @classmethod
    def current(cls):
        executable = (Path(__file__).resolve().parents[2] / "engines" / "biogeo-rs" /
                      cls.CURRENT_BUNDLE / "biogeo-cli.exe")
        return cls(executable, allow_development=True)

    REQUIRED_FORMATS = {
        "biogeo-engine-capabilities-v1", "biogeo-model-workflow-request-v1",
        "biogeo-model-workflow-plan-v1", "biogeo-model-workflow-run-v1",
        "biogeo-model-workflow-result-v1", "biogeo-model-comparison-v3",
        "biogeo-analysis-result-v2", "biogeo-cli-progress-v1", "biogeo-cli-error-v1",
    }
    REQUIRED_COMMANDS = {"engine-info", "analysis-template", "model-workflow-plan",
                         "model-workflow", "analysis-result-inspect", "model-bsm"}

    def __init__(self, executable=None, *, allow_development=False):
        default = (Path(__file__).resolve().parents[2] / "engines" / "biogeo-rs" /
                   "v0.1.0" / "biogeo-cli.exe")
        self.executable = Path(executable or os.environ.get("RASP_BIOGEO_CLI") or default).resolve()
        self.allow_development = allow_development
        self._process = None
        self._cancel_requested = False
        self._state_lock = threading.Lock()

    @property
    def cancel_requested(self):
        with self._state_lock:
            return self._cancel_requested

    def handshake(self):
        if not self.executable.is_file():
            raise FileNotFoundError("biogeo-rs CLI is missing: %s" % self.executable)
        info = read_key_values(self.run(["engine-info"])[0], "biogeo-engine-capabilities-v1")
        for key, value in (("status", "ready"), ("engine", "biogeo-cli"),
                           ("compatibility_policy_version", "biogeo-compatibility-policy-v1"),
                           ("unknown_format_policy", "reject"), ("unknown_field_policy", "reject"),
                           ("build_os", "windows"), ("build_arch", "x86_64")):
            if info.get(key) != value:
                raise BiogeoProtocolError("Unsupported biogeo-rs capability %s=%s" % (key, info.get(key)))
        registry = self.executable.parent / "schemas" / "registry.tsv"
        rows = list(csv.reader(registry.read_text(encoding="utf-8-sig").splitlines(), delimiter="\t"))
        if rows[:2] != [["biogeo-schema-registry-v1"], ["format_id", "artifact_kind", "schema_file"]]:
            raise BiogeoProtocolError("Invalid biogeo-rs schema registry.")
        formats = {row[0] for row in rows[2:] if len(row) == 3}
        advertised = set(info.get("public_formats", "").split(","))
        if formats != advertised or not self.REQUIRED_FORMATS <= formats:
            raise BiogeoProtocolError("biogeo-rs capabilities and schema registry disagree.")
        if not self.REQUIRED_COMMANDS <= set(info.get("recommended_commands", "").split(",")):
            raise BiogeoProtocolError("biogeo-rs is missing required commands.")
        digest = hashlib.sha256(self.executable.read_bytes()).hexdigest()
        development = self.allow_development and digest in (
            self.POSTERIORS_DEV_SHA256, self.BSM_V3_DEV_SHA256, self.SOURCES_DEV_SHA256,
            self.OPTIMIZATION_DEV_SHA256, self.JOINT_ROUTES_DEV_SHA256)
        if digest != self.RELEASE_SHA256 and not development:
            raise BiogeoProtocolError("This is not a reviewed biogeo-rs Windows build.")
        expected_version = (
            "0.1.7-dev.20260930" if digest == self.JOINT_ROUTES_DEV_SHA256 else
            "0.1.3-dev.20260929" if digest == self.OPTIMIZATION_DEV_SHA256 else
            "0.1.2-dev.20260928" if digest == self.SOURCES_DEV_SHA256 else
            "0.1.1-dev.20260928" if digest == self.BSM_V3_DEV_SHA256 else "0.1.0"
        )
        if info.get("engine_version") != expected_version:
            raise BiogeoProtocolError("Unsupported biogeo-rs version: %s" % info.get("engine_version"))
        if development:
            required = {"biogeo-analysis-result-v3", "biogeo-single-model-posteriors-v1",
                        "biogeo-analysis-run-v3", "biogeo-analysis-result-inspection-v2"}
            if not required <= formats:
                raise BiogeoProtocolError("The biogeo-rs development build lacks posterior formats.")
            if digest in (self.BSM_V3_DEV_SHA256, self.SOURCES_DEV_SHA256,
                          self.OPTIMIZATION_DEV_SHA256, self.JOINT_ROUTES_DEV_SHA256):
                bsm_formats = {
                    "biogeo-bsm-compact-tsv-v3",
                    "biogeo-bsm-compact-sharded-tsv-v3",
                    "biogeo-bsm-full-tsv-v3",
                    "biogeo-bsm-full-sharded-tsv-v3",
                }
                if not bsm_formats <= formats or not bsm_formats <= set(
                    info.get("bsm_directory_formats", "").split(",")
                ):
                    raise BiogeoProtocolError("The biogeo-rs development build lacks BSM v3 formats.")
            if digest in (self.SOURCES_DEV_SHA256, self.OPTIMIZATION_DEV_SHA256,
                          self.JOINT_ROUTES_DEV_SHA256):
                required = {"biogeo-bsm-source-attribution-v1",
                            "biogeo-bsm-source-attribution-run-v1",
                            "biogeo-bsm-source-inspection-v1"}
                commands = {"bsm-assign-sources", "bsm-sources-inspect"}
                if not required <= formats or not commands <= set(
                        info.get("recommended_commands", "").split(",")):
                    raise BiogeoProtocolError("The biogeo-rs build lacks source attribution.")
            if digest in (self.OPTIMIZATION_DEV_SHA256, self.JOINT_ROUTES_DEV_SHA256) and "biogeo-optimization-starts-v1" not in formats:
                raise BiogeoProtocolError("The biogeo-rs build lacks optimization diagnostics.")
            if digest == self.JOINT_ROUTES_DEV_SHA256 and not {
                "biogeo-bsm-source-attribution-v2", "biogeo-bsm-source-attribution-run-v2",
                "biogeo-bsm-source-inspection-v2",
            } <= formats:
                raise BiogeoProtocolError("The biogeo-rs build lacks joint route probabilities.")
            return info, digest
        with (self.executable.parent / "files.tsv").open("r", encoding="utf-8-sig", newline="") as stream:
            files = list(csv.DictReader(stream, delimiter="\t"))
        if not files or not any(row.get("path") == "biogeo-cli.exe" for row in files):
            raise BiogeoProtocolError("biogeo-rs release manifest is incomplete.")
        package_root = self.executable.parent
        for record in files:
            candidate = (package_root / record["path"]).resolve()
            if package_root not in candidate.parents or not candidate.is_file():
                raise BiogeoProtocolError("biogeo-rs package file is missing or outside the release.")
            if candidate.stat().st_size != int(record["bytes"]):
                raise BiogeoProtocolError("biogeo-rs package file size differs: %s" % record["path"])
            actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
            if actual != record["sha256"].lower():
                raise BiogeoProtocolError("biogeo-rs release hash differs: %s" % record["path"])
        return info, digest

    def cancel(self):
        with self._state_lock:
            self._cancel_requested = True
            process = self._process
            if process is not None and process.poll() is None:
                try:
                    process.terminate()
                except OSError:
                    pass

    def reset_cancel(self):
        with self._state_lock:
            if self._process is not None and self._process.poll() is None:
                raise RuntimeError("A biogeo-rs process is already active.")
            self._cancel_requested = False

    def run(self, args, *, stdout_path=None, stderr_path=None, progress=None):
        with self._state_lock:
            if self._cancel_requested:
                raise InterruptedError("biogeo-rs was cancelled before this command started.")
            process = cancellable_popen([str(self.executable)] + list(args), stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       creationflags=no_console_creationflags())
            self._process = process
        output = {"stdout": [], "stderr": []}
        callback_errors = []

        def drain(pipe, name, log_path):
            stream = open(str(log_path), "wb") if log_path else None
            try:
                for raw in iter(pipe.readline, b""):
                    if stream:
                        stream.write(raw)
                        stream.flush()
                    line = raw.decode("utf-8", errors="replace")
                    output[name].append(line)
                    if name == "stderr" and line.startswith("biogeo-cli-progress-v1\t") and progress:
                        try:
                            progress(line.rstrip("\r\n"))
                        except Exception as exc:
                            callback_errors.append(exc)
                            try:
                                process.terminate()
                            except OSError:
                                pass
            finally:
                if stream:
                    stream.close()
                pipe.close()

        threads = [threading.Thread(target=drain, args=(process.stdout, "stdout", stdout_path)),
                   threading.Thread(target=drain, args=(process.stderr, "stderr", stderr_path))]
        for thread in threads:
            thread.start()
        code = process.wait()
        for thread in threads:
            thread.join()
        with self._state_lock:
            self._process = None
            cancelled = self._cancel_requested
        if callback_errors:
            raise callback_errors[0]
        stdout = "".join(output["stdout"])
        stderr = "".join(output["stderr"])
        check_cancelled()
        if code:
            if code == 130 and "format\tbiogeo-cli-error-v1" in stderr:
                raise InterruptedError("biogeo-rs confirmed cancellation.")
            if cancelled:
                raise InterruptedError("biogeo-rs was stopped; cancellation was not confirmed by the engine.")
            message = stderr.rsplit("message\t", 1)[-1].splitlines()[0] if "message\t" in stderr else stderr.strip()[-600:]
            raise RuntimeError("biogeo-rs exited with code %s: %s" % (code, message))
        if cancelled:
            raise InterruptedError("biogeo-rs was cancelled as the command completed.")
        return stdout, stderr
