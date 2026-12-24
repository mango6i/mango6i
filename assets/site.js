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
      feedback(button.dataset.success || (button.closest('dd') ? '包名已复制' : '源地址已复制'));
    } else {
      window.prompt('请手动复制', button.dataset.copy);
    }
  });
});

function loadBookmarks() {
  try {
    const values = JSON.parse(storage.get('saved'));
    return new Set(Array.isArray(values) ? values.filter(s => typeof s === 'string') : []);
  } catch { return new Set(); }
}
let bookmarks = loadBookmarks();
let temporary = false;
const saveButtons = $$('[data-save]');
function syncBookmarks() {
  for (const button of saveButtons) {
    const pressed = bookmarks.has(button.dataset.save);
    button.setAttribute('aria-pressed', String(pressed));
    button.title = pressed ? '取消收藏' : '收藏';
    button.setAttribute('aria-label', button.title + ' ' + button.dataset.name);
  }
  if ($('#saved')) {
    const count = saveButtons.filter(button => bookmarks.has(button.dataset.save)).length;
    $('#saved small').textContent = count;
    $('#saved small').hidden = !count;
  }
}
function reloadBookmarks() {
  if (!temporary) bookmarks = loadBookmarks();
  syncBookmarks();
  refreshCollection?.();
}
let refreshCollection;
for (const button of saveButtons) {
  button.addEventListener('click', () => {
    if (!temporary) bookmarks = loadBookmarks();
    const id = button.dataset.save;
    const removing = bookmarks.has(id);
    if (removing) bookmarks.delete(id);
    else bookmarks.add(id);
    const serialized = JSON.stringify([...bookmarks]);
    storage.set('saved', serialized);
    temporary = storage.get('saved') !== serialized;
    syncBookmarks();
    refreshCollection?.();
    if (button.closest('[hidden]')) $('#saved')?.focus({preventScroll: true});
    feedback((removing ? '已取消收藏' : '已收藏') + (temporary ? '，仅本页有效' : ''));
  });
}
syncBookmarks();
window.addEventListener('pageshow', reloadBookmarks);
window.addEventListener('storage', event => {
  if (event.key === 'guoguo-saved' || event.key === null) reloadBookmarks();
});

