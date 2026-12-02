/* Render the checked Markdown and real figures as a dependency-free offline guide. */
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL, fileURLToPath } = require('node:url');
const { createRequire } = require('node:module');
const crypto = require('node:crypto');
const dependencies = process.env.RASP_DOC_NODE_MODULES;
const dependencyRequire = createRequire(dependencies ? path.join(dependencies, 'package.json') : path.join(__dirname, 'tutorial_reader/package.json'));
const { Marked } = dependencyRequire('marked');
const lucide = dependencyRequire('lucide');
const root = path.resolve(__dirname, '..');
const docs = path.join(root, 'docs/tutorials');
const output = path.join(docs, 'guide');
const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const key = file => path.resolve(file).toLowerCase();
const list = dir => fs.readdirSync(dir).filter(p => p.endsWith('.md')).sort().map(p => path.join(dir, p));
const chapterDir = path.join(docs, 'zh-CN');
const chapters = list(chapterDir).filter(p => /^\d\d-/.test(path.basename(p)));
const sources = [path.join(chapterDir, 'README.md'), ...chapters,
  ...list(path.join(docs, 'results')), path.join(root, 'examples/tutorials/README.md'),
  ...['Anolis36','Butterflies48','corHMM_Primates','Ponerinae','RegionalAssembly',
    'RegionalAssembly/Jiang2026','RegionalAssembly/Xing2017','RegionalAssembly/Ding2020','RegionalAssembly/templates'].map(p => path.join(root, 'examples/tutorials', p, 'README.md'))];
const names = new Map();
for (const file of sources) {
  const rel = path.relative(root, file).replaceAll('\\', '/');
  let name;
  if (file === sources[0]) name = 'index.html';
  else if (chapters.includes(file)) name = path.basename(file, '.md') + '.html';
  else if (rel.startsWith('docs/tutorials/results/')) name = 'results-' + path.basename(file, '.md') + '.html';
  else name = 'data-' + (path.dirname(rel).endsWith('/tutorials') ? 'index' : path.basename(path.dirname(rel))) + '.html';
  if ([...names.values()].includes(name)) throw Error('Duplicate output name ' + name);
  names.set(key(file), name);
}
const icon = name => '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  lucide[name].map(([tag, attrs]) => `<${tag} ${Object.entries(attrs).map(([k,v]) => `${k}="${escape(v)}"`).join(' ')}></${tag}>`).join('') + '</svg>';
const heading = file => fs.readFileSync(file, 'utf8').split(/\r?\n/).find(l => l.startsWith('# ')).slice(2);
const groups = [{name:'开始前', range:[1,3]}, {name:'生物地理分析', range:[4,9]},
  {name:'性状与历史', range:[10,15]}, {name:'结果交付', range:[16,20]}, {name:'区域组装', range:[21,26]}];
