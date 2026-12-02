"""Bounded large-data evaluation at retained Rust rates; no further optimization."""
import json
import os
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor,as_completed
from run_biogeo_rs_r_parity import ROOT,RUNTIME,dump,load_input,compare,snapshot
from run_biogeo_rs_r_crosscheck import parameter_rows
from infrastructure.biogeo_rs.cli import read_key_values
from infrastructure.biogeo_rs.posteriors import BiogeoRSSingleModelPosteriorParser
from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.process_launch import no_console_creationflags


def run_case(case,base,tree):
    out=base/case.name;out.mkdir();status=json.loads((case/'status.json').read_text(encoding='utf-8'))
    record={'case':case.name,'status':'running','meaning':'Fixed parameter evaluation, not a completed large-data optimization comparison'}
    dump(out/'comparison.json',record)
    try:
        rust=case/'rust/biogeo-rs-single';fit=rust/'result'
        params={r['name']:float(r['value']) for r in parameter_rows(fit/'resolved-parameters.tsv',True) if r['value']}
        free=[r['name'] for r in parameter_rows(rust/'parameters.tsv',True) if r['mode']=='free']
        fixed=out/'fixed.json';dump(fixed,{k:params[k] for k in free})
        result=out/'bgb_result.json'
        command=[str(RUNTIME/'bin/Rscript.exe'),'--vanilla',str(ROOT/'tools/biogeo_rs_r_parity_probe.R'),
            '--tree',str(case/'r/input_tree.nwk'),'--geog',str(case/'r/geog.data'),'--areas',str(case/'r/areas.json'),
            '--model',status['model'].replace('+',''),'--max_range_size','4','--include_null_range','FALSE',
            '--null_range_mode','exclude','--lib',str(RUNTIME/'site-library'),'--out',str(result),'--fixed',str(fixed)]
        env=build_r_subprocess_environment(RUNTIME/'site-library');env['RASP_PARITY_WRAPPER']=str(ROOT/'engines/biogeobears/bgb_runner.R')
        with (out/'stdout.log').open('w',encoding='utf-8') as stdout,(out/'stderr.log').open('w',encoding='utf-8') as stderr:
            p=subprocess.Popen(command,env=env,stdout=stdout,stderr=stderr,creationflags=no_console_creationflags())
            try:code=p.wait(timeout=600)
            except subprocess.TimeoutExpired:
                subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    creationflags=no_console_creationflags());p.wait();raise RuntimeError('Large fixed evaluation exceeded 600 seconds')
        if code:raise RuntimeError((out/'stderr.log').read_text(encoding='utf-8',errors='replace'))
        rs=BiogeoRSSingleModelPosteriorParser(ROOT/'engines/biogeo-rs/dev-posteriors-20260927/schemas').parse(fit,tree,status['model'])
        rr=BioGeoBEARSOutputParser().parse(reference_tree=tree,output_json_path=result)
        record['comparison']=compare(snapshot(rs),snapshot(rr),kind='fixed');record['status']='completed'
    except Exception as exc:record.update(status='not_comparable',error=str(exc))
    dump(out/'comparison.json',record);print(case.name,record['status'],record.get('comparison',{}).get('delta_loglik'),flush=True)
    return record


if __name__=='__main__':
    audit=Path(sys.argv[1]);base=audit/'large_fixed';base.mkdir()
    os.environ['TEMP']=os.environ['TMP']=str(audit/'tmp')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='2'
    plan=json.loads((audit/'plan.json').read_text(encoding='utf-8'));data=next(d for d in plan['datasets'] if d['name']=='rosa')
    tree,_=load_input(data['tree'],data['matrix'])
    cases=[p for p in (audit/'fits').glob('rosa_*_exclude') if (p/'rust/biogeo-rs-single/result/metadata.tsv').is_file()]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(run_case,c,base,tree) for c in cases];records=[f.result() for f in as_completed(jobs)]
    dump(base/'summary.json',records)
