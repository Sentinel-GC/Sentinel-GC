#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --games --hours --ids --no-window --out --per --program --real-hd --workers env: -"""


































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, json, os, re, subprocess, sys, tempfile, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIDES = [('front', 0.0, 0.15), ('back', 3.14159, 0.15), ('left', 1.5708, 0.15), ('right', -1.5708, 0.15), ('above', 0.5, 1.2),
         ('three-quarter', 0.7, 0.35)]


def start_app():
    app = subprocess.Popen([sys.executable, os.path.join(ROOT, 'tools', 'sentinel_app.py'), '--program', ROOT, '--no-window'],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
    for _ in range(120):
        m = re.search(r'(http://127\.0\.0\.1:\d+)/#(\S+)', app.stdout.readline())
        if m:
            return app, m.group(1), m.group(2)
    app.kill()
    raise RuntimeError('the app did not start')


def games_with_models(url, tok):
    out = []
    gd = os.path.join(ROOT, 'games')
    for g in sorted(os.listdir(gd)):
        if not os.path.isfile(os.path.join(gd, g, 'launch.json')):
            continue
        try:
            L = json.loads(urllib.request.urlopen(f'{url}/dmodel/{g}/list?t={tok}', timeout=600).read())
        except Exception:
            continue
        if isinstance(L, list) and L:
            out.append((g, L))
    return out


def pick(L, per):
    ""
    groups = {}
    for m in L:
        if m.get('kind') == 'frame' or (m.get('base') and m['base'] != m['name']):
            continue
        groups.setdefault(m.get('group') or '', []).append(m)
    out, k = [], 0
    while len(out) < per and any(k < len(v) for v in groups.values()):
        for v in groups.values():
            if k < len(v) and len(out) < per:
                out.append(v[k])
        k += 1
    return out


JS = r"""const {chromium} = require('playwright');
(async () => { const [url, tok, jobf, outd] = process.argv.slice(2); const job = JSON.parse(require('fs').readFileSync(jobf, 'utf8'));
  const b = await chromium.launch({args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
  const p = await b.newPage({viewport: {width: 1500, height: 1000}}); const res = [];
  await p.goto(url + '/#' + tok); await p.waitForTimeout(2500);
  if (process.env.LOOKCHECK_STANDIN) await p.evaluate(() => {   /* STAND-IN HD (v2.01y): every
     picture's HD version = the original enlarged (x3, x1.5 when big: sizes that are not powers of two, like the AI's) as plain
     RGBA (codec 0) - it must draw the SAME as the original; a difference is the HD drawing path itself (02 #654 Luigi's face) */
    window.__lkStandin = true; const of = window.fetch.bind(window);
    window.fetch = async (u, o) => { const s = String(u); const m = s.match(/\/hd_([0-9a-f]{4,8})\.bin/);
      if (m) { const img = new Image(); img.src = s.replace(/hd_([0-9a-f]{4,8})\.bin/, 'tex_$1.png'); try { await img.decode(); } catch (e) { return new Response('', {status: 404}); }
        const k = Math.max(img.width, img.height) <= 341 ? 3 : 1.5, W = Math.round(img.width * k), H = Math.round(img.height * k);
        const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d'); x.imageSmoothingEnabled = true; x.drawImage(img, 0, 0, W, H);
        const d = x.getImageData(0, 0, W, H).data, buf = new ArrayBuffer(16 + d.length), dv = new DataView(buf);
        [83, 68, 72, 68].forEach((ch, i) => dv.setUint8(i, ch)); dv.setUint32(4, 0, true); dv.setUint32(8, W, true); dv.setUint32(12, H, true);
        new Uint8Array(buf, 16).set(d); return new Response(buf); }
      const r = await of(u, o);
      if (/\/model\.json/.test(s)) { const t = await r.text(); try { const mj = JSON.parse(t); if (!mj.error) mj.hd = Object.keys(mj.tex_keys || {}).filter(k => (mj.tex_keys || {})[k]); return new Response(JSON.stringify(mj)); } catch (e) { return new Response(t); } }
      return r; }; });
  await p.evaluate(() => { document.body.insertAdjacentHTML('beforeend', '<div id="lk" style="position:fixed;inset:0;z-index:6000;background:#14161c"><canvas id="lc" style="width:320px;height:320px;display:block"></canvas></div>'); });
  for (const it of job) {
    const hasHd = await p.evaluate(([g, id, tok]) => fetch(`/dmodel/${encodeURIComponent(g)}/${encodeURIComponent(id)}/model.json?t=${tok}`).then(r => r.json()).then(m => !!(m.hd && m.hd.length)).catch(() => false), [it.game, it.id, tok]);
    for (const hd of hasHd ? [false, true] : [false]) for (const [side, yaw, tilt] of it.sides) {
      const r = await p.evaluate(([g, id, hd, yaw, tilt, tok]) => new Promise(res => { const old = document.getElementById('lc'); const cv = old.cloneNode(); old.replaceWith(cv);
        let done = false; const t = setTimeout(() => { if (!done) { done = true; res({err: 'timeout'}); } }, 240000);
        dmLoadJs().then(() => { cv._dm = dmView(cv, `/dmodel/${encodeURIComponent(g)}/${encodeURIComponent(id)}`, {token: `?t=${tok}`, still: true, plain: true, yaw, tilt,
          hd, onReady: v => { if (done) return; done = true; clearTimeout(t); res(v ? {png: v.snap()} : {err: 'not drawn'}); }}); }); }), [it.game, it.id, hd, yaw, tilt, tok]);
      if (r.err) r.err = await p.evaluate(([g, id, tok, e]) => fetch(`/dmodel/${encodeURIComponent(g)}/${encodeURIComponent(id)}/model.json?t=${tok}`).then(x => x.json()).then(m => m.error ? 'the reader: ' + m.error : e).catch(() => e), [it.game, it.id, tok, r.err]);
      const f = `${outd}/${it.game}__${it.id}__${hd ? 'hd' : 'orig'}__${side}.png`;
      if (r.png) require('fs').writeFileSync(f, Buffer.from(r.png.split(',')[1], 'base64'));
      res.push({game: it.game, id: it.id, hd, side, file: r.png ? f : null, err: r.err || null}); }
  }
  for (const g of [...new Set(job.map(x => x.game))]) {   /* the game's card as the page shows it */
    await p.evaluate(g => { document.getElementById('lk').innerHTML = `<div class="heromore" style="padding:16px;overflow:auto;height:100%"><div class="dmcard" data-dmgame="${g}"></div></div>`; dmDraw(g); }, g);
    try { await p.waitForFunction(g => DM[g] && DM[g].list && document.querySelector('#lk .dmcv') && document.querySelector('#lk .dmcv')._dm && typeof document.querySelector('#lk .dmcv')._dm === 'object' && !document.querySelector('#lk .dmload'), g, {timeout: 240000}); } catch (e) {}
    await p.waitForTimeout(1200); await p.screenshot({path: `${outd}/${g}__card.png`}); res.push({game: g, card: `${outd}/${g}__card.png`});
  }
  console.log(JSON.stringify(res)); await b.close(); })();
"""


def measure(f):
    from PIL import Image
    src = Image.open(f)
    flat = lambda x: list(x.get_flattened_data() if hasattr(x, 'get_flattened_data') else x.getdata())
    if src.mode == 'RGBA' and src.getextrema()[3][0] < 255:


        sm = src.resize((160, 160)); al = [c[3] for c in flat(sm)]
        bgim = Image.new('RGBA', sm.size, (110, 110, 110, 255)); bgim.alpha_composite(sm); px = flat(bgim.convert('RGB')); n = len(px)
        drawn = [i for i, a in enumerate(al) if a > 12]
    else:
        im = src.convert('RGB').resize((160, 160))
        px = flat(im); n = len(px)
        bg = px[0]
        drawn = [i for i, c in enumerate(px) if max(abs(c[k] - bg[k]) for k in range(3)) > 12]
    dset = set(drawn)
    pairs = big = 0
    for i in drawn:
        if (i + 1) % 160 and (i + 1) in dset:
            pairs += 1; a, b = px[i], px[i + 1]
            big += max(abs(a[k] - b[k]) for k in range(3)) > 60
    return {'drawn': len(drawn) / n, 'sparkle': big / pairs if pairs else 0.0, 'mask': dset, 'file': f}


def run(games=None, per=6, out=None, log=print, ids=None):
    out = out or os.path.join(ROOT, 'lookcheck'); os.makedirs(out, exist_ok=True)
    app, url, tok = start_app()
    try:
        G = games_with_models(url, tok)
        if games:
            G = [(g, L) for g, L in G if g in games]
        job = []
        for g, L in G:
            for m in ([x for x in L if x['name'] in ids] if ids else pick(L, per)):
                job.append({'game': g, 'id': m['name'], 'title': m.get('title') or m['name'], 'group': m.get('group', ''),
                            'hd': True, 'sides': SIDES})
        jf = os.path.join(out, 'job.json'); json.dump(job, open(jf, 'w'))
        js = os.path.join(tempfile.mkdtemp(prefix='lookcheck_'), 'r.js'); open(js, 'w').write(JS)
        log(f'lookcheck: {len(G)} game(s), {len(job)} model(s), {len(SIDES)} sides each, Original + HD')
        r = subprocess.run(['node', js, url, tok, jf, out], capture_output=True, text=True, timeout=6 * 3600, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, NODE_PATH=os.environ.get('NODE_PATH', '')))
        line = (r.stdout.strip().splitlines() or [''])[-1]
        if not line.startswith('['):
            raise RuntimeError('the drawing run failed: ' + (r.stderr or r.stdout)[-400:])
        shots = json.loads(line)
    finally:
        app.kill()
    return report(job, shots, out, log)


