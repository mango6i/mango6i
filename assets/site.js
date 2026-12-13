'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const storage = {
  get(key) { try { return localStorage.getItem('guoguo-' + key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem('guoguo-' + key, value); } catch {} }
};

// Respect the system setting until a visitor chooses a theme.
const systemDark = matchMedia('(prefers-color-scheme: dark)');
const theme = $('#theme');
function setTheme(value) {
  const dark = value ? value === 'dark' : systemDark.matches;
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  const label = dark ? '切换浅色模式' : '切换深色模式';
  theme.title = label;
  theme.setAttribute('aria-label', label);
}
setTheme(storage.get('theme'));
theme.addEventListener('click', () => {
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  storage.set('theme', next);
  setTheme(next);
});
systemDark.addEventListener('change', () => setTheme(storage.get('theme')));
window.addEventListener('pageshow', () => setTheme(storage.get('theme')));

const toTop = $('.to-top');
function showTop() {
  toTop.hidden = window.scrollY < Math.max(innerHeight * 0.8, 420);
}
window.addEventListener('scroll', showTop, {passive: true});
window.addEventListener('pageshow', showTop);
toTop.addEventListener('click', () => {
  window.scrollTo({top: 0, behavior: reduceMotion.matches ? 'auto' : 'smooth'});
  ($('#back') || $('.brand')).focus({preventScroll: true});
});

const menu = $('#menu');
const nav = $('#links');
function showMenu(open) {
  menu.setAttribute('aria-expanded', String(open));
  nav.classList.toggle('open', open);
}
menu.addEventListener('click', () => showMenu(!nav.classList.contains('open')));
document.addEventListener('click', event => {
  if (!menu.contains(event.target)) showMenu(false);
});
document.addEventListener('focusin', event => {
  if (!menu.contains(event.target) && !nav.contains(event.target)) showMenu(false);
});
menu.addEventListener('keydown', event => {
  if (event.key === 'ArrowDown' || event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    showMenu(true);
    $('a', nav).focus();
  }
});

// Browser Back first dismisses a screenshot or the guide.
let currentDialog;
let opener;
function syncDialog() {
  const id = history.state?.dialog;
  const next = id === 'viewer' || id === 'guide' ? document.getElementById(id) : null;
  if (next === currentDialog) return;
  if (currentDialog) {
    if (currentDialog.close) currentDialog.close();
    else currentDialog.removeAttribute('open');
    document.documentElement.classList.remove('modal');
    opener?.focus({preventScroll: true});
  }
  currentDialog = next;
  if (!next) return;
  opener = document.activeElement;
  if (next.id === 'viewer') drawShot(history.state.slide || 0);
  document.documentElement.classList.add('modal');
  if (next.showModal) next.showModal();
  else {
    next.classList.add('fallback');
    next.setAttribute('open', '');
    $('[data-close]', next).focus();
  }
}
function openDialog(id, slide = 0) {
  if (currentDialog) return;
  $('#toast').classList.remove('visible');
  history.pushState({...history.state, dialog: id, slide}, '', location.href);
  syncDialog();
}
function closeDialog() {
  if (currentDialog) history.back();
}
window.addEventListener('popstate', syncDialog);
$$('dialog').forEach(dialog => {
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    closeDialog();
  });
  dialog.addEventListener('click', event => {
    if (event.target === dialog || event.target.closest('[data-close]')) closeDialog();
  });
});
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  if (currentDialog) {
    event.preventDefault();
    closeDialog();
  } else if (nav.classList.contains('open')) {
    showMenu(false);
    menu.focus();
  }
});

