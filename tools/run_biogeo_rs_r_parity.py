"""Reproducible cross-backend audit. Scientific inputs/artifacts are created on D:."""
import argparse
import copy
import csv
import hashlib
import json
import math
import os
import shutil
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))
sys.path.insert(0, str(ROOT))
from ete3 import Tree
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.tree_reader import TreeReader
from infrastructure.biogeo_rs.cli import read_key_values
from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
from domain.models.sbgb_config import SBGBConfig

MODELS = ("DEC","DEC+J","DIVALIKE","DIVALIKE+J","BAYAREALIKE","BAYAREALIKE+J")
RUNTIME = ROOT / "engines/R"
THRESHOLDS = {"fixed_loglik_abs":1e-6,"fixed_probability_abs":1e-5,
              "optimized_loglik_abs":1e-3,"optimized_probability_abs":1e-3}


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def canonical(state):
    return "null" if state in ("_", "*", "/", "null", "NULL", "", "\u2205") else str(state).replace("+", "")


def snapshot(result):
    nodes = {}
    for key, node in result.node_results.items():
        probabilities = node.branch_top_supports or node.state_supports
        nodes[key] = {canonical(k): float(v)/100 for k,v in probabilities.items()}
    full_states=result.model_statistics.get('full_state_order') or result.state_order
    expected=['|'.join(sorted(node.get_leaf_names())) for node in result.reference_tree.traverse() if not node.is_leaf()]
    return {"statistics": result.model_statistics, "nodes": nodes,
            "state_dictionary":sorted(set(canonical(s) for s in full_states)),"expected_clades":sorted(expected),
            "effective":result.effective_parameters, "warnings":result.parse_warnings}


def compare(a,b,kind='optimized',require_likelihood=True):
    keys_a,keys_b = set(a["nodes"]),set(b["nodes"])
    diffs, tv, map_matches = [],[],[]
    for key in sorted(keys_a & keys_b):
        x,y = a["nodes"][key],b["nodes"][key]
        if not x or not y:continue
        states = set(x)|set(y)
        d = [abs(x.get(s,0)-y.get(s,0)) for s in states]
        diffs.extend(d)
        tv.append(sum(d)/2)
        mx,my = max(x.values()),max(y.values())
        map_matches.append(bool({s for s in x if x[s]>=mx-1e-6} & {s for s in y if y[s]>=my-1e-6}))
    la,lb = a["statistics"].get("log_likelihood"), b["statistics"].get("log_likelihood")
    issues=[]
    if not keys_a or keys_a!=keys_b:issues.append('missing_or_mismatched_clades')
    for label,data in [('a',a),('b',b)]:
        if set(data.get('expected_clades',[]))!=set(data['nodes']):issues.append(label+'_expected_clade_coverage')
        states=data.get('state_dictionary')
        if not states:issues.append(label+'_missing_state_dictionary')
        for values in data['nodes'].values():
            if (not values or any(not math.isfinite(v) or v < -1e-12 for v in values.values())
                    or abs(sum(values.values())-1)>1e-7):issues.append(label+'_invalid_probabilities');break
            if states and not set(values)<=set(states):issues.append(label+'_unknown_state');break
    if a.get('state_dictionary')!=b.get('state_dictionary'):issues.append('different_state_dictionaries')
    delta=float(la)-float(lb) if la is not None and lb is not None else None
    if require_likelihood and (delta is None or not math.isfinite(delta)):issues.append('missing_or_invalid_loglik')
    maximum=max(diffs) if diffs else None
    tolerance=THRESHOLDS[kind+'_probability_abs']
    numerical=(maximum is not None and maximum<=tolerance and
        (not require_likelihood or (delta is not None and abs(delta)<=THRESHOLDS[kind+'_loglik_abs'])))
    return {"loglik_a":la,"loglik_b":lb,"delta_loglik":delta,
            "clades_a":len(keys_a),"clades_b":len(keys_b),"clades_identical":keys_a==keys_b,
            "max_probability_difference":maximum,
            "mean_total_variation":sum(tv)/len(tv) if tv else None,
            "map_agree":sum(map_matches),"map_compared":len(map_matches),
            "validation_issues":sorted(set(issues)),"threshold_kind":kind,
            "verdict":'unavailable' if issues else ('within_tolerance' if numerical else 'outside_tolerance')}


def load_input(tree_path,matrix_path):
    return Tree(TreeReader().read_tree(str(tree_path)),format=1), CsvMatrixReader().read(str(matrix_path))


def r_service(root):
    return BioGeoBEARSAnalysisService(
        rscript_path=RUNTIME/"bin/Rscript.exe",
        wrapper_script_path=ROOT/"tools/biogeo_rs_r_parity_probe.R",
        site_library_path=RUNTIME/"site-library",work_root=root)


def configure_r(area_names,rows,model,include,max_areas):
    ranges=["".join(a for a,b in zip(area_names,bits) if str(b)=="1") for _,bits in rows]
    config=SBGBConfig.default_for_areas(area_names,ranges)
    config.max_areas=max_areas
    config.include_null_range=include
    config.null_range_mode="include" if include else "exclude"
    config.model_name=model.replace("+","")
    config.cores=2
    config.refresh_range_lists()
    return config


