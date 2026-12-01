"""GWS - Great White Streams CRM rebrand QA.

Usage: python tests/qa_rebrand.py <output_dir> [original_index.html]
Serves the repo root over HTTP, drives Chromium at mobile + desktop sizes,
asserts branding/data/functionality and writes screenshots + results.json.
"""
import functools, http.server, json, re, subprocess, sys, threading
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
ORIGINAL = Path(sys.argv[2]) if len(sys.argv) > 2 else None
CHROME = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' if not Path('C:/Users/Couch/AppData/Local/ms-playwright/chromium-1234/chrome-win64/chrome.exe').exists() else 'C:/Users/Couch/AppData/Local/ms-playwright/chromium-1234/chrome-win64/chrome.exe'
FIXED_NOW = datetime(2026, 10, 28, 11, 15)  # same day as Rob's screenshot
CYAN = 'rgb(56, 214, 255)'

def serve(directory):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

def raw_db(html):
    return re.search(r'const RAW_DB = (\[.*?\]\]);', html, re.S).group(1)

results = {'checks': [], 'overflow': {}, 'screenshots': []}
def check(name, cond, detail=''):
    results['checks'].append({'name': name, 'pass': bool(cond), 'detail': str(detail)})
    print(('PASS ' if cond else 'FAIL ') + name + (f' — {detail}' if detail else ''))

