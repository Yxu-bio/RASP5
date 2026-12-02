"""Re-evaluate with byte-identical serialized R tree to isolate branch rounding."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from run_biogeo_rs_r_parity import ROOT,RUNTIME,dump,snapshot,compare,load_input
from run_biogeo_rs_r_crosscheck import parameter_rows
from infrastructure.biogeo_rs.cli import read_key_values
from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from infrastructure.biogeo_rs.posteriors import BiogeoRSSingleModelPosteriorParser
from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.process_launch import no_console_creationflags


def run_direction(audit,case,base,direction):
    status=json.loads((case/'status.json').read_text(encoding='utf-8-sig'));model=status['model']
    out=base/case.name/direction;out.mkdir(parents=True)
    record={'case':case.name,'direction':direction,'status':'running','identical_serialized_tree':True}
    try:
        original=case/'rust/biogeo-rs-single';service=BiogeoRSSingleModelService()
        request=read_key_values((original/'analysis.tsv').read_text(encoding='utf-8'))
        request={k:v for k,v in request.items() if not k.startswith('optimization_')}
        params=parameter_rows(original/'parameters.tsv',True)
        if direction=='at_r':
            values={r['']:float(r['est']) for r in parameter_rows(case/'r/params.tsv')}
            rresult=case/'r/bgb_result.json'
        else:
            values={r['name']:float(r['value']) for r in parameter_rows(original/'result/resolved-parameters.tsv',True) if r['value']}
            retry=audit/'cross_retry_socket'/case.name/'r_at_rust/bgb_result.json'
            rresult=retry if retry.is_file() else audit/'cross_evaluation_002242'/case.name/'r_at_rust/bgb_result.json'
        fixed={r['name']:values[r['name']] for r in params if r['mode']=='free'}
        for row in params:
            if row['name'] in fixed:row.update(mode='fixed',value=repr(fixed[row['name']]))
        parameter=out/'parameters.tsv'
        with parameter.open('w',encoding='utf-8',newline='') as f:
            f.write('biogeo-parameter-table-v1\n');w=csv.DictWriter(f,fieldnames=list(params[0]),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(params)
        request.update(mode='evaluate',tree=str(case/'r/input_tree.nwk'),ranges=str((original/request['ranges']).resolve()),
            parameters=str(parameter),min_branch_length='0.000001')
        req=out/'analysis.tsv';service.inputs._write_kv(req,request.items())
        result=out/'rust_result'
        service.cli.run(['--error-format','tsv','analysis-run','--request',str(req),'--output-dir',str(result)],
            stdout_path=out/'stdout.tsv',stderr_path=out/'stderr.log')
        if not rresult.is_file():
            fixedpath=out/'fixed.json';dump(fixedpath,fixed);rdir=out/'r';rdir.mkdir();rresult=rdir/'bgb_result.json'
            command=[str(RUNTIME/'bin/Rscript.exe'),'--vanilla',str(ROOT/'tools/biogeo_rs_r_parity_probe.R'),
                '--tree',str(case/'r/input_tree.nwk'),'--geog',str(case/'r/geog.data'),'--areas',str(case/'r/areas.json'),
                '--model',model.replace('+',''),'--max_range_size',str(status['max_range_size']),
                '--include_null_range','TRUE' if status['include_null_range'] else 'FALSE',
                '--null_range_mode','include' if status['include_null_range'] else 'exclude',
                '--lib',str(RUNTIME/'site-library'),'--out',str(rresult),'--fixed',str(fixedpath)]
            env=build_r_subprocess_environment(RUNTIME/'site-library');env['RASP_PARITY_WRAPPER']=str(ROOT/'engines/biogeobears/bgb_runner.R')
            with (rdir/'stdout.log').open('w',encoding='utf-8') as stdout,(rdir/'stderr.log').open('w',encoding='utf-8') as stderr:
                process=subprocess.run(command,env=env,stdout=stdout,stderr=stderr,creationflags=no_console_creationflags())
            if process.returncode:raise RuntimeError((rdir/'stderr.log').read_text(encoding='utf-8',errors='replace'))
        from ete3 import Tree
        from infrastructure.tree.tree_reader import TreeReader
        tree=Tree(TreeReader().read_tree(str(case/'r/input_tree.nwk')),format=1)
        rs=BiogeoRSSingleModelPosteriorParser(service.cli.executable.parent/'schemas').parse(result,tree,model)
        rr=BioGeoBEARSOutputParser().parse(reference_tree=tree,output_json_path=rresult)
        record['comparison']=compare(snapshot(rs),snapshot(rr),kind='fixed')
        record.update(status='completed',r_result=str(rresult),rust_result=str(result))
    except Exception as exc:record.update(status='not_comparable',error=str(exc))
    dump(out/'comparison.json',record);print(case.name,direction,record['status'],record.get('comparison',{}).get('delta_loglik'),flush=True)
    return record


if __name__=='__main__':
    audit=Path(sys.argv[1]);base=audit/'identical_tree_cross';base.mkdir()
    os.environ['TEMP']=os.environ['TMP']=str(audit/'tmp')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='2'
    cases=[p for p in (audit/'fits').iterdir() if not p.name.startswith('rosa_') and (p/'r/params.tsv').exists()]
    records=[run_direction(audit,c,base,d) for c in sorted(cases) for d in ('at_r','at_rust')]
    dump(base/'summary.json',records)
