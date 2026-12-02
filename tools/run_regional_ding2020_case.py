"""Run the archived THH inputs through the existing regional project workflow."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    if args.project.exists():
        parser.error('Use a new project directory; existing results are never overwritten.')
    runtime = args.project.parent / 'runtime'
    runtime.mkdir(parents=True, exist_ok=True)
    for key in ('TEMP', 'TMP', 'RASP5_DATA_HOME'):
        os.environ[key] = str(runtime)
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.project_service import ProjectService
    from application.services.regional_batch_service import RegionalBatchService
    from application.services.regional_assembly_service import RegionalAssemblyService, write_json
    from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
    from infrastructure.biogeo_rs.cli import BiogeoCLI
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope

    manifest = json.loads((args.data / 'extracted-manifest.json').read_text(encoding='utf-8'))
    for entry in manifest:
        path = args.data / 'source' / entry['member']
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError('Source changed: ' + str(path))
    audit = json.loads((args.data / 'input-audit.json').read_text(encoding='utf-8'))
    projects = ProjectService()
    project = projects.create(args.project)
    cli = BiogeoCLI.current()
    info, sha = cli.handshake()
    clades, excluded = [], []
    for row in audit:
        if row['nonpositive_branches']:
            excluded.append(dict(clade=row['clade'], reason='Non-positive branches; source left unchanged',
                                 count=row['nonpositive_branches']))
            continue
        for key in ('duplicate_tips', 'missing_ranges', 'extra_ranges', 'range_duplicate_taxa', 'range_invalid_rows'):
            if row[key]:
                raise ValueError('Invalid input: %s / %s' % (row['clade'], key))
        source = args.data / 'source/DATA/clades' / row['clade'] / 'input'
        if len(row['input_trees']) != 1:
            raise ValueError('Expected one published input tree per clade.')
        tree = projects.import_data_object(project, source / row['input_trees'][0], 'tree', name=row['clade'])
        matrix = projects.import_data_object(project, source / 'range.csv', 'range_matrix', name=row['clade'] + ' ranges')
        model = BiogeoRSSingleModelService().default_config(4)
        model.selected_model = 'DEC'
        model.max_range_size = 4
        model.include_null_range = False
        model.root_prior = 'equal'
        model.optimization_max_iterations = 1000
        clades.append(dict(clade=row['clade'], group='THH flora', tree_object_id=tree.object_id,
            matrix_object_id=matrix.object_id, columns=list('HYTO'), area_mapping={s: s for s in 'HYTO'},
            ma_per_unit=1., burnin=0, thin=1, tree_count=0, model_config=asdict(model)))
    config = dict(clades=clades, regions={'THH': list('HYT'), 'Hengduan': ['H'],
        'Himalaya': ['Y'], 'Tibetan Plateau': ['T']}, bin_width=1., max_age=0.,
        replicates=100, seed=20261114, histories_per_tree=100, workers=4, cores=min(12, os.cpu_count() or 1))
    service = RegionalBatchService(projects)
    jobs = service.prepare(project, config)
    # Validate raw branch lengths before any engine-side preparation.
    from infrastructure.biogeo_rs.input_settings import parse_engine_tree
    for job in jobs:
        tree = parse_engine_tree(job['text'])
        if any(n.dist <= 0 for n in tree.traverse() if not n.is_root()):
            raise ValueError('Non-positive branch in ' + job['row']['clade'])
    provenance = dict(dataset='doi:10.5061/dryad.k6djh9w3s; v20200813',
        analysis='Independent geography-only DEC case, not the published joint biome model',
        source=str(args.data), source_manifest=manifest, excluded=excluded,
        clades=len(clades), tips=sum(len(j['matrix'].taxa_names) for j in jobs),
        time_scale='Ma: author plots/fig.2/fig2.py explicitly bins the input ages every 1Ma',
        areas=dict(H='Hengduan', Y='Himalaya', T='Tibetan Plateau', O='Other'),
        area_policy='Original published memberships; no geographic recoding',
        tree_uncertainty='One supplied input tree per clade; no posterior-tree uncertainty',
        engine=info, exe_sha256=sha, config=config)
    write_json(args.project / 'case-provenance.json', provenance)
    print('Preflight: %s clades, %s tips; excluded %s' % (len(clades), provenance['tips'], excluded), flush=True)
    if args.preflight:
        return
    parent = projects.begin_analysis_run(project, 'Regional Assembly Batch',
        [r[k] for r in clades for k in ('tree_object_id', 'matrix_object_id')], config)
    started = time.monotonic()
    token = CancellationToken()
    try:
        with cancellation_scope(token):
            path = service.analyze(project, parent.run_id, config,
                lambda d, t, m: print('%s/%s | %.1fs | %s' % (d, t, time.monotonic()-started, m), flush=True))
            result = RegionalAssemblyService.read(path)
            item = projects.register_result_object(project, parent.run_id, object_type='regional_assembly_result',
                name='THH flora | 17 clades | DEC', result_path=path)
            projects.complete_analysis_run(project, parent.run_id, effective_parameters=result['config'],
                generated_config_path=path.parent / 'request.json')
    except BaseException as exc:
        end = projects.cancel_analysis_run if isinstance(exc, (KeyboardInterrupt, InterruptedError)) else projects.fail_analysis_run
        end(project, parent.run_id, str(exc))
        raise
    finally:
        token.close()
    reopened = projects.open(project.root_path)
    saved = RegionalAssemblyService.read(projects.verify_object_path(reopened, reopened.object_by_id(item.object_id)))
    assert saved == result
    assert len(result['pool_allocations']) == len(clades)
    assert len(result['pairings']) == len(clades)*config['replicates']
    write_json(args.project / 'case-verification.json', dict(status='completed', reopen_verified=True,
        result_path=str(path), seconds=time.monotonic()-started, runs=len(reopened.runs),
        pairings=len(result['pairings']), warnings=result['warnings']))
    print('COMPLETED ' + str(path), flush=True)


if __name__ == '__main__':
    main()
