"""Build the public pages from the APT index. Python 3.10+, no dependencies."""
from datetime import datetime, timedelta, timezone
from html import escape as esc
import argparse
from publication import (ARCHES, PREFIX, addresses, cautions, firmware, make_media,
                         read, sync_index, update_events)
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent.parent
SOURCE = PREFIX
KEYWORDS = read('keywords.json')
VERSIONS = read('versions.json')
REPO = 'https://github.com/mango6i/mango6i'
FEATURES = json.loads((ROOT / '_web/details.json').read_text('utf-8'))
# Keep gallery additions independent of the featured cards and their order.
SCREENSHOTS = json.loads((ROOT / '_web/screenshots.json').read_text('utf-8'))
CATEGORIES = {
    'all': ('全部', 'Squares'), 'display': ('锁屏与状态栏', 'LockKeyhole'),
    'control': ('控制中心', 'SlidersHorizontal'), 'clean': ('相册与清理', 'Images'),
    'apps': ('应用与数据', 'Layers'), 'network': ('网络与连接', 'Wifi'),
    'backup': ('备份与恢复', 'DatabaseBackup'), 'tools': ('调试与依赖', 'Wrench'),
    'archive': ('旧版归档', 'Archive')
}
SECTIONS = {
    'all': ('全部', 'Squares'), 'common': ('常用', 'Package'),
    'utilities': ('插件工具', 'Wrench'), 'ui': ('界面精简', 'PanelsTopLeft'),
    'archive': ('旧版归档', 'Archive')
}
SECTION_IDS = {label: key for key, (label, _) in SECTIONS.items()}


def packages():
    result = {}
    for entry in re.split(r'\n\s*\n', (ROOT / 'Packages').read_text('utf-8').strip()):
        fields = {}
        for line in entry.splitlines():
            if line.startswith((' ', '\t')):
                fields[key] += '\n' + line[1:]
            else:
                key, value = line.split(':', 1)
                fields[key] = value.strip()
        slug = fields['Package']
        if not re.fullmatch(r'[a-z0-9][a-z0-9+.-]+', slug) or slug in result:
            raise ValueError(f'Check package identifier or duplicate versions: {slug}')
        fields.setdefault('Name', slug)
        fields.setdefault('Section', '插件工具')
        if fields['Section'] not in SECTION_IDS:
            raise ValueError(f"Add section to SECTIONS: {fields['Section']}")
        result[slug] = fields
    return result


PACKAGES = packages()
# The first 20 cards retain the editor's order. Topic filters also cover the
# rest of the APT inventory; sections in catalog.html still match Sileo.
TOPICS = {
    'display': 'autofaceunlock barbatteryinfo batterypercentx dndbannerpypass hideallbar '
               'hidescreenshotpreview perfectgrabber perfectstatusbar perfectxtime '
               'pullclearnc qqnotiavatar smallbanners wechatnotiavatar',
    'control': 'alipayscan ccbadgeclear cccellularrate ccpower ccsim ccswitchdata '
               'quantumultxlauncher tinyccmodules wechatscan',
    'clean': 'disableshuttersound',
    'apps': 'actionbarreborn appdata autoclosefolder awemepurification bdwphooks '
            'blblnoads classickeyboardxs disablepastetips killapps mgtvnoads '
            'noteswordcount pulloverpro storeswitchaccounts wcpureextension weibonoads',
    'network': '3dnetworkfixer disablectnotifyui',
    'tools': 'flexlist lookinloader mterminal openssh showtouch',
}
TOPIC = {key: group for group, keys in TOPICS.items() for key in keys.split()}
# Every indexed package gets a full detail page. Featured cards and their
# icons/screenshots are configured in _web/details.json.
FEATURED = [k for k in FEATURES if k in PACKAGES and PACKAGES[k]['Section'] != '旧版归档']
ORDER = FEATURED + sorted((k for k in PACKAGES if k not in FEATURED),
                          key=lambda k: (PACKAGES[k]['Section'] == '旧版归档',
                                         PACKAGES[k]['Name'].casefold(), k))


def metadata(slug):
    item = _metadata(slug)
    item['title'] = re.sub(r'(?i)[- ]rootless$', '', item['title'])
    return item