const appleMobile = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
  (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
document.body.classList.toggle('apple-device', appleMobile);
$$('[data-guide], [data-add]').forEach(link => {
  link.addEventListener('click', event => {
    if (link.hasAttribute('data-add') && appleMobile) return;
    event.preventDefault();
    showMenu(false);
    openDialog('guide');
  });
});

let toastTimer;
function feedback(message) {
  const toast = $('#toast');
  (currentDialog || document.body).append(toast);
  toast.textContent = message;
  toast.classList.add('visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('visible'), 1900);
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Some embedded browsers disable the asynchronous clipboard API.
    const input = document.createElement('textarea');
    input.value = text;
    input.style.cssText = 'position:fixed;inset:0;width:1px;height:1px;opacity:0;font-size:16px';
    input.readOnly = true;
    (currentDialog || document.body).append(input);
    input.select();
    input.setSelectionRange(0, text.length);
    try { return document.execCommand('copy'); }
    catch { return false; }
    finally { input.remove(); }
  }
}
$$('[data-copy]').forEach(button => {
  button.addEventListener('click', async () => {
    if (await copy(button.dataset.copy)) {
      feedback(button.closest('dd') ? '包名已复制' : '源地址已复制');
    } else {
      window.prompt('请手动复制', button.dataset.copy);
    }
  });
});

function initLibrary() {
  const input = $('#q');
  const items = $$('[data-item]');
  const filters = $$('[data-category]');
  const views = $$('[data-view]');
  const grid = $('#grid');
  const more = $('#all-link');
  const params = new URL(location.href).searchParams;
  let category = filters.find(b => b.dataset.category === params.get('cat'))?.dataset.category || 'all';
  input.value = (params.get('q') || '').slice(0, input.maxLength);
  const normalize = text => text.normalize('NFKC').toLowerCase().replace(/[\s·_-]+/g, '');
  const entries = items.map(item => ({
    item, text: normalize(item.dataset.search + ' ' + ($('h3', item)?.textContent || ''))
  }));
  function update(save = true) {
    const query = input.value.trim();
    const search = normalize(query);
    let count = 0;
    for (const {item, text} of entries) {
      const match = (category === 'all' || item.dataset.cat === category) && text.includes(search);
      item.hidden = !match;
      if (match) count++;
    }
    for (const b of filters) {
      b.setAttribute('aria-pressed', String(b.dataset.category === category));
    }
    $('#count').textContent = count;
    $('#empty').hidden = count > 0;
    for (const group of $$('.records,.archive')) {
      group.hidden = !group.querySelector('[data-item]:not([hidden])');
    }
    if (more) {
      const target = new URL('./catalog.html', location.href);
      if (query) target.searchParams.set('q', query);
      more.href = target.href;
      $('span', more).textContent = query ? '在完整目录中搜索' : more.dataset.default;
    }
    if (save) {
      const url = new URL(location.href);
      if (query) url.searchParams.set('q', query);
      else url.searchParams.delete('q');
      if (category === 'all') url.searchParams.delete('cat');
      else url.searchParams.set('cat', category);
      history.replaceState({...history.state, position: null}, '', url.href);
    }
  }
  function revealFilter(animate) {
    const active = $('.filters [aria-pressed=true]');
    const group = active.parentElement;
    if (group.scrollWidth > group.clientWidth) {
      const left = active.getBoundingClientRect().left - group.getBoundingClientRect().left;
      group.scrollTo({
        left: group.scrollLeft + left + (active.offsetWidth - group.clientWidth) / 2,
        behavior: animate && !reduceMotion.matches ? 'smooth' : 'auto'
      });
    }
  }
  function setView(view) {
    grid.classList.toggle('list', view === 'list');
    views.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === view)));
  }
  if (grid) {
    setView(history.state?.view || (storage.get('view') === 'list' ? 'list' : 'grid'));
    views.forEach(b => b.addEventListener('click', () => {
      const view = b.dataset.view;
      setView(view);
      storage.set('view', view);
      history.replaceState({...history.state, view, position: null}, '');
    }));
  }
  if (more) more.dataset.default = $('span', more).textContent;
  filters.forEach(b => b.addEventListener('click', () => {
    category = b.dataset.category;
    update();
    revealFilter(true);
  }));
  input.addEventListener('input', () => update());
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing) input.blur();
  });
  document.addEventListener('keydown', event => {
    if (event.key === '/' && !currentDialog && event.target !== input &&
        !event.altKey && !event.metaKey && !event.ctrlKey) {
      event.preventDefault();
      input.focus();
      input.select();
    }
  });
  $('#reset').addEventListener('click', () => {
    category = 'all';
    input.value = '';
    update();
    revealFilter(true);
    input.focus();
  });
  update(false);
  revealFilter(false);
}