# Data preservation: embedded client DB must be byte-identical to HEAD
head_html = subprocess.run(['git', 'show', 'HEAD:index.html'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout
new_html = (ROOT / 'index.html').read_text(encoding='utf-8')
check('RAW_DB identical to HEAD', raw_db(head_html) == raw_db(new_html))
check('storage keys preserved', all(k in new_html for k in ["getItem('forge_pro_v8')", "setItem('forge_pro_v5'", "removeItem('forge_pro_v5')"]))
for url in ['hushaxx.net:8443/lines', 'bestpanel.xyz/lines', 'https://hushvipnew.ink', 'wa.me/']:
    check(f'integration kept: {url}', url in new_html)
check('no Google Fonts / Forge fonts', 'fonts.googleapis' not in new_html and 'Syne' not in new_html)

srv = serve(ROOT)
base = f'http://127.0.0.1:{srv.server_address[1]}/index.html'

def shot(page, name):
    page.wait_for_timeout(450)  # let the 0.3s page fadeIn finish
    p = OUT / f'{name}.png'; page.screenshot(path=str(p)); results['screenshots'].append(str(p))

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, executable_path=CHROME)

    def new_page(w, h, mobile):
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2 if mobile else 1,
                                  is_mobile=mobile, has_touch=mobile)
        page = ctx.new_page()
        page.clock.set_fixed_time(FIXED_NOW)
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        page.on('console', lambda m: m.type == 'error' and errs.append(m.text))
        return page, errs

    # ---------- Mobile ----------
    page, errs = new_page(390, 844, True)
    page.goto(base, wait_until='networkidle')
    check('document title', page.title() == 'GWS - Great White Streams', page.title())
    check('header brand', page.locator('#v-title').inner_text() == 'GWS' and page.locator('.brand-sub').inner_text().lower() == 'great white streams')
    body = page.locator('body').inner_text()
    check('no visible Forge text', 'forge' not in body.lower())
    check('total clients 155', page.locator('#total-clients-val').inner_text() == '155')
    check('452 connections', page.locator('#total-conn-val').inner_text() == '452 Connections')
    due = page.locator('#urgent-val').inner_text()
    check('due (30 days) = 17 on 2026-10-28', due == '17', due)
    first = page.locator('.urgent-item').first.inner_text()
    check('first due card GeorgeRob981 1d', 'GeorgeRob981' in first and '1d' in first, first.replace('\n', ' | '))
    check('HUSH + PURE admin panel links', page.locator('a.panel-btn.hush').count() == 1 and page.locator('a.panel-btn.pure').count() == 1)
    check('nav active colour = GWS cyan', page.locator('.nav-item.on').evaluate('e => getComputedStyle(e).color') == CYAN)
    check('add button uses GWS gradient', '56, 214, 255' in page.locator('.add-btn').evaluate('e => getComputedStyle(e).backgroundImage'))
    check('hush tag cyan', page.locator('.tag-hush').first.evaluate('e => getComputedStyle(e).color') == CYAN)
    shot(page, 'mobile-390-home')
    page.evaluate('window.scrollTo(0, document.body.scrollHeight)'); shot(page, 'mobile-390-home-scrolled'); page.evaluate('window.scrollTo(0,0)')

    # Nav interactions
    for label, pid, title in [('CRM', 'crm', 'CRM'), ('Search', 'search', 'SEARCH'), ('Tools', 'tools', 'TOOLS'), ('Home', 'home', 'GWS')]:
        page.locator('.nav-item', has_text=label).click()
        ok = page.locator(f'#page-{pid}').evaluate("e => e.classList.contains('on') && getComputedStyle(e).display !== 'none'")
        check(f'nav → {label}', ok and page.locator('#v-title').inner_text() == title)
        if pid != 'home':
            if pid == 'search':
                page.fill('#search-in', 'GeorgeRob')
            shot(page, f'mobile-390-{pid}')

    # CRM filters
    page.locator('.nav-item', has_text='CRM').click()
    counts = {}
    for f in ['All', 'Hush', 'Pure Vision', 'Expired']:
        page.locator('.filter-btn', has_text=re.compile(f'^{f}$')).click()
        counts[f] = page.locator('.crm-row').count()
    check('CRM filter counts (All 155 / Hush 144 / Pure 11)', counts['All'] == 155 and counts['Hush'] == 144 and counts['Pure Vision'] == 11, counts)
    page.locator('.filter-btn', has_text=re.compile('^All$')).click()

    # Search
    page.locator('.nav-item', has_text='Search').click()
    page.fill('#search-in', 'GeorgeRob981')
    check('search finds GeorgeRob981', page.locator('.client-card').count() == 1)

    # Edit existing client modal pre-fills
    page.locator('.cc-name').first.click()
    check('edit modal pre-fills', page.input_value('#f-user') == 'GeorgeRob981' and page.input_value('#f-expiry') == '2026-10-29')
    shot(page, 'mobile-390-edit-modal')
    page.locator('#m-add .btn-plain').click()

    # Add client flow (incl. contact prompt) – local browser storage only
    page.locator('.add-btn').click()
    page.fill('#f-name', 'QA Test Client'); page.fill('#f-user', 'qa_user'); page.fill('#f-pass', 'qa_pass')
    page.locator('.quick-renew button', has_text='+1 Month').click()
    check('contact prompt shown when no phone/email', page.locator('#m-contact-prompt').evaluate("e => e.classList.contains('on')"))
    shot(page, 'mobile-390-contact-prompt')
    page.locator('#m-contact-prompt .btn-plain').click()
    check('renew applies +1 month', page.input_value('#f-expiry') == '2026-11-28', page.input_value('#f-expiry'))
    page.locator('#m-add .btn-p', has_text='Save Profile').click()
    check('new client saved → 156 total', page.locator('#total-clients-val').inner_text() == '156')
    check('new client in forge_pro_v5 storage (legacy behaviour)', 'QA Test Client' in (page.evaluate("localStorage.getItem('forge_pro_v5')") or ''))

    # CSV export filename
    page.locator('.nav-item', has_text='Tools').click()
    with page.expect_download() as dl:
        page.locator('button', has_text='Download CSV Backup').click()
    check('CSV export filename', dl.value.suggested_filename == 'gws_iptv_backup.csv', dl.value.suggested_filename)

    # Overflow sweep
    page.locator('.nav-item', has_text='Home').click()
    for w in [320, 360, 390, 768, 1024, 1440]:
        page.set_viewport_size({'width': w, 'height': 900})
        ov = {}
        for label in ['Home', 'CRM', 'Search', 'Tools']:
            page.locator('.nav-item', has_text=label).click()
            ov[label] = page.evaluate('document.documentElement.scrollWidth > innerWidth')
        results['overflow'][w] = ov
        check(f'no horizontal overflow @ {w}px', not any(ov.values()), ov)
    page.set_viewport_size({'width': 320, 'height': 700}); page.locator('.nav-item', has_text='Home').click()
    shot(page, 'mobile-320-home')
    check('no JS errors (mobile)', not errs, errs)

    # ---------- Desktop ----------
    page, errs = new_page(1440, 960, False)
    page.goto(base, wait_until='networkidle')
    shot(page, 'desktop-1440-home')
    page.locator('.nav-item', has_text='CRM').click(); shot(page, 'desktop-1440-crm')
    page.locator('.nav-item', has_text='Search').click(); page.fill('#search-in', 'Hines'); shot(page, 'desktop-1440-search')
    page.locator('.add-btn').click(); shot(page, 'desktop-1440-add-modal')
    nav_box = page.locator('#nav').bounding_box()
    check('desktop nav docked & centred', abs((nav_box['x'] + nav_box['width'] / 2) - 720) < 2 and nav_box['width'] <= 560, nav_box)
    check('no JS errors (desktop)', not errs, errs)

    # ---------- Before (original HEAD) for comparison ----------
    if ORIGINAL and ORIGINAL.exists():
        osrv = serve(ORIGINAL.parent)
        page, _ = new_page(390, 844, True)
        page.goto(f'http://127.0.0.1:{osrv.server_address[1]}/{ORIGINAL.name}', wait_until='networkidle')
        shot(page, 'before-mobile-390-home')
        osrv.shutdown()

    browser.close()
srv.shutdown()

results['passed'] = sum(c['pass'] for c in results['checks'])
results['failed'] = sum(not c['pass'] for c in results['checks'])
(OUT / 'results.json').write_text(json.dumps(results, indent=2))
print(f"\n{results['passed']} passed, {results['failed']} failed")
sys.exit(1 if results['failed'] else 0)