def report(job, shots, out, log=print):
    from PIL import Image, ImageDraw
    flags, by = [], {}
    for s in shots:
        if s.get('card'):
            continue
        by.setdefault((s['game'], s['id']), {})[(s['hd'], s['side'])] = s
    M = {}
    for (g, mid), S in by.items():
        errs, Mm = [], {}
        for (hd, side), s in S.items():
            if not s['file']:
                errs.append((hd, s.get('err'), side)); continue
            Mm[(hd, side)] = M[(g, mid, hd, side)] = measure(s['file'])
        flags += [{'game': g, 'id': mid, 'hd': hd, 'side': side, 'flag': 'not drawn', 'why': why} for hd, why, side in errs]
        flags += model_flags(g, mid, Mm)
    titles = {(j['game'], j['id']): j['title'] for j in job}
    sheets = []
    for g in sorted({k[0] for k in by}):
        ids = [k[1] for k in by if k[0] == g]
        rows = [(mid, hd) for mid in ids for hd in (False, True) if any(by[(g, mid)].get((hd, sd)) for sd, *_ in SIDES)]
        W, H = 200, 200
        sheet = Image.new('RGB', (260 + W * len(SIDES), H * len(rows) + 30), (14, 15, 19)); dr = ImageDraw.Draw(sheet)
        for k, (sd, *_r) in enumerate(SIDES):
            dr.text((260 + k * W + 6, 8), sd, fill=(200, 200, 210))
        for r_, (mid, hd) in enumerate(rows):
            y = 30 + r_ * H
            dr.text((8, y + 8), (titles.get((g, mid), mid))[:34], fill=(235, 235, 240)); dr.text((8, y + 24), ('HD' if hd else 'Original') + '  ' + mid[:26], fill=(150, 150, 160))
            fl = [f['flag'] for f in flags if f['game'] == g and f['id'] == mid and f.get('hd', hd) == hd]
            if fl:
                dr.text((8, y + 40), 'FLAGS: ' + ', '.join(sorted(set(fl))), fill=(255, 120, 90))
            for k, (sd, *_r) in enumerate(SIDES):
                s = by[(g, mid)].get((hd, sd))
                if s and s['file']:
                    sheet.paste(Image.open(s['file']).convert('RGB').resize((W, H)), (260 + k * W, y))
        p = os.path.join(out, f'{g}.png'); sheet.save(p); sheets.append(p)
    rep = {'when': time.strftime('%Y-%m-%d %H:%M'), 'commit': _head(), 'models': len(by), 'pictures': len(M), 'flags': flags, 'sheets': sheets,
           'cards': [s['card'] for s in shots if s.get('card')]}
    json.dump(rep, open(os.path.join(out, 'report.json'), 'w'), indent=1)
    log(f'lookcheck: {len(by)} model(s), {len(M)} picture(s), {len(flags)} flag(s); sheets in {out} - LOOK AT EVERY SHEET')
    return rep