def _metadata(slug):
    p = PACKAGES[slug]
    if slug in FEATURES:
        return {k: v for k, v in FEATURES[slug].items() if k != 'reference'}
    if p['Section'] == '旧版归档':
        return dict(title=p['Name'], category='archive',
                    summary=record_note(p), icon='Archive', color='slate')
    token = slug.split('.')[-1].removesuffix('-rootless')
    return dict(title=p['Name'], category=TOPIC.get(token, 'tools'),
                summary=p['Description'].split('原名：')[0].strip(),
                **catalog_icon(slug, SECTION_IDS[p['Section']]))


def record_note(p):
    if p['Section'] == '旧版归档':
        return '旧版归档，仅保留版本记录。兼容性未经核验。'
    return '网页暂未提供详细说明。软件源索引仍保留此条目。'
ARCHIVED = sum(p['Section'] == '旧版归档' for p in PACKAGES.values())


def icon(name, root='./'):
    return f'<svg class="icon" aria-hidden="true" focusable="false"><use href="{root}assets/icons.svg?v=20261215#{name}"/></svg>'


def tile(item, root='./'):
    return f'<span class="tile {item["color"]}" aria-hidden="true">{icon(item["icon"], root)}</span>'


def copy_button(root, value=SOURCE, label='复制源地址', compact=False):
    content = '' if compact else esc(label)
    css = 'round' if compact else 'button secondary'
    return f'<button type="button" class="{css}" data-copy="{esc(value)}" aria-label="{label}" title="{label}">{icon("Copy", root)}{content}</button>'


def add_button(root, direct=False):
    action = '' if direct else ' data-add'
    return f'<a class="button primary" href="sileo://source/{SOURCE}"{action}>{icon("Plus", root)}添加到 Sileo</a>'