function initLibrary() {
  const input = $('#q');
  const filters = $$('[data-category]');
  const views = $$('[data-view]');
  const grid = $('#grid');
  const saved = $('#saved');
  const recent = $('#recent');
  const arch = $('#arch');
  const params = new URL(location.href).searchParams;
  let category = filters.find(b => b.dataset.category === params.get('cat'))?.dataset.category || 'all';
  let savedOnly = params.get('saved') === '1';
  let latest = params.get('sort') === 'recent';
  if (Array.from(arch.options).some(option => option.value === params.get('arch'))) {
    arch.value = params.get('arch');
  }
  input.value = (params.get('q') || '').slice(0, input.maxLength);
  const normalize = text => text.normalize('NFKC').toLowerCase().replace(/[\s·_-]+/g, '');
  const groups = $$('#grid, .records').map(group => {
    const entries = $$('[data-item]', group).map((item, order) => ({
      item, row: item.closest('.entry'), order,
      path: item.getAttribute('href'), versions: item.dataset.versions?.split(' '),
      names: normalize(item.dataset.search), terms: normalize(item.dataset.terms),
      time: Number(item.dataset.time), id: item.dataset.id
    }));
    return {group, entries};
  });
  function update(save = true) {
    const query = input.value.trim();
    const search = normalize(query);
    let count = 0;
    for (const {group, entries} of groups) {
      const matches = [];
      for (const entry of entries) {
        const {item, row, names, terms, id} = entry;
        const nameMatch = names.includes(search);
        const match = (category === 'all' || item.dataset.cat === category) &&
          (!arch.value || arch.value === item.dataset.arch) &&
          (!savedOnly || bookmarks.has(id)) && (nameMatch || terms.includes(search));
        item.hidden = row.hidden = !match;
        if (match && entry.versions) {
          const selected = entry.versions.find(v => search.endsWith(normalize(v)));
          const suffix = selected ? '?version=' + encodeURIComponent(selected) : '';
          item.setAttribute('href', entry.path + suffix);
        }
        entry.rank = nameMatch ? 0 : 1;
        if (match) matches.push(entry);
      }
      matches.sort((a, b) => a.rank - b.rank || (latest && b.time - a.time) || a.order - b.order);
      // Reorder real rows so keyboard navigation follows the visible order.
      let cursor = group.firstElementChild;
      for (const entry of matches) {
        if (cursor !== entry.row) group.insertBefore(entry.row, cursor);
        cursor = entry.row.nextElementSibling;
      }
      count += matches.length;
      group.hidden = !matches.length;
      group.classList.toggle('show-updates', latest);
      if (group.closest('.archive')) group.closest('.archive').hidden = !matches.length;
    }
    for (const b of filters) b.setAttribute('aria-pressed', String(b.dataset.category === category));
    saved.setAttribute('aria-pressed', String(savedOnly));
    recent.setAttribute('aria-pressed', String(latest));
    $('#count').textContent = count;
    $('#empty').hidden = count > 0;
    const noSaved = savedOnly && $('#saved small').hidden;
    $('#empty h3').textContent = noSaved ? '还没有收藏插件' : '没有找到匹配的插件';
    $('#empty p').textContent = noSaved ? '点插件旁的书签，就能保存在此浏览器中。' :
      savedOnly ? '当前收藏中没有匹配项，试试取消筛选。' : '试试其他名称、功能或架构。';
    if (save) {
      const url = new URL(location.href);
      for (const [key, value] of Object.entries({q: query, cat: category === 'all' ? '' : category,
          arch: arch.value, saved: savedOnly ? '1' : '', sort: latest ? 'recent' : ''})) {
        if (value) url.searchParams.set(key, value);
        else url.searchParams.delete(key);
      }
      history.replaceState({...history.state, position: null}, '', url.href);
    }
  }
  refreshCollection = () => update(false);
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
  function revealResults(force = false) {
    const library = $('#plugins');
    if (force || library.getBoundingClientRect().top < $('.site-header').offsetHeight) {
      library.scrollIntoView({block: 'start', behavior: 'auto'});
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
      revealResults();
    }));
  }
  filters.forEach(b => b.addEventListener('click', () => {
    category = category === b.dataset.category ? 'all' : b.dataset.category;
    input.value = '';
    update();
    revealFilter(true);
    revealResults(true);
  }));
  saved.addEventListener('click', () => {
    savedOnly = !savedOnly;
    update();
    revealResults();
  });
  recent.addEventListener('click', () => {
    latest = !latest;
    update();
    revealResults();
  });
  arch.addEventListener('change', () => { update(); revealResults(); });
  input.addEventListener('input', event => {
    if (!event.isComposing) { update(); revealResults(); }
  });
  input.addEventListener('compositionend', () => {
    if (input.value.trim() !== (new URL(location.href).searchParams.get('q') || '')) {
      update();
      revealResults();
    }
  });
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
    input.value = arch.value = '';
    savedOnly = latest = false;
    update();
    revealFilter(true);
    revealResults();
    input.focus({preventScroll: true});
  });
  update(false);
  revealFilter(false);
}