def run_case(base,data,model,include):
    name=data["name"]+"_"+model+("_include" if include else "_exclude")
    out=base/name
    out.mkdir()
    started=time.monotonic()
    record={"case":name,"dataset":data["name"],"model":model,"include_null_range":include,
            "max_range_size":data["max_areas"],"status":"running"}
    dump(out/"status.json",record)
    try:
        tree,matrix=load_input(data["tree"],data["matrix"])
        rust=BiogeoRSSingleModelService()
        config=copy.deepcopy(data["config"])
        config.selected_model=model
        config.include_null_range=include
        config.max_range_size=data["max_areas"]
        try:
            rs=rust.analyze(tree=tree,matrix=matrix,source_tree_path=data["tree"],
                            config=config,run_directory=out/"rust")
            rs_snap=snapshot(rs)
            dump(out/"rust_snapshot.json",rs_snap)
            record["rust_status"]="completed"
        except Exception as exc:
            record["rust_status"]="failed"
            record["rust_error"]=str(exc)
            rs=None
        rc=configure_r(data["areas"],data["rows"],model,include,data["max_areas"])
        service=r_service(out)
        rr=service.analyze(tree=tree,matrix=matrix,config=rc,run_name="r")
        r_snap=snapshot(rr)
        dump(out/"r_snapshot.json",r_snap)
        record["r_status"]="completed"
        if rs is not None:
            record["comparison"]=compare(rs_snap,r_snap)
        record["status"]="completed" if rs is not None else "not_comparable"
    except Exception as exc:
        record["status"]="failed"
        record["error"]=str(exc)
        (out/"traceback.txt").write_text(traceback.format_exc(),encoding="utf-8")
    record["seconds"]=time.monotonic()-started
    dump(out/"status.json",record)
    print(name,record["status"],record.get("comparison",{}).get("delta_loglik"),flush=True)
    return record


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path)
    parser.add_argument("--datasets",nargs="+",default=["toy","psychotria","rosa"])
    parser.add_argument("--jobs",type=int,default=4)
    args=parser.parse_args()
    output=args.output or Path("D:/RASP5_Rust_R_Full_Audit")/datetime.now().strftime("%Y%m%d_%H%M%S")
    output.mkdir(parents=True,exist_ok=True)
    temp=output/"tmp"
    temp.mkdir(exist_ok=True)
    os.environ["TEMP"]=os.environ["TMP"]=str(temp)
    import tempfile
    tempfile.tempdir=str(temp)
    os.environ["RASP_PARITY_WRAPPER"]=str(ROOT/"engines/biogeobears/bgb_runner.R")
    for name in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):
        os.environ[name]="2"
    inputs=output/"inputs"
    inputs.mkdir(exist_ok=True)
    sources={}
    if "toy" in args.datasets:
        tree=inputs/"toy.tree"
        matrix=inputs/"toy.csv"
        tree.write_text("(((t1:1,t2:1):1,(t3:1,t4:1):1):1,((t5:1,t6:1):1,(t7:1,t8:1):1):1);\n")
        matrix.write_text("Taxon,State\nt1,A\nt2,AB\nt3,B\nt4,C\nt5,AC\nt6,C\nt7,BC\nt8,A\n")
        sources["toy"]=(tree,matrix)
    if "psychotria" in args.datasets:
        source=ROOT/"examples/Psychotria/Trees_States"
        sources["psychotria"]=(source/"Psychotria.tree",source/"distribution.csv")
    if "rosa" in args.datasets:
        source=Path.home()/"Desktop"
        sources["rosa"]=(source/"Rosa_BioGeoBEARS.tre",source/"distribution-nuclear.csv")
    datasets=[]
    for name,(tree,matrix) in sources.items():
        directory=inputs/name
        directory.mkdir()
        shutil.copy2(str(tree),str(directory/tree.name))
        shutil.copy2(str(matrix),str(directory/matrix.name))
        tree,matrix=directory/tree.name,directory/matrix.name
        tr,ma=load_input(tree,matrix)
        service=BiogeoRSSingleModelService()
        areas,rows=service.inputs.dataset_builder._collect_area_names_and_rows(ma)
        service.inputs.dataset_builder._validate_tree_and_matrix(tr,rows)
        data={"name":name,"tree":str(tree),"matrix":str(matrix),"areas":areas,"rows":rows,
              "max_areas":min(4,len(areas)),"tips":len(tr),"config":service.default_config(len(areas))}
        datasets.append(data)
        print("INPUT",name,len(tr),areas,flush=True)
    dump(output/"plan.json",{"datasets":[{k:v for k,v in d.items() if k!="config"} for d in datasets],
                             "thresholds":THRESHOLDS,"jobs":args.jobs,"R_cores_per_job":2,
                             "scope":"six-model default optimization and fitted ancestral probabilities"})
    cases=output/"fits"
    cases.mkdir(exist_ok=True)
    records=[]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures=[pool.submit(run_case,cases,d,m,inc) for d in datasets for inc in (False,True) for m in MODELS]
        for future in as_completed(futures):
            records.append(future.result())
            dump(output/"fit_summary.json",records)
    print("OUTPUT",output,flush=True)


if __name__=="__main__":
    main()