const navigation = file => groups.map(group => `<section class="nav-group"><h2>${group.name}</h2><ol>${chapters.filter(p => {
  const n = Number(path.basename(p).slice(0,2)); return n >= group.range[0] && n <= group.range[1];
}).map(p => `<li data-chapter-title="${escape(heading(p).toLowerCase())}"><a href="${names.get(key(p))}"${p === file ? ' aria-current="page"' : ''}><span>${path.basename(p).slice(0,2)}</span><span>${escape(heading(p).replace(/^\d+\.\s*/,''))}</span></a></li>`).join('')}</ol></section>`).join('');
const hash = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const imageRefs = new Set();
function hrefFor(href, source) {
  if (!href || href.startsWith('#') || /^[a-z][a-z0-9+.-]*:/i.test(href)) return href;
  const url = new URL(href, pathToFileURL(source));
  const file = fileURLToPath(url);
  const rewritten = names.get(key(file));
  if (rewritten) return rewritten + url.hash;
  if (key(path.dirname(file)) === key(output) && [...names.values()].includes(path.basename(file))) return path.basename(file) + url.hash;
  if (!fs.existsSync(file)) throw Error(`Missing local link ${source}: ${href}`);
  const relative = path.relative(root, file).split(path.sep);
  if (relative[0] === 'tools') {
    return 'https://github.com/Yxu-bio/RASP5/blob/main/' + relative.map(encodeURIComponent).join('/') + url.hash;
  }
  return path.relative(output, file).replaceAll('\\','/').split('/').map(encodeURIComponent).join('/') + url.hash;
}
fs.mkdirSync(output, {recursive:true});
const records = [];
for (const source of sources) {
  const body = fs.readFileSync(source, 'utf8');
  const sections = [];
  const ids = new Map();
  const title = heading(source);
  const md = new Marked({gfm:true, breaks:false});
  md.use({renderer: {
    heading(token) {
      const text = this.parser.parseInline(token.tokens);
      const stem = token.text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}\s-]/gu,'').trim().replace(/\s+/g,'-');
      const count = ids.get(stem) || 0;
      ids.set(stem, count + 1);
      const id = stem + (count ? '-' + count : '');
      if (token.depth === 2) sections.push({id, text:token.text});
      return `<h${token.depth} id="${escape(id)}">${text}</h${token.depth}>\n`;
    },
    link(token) {
      return `<a href="${escape(hrefFor(token.href, source))}"${token.title ? ` title="${escape(token.title)}"` : ''}>${this.parser.parseInline(token.tokens)}</a>`;
    },
    image(token) {
      const src = hrefFor(token.href, source);
      const file = fileURLToPath(new URL(token.href, pathToFileURL(source)));
      imageRefs.add(file);
      const data = fs.readFileSync(file);
      let size = '';
      if (data.subarray(1,4).toString() === 'PNG') size = ` width="${data.readUInt32BE(16)}" height="${data.readUInt32BE(20)}"`;
      return `<img src="${escape(src)}" alt="${escape(token.text)}"${size} loading="lazy" decoding="async">`;
    },
    paragraph(token) {
      if (source === sources[0] && token.text.startsWith('**图文阅读版：**')) return '';
      const text = this.parser.parseInline(token.tokens);
      if (token.tokens.length === 1 && token.tokens[0].type === 'image') {
        return `<figure><button class="figure-open" type="button" aria-label="放大：${escape(token.tokens[0].text)}" title="放大图片">${text}<span class="expand-mark">${icon('Expand')}</span></button></figure>\n`;
      }
      const cssClass = token.text.startsWith('*图') ? 'figure-caption' : /^\[(总目录|结果总览|返回完整教程)\]/.test(token.text) ? 'chapter-links' : '';
      return `<p${cssClass ? ` class="${cssClass}"` : ''}>${text}</p>\n`;
    },
    table(token) {
      const row = cells => cells.map(c => `<${c.header ? 'th scope="col"' : 'td'}${c.align ? ` style="text-align:${c.align}"` : ''}>${this.parser.parseInline(c.tokens)}</${c.header ? 'th' : 'td'}>`).join('');
      return `<div class="table-scroll" tabindex="0" role="region" aria-label="可横向滚动的表格"><table><thead><tr>${row(token.header)}</tr></thead><tbody>${token.rows.map(r => `<tr>${row(r)}</tr>`).join('')}</tbody></table></div>\n`;
    }
  }});
  const content = md.parse(body);
  const index = chapters.indexOf(source);
  const prev = index >= 0 ? (index ? chapters[index-1] : sources[0]) : null;
  const next = index >= 0 ? chapters[index+1] : source === sources[0] ? chapters[0] : null;
  const chapterGroup = index >= 0 ? groups.find(g => index+1 >= g.range[0] && index+1 <= g.range[1]).name : '教程与配套记录';
  const sourceLink = path.relative(output, source).replaceAll('\\','/');
  const html = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>${escape(title)} · RASP5教程</title><link rel="stylesheet" href="reader.css"><script src="reader.js" defer></script></head>
