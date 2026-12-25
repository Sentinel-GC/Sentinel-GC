#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --gpu --impact --min --scale --top env: -"""















import os
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageStat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPLAY = os.path.join(ROOT, 'build', 'gxreplay')
if not os.path.exists(REPLAY):
    REPLAY = '/home/user/nfrecomp/build/gxreplay'
FULL = 608 * 448


def run(cap, out, env):
    return subprocess.run([REPLAY, cap, out], capture_output=True, text=True, env=dict(os.environ, **env), timeout=600)


def fill(cap, scale=4, top=10):
    d = tempfile.mkdtemp(prefix='gxinspect_')
    r = run(cap, os.path.join(d, 'f.png'), {'DRAWLOG': '1'})
    lines = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(('[draw', '[copy]'))]
    W, H = 640, 448
    tot, n, seg, segs, groups = 0, 0, 0, [], {}
    for l in lines:
        if l.startswith('[copy]'):
            segs.append((seg, l[7:95])); seg = 0; continue
        m = re.match(r'\[draw\s+(\d+)\].*?tris\s+(\d+) \| px\s+(\d+) .*?(\| st .*)$', l)
        if not m:
            continue
        px, tris = int(m.group(3)), int(m.group(2))
        n += 1; tot += px; seg += px
        st = m.group(4)
        key = re.sub(r'\| c0 \S+ a0 \S+ ', '', st)
        key = re.sub(r'chan \S+ mat \S+ amb \S+ \| ', '', key)
        g = groups.setdefault(key, [0, 0, 0, []]); g[0] += px; g[1] += 1; g[2] += tris
        if px > 0.5 * W * H: g[3].append(int(m.group(1)))
    segs.append((seg, 'end of frame'))
    full = W * H
    print(f'gxinspect fill: {n} draws, {tot} pixels drawn = {tot / full:.2f}x overdraw of {W}x{H} '
          f'({tot * scale * scale / 1e6:.1f} M pixels at {scale}x)')
    print('  by stretch (between screen copies):')
    for px, what in segs:
        if px:
            print(f'    {px / full:6.2f}x  then {what}')
    print(f'  heaviest draw states ({top}):')
    for k, g in sorted(groups.items(), key=lambda x: -x[1][0])[:top]:
        print(f'    {g[0] / full:6.2f}x screens  {g[0] * scale * scale / 1e6:7.1f} M px at {scale}x  {g[1]:4d} draws {g[2]:6d} tris'
              + (f'  (draws {",".join(map(str, g[3][:6]))} each over half the screen)' if g[3] else '') + f'  {k[2:150]}')
    return 0


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'fill':
        import clierr
        clierr.need(a[1])
        return fill(a[1], int(a[a.index('--scale') + 1]) if '--scale' in a else 4, int(a[a.index('--top') + 1]) if '--top' in a else 10)
    if len(a) < 2 or a[0] != 'passes':
        print(__doc__); sys.exit(2)
    cap = a[1]
    import clierr
    clierr.need(cap)
    env = {'GPU': '1'} if '--gpu' in a else {}
    frac = float(a[a.index('--min') + 1]) if '--min' in a else 0.9
    d = tempfile.mkdtemp(prefix='gxinspect_')
    r = run(cap, os.path.join(d, 'base.png'), dict(env, DRAWLOG='1'))
    lines = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(('[draw', '[copy]'))]
    full = []
    for l in lines:
        if l.startswith('[copy]'):
            print('  ' + l[:150])
            continue
        m = re.match(r'\[draw\s+(\d+)\].*?\| px\s+(\d+)', l)
        if m and int(m.group(2)) >= frac * FULL:
            full.append(int(m.group(1)))
            print('  ' + l[:150])
    print(f'gxinspect: {len(lines)} draws/copies, {len(full)} full-screen draws')
    if '--impact' not in a or not full:
        return 0
    base = Image.open(os.path.join(d, 'base.png')).convert('RGB')
    bm = ImageStat.Stat(base).mean
    rows = []
    for n in full:
        out = os.path.join(d, f'skip_{n}.png')
        run(cap, out, dict(env, DRAW_SKIP=str(n)))
        im = Image.open(out).convert('RGB')
        m = ImageStat.Stat(im).mean
        diff = ImageChops.difference(base, im).convert('L').point(lambda v: 255 if v > 8 else 0)
        changed = ImageStat.Stat(diff).mean[0] / 255
        rows.append((abs(sum(m) - sum(bm)), n, m, changed))
    print('impact of skipping each full-screen draw (biggest first): mean RGB with the draw -> without it')
    for delta, n, m, changed in sorted(rows, reverse=True):
        print(f'  draw {n:6d}: ({bm[0]:.0f},{bm[1]:.0f},{bm[2]:.0f}) -> ({m[0]:.0f},{m[1]:.0f},{m[2]:.0f}), '
              f'{100 * changed:.0f} % of pixels change')
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
