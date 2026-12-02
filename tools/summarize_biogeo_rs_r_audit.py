"""Reparse retained artifacts and publish explicit eligibility/tolerance verdicts."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
from run_biogeo_rs_r_parity import ROOT,RUNTIME,MODELS,THRESHOLDS,load_input,dump,snapshot,compare
from infrastructure.biogeo_rs.posteriors import BiogeoRSSingleModelPosteriorParser
from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
from infrastructure.biogeo_rs.cli import read_key_values


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def rust_snapshot(path,tree,model):
    schemas=ROOT/'engines/biogeo-rs/dev-bsm-v3-20260928/schemas'
    return snapshot(BiogeoRSSingleModelPosteriorParser(schemas).parse(path,tree,model))


def r_snapshot(path,tree):
    return snapshot(BioGeoBEARSOutputParser().parse(reference_tree=tree,output_json_path=path))


def comparison(a,b,kind):
    c=compare(a,b,kind=kind)
    c['probability_threshold']=THRESHOLDS[kind+'_probability_abs']
    c['loglik_threshold']=THRESHOLDS[kind+'_loglik_abs']
    return c


def criteria(rows):
    issues=[];eligible=[r for r in rows if r['success']]
    for r in eligible:
        k,n,lnl=r['num_params'],r['sample_size'],r['log_likelihood']
        if abs(r['aic']-(2*k-2*lnl))>1e-8:issues.append(r['model_name']+'_aic')
        if n>k+1 and abs(r['aicc']-(r['aic']+2*k*(k+1)/(n-k-1)))>1e-8:issues.append(r['model_name']+'_aicc')
    if eligible:
        minimum=min(r['aicc'] for r in eligible)
        weights=[math.exp(-.5*(r['aicc']-minimum)) for r in eligible];total=sum(weights)
        if any(abs(r['weight']-w/total)>1e-8 for r,w in zip(eligible,weights)):issues.append('weights')
    return {'eligible':len(eligible),'issues':issues,'verdict':'passed' if not issues else 'failed'}


def run(audit):
    data={d['name']:d for d in read(audit/'plan.json')['datasets']}
    trees={k:load_input(v['tree'],v['matrix'])[0] for k,v in data.items()}
    summary={'thresholds':THRESHOLDS,'fits':[],'cross':[],'bsm':[],'geography':[],'batch':[]}
    for path in sorted((audit/'fits').glob('*/status.json')):
        record=read(path);out=path.parent;tree=trees[record['dataset']]
        rpath=out/'r/bgb_result.json';rsdir=out/'rust/biogeo-rs-single/result'
        record.pop('comparison',None)
        if (rsdir/'metadata.tsv').is_file():
            metadata=read_key_values((rsdir/'metadata.tsv').read_text(encoding='utf-8'))
            record['rust_converged']=metadata.get('optimization_converged')=='true'
            record['rust_loglik']=float(metadata['lnL'])
        if rpath.is_file():
            raw=read(rpath);record['r_optimizer']=raw.get('optim_summary',{}).get('optim_result')
            if record.get('rust_converged'):
                try:record['comparison']=comparison(rust_snapshot(rsdir,tree,record['model']),r_snapshot(rpath,tree),'optimized')
                except Exception as exc:record['parse_error']=str(exc)
        record['comparison_eligible']='comparison' in record
        record['audit_verdict']=record.get('comparison',{}).get('verdict','not_comparable')
        summary['fits'].append(record)
    present={r['case'] for r in summary['fits']}
    for dataset in data:
        for include in (False,True):
            for model in MODELS:
                name=dataset+'_'+model+('_include' if include else '_exclude')
                if name not in present:summary['fits'].append({'case':name,'dataset':dataset,'model':model,
                    'include_null_range':include,'status':'not_started','comparison_eligible':False,'audit_verdict':'not_tested'})
    cross=audit/'cross_evaluation_002242'
    for path in sorted(cross.glob('*/comparison.json')):
        record=read(path);name=path.parent.name;case=audit/'fits'/name
        status=read(case/'status.json');tree=trees[status['dataset']];model=status['model']
        retry=audit/'cross_retry_socket'/name
        base=retry if (retry/'comparison.json').is_file() and read(retry/'comparison.json')['status']=='completed' else path.parent
        result={'case':name,'directions':{},'raw_record':str(base/'comparison.json')}
        for label,rs,r in [('rust_at_r',base/'rust_at_r',case/'r/bgb_result.json'),
            ('r_at_rust',case/'rust/biogeo-rs-single/result',base/'r_at_rust/bgb_result.json')]:
            try:
                if not (rs/'metadata.tsv').is_file() or not r.is_file():raise ValueError(read(base/'comparison.json').get('error','missing output'))
                result['directions'][label]=comparison(rust_snapshot(rs,tree,model),r_snapshot(r,tree),'fixed')
            except Exception as exc:result['directions'][label]={'verdict':'unavailable','error':str(exc)}
        summary['cross'].append(result)
    for path in sorted((audit/'bsm_fixed').glob('*/comparison.json')):
        record=read(path);out=path.parent
        if record['status']=='completed':
            record['fixed_comparison']=comparison(rust_snapshot(out/'rust_fit',trees['toy'],record['model']),
                r_snapshot(out/'r/bgb_result.json',trees['toy']),'fixed')
            assert record.get('event_parser')=='strict_v2','BSM must be resummarized with strict labels'
        summary['bsm'].append(record)
    # Holm adjustment controls family-wise error across the 72 marginal mean tests.
    tests=[m for r in summary['bsm'] for m in r.get('metrics',{}).values()]
    previous=0.0
    for i,m in enumerate(sorted(tests,key=lambda x:x['welch_p'])):
        previous=max(previous,min(1.0,m['welch_p']*(len(tests)-i)));m['holm_p']=previous
    for path in sorted((audit/'geography').glob('*/comparison.json')):
        record=read(path);out=path.parent
        if record['status']=='completed':record['comparison']=comparison(
            rust_snapshot(out/'rust/result',trees['toy'],record['model']),r_snapshot(out/'r/bgb_result.json',trees['toy']),'fixed')
        summary['geography'].append(record)
    for path in sorted((audit/'batch_workflows').glob('*/comparison.json')):
        record=read(path)
        for backend in ('rust','r'):
            if record.get(backend,{}).get('status')=='completed':record[backend]['criteria_check']=criteria(record[backend]['rows'])
        control=audit/'batch_iterations_4000'/path.parent.name/'comparison.json'
        if control.is_file():
            record['rust_4000']=read(control)['rust'];record['rust_4000']['criteria_check']=criteria(record['rust_4000']['rows'])
        summary['batch'].append(record)
    summary['tree_sets']=read(audit/'tree_sets_three/summary.json') if (audit/'tree_sets_three/summary.json').exists() else []
    for record in summary['tree_sets']:
        if record.get('comparison',{}).get('validation_issues'):
            record['interpretation']='End-to-end fitted aggregation, not a fixed-likelihood aggregation-isolation proof.'
    regressions=audit/'integration_regressions_corrected/summary.json'
    summary['integration']=read(regressions) if regressions.is_file() else []
    summary['large_fixed']=read(audit/'large_fixed/summary.json') if (audit/'large_fixed/summary.json').exists() else []
    summary['identical_tree_cross']=read(audit/'identical_tree_cross/summary.json')
    summary['input_branch_comparison']=read(audit/'input_branch_comparison.json')
    dump(audit/'audit_summary.json',summary)
    hashes={}
    paths=list((ROOT/'tools').glob('*biogeo_rs*r*audit*'))+list((ROOT/'tools').glob('*biogeo_rs_r_*'))
    paths+=list((ROOT/'engines/biogeo-rs').glob('*/biogeo-cli.exe'))
    paths += [ROOT/'engines/biogeobears/bgb_runner.R',RUNTIME/'bin/Rscript.exe',RUNTIME/'bin/x64/R.dll']
    paths += list((RUNTIME/'site-library/BioGeoBEARS').rglob('*'))
    for package in ('ape','cladoRcpp','rexpokit','optimx','GenSA','snow'):
        directory=RUNTIME/'site-library'/package
        paths.append(directory/'DESCRIPTION')
        paths.extend((directory/'R').glob('*.rdb'))
        paths.extend((directory/'libs').rglob('*.dll'))
    external=Path.home()/'Documents/BGB rust重写/validation/biogeobears/compare-bsm-source-attribution.R'
    paths.append(external)
    for path in paths:
        if path.is_file():hashes[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    dump(audit/'audit_manifest.json',{'python':sys.version,'platform':platform.platform(),
        'files_sha256':hashes,'r_reference':'Bundled RASP5 BioGeoBEARS 1.1.3 including existing extirpation-summary patch',
        'external_source_validation':str(external),'scope':'Actual scientific subprocess comparisons; no production algorithm changes.'})
    return summary


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('audit',type=Path);a=p.parse_args()
    s=run(a.audit)
    print('Fits',dict(Counter(r['audit_verdict'] for r in s['fits'])))
    print('Cross',dict(Counter(d['verdict'] for r in s['cross'] for d in r['directions'].values())))
    print('BSM',dict(Counter(r['fixed_comparison']['verdict'] for r in s['bsm'] if 'fixed_comparison' in r)))
    print('Geography',dict(Counter(r.get('comparison',{}).get('verdict','unavailable') for r in s['geography'])))
