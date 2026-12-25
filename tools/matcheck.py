#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --no-dolphin --pick --software --thresh env: -"""














import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import gzip, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
MIN_PX = 64
SHARE = 0.25
GL_ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']


def gallery_png(model_dir, out_png, pick=False, timeout=180):
    ""

    from playwright.sync_api import sync_playwright
    js = open(os.path.join(TOOLS, 'discmodel_view.js'), encoding='utf-8').read()
    opt = {'still': True, 'plain': True, 'speed': 0, 'gameCam': True, 'exactPick': bool(pick)}
    html = ('<!doctype html><body style="margin:0;background:#000"><canvas id="c" style="width:640px;height:528px"></canvas>'
            '<script src="v.js"></script><script>window.R = 0; dmView(document.getElementById("c"), "m", Object.assign('
            + json.dumps(opt) + ', {onExact: i => { window.EXI = i; }, onReady: v => { window.R = 1; }}))</script>')
    with sync_playwright() as p:
        b = p.chromium.launch(args=GL_ARGS)
        try:
            pg = b.new_page(viewport={'width': 640, 'height': 528}, device_scale_factor=1)
            errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))

            def route(r):
                u = r.request.url.split('?')[0]
                if u.endswith('/v.js'):
                    return r.fulfill(body=js, content_type='text/javascript')
                if '/m/' in u:
                    f = os.path.join(model_dir, os.path.basename(u.split('/m/')[1]))
                    return r.fulfill(body=open(f, 'rb').read(), content_type='application/octet-stream') if os.path.isfile(f) else r.fulfill(status=404, body='')
                return r.fulfill(body=html, content_type='text/html')
            pg.route('**/*', route); pg.goto('http://matcheck.test/')
            pg.wait_for_function('window.R', timeout=timeout * 1000); pg.wait_for_timeout(200)
            info = pg.evaluate('window.EXI')
            pg.locator('#c').screenshot(path=out_png)
            if errs:
                raise RuntimeError('the viewer: ' + errs[0])
            return info
        finally:
            b.close()


def ranges(nums, most=32):
    ""
    out, s = [], sorted(set(nums))
    for n in s:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ','.join(f'{a}-{b}' if a != b else str(a) for a, b in out[:most]), len(out) <= most


