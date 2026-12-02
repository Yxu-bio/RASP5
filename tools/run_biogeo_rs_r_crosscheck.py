"""Cross-evaluate fitted parameters to separate optimizer and likelihood differences."""
import argparse
import csv
import json
import os
import subprocess
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from run_biogeo_rs_r_parity import (
    ROOT,RUNTIME,dump,snapshot,compare,load_input,BiogeoRSSingleModelService,
)
from infrastructure.biogeo_rs.cli import read_key_values
from infrastructure.biogeo_rs.posteriors import BiogeoRSSingleModelPosteriorParser
from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.process_launch import no_console_creationflags


def parameter_rows(path, rust=False):
    with path.open(encoding="utf-8-sig",newline="") as f:
        if rust:
            f.readline()
        return list(csv.DictReader(f,delimiter="\t"))


def run_case(case, base):
    status=json.loads((case/"status.json").read_text(encoding="utf-8"))
    out=base/case.name
    out.mkdir(exist_ok=True)
    record={"case":case.name}
    try:
        work=case/"rust/biogeo-rs-single"
        request=read_key_values((work/"analysis.tsv").read_text(encoding="utf-8"))
        tree_path=(work/request["tree"]).resolve()
        from ete3 import Tree
        from infrastructure.tree.tree_reader import TreeReader
        tree=Tree(TreeReader().read_tree(str(tree_path)),format=1)
        r_params={row[""]:float(row["est"]) for row in parameter_rows(case/"r/params.tsv")}
        rs_params={row["name"]:float(row["value"]) for row in parameter_rows(
            work/"result/resolved-parameters.tsv",True) if row["value"]}
        source=parameter_rows(work/"parameters.tsv",True)
        free=[row["name"] for row in source if row["mode"]=="free"]
        record["r_parameters"]={k:r_params[k] for k in ("d","e","j")}
        record["rust_parameters"]={k:rs_params[k] for k in ("d","e","j")}
        # Evaluate the Rust scientific model at R's fitted rates without optimization.
        for row in source:
            if row["name"] in free:
                row["mode"]="fixed"
                row["value"]=repr(r_params[row["name"]])
        parameter_path=out/"r_estimates.tsv"
        with parameter_path.open("w",encoding="utf-8",newline="") as f:
            f.write("biogeo-parameter-table-v1\n")
            writer=csv.DictWriter(f,fieldnames=list(source[0]),delimiter="\t",lineterminator="\n")
            writer.writeheader(); writer.writerows(source)
        for key in ("tree","ranges")+tuple(BiogeoRSSingleModelService().inputs.MODIFIERS):
            if key in request:
                request[key]=str((work/request[key]).resolve())
        request["mode"]="evaluate"
        for key in list(request):
            if key.startswith("optimization_"):
                request.pop(key)
        request["min_branch_length"]="0.000001"
        request["parameters"]=str(parameter_path)
        reqpath=out/"at_r_estimates.tsv"
        BiogeoRSSingleModelService().inputs._write_kv(reqpath,request.items())
        cli=BiogeoRSSingleModelService().cli
        rust_out=out/"rust_at_r"
        cli.run(["--error-format","tsv","analysis-run","--request",str(reqpath),"--output-dir",str(rust_out)],
                stdout_path=out/"rust.stdout.tsv",stderr_path=out/"rust.stderr.log")
        rust_at_r=BiogeoRSSingleModelPosteriorParser(cli.executable.parent/"schemas").parse(
            rust_out,tree,status["model"])
        rust_snap=snapshot(rust_at_r)
        dump(out/"rust_at_r.json",rust_snap)
        r_snap=json.loads((case/"r_snapshot.json").read_text(encoding="utf-8"))
        record["rust_at_r_vs_r"]=compare(rust_snap,r_snap,kind='fixed')
        # Evaluate the R model at Rust's fitted rates; all preset relations stay intact.
        fixed=out/"rust_estimates.json"
        dump(fixed,{k:rs_params[k] for k in free})
        r_out=out/"r_at_rust"
        r_out.mkdir()
        cmd=[str(RUNTIME/"bin/Rscript.exe"),"--vanilla",str(ROOT/"tools/biogeo_rs_r_parity_probe.R"),
             "--tree",str(case/"r/input_tree.nwk"),"--geog",str(case/"r/geog.data"),
             "--areas",str(case/"r/areas.json"),"--model",status["model"].replace("+",""),
             "--max_range_size",str(status["max_range_size"]),
             "--include_null_range","TRUE" if status["include_null_range"] else "FALSE",
             "--null_range_mode","include" if status["include_null_range"] else "exclude",
             "--lib",str(RUNTIME/"site-library"),"--out",str(r_out/"bgb_result.json"),
             "--fixed",str(fixed)]
        env=build_r_subprocess_environment(RUNTIME/"site-library")
        env["RASP_PARITY_WRAPPER"]=str(ROOT/"engines/biogeobears/bgb_runner.R")
        with (r_out/"stdout.log").open("w",encoding="utf-8") as stdout,(r_out/"stderr.log").open("w",encoding="utf-8") as stderr:
            result=subprocess.run(cmd,env=env,stdout=stdout,stderr=stderr,creationflags=no_console_creationflags())
        if result.returncode:
            raise RuntimeError((r_out/"stderr.log").read_text(encoding="utf-8",errors="replace"))
        rr=BioGeoBEARSOutputParser().parse(reference_tree=tree,output_json_path=r_out/"bgb_result.json")
        rr_snap=snapshot(rr)
        dump(out/"r_at_rust.json",rr_snap)
        rust_fitted=BiogeoRSSingleModelPosteriorParser(cli.executable.parent/"schemas").parse(
            work/"result",tree,status["model"])
        record["r_at_rust_vs_rust"]=compare(rr_snap,snapshot(rust_fitted),kind='fixed')
        record["status"]="completed"
    except Exception as exc:
        record["status"]="failed"; record["error"]=str(exc)
    dump(out/"comparison.json",record)
    print(case.name,record["status"],record.get("rust_at_r_vs_r",{}).get("delta_loglik"),flush=True)
    return record


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("audit",type=Path)
    parser.add_argument("--datasets",nargs="+",default=["toy","psychotria"])
    parser.add_argument("--jobs",type=int,default=2)
    args=parser.parse_args()
    temp=args.audit/"tmp"
    os.environ["TEMP"]=os.environ["TMP"]=str(temp)
    os.environ["OMP_NUM_THREADS"]=os.environ["OPENBLAS_NUM_THREADS"]=os.environ["MKL_NUM_THREADS"]="2"
    base=args.audit/("cross_evaluation_"+datetime.now().strftime("%H%M%S"))
    base.mkdir(exist_ok=True)
    cases=[p.parent for p in (args.audit/"fits").glob("*/status.json")
           if json.loads(p.read_text(encoding="utf-8")).get("dataset") in args.datasets
           and (p.parent/"r/params.tsv").is_file()]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures=[pool.submit(run_case,p,base) for p in cases if not (base/p.name/"comparison.json").exists()]
        for f in as_completed(futures):
            f.result()
    summaries=[json.loads(p.read_text(encoding="utf-8")) for p in base.glob("*/comparison.json")]
    dump(base/"summary.json",summaries)


if __name__=="__main__":
    main()