<body><a class="skip" href="#content">跳到正文</a>
<header class="topbar"><button id="menu-toggle" class="icon-button" aria-label="打开章节目录" aria-expanded="false" aria-controls="sidebar" title="章节目录">${icon('Menu')}</button><a class="brand" href="index.html">${icon('BookOpen')}<strong>RASP5</strong><span>图文教程</span></a><nav aria-label="主要导航"><a href="index.html">教程目录</a><a href="results-README.html">运行结果</a><a href="data-index.html">示例数据</a></nav><button id="print" class="icon-button" title="打印本章" aria-label="打印本章">${icon('Printer')}</button></header>
<button class="scrim" id="scrim" hidden aria-label="关闭章节目录"></button>
<div class="book"><aside id="sidebar" class="sidebar" aria-label="章节目录"><div class="search"><label for="chapter-search">${icon('Search')}<span class="sr-only">筛选章节</span></label><input id="chapter-search" type="search" placeholder="筛选章节" autocomplete="off"></div><nav>${navigation(source)}</nav><p id="no-chapters" hidden>没有匹配的章节</p><div class="sidebar-foot">本地收尾版 · 2026年11月</div></aside>
<main id="content"><div class="eyeline"><span>${chapterGroup}</span><a class="source-link" href="${escape(sourceLink)}">${icon('FileText')}Markdown原文</a></div><article>${content}</article><nav class="page-nav" aria-label="章节翻页">${prev ? `<a href="${names.get(key(prev))}">${icon('ArrowLeft')}<span><small>上一章</small>${escape(heading(prev))}</span></a>` : '<span></span>'}${next ? `<a href="${names.get(key(next))}"><span><small>下一章</small>${escape(heading(next))}</span>${icon('ArrowRight')}</a>` : '<a href="index.html">返回总目录</a>'}</nav><footer>RASP5 使用教程 · 图表与数值以各页来源及适用说明为准</footer></main>
<aside class="onpage" aria-label="本页目录"><h2>本页内容</h2><nav>${sections.map(s => `<a href="#${escape(s.id)}">${escape(s.text)}</a>`).join('')}</nav></aside></div>
<dialog id="image-dialog" aria-label="图片放大预览"><div class="image-toolbar"><p id="image-title"></p><button id="image-scale" class="icon-button" title="原始尺寸" aria-label="原始尺寸" aria-pressed="false">${icon('ZoomIn')}</button><button id="image-close" class="icon-button" title="关闭图片" aria-label="关闭图片">${icon('X')}</button></div><div class="image-stage"><img id="expanded-image" alt=""></div></dialog>
</body></html>`;
  const target = path.join(output, names.get(key(source)));
  fs.writeFileSync(target, html);
  records.push({source:path.relative(root,source).replaceAll('\\','/'), source_sha256:hash(source), file:path.basename(target), sha256:hash(target)});
}
for (const name of ['reader.css','reader.js']) fs.copyFileSync(path.join(__dirname,'tutorial_reader',name), path.join(output,name));
const license = path.join(path.dirname(dependencyRequire.resolve('lucide')), '../../LICENSE');
if (!fs.existsSync(license)) throw Error('Missing Lucide license');
fs.copyFileSync(license, path.join(output,'LICENSE-lucide.txt'));
fs.writeFileSync(path.join(output,'manifest.json'), JSON.stringify({format:'rasp-illustrated-guide-v1', pages:records,
  assets:[...imageRefs].sort().map(p => ({path:path.relative(output,p).replaceAll('\\','/'), sha256:hash(p)})),
  resources:['reader.css','reader.js','LICENSE-lucide.txt'].map(p => ({file:p, sha256:hash(path.join(output,p))}))}, null,2)+'\n');
console.log(JSON.stringify({status:'passed', pages:records.length, chapters:chapters.length, images:imageRefs.size, entry:path.join(output,'index.html')}));