def summary(m):
    ""
    nst = m['nst']; s0, s1 = m['s0'], m['s1']
    ins = set()
    names = {8: 'texture', 9: 'texture alpha', 10: 'lit colour', 11: 'lit alpha', 14: 'konst colour', 0: 'register 0', 2: 'register 1', 4: 'register 2', 6: 'register 3'}
    for st in range(min(nst, len(s0) // 4)):
        for k in range(4):
            sel = (s0[4 * st] >> (4 * k)) & 15
            if sel in names:
                ins.add(names[sel])
    w = [f'{nst} TEV stage(s) reading ' + (', '.join(sorted(ins)) or 'constants')]
    fogt = {2: 'linear', 4: 'exponential', 5: 'exponential squared', 6: 'backwards exponential', 7: 'backwards exponential squared'}
    if m['f0'][0]:
        w.append(f'fog {fogt.get(m["f0"][0], m["f0"][0])}{" + range" if m["fr"][0] else ""}')
    BF = ['0', '1', 'colour', '1-colour', 'alpha', '1-alpha', 'screen alpha', '1-screen alpha']
    if m['blend']:
        w.append('subtract blend' if m['bsub'] else f'blend {BF[m["sf"] & 7]} / {BF[m["df"] & 7]}')
    if not (m['at'][2] == (7 | 7 << 3) or (m['at'][3] == 1 and ((m['at'][2] & 7) == 7 or (m['at'][2] >> 3) == 7))):
        w.append(f'alpha test {m["at"][2] & 7}/{m["at"][2] >> 3} ref {m["at"][0]}/{m["at"][1]}')
    if m['ind'][0]:
        w.append(f'indirect ({m["ind"][1]} lookup(s))')
    if any(x for x in s1[3::4]):
        w.append('bump alpha')
    if m['zt'][0]:
        w.append('z texture')
    if any(t and (md >> 5) & 3 for t, md in zip(m['maps'], m['mode0'])):
        w.append("mip-mapped (the game's own levels: Sentinel draws level 0 unless \"Game's own mipmaps\" is on)")
    if not m['cupd']:
        w.append('depth only')
    if m.get('lop', 3) != 3:
        w.append(f'logic op {m["lop"]}')
    return '; '.join(w)


def run(gxc, out, dolphin=True, thresh=32, log=print, software=False):
    from PIL import Image
    import capmodel, dolphinframe
    os.makedirs(out, exist_ok=True)
    gx = os.path.join(ROOT, 'build', 'gxreplay')
    if not os.path.exists(gx):
        subprocess.run(['make', '-s', 'gxreplay'], cwd=ROOT, capture_output=True, timeout=900)
    d = tempfile.mkdtemp(prefix='matcheck_')
    try:
        src = gxc
        if gxc.endswith('.gz'):
            src = os.path.join(d, 'f.gxc'); open(src, 'wb').write(gzip.open(gxc).read())
        smdl, spng = os.path.join(d, 'f.smdl'), os.path.join(out, 'sentinel.png')

        base_env = dict(os.environ) if software else dict(os.environ, GPU='1')
        r = subprocess.run([gx, src, spng], env=dict(base_env, MODELDUMP_FILE=smdl), capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
        if not (os.path.exists(spng) and os.path.exists(smdl)):
            raise RuntimeError('Sentinel\'s replay wrote no picture / model: ' + (r.stderr or '')[-300:])
        mdir = os.path.join(out, 'model')
        shutil.rmtree(mdir, ignore_errors=True)
        res = capmodel.convert(smdl, mdir, name='matcheck', log=lambda *_: None, keep_sky=True)
        G = res.get('gx')
        if not G:
            raise RuntimeError('the model has no exact materials (an older MODELDUMP?)')
        skip, allfit = ranges(G.get('d2') or [])
        s3png = spng
        if skip:
            s3png = os.path.join(out, 'sentinel_3d.png')
            subprocess.run([gx, src, s3png], env=dict(base_env, DRAW_SKIP=skip), capture_output=True, timeout=900, stdin=subprocess.DEVNULL)
        gpng, ppng = os.path.join(out, 'gallery.png'), os.path.join(out, 'gallery_pick.png')
        info = gallery_png(mdir, gpng)
        gallery_png(mdir, ppng, pick=True)
        dpng = None
        if dolphin:
            try:
                dpng = dolphinframe.dolphin_draw(gxc, os.path.join(out, 'dolphin.png'))
            except Exception as ex:
                log(f'matcheck: no Dolphin picture ({ex}) - Sentinel and the Gallery only'); dpng = None
        lines = dolphinframe.picture_lines(gxc) or (640, 480)
        S = Image.open(spng).convert('RGB'); W, H = min(lines[0], S.size[0]), min(lines[1], S.size[1])
        S = S.crop((0, 0, W, H)); S3 = Image.open(s3png).convert('RGB').crop((0, 0, W, H))
        Gi = Image.open(gpng).convert('RGB').crop((0, 0, W, H)); Pi = Image.open(ppng).convert('RGB').crop((0, 0, W, H))
        Di = Image.open(dpng).convert('RGB').resize((W, H), Image.BILINEAR) if dpng else None
        s, s3, g, pk = S.load(), S3.load(), Gi.load(), Pi.load(); dd = Di.load() if Di else None
        far = lambda a, b: max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2])) > thresh
        st = {}
        mark = S3.copy(); mk = mark.load()
        for y in range(H):
            for x in range(W):
                c = pk[x, y]; mi = c[0] + 256 * c[1] + 65536 * c[2] - 1
                if mi < 0 or mi >= len(G['mats']):
                    continue
                e = st.setdefault(mi, [0, 0, 0, 0])
                e[0] += 1
                gs = far(g[x, y], s3[x, y]); e[1] += gs
                if dd:
                    sd = far(s[x, y], dd[x, y]); e[2] += sd; e[3] += far(g[x, y], dd[x, y])
                if gs:
                    r_, g_, b_ = mk[x, y]; mk[x, y] = (min(255, r_ // 2 + 128), g_ // 2, b_ // 2)
        mark.save(os.path.join(out, 'gallery_vs_sentinel.png'))
        tex_of = {}
        for mi, m in enumerate(G['mats']):
            tex_of[mi] = [t for t in m['maps'] if t]
        dls = {}
        for mi, _f, _n, dl in G['draws']:
            dls.setdefault(mi, []).append(dl)
        surfaces, px_all, px_ok = [], 0, 0
        for mi, (n, gs, sd, gd) in sorted(st.items(), key=lambda kv: -kv[1][0]):
            px_all += n; px_ok += n - gs
            if n < MIN_PX:
                continue
            fg, fs = gs / n > SHARE, (sd / n > SHARE) if dd else None
            who = None
            if fg and fs:
                who = 'both'
            elif fg:
                who = 'gallery'
            elif fs:
                who = 'sentinel'
            surfaces.append({'material': mi, 'pixels': n, 'gallery_off': round(gs / n, 3), 'sentinel_vs_dolphin_off': round(sd / n, 3) if dd else None,
                             'gallery_vs_dolphin_off': round(gd / n, 3) if dd else None, 'who': who, 'textures': tex_of[mi],
                             'draws': sorted(dls.get(mi, []))[:6], 'recipe': summary(G['mats'][mi])})
        rep = {'frame': os.path.basename(gxc), 'size': [W, H], 'viewer': info, 'materials': len(G['mats']), 'draws': len(G['draws']),
               'two_d_left_out': skip, 'two_d_all_left_out': allfit, 'dolphin': bool(dd),
               'agree': round(px_ok / px_all, 4) if px_all else None, 'pixels_3d': px_all,
               'flagged': [x for x in surfaces if x['who']], 'surfaces': surfaces}
        if dd:
            rep['whole_frame_dolphin'] = dolphinframe.compare(spng, dpng, lines=lines)['differ']
        json.dump(rep, open(os.path.join(out, 'report.json'), 'w'), indent=1)
        WHO = {'gallery': 'the Gallery draws it differently from the game renderer', 'sentinel': 'Dolphin draws it differently from Sentinel (the game renderer; the Gallery follows Sentinel)',
               'both': 'all three differ'}
        lines_ = [f'matcheck {rep["frame"]}: the Gallery agrees with Sentinel on {rep["agree"]:.1%} of {px_all} 3D pixels '
                  f'({len(G["mats"])} materials, {len(G["draws"])} draws)' + (f'; Sentinel vs Dolphin whole frame: {rep["whole_frame_dolphin"]:.1%} of blocks differ' if dd else '; no Dolphin picture')]
        for x in rep['flagged']:
            lines_.append(f'  material {x["material"]} ({x["pixels"]} px, draws {",".join(map(str, x["draws"]))}, textures {",".join(x["textures"]) or "none"}): '
                          f'{WHO[x["who"]]} - Gallery off {x["gallery_off"]:.0%}' + (f', Sentinel vs Dolphin off {x["sentinel_vs_dolphin_off"]:.0%}' if dd else '') + f'. Recipe: {x["recipe"]}')
        if not rep['flagged']:
            lines_.append('  no surface differs')
        open(os.path.join(out, 'report.txt'), 'w').write('\n'.join(lines_) + '\n')
        log('\n'.join(lines_))
        return rep
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main(a):
    if len(a) >= 3 and a[0] == 'run':
        thresh = int(a[a.index('--thresh') + 1]) if '--thresh' in a else 32
        run(a[1], a[2], dolphin='--no-dolphin' not in a, thresh=thresh, software='--software' in a); return 0
    if len(a) >= 3 and a[0] == 'gallery':
        print(gallery_png(a[1], a[2], pick='--pick' in a)); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
