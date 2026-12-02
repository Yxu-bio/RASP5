"""Build a whitelisted tutorial publication from completed native runs."""
import argparse
import csv
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples/tutorials'
DOCS = ROOT / 'docs/tutorials'
MAIN = ('geography03', 'traits03', 'continuous03', 'corhmm01', 'bayarea04')
FOLLOW = ('bsm01', 'histories01', 'dtt01')
WHITELIST = {
    'Anolis36': ('reference_MCC.tree', 'posterior_100.trees', 'ranges_4_regions.csv',
                 'traits_discrete.csv', 'traits_continuous.csv', 'areas_4_regions.geojson',
                 'occurrences_gbif.csv', 'area_codebook.csv', 'ecomorph_codebook.csv',
                 'taxon_provenance.csv', 'screening.csv', 'posterior_source_indices.csv'),
    'Butterflies48': ('reference_MCC_48.tree', 'posterior_100_48.trees',
                     'ranges_5_countries.csv', 'traits_discrete.csv', 'traits_continuous.csv',
                     'area_codebook.csv', 'taxon_provenance.csv', 'screening.csv',
                     'posterior_source_indices.csv'),
    'corHMM_Primates': ('tree.nwk', 'traits.csv'),
}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def main_records(case, report):
    # The original BayArea tutorial run had a skipped coordinate row. Preserve
    # that evidence locally, but publish only its corrected, fully rerun result.
    return [record for record in report['runs']
            if not (case == 'geography03' and record['label'] == 'bayarea')]


def clean(value):
    if isinstance(value, dict):
        result = {clean(k): clean(v) for k, v in value.items()}
        if len(result) != len(value):
            raise ValueError('Path redaction would collapse dictionary keys')
        return result
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        # Native records remain intact on the data drive; public copies omit host paths.
        return re.sub(r'[A-Za-z]:[\\/][^\r\n\t"<>]+',
                      lambda m: '<local>/' + m.group(0).replace('\\', '/').rstrip('/').split('/')[-1], value)
    return value


def csv_table(path, headers, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)


def slug(text):
    return re.sub('[^a-z0-9]+', '-', text.lower()).strip('-')


def cell(value):
    if value is None:
        return 'NA'
    if isinstance(value, float):
        return '%.8g' % value
    return str(value).replace('|', '\\|').replace('\n', ' ').replace('\r', '')


def md_table(table, limit=10, columns=None):
    indices = columns or list(range(len(table['headers'])))
    lines = ['| ' + ' | '.join(cell(table['headers'][i]) for i in indices) + ' |',
             '| ' + ' | '.join('---' for _ in indices) + ' |']
    lines += ['| ' + ' | '.join(cell(row[i]) for i in indices) + ' |' for row in table['rows'][:limit]]
    return '\n'.join(lines) + '\n'


