"""Build assets and APT metadata without repacking any .deb."""
import bz2
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / '_web'
PREFIX = 'https://mango6i.github.io/mango6i/'
ARCHES = {'iphoneos-arm64': '无根版', 'iphoneos-arm': '有根版'}
WARNING = '旧版归档，兼容性未经核验，不建议安装。'


def read(name):
    return json.loads((WEB / name).read_text('utf-8'))


def image_name(item):
    return 'assets/packages/' + item.get('image', item['color'] + '-' + item['icon'] + '.png')


def make_media(items, galleries):
    # Editorial entries may supply an original package icon. Keep it intact;
    # generated Lucide tiles are only for entries without a custom image.
    icons = {image_name(item): [item['color'], item['icon']]
             for item in items.values() if 'image' not in item}
    images = sorted({image for slug, item in items.items()
                     for image in galleries.get(slug, item).get('images', [])})
    for image in images:
        if not re.fullmatch(r'[a-zA-Z0-9._-]+\.(?:jpg|webp|png)', image):
            raise ValueError(image)
    subprocess.run(['node', str(WEB / 'media.cjs')], check=True,
                   input=json.dumps(dict(icons=icons, images=images)).encode())


def addresses(key, item):
    return {'Icon': PREFIX + image_name(item),
            'Depiction': PREFIX + 'depictions/' + key + '.html',
            'SileoDepiction': PREFIX + 'depictions/sileo/' + key + '.json'}


def update_events(packages, before):
    now = int(os.environ.get('SOURCE_DATE_EPOCH') or time.time())
    events = {}
    for slug, p in packages.items():
        old = before.get(slug)
        pair = {'version': p['Version'], 'architecture': p['Architecture']}
        if old and all(old[k] == value for k, value in pair.items()):
            events[slug] = old
        else:
            events[slug] = dict(pair, time=now, kind='更新' if old else '收录')
    return events


def sync_index(packages, items):
    events = update_events(packages, read('updates.json'))
    (WEB / 'updates.json').write_text(json.dumps(events, ensure_ascii=False, sort_keys=True, indent=2)
                                      + '\n', 'utf-8', newline='\n')
    rows = []
    for entry in re.split(r'\n\s*\n', (ROOT / 'Packages').read_text('utf-8').strip()):
        slug = re.search(r'^Package:\s*(\S+)', entry, re.M)[1]
        urls = addresses(slug, items[slug])
        lines = []
        for line in entry.splitlines():
            if not line.startswith((' ', '\t')):
                skip = line.partition(':')[0].lower() in ('icon', 'depiction', 'sileodepiction')
            if not skip:
                lines.append(line)
        lines.extend(f'{key}: {value}' for key, value in urls.items())
        rows.append('\n'.join(lines))
    plain = ('\n\n'.join(rows) + '\n').encode()
    files = {'Packages': plain, 'Packages.bz2': bz2.compress(plain), 'Packages.xz': lzma.compress(plain)}
    release = (ROOT / 'Release').read_bytes().split(b'SHA256:\n')[0] + b'SHA256:\n'
    for name, data in files.items():
        (ROOT / name).write_bytes(data)
        release += f' {hashlib.sha256(data).hexdigest()} {len(data)} {name}\n'.encode()
    (ROOT / 'Release').write_bytes(release)


def firmware(p):
    # Disjunctive dependency alternatives aren't unconditional firmware limits.
    terms = []
    for group in p.get('Depends', '').split(','):
        m = re.fullmatch(r'firmware\s*\((>=|<=|>>|<<|=)\s*([0-9.]+)\)', group.strip())
        if m:
            terms.append({'>>': '>', '<<': '<', '>=': '≥', '<=': '≤', '=': '='}[m[1]] + ' ' + m[2])
    return 'iOS ' + ' 且 '.join(terms) if terms else '未声明系统版本'


def cautions(p):
    notes = []
    if p['Section'] == '旧版归档':
        notes.append(WARNING)
    if p['Architecture'] == 'iphoneos-arm':
        notes.append('仅适用于有根环境，请勿在无根环境中安装。')
    return notes
