"""Bounded native-engine regressions for unusable BayArea initial-rate estimates."""
import argparse
from copy import deepcopy
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--executable', type=Path, required=True)
    cli.add_argument('--baseline', type=Path, required=True)
    cli.add_argument('--workdir', type=Path, required=True)
    args = cli.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    (work / 'runtime').mkdir()
    os.environ['TEMP'] = os.environ['TMP'] = os.environ['RASP5_DATA_HOME'] = str(work / 'runtime')
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    from infrastructure.process_launch import no_console_creationflags
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    cases = {
        'clustered_2': (['10', '10', '01', '01'], True),
        'constant_single_2': (['10'] * 4, True),
        'constant_full_2': (['11'] * 4, True),
        'later_contrast_2': (['10', '10', '10', '01'], False),
        'clustered_4': (['1100', '1100', '0011', '0011'], True),
        'constant_full_4': (['1111'] * 4, True),
        'contrasting_2': (['10', '01', '10', '01'], False),
    }
    records = []
    def run(label, bits, exe, seed, guess=True, positive=True, model=3):
        target = work / label
        target.mkdir()
        count = len(bits[0])
        (target / 'areas.txt').write_text('4 %d\n' % count + ''.join('%d\t%s\n' % (i + 1, b) for i, b in enumerate(bits)))
        (target / 'tree.txt').write_text('((1:1,2:1):1,(3:1,4:1):1):4;\n')
        (target / 'geo.txt').write_text('# 0.0\n' + ''.join('%d %d\n' % (i * 10, i * 10) for i in range(count)))
        command = [str(exe.resolve()), '-areaFileName=areas.txt', '-geoFileName=geo.txt', '-treeFileName=tree.txt',
            '-inputFilePath=' + target.as_posix() + '/', '-outputFilePath=' + target.as_posix() + '/',
            '-outputTimestamp=F', '-outputPrefix=check', '-chainLength=2000', '-parameterSampleFrequency=100',
            '-historySampleFrequency=100', '-printFrequency=100', '-chainBurnIn=0', '-probBurnIn=0',
            '-modelType=%d' % model, '-guessInitialRates=' + ('T' if guess else 'F'),
            '-geoDistancePowerPositive=' + ('T' if positive else 'F'), '-geoDistanceTruncate=F',
            '-gainPrior=0.1', '-lossPrior=0.1', '-distancePowerPrior=0.1',
            '-areaProposalTuner=0.1', '-rateProposalTuner=0.5', '-distanceProposalTuner=0.5', '-seed=%d' % seed]
        start = time.monotonic()
        with (target / 'stdout.log').open('w') as stdout, (target / 'stderr.log').open('w') as stderr:
            proc = subprocess.run(command, cwd=str(target), stdout=stdout, stderr=stderr,
                                  timeout=15, creationflags=no_console_creationflags())
        assert proc.returncode == 0, (label, proc.returncode)
        log = (target / 'stdout.log').read_text()
        assert 'Analysis complete' in log, label
        path = next(target.glob('*.parameters.txt'))
        with path.open() as handle:
            rows = list(csv.DictReader(handle, delimiter='\t'))
        assert len(rows) == 20 and float(rows[-1]['n']) == 2000, label
        assert all(math.isfinite(float(value)) for row in rows for value in row.values()), label
        for row in rows:
            assert all(0 < float(row[key]) <= 1000 for key in ('gain', 'loss', 'gain-p', 'loss-p')), (label, row)
        fallback = 'WARNING: BayArea initialization:' in log
        record = dict(case=label, seconds=time.monotonic() - start, fallback=fallback)
        records.append(record)
        (work / 'native_checks.json').write_text(json.dumps(records, indent=2))
        print('PASS: %s; fallback=%s' % (label, fallback), flush=True)
        return target, fallback

    for name, (bits, expected) in cases.items():
        for seed in (20260914, 21260917, 42):
            _, fallback = run('%s_%d' % (name, seed), bits, args.executable, seed)
            assert fallback == expected, name
    run('signed_clustered', cases['clustered_2'][0], args.executable, 20260914, positive=False)
    run('independence_clustered', cases['clustered_2'][0], args.executable, 20260914, model=1)

    # Valid heuristic estimates and Guess=F must keep their exact sampling stream.
    for label, bits, guess in [('valid_heuristic', cases['contrasting_2'][0], True),
                               ('prior_initialization', cases['clustered_2'][0], False)]:
        before, _ = run(label + '_before', bits, args.baseline, 20260914, guess=guess)
        after, fallback = run(label + '_after', bits, args.executable, 20260914, guess=guess)
        assert not fallback
        for suffix in ('parameters.txt', 'area_states.txt', 'area_probs.txt', 'nhx'):
            assert next(before.glob('*.' + suffix)).read_bytes() == next(after.glob('*.' + suffix)).read_bytes(), (label, suffix)
    print('PASS: Unaffected paths have identical parameter, history, probability and NHX files', flush=True)

    from application.services.bayarea_analysis_service import BayAreaAnalysisService
    from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
    from domain.models.bayarea_config import BayAreaConfig
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from ete3 import Tree
    tree = Tree('((t1:1,t2:1):1,(t3:1,t4:1):1);', format=1)
    matrix_path = work / 'matrix.csv'
    matrix_path.write_text('ID,Name,State\n1,t1,A\n2,t2,A\n3,t3,B\n4,t4,B\n')
    matrix = CsvMatrixReader().read(str(matrix_path))
    config = BayAreaConfig(area_names=['A', 'B'], coordinates={'A': (0, 0), 'B': (10, 10)},
        chain_length=500000, sample_frequency=100, burnin=50000, seed=20260914,
        independent_chains=2, parallel_chains=2)
    original = deepcopy(config.to_preset_dict())
    service = BayAreaAnalysisService(executable_path=args.executable, work_root=work / 'rasp_runs')
    deadline = time.monotonic() + 60
    result = service.analyze(tree=tree, matrix=matrix, config=config, run_name='original_case',
                            cancel_callback=lambda: time.monotonic() > deadline)
    assert config.to_preset_dict() == original
    assert len(result.node_results) == 3
    assert sum('BayArea initialization:' in w for w in result.parse_warnings) == 2
    assert all(abs(sum(node.state_supports.values()) - 100) < 1e-8 for node in result.node_results.values())
    reparsed = service.reparse_existing_result(reference_tree=tree, result=result, burnin=100000)
    assert sum('BayArea initialization:' in w for w in reparsed.parse_warnings) == 2
    snapshots = BiogeographicResultSnapshotService()
    snapshots.write(result, work / 'result.json', work)
    restored = snapshots.read(work / 'result.json', tree, work)
    assert restored.parse_warnings == result.parse_warnings
    print('PASS: Original 2 x 500k-cycle RASP workflow, probabilities, unchanged config, warnings and burn-in reparse', flush=True)
    (work / 'report.json').write_text(json.dumps({'native_runs': records, 'rasp_warnings': result.parse_warnings,
        'comparison': result.model_statistics.get('bayarea_distance_comparison')}, indent=2, allow_nan=False))
    print('ALL INITIALIZATION CHECKS PASSED: ' + str(work), flush=True)


if __name__ == '__main__':
    main()