def page(path, section, title, description, body, *, downloads=False):
    root = '../' if '/' in path else './'
    revision = '20261224' if downloads or section != 'detail' else '20261215'
    i = lambda name: icon(name, root)
    def nav_link(href, name, key):
        current = ' aria-current="page"' if section == key else ''
        return f'<a href="{root}{href}"{current}>{name}</a>'
    nav = nav_link('', '首页', 'home') + nav_link('catalog.html', '插件目录', 'catalog')
    fallback = '../#plugins' if section == 'detail' else './'
    back = '' if section == 'home' else f'<a href="{fallback}" id="back" class="header-back">{i("ChevronLeft")}返回</a>'
    footer_line = '你会遇到一个人，她迟到的爱全部都补偿给你，她会更爱你而且只爱你'
    content = f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="color-scheme" content="light dark">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <link rel="icon" href="{root}assets/fruit.svg" type="image/svg+xml">
  <script>try{{document.documentElement.dataset.theme=localStorage.getItem('guoguo-theme')||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light')}}catch{{}}</script>
  <link rel="stylesheet" href="{root}assets/site.css?v={revision}">
  <script src="{root}assets/site.js?v={revision}" defer></script>
</head>
<body class="{section}">
  <a class="skip" href="#main">跳到正文</a>
  <header class="site-header">
    <div class="wrap header-inner">
      {back}<a href="{root}" class="brand" aria-label="果果源首页"><img alt="" src="{root}assets/fruit.svg" width="36" height="36">果果源</a>
      <nav id="links" aria-label="主导航">{nav}<a href="#guide" data-guide>加源指南</a></nav>
      <div class="utilities">
        <a class="github" href="{REPO}" aria-label="GitHub 仓库" target="_blank" rel="noopener noreferrer">{i('Github')}<span>GitHub</span></a>
        <button class="round" id="theme" aria-label="切换深色模式" title="切换深色模式">{i('Moon')}{i('Sun')}</button>
        <button class="round" id="menu" aria-label="导航菜单" aria-expanded="false" aria-controls="links">{i('Menu')}{i('X')}</button>
      </div>
    </div>
  </header>
  <main id="main" class="wrap">
{body}
  </main>
  <footer class="wrap footer">
    <p>{footer_line}</p>
    <a href="{SOURCE}">{SOURCE}</a>
  </footer>
  <dialog id="guide" aria-labelledby="guide-title">
    <div class="guide-body">
      <button class="round close" aria-label="关闭加源指南" data-close>{i('X')}</button>
      <img src="{root}assets/fruit.svg" alt="" width="50" height="50">
      <h2 id="guide-title">添加果果源</h2>
      <figure class="qr"><img src="{root}assets/source.png" width="164" height="164" alt="果果源首页二维码"><figcaption>用 iPhone 扫码打开果果源首页</figcaption></figure>
      <p>在 iPhone 上轻点「添加到 Sileo」，然后在 Sileo 中确认。</p>
      <p>手动添加时，先复制下方地址。打开 Sileo 的「软件源」，轻点右上角的「＋」，粘贴地址并确认。</p>
      <div class="address"><code>{SOURCE}</code></div>
      <div class="actions">{add_button(root, True)}{copy_button(root)}</div>
    </div>
  </dialog>
  <button class="round to-top" aria-label="回到顶部" title="回到顶部" hidden>{i('ArrowUp')}</button>
  <div id="toast" role="status" aria-live="polite"></div>
</body>
</html>
'''
    content = '\n'.join(line.rstrip() for line in content.split('\n'))
    (ROOT / path).write_text(content, encoding='utf-8', newline='\n')


def hero():
    return f'''    <section class="hero">
      <div class="hero-copy">
        <h1>果果源</h1>
        <p><span class="wide-copy">以 iOS 15+ 无根插件为主，也收录有根版本</span><span class="small-copy">iOS 15+ · 无根为主</span></p>
        <div class="actions">{add_button('./')}{copy_button('./')}</div>
      </div>
      <div class="sky" aria-hidden="true">
        <div class="orbit"></div>
        <img src="./assets/mango.webp" alt="" fetchpriority="high" width="1320" height="660">
      </div>
    </section>'''


def library(catalog=False):
    categories = SECTIONS if catalog else CATEGORIES
    title = '插件目录' if catalog else '全部插件'
    tag = 'h1' if catalog else 'h2'
    filters = []
    for key, (text, symbol) in categories.items():
        count = sum(p['Section'] == text for p in PACKAGES.values())
        suffix = f'<small>{count}</small>' if catalog and key != 'all' else ''
        active = str(key == 'all').lower()
        filters.append(f'<button type="button" data-category="{key}" aria-pressed="{active}">{icon(symbol)}{text}{suffix}</button>')
    view = '' if catalog else f'''<div class="switcher" role="group" aria-label="显示方式">
            <button aria-label="卡片视图" title="卡片视图" aria-pressed="true" data-view="grid">{icon('Squares')}</button>
            <button aria-label="列表视图" title="列表视图" aria-pressed="false" data-view="list">{icon('List')}</button>
          </div>'''
    return f'''      <div class="library-controls">
        <div class="tools">
          <{tag} id="library-title">{title}<span id="count" aria-live="polite">{len(PACKAGES)}</span></{tag}>
          <div class="quick">
            <button id="recent" aria-pressed="false" title="按本源收录或版本更新时间排序" aria-label="最近更新">{icon('Recent')}<span>最近更新</span></button>
            <button id="saved" aria-pressed="false" title="只看此浏览器中的收藏" aria-label="我的收藏">{icon('Bookmark')}<span>收藏</span><small hidden></small></button>
          </div>
          {view}
        </div>
        <div class="filterbar">
          <div class="find">
            <label class="search">{icon('Search')}<input id="q" type="search" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="搜索名称、包名或功能" placeholder="搜索名称、包名或功能" maxlength="120"><kbd>/</kbd></label>
            <label class="arch"><select id="arch" aria-label="筛选架构"><option value="">全部架构</option><option value="iphoneos-arm64">无根版</option><option value="iphoneos-arm">有根版</option></select>{icon('ChevronDown')}</label>
          </div>
          <div class="filters" role="group" aria-label="筛选分类">{''.join(filters)}</div>
        </div>
      </div>'''


def bookmark(slug, item, root='./'):
    name = esc(item['title'] + ' ' + ARCHES[PACKAGES[slug]['Architecture']])
    return (f'<button class="bookmark" type="button" data-save="{slug}" data-name="{name}" '
            f'aria-pressed="false" aria-label="收藏 {name}" title="收藏">{icon("Bookmark", root)}</button>')


def search_fields(slug, item, category):
    p = PACKAGES[slug]
    stamp = UPDATES[slug]['time']
    # Keep the original display name and package identifier searchable.
    fields = {'cat': category, 'id': slug, 'arch': p['Architecture'], 'time': str(stamp),
              'search': f'{p["Name"]} {item["title"]} {slug}',
              'terms': ' '.join([item['summary'], KEYWORDS.get(item['title'], '')])}
    if slug in VERSIONS:
        fields['versions'] = ' '.join(r['version'] for r in VERSIONS[slug])
        fields['terms'] += ' 历史版本 ' + ' '.join(item['title'] + ' ' + r['version'] for r in VERSIONS[slug])
    return 'data-item ' + ' '.join(f'data-{k}="{esc(v)}"' for k, v in fields.items())


def event_label(slug):
    event = UPDATES[slug]
    day = datetime.fromtimestamp(event['time'], timezone(timedelta(hours=8))).date()
    return f'<time class="when" datetime="{day}">{day} {event["kind"]}</time>'


def versions_badge(slug):
    if slug not in VERSIONS:
        return ''
    return f'<small class="version-count">{len(VERSIONS[slug])} 个版本</small>'


def card(slug):
    p, item = PACKAGES[slug], metadata(slug)
    category = item['category']
    arch = ARCHES[p['Architecture']]
    return f'''        <div class="entry">
          <a class="card" {search_fields(slug, item, category)} href="./depictions/{slug}.html">
            {tile(item)}
            <div class="card-title">
              <h3>{esc(item['title'])}{versions_badge(slug)}</h3>
              <div class="version"><span>{esc(p['Version'])}</span><span>{arch}</span><span>{CATEGORIES[category][0]}</span></div>
              {event_label(slug)}
            </div>
            <p>{esc(item['summary'])}</p>
          </a>
          {bookmark(slug, item)}
        </div>'''


def empty():
    return f'''      <div id="empty" hidden>
        {icon('SearchX')}<h3>没有找到匹配的插件</h3>
        <p></p>
        <button class="button secondary" id="reset">清除搜索和筛选</button>
      </div>'''


def home():
    cards = '\n'.join(map(card, ORDER))
    body = f'''{hero()}
    <section id="plugins" aria-labelledby="library-title">
{library()}
      <div class="grid" id="grid">
{cards}
      </div>
{empty()}
    </section>'''
    page('index.html', 'home', '果果源 · iOS 插件源',
         '以 iOS 15+ 无根插件为主，也收录有根版本。浏览全部插件，查看中文说明、版本、依赖和截图，或添加到 Sileo。', body)


def file_size(size):
    return f'{size / 1048576:.2f} MB' if size >= 1048576 else f'{size / 1024:.1f} KB'


def info(p, root, *, overview=False):
    size = file_size(int(p['Size']))
    version = esc(p['Version'])
    if p['Package'] in VERSIONS:
        version = f'<span data-file-version>{version}</span>'
        size = f'<span data-file-size>{size}</span>'
    by = p.get('Author', '').split('<')[0].strip()
    copy = '' if overview else copy_button(root, p["Package"], "复制包名", True)
    rows = [('包名', f'<code>{p["Package"]}</code>{copy}')]
    if by and not overview:
        rows.append(('作者', esc(by)))
    rows.extend([('版本号', version), ('架构', esc(p['Architecture'])), ('文件大小', size), ('分类', esc(p['Section']))])
    deps = []
    for part in p.get('Depends', '').split(','):
        part = part.strip()
        if part:
            deps.append(f'<li>{esc(part)}</li>')
    if deps:
        rows.append(('依赖', '<ul class="dependencies">' + ''.join(deps) + '</ul>'))
    else:
        rows.append(('依赖', '未列出'))
    return '<dl>' + ''.join(f'<div><dt>{title}</dt><dd>{content}</dd></div>' for title, content in rows) + '</dl>'


def catalog_icon(slug, key):
    if key == 'archive':
        return {'color': 'slate', 'icon': 'Archive'}
    token = slug.split('.')[-1].removesuffix('-rootless')
    styles = {
        '3dnetworkfixer': 'blue Wifi', 'actionbarreborn': 'indigo Keyboard',
        'alipayscan': 'blue ScanLine', 'appdata': 'violet AppData',
        'autoclosefolder': 'orange FolderClosed', 'autofaceunlock': 'teal ScanFace',
        'awemepurification': 'slate Sparkles', 'barbatteryinfo': 'teal Battery',
        'batterypercentx': 'green BatteryCharging', 'bdwphooks': 'blue CloudDownload',
        'blblnoads': 'pink Play', 'ccbadgeclear': 'coral BellOff',
        'cccellularrate': 'green Radio', 'ccpower': 'coral Power',
        'ccsim': 'indigo Smartphone', 'ccswitchdata': 'green ArrowUpDown',
        'classickeyboardxs': 'slate Keyboard', 'disablectnotifyui': 'green Phone',
        'disablepastetips': 'orange Clipboard', 'disableshuttersound': 'slate CameraOff',
        'dndbannerpypass': 'indigo Moon', 'flexlist': 'teal ListChecks',
        'hideallbar': 'blue Smartphone', 'hidescreenshotpreview': 'violet Images',
        'killapps': 'coral AppWindow', 'lookinloader': 'indigo Layers',
        'mgtvnoads': 'orange Play', 'mterminal': 'slate SquareTerminal',
        'noteswordcount': 'orange NotebookText', 'openssh': 'slate SquareTerminal',
        'perfectgrabber': 'blue Clock', 'perfectstatusbar': 'teal Ellipsis',
        'perfectxtime': 'indigo Clock', 'pullclearnc': 'blue BellOff',
        'pulloverpro': 'violet PictureInPicture', 'qqnotiavatar': 'blue MessageCircle',
        'quantumultxlauncher': 'indigo Network', 'showtouch': 'violet MousePointerClick',
        'smallbanners': 'orange Bell', 'storeswitchaccounts': 'blue CircleUserRound',
        'tinyccmodules': 'coral SlidersHorizontal', 'wcpureextension': 'green Sparkles',
        'wechatnotiavatar': 'teal MessageCircle', 'wechatscan': 'green ScanLine',
        'weibonoads': 'coral Radio'
    }
    color, symbol = styles.get(token, 'blue Package').split()
    return {'color': color, 'icon': symbol}


def catalog_entry(p):
    slug = p['Package']
    section = p['Section']
    key = SECTION_IDS[section]
    item = metadata(slug)
    name = esc(item['title'])
    arch = ARCHES[p['Architecture']]
    return f'''        <div class="entry">
          <a class="record" {search_fields(slug, item, key)} href="./depictions/{slug}.html">
            {tile(item)}<span class="record-name"><strong>{name}{versions_badge(slug)}</strong><code>{slug}</code>{event_label(slug)}</span>
            <span class="section-name">{section}</span><span class="record-version">{esc(p["Version"])} · {arch}</span>
          </a>
          {bookmark(slug, item)}
        </div>'''


def catalog():
    items = sorted(PACKAGES.values(), key=lambda p: p['Name'].casefold())
    active = '\n'.join(catalog_entry(p) for p in items if p['Section'] != '旧版归档')
    archive = '\n'.join(catalog_entry(p) for p in items if p['Section'] == '旧版归档')
    body = f'''    <section id="plugins" aria-labelledby="library-title">
{library(True)}
      <div class="records">
{active}
      </div>
      <section class="archive">
        <h2>{icon('Archive')}旧版归档</h2>
        <p>以下记录仅供查阅，安全性和兼容性未经重新核验，不建议安装。</p>
        <div class="records">
{archive}
        </div>
      </section>
{empty()}
    </section>
    <p class="note">版本信息取自本源索引。安装前，请在 Sileo 中核对设备架构、系统版本和依赖。</p>'''
    page('catalog.html', 'catalog', '插件目录 · 果果源',
         f'浏览果果源的 {len(PACKAGES)} 条软件包记录，含 {ARCHIVED} 条旧版归档。', body)


def gallery(slug, item):
    gallery_info = SCREENSHOTS.get(slug, item)
    pics = gallery_info.get('images', [])
    if not pics:
        return ''
    heading = esc(gallery_info.get('heading', '插件截图'))
    size = ' style="flex-basis:min(100%,520px)"' if gallery_info.get('wide') else ''
    single = ' hidden' if len(pics) == 1 else ''
    links = []
    for n, filename in enumerate(pics, 1):
        if not re.fullmatch(r'[\w.-]+\.(jpg|png|webp)', filename) or not (ROOT / 'depictions/img' / filename).is_file():
            raise ValueError(f'Missing screenshot: {filename}')
        label = f'{esc(item["title"])} 截图 {n}'
        media = MEDIA[filename]
        preview = media['web'].removeprefix('depictions/')
        w, h = media['width'], media['height']
        links.append(f'<a{size} href="img/{filename}" class="frame" aria-label="查看{label}">'
                     f'<img loading="lazy" width="{w}" height="{h}" src="{preview}" alt="{label}">'
                     '<span class="retry" hidden>加载失败，点此重试</span></a>')
    i = lambda name: icon(name, '../')
    return f'''          <section class="shots">
            <h2>{heading}<span>{len(pics)}</span></h2>
            <div class="strip">{''.join(links)}</div>
          </section>
          <dialog id="viewer" aria-label="查看插件截图">
            <button class="round close" data-close aria-label="关闭截图">{i('X')}</button>
            <button class="round prev" aria-label="上一张"{single}>{i('ChevronLeft')}</button>
            <span class="loading" role="status" hidden>正在加载图片…</span>
            <button type="button" class="retry-full" hidden>加载失败，重新加载</button>
            <img alt="">
            <button class="round next" aria-label="下一张"{single}>{i('ChevronRight')}</button>
            <div class="position" aria-live="polite"{single}></div>
          </dialog>'''


def native_gallery(slug):
    """Every package gets a native description, even when it has no screenshots."""
    item, p = metadata(slug), PACKAGES[slug]
    gallery_info = SCREENSHOTS.get(slug, item)
    urls = addresses(slug, item)
    if any(p.get(k) != value for k, value in urls.items()):
        raise ValueError(f'Stale metadata for {slug}. Run build.py --sync')
    target = ROOT / 'depictions/sileo' / (slug + '.json')
    shots = []
    for n, filename in enumerate(gallery_info.get('images', []), 1):
        media = MEDIA[filename]
        shots.append({'url': SOURCE + media['preview'], 'fullSizeURL': SOURCE + media['native'],
                      'accessibilityText': f'{item["title"]} 截图 {n}'})
    description = description_for(item, p)
    if item.get('note'):
        description += '\n\n' + item['note']
    views = []

    def block(text):
        views.append({'class': 'DepictionMarkdownView', 'markdown': text, 'useSpacing': True})

    if cautions(p):
        block('**' + ' '.join(cautions(p)) + '**')
    if shots:
        views.extend([
            {'class': 'DepictionHeaderView', 'title': gallery_info.get('heading', '插件截图')},
            {'class': 'DepictionScreenshotsView',
             'itemSize': '{288, 220}' if gallery_info.get('wide') else '{160, 346}',
             'itemCornerRadius': 12, 'screenshots': shots},
        ])
    views.append({'class': 'DepictionHeaderView', 'title': '插件说明'})
    block(description)
    views.append({'class': 'DepictionHeaderView', 'title': '兼容性'})
    block(ARCHES[p['Architecture']] + ' · ' + firmware(p) + '\n\n系统要求来自包内依赖，安装前请核对设备环境。')
    if p.get('Conflicts'):
        block('**声明冲突**\n\n' + '、'.join(k.strip() for k in p['Conflicts'].split(',')))
    if slug in VERSIONS:
        views.append({'class': 'DepictionTableButtonView', 'title': '下载当前或历史版本',
                      'action': urls['Depiction'] + '#versions'})
    else:
        views.append({'class': 'DepictionTableButtonView', 'title': '查看网页版', 'action': urls['Depiction']})
    native = {'class': 'DepictionTabView', 'minVersion': '0.1',
              'tabs': [{'class': 'DepictionStackView', 'tabname': '详情', 'views': views}]}
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(native, ensure_ascii=False, indent=2) + '\n',
                      encoding='utf-8', newline='\n')


def description_for(item, p):
    description = item.get('overview', p['Description']).split('原名：')[0].strip()
    return re.sub(r'https?://[^\s，。]+', '', description).strip()


def compatibility(p):
    notice = ''.join(f'<p class="caution">{esc(line)}</p>' for line in cautions(p))
    conflicts = ''
    if p.get('Conflicts'):
        ids = ''.join(f'<li>{esc(key.strip())}</li>' for key in p['Conflicts'].split(','))
        conflicts = (f'<details class="conflicts"><summary>声明冲突 · {len(p["Conflicts"].split(","))} 项</summary>'
                     f'<ul class="dependencies">{ids}</ul></details>')
    return f'''          <section class="compat">
            <h2>兼容性</h2>
            <p>{esc(firmware(p))} · {ARCHES[p["Architecture"]]} · {esc(p["Architecture"])}</p>
            <p class="hint">系统要求来自包内依赖，安装前请核对设备环境。</p>
            {notice}{conflicts}
          </section>'''


def downloads(slug):
    """Direct links also work in web views with JavaScript disabled."""
    p = PACKAGES[slug]
    files = VERSIONS[slug]
    current = files[0]
    if (current['version'], current['filename'], current['size'], current['sha256']) != (
            p['Version'], p['Filename'], int(p['Size']), p['SHA256']):
        raise ValueError(f'Archive the previous build and update versions.json for {slug}')
    i = lambda name: icon(name, '../')
    links = []
    for record in files:
        version, filename = esc(record['version']), esc(record['filename'])
        size = file_size(record['size'])
        links.append(f'''                <a class="button download" href="../{filename}" download
                   data-version="{version}" data-published="{esc(record['published'])}" data-sha256="{esc(record['sha256'])}"
                   aria-label="下载 {esc(p['Name'])} {version}，{size}">
                  {i('CloudDownload')}<span>{version}</span>下载 .deb<small>{size}</small>
                </a>''')
    files_html = '\n'.join(links)
    return f'''<section id="versions" aria-labelledby="downloads-title">
            <div class="download-heading">
              <h2 id="downloads-title">版本下载{versions_badge(slug)}</h2>
              <button type="button" class="copy-url" data-copy="" data-success="下载链接已复制" hidden>{i('Copy')}复制链接</button>
            </div>
            <div class="download-actions">
              <label class="version-picker" hidden>
                <select aria-label="选择下载版本"></select>{i('ChevronDown')}
              </label>
              <div class="release-files">
{files_html}
              </div>
            </div>
            <div class="release-meta" hidden>
              <div class="release-date" aria-live="polite"><time></time> 发布</div>
              <details class="checksum">
                <summary>SHA-256{i('ChevronDown')}</summary>
                <div><code></code><button type="button" class="round" aria-label="复制 SHA-256" data-copy="" data-success="校验值已复制">{i('Copy')}</button></div>
              </details>
            </div>
            <p class="version-hint">Sileo 提供 {esc(p['Version'])}，历史版本可在此下载。</p>
          </section>
          '''


def detail(slug, path=None):
    item, p = metadata(slug), PACKAGES[slug]
    # An editorial overview describes the indexed record without a package CTA.
    overview = 'overview' in item
    has_versions = slug in VERSIONS and not overview
    description = description_for(item, p)
    desc, name, version = map(esc, (description, p['Name'], p['Version']))
    title = esc(item['title'])
    category = CATEGORIES[item['category']][0]
    i = lambda name: icon(name, '../')
    note = f'<p>{esc(item["note"])}</p>' if item.get('note') else ''
    full_name = f'<p class="full-name">{name}</p>' if title != name else ''
    if has_versions:
        version = '源内 ' + version
    body = f'''    <article class="product{' versioned' if has_versions else ''}">
      <div class="product-header">
        {tile(item, '../')}
        <div>
          <h1>{title}</h1>
          <div class="version"><span>{version}</span><span>{ARCHES[p["Architecture"]]}</span><span>{category}</span></div>
        </div>
        {bookmark(slug, item, '../')}
        {'' if overview else add_button('../')}
      </div>
      <div class="product-content">
        <div class="reading">
          {downloads(slug) if has_versions else ''}{compatibility(p)}
          <section>
            <h2>插件说明</h2>
            <p>{desc}</p>
            {note}
          </section>
{gallery(slug, item)}
        </div>
        <aside>
          <h2>软件包信息</h2>
          {full_name}
          {info(p, '../', overview=overview)}
        </aside>
      </div>
    </article>'''
    page('depictions/' + (path or slug + '.html'), 'detail', item['title'] + ' · 果果源', description, body,
         downloads=has_versions)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--media', action='store_true', help='Render PNG icons and JPEG thumbnails with Node/Sharp')
    cli.add_argument('--sync', action='store_true', help='Refresh APT links, event dates, compressed indexes and hashes')
    options = cli.parse_args()
    items = {k: metadata(k) for k in ORDER}
    if options.media:
        make_media(items, SCREENSHOTS)
    MEDIA = read('media.json')
    if options.sync:
        sync_index(PACKAGES, items)
        PACKAGES = packages()
    UPDATES = read('updates.json')
    if update_events(PACKAGES, UPDATES) != UPDATES:
        raise ValueError('Version history needs a refresh. Run build.py --sync')
    home()
    catalog()
    for slug in ORDER:
        detail(slug)
        native_gallery(slug)
    legacy = 'netskao.deletephotoscompletely-rootless'
    if legacy in FEATURED:
        detail(legacy, 'deletephotoscompletely-rootless.html')
    print(f'{len(ORDER)} HTML + native depictions, {len(PACKAGES)} packages, {ARCHIVED} archived')
