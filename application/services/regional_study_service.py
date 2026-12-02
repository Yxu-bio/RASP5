"""Versioned artifacts shared by the two paper-defined regional follow-ups."""
import csv
import math
import shutil
from pathlib import Path

from application.services.regional_assembly_service import digest, read_json, write_json
from infrastructure.task_cancellation import check_cancelled


FORMAT = "rasp5_regional_study_v1"


def validate_related_assembly(config):
    if 'related_assembly' not in config:
        return
    source = config['related_assembly']
    if not isinstance(source, dict) or set(source) != {'object_id', 'sha256'}:
        raise ValueError('Invalid related assembly provenance.')
    identity, fingerprint = source['object_id'], source['sha256']
    if (not isinstance(identity, str) or not identity.strip() or not isinstance(fingerprint, str)
            or len(fingerprint) != 64 or any(c not in '0123456789abcdef' for c in fingerprint.lower())):
        raise ValueError('Related assembly requires an object ID and SHA256.')


def read_csv(path, fields, include_lines=False):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(fields):
            raise ValueError("Expected CSV columns: " + ",".join(fields))
        rows = []
        for row in reader:
            line = reader.line_num
            check_cancelled()
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed CSV row %s." % line)
            parsed = {k: v.strip() for k, v in row.items()}
            rows.append((line, parsed) if include_lines else parsed)
            if len(rows) > 100000:
                raise ValueError("More than 100000 input records.")
    if not rows:
        raise ValueError("The CSV contains no records.")
    return rows


def number(value, label, positive=False):
    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError("Invalid number: " + label)
    if not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError("%s must be finite and %s." % (label, "positive" if positive else "non-negative"))
    return value


def stage_inputs(directory, config, sources):
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    if (root / "request.json").exists():
        raise ValueError("Use a new regional study directory.")
    write_json(root / "request.json", config)
    records = []
    for name, source in sources.items():
        sha = digest(source)
        shutil.copy2(str(source), str(root / name))
        if digest(source) != sha or digest(root / name) != sha:
            raise ValueError("Input changed during copying: " + str(source))
        records.append(dict(path=name, original_path=str(Path(source).resolve()), sha256=sha))
    return root, records


def save_study(root, study_type, config, inputs, tables, charts, definition, engine=None):
    result = dict(format=FORMAT, status="completed", study_type=study_type,
                  config=config, inputs=inputs, tables=tables, charts=charts,
                  definition=definition, engine=engine or {})
    names = ["request.json"] + [r["path"] for r in inputs]
    for table in tables:
        name = table["name"] + ".csv"
        if Path(name).name != name:
            raise ValueError("Invalid regional table name.")
        with (root / name).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=table["columns"])
            writer.writeheader()
            for row in table["rows"]:
                check_cancelled()
                writer.writerow({k: "NA" if v is None else v for k, v in row.items()})
        names.append(name)
    write_json(root / "study-output.json", result)
    names.append("study-output.json")
    # The project host keeps appending to rasp.log after result registration.
    # Hash only the study's completed engine artifacts, not lifecycle logs.
    names += [n for n in ("predictors.R", "stdout.log", "stderr.log", "inla-fits.rds") if (root/n).is_file()]
    result["files"] = [dict(path=n, sha256=digest(root/n)) for n in sorted(set(names))]
    pending = root / "regional-study.pending.json"
    write_json(pending, result)
    read_study(pending)
    check_cancelled()
    target = root / "regional-study.json"
    pending.replace(str(target))
    return target


def read_study(path):
    path = Path(path)
    result = read_json(path)
    if (result.get("format"), result.get("status")) != (FORMAT, "completed") or result.get("study_type") not in ("node_randomization", "geographic_predictors"):
        raise ValueError("Unknown or incomplete regional study.")
    names = [r["path"] for r in result["files"]]
    required = {"request.json", "study-output.json"} | {t["name"]+".csv" for t in result["tables"]} | {r["path"] for r in result["inputs"]}
    if len(names) != len(set(names)) or not required <= set(names):
        raise ValueError("Incomplete regional study manifest.")
    for record in result["files"]:
        name = record["path"]
        if Path(name).name != name or digest(path.parent/name) != record["sha256"]:
            raise ValueError("Regional study file changed: " + name)
    payload = {k: v for k, v in result.items() if k != "files"}
    if payload != read_json(path.parent/"study-output.json") or result["config"] != read_json(path.parent/"request.json"):
        raise ValueError("Regional study contents disagree with the saved output.")
    return result


def study_tables(result):
    tables = [dict(title=t["title"], headers=t["columns"],
                 rows=[["NA" if r[c] is None else r[c] for c in t["columns"]] for r in t["rows"]],
                 note=result["definition"]) for t in result["tables"]]
    return dict(tables=tables, warnings=[], caption=result["study_type"].replace("_", " ").title())