// Preserve the exact listing (including expanded entries) when returning from a detail.
function initNavigation() {
  const listing = $('#plugins');
  const back = $('#back');
  if (listing) {
    const records = $$('details.record');
    const saved = history.state?.position;
    if (saved) {
      saved.expanded.forEach(i => { if (records[i]) records[i].open = true; });
      $('.filters').scrollLeft = saved.filters;
    }
    window.addEventListener('pageshow', () => {
      const position = history.state?.position;
      if (position && !history.state?.dialog) {
        window.scrollTo(0, position.y);
        $('.filters').scrollLeft = position.filters;
      }
    });
    document.addEventListener('click', event => {
      const link = event.target.closest('a[href]');
      if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey ||
          event.ctrlKey || event.shiftKey || event.altKey || link.target ||
          link.origin !== location.origin || link.pathname === location.pathname) return;
      const position = {
        y: window.scrollY,
        filters: $('.filters').scrollLeft,
        expanded: records.map((d, i) => d.open ? i : -1).filter(i => i >= 0)
      };
      const view = $('[data-view][aria-pressed=true]')?.dataset.view;
      history.replaceState({...history.state, position, view}, '');
      try {
        sessionStorage.setItem('guoguo-link', JSON.stringify({from: location.href, to: link.href}));
      } catch {}
    });
  }
  if (!back) return;
  const previous = history.state?.previous;
  let referrer;
  try {
    const trail = JSON.parse(sessionStorage.getItem('guoguo-link'));
    sessionStorage.removeItem('guoguo-link');
    if (trail?.to === location.href && document.referrer &&
        new URL(trail.from).pathname === new URL(document.referrer).pathname) {
      referrer = trail.from;
    }
  } catch {}
  const url = new URL(previous || referrer || back.href, location.href);
  const root = new URL($('.brand').href);
  const known = [root.pathname, root.pathname + 'index.html', root.pathname + 'catalog.html'];
  if ((previous || referrer) && url.origin === root.origin && known.includes(url.pathname) &&
      history.length > 1) {
    history.replaceState({...history.state, previous: url.href}, '');
    back.href = url.href;
    back.addEventListener('click', event => {
      if (event.button || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
      event.preventDefault();
      history.back();
    });
  }
  const label = back.pathname.endsWith('catalog.html') ? '返回插件目录' :
    (document.body.classList.contains('detail') ? '返回常用插件' : '返回首页');
  back.title = label;
  back.setAttribute('aria-label', label);
}

const viewer = $('#viewer');
const images = $$('.strip a');
function drawShot(index) {
  const image = $('img', viewer);
  const link = images[index];
  image.src = link.href;
  image.alt = $('img', link).alt;
  $('.position', viewer).textContent = (index + 1) + ' / ' + images.length;
}
function initGallery() {
  function step(change) {
    const slide = (history.state.slide + change + images.length) % images.length;
    history.replaceState({...history.state, slide}, '');
    drawShot(slide);
  }
  images.forEach((link, n) => link.addEventListener('click', event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openDialog('viewer', n);
  }));
  $('.prev', viewer).addEventListener('click', () => step(-1));
  $('.next', viewer).addEventListener('click', () => step(1));
  viewer.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft') step(-1);
    if (event.key === 'ArrowRight') step(1);
  });
  let start;
  viewer.addEventListener('touchstart', event => {
    start = event.touches.length === 1 ? event.touches[0] : null;
  }, {passive: true});
  viewer.addEventListener('touchend', event => {
    if (!start || event.touches.length || (window.visualViewport?.scale || 1) > 1) return;
    const dx = event.changedTouches[0].clientX - start.clientX;
    const dy = event.changedTouches[0].clientY - start.clientY;
    if (Math.abs(dx) > Math.max(44, Math.abs(dy) * 1.5)) step(dx < 0 ? 1 : -1);
    start = null;
  }, {passive: true});
}

if ($('#plugins')) initLibrary();
initNavigation();
if (viewer) initGallery();
syncDialog();