JS_SWEEP = r"""const {chromium} = require('playwright');
(async () => { const [url, tok, jobf, outd] = process.argv.slice(2); const job = JSON.parse(require('fs').readFileSync(jobf, 'utf8'));
  const b = await chromium.launch({args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
  const p = await b.newPage({viewport: {width: 800, height: 600}});
  await p.goto(url + '/#' + tok); await p.waitForTimeout(2500);
  if (process.env.LOOKCHECK_STANDIN) await p.evaluate(() => {   /* STAND-IN HD (v2.01y): every
     picture's HD version = the original enlarged (x3, x1.5 when big: sizes that are not powers of two, like the AI's) as plain
     RGBA (codec 0) - it must draw the SAME as the original; a difference is the HD drawing path itself (02 #654 Luigi's face) */
    window.__lkStandin = true; const of = window.fetch.bind(window);
    window.fetch = async (u, o) => { const s = String(u); const m = s.match(/\/hd_([0-9a-f]{4,8})\.bin/);
      if (m) { const img = new Image(); img.src = s.replace(/hd_([0-9a-f]{4,8})\.bin/, 'tex_$1.png'); try { await img.decode(); } catch (e) { return new Response('', {status: 404}); }
        const k = Math.max(img.width, img.height) <= 341 ? 3 : 1.5, W = Math.round(img.width * k), H = Math.round(img.height * k);
        const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d'); x.imageSmoothingEnabled = true; x.drawImage(img, 0, 0, W, H);
        const d = x.getImageData(0, 0, W, H).data, buf = new ArrayBuffer(16 + d.length), dv = new DataView(buf);
        [83, 68, 72, 68].forEach((ch, i) => dv.setUint8(i, ch)); dv.setUint32(4, 0, true); dv.setUint32(8, W, true); dv.setUint32(12, H, true);
        new Uint8Array(buf, 16).set(d); return new Response(buf); }
      const r = await of(u, o);
      if (/\/model\.json/.test(s)) { const t = await r.text(); try { const mj = JSON.parse(t); if (!mj.error) mj.hd = Object.keys(mj.tex_keys || {}).filter(k => (mj.tex_keys || {})[k]); return new Response(JSON.stringify(mj)); } catch (e) { return new Response(t); } }
      return r; }; });
  await p.evaluate(() => { document.body.insertAdjacentHTML('beforeend', '<div id="lk" style="position:fixed;inset:0;z-index:6000;background:#14161c"><canvas id="lc" style="width:320px;height:320px;display:block"></canvas></div>'); });
  for (const it of job) { const row = {game: it.game, id: it.id, shots: []};
    /* (v2.01y 02 #671: a model read by an OLDER reader is served at once, marked stale, and read again behind it - the sweep
       drew the old reading: wait for the new one first, up to 3 minutes) */
    const hasHd = await p.evaluate(async ([g, id, tok]) => { const base = `/dmodel/${encodeURIComponent(g)}/${encodeURIComponent(id)}`;
      try { let m = await fetch(`${base}/model.json?t=${tok}`).then(r => r.json());
        for (let k = 0; m.stale && k < 90; k++) { await new Promise(r => setTimeout(r, 2000));
          const f = await fetch(`${base}/fresh?t=${tok}`).then(r => r.json()).catch(() => ({}));
          if (f.fresh) m = await fetch(`${base}/model.json?t=${tok}`).then(r => r.json()); }
        return m.error ? {err: m.error} : m.stale ? {err: 'still being read again after 3 minutes'} : {hd: !!(m.hd && m.hd.length)};
      } catch (e) { return {err: String(e)}; } }, [it.game, it.id, tok]);
    if (hasHd.err) { row.err = 'the reader: ' + hasHd.err; console.log(JSON.stringify(row)); continue; }
    for (const hd of hasHd.hd ? [false, true] : [false]) {
      const r = await p.evaluate(([g, id, hd, sides, tok]) => new Promise(res => { const old = document.getElementById('lc'); const cv = old.cloneNode(); old.replaceWith(cv);
        let done = false; const t = setTimeout(() => { if (!done) { done = true; res({err: 'timeout'}); } }, 240000);
        dmLoadJs().then(() => { cv._dm = dmView(cv, `/dmodel/${encodeURIComponent(g)}/${encodeURIComponent(id)}`, {token: `?t=${tok}`, still: true, plain: true, yaw: sides[0][1], tilt: sides[0][2],
          hd, onReady: v => { if (done) return; done = true; clearTimeout(t); if (!v) { res({err: 'not drawn'}); return; }
            const out = {}; for (const [sd, yaw, tilt] of sides) { v.view({yaw, tilt, dist: 2.2}); if (v.redraw) v.redraw(); out[sd] = v.snap(); }
            v.stop(); res({png: out}); }}); }); }), [it.game, it.id, hd, it.sides, tok]);
      if (r.err) { row.shots.push({hd, err: r.err}); continue; }
      for (const [sd, d] of Object.entries(r.png)) { const f = `${outd}/${it.game}__${it.id}__${hd ? 'hd' : 'orig'}__${sd}.png`;
        require('fs').writeFileSync(f, Buffer.from(d.split(',')[1], 'base64')); row.shots.push({hd, side: sd, file: f}); } }
    console.log(JSON.stringify(row)); }
  await b.close(); })();
"""


