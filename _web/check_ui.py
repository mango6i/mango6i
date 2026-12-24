"""Offline UI regression: run from repository root after python _web/build.py.
Requires Playwright and Chromium; no production network or package installation.
"""
from pathlib import Path
from urllib.parse import urlsplit, unquote
import mimetypes
import json
import os
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://fruit.invalid'
HOME = ORIGIN + '/mango6i/'
ROWS = [dict(line.split(': ', 1) for line in row.splitlines() if ': ' in line and not line.startswith(' '))
        for row in (ROOT / 'Packages').read_text().strip().split('\n\n')]
PICKS = [key for key in json.loads((ROOT / '_web/details.json').read_text())
         if key in {row['Package'] for row in ROWS if row['Section'] != '旧版归档'}]
EXPECTED = {
    'all': 78, 'display': 15, 'control': 12, 'clean': 3, 'apps': 19,
    'network': 3, 'backup': 1, 'tools': 11, 'archive': 14,
}
SITE = {'index.html', 'catalog.html'}
for folder in ('assets', 'depictions'):
    SITE.update(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).rglob('*')
                if p.suffix in {'.css', '.html', '.js', '.webp', '.jpg', '.svg', '.png'})


def serve(route):
    url = urlsplit(route.request.url)
    path = unquote(url.path).removeprefix('/mango6i/') or 'index.html'
    if url.scheme != 'https' or url.netloc != 'fruit.invalid' or path not in SITE:
        return route.abort()
    route.fulfill(status=200, path=str(ROOT / path), content_type=mimetypes.guess_type(path)[0])


def check_overviews(page):
    # Check both public entry points, not just the generated detail HTML.
    profiles = {'byg.iosios.net.icleanerpro': ('第三方修改版', '备份')}
    for source in ('', 'catalog.html'):
        page.goto(HOME + source)
        for slug, warnings in profiles.items():
            listing = page.locator(f'a[data-item][href="./depictions/{slug}.html"]')
            expect(listing).to_have_count(1)
            listing.click()
            main = page.locator('main')
            expect(main.locator('h1')).to_be_visible()
            for warning in warnings:
                expect(main).to_contain_text(warning)
            expect(main.locator('.strip img')).to_have_count(4)
            expect(main.locator('a:not(.strip a), button:not(dialog button):not([data-save])')).to_have_count(0)
            page.locator('#back').click()
            expect(listing).to_be_visible()
        linked = page.locator('a[data-item]:not([data-cat=archive])')
        assert linked.count() > 0
        assert not page.locator('article[data-item]:not([data-cat=archive])').count()
        expect(linked.first).to_have_attribute('href', __import__('re').compile(r'\.\/depictions/'))


def check_downloads(page):
    for slug, files in json.loads((ROOT / '_web/versions.json').read_text('utf8')).items():
        page.goto(HOME)
        previous = files[1]['version']
        page.locator('#q').fill(previous)
        result = page.locator(f'a[data-id="{slug}"]:visible')
        result.click()
        picker = page.locator('#versions select')
        link = page.locator('#versions a[download]:visible')
        expect(picker).to_have_value(previous)
        page.locator('.checksum summary').click()
        for file in files:
            picker.select_option(file['version'])
            expect(link).to_have_attribute('href', '../' + file['filename'])
            expect(page.locator('.copy-url')).to_have_attribute('data-copy', HOME + file['filename'])
            expect(page.locator('.checksum code')).to_have_text(file['sha256'])
            expect(page.locator('[data-file-version]')).to_have_text(file['version'])
            expect(page.locator('.release-date time')).to_have_text(file['published'])
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.reload()
        expect(picker).to_have_value(files[-1]['version'])
        page.locator('#back').click()
        expect(page.locator('#q')).to_have_value(previous)
        expect(result).to_be_visible()
        page.goto(HOME + f'depictions/{slug}.html?version=unknown')
        expect(picker).to_have_value(files[0]['version'])
        expect(link).to_have_attribute('href', '../' + files[0]['filename'])


