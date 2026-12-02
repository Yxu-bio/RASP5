(() => {
  const menu = document.getElementById('menu-toggle');
  const scrim = document.getElementById('scrim');
  const sidebar = document.getElementById('sidebar');
  function setMenu(open) {
    document.body.classList.toggle('nav-open', open);
    menu.setAttribute('aria-expanded', String(open));
    menu.setAttribute('aria-label', open ? '关闭章节目录' : '打开章节目录');
    scrim.hidden = !open;
    if (open) document.getElementById('chapter-search').focus();
  }
  menu.addEventListener('click', () => setMenu(!document.body.classList.contains('nav-open')));
  scrim.addEventListener('click', () => {setMenu(false); menu.focus();});
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && document.body.classList.contains('nav-open')) {setMenu(false); menu.focus();}
  });
  const mobile = matchMedia('(max-width:860px)');
  mobile.addEventListener('change', event => {if (!event.matches) setMenu(false);});
  document.getElementById('chapter-search').addEventListener('input', event => {
    const term = event.target.value.trim().toLowerCase();
    for (const item of sidebar.querySelectorAll('[data-chapter-title]')) item.hidden = !item.dataset.chapterTitle.includes(term);
    for (const group of sidebar.querySelectorAll('.nav-group')) group.hidden = !group.querySelector('li:not([hidden])');
    document.getElementById('no-chapters').hidden = !!sidebar.querySelector('li:not([hidden])');
  });
  document.getElementById('print').addEventListener('click', () => window.print());
  const dialog = document.getElementById('image-dialog');
  const expanded = document.getElementById('expanded-image');
  const stage = dialog.querySelector('.image-stage');
  const scale = document.getElementById('image-scale');
  let opener;
  for (const button of document.querySelectorAll('.figure-open')) button.addEventListener('click', () => {
    opener = button;
    const original = button.querySelector('img');
    expanded.src = original.src;
    expanded.alt = original.alt;
    document.getElementById('image-title').textContent = original.alt;
    stage.classList.remove('actual');
    scale.setAttribute('aria-pressed', 'false');
    scale.title = '原始尺寸';
    scale.setAttribute('aria-label', '原始尺寸');
    dialog.showModal();
  });
  scale.addEventListener('click', () => {
    const actual = stage.classList.toggle('actual');
    scale.setAttribute('aria-pressed', String(actual));
    scale.title = actual ? '适应窗口' : '原始尺寸';
    scale.setAttribute('aria-label', scale.title);
  });
  document.getElementById('image-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {if (opener) opener.focus();});
  const sectionLinks = new Map([...document.querySelectorAll('.onpage a')].map(a => [decodeURIComponent(a.hash.slice(1)), a]));
  const headings = [...document.querySelectorAll('article h2')];
  let frame;
  function updateSection() {
    frame = null;
    let current = headings[0];
    for (const heading of headings) if (heading.getBoundingClientRect().top <= 110) current = heading;
    for (const [id, link] of sectionLinks) {
      const active = id === current?.id;
      link.classList.toggle('active', active);
      if (active) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
  }
  window.addEventListener('scroll', () => {if (!frame) frame = requestAnimationFrame(updateSection);}, {passive:true});
  window.addEventListener('resize', updateSection);
  updateSection();
})();
