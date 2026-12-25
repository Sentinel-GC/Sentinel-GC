#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --out env: -"""







import json
import os
import re
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
PICS = os.path.join(TOOLS, 'manual', 'pics')
SHOTS = ('library', 'gamepanel', 'saves')


TIDY = [('A made-up game for the showcase test. ', ''), ('A made-up game for the showcase test', 'An invented game, here only to show the layout'),
        ('development tree', ''),
        ('For the developer', 'For the developer'), ('Send to the developer', 'Send to the developer'), ('the developer', 'the developer')]
TEST_WORDS = ('showcase test', 'development tree', 'made-up game', 'clau' + 'de')
W, H = 1440, 860


def take(out=PICS, log=print):
    sys.path.insert(0, os.path.join(TOOLS, 'audit'))
    import showcasetest
    import pagedtest as P
    from PIL import Image
    from playwright.sync_api import sync_playwright
    d = tempfile.mkdtemp(prefix='manualshots_')
    prog, games = showcasetest.fixture(d, n_games=12, shots_per=2, bad=False)
    lib = P.library(games)
    app = subprocess.Popen([sys.executable, os.path.join(TOOLS, 'sentinel_app.py'), '--program', prog, '--no-window'],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, 'SENTINEL_PROGRAM': prog})
    os.makedirs(out, exist_ok=True)
    made = []
    try:
        url = tok = None
        for _ in range(60):
            m = re.search(r'(http://127\.0\.0\.1:\d+)/#(\S+)', app.stdout.readline())
            if m:
                url, tok = m.group(1), m.group(2); break
        if not url:
            raise RuntimeError('the app did not start')
        with sync_playwright() as pw:
            br = pw.chromium.launch()
            pg = br.new_context(viewport={'width': W, 'height': H}, device_scale_factor=1).new_page()

            def art(route, req):
                a = req.url.split('/art/')[1].split('?')[0].split('/'); p = os.path.join(d, 'art', f'{a[0]}_{a[1]}.png')
                route.fulfill(status=200, content_type='image/png', body=open(p, 'rb').read()) if os.path.exists(p) else route.fulfill(status=404, body='')
            pg.route('**/art/**', art)

            def state(route):
                r = route.fetch(); j = r.json(); j['library'] = lib
                route.fulfill(status=200, content_type='application/json', body=json.dumps(j))
            pg.route('**/api/state', state)
            pg.goto(f'{url}/#{tok}')
            pg.wait_for_function('typeof render === "function" && S && S.library && S.library.length')
            pg.wait_for_timeout(1500)
            steps = {
                'library': "() => { go('library'); }",
                'gamepanel': "() => { go('library'); const p = document.querySelector('.poster'); if (p) p.click(); }",
                'saves': "() => { go('saves'); }",
                'theatre': "() => { const b = document.querySelector('.navth'); if (b) b.click(); }",
            }
            for name in SHOTS:
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
                pg.mouse.move(700, 4); pg.wait_for_timeout(200)
                pg.evaluate(steps[name]); pg.wait_for_timeout(1500)
                if name != 'gamepanel':
                    pg.mouse.move(700, 4); pg.wait_for_timeout(600)
                pg.evaluate('''T => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
                  while ((n = w.nextNode())) for (const [a, b] of T) if (n.nodeValue.includes(a)) n.nodeValue = n.nodeValue.split(a).join(b);
                  for (const e of document.querySelectorAll('[title]')) for (const [a, b] of T) e.title = e.title.split(a).join(b);
                  const c = document.getElementById('clock'); if (c) c.style.visibility = 'hidden'; }''', TIDY)
                seen = [w for w in TEST_WORDS if w in pg.evaluate('() => document.body.innerText').lower()]
                if seen:
                    raise RuntimeError(f'manualshots: the {name} picture would show test words: {seen}')
                png = os.path.join(d, name + '.png'); pg.screenshot(path=png)
                jpg = os.path.join(out, name + '.jpg')
                Image.open(png).convert('RGB').save(jpg, 'JPEG', quality=80, optimize=True, progressive=True)
                made.append(jpg); log(f'manualshots: {name}.jpg ({os.path.getsize(jpg) // 1024} KB)')
            br.close()
    finally:
        app.kill()
    return made


def main():
    a = sys.argv[1:]
    if a[:1] != ['run']:
        print(__doc__); return 0 if not a or a[0] in ('-h', '--help') else 2
    out = a[a.index('--out') + 1] if '--out' in a else PICS
    take(out)
    return 0


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
