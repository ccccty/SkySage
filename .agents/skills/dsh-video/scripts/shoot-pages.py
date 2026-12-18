# shoot-pages.py - capture platform pages as video assets
# usage: python shoot-pages.py --base http://127.0.0.1:8600 --out assets/shots
import argparse, os, sys
from playwright.sync_api import sync_playwright

PAGES = [
    ('portal_full',  '#portal',            True),   # full page long strip
    ('overview_view','#overview',          False),
    ('proposal_view','#proposal',          False),
    ('intel_feed_view','#intel-feed',      False),
    ('runs_view',    '#runs',              False),
    ('08_sources',   '#sources',           False),
    ('12_simulation','#simulation',        False),
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://127.0.0.1:8600')
    ap.add_argument('--out', default='assets/shots')
    ap.add_argument('--width', type=int, default=1920)
    ap.add_argument('--height', type=int, default=1080)
    ap.add_argument('--wait', type=int, default=3000)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome', headless=True)
        ctx = b.new_context(viewport={'width': a.width, 'height': a.height}, device_scale_factor=1, locale='zh-CN')
        pg = ctx.new_page()
        for name, route, full in PAGES:
            url = a.base.rstrip('/') + '/' + route
            try:
                pg.goto(url, wait_until='domcontentloaded', timeout=30000)
                pg.wait_for_timeout(a.wait)
                path = os.path.join(a.out, name + '.png')
                pg.screenshot(path=path, full_page=full)
                print('OK', name, os.path.getsize(path))
            except Exception as e:
                print('FAIL', name, type(e).__name__, str(e)[:120])
        b.close()

if __name__ == '__main__':
    main()
