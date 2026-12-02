"""Explicit Anthocoris pilot alignment; no dating or geographic inference.

Uses annotated COI reading frames, protein alignment and codon back-translation.
Incomplete terminal codons are excluded from derived alignments, never raw data.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from prepare_regional_reanalysis import digest, pilot_rows, read_genbank, sequence_audit, write_json


def verified_inputs(inputs):
    import csv
    report = json.loads((inputs / 'preparation-report.json').read_text(encoding='utf-8'))
    if report.get('schema') != 'rasp.regional.reanalysis-inputs.v1' or report.get('status') != 'inputs_prepared_not_fitted':
        raise ValueError('Preparation has not completed')
    table = inputs / 'sources/S01-Anthocoris.txt'
    expected_table = next(r for r in report['clades'] if r['table'] == 'S1')
    if digest(table) != expected_table['sha256']:
        raise ValueError('Frozen accession table changed')
    manifest = pilot_rows(table.read_text(encoding='utf-8'))
    with (inputs / 'anthocoris-accessions.csv').open(encoding='utf-8-sig', newline='') as stream:
        if list(csv.DictReader(stream)) != manifest:
            raise ValueError('Accession mapping differs from frozen S1')
    xml = inputs / 'sources/anthocoris-genbank.xml'
    source = next(r for r in report['downloads'] if r['id'] == 'anthocoris-genbank')
    if digest(xml) != source['sha256']:
        raise ValueError('Frozen GenBank XML changed')
    audit, fasta = sequence_audit(xml, manifest)
    stored = json.loads((inputs / 'anthocoris-sequence-audit.json').read_text(encoding='utf-8'))
    if audit != stored or any(a['issues'] for a in audit):
        raise ValueError('Input sequence audit requires review')
    expected_fasta = '\n'.join(fasta['16S']) + '\n'
    if (inputs / 'anthocoris-16S-unaligned.fasta').read_text(encoding='utf-8') != expected_fasta:
        raise ValueError('Derived 16S FASTA differs from frozen GenBank XML')
    return manifest


def coding_record(record):
    from Bio.Seq import Seq
    cds = [f for f in record['GBSeq_feature-table'] if f['GBFeature_key'] == 'CDS']
    if len(cds) != 1:
        raise ValueError('Expected exactly one annotated CDS')
    feature = cds[0]
    # This pilot only accepts the verified whole-record forward partial CDS.
    length = len(record['GBSeq_sequence'])
    if feature['GBFeature_location'] != '<1..>' + str(length):
        raise ValueError('CDS coordinates require explicit extraction review')
    quals = {q['GBQualifier_name']: q['GBQualifier_value'] for q in feature['GBFeature_quals']}
    if quals.get('transl_table') != '5' or quals.get('codon_start') not in ['1', '2', '3']:
        raise ValueError('Unexpected genetic code or missing reading frame')
    offset = int(quals['codon_start']) - 1
    seq = record['GBSeq_sequence'].upper()[offset:]
    tail = len(seq) % 3
    dna = seq[:len(seq) - tail] if tail else seq
    protein = str(Seq(dna).translate(table=5))
    if '*' in protein or protein != quals.get('translation'):
        raise ValueError('Translation differs from annotated protein or contains stop')
    return dna, protein, dict(leading_bases_removed=offset, trailing_bases_removed=tail,
                             translation_table=5, annotated_translation_matches=True)


def back_translate(aligned_protein, dna):
    from Bio.Seq import Seq
    if aligned_protein.replace('-', '') != str(Seq(dna).translate(table=5)):
        raise ValueError('Protein alignment changed input residues')
    pos, parts = 0, []
    for amino in aligned_protein:
        if amino == '-':
            parts.append('---')
        else:
            parts.append(dna[pos:pos + 3])
            pos += 3
    if pos != len(dna):
        raise ValueError('Codon back-translation did not consume full sequence')
    return ''.join(parts)


def write_fasta(path, records):
    path.write_text(''.join('>' + name + '\n' + seq + '\n' for name, seq in records.items()), encoding='ascii')


def align(mafft, input_path, output_path, alphabet, threads, temp):
    env = dict(os.environ, ROOTDIR=str(mafft) + '/', MAFFT_BINARIES='/usr/lib/mafft',
               TMPDIR=str(temp), MAFFT_TMPDIR=str(temp), TMP=str(temp), TEMP=str(temp))
    env['PATH'] = str(mafft / 'usr/bin') + os.pathsep + env['PATH']
    command = [str(mafft / 'usr/bin/bash.exe'), '/usr/bin/mafft', '--' + alphabet,
               '--localpair', '--maxiterate', '1000', '--thread', str(threads),
               '--threadit', '0', str(input_path)]
    with output_path.open('wb') as out, output_path.with_suffix('.log').open('wb') as log:
        subprocess.run(command, cwd=mafft, env=env, stdout=out, stderr=log,
                       check=True, timeout=600, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return command


def read_alignment(path, original):
    from Bio import AlignIO
    msa = AlignIO.read(str(path), 'fasta')
    records = {r.id: str(r.seq).upper() for r in msa}
    if len(records) != len(msa) or set(records) != set(original):
        raise ValueError('Alignment changed taxon membership')
    if any(records[name].replace('-', '') != seq.upper() for name, seq in original.items()):
        raise ValueError('Alignment changed sequence residues')
    return records, msa.get_alignment_length()


def main():
    from Bio import SeqIO
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--mafft-root', required=True, type=Path)
    parser.add_argument('--threads', type=int, default=4)
    args = parser.parse_args()
    root, inputs = args.output.resolve(), args.inputs.resolve()
    if root.drive.upper() == 'C:' or args.threads < 1:
        raise ValueError('Use a non-C output directory and positive threads')
    root.mkdir(parents=True, exist_ok=False)
    temp = root / 'tmp'
    temp.mkdir()
    report = dict(status='preparing_not_fitted', scope='independent_reanalysis',
                  workflow_sha256=digest(Path(__file__)), python_version=sys.version,
                  settings=dict(alignment='MAFFT L-INS-i', threads=args.threads,
                                threadit=0, masking='none', coi='annotated protein then back-translate'))
    write_json(root / 'alignment-report.json', report)
    manifest = verified_inputs(inputs)
    source_files = ['sources/anthocoris-genbank.xml', 'anthocoris-accessions.csv',
                    'anthocoris-16S-unaligned.fasta', 'anthocoris-sequence-audit.json',
                    'sources/S01-Anthocoris.txt', 'preparation-report.json']
    report['inputs'] = {f: digest(inputs / f) for f in source_files}
    genbank = {r['GBSeq_primary-accession']: r for r in read_genbank(inputs / source_files[0])}
    dna, protein, trimming = {}, {}, []
    for row in manifest:
        if row['gene'] == 'COI':
            name = row['taxon']
            dna[name], protein[name], detail = coding_record(genbank[row['accession']])
            trimming.append(dict(row, **detail))
    rrna = {r.id: str(r.seq).upper() for r in SeqIO.parse(inputs / 'anthocoris-16S-unaligned.fasta', 'fasta')}
    if set(rrna) != set(dna) or len(dna) != 13:
        raise ValueError('Expected the same 13 taxa in both markers')
    write_fasta(root / 'COI-protein.fasta', protein)
    write_fasta(root / '16S-input.fasta', rrna)
    commands = []
    for marker, alphabet, infile in [('COI', 'amino', 'COI-protein.fasta'), ('16S', 'nuc', '16S-input.fasta')]:
        commands.append(align(args.mafft_root.resolve(), root / infile, root / (marker + '-aligned.fasta'),
                              alphabet, args.threads, temp))
    aa, _ = read_alignment(root / 'COI-aligned.fasta', protein)
    rrna_msa, nr = read_alignment(root / '16S-aligned.fasta', rrna)
    codons = {name: back_translate(aa[name], dna[name]) for name in aa}
    nc = len(next(iter(codons.values())))
    write_fasta(root / 'COI-codon-aligned.fasta', codons)
    write_fasta(root / 'concatenated.fasta', {name: rrna_msa[name] + codons[name] for name in rrna_msa})
    (root / 'partitions.nex').write_text(
        '#NEXUS\nbegin sets;\n  charset rRNA16S = 1-%d;\n' % nr +
        ''.join('  charset COI_pos%d = %d-%d\\3;\n' % (i, nr + i, nr + nc) for i in [1, 2, 3]) +
        'end;\n', encoding='ascii')
    report.update(status='aligned_not_fitted', taxa=len(dna), sites_16S=nr, sites_COI=nc,
                  trimming=trimming, commands=commands,
                  mafft_files={str(p.relative_to(args.mafft_root.resolve())): digest(p)
                    for p in sorted(args.mafft_root.resolve().rglob('*')) if p.is_file()},
                  outputs={p.name: digest(p) for p in root.iterdir() if p.is_file() and p.name != 'alignment-report.json'})
    write_json(root / 'alignment-report.json', report)
    print(json.dumps({k: report[k] for k in ['status', 'taxa', 'sites_16S', 'sites_COI']}))


if __name__ == '__main__':
    main()
