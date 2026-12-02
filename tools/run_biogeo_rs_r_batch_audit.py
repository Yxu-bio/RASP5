"""Exercise both production six-model workflows with matched scientific inputs."""
import argparse
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path
from run_biogeo_rs_r_parity import ROOT, RUNTIME, dump, load_input, configure_r
from application.services.biogeo_rs_model_service import BiogeoRSModelService
from application.services.biogeobears_model_test_service import BioGeoBEARSModelTestService
from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
import json


def run_case(base,data,include,iterations=None,rust_only=False):
    out=base/(data['name']+('_include' if include else '_exclude'))
    out.mkdir(parents=True)
    tree,matrix=load_input(data['tree'],data['matrix'])
    record={'dataset':data['name'],'include_null_range':include}
    record['controlled_max_iterations']=iterations
    for backend in (('rust',) if rust_only else ('rust','r')):
        try:
            if backend=='rust':
                service=BiogeoRSModelService()
                config=service.default_config(len(data['areas']))
                config.max_range_size=data['max_areas']
                config.include_null_range=include
                config.comparison_criterion='aicc'
                if iterations is not None: config.optimization_max_iterations=iterations
                result=service.analyze(tree=tree,matrix=matrix,source_tree_path=data['tree'],
                    config=config,run_directory=out/'rust')
            else:
                service=BioGeoBEARSAnalysisService(rscript_path=RUNTIME/'bin/Rscript.exe',
                    wrapper_script_path=ROOT/'engines/biogeobears/bgb_runner.R',
                    site_library_path=RUNTIME/'site-library',work_root=out/'r')
                config=configure_r(data['areas'],data['rows'],'DEC',include,data['max_areas'])
                result=BioGeoBEARSModelTestService(service).analyze(
                    tree=tree,matrix=matrix,config=config,run_name_prefix='six_models')
            record[backend]={'status':'completed','rows':[asdict(row) for row in result.rows],
                'best_model':result.best_model_name,'criterion':result.criterion_used,
                'warnings':result.warnings,'version':result.engine_version,'sha256':result.engine_sha256}
        except Exception as exc:
            record[backend]={'status':'failed','error':str(exc)}
        dump(out/'comparison.json',record)
    print(out.name,[(k,record[k].get('best_model',record[k]['status'])) for k in ('rust','r') if k in record],flush=True)
    return record


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('audit',type=Path)
    p.add_argument('--datasets',nargs='+',default=['toy','psychotria']);p.add_argument('--jobs',type=int,default=2)
    p.add_argument('--iterations',type=int);p.add_argument('--rust-only',action='store_true')
    a=p.parse_args()
    os.environ['TEMP']=os.environ['TMP']=str(a.audit/'tmp');tempfile.tempdir=str(a.audit/'tmp')
    for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'): os.environ[key]='2'
    data=json.loads((a.audit/'plan.json').read_text(encoding='utf-8'))['datasets']
    base=a.audit/('batch_workflows' if a.iterations is None else 'batch_iterations_%s'%a.iterations);base.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        futures=[pool.submit(run_case,base,d,inc,a.iterations,a.rust_only) for d in data if d['name'] in a.datasets for inc in (False,True)]
        records=[f.result() for f in as_completed(futures)]
    dump(base/'summary.json',records)
