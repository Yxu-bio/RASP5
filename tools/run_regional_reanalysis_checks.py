"""Offline checks for the standalone public-input preparation workflow."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import prepare_regional_reanalysis as prep
import align_regional_anthocoris as pilot


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=TEMP_ROOT)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def tree(self, text, count=1):
        path = self.root / 'tree.tre'
        path.write_text(text, encoding='ascii')
        return prep.tree_audit(path, count)

    def test_valid_tree_set(self):
        rows, labels = self.tree('(A:1,B:1);\n(B:2,A:2);', 2)
        self.assertEqual(labels, ['A', 'B'])
        self.assertTrue(all(r['ultrametric_within_1e_5'] for r in rows))

    def test_bad_tree_inputs(self):
        for text, count in [('(A:1,A:1);', 1), ('(A:-1,B:1);', 1), ('(A,B:1);', 1),
                            ('(A:1,B:1);', 2), ('(A:1,B:1);\n(A:1,C:1);', 2),
                            ('((A:1e308,B:1e308):1e308,C:1);', 1)]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.tree(text, count)

    def test_non_ultrametric_is_reported_not_changed(self):
        rows, _ = self.tree('(A:1,B:2);')
        self.assertFalse(rows[0]['ultrametric_within_1e_5'])
        self.assertEqual(rows[0]['root_tip_spread'], 1)

    def test_tables_require_exact_sequence(self):
        text = '\n'.join('Table S%d. Species and GenBank\nDATA%d' % (i, i) for i in range(1, 16))
        text += '\nTable S16. Events'
        self.assertEqual(len(prep.split_tables([text])), 15)
        for broken in [text.replace('Table S2.', 'Table S1.'), text.replace('Table S16.', 'S16'),
                       text + '\nTable S1. Species and GenBank', text.replace('Table S1.', 'Table S99.')]:
            with self.assertRaises(ValueError):
                prep.split_tables([broken])

    def test_pilot_manifest_and_missing_cell(self):
        names = ['aa', 'ab', 'ac', 'ad', 'ae', 'af', 'ag', 'ah', 'ai', 'aj', 'ak', 'al', 'am']
        text = '\n'.join('Anthocoris %s FJ%06d GQ%06d' % (name, i, i) for i, name in enumerate(names))
        self.assertEqual(len(prep.pilot_rows(text)), 26)
        with self.assertRaises(ValueError):
            prep.pilot_rows(text.replace('GQ000004', ''))

    def test_cached_download_and_tampering(self):
        path = self.root / 'download.txt'
        path.write_text('data', encoding='ascii')
        record = dict(url='https://example.org/frozen', sha256=prep.digest(path))
        prep.write_json(path.with_suffix('.txt.receipt.json'), record)
        with patch.object(prep.subprocess, 'run') as process:
            self.assertEqual(prep.download(record['url'], path), record)
            process.assert_not_called()
        path.write_text('changed', encoding='ascii')
        with self.assertRaises(ValueError):
            prep.download(record['url'], path)
        with self.assertRaises(ValueError):
            prep.download('http://example.org/file', path)

    def test_incomplete_download_rejected(self):
        path = self.root / 'download.txt'
        path.write_text('data', encoding='ascii')
        with self.assertRaises(ValueError):
            prep.download('https://example.org/file', path)

    def test_sequence_response_must_match(self):
        path = self.root / 'input.xml'
        path.write_bytes(b'ignored fixture')
        with patch('Bio.Entrez.read', return_value=[]), self.assertRaises(ValueError):
            prep.sequence_audit(path, [dict(accession='AA123456')])

    def test_annotation_frame_used_not_guessed(self):
        record = dict(GBSeq_sequence='ATGGCTA', GBSeq_feature_table=[])
        record['GBSeq_feature-table'] = [dict(GBFeature_key='CDS', GBFeature_location='<1..>7',
            GBFeature_quals=[dict(GBQualifier_name=k, GBQualifier_value=v) for k, v in
                            [('transl_table', '5'), ('codon_start', '1'), ('translation', 'MA')]])]
        dna, protein, detail = pilot.coding_record(record)
        self.assertEqual((dna, protein, detail['trailing_bases_removed']), ('ATGGCT', 'MA', 1))
        record['GBSeq_feature-table'][0]['GBFeature_location'] = 'complement(1..7)'
        with self.assertRaises(ValueError):
            pilot.coding_record(record)

    def test_back_translation_checks_residues(self):
        self.assertEqual(pilot.back_translate('M-A', 'ATGGCT'), 'ATG---GCT')
        with self.assertRaises(ValueError):
            pilot.back_translate('M-K', 'ATGGCT')

    def test_alignment_rejects_lost_taxon_and_changed_bases(self):
        path = self.root / 'a.fa'
        path.write_text('>A\nAC-G\n>B\nACCG\n', encoding='ascii')
        _, sites = pilot.read_alignment(path, {'A': 'ACG', 'B': 'ACCG'})
        self.assertEqual(sites, 4)
        for original in [{'A': 'ACG'}, {'A': 'AGG', 'B': 'ACCG'}]:
            with self.assertRaises(ValueError):
                pilot.read_alignment(path, original)

    def copy_pilot(self):
        for name in ['preparation-report.json', 'sources/anthocoris-genbank.xml',
                     'sources/S01-Anthocoris.txt', 'anthocoris-accessions.csv',
                     'anthocoris-sequence-audit.json', 'anthocoris-16S-unaligned.fasta']:
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REAL_INPUTS / name, dest)
        self.assertEqual(len(pilot.verified_inputs(self.root)), 26)

    def test_tampered_rrna_rejected_before_alignment(self):
        self.copy_pilot()
        path = self.root / 'anthocoris-16S-unaligned.fasta'
        lines = path.read_text(encoding='utf-8').splitlines()
        lines[1] = ('C' if lines[1][0] == 'A' else 'A') + lines[1][1:]
        path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'FASTA differs'):
            pilot.verified_inputs(self.root)

    def test_swapped_accessions_rejected_before_alignment(self):
        self.copy_pilot()
        path = self.root / 'anthocoris-accessions.csv'
        data = path.read_text(encoding='utf-8-sig')
        data = data.replace('FJ917680', 'PLACEHOLDER').replace('FJ917706', 'FJ917680').replace('PLACEHOLDER', 'FJ917706')
        path.write_text(data, encoding='utf-8-sig')
        with self.assertRaisesRegex(ValueError, 'mapping differs'):
            pilot.verified_inputs(self.root)

    def test_failed_rerun_invalidates_success_before_parsing(self):
        report = self.root / 'preparation-report.json'
        prep.write_json(report, dict(status='inputs_prepared_not_fitted'))
        argv = ['prepare', '--supplement', str(self.root / 'bad.pdf'), '--output', str(self.root)]
        with patch.object(sys, 'argv', argv), patch('pypdf.PdfReader', side_effect=OSError('read failure')):
            with self.assertRaises(OSError):
                prep.main()
        self.assertEqual(json.loads(report.read_text())['status'], 'preparing_not_complete')


def check_real(inputs, alignment):
    pilot.verified_inputs(inputs)
    report = json.loads((inputs / 'preparation-report.json').read_text(encoding='utf-8'))
    assert report['status'] == 'inputs_prepared_not_fitted'
    assert len(report['clades']) == 15 and report['sequence_records'] == 26
    assert report['sequence_records_requiring_review'] == 0
    for record in report['downloads']:
        name = 'anthocoris-genbank.xml' if record['id'] == 'anthocoris-genbank' else record['id'] + '.tre'
        assert prep.digest(inputs / 'sources' / name) == record['sha256']
    for name, _, _, _, count, _ in prep.TREES:
        rows, _ = prep.tree_audit(inputs / 'sources' / (name + '.tre'), count)
        assert len(rows) == count
        assert all(r['ultrametric_within_1e_5'] for r in rows)
    aligned = json.loads((alignment / 'alignment-report.json').read_text(encoding='utf-8'))
    assert aligned['status'] == 'aligned_not_fitted' and aligned['taxa'] == 13
    for name, checksum in aligned['outputs'].items():
        assert prep.digest(alignment / name) == checksum
    from Bio import AlignIO
    msa = AlignIO.read(str(alignment / 'concatenated.fasta'), 'fasta')
    assert len(msa) == 13
    assert msa.get_alignment_length() == aligned['sites_16S'] + aligned['sites_COI']
    assert aligned['sites_COI'] % 3 == 0
    return dict(public_trees=302, genbank_records=26, aligned_taxa=13,
                alignment_sites=msa.get_alignment_length(), result='passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--alignment', type=Path, required=True)
    args = parser.parse_args()
    REAL_INPUTS = args.inputs.resolve()
    TEMP_ROOT = args.output.resolve()
    if TEMP_ROOT.drive.upper() == 'C:':
        raise ValueError('Use non-C test output')
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PreparationTests))
    report = dict(unit_checks=result.testsRun, failures=len(result.failures), errors=len(result.errors))
    prep.write_json(TEMP_ROOT / 'report.json', report)
    if not result.wasSuccessful():
        raise SystemExit(1)
    report['real_inputs'] = check_real(args.inputs, args.alignment)
    prep.write_json(TEMP_ROOT / 'report.json', report)
