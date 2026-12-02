"""Fixed-rate cross-engine stochastic-history audit; never refit to force agreement."""
import argparse
import csv
import json
import math
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from run_biogeo_rs_r_parity import ROOT,RUNTIME,MODELS,dump,snapshot,compare,load_input
from run_biogeo_rs_r_crosscheck import parameter_rows
from infrastructure.biogeo_rs.cli import BiogeoCLI,read_key_values
from infrastructure.biogeo_rs.posteriors import BiogeoRSSingleModelPosteriorParser
from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader
from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
from infrastructure.r_runtime_environment import build_r_subprocess_environment
from infrastructure.process_launch import no_console_creationflags

COUNTS={'d':'range_expansion','e':'local_extirpation','y':'range_copying',
        's':'subset_sympatry','v':'vicariance','j':'founder_event'}


def r_counts(directory,samples):
    counts=[dict.fromkeys(COUNTS,0) for _ in range(samples)];ids=set();fallback=0
    labels={'sympatry (y)':'y','subset (s)':'s','vicariance (v)':'v','founder (j)':'j'}
    for filename,col in [('bsm_ana_events.csv','event_type'),('bsm_clado_events.csv','clado_event_type')]:
        with (directory/filename).open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            if col not in reader.fieldnames:raise ValueError('Missing event type column: '+col)
            for row in reader:
                index=int(row['sample_id'])-1;ids.add(index)
                kind=row[col]
                if not kind or kind=='NA':continue
                if col=='clado_event_type':
                    if kind not in labels:raise ValueError('Unknown R split event: '+kind)
                    kind=labels[kind]
                elif kind not in ('d','e'):raise ValueError('Unknown R branch event: '+kind)
                counts[index][kind]+=1
                if row.get('trynum') not in (None,'NA','') and float(row['trynum'])>40000:fallback+=1
    if ids!=set(range(samples)):raise ValueError('Missing R histories')
    if any(sum(row[k] for k in ('y','s','v','j'))!=7 for row in counts):
        raise ValueError('Each 8-tip fixture history must have seven splitting events')
    return counts,fallback


def summarize_counts(rust,rrows,samples):
    from scipy import stats
    import numpy as np
    metrics={}
    for kind,field in COUNTS.items():
        x=np.array([float(row[field]) for row in rust]); y=np.array([row[kind] for row in rrows])
        if len(x)!=samples or len(y)!=samples: raise ValueError('Incomplete history count')
        se=math.sqrt(float(x.var(ddof=1)/samples+y.var(ddof=1)/samples))
        delta=float(x.mean()-y.mean())
        p=float(stats.ttest_ind(x,y,equal_var=False).pvalue) if se else (1. if delta==0 else 0.)
        metrics[kind]={'rust_mean':float(x.mean()),'r_mean':float(y.mean()),'delta':delta,
            'standard_error':se,'difference_ci95':[delta-1.96*se,delta+1.96*se],
            'welch_p':p,'ks_p':float(stats.ks_2samp(x,y).pvalue)}
    return metrics