HD_COLOUR = 6


def hd_colour(a, b):
    ""




    from PIL import Image
    if not a.get('file') or not b.get('file'):
        return None

    def load(f):
        im = Image.open(f).convert('RGBA'); bg = Image.new('RGBA', im.size, (110, 110, 110, 255)); bg.alpha_composite(im)
        return bg.convert('RGB'), im.getchannel('A')
    (ca, aa), (cb, ab) = load(a['file']), load(b['file'])
    if ca.size != cb.size:
        return None
    gw, gh = ca.size[0] // 4, ca.size[1] // 4
    A, B_ = ca.resize((gw, gh), Image.BOX).load(), cb.resize((gw, gh), Image.BOX).load()
    MA, MB = aa.resize((gw, gh), Image.BOX).load(), ab.resize((gw, gh), Image.BOX).load()
    n = far = 0
    for y in range(gh):
        for x in range(gw):
            if MA[x, y] > 200 and MB[x, y] > 200:
                n += 1; far += max(abs(A[x, y][k] - B_[x, y][k]) for k in range(3)) > 48
    return far, n


def model_flags(g, mid, M, errs=()):
    ""
    flags = [{'game': g, 'id': mid, 'hd': hd, 'side': 'all', 'flag': 'not drawn', 'why': why} for hd, why in errs]
    for (hd, side), m in M.items():
        if m['sparkle'] > 0.30 and m['drawn'] >= 0.03:
            flags.append({'game': g, 'id': mid, 'hd': hd, 'side': side, 'flag': 'sparkle', 'value': round(m['sparkle'], 3)})
    for hd in (False, True):


        e = [sd for sd, *_ in SIDES if (hd, sd) in M and M[(hd, sd)]['drawn'] < 0.005]
        best = max((M[(hd, sd)]['drawn'] for sd, *_ in SIDES if (hd, sd) in M), default=1)
        if len(e) >= 4 or (e and best < 0.01):
            flags.append({'game': g, 'id': mid, 'hd': hd, 'side': ', '.join(e), 'flag': 'blank',
                          'value': round(min(M[(hd, sd)]['drawn'] for sd in e), 4)})
    for side, *_ in SIDES:
        a, b = M.get((False, side)), M.get((True, side))
        if a and b:
            diff = len(a['mask'] ^ b['mask']) / (160 * 160)
            if diff > 0.06:
                flags.append({'game': g, 'id': mid, 'side': side, 'flag': 'hd-shape', 'value': round(diff, 3)})
            c = hd_colour(a, b)
            if c and c[0] >= HD_COLOUR:
                flags.append({'game': g, 'id': mid, 'side': side, 'flag': 'hd-colour', 'value': f'{c[0]} of {c[1]} blocks'})
    return flags


