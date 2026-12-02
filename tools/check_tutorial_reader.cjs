/* Read-only publication checks and real local-file browser tests. */
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const {pathToFileURL, fileURLToPath} = require('node:url');
const {createRequire} = require('node:module');
const args = process.argv.slice(2);
const options = {};
for (let i = 0; i < args.length; i += 2) {
  const [key,value] = args.slice(i,i+2);
  if (!['--root','--workdir'].includes(key) || options[key] || !value || value.startsWith('--'))
    throw Error('Expected --workdir <fresh directory> [--root <application directory>]');
  options[key] = path.resolve(value);
}
const sourceRoot = fs.realpathSync(path.resolve(__dirname,'..'));
const root = options['--root'] ? fs.realpathSync(options['--root']) : sourceRoot;
const work = options['--workdir'];
function inside(base,target) {
  const rel = path.relative(base,target);
  return !path.isAbsolute(rel) && rel !== '..' && !rel.startsWith('..'+path.sep);
}
if (!work || fs.existsSync(work)) throw Error('Specify a fresh external --workdir');
let ancestor = path.dirname(work);
while (!fs.existsSync(ancestor)) {
  const parent = path.dirname(ancestor);
  if (parent === ancestor) throw Error('Test output volume does not exist');
  ancestor = parent;
}
const physical = path.resolve(fs.realpathSync(ancestor),path.relative(ancestor,work));
if ([root,sourceRoot].some(base => inside(base,physical))) throw Error('Test output must be outside the application and checkout');
fs.mkdirSync(path.join(work,'runtime'), {recursive:true});
process.env.TEMP = process.env.TMP = process.env.TMPDIR = path.join(work,'runtime');
const dependencyRequire = createRequire(process.env.RASP_DOC_NODE_MODULES ?
  path.join(process.env.RASP_DOC_NODE_MODULES,'package.json') : path.join(__dirname,'tutorial_reader/package.json'));
