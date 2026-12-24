"""Offline publication checks. No extraction or execution of package contents."""
from pathlib import Path, PurePosixPath
from datetime import date
from hashlib import sha256, sha1, md5
import bz2
import io
import json
import lzma
import re
import subprocess
import tarfile
import sys
from build import PACKAGES, ROOT, SOURCE, SCREENSHOTS, VERSIONS, metadata
from publication import ARCHES, WARNING, addresses, read, update_events


def require(condition, name):
    if not condition:
        raise ValueError(name)


def local(path):
    require(not PurePosixPath(path).is_absolute() and '..' not in PurePosixPath(path).parts,
            f'Invalid path: {path}')
    value = ROOT / path
    require(value.is_file() and value.resolve().is_relative_to(ROOT), f'Missing asset: {path}')
    return value


def image(name):
    path = local(name)
    with path.open('rb') as f:
        head = f.read(12)
    require(head.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) or
            (head[:4] == b'RIFF' and head[8:] == b'WEBP'), name)


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def read_control(data):
    require(data.startswith(b'!<arch>\n'), 'Invalid .deb header')
    offset = 8
    while offset + 60 <= len(data):
        name = data[offset:offset+16].strip().rstrip(b'/')
        size = int(data[offset+48:offset+58])
        require(0 <= size <= len(data) - offset - 60, 'Invalid member size')
        offset += 60
        if name.startswith(b'control.tar'):
            payload = data[offset:offset+size]
            if name.endswith(b'.zst') and sys.version_info < (3, 14):
                payload = subprocess.check_output(['zstd', '-dc'], input=payload)
            with tarfile.open(fileobj=io.BytesIO(payload), mode='r:*') as archive:
                item = next(e for e in archive if e.isfile() and e.name in ('./control', 'control'))
                text = archive.extractfile(item).read().decode('utf-8', 'replace')
            return {k.lower(): v.strip() for k, v in re.findall(r'^([\w-]+): *(.*)$', text, re.M)}
        offset += size + size % 2
    raise ValueError('Missing control archive')


def check_downloads():
    # History is for direct downloads only. Never register extra APT candidates.
    archives = set()
    for slug, files in VERSIONS.items():
        p = PACKAGES[slug]
        require(len(files) > 1 and 'overview' not in metadata(slug), slug)
        newest = files[0]
        for key in ('Version', 'Filename', 'Size', 'SHA256'):
            require(str(newest[key.lower()]) == p[key], f'Current download: {slug} {key}')
        versions = [file['version'] for file in files]
        require(len(set(versions)) == len(versions), f'Duplicate version: {slug}')
        days = [date.fromisoformat(file['published']) for file in files]
        require(days == sorted(days, reverse=True), f'Unexpected release order: {slug}')
        html = local(p['Depiction'].removeprefix(SOURCE)).read_text('utf8')
        links = re.findall(r'href="\.\./([^"]+)" download\s+data-version="([^"]+)"', html)
        require(links == [(r['filename'], r['version']) for r in files], f'Download links: {slug}')
        native = json.loads(local(p['SileoDepiction'].removeprefix(SOURCE)).read_text('utf8'))
        require(any(v.get('action') == p['Depiction'] + '#versions'
                    for v in native['tabs'][0]['views']), f'Sileo download link: {slug}')
        for file in files[1:]:
            path = file['filename']
            require(PurePosixPath(path).parent == PurePosixPath('archives', slug)
                    and path.endswith('.deb') and path not in archives, path)
            archives.add(path)
            data = local(path).read_bytes()
            require(len(data) == file['size'] and sha256(data).hexdigest() == file['sha256'], path)
            control = read_control(data)
            require(control['version'] == file['version'] and control['package'] == slug
                    and control['architecture'] == p['Architecture'], path)
    tracked = set(git('ls-files', '--', 'archives').decode().splitlines())
    require(archives == tracked, f'Archive mismatch: {archives ^ tracked}')
    print(f'OK: {len(archives)} historical downloads')