// Preserve the exact listing (including its keyboard focus) when returning from a detail.
function initNavigation() {
  const listing = $('#plugins');
  const back = $('#back');
  if (listing) {
    if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
    const saved = history.state?.position;
    if (saved) {
      $('.filters').scrollLeft = saved.filters;
    }
    window.addEventListener('pageshow', () => {
      const position = history.state?.position;
      if (position && !history.state?.dialog) {
        const target = $$('a[data-item]').find(a => a.getAttribute('href') === position.focus);
        target?.focus({preventScroll: true});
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
        focus: link.getAttribute('href')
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
    (document.body.classList.contains('detail') ? '返回插件列表' : '返回首页');
  back.title = label;
  back.setAttribute('aria-label', label);
}

const viewer = $('#viewer');
const images = $$('.strip a');
function drawShot(index, retry = false) {
  const image = $('img', viewer);
  const link = images[index];
  const url = new URL(link.href);
  if (retry) url.searchParams.set('retry', Date.now());
  const loading = $('.loading', viewer);
  const again = $('.retry-full', viewer);
  loading.hidden = false;
  again.hidden = image.hidden = true;
  image.onload = () => {
    loading.hidden = again.hidden = true;
    image.hidden = false;
  };
  image.onerror = () => {
    image.hidden = loading.hidden = true;
    again.hidden = false;
  };
  image.alt = $('img', link).alt;
  image.src = url.href;
  $('.position', viewer).textContent = (index + 1) + ' / ' + images.length;
}
function initGallery() {
  $('.retry-full', viewer).addEventListener('click', () => drawShot(history.state.slide, true));
  images.forEach((link, n) => {
    const thumbnail = $('img', link);
    const retry = $('.retry', link);
    const label = link.getAttribute('aria-label');
    function state(status) {
      link.dataset.status = status;
      retry.hidden = status !== 'error';
      link.setAttribute('aria-label', retry.hidden ? label : '重新加载' + thumbnail.alt);
    }
    thumbnail.addEventListener('load', () => state('ready'));
    thumbnail.addEventListener('error', () => state('error'));
    state(thumbnail.complete ? (thumbnail.naturalWidth ? 'ready' : 'error') : 'loading');
    link.addEventListener('click', event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      if (link.dataset.status === 'error') {
        state('loading');
        const src = new URL(thumbnail.src);
        src.searchParams.set('retry', Date.now());
        thumbnail.src = src.href;
        thumbnail.loading = 'eager';
        return;
      }
      openDialog('viewer', n);
    });
  });
  function step(change) {
    const slide = (history.state.slide + change + images.length) % images.length;
    history.replaceState({...history.state, slide}, '');
    drawShot(slide);
  }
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

function initDownloads(panel) {
  const files = $$('.release-files a', panel);
  const picker = $('select', panel);
  const date = $('time', panel);
  const link = $('.copy-url', panel);
  const checksum = $('.checksum', panel);
  const latest = files[0].dataset.version;
  const param = new URL(location.href).searchParams.get('version');
  files.forEach((file, index) => {
    const version = file.dataset.version;
    picker.add(new Option(version + (index ? ' · 历史版' : ' · 最新版'), version));
  });

  function selectFile(file) {
    const {version, published, sha256} = file.dataset;
    picker.value = version;
    files.forEach(item => { item.hidden = item !== file; });
    link.dataset.copy = file.href;
    date.dateTime = date.textContent = published;
    $('code', checksum).textContent = $('button', checksum).dataset.copy = sha256;
    $('[data-file-version]').textContent = version;
    $('[data-file-size]').textContent = $('small', file).textContent;
  }
  const requested = files.find(file => file.dataset.version === param);
  selectFile(requested || files[0]);
  if (param && !requested) feedback('未收录此版本，已显示 ' + latest);
  picker.addEventListener('change', () => {
    selectFile(files[picker.selectedIndex]);
    // Choosing a file shouldn't add extra steps to the user's way back to the list.
    const url = new URL(location.href);
    if (picker.value === latest) url.searchParams.delete('version');
    else url.searchParams.set('version', picker.value);
    history.replaceState(history.state, '', url.href);
  });
  link.hidden = $('.version-picker', panel).hidden = $('.release-meta', panel).hidden = false;
  panel.classList.add('enhanced');
}

if ($('#plugins')) initLibrary();
initNavigation();
if ($('#versions')) initDownloads($('#versions'));
if (viewer) initGallery();
syncDialog();