const {chromium} = dependencyRequire('playwright');
const guide = path.join(root,'docs/tutorials/guide');
const manifest = JSON.parse(fs.readFileSync(path.join(guide,'manifest.json'),'utf8'));
const chapterCount = manifest.pages.filter(p => /^\d\d-/.test(p.file)).length;
const hash = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const checks = [], errors = [];
let browser;
function save(status) {fs.writeFileSync(path.join(work,'report.json'), JSON.stringify({status,checks,errors},null,2));}
function pass(value) {checks.push(value); console.log('PASS: '+value); save('running');}
async function main() {
  for (const record of manifest.pages) {
    assert.equal(hash(path.join(root,record.source)), record.source_sha256, record.source);
    assert.equal(hash(path.join(guide,record.file)), record.sha256, record.file);
  }
  for (const asset of manifest.assets) assert.equal(hash(path.resolve(guide,asset.path)), asset.sha256, asset.path);
  for (const resource of manifest.resources) assert.equal(hash(path.join(guide,resource.file)), resource.sha256);
  pass('Markdown, generated pages, real figure assets and reader resources match the manifest');
  const edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
  browser = await chromium.launch({executablePath:process.env.RASP_DOC_BROWSER ||
    (fs.existsSync(edge) ? edge : undefined), headless:true});
  const context = await browser.newContext({viewport:{width:1440,height:1000}, reducedMotion:'reduce', locale:'zh-CN'});
  const page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  const localLinks = new Set();
  let inlineImages = 0;
  async function inspect(filename) {
    await page.goto(pathToFileURL(path.join(guide,filename)).href);
    const state = await page.evaluate(async () => {
      const images = [...document.querySelectorAll('article img')];
      for (const img of images) {img.loading='eager'; await img.decode();}
      return {width:document.documentElement.scrollWidth, viewport:innerWidth,
        h1:document.querySelectorAll('article h1').length,
        images:images.map(i => ({src:i.src,width:i.naturalWidth,alt:i.alt})),
        links:[...document.querySelectorAll('a[href],link[href],script[src]')].map(a => a.href || a.src),
        tableHeads:[...document.querySelectorAll('table')].every(t => t.querySelector('thead th'))};
    });
    assert.equal(state.h1,1,filename);
    assert(state.width <= state.viewport+1, `${filename} overflows: ${state.width}/${state.viewport}`);
    assert(state.images.every(i => i.width>0 && i.alt),filename+' has blank/missing image');
    assert(state.tableHeads,filename+' table headers');
    for (const url of state.links) localLinks.add(url);
    return state;
  }
  for (const record of manifest.pages) {
    const state = await inspect(record.file);
    inlineImages += state.images.length;
    if (/^\d\d-/.test(record.file)) assert(state.images.length>0,'Chapter without a figure: '+record.file);
  }
  for (const href of localLinks) {
    const url = new URL(href);
    if (url.protocol !== 'file:') continue;
    const target = fileURLToPath(url);
    assert(fs.existsSync(target), 'Missing '+target);
    if (url.hash && target.endsWith('.html')) {
      const html = fs.readFileSync(target,'utf8');
      assert(html.includes('id="'+decodeURIComponent(url.hash.slice(1))+'"'), 'Broken anchor '+href);
    }
  }
  pass(`${manifest.pages.length} desktop pages; ${inlineImages} embedded images decoded; all ${chapterCount} chapters illustrated; ${localLinks.size} unique links checked`);
  await inspect('04-model-comparison.html');
  await page.locator('article figure').first().scrollIntoViewIfNeeded();
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  assert((await page.locator('.onpage a.active').textContent()).startsWith('4.2'));
  await page.screenshot({path:path.join(work,'desktop-models.png')});
  await page.locator('.figure-open').first().click();
  assert(await page.locator('#image-dialog').evaluate(el => el.open));
  await page.locator('#expanded-image').evaluate(el => el.decode());
  await page.locator('#image-scale').click();
  assert.equal(await page.locator('#image-scale').getAttribute('aria-pressed'),'true');
  await page.screenshot({path:path.join(work,'image-zoom.png')});
  await page.keyboard.press('Escape');
  assert(!(await page.locator('#image-dialog').evaluate(el => el.open)));
  await page.locator('#chapter-search').fill('corHMM');
  assert.equal(await page.locator('.nav-group li:visible').count(),1);
  await page.locator('#chapter-search').fill('no-such-chapter');
  assert(await page.locator('#no-chapters').isVisible());
  await page.locator('#chapter-search').fill('');
  assert.equal(await page.locator('.nav-group li:visible').count(),chapterCount);
  await page.locator('.onpage a').last().click();
  assert(page.url().includes('#'));
  await page.locator('.page-nav a').last().click();
  assert(page.url().endsWith('05-geographic-tree-sets.html'));
  pass('Image enlargement, original-size toggle, Escape close, chapter filtering, section anchors and next chapter work');
  for (const viewport of [{width:390,height:844},{width:1280,height:800},{width:1920,height:1080}]) {
    await page.setViewportSize(viewport);
    for (const record of manifest.pages.filter(p => /^\d\d-/.test(p.file))) await inspect(record.file);
    pass(`All ${chapterCount} chapters fit ${viewport.width}x${viewport.height}; tables scroll locally rather than widening the page`);
  }
  await page.setViewportSize({width:390,height:844});
  await inspect('15-dtt.html');
  await page.screenshot({path:path.join(work,'mobile-dtt.png')});
  await page.locator('#menu-toggle').click();
  assert.equal(await page.locator('#menu-toggle').getAttribute('aria-expanded'),'true');
  await page.locator('#chapter-search').fill('连续性状');
  await page.screenshot({path:path.join(work,'mobile-menu.png')});
  await page.locator('.nav-group li:visible a').click();
  assert(page.url().endsWith('12-continuous-traits.html'));
  await page.locator('.figure-open').first().click();
  assert(await page.locator('#image-dialog').evaluate(el => el.open));
  await page.locator('#image-close').click();
  assert(!(await page.locator('#image-dialog').evaluate(el => el.open)));
  pass('Narrow-screen drawer, filtering, chapter navigation and image viewer work');
  await page.setViewportSize({width:1440,height:1000});
  await inspect('21-regional-assembly.html');
  await page.locator('figure').first().scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(work,'desktop-regional.png')});
  for (const filename of ['22-regional-animals.html','23-regional-plants.html',
    '24-regional-node-control.html','25-regional-predictors.html']) {
    await inspect(filename);
    await page.locator('figure').first().scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(work,'desktop-'+filename.replace('.html','.png'))});
  }
  await page.setViewportSize({width:390,height:844});
  await inspect('22-regional-animals.html');
  await page.locator('figure').first().scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(work,'mobile-regional-animals.png')});
  await page.locator('.figure-open').first().click();
  assert(await page.locator('#image-dialog').evaluate(el => el.open));
  await page.locator('#expanded-image').evaluate(el => el.decode());
  await page.locator('#image-close').click();
  pass('Paper tutorials: actual input/result figures and unavailable-data disclosures render; animal figure enlarges on mobile');
  await page.setViewportSize({width:1440,height:1000});
  await inspect('15-dtt.html');
  await page.locator('figure').nth(1).scrollIntoViewIfNeeded();
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  assert((await page.locator('.onpage a.active').textContent()).startsWith('15.5'));
  await page.screenshot({path:path.join(work,'desktop-dtt.png')});
  await inspect('index.html');
  await page.screenshot({path:path.join(work,'desktop-index.png')});
  await page.evaluate(() => {window.print = () => {document.body.dataset.printCalled='true';};});
  await page.locator('#print').click();
  assert.equal(await page.locator('body').getAttribute('data-print-called'),'true');
  await page.emulateMedia({media:'print'});
  assert(!(await page.locator('.sidebar').isVisible()));
  pass('Print control and print layout work; no remote runtime or document server is needed');
  assert.deepEqual(errors,[]);
  save('passed');
}
main().catch(error => {errors.push(error.stack);save('failed');console.error(error);process.exitCode=1;})
  .finally(async () => {if(browser) await browser.close();});
