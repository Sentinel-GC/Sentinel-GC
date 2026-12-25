#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json --keep env: -"""























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, gzip, json, os, shutil, subprocess, sys, tempfile, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
GX = os.path.join(ROOT, 'build', 'gxreplay')
RESULT = 'widegrade.json'
GRADES = ((0.95, 'A'), (0.80, 'B'), (0.50, 'C'), (0.0, 'D'))

SHORT = {'legendofzeldatwi': ('tp',), 'mariokartdoubled': ('mkdd',), 'melee': ('melee',), 'hp2': ('hp2',),
         'metroidprime': ('mp', 'metroid'), 'supermonkeyball': ('smb',), 'mariopowertennis': ('mpt',),
         'nf_sentinel': ('nf', 'eon'), 'starfoxassault': ('sfa',), 'soulcalibur2': ('sc2',), 'starwars': ('rl', 'rogue')}


def read_map(path):
    ""
    b = open(path, 'rb').read()
    parts, i = [], 0
    while len(parts) < 4:
        while b[i:i + 1].isspace():
            i += 1
        if b[i:i + 1] == b'#':
            i = b.index(b'\n', i) + 1
            continue
        j = i
        while not b[j:j + 1].isspace():
            j += 1
        parts.append(b[i:j]); i = j
    if parts[0] != b'P5':
        raise ValueError('not a P5 map')
    w, h = int(parts[1]), int(parts[2])
    return w, h, b[i + 1:i + 1 + w * h]


def owner(b):
    ""


    if b & 1:
        return '3d'
    if b & 4:
        return 'fill'
    if b & 16:
        return 'hud'
    if b & 2:
        return '2d'
    return 'none'


OWN = [owner(b) for b in range(256)]
KINDS = ('3d', 'fill', 'hud', '2d', 'none')


def shares(w, h, px, cols, rows):
    ""
    n = dict.fromkeys(KINDS, 0); tot = 0
    for y in rows:
        row = px[y * w:(y + 1) * w]
        for x in cols:
            n[OWN[row[x]]] += 1
        tot += len(cols)
    return {k: round(v / tot, 4) if tot else 0.0 for k, v in n.items()}


def hud_share(w, h, px, cols, rows):
    ""
    n = tot = 0
    for y in rows:
        row = px[y * w:(y + 1) * w]
        n += sum(1 for x in cols if row[x] & 16); tot += len(cols)
    return round(n / tot, 4) if tot else 0.0


def bars(w, px, pw, ph):
    ""

    def bar(y):
        row = px[y * w:y * w + pw]
        return sum(1 for b in row if b & 16) >= 0.98 * pw
    top = 0
    while top < ph // 3 and bar(top):
        top += 1
    bottom = 0
    while bottom < ph // 3 and bar(ph - 1 - bottom):
        bottom += 1
    return (top, bottom) if top + bottom >= 8 else (0, 0)


