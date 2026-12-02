"""Paper-specified geographic predictors, delegated to R-INLA without fallback."""
import shutil
import csv
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from application.services.regional_study_service import read_csv, number, stage_inputs, save_study
from application.services.regional_assembly_service import read_json, digest
from infrastructure.task_cancellation import cancellable_run, check_cancelled
from infrastructure.process_launch import no_console_creationflags
from infrastructure.r_runtime_environment import build_r_subprocess_environment


COLUMNS = ("clade", "taxon", "region", "immigration", "emigration", "area", "isolation", "total_branch_length", "perimeter")


@contextmanager
def native_workspace(root):
    # INLA's Windows executable cannot create results under multibyte paths.
    # Keep any compatibility workspace on the project's drive, never C: fallback.
    root = root.resolve()
    if len(str(root)) < 170 and all(ord(c) < 128 for c in str(root)):
        yield root
        return
    native = None
    for parent in root.parents:
        if len(str(parent)) > 140 or any(ord(c) > 127 for c in str(parent)):
            continue
        try:
            native = Path(tempfile.mkdtemp(prefix="rasp-inla-", dir=str(parent))).resolve()
            break
        except OSError:
            continue
    if native is None:
        raise ValueError("R-INLA needs a writable ASCII working folder on the project drive. "
                         "Move the project under a writable folder with an English name.")
    try:
        for name in ("predictors.R", "predictor-model.csv", "request.json"):
            shutil.copy2(str(root/name), str(native/name))
        yield native
    finally:
        for name in ("stdout.log", "stderr.log", "inla-output.json", "inla-fits.rds"):
            if (native/name).is_file():
                shutil.copy2(str(native/name), str(root/name))
        # Only remove this newly created directory, never the input project.
        if native.resolve() == native and native.parent == parent.resolve() and native.name.startswith("rasp-inla-") and native != root and native not in root.parents:
            shutil.rmtree(str(native))


def validate_input(path):
    rows, seen, groups, geography = [], set(), {}, {}
    for line, row in read_csv(path, COLUMNS, include_lines=True):
        if not all(row[k] for k in COLUMNS[:3]) or (row["clade"], row["region"]) in seen:
            raise ValueError("Predictor line %s requires unique (clade, region) and non-empty taxon labels." % line)
        seen.add((row["clade"], row["region"]))
        if row["clade"] in groups and groups[row["clade"]] != row["taxon"]:
            raise ValueError("Clade %s at line %s cannot change taxonomic group between regions." % (row["clade"], line))
        groups[row["clade"]] = row["taxon"]
        for field in COLUMNS[3:]:
            row[field] = number(row[field], "%s at predictor line %s" % (field, line), positive=field not in ("immigration", "emigration"))
        shape = tuple(row[k] for k in ("area", "isolation", "perimeter"))
        if row["region"] in geography and geography[row["region"]] != shape:
            raise ValueError("Region %s at line %s must have consistent area, isolation and perimeter across clades." % (row["region"], line))
        geography[row["region"]] = shape
        rows.append(row)
    if len(rows) < 8 or len(set(groups.values())) < 2 or len(geography) < 3:
        raise ValueError("Provide at least 8 observations, 2 taxonomic groups and 3 regions.")
    return rows