def publish_inputs(data, evidence):
    manifest = []
    def register(target, origin, transform='byte copy'):
        manifest.append(dict(path=target.relative_to(EXAMPLES).as_posix(), sha256=sha(target),
                             bytes=target.stat().st_size, source=origin.name,
                             source_sha256=sha(origin), transform=transform))
    def copy(source, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(str(source), str(target))
        register(target, source)
    for dataset, files in WHITELIST.items():
        for name in files:
            copy(data / dataset / name, EXAMPLES / dataset / name)
    copy(ROOT / 'engines/R/share/licenses/GPL-2', EXAMPLES / 'corHMM_Primates/COPYING')
    base = ROOT / 'data/benchmarks/dore_ponerinae'
    copy(base / 'final_inputs/Ponerinae_MCC_phylogeny_1534t_short_names.tree', EXAMPLES / 'Ponerinae/tree.nwk')
    copy(evidence / 'licenses/Ponerinae-MIT.txt', EXAMPLES / 'Ponerinae/LICENSE-source.txt')
    with (base / 'taxa_bioregions_7areas_matrix.csv').open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        fields, rows = reader.fieldnames, list(reader)
    mapping = dict(zip(fields[2:], 'ABCDEFG'))
    assert len(mapping) == 7
    sys.path.insert(0, str(ROOT))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from infrastructure.tree.tree_reader import TreeReader
    from ete3 import Tree
    reader = TreeReader()
    long_tree = Tree(reader.read_tree(str(base / 'final_inputs/Ponerinae_phylogeny_MCC_1534t.tree')), format=1)
    short_tree = Tree(reader.read_tree(str(EXAMPLES / 'Ponerinae/tree.nwk')), format=1)
    before, after = list(long_tree.traverse('preorder')), list(short_tree.traverse('preorder'))
    assert len(before) == len(after) and all(len(a.children) == len(b.children) and abs(a.dist - b.dist) < 1e-9 for a, b in zip(before, after))
    original_name, short_name = 'NewGenus_bucki_EX2455_DZUP549431', 'Neoponera_bucki'
    assert [(a.name, b.name) for a, b in zip(before, after) if a.name == original_name] == [(original_name, short_name)]
    assert sum(row['Name'] == original_name for row in rows) == 1
    for row in rows:
        if row['Name'] == original_name:
            row['Name'] = short_name
    csv_table(EXAMPLES / 'Ponerinae/taxon_name_map.csv', ['source_matrix_name', 'author_short_tree_name', 'evidence'],
              [[original_name, short_name, 'Same preorder node 4 in author trees; all 3067 node child counts and branch lengths agree within 1e-9']])
    register(EXAMPLES / 'Ponerinae/taxon_name_map.csv', base / 'final_inputs/Ponerinae_phylogeny_MCC_1534t.tree',
             'one explicit label alias verified against the author short-name tree; not fuzzy matching')
    csv_table(EXAMPLES / 'Ponerinae/ranges.csv', fields[:2] + list(mapping.values()),
              [[row[f] for f in fields] for row in rows])
    register(EXAMPLES / 'Ponerinae/ranges.csv', base / 'taxa_bioregions_7areas_matrix.csv', 'rename area columns using area_codebook.csv and one taxon using taxon_name_map.csv; presence/absence unchanged')
    csv_table(EXAMPLES / 'Ponerinae/area_codebook.csv', ['area_code', 'original_area_name'],
              [[code, name] for name, code in mapping.items()])
    register(EXAMPLES / 'Ponerinae/area_codebook.csv', base / 'taxa_bioregions_7areas_matrix.csv', 'explicit column-name dictionary')
    geo = read(base / 'Ponerinae_7_bioregions.geojson')
    for feature in geo['features']:
        props = feature['properties']
        original = props['area_code']
        props['area_code'] = mapping[original]
        if 'geometry_id' in props:
            props['geometry_id'] = mapping[original]
    target = EXAMPLES / 'Ponerinae/areas.geojson'
    # Compact JSON keeps unchanged geometry data out of the tutorial's reading path.
    target.write_text(json.dumps(geo, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    register(target, base / 'Ponerinae_7_bioregions.geojson', 'area_code/geometry_id recoding only; geometry and other metadata unchanged')
    write(EXAMPLES / 'manifest.json', dict(schema_version=1, files=manifest))


def publish_results(evidence):
    result_dir, assets = DOCS / 'results', DOCS / 'assets'
    result_dir.mkdir(exist_ok=True)
    assets.mkdir(exist_ok=True)
    figures = list((evidence / 'render03/figures').glob('*.png'))
    figures += [p for case in ('bsm01', 'histories01', 'dtt01', 'spatial01', 'delivery02', 'illustrated05')
                for p in (evidence / case / 'figures').iterdir() if p.suffix in ('.png', '.svg', '.pdf')]
    for path in figures:
        shutil.copyfile(str(path), str(assets / path.name))
    records, index, tables_by_label = [], [], {}
    for case in MAIN + FOLLOW:
        report = read(evidence / case / 'report.json')
        assert report['status'] == 'passed' and not report['errors'], case
        source_records = main_records(case, report) if case in MAIN else report['results']
        for record in source_records:
            label = record['label']
            payload = clean(read(evidence / case / Path(record['tables'])))
            tables_by_label[label] = payload['tables']
            public = clean({k: v for k, v in record.items() if k not in ('figure', 'tables')})
            public['evidence_report_sha256'] = sha(evidence / case / 'report.json')
            public['input_case'] = case
            public['diagnostic_warnings'] = clean(report.get('diagnostic_warnings', [])) if label == 'bayarea' else []
            public['tables'] = label + '.json'
            records.append(public)
            write(result_dir / (label + '.json'), payload)
            text = ['# ' + label, '', '[结果总览](README.md) · [教程目录](../zh-CN/README.md)', '',
                    '本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。', '']
            if label == 'bbm' and public.get('run_id') == 'run_20261110_000631_9af6367b':
                text += ['**旧版运行（2026-11-10）：** 下方设置中的 `JC` 是当时界面记录的选项；引擎实际估计了地区缺失／存在的频率。这些数值不是固定频率结果。要按 Fixed (JC) 解释，请在当前版本重跑。[配对复核记录](../../empirical-reconstruction-audit-20261130.md)', '']
            if (assets / (label + '.png')).exists():
                text += ['![实际界面](../assets/' + label + '.png)', '']
            for table in payload['tables']:
                filename = label + '--' + slug(table['title']) + '.csv'
                csv_table(result_dir / filename, table['headers'], table['rows'])
                text += ['## ' + table['title'], '',
                         '共%s行，[完整CSV](%s)。' % (len(table['rows']), filename), '',
                         md_table(table), '', str(table.get('note', '')), '']
            text += ['## 实际设置与后端', '', '主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。', '',
                     '```json', json.dumps(public, ensure_ascii=False, indent=2), '```', '']
            (result_dir / (label + '.md')).write_text('\n'.join(text), encoding='utf-8')
            row = dict(label=label, method=record['method'], seconds=record.get('seconds', ''),
                       primary_table=payload['tables'][0]['title'], rows=len(payload['tables'][0]['rows']),
                       reopened=record.get('reopen_verified', 'downstream workflow'), page=label + '.md')
            index.append(row)
    write(result_dir / 'runs.json', dict(schema_version=1, records=records,
        evidence_note='Actual native runs, 2026-11-09/10. Public host paths redacted. Not a convergence certificate.'))
    csv_table(result_dir / 'runs.csv', list(index[0]), [[row[k] for k in index[0]] for row in index])
    bsm = read(evidence / 'bsm01/report.json')
    edge_rows = bsm['network']['edge_rows']
    csv_table(result_dir / 'network-edges.csv', list(edge_rows[0]), [[row[k] for k in edge_rows[0]] for row in edge_rows])
    shutil.copyfile(str(evidence / 'spatial01/tables/spatial-encoded.csv'), str(result_dir / 'spatial-encoded.csv'))
    spatial = read(evidence / 'spatial01/report.json')
    render = read(evidence / 'render03/report.json')
    dtt = read(evidence / 'dtt01/report.json')
    for obj in (spatial, render, dtt):
        assert obj['status'] == 'passed' and not obj['errors']
    text = ['# 教程实际运行结果', '', '[教程目录](../zh-CN/README.md) · [检查说明](../zh-CN/20-verification.md)', '',
            '日期：2026-11-09至10日。28项主线分析及6项后续分析真实执行，非演示占位值。', '',
            '[全部运行索引CSV](runs.csv) · [有效设置与后端记录JSON](runs.json)', '',
            '完整结果页提供全部表格CSV。耗时是本机工作流程耗时，不是公平性能基准。主线已用保存项目重新打开。', '',
            '## 阅读规则', '',
            '- 概率表单位以表头为准，百分数与0–1概率不要混用。',
            '- BayArea短链本次报告未收敛，只用来演示诊断。BBM与BayesTraits短链也不作为正式收敛认证。',
            '- R六模型权重按AICc，Rust按AIC，且保留各自引擎默认根/优化规则。两张表分别用于演示对应入口，不能拼成一张跨后端排名表。',
            '- R表的Converged空白表示当前导入未提供该字段，不代表Yes；Rust资格和逐起点诊断按引擎实际返回。', '']
    groups = [('geography', '生物地理', MAIN[:1] + ('bayarea04',)), ('traits', '离散性状', MAIN[1:2]),
              ('continuous', '连续性状与DTT', MAIN[2:3]), ('corhmm', 'corHMM', MAIN[3:4]),
              ('downstream', '历史、网络和分组DTT', FOLLOW)]
    for anchor, heading, cases in groups:
        text += ['<a id="%s"></a>' % anchor, '', '## ' + heading, '',
                 '| 分析 | 秒 | 主表 | 行数 | 实际结果 |', '| --- | ---: | --- | ---: | --- |']
        for row, record in zip(index, records):
            if record['input_case'] in cases:
                text.append('| %s | %s | %s | %s | [表格、设置和图](%s) |' % (
                    row['label'], row['seconds'] if row['seconds'] != '' else '未单独计时',
                    row['primary_table'], row['rows'], row['page']))
        text.append('')
        if anchor == 'geography':
            for label, description in [('rust-six-models', 'Rust：AIC权重'), ('r-six-models', 'R：AICc权重')]:
                text += ['### ' + description, '', md_table(tables_by_label[label][0], columns=[0, 1, 2, 4, 5, 6, 7, 10]), '']
            text += ['两套入口这次选择的最低分模型不同，但领先的+J模型分数非常接近。此处不据此判定哪个后端科学上更正确；欲作数值对照，必须先对齐根权重、参数边界及优化设置。', '']
        if anchor == 'corhmm':
            text += ['| 分析 | lnL | 参数数 | AIC | AICc |', '| --- | ---: | ---: | ---: | ---: |']
            for label in ('corhmm-single', 'corhmm-hidden', 'corhmm-dependent', 'corhmm-independent'):
                values = dict(next(t for t in tables_by_label[label] if t['title'] == 'Model fit')['rows'])
                text.append('| %s | %s | %s | %s | %s |' % tuple([label] + [cell(values[k]) for k in ('log_likelihood', 'parameters', 'AIC', 'AICc')]))
            text += ['', '单性状与双性状使用不同数据，不横跨两组比较AIC。原始双性状只有三种观察组合；这次使用collapse=True，独立/依赖在实际可达速率结构下可能给出相同拟合，不代表任意数据都会如此。', '']
    text += ['### 空间编码与重开', '',
             'Anolis：%s条点位、%s个区域、%s个物种编码，%s条导入问题；[编码CSV](spatial-encoded.csv)。点位不是完整范围证据。' %
             (spatial['occurrences'], spatial['areas'], spatial['encoded_taxa'], spatial['issues']), '',
             '28项主线重开；旧Butterflies项目跨地理/性状视图连续切换%s次通过。DTT整体、独立支系和分组分析保留%s项；网络布局保存重开通过。' %
             (render['repeated_result_switches'], dtt['retained_dtt_analyses']), '',
             '### 可直接打开的导出图', '',
             '- 网络：[SVG](../assets/bsm-network.svg) · [PDF](../assets/bsm-network.pdf) · [全部边CSV](network-edges.csv)',
             '- corHMM历史：[SVG](../assets/corhmm-histories.svg) · [PDF](../assets/corhmm-histories.pdf)',
             '- phytools历史：[SVG](../assets/phytools-histories.svg) · [PDF](../assets/phytools-histories.pdf)',
             '- S-DIVA结果树：[SVG](../assets/s-diva-tree.svg) · [PDF](../assets/s-diva-tree.pdf)',
             '- 分组DTT：[PNG](../assets/dtt-groups.png) · [SVG](../assets/dtt-groups.svg) · [PDF](../assets/dtt-groups.pdf)', '',
             '![分组DTT实际导出](../assets/dtt-groups.png)', '',
             '## 本地完整证据', '',
             '本页提供可下载的结果表和图；完整项目、原始日志和抽样文件不作为附件分发。可按[验证步骤](../zh-CN/20-verification.md)在自己的目录重新生成。', '']
    (result_dir / 'README.md').write_text('\n'.join(text), encoding='utf-8')
    files = [p for base in (result_dir, assets) for p in base.rglob('*') if p.is_file() and p.name != 'manifest.json']
    write(result_dir / 'manifest.json', dict(files=[dict(path=p.relative_to(DOCS).as_posix(), sha256=sha(p), bytes=p.stat().st_size) for p in sorted(files)]))


def verify_published_bytes(root):
    """Check the portable tutorial, without local engines or original run folders."""
    examples, docs = root / 'examples/tutorials', root / 'docs/tutorials'
    regional, guide = examples / 'RegionalAssembly', docs / 'guide'
    reader = read(guide / 'manifest.json')
    if reader.get('format') != 'rasp-illustrated-guide-v1':
        raise ValueError('Unrecognized reader manifest')
    groups = (
        (examples, examples, read(examples / 'manifest.json')['files'], 'path', 'sha256'),
        (regional, regional, read(regional / 'paper-data-manifest.json'), 'file', 'sha256'),
        (regional / 'Ding2020', regional / 'Ding2020', read(regional / 'Ding2020/source-manifest.json')['files'], 'path', 'sha256'),
        (docs, docs, read(docs / 'results/manifest.json')['files'], 'path', 'sha256'),
        (root, root, reader['pages'], 'source', 'source_sha256'),
        (guide, guide, reader['pages'], 'file', 'sha256'),
        (guide, docs / 'assets', reader['assets'], 'path', 'sha256'),
        (guide, guide, reader['resources'], 'file', 'sha256'),
    )
    count = 0
    for base, boundary, entries, key, check in groups:
        if not entries:
            raise ValueError('Empty tutorial manifest section: %s (%s)' % (base, key))
        seen = set()
        for entry in entries:
            relative = Path(entry[key])
            path = (base / relative).resolve()
            if relative.is_absolute() or boundary.resolve() not in path.parents or path in seen:
                raise ValueError('Unexpected or duplicate tutorial path: %s' % path)
            seen.add(path)
            if (not path.is_file() or ('bytes' in entry and path.stat().st_size != entry['bytes'])
                    or sha(path) != entry[check]):
                raise ValueError('Tutorial file differs from manifest: %s' % path)
            count += 1
    return count


def verify(evidence):
    checked = ['Portable tutorial manifests: %d entries' % verify_published_bytes(ROOT)]
    assert len(read(DOCS / 'results/runs.json')['records']) == 34
    link_count = 0
    pages = list((DOCS / 'zh-CN').glob('*.md')) + list((DOCS / 'results').glob('*.md')) + list(EXAMPLES.rglob('README.md')) + [DOCS / 'README.md']
    for page in pages:
        body = page.read_text(encoding='utf-8')
        for target in re.findall(r'!?\[[^\]]*\]\(([^\n)]+)\)', body):
            target = target.strip('<>')
            if re.match(r'^[a-zA-Z]+://', target) or target.startswith('#'):
                continue
            file_part, _, anchor = target.partition('#')
            path = (page.parent / file_part).resolve()
            assert path.exists(), (page, target)
            if anchor and path.suffix == '.md':
                content = path.read_text(encoding='utf-8')
                assert 'id="' + anchor + '"' in content or any(slug(h) == anchor for h in re.findall(r'^#+ (.*)$', content, re.M)), (page, target)
            link_count += 1
    checked.append('%s Markdown pages and %s local links' % (len(pages), link_count))
    chapters = sorted((DOCS / 'zh-CN').glob('[0-9][0-9]-*.md'))
    toc = (DOCS / 'zh-CN/README.md').read_text(encoding='utf-8')
    assert chapters and [int(p.name[:2]) for p in chapters] == list(range(1, len(chapters) + 1))
    assert all('(' + p.name + ')' in toc for p in chapters)
    assert not any(EXAMPLES.rglob('*.exe')) and not any(EXAMPLES.rglob('*.log'))
    for path in (DOCS / 'results').glob('*.json'):
        assert not re.search(r'[A-Za-z]:[\\/]', path.read_text(encoding='utf-8')), path
    checked.append('%d indexed chapters, no private host paths in public result JSON, no runtime/log payloads' % len(chapters))
    for case in MAIN:
        source = read(evidence / case / 'report.json')
        assert source['status'] == 'passed' and not source['errors']
        for record in main_records(case, source):
            assert record['reopen_verified']
            assert read(DOCS / 'results' / (record['label'] + '.json')) == clean(read(evidence / case / Path(record['tables'])))
    checked.append('28 real main runs, reopened and public numerical tables match native evidence')
    coordinates = read(evidence / 'bayarea04/report.json')['coordinate_checks']
    assert all(coordinates[key] for key in ('headerless_and_headered_gui_import',
                                          'missing_area_rejected', 'all_four_native_chain_inputs_match'))
    assert coordinates['coordinates']['A'] == [22.0, 159.5]
    checked.append('BayArea four-area coordinates verified in GUI import and all four native chain inputs')
    for case in FOLLOW:
        for record in read(evidence / case / 'report.json')['results']:
            assert read(DOCS / 'results' / (record['label'] + '.json')) == clean(read(evidence / case / Path(record['tables'])))
    checked.append('Six real downstream tables match native evidence')
    sys.path.insert(0, str(ROOT))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from build_demo_data_catalog import inspect_inputs
    specs = [
        ('Anolis36', dict(tree='reference_MCC.tree', ranges='ranges_4_regions.csv',
            traits=['traits_discrete.csv', 'traits_continuous.csv'], tree_sets=['posterior_100.trees'])),
        ('Butterflies48', dict(tree='reference_MCC_48.tree', ranges='ranges_5_countries.csv',
            traits=['traits_discrete.csv', 'traits_continuous.csv'], tree_sets=['posterior_100_48.trees'])),
        ('corHMM_Primates', dict(tree='tree.nwk', traits=['traits.csv'])),
        ('Ponerinae', dict(tree='tree.nwk', ranges='ranges.csv', areas='areas.geojson')),
    ]
    for dataset, spec in specs:
        profile = inspect_inputs(spec, EXAMPLES / dataset)
        assert not profile['errors'], (dataset, profile['errors'])
        checked.append('%s: %s matched tips; %s trees checked' % (dataset, profile['tree']['tips'],
            sum(x['count'] for x in profile['tree_sets'].values())))
    old_geo = read(ROOT / 'data/benchmarks/dore_ponerinae/Ponerinae_7_bioregions.geojson')
    new_geo = read(EXAMPLES / 'Ponerinae/areas.geojson')
    assert [f['geometry'] for f in old_geo['features']] == [f['geometry'] for f in new_geo['features']]
    assert {f['properties']['area_code'] for f in new_geo['features']} == set('ABCDEFG')
    checked.append('Ponerinae code dictionary complete; geometry unchanged')
    delivery = read(evidence / 'delivery02/report.json')
    assert delivery['status'] == 'passed' and not delivery['errors']
    checked.extend(delivery['checks'])
    print(json.dumps(dict(status='passed', checks=checked), indent=2))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--data', type=Path, default=Path('D:/RASP5-Tutorial-Data-20261109/01_core'))
    cli.add_argument('--evidence', type=Path, default=Path('D:/RASP5-Tutorial-Verification-20261109'))
    cli.add_argument('--check', action='store_true')
    args = cli.parse_args()
    runtime = args.evidence / 'publication-runtime'
    runtime.mkdir(exist_ok=True)
    for name in ('RASP5_DATA_HOME', 'TEMP', 'TMP'):
        os.environ[name] = str(runtime)
    if not args.check:
        publish_inputs(args.data, args.evidence)
        publish_results(args.evidence)
    verify(args.evidence)


if __name__ == '__main__':
    main()