SWEEP = os.path.join(ROOT, 'build', 'lookcheck', 'sweep')
KNOWN = os.path.join(ROOT, 'config', 'lookcheck_known.json')
READER_OF = [('hal_', 'tools/haldat.py'), ('hvs_', 'tools/hunterjam.py'), ('eagl_', 'tools/eaglmodel.py'), ('gma_', 'tools/gmamodel.py'),
             ('nfsu_', 'tools/nfsumodel.py'), ('edb_', 'tools/edbmodel.py'), ('rl_', 'tools/rlmodel.py'), ('nud_', 'tools/nudmodel.py'), ('j3d_', 'tools/j3dmodel.py'), ('', 'tools/discmodel.py')]
MEASURE_V = 3


def stopped_entry(j):
    ""


    return {'key': None, 'title': j['title'], 'when': time.strftime('%Y-%m-%d %H:%M'),
            'flags': [{'hd': False, 'side': 'all', 'flag': 'not drawn', 'why': 'the drawing browser stopped'}]}


def reader_key():
    ""

    import hashlib
    common = b''.join(open(os.path.join(ROOT, f), 'rb').read() for f in ('tools/discmodel_view.js', 'tools/modelpack.py')
                      if os.path.exists(os.path.join(ROOT, f)))
    out = {}
    for pre, f in READER_OF:
        fp = os.path.join(ROOT, f)
        out[pre] = hashlib.sha1(common + (open(fp, 'rb').read() if os.path.exists(fp) else b'') + str(MEASURE_V).encode()).hexdigest()[:12]
    return out


def key_for(keys, mid):
    return next(keys[p] for p, _f in READER_OF if mid.startswith(p))


def known():
    ""

    try:
        return {g: v for g, v in json.load(open(KNOWN)).items() if isinstance(v, dict)}
    except (OSError, ValueError):
        return {}


def strip(row_files, out_jpg, title, flags):
    ""
    from PIL import Image, ImageDraw
    rows = [hd for hd in (False, True) if any(h == hd for h, _s in row_files)]
    W = 128
    im = Image.new('RGB', (W * len(SIDES), W * max(1, len(rows)) + 16), (14, 15, 19)); dr = ImageDraw.Draw(im)
    dr.text((4, 2), (title[:60] + ('   FLAGS: ' + ', '.join(sorted({f['flag'] for f in flags})) if flags else '')),
            fill=(255, 120, 90) if flags else (220, 220, 228))
    for r_, hd in enumerate(rows):
        for k, (sd, *_x) in enumerate(SIDES):
            f = row_files.get((hd, sd))
            if f and os.path.exists(f):
                im.paste(Image.open(f).convert('RGB').resize((W, W)), (k * W, 16 + r_ * W))
    im.save(out_jpg, quality=80)