def grade_map(w, h, px, pw=None, ph=None):
    ""
    pw, ph = min(pw or w, w), min(ph or h, h)
    strip = max(1, pw // 8)
    top, bottom = bars(w, px, pw, ph)
    rows = range(top, ph - bottom)
    lc, rc, cc = list(range(strip)), list(range(pw - strip, pw)), list(range(strip, pw - strip))
    side = shares(w, h, px, lc + rc, rows)
    centre = shares(w, h, px, cc, rows)
    filled = side['3d'] + side['fill']
    g = next(n for t, n in GRADES if filled >= t)
    left = shares(w, h, px, lc, rows); right = shares(w, h, px, rc, rows)
    return {'grade': g, 'side_filled': round(filled, 4), 'side': side, 'centre': centre,
            'hud': hud_share(w, h, px, cc, rows), 'hud_side': hud_share(w, h, px, lc + rc, rows),
            'left_filled': round(left['3d'] + left['fill'], 4), 'right_filled': round(right['3d'] + right['fill'], 4),
            'letterbox': [top, bottom], 'picture': [pw, ph]}


def frame(cap, env_add=None):
    ""
    if not os.path.exists(GX):
        raise RuntimeError('no build/gxreplay (make -s gxreplay)')
    d = tempfile.mkdtemp(prefix='widegrade_')
    try:
        src = cap
        if cap.endswith('.gz'):
            src = os.path.join(d, 'f.gxc'); open(src, 'wb').write(gzip.open(cap).read())
        m, png = os.path.join(d, 'map.pgm'), os.path.join(d, 'f.png')
        env = {k: v for k, v in os.environ.items() if k not in ('GPU', 'WIDESCREEN', 'WS_MAP')}
        env.update(WIDESCREEN='1', WS_MAP=m, **(env_add or {}))
        r = subprocess.run([GX, src, png], env=env, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        if not os.path.exists(m):
            raise RuntimeError('the replay wrote no who-drew map (' + (r.stderr.strip().splitlines() or ['?'])[-1][:200] + ')')
        w, h, px = read_map(m)
        try:
            import dolphinframe
            pw, ph = dolphinframe.picture_lines(src)
        except Exception:
            pw = ph = None
        return grade_map(w, h, px, pw, ph)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def captures(game):
    pre = SHORT.get(game, (game,))
    out = []
    for folder in ('refs/fixtures', 'refs/frames'):
        for p in sorted(glob.glob(os.path.join(ROOT, folder, '*.gxc.gz'))):
            b = os.path.basename(p)
            if any(b.startswith(s + '_') for s in pre):
                out.append(p)
    return out


def gdir(game):
    import libpaths
    return libpaths.game_dir(game, os.path.join(ROOT, 'games'))


def game_grades(game, keep=False, log=print):
    res = {}
    for c in captures(game):
        n = os.path.basename(c).split('.')[0]
        try:
            res[n] = frame(c)
        except Exception as e:
            res[n] = {'error': str(e)[:200]}
        r = res[n]
        log(f"  {n}: " + (r['error'] if 'error' in r else
            f"grade {r['grade']} - side strips {100 * r['side_filled']:.0f} % drawn (left {100 * r['left_filled']:.0f} %, "
            f"right {100 * r['right_filled']:.0f} %), HUD over the centre {100 * r['hud']:.0f} %"
            + (f", letterbox bars {r['letterbox'][0]} + {r['letterbox'][1]} lines" if any(r.get('letterbox', ())) else '')))
    graded = [r for r in res.values() if 'grade' in r]
    worst = max((r['grade'] for r in graded), default=None)
    out = {'game': game, 'when': time.strftime('%Y-%m-%d %H:%M'), 'grade': worst, 'frames': res}
    if keep and graded:
        p = os.path.join(gdir(game), RESULT)
        json.dump(out, open(p, 'w'), indent=1)
        log(f'kept {p}')
    return out


def main(a):
    if len(a) >= 2 and a[0] == 'frame':
        r = frame(a[1])
        print(json.dumps(r) if '--json' in a else
              f"grade {r['grade']}: side strips {100 * r['side_filled']:.1f} % drawn by 3D "
              f"(left {100 * r['left_filled']:.1f} %, right {100 * r['right_filled']:.1f} %; empty {100 * r['side']['none']:.1f} %, "
              f"only 2D {100 * (r['side']['2d'] + r['side']['hud']):.1f} %), HUD over the centre {100 * r['hud']:.1f} %, "
              f"at the edges {100 * r['hud_side']:.1f} %" + (f"; letterbox bars {r['letterbox'][0]} + {r['letterbox'][1]} lines"
                                                              if any(r['letterbox']) else ''))
        return 0
    if len(a) >= 2 and a[0] == 'game':
        o = game_grades(a[1], keep='--keep' in a)
        print(f"{a[1]}: widescreen grade {o['grade'] or 'none (no captures)'} (the worst frame)")
        return 0
    if len(a) >= 2 and a[0] == 'show':
        p = os.path.join(gdir(a[1]), RESULT)
        print(open(p).read() if os.path.exists(p) else f'no {RESULT} for {a[1]} (widegrade.py game {a[1]} --keep)')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