def audit(browser, width, height):
    ctx = browser.new_context(viewport={'width': width, 'height': height},
                              reduced_motion='reduce', service_workers='block')
    ctx.route('**/*', serve)
    page = ctx.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(HOME)
    cards = page.locator('.card[data-item]')
    shown = page.locator('.card[data-item]:visible')
    buttons = page.locator('[data-category]')
    query = page.locator('#q')
    assert not page.locator('#all-link').count()
    assert len(ROWS) == len({row['Package'] for row in ROWS}) == cards.count() == EXPECTED['all']
    ids = cards.evaluate_all("items => items.map(el => el.dataset.search.split(' ').pop())")
    assert ids[:len(PICKS)] == PICKS
    assert sorted(ids) == sorted(row['Package'] for row in ROWS)
    for title in ('CCPower', 'BatteryPercentX'):
        variants = cards.filter(has=page.get_by_role('heading', name=title, exact=True))
        expect(variants).to_have_count(2)
        for label in ('无根版', '有根版'):
            expect(variants.filter(has_text=label)).to_have_count(1)
    archives = [row['Package'] for row in ROWS if row['Section'] == '旧版归档']
    assert set(ids[-len(archives):]) == set(archives)
    assert buttons.evaluate_all("items => items.map(el => el.dataset.category)") == list(EXPECTED)
    assert not page.locator('.reference a, a.reference').count()
    assert float(page.locator('footer p').evaluate("p=>parseFloat(getComputedStyle(p).fontSize)")) >= 16
    for category, expected in EXPECTED.items():
        query.fill('unlikely-no-results-9999')
        expect(shown).to_have_count(0)
        b = page.locator(f'[data-category="{category}"]')
        b.click()
        expect(query).to_have_value('')
        expect(shown).to_have_count(expected)
        expect(page.locator('#count')).to_have_text(str(expected))
        expect(b).to_have_attribute('aria-pressed', 'true')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert shown.first.bounding_box()['y'] < height
        b.click()
        expect(shown).to_have_count(len(ROWS))
    page.locator('[data-category="apps"]').click()
    page.locator('[data-view="list"]').click()
    link = page.locator('a.card:visible').last
    link.scroll_into_view_if_needed()
    page.wait_for_timeout(60)
    saved_y = page.evaluate('scrollY')
    assert saved_y > 0
    link.click()
    expect(page.locator('article.product h1')).to_be_visible()
    assert not page.locator('.upstream').count()
    urls = page.locator('a[href^="http"]').evaluate_all('items => items.map(a => a.getAttribute("href"))')
    assert {url for url in urls if not url.startswith(HOME)} == {'https://github.com/mango6i/mango6i', 'https://mango6i.github.io/mango6i/'}, urls
    page.locator('#back').click()
    expect(shown).to_have_count(EXPECTED['apps'])
    expect(page.locator('[data-view="list"]')).to_have_attribute('aria-pressed','true')
    page.wait_for_function('y => Math.abs(y - scrollY) <= 2', arg=saved_y)
    assert page.evaluate('document.activeElement.matches("a.card")')
    query.fill('AppData')
    expect(shown).to_have_count(1)
    expect(shown).to_contain_text('1.4.7')
    page.locator('a.card:visible').first.click()
    expect(page.locator('article.product h1')).to_be_visible()
    page.go_back()
    expect(shown).to_have_count(1)
    expect(query).to_have_value('AppData')
    expect(page.locator('[data-category="apps"]')).to_have_attribute('aria-pressed','true')
    page.locator('[data-category="tools"]').click()
    expect(query).to_have_value('')
    expect(shown).to_have_count(EXPECTED['tools'])
    page.locator('a.card[href$="com.opa334.altlist.html"]').click()
    expect(page.locator('.strip img')).to_have_count(5)
    page.locator('.strip a').first.click()
    page.wait_for_function("document.querySelector('#viewer img').naturalWidth > 0")
    expect(page.locator('#viewer')).to_be_visible()
    page.locator('#viewer .next').click()
    expect(page.locator('.position')).to_have_text('2 / 5')
    page.go_back()
    expect(page.locator('#viewer')).not_to_be_visible()
    page.locator('#back').click()
    expect(shown).to_have_count(EXPECTED['tools'])
    page.goto(HOME + 'catalog.html?q=NoRedirect')
    expect(page.locator('.record:visible')).to_have_count(1)
    page.locator('[data-category="common"]').click()
    expect(page.locator('.record:visible')).to_have_count(21)
    page.locator('a.record:visible').first.click()
    expect(page.locator('article.product h1')).to_be_visible()
    page.locator('#back').click()
    expect(page.locator('.record:visible')).to_have_count(21)
    page.locator('[data-category="common"]').click()
    expect(page.locator('.record:visible')).to_have_count(len(ROWS))
    page.locator('[data-category="archive"]').click()
    expect(page.locator('.record:visible')).to_have_count(len(archives))
    check_overviews(page)
    check_downloads(page)
    for source in ('', 'catalog.html'):
        page.goto(HOME + source)
        query.fill('双卡')
        visible = page.locator('a[data-item]:visible')
        expect(visible).to_have_count(2)
        query.fill('电池')
        expect(visible).to_have_count(3)
        page.locator('#arch').select_option('iphoneos-arm64')
        expect(visible).to_have_count(1)
        page.locator('.entry:visible [data-save]').click()
        page.locator('#saved').click()
        query.fill('')
        expect(visible).to_have_count(1)
        page.reload()
        expect(visible).to_have_count(1)
        visible.click()
        expect(page.locator('[data-save]')).to_have_attribute('aria-pressed', 'true')
        page.locator('[data-save]').click()
        page.locator('#back').click()
        expect(visible).to_have_count(0)
        page.locator('#reset').click()
        expect(visible).to_have_count(len(ROWS))
        page.locator('#recent').click()
        times = page.locator('.entry .when:visible').evaluate_all('nodes=>nodes.map(n=>n.dateTime)')
        assert len(times) == len(ROWS)
        if not source:
            assert times == sorted(times, reverse=True)
        page.locator('#recent').click()
        expect(page.locator('.entry .when:visible')).to_have_count(0)
    if width == 390:
        page.goto(HOME)
        targets = page.locator('a.card').evaluate_all("links => links.map(a => a.href)")
        assert len(set(targets)) == len(targets)
        for target in targets:
            page.goto(target)
            expect(page.locator('article.product h1')).to_be_visible()
            assert not page.locator('.upstream').count()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), target
        print(f'PASS {len(targets)} detail targets')
    assert not errors, errors
    print(f'PASS {width}x{height}: {len(ids)} records, {len(EXPECTED)} filters, search, toggle, scroll/back, gallery, catalog',flush=True)
    ctx.close()


with sync_playwright() as driver:
    browser = driver.chromium.launch(executable_path=os.getenv('CHROMIUM_BIN') or None)
    try:
        for width, height in ((390, 844), (1366, 768), (320, 640)):
            audit(browser, width, height)
    finally:
        browser.close()