def sweep(games=None, chunk=40, workers=2, hours=None, log=print, real_hd=False):
    ""



    import threading
    os.makedirs(SWEEP, exist_ok=True)
    rp = os.path.join(SWEEP, 'results.json')
    try:
        res = json.load(open(rp))
    except (OSError, ValueError):
        res = {}
    keys, K = reader_key(), known()
    t_end = time.time() + hours * 3600 if hours else None
    app, url, tok = start_app()
    lock = threading.Lock()
    done = [0]
    try:
        G = games_with_models(url, tok)
        if games:
            G = [(g, L) for g, L in G if g in games]
        todo = []
        for g, L in G:
            seen = set()
            for m in L:
                if m.get('kind') == 'frame' or (m.get('base') and m['base'] != m['name']) or m['name'] in seen:
                    continue
                seen.add(m['name'])
                r = res.get(g, {}).get(m['name'])
                if r and r.get('key') == key_for(keys, m['name']):
                    continue
                todo.append({'game': g, 'id': m['name'], 'title': m.get('title') or m['name'], 'sides': SIDES})
        total = sum(len({m['name'] for m in L}) for g, L in G)
        log(f'lookcheck sweep: {len(G)} game(s), {total} model(s), {len(todo)} to look at ({total - len(todo)} already, unchanged); '
            f'{workers} at once')
        js = os.path.join(tempfile.mkdtemp(prefix='lookcheck_'), 'r.js'); open(js, 'w').write(JS_SWEEP)
        chunks = [todo[i:i + chunk] for i in range(0, len(todo), chunk)]
        it = iter(chunks)

        def work():
            while True:
                if t_end and time.time() > t_end:
                    return
                with lock:
                    c = next(it, None)
                if c is None:
                    return
                tmp = tempfile.mkdtemp(prefix='lookcheck_w_'); jf = os.path.join(tmp, 'job.json'); json.dump(c, open(jf, 'w'))
                try:
                    r = subprocess.run(['node', js, url, tok, jf, tmp], capture_output=True, text=True, timeout=3 * 3600,
                                       stdin=subprocess.DEVNULL, env=dict(os.environ, **({} if real_hd else {'LOOKCHECK_STANDIN': '1'})))
                    lines = [json.loads(x) for x in r.stdout.splitlines() if x.startswith('{')]
                except (subprocess.TimeoutExpired, ValueError):
                    lines = []
                titles = {(j['game'], j['id']): j['title'] for j in c}
                for row in lines:
                    g, mid = row['game'], row['id']
                    errs = ([(False, row['err'])] if row.get('err') else []) + [(s['hd'], s['err']) for s in row.get('shots', []) if s.get('err')]
                    files = {(s['hd'], s['side']): s['file'] for s in row.get('shots', []) if s.get('file')}
                    M = {k: measure(f) for k, f in files.items()}
                    fl = model_flags(g, mid, M, errs)
                    why = (K.get(g) or {}).get(mid)
                    sd = os.path.join(SWEEP, 'strips', g); os.makedirs(sd, exist_ok=True)
                    if files:
                        strip(files, os.path.join(sd, mid + '.jpg'), titles.get((g, mid), mid), [] if why else fl)
                    with lock:
                        res.setdefault(g, {})[mid] = {'key': key_for(keys, mid), 'title': titles.get((g, mid), mid),
                                                      'flags': [] if why else [{k: v for k, v in f.items() if k not in ('game', 'id')} for f in fl],
                                                      'known': why, 'known_flags': [f['flag'] for f in fl] if why else [],
                                                      'drawn': round(max((m['drawn'] for m in M.values()), default=0), 4),
                                                      'hd': any(h for h, _s in files), 'when': time.strftime('%Y-%m-%d %H:%M')}
                        done[0] += 1
                missing = [j for j in c if j['id'] not in {x['id'] for x in lines}]
                with lock:
                    for j in missing:
                        res.setdefault(j['game'], {})[j['id']] = stopped_entry(j)
                    tmpf = rp + '.tmp'; json.dump(res, open(tmpf, 'w')); os.replace(tmpf, rp)
                    write_operator(res, G)
                    log(f'lookcheck sweep: {done[0]} of {len(todo)} looked at')
                import shutil
                shutil.rmtree(tmp, ignore_errors=True)
        th = [threading.Thread(target=work) for _ in range(max(1, workers))]
        for t in th:
            t.start()
        for t in th:
            t.join()
    finally:
        app.kill()
    write_operator(res, G)
    left = len(todo) - done[0]
    nfl = sum(1 for g in res for r in res[g].values() if r.get('flags'))
    log(f'lookcheck sweep: {done[0]} looked at this run, {left} left' + (' (time up - run again to go on)' if left else '')
        + f'; {nfl} model(s) flagged in all - `lookcheck.py flagged` lists them, `lookcheck.py sheets` builds the pages')
    return res


def write_operator(res, G):
    ""
    for g, L in G:
        R = res.get(g, {})
        total = len({m['name'] for m in L})
        fl = {mid: r['flags'] for mid, r in R.items() if r.get('flags')}
        kinds = {}
        for f in (x for v in fl.values() for x in v):
            kinds[f['flag']] = kinds.get(f['flag'], 0) + 1
        out = {'checked': len(R), 'models': total, 'flagged': len(fl), 'known': sum(1 for r in R.values() if r.get('known')),
               'kinds': kinds, 'flags': {mid: [f['flag'] + (': ' + f['why'] if f.get('why') else '') for f in v] for mid, v in list(fl.items())[:200]},
               'when': time.strftime('%Y-%m-%d %H:%M')}
        gd = os.path.join(ROOT, 'games', g)
        if os.path.isdir(gd):
            p = os.path.join(gd, 'lookcheck.json'); json.dump(out, open(p + '.tmp', 'w'), indent=1); os.replace(p + '.tmp', p)


def sheets(per=20):
    ""
    from PIL import Image
    try:
        res = json.load(open(os.path.join(SWEEP, 'results.json')))
    except (OSError, ValueError):
        return []
    od = os.path.join(SWEEP, 'sheets'); os.makedirs(od, exist_ok=True)
    out = []
    for g in sorted(res):
        ids = sorted(res[g], key=lambda m: (not res[g][m].get('flags'), res[g][m].get('title', '')))
        groups = [('flagged', [m for m in ids if res[g][m].get('flags')]), ('all', [m for m in ids if not res[g][m].get('flags')])]
        for kind, L in groups:
            for n in range(0, len(L), per):
                ims = [Image.open(p) for p in (os.path.join(SWEEP, 'strips', g, m + '.jpg') for m in L[n:n + per]) if os.path.exists(p)]
                if not ims:
                    continue
                W = max(i.width for i in ims); H = sum(i.height for i in ims)
                sh = Image.new('RGB', (W, H), (14, 15, 19)); y = 0
                for i in ims:
                    sh.paste(i, (0, y)); y += i.height
                p = os.path.join(od, f'{g}_{kind}_{n // per + 1:03d}.jpg'); sh.save(p, quality=82); out.append(p)
    return out












