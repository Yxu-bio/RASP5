"""Publish only traced source inputs and checked small outputs, not runtime caches."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--project',type=Path,required=True)
    args=parser.parse_args()
    repo=Path(__file__).resolve().parents[1]
    output=repo/'examples/tutorials/RegionalAssembly/Ding2020'
    results=repo/'docs/tutorials/results/ding2020'
    assets=repo/'docs/tutorials/assets'
    for directory in (output,results,assets):
        directory.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((args.source/'extracted-manifest.json').read_text(encoding='utf-8'))
    known={r['member']:r['sha256'] for r in manifest}
    audit=json.loads((args.source/'input-audit.json').read_text(encoding='utf-8'))
    files,clades=[],[]
    for row in audit:
        if len(row['input_trees'])!=1:
            raise ValueError('Unexpected tree collection: '+row['clade'])
        for filename in (row['input_trees'][0],'range.csv','biome.csv'):
            member='DATA/clades/%s/input/%s'%(row['clade'],filename)
            original=args.source/'source'/member
            if sha(original)!=known[member]:
                raise ValueError('Source changed: '+member)
            destination=output/row['clade']/filename
            destination.parent.mkdir(exist_ok=True)
            shutil.copy2(str(original),str(destination))
            assert sha(destination)==known[member]
            files.append(dict(path=destination.relative_to(output).as_posix(),archive_member=member,sha256=known[member]))
        clades.append(dict(clade=row['clade'],tips=row['tips'],tree=row['clade']+'/'+row['input_trees'][0],
            ranges=row['clade']+'/range.csv',biomes=row['clade']+'/biome.csv',
            included=not bool(row['nonpositive_branches']),
            note='Two negative branches; excluded unchanged' if row['nonpositive_branches'] else ''))
    (output/'source-manifest.json').write_text(json.dumps(dict(dataset='https://doi.org/10.5061/dryad.k6djh9w3s',
        version='2020-08-13',license='CC0; Dryad dataset terms',files=files),indent=2)+'\n',encoding='utf-8')
    with (output/'clades.csv').open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(clades[0]))
        writer.writeheader()
        writer.writerows(clades)
    checked=json.loads((args.project/'exports/verification.json').read_text(encoding='utf-8'))
    assert checked['restored_batch'] and len(checked['exported_metrics'])==9
    for metric in checked['exported_metrics']:
        for ext in ('csv','svg','pdf'):
            shutil.copy2(str(args.project/'exports'/(metric+'.'+ext)),str(results/(metric+'.'+ext)))
        shutil.copy2(str(args.project/'exports'/(metric+'.png')),str(assets/('ding2020-'+metric+'.png')))
    shutil.copy2(str(args.project/'exports/batch-restored.png'),str(assets/'ding2020-batch.png'))
    for filename in ('verification.json','whole-history-totals.json'):
        shutil.copy2(str(args.project/'exports'/filename),str(results/filename))
    provenance=json.loads((args.project/'case-provenance.json').read_text(encoding='utf-8'))
    config=provenance['config']
    settings={k:v for k,v in config.items() if k!='clades'}
    settings['model']=config['clades'][0]['model_config']
    assert all(r['model_config']==settings['model'] for r in config['clades'])
    settings.update(included_clades=[r['clade'] for r in config['clades']],
        engine_version=provenance['engine']['engine_version'],exe_sha256=provenance['exe_sha256'],
        interpretation=provenance['analysis'])
    (results/'settings.json').write_text(json.dumps(settings,indent=2)+'\n',encoding='utf-8')
    published=[p for p in output.rglob('*') if p.is_file() and p.suffix!='.md']+list(results.glob('*'))
    print('Published %s data/result files, %.2f MB; %s original files hash-verified' %
          (len(published),sum(p.stat().st_size for p in published)/1024**2,len(files)))


if __name__=='__main__':
    main()