def run_case(audit,outbase,model,include,samples):
    name=model+('_include' if include else '_exclude')
    source=audit/'fits'/('toy_'+name)
    work=source/'rust/biogeo-rs-single'
    out=outbase/name;out.mkdir(parents=True)
    record={'model':model,'include_null_range':include,'samples':samples,'status':'running',
        'diagnostic':'Fixed moderate rates; direct engine sampling accepts evaluation artifacts; GUI requires converged optimization.',
        'rates':{'d':0.15,'e':0.08,'j':0.12 if '+J' in model else 0.0}}
    dump(out/'comparison.json',record)
    try:
        request=read_key_values((work/'analysis.tsv').read_text(encoding='utf-8'))
        params=parameter_rows(work/'parameters.tsv',True)
        for row in params:
            if row['name'] in record['rates']:
                row['mode']='fixed';row['value']=str(record['rates'][row['name']])
        param=out/'parameters.tsv'
        with param.open('w',encoding='utf-8',newline='') as f:
            f.write('biogeo-parameter-table-v1\n')
            w=csv.DictWriter(f,fieldnames=list(params[0]),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(params)
        for k in ('tree','ranges'): request[k]=str((work/request[k]).resolve())
        request={k:v for k,v in request.items() if not k.startswith('optimization_')}
        request.update(mode='evaluate',parameters=str(param),min_branch_length='0.000001')
        from application.services.biogeo_rs_model_service import BiogeoRSModelService
        req=out/'analysis.tsv';BiogeoRSModelService._write_kv(req,request.items())
        cli=BiogeoCLI(ROOT/'engines/biogeo-rs/dev-bsm-v3-20260928/biogeo-cli.exe',allow_development=True)
        info,digest=cli.handshake();record['rust_engine']={'version':info['engine_version'],'sha256':digest}
        fit=out/'rust_fit'
        cli.run(['--error-format','tsv','analysis-run','--request',str(req),'--output-dir',str(fit)],
            stdout_path=out/'fit.stdout.tsv',stderr_path=out/'fit.stderr.log')
        tree,matrix=load_input(audit/'inputs/toy/toy.tree',audit/'inputs/toy/toy.csv')
        rr=BiogeoRSSingleModelPosteriorParser(cli.executable.parent/'schemas').parse(fit,tree,model)
        dump(out/'rust_snapshot.json',snapshot(rr))
        histories=out/'rust_bsm'
        cli.run(['--error-format','tsv','model-bsm','--analysis-result',str(fit),'--bsm-samples',str(samples),
            '--bsm-output-dir',str(histories),'--bsm-output-level','compact','--bsm-threads','2','--seed','29'],
            stdout_path=out/'bsm.stdout.tsv',stderr_path=out/'bsm.stderr.log')
        cli.run(['--error-format','tsv','bsm-inspect','--bsm-result',str(histories),'--deep'],
            stdout_path=out/'inspect.stdout.tsv',stderr_path=out/'inspect.stderr.log')
        rdir=out/'r';rdir.mkdir();fixed=out/'fixed.json';dump(fixed,record['rates'])
        command=[str(RUNTIME/'bin/Rscript.exe'),'--vanilla',str(ROOT/'tools/biogeo_rs_r_parity_probe.R'),
            '--tree',str(source/'r/input_tree.nwk'),'--geog',str(source/'r/geog.data'),'--areas',str(source/'r/areas.json'),
            '--model',model.replace('+',''),'--max_range_size','3','--include_null_range','TRUE' if include else 'FALSE',
            '--null_range_mode','include' if include else 'exclude','--lib',str(RUNTIME/'site-library'),
            '--out',str(rdir/'bgb_result.json'),'--fixed',str(fixed),'--bsm_outdir',str(rdir/'bsm'),
            '--bsm_nummaps',str(samples),'--bsm_seed','73','--bsm_maxnum_maps_to_try',str(samples*2)]
        env=build_r_subprocess_environment(RUNTIME/'site-library')
        env['RASP_PARITY_WRAPPER']=str(ROOT/'engines/biogeobears/bgb_runner.R')
        with (rdir/'stdout.log').open('w',encoding='utf-8') as stdout,(rdir/'stderr.log').open('w',encoding='utf-8') as stderr:
            run=subprocess.run(command,env=env,stdout=stdout,stderr=stderr,creationflags=no_console_creationflags())
        if run.returncode: raise RuntimeError((rdir/'stderr.log').read_text(encoding='utf-8',errors='replace'))
        rresult=BioGeoBEARSOutputParser().parse(reference_tree=tree,output_json_path=rdir/'bgb_result.json')
        dump(out/'r_snapshot.json',snapshot(rresult));record['fixed_comparison']=compare(snapshot(rr),snapshot(rresult),kind='fixed')
        rc,fallback=r_counts(rdir/'bsm',samples)
        dump(out/'r_counts.json',rc)
        rs=list(BiogeoRSBSMReader(histories,cli.executable.parent/'schemas').count_rows())
        dump(out/'rust_counts.json',rs)
        record['metrics']=summarize_counts(rs,rc,samples)
        record['r_manual_fallback_rows']=fallback
        record['status']='completed'
    except Exception as exc:
        record['status']='failed';record['error']=str(exc)
    dump(out/'comparison.json',record);print(name,record['status'],flush=True)
    return record


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('audit',type=Path);p.add_argument('--samples',type=int,default=512)
    p.add_argument('--jobs',type=int,default=2);p.add_argument('--summarize-only',action='store_true');a=p.parse_args()
    os.environ['TEMP']=os.environ['TMP']=str(a.audit/'tmp')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'): os.environ[k]='2'
    base=a.audit/'bsm_fixed';base.mkdir(exist_ok=True)
    if a.summarize_only:
        records=[]
        for path in sorted(base.glob('*/comparison.json')):
            record=json.loads(path.read_text(encoding='utf-8'));out=path.parent
            if record['status']!='completed':records.append(record);continue
            backup=out/'comparison_before_parser_correction.json'
            if not backup.exists():dump(backup,record)
            rc,fallback=r_counts(out/'r/bsm',record['samples'])
            rs=json.loads((out/'rust_counts.json').read_text(encoding='utf-8'))
            record['metrics']=summarize_counts(rs,rc,record['samples'])
            record['r_manual_fallback_rows']=fallback;record['event_parser']='strict_v2'
            dump(out/'r_counts.json',rc);dump(path,record);records.append(record)
    else:
        with ThreadPoolExecutor(max_workers=a.jobs) as pool:
            jobs=[pool.submit(run_case,a.audit,base,m,i,a.samples) for i in (False,True) for m in MODELS]
            records=[f.result() for f in as_completed(jobs)]
    dump(base/'summary.json',records)
