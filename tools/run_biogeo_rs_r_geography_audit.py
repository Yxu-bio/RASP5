"""Fixed-parameter likelihood/posterior checks for directed and stratified geography."""
import argparse
import csv
import inspect
import io
import json
import os
import subprocess
import tempfile
from pathlib import Path
from run_biogeo_rs_r_parity import ROOT,RUNTIME,MODELS,dump,compare,snapshot,load_input,configure_r,r_service
from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from infrastructure.biogeo_rs.cli import read_key_values
from infrastructure.biogeo_rs.visual_strata import FORMAT
from infrastructure.biogeo_rs.posteriors import BiogeoRSSingleModelPosteriorParser
from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.process_launch import no_console_creationflags


def run_case(audit,base,model,include,scenario):
    out=base/(scenario+'_'+model+('_include' if include else '_exclude'));out.mkdir()
    record={'model':model,'include_null_range':include,'scenario':scenario,'status':'running'}
    try:
        treepath=audit/'inputs/toy/toy.tree';matrixpath=audit/'inputs/toy/toy.csv'
        tree,matrix=load_input(treepath,matrixpath);service=BiogeoRSSingleModelService()
        areas,rows=service.inputs.dataset_builder._collect_area_names_and_rows(matrix)
        config=service.default_config(3);config.selected_model=model;config.include_null_range=include
        young=[[1,2,9],[3,1,1],[4,5,1]];old=[[1,2,1],[3,1,9],[4,5,1]]
        boundary=1.0 if scenario=='node_boundary' else 1.5
        periods=[{'oldest_age':4,'matrix':young}] if scenario=='directed' else [
            {'oldest_age':boundary,'matrix':young},{'oldest_age':4,'matrix':old}]
        config.visual_strata={'format':FORMAT,'areas':areas,'periods':periods}
        fixed={'d':0.15,'e':0.08,'j':0.12 if '+J' in model else 0}
        text=config.parameter_tables[model];header,body=text.split('\n',1)
        parsed=list(csv.DictReader(io.StringIO(body),delimiter='\t'))
        for row in parsed:
            if row['name'] in fixed:row.update(mode='fixed',value=str(fixed[row['name']]))
        buf=io.StringIO();buf.write(header+'\n')
        writer=csv.DictWriter(buf,fieldnames=list(parsed[0]),delimiter='\t',lineterminator='\n');writer.writeheader();writer.writerows(parsed)
        config.parameter_tables[model]=buf.getvalue()
        rust=out/'rust';rust.mkdir()
        request,_=service._prepare_request(tree,matrix,treepath,config,rust)
        values=read_key_values(request.read_text(encoding='utf-8'))
        values={k:v for k,v in values.items() if not k.startswith('optimization_')}
        values.update(mode='evaluate',min_branch_length='0.000001')
        service.inputs._write_kv(request,values.items())
        output=rust/'result';service.cli.run(['--error-format','tsv','analysis-run','--request',str(request),'--output-dir',str(output)],
            stdout_path=rust/'stdout.tsv',stderr_path=rust/'stderr.log')
        rs=BiogeoRSSingleModelPosteriorParser(service.cli.executable.parent/'schemas').parse(output,tree,model)
        rc=configure_r(areas,rows,model,include,3)
        rc.period_times=[0]+[p['oldest_age'] for p in periods];rc.period_matrices=[p['matrix'] for p in periods]
        r=r_service(out);kwargs=rc.engine_kwargs();allowed=set(inspect.signature(r.build_run_files).parameters)
        files=r.build_run_files(tree=tree,matrix=matrix,run_name='r',**{k:v for k,v in kwargs.items() if k in allowed})
        fixedpath=out/'fixed.json';dump(fixedpath,fixed)
        command=[str(RUNTIME/'bin/Rscript.exe'),'--vanilla',str(ROOT/'tools/biogeo_rs_r_parity_probe.R'),
            '--tree',str(files.tree_path),'--geog',str(files.geog_path),'--areas',str(files.areas_json_path),
            '--model',model.replace('+',''),'--max_range_size','3','--include_null_range','TRUE' if include else 'FALSE',
            '--null_range_mode','include' if include else 'exclude','--lib',str(RUNTIME/'site-library'),
            '--out',str(files.output_json_path),'--fixed',str(fixedpath)]
        env=build_r_subprocess_environment(RUNTIME/'site-library');env['RASP_PARITY_WRAPPER']=str(ROOT/'engines/biogeobears/bgb_runner.R')
        with (out/'r/stdout.log').open('w',encoding='utf-8') as stdout,(out/'r/stderr.log').open('w',encoding='utf-8') as stderr:
            run=subprocess.run(command,env=env,stdout=stdout,stderr=stderr,creationflags=no_console_creationflags())
        if run.returncode:raise RuntimeError((out/'r/stderr.log').read_text(encoding='utf-8',errors='replace'))
        rr=BioGeoBEARSOutputParser().parse(reference_tree=tree,output_json_path=files.output_json_path)
        dump(out/'rust.json',snapshot(rs));dump(out/'r.json',snapshot(rr));record['comparison']=compare(snapshot(rs),snapshot(rr),kind='fixed')
        record['status']='completed'
    except Exception as exc:record['status']='failed';record['error']=str(exc)
    dump(out/'comparison.json',record);print(out.name,record['status'],record.get('error',''),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('audit',type=Path);a=p.parse_args()
    os.environ['TEMP']=os.environ['TMP']=str(a.audit/'tmp');tempfile.tempdir=str(a.audit/'tmp')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='2'
    base=a.audit/'geography';base.mkdir(exist_ok=True)
    for scenario in ('directed','stratified','node_boundary'):
        for include in (False,True):
            for model in MODELS:run_case(a.audit,base,model,include,scenario)
    dump(base/'summary.json',[json.loads(p.read_text(encoding='utf-8')) for p in base.glob('*/comparison.json')])