FRAME_PREFIX = {'mkdd': 'mariokartdoubled', 'hp2': 'hp2', 'smb': 'supermonkeyball', 'melee': 'melee', 'tp': 'legendofzeldatwi',
                'mpt': 'mariopowertennis', 'eon': 'everythingornoth', 'user': 'nightfire', 'logo': 'nightfire', 'menu': 'nightfire',
                'movie': 'nightfire'}


def game_frames(g):
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, 'refs', 'frames', '*.gxc.gz'))):
        if FRAME_PREFIX.get(os.path.basename(f).split('.')[0].split('_')[0]) == g:
            out.append(f)
    out += sorted(glob.glob(os.path.join(ROOT, 'games', g, 'lookframes', '*.gxc*')))
    return out


def disc_models(g, keys):
    ""

    import drawcheck
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'games', g, 'models', '*', 'model.json'))):
        mid = os.path.basename(os.path.dirname(p))
        if mid.startswith('frame_'):
            continue
        try:
            m = json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if m.get('bin') and not m['surfaces'][0].get('uvs') if m.get('surfaces') else False:
            import modelpack
            try:
                m = modelpack.unpack(os.path.dirname(p))
            except Exception:
                continue
        if any(drawcheck._key(m, t) in keys for t in (m.get('tex_keys') or {})):
            out.append((mid, m))
    return out


GAME_V = {'same': 'matches', 'animated': 'matches', 'moved': 'matches', 'partly': 'partly', 'coordinates': 'differs', 'drawn': 'differs'}


def game_compare(games=None, log=print):
    ""

    import drawcheck
    rp = os.path.join(SWEEP, 'game.json')
    try:
        res = json.load(open(rp))
    except (OSError, ValueError):
        res = {}
    gs = games or sorted(set(FRAME_PREFIX.values()) | {d for d in os.listdir(os.path.join(ROOT, 'games'))
                                                       if os.path.isdir(os.path.join(ROOT, 'games', d, 'lookframes'))})
    seen = {}
    for g in gs:
        fr = game_frames(g)
        if not fr or not os.path.isdir(os.path.join(ROOT, 'games', g)):
            continue
        for f in fr:
            name = os.path.basename(f).split('.gxc')[0]
            d = tempfile.mkdtemp(prefix='lookcheck_frame_')
            try:
                try:
                    drawcheck.frame(f, d)
                except (SystemExit, ValueError) as e:
                    log(f'lookcheck game: {name}: {str(e).split(": ")[-1]}'); continue
                dm = drawcheck.load(d)
                r = drawcheck.compare(dm, disc_models(g, set(drawcheck.signatures(dm))))
            finally:
                import shutil
                shutil.rmtree(d, ignore_errors=True)
            for row in r['rows']:
                v = GAME_V.get(drawcheck._rank(row['verdict']), 'partly')
                e = res.setdefault(g, {}).setdefault(row['model'], {'title': row['model']})
                e.setdefault('game', {})[name] = {'verdict': v, 'why': row['verdict'], 'found': row['found'], 'foreign': row['foreign']}
                seen.setdefault(g, {}).setdefault(v, set()).add(row['model'])
            log(f"lookcheck game: {g} {name}: {r['matched']} model(s) in the frame - "
                + ', '.join(f"{sum(1 for x in r['rows'] if GAME_V.get(drawcheck._rank(x['verdict'])) == k)} {k}" for k in ('matches', 'partly', 'differs')))
    tmpf = rp + '.tmp'; os.makedirs(SWEEP, exist_ok=True); json.dump(res, open(tmpf, 'w')); os.replace(tmpf, rp)
    return res, seen






DOLPHIN_SAME = 0.003
VERDICTS = os.path.join(ROOT, 'config', 'dolphin_verdicts.json')


def dolphin_compare(games=None, log=print):
    import dolphinframe
    rp = os.path.join(SWEEP, 'dolphin.json')
    try:
        res = json.load(open(rp))
    except (OSError, ValueError):
        res = {}
    try:
        V = json.load(open(VERDICTS))
    except (OSError, ValueError):
        V = {}
    gs = games or sorted(set(FRAME_PREFIX.values()))
    for g in gs:
        fr = game_frames(g)
        for f in fr:
            name = os.path.basename(f).split('.gxc')[0]
            d = tempfile.mkdtemp(prefix='lookcheck_dolphin_')
            try:
                out = os.path.join(d, 'x')
                try:
                    dolphinframe.dolphin_draw(f, out + '.d.png', wait=150); dolphinframe.sentinel_draw(f, out + '.s.png')
                    r = dolphinframe.compare(out + '.s.png', out + '.d.png', lines=dolphinframe.picture_lines(f))
                    e = {'differ': round(r['differ'], 4), 'same': r['differ'] < DOLPHIN_SAME}
                except RuntimeError as x:
                    e = {'error': str(x)[:200]}
            finally:
                import shutil
                shutil.rmtree(d, ignore_errors=True)
            e.update({'when': time.strftime('%Y-%m-%d %H:%M'), 'verdict': (V.get(g) or {}).get(name) if isinstance(V.get(g), dict) else None})
            res.setdefault(g, {})[name] = e
            log(f"lookcheck dolphin: {g} {name}: " + (e.get('error') or f"{e['differ']:.2%} of the picture differs" + (' (the same)' if e['same'] else '')))
        R = res.get(g) or {}
        if R and os.path.isdir(os.path.join(ROOT, 'games', g)):
            out = {'frames': len(R), 'same': sum(1 for x in R.values() if x.get('same')),
                   'differ': {n: {'share': x.get('differ'), 'verdict': x.get('verdict')} for n, x in R.items() if not x.get('same')},
                   'when': time.strftime('%Y-%m-%d %H:%M')}
            p = os.path.join(ROOT, 'games', g, 'dolphincheck.json'); json.dump(out, open(p + '.tmp', 'w'), indent=1); os.replace(p + '.tmp', p)
    os.makedirs(SWEEP, exist_ok=True); json.dump(res, open(rp + '.tmp', 'w'), indent=1); os.replace(rp + '.tmp', rp)
    return res


