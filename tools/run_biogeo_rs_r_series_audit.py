"""Cross-backend exact-clade tree-set aggregation audit."""
import argparse
import json
import os
import tempfile
from pathlib import Path
from run_biogeo_rs_r_parity import ROOT,RUNTIME,MODELS,dump,snapshot,compare,configure_r
from ete3 import Tree
from domain.models.tree_collection import TreeCollectionEntry
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from application.services.sbiogeo_rs_analysis_service import SBiogeoRSAnalysisService
from application.services.sbgb_analysis_service import SBGBAnalysisService
from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService


def run_case(base,model,include,matrix,entries):
    out=base/(model+('_include' if include else '_exclude'));out.mkdir()
    record={'model':model,'include_null_range':include,'status':'running',
        'rust_max_iterations':1000,'note':'Controlled iteration budget, not default 200.'}
    results={}
    for backend in ('rust','r'):
        try:
            if backend=='rust':
                service=SBiogeoRSAnalysisService();config=service.single_service.default_config(2)
                config.selected_model=model;config.include_null_range=include;config.optimization_max_iterations=1000
                result=service.analyze(reference_tree=entries[0].parsed_tree,matrix=matrix,
                    tree_entries=entries,config=config,run_directory=out/'rust')
            else:
                single=BioGeoBEARSAnalysisService(rscript_path=RUNTIME/'bin/Rscript.exe',
                    wrapper_script_path=ROOT/'engines/biogeobears/bgb_runner.R',
                    site_library_path=RUNTIME/'site-library',work_root=out/'r/trees')
                service=SBGBAnalysisService(single,work_root=out/'r/aggregate')
                config=configure_r(['A','B'],[('a','10'),('b','10'),('c','01'),('d','01')],model,include,2)
                result=service.analyze(reference_tree=entries[0].parsed_tree,matrix=matrix,
                    tree_entries=entries,config=config,run_name_prefix='parity')
            value=snapshot(result)
            value['counts']={k:{'supporting':n.supporting_tree_count,'total':n.total_tree_count,
                'unmatched':n.unmatched_tree_count} for k,n in result.node_results.items()}
            value['effective_trees']=result.effective_tree_count;value['failed_trees']=result.failed_tree_count
            expected={'a|b':2,'c|d':2,'a|b|c|d':3}
            if result.effective_tree_count==3:
                assert all(value['counts'][k]['supporting']==n and value['counts'][k]['total']==3
                    and value['counts'][k]['unmatched']==3-n for k,n in expected.items()),value['counts']
            record[backend+'_expected_counts_valid']=result.effective_tree_count==3
            dump(out/(backend+'.json'),value);results[backend]=value
            record[backend]={'status':'completed','effective_trees':result.effective_tree_count,
                'failed_trees':result.failed_tree_count,'failure_reasons':getattr(result,'tree_failure_reasons',[])}
        except Exception as exc: record[backend]={'status':'failed','error':str(exc)}
        dump(out/'comparison.json',record)
    if len(results)==2:
        record['comparison']=compare(results['rust'],results['r'],require_likelihood=False)
        record['counts_equal']=results['rust']['counts']==results['r']['counts']
    record['status']='completed' if len(results)==2 else 'not_comparable';dump(out/'comparison.json',record)
    print(out.name,record.get('counts_equal'),record.get('comparison',{}).get('max_probability_difference'),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('audit',type=Path);a=p.parse_args()
    os.environ['TEMP']=os.environ['TMP']=str(a.audit/'tmp');tempfile.tempdir=str(a.audit/'tmp')
    for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='2'
    base=a.audit/'tree_sets_three';base.mkdir()
    matrixpath=base/'ranges.csv';matrixpath.write_text('Name,A,B\na,1,0\nb,1,0\nc,0,1\nd,0,1\n')
    matrix=CsvMatrixReader().read(str(matrixpath))
    texts=['((a:1,b:1):1,(c:1,d:1):1);','((a:1.2,b:1.2):0.8,(c:1.2,d:1.2):0.8);',
        '((a:1,c:1):1,(b:1,d:1):1);']
    entries=[TreeCollectionEntry(str(i),s,s,Tree(s,format=1),True) for i,s in enumerate(texts)]
    for include in (False,True):
        for model in MODELS:run_case(base,model,include,matrix,entries)
    dump(base/'summary.json',[json.loads(p.read_text()) for p in base.glob('*/comparison.json')])