def analyze(config, directory, rscript, library, progress=None):
    if set(config) - {'related_assembly'} != {"data_file", "log_base", "precision_prior_scale", "threads"}:
        raise ValueError("Unknown or incomplete geographic predictor settings.")
    from application.services.regional_study_service import validate_related_assembly
    validate_related_assembly(config)
    if config["log_base"] not in ("e", "10"):
        raise ValueError("Select natural or base-10 logarithms.")
    number(config["precision_prior_scale"], "Precision prior scale", True)
    if type(config["threads"]) is not int or not 1 <= config["threads"] <= 256:
        raise ValueError("INLA threads must be between 1 and 256.")
    root, records = stage_inputs(directory, config, {"predictor-input.csv": config["data_file"]})
    rows = validate_input(root/"predictor-input.csv")
    with (root/"predictor-model.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    records.append(dict(path="predictor-model.csv", sha256=digest(root/"predictor-model.csv"), original_path="Validated input"))
    script = Path(__file__).resolve().parents[2]/"infrastructure/regional_assembly/predictors.R"
    shutil.copy2(str(script), str(root/"predictors.R"))
    if progress:
        progress(5, 100, "Fitting immigration and emigration using R-INLA...")
    with native_workspace(root) as native:
        env = build_r_subprocess_environment(library)
        temp = native/"temp"
        temp.mkdir()
        env.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))
        proc = cancellable_run([str(rscript), "--vanilla", str(native/"predictors.R"),
                               str(native/"predictor-model.csv"), str(native/"request.json"), str(native/"inla-output.json")],
                              cwd=str(native), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              creationflags=no_console_creationflags())
        for name, value in (("stdout.log", proc.stdout), ("stderr.log", proc.stderr)):
            (native/name).write_bytes(value or b"")
    check_cancelled()
    if proc.returncode:
        detail = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace")
        raise RuntimeError("R-INLA failed; no substitute model was run.\n" + detail[-6000:])
    result = read_json(root/"inla-output.json")
    if (result.get("format"), result.get("status")) != ("rasp5-regional-inla-v1", "completed"):
        raise ValueError("Unknown or incomplete R-INLA output.")
    records.append(dict(path="inla-output.json", sha256=digest(root/"inla-output.json"), original_path="R-INLA output"))
    engine = dict(result["engine"], rscript_sha256=digest(rscript), runner_sha256=digest(root/"predictors.R"))
    tables = []
    for key, title in (("coefficients", "Effects and 95% credible intervals"), ("partial", "Partial fits"),
                       ("fitted", "Fitted observations"), ("hyperparameters", "Precision parameters"),
                       ("correlations", "Predictor correlations"), ("vif", "Collinearity diagnostics"),
                       ("transformations", "Saved transformations")):
        if not isinstance(result[key], list) or not result[key]:
            raise ValueError("Missing R-INLA table: " + key)
        tables.append(dict(name=key, title=title, columns=list(result[key][0]), rows=result[key]))
    charts = []
    for response in ("immigration", "emigration"):
        for predictor in ("area", "isolation", "total_branch_length"):
            points = [r for r in result["partial"] if r["response"] == response and r["predictor"] == predictor]
            charts.append(dict(kind="xy", title=response.title()+" | "+predictor,
                xlabel="Standardized log " + predictor, ylabel="Predicted %s(count)" % ("ln" if config["log_base"] == "e" else "log10"),
                note="Population partial fit; other standardized predictors = 0; 95% credible interval",
                series=[dict(name="Posterior mean", rows=[dict(x=r["x"], median=r["mean"], low=r["low"], high=r["high"]) for r in points])]))
    warnings = ("Jiang et al. 2026, Methods p.11: separate Gaussian Bayesian mixed models of logged immigration/emigration, "
        "with log-transformed standardized area, isolation and total branch length; taxonomic group has an IID random intercept. "
        "Perimeter is screened but omitted from the final three-predictor model, as in the paper. "
        "Zero responses are replaced with 1, not all responses shifted by 1. "
        "The paper's Gamma precision scale 0.5 corresponds to INLA rate 2. "
        "The actual selected scale and converted rate are saved in the engine metadata. "
        "The paper does not specify logarithm base or fixed-effect priors; the selected base and explicit INLA priors are recorded, "
        "so this is not a claim of exact numerical reproduction of the authors' unavailable script. "
        "Total branch length is supplied marginal-probability-weighted lineage time, NOT unweighted tree length or a substituted BSM median. "
        "Both regionalization schemes can be run as separate input tables. Zero counts: %s. " % result["zero_counts"])
    if any(r["vif"] is None or r["vif"] > 10 for r in result["vif"] if r["stage"] == "final model"):
        warnings += "High final-model collinearity: individual coefficients may be unstable. "
    if progress:
        progress(95, 100, "Saving geographic predictor results...")
    return save_study(root, "geographic_predictors", config, records, tables, charts, warnings, engine)