def check():
    plain = local('Packages').read_bytes()
    require(bz2.decompress(local('Packages.bz2').read_bytes()) == plain, 'Stale Packages.bz2')
    require(lzma.decompress(local('Packages.xz').read_bytes()) == plain, 'Stale Packages.xz')
    release = local('Release').read_text('utf8').split('SHA256:\n', 1)[1]
    sums = re.findall(r'^ ([0-9a-f]{64}) (\d+) (\S+)$', release, re.M)
    require(sorted(n for _, _, n in sums) == ['Packages', 'Packages.bz2', 'Packages.xz'], 'Release fields')
    for digest, size, name in sums:
        data = local(name).read_bytes()
        require(len(data) == int(size) and sha256(data).hexdigest() == digest, 'Release: ' + name)
    for suffix in ('', '@2x', '@3x'):
        image('CydiaIcon' + suffix + '.png')
    events = read('updates.json')
    require(update_events(PACKAGES, events) == events, 'Stale package dates')
    media = read('media.json')
    listed = {}
    for row in git('ls-files', '-s', '-z', '--', 'debs').split(b'\0'):
        if row:
            info, name = row.decode().split('\t', 1)
            if name.endswith('.deb'):
                listed[name] = info.split()[1]
    names = {p['Filename'] for p in PACKAGES.values()}
    require(len(names) == len(PACKAGES) and names == listed.keys(),
            f'Unlisted or missing debs: {names.symmetric_difference(listed)}')
    require(len({name.casefold() for name in names}) == len(names), 'Debian filename case collision')
    seen, hashes, galleries = set(), set(), 0
    for slug, p in PACKAGES.items():
        item = metadata(slug)
        key = (re.sub(r'[\W_]+', '', item['title'].casefold()), p['Architecture'])
        require(key not in seen and p['Architecture'] in ARCHES, f'Duplicate or invalid architecture: {slug}')
        seen.add(key)
        rel = p['Filename']
        # Sparse checkouts may omit debs. Use the exact tracked blob in that case.
        data = local(rel).read_bytes() if (ROOT / rel).is_file() else git('cat-file', 'blob', listed[rel])
        require(len(data) == int(p['Size']) and p['SHA256'] not in hashes, rel)
        hashes.add(p['SHA256'])
        for name, func in [('SHA256', sha256), ('SHA1', sha1), ('MD5sum', md5)]:
            if name in p:
                require(func(data).hexdigest() == p[name], f'{name}: {rel}')
        control = read_control(data)
        for field in ('Package', 'Architecture', 'Version'):
            require(p[field] == control[field.lower()], f'{field}: {rel}')
        for field, value in addresses(slug, item).items():
            require(p.get(field) == value, f'{field}: {slug}')
            local(value.removeprefix(SOURCE))
        image(p['Icon'].removeprefix(SOURCE))
        html = local(p['Depiction'].removeprefix(SOURCE)).read_text('utf8')
        native = json.loads(local(p['SileoDepiction'].removeprefix(SOURCE)).read_text('utf8'))
        require(native['class'] == 'DepictionTabView', slug)
        tab = native['tabs'][0]
        require(tab['class'] == 'DepictionStackView' and tab['tabname'] == '详情', slug)
        if p['Section'] == '旧版归档':
            require(WARNING in html and WARNING in json.dumps(native, ensure_ascii=False), slug)
        files = SCREENSHOTS.get(slug, item).get('images', [])
        views = [v for v in tab['views'] if v['class'] == 'DepictionScreenshotsView']
        require(len(views) == int(bool(files)), f'Gallery: {slug}')
        if not files:
            continue
        galleries += 1
        view = views[0]
        require(len(view['screenshots']) == len(files) and re.fullmatch(r'\{\d+, \d+\}', view['itemSize'])
                and isinstance(view['itemCornerRadius'], (int, float)), slug)
        for f, shot in zip(files, view['screenshots']):
            meta = media[f]
            require(sha256(local('depictions/img/' + f).read_bytes()).hexdigest() == meta['sourceHash'], f)
            for key in ('native', 'preview', 'web'):
                image(meta[key])
            require(shot.get('accessibilityText') and shot['url'] == SOURCE + meta['preview']
                    and shot['fullSizeURL'] == SOURCE + meta['native'], f)
            require('href="img/' + f + '"' in html and meta['web'].removeprefix('depictions/') in html, f)
    check_downloads()
    for page in ('index.html', 'catalog.html'):
        ids = re.findall('data-id="([^"]+)"', local(page).read_text('utf8'))
        require(sorted(ids) == sorted(PACKAGES), page)
    print(f'OK: {len(seen)} packages, {galleries} galleries, {len(media)} screenshots, 3 APT indices')


if __name__ == '__main__':
    check()