def game_state(r):
    ""
    v = {x['verdict'] for x in (r.get('game') or {}).values()}
    return 'differs' if 'differs' in v else 'matches' if 'matches' in v else 'partly' if 'partly' in v else 'no answer key yet'


READERS = ['tools/discmodel.py', 'tools/discmodel_view.js', 'tools/haldat.py', 'tools/hunterjam.py', 'tools/eaglmodel.py',
           'tools/gmamodel.py', 'tools/nfsumodel.py', 'tools/edbmodel.py', 'tools/rlmodel.py', 'tools/nudmodel.py', 'tools/j3dmodel.py', 'tools/hsfmodel.py', 'tools/modelpack.py', 'tools/lookcheck.py']
STAMP = os.path.join(ROOT, 'build', 'lookcheck')


def _head():
    r = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def needed():
    ""


    rep = os.path.join(STAMP, 'report.json')
    if not os.path.isfile(rep):
        return True, 'no look check yet'
    files = [f for f in READERS if os.path.exists(os.path.join(ROOT, f))]
    try:
        base = json.load(open(rep)).get('commit')
    except (OSError, ValueError):
        base = None
    if not base:
        base = subprocess.run(['git', 'rev-list', '-1', f'--before=@{int(os.path.getmtime(rep))}', 'HEAD'], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
    if not base:
        return True, 'the last look check\'s commit is unknown'
    r = subprocess.run(['git', 'diff', '--name-only', base, '--'] + files, cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        return True, f'the last look check\'s commit {base[:8]} is not in this history'
    changed = [f for f in r.stdout.split('\n') if f]
    if not changed:
        return False, 'no model reader or viewer change since the last look check'
    import viewerregions
    view = [f for f in changed if f in viewerregions.FILES]
    if view and len(view) == len(changed):
        ok, why = viewerregions.interface_only(base)
        if ok:
            return False, f'only the viewer\'s interface changed since the last look check ({why})'
        return True, f'the viewer\'s model drawing changed since the last look check ({why})'
    return True, f'a model reader changed since the last look check: {", ".join(f for f in changed if f not in view)[:200]}'


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'games':
        app, url, tok = start_app()
        try:
            for g, L in games_with_models(url, tok):
                print(f'  {g:24} {len(L)} models')
        finally:
            app.kill()
        return 0
    if a[0] == 'sweep':
        gs = a[a.index('--games') + 1].split(',') if '--games' in a else None
        hrs = float(a[a.index('--hours') + 1]) if '--hours' in a else None
        wk = int(a[a.index('--workers') + 1]) if '--workers' in a else (os.cpu_count() or 2)
        sweep(gs, workers=wk, hours=hrs, real_hd='--real-hd' in a)
        return 0
    if a[0] == 'dolphin':
        dolphin_compare(a[a.index('--games') + 1].split(',') if '--games' in a else None)
        return 0
    if a[0] == 'game':
        gs = a[a.index('--games') + 1].split(',') if '--games' in a else None
        res, seen = game_compare(gs)
        for g in sorted(seen):
            tot = len(res.get(g, {}))
            print(f"  {g:22} " + ', '.join(f'{len(v)} {k}' for k, v in sorted(seen[g].items())) + f' (of {tot} models known)')
        return 0
    if a[0] == 'sheets':
        for p in sheets():
            print('  ' + p)
        return 0
    if a[0] == 'flagged':
        try:
            res = json.load(open(os.path.join(SWEEP, 'results.json')))
        except (OSError, ValueError):
            res = {}
        for g in sorted(res):
            for mid, r in res[g].items():
                for f in r.get('flags') or []:
                    print(f"  {g:22} {mid:22} {r.get('title', '')[:30]:30} {'HD ' if f.get('hd') else ''}{f['flag']} {f.get('side', '')} {f.get('why') or f.get('value', '')}")
        return 0
    if a[0] == 'run':
        gs = a[a.index('--games') + 1].split(',') if '--games' in a else None
        per = int(a[a.index('--per') + 1]) if '--per' in a else 6
        outd = a[a.index('--out') + 1] if '--out' in a else None
        rep = run(gs, per, outd, ids=set(a[a.index('--ids') + 1].split(',')) if '--ids' in a else None)
        return 1 if any(f['flag'] in ('blank', 'not drawn') for f in rep['flags']) else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
