#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --level --tolerance env: -"""


















import glob
import json
import os
import subprocess
import sys
import re
import time

from PIL import Image, ImageChops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPLAY = os.environ.get('GXREPLAY') or os.path.join(ROOT, 'build', 'gxreplay')


DIRTY = re.compile(r'\[render\] GARBAGE|\[unimpl\]|\[gx\] DROPPED|\[gx\] DESYNC')


def render(gxc, out, env=None):
    t = time.time()
    r = subprocess.run([REPLAY, gxc, out], capture_output=True, text=True,
                       env=dict(os.environ, **env) if env else None)
    dt = time.time() - t
    global LAST_OUT
    LAST_OUT = r.stdout + r.stderr
    if r.returncode != 0 or not os.path.exists(out):
        raise SystemExit(f'gxreplay failed on {gxc}:\n{r.stderr[-2000:]}')
    stats = [l for l in r.stderr.splitlines() if l.startswith('[render]') and 'GARBAGE' not in l]
    return dt, (stats[-1] if stats else ''), dirt(r.stderr, out)


KNOWN_GAPS = os.path.join(ROOT, 'refs', 'frames', 'known_gaps.json')


def known_gaps():
    ""



    try:
        return json.load(open(KNOWN_GAPS))
    except (OSError, ValueError):
        return {}


def dirt(log, png):
    ""

    name = os.path.basename(png).split('.')[0]
    allowed = known_gaps().get(name, {})
    keys = set(re.findall(r'^\[unimpl\] ([^:]+):', log, re.M))
    log = '\n'.join(l for l in log.splitlines() if not (l.startswith('[unimpl] ') and l[9:].split(':')[0] in allowed))
    why = sorted({m.group(0) for m in DIRTY.finditer(log)})
    for k in allowed:
        if k not in keys:
            print(f'[GAP?] {name}: known gap "{k}" is no longer reported - implemented? look at the frame, re-save the '
                  f'reference and remove it from refs/frames/known_gaps.json')
        else:
            print(f'[GAP ] {name}: drawn without "{k}" (refs/frames/known_gaps.json: {allowed[k][:90]})')
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    from bughunt import chroma_noise, NOISE_LIMIT
    cn = chroma_noise(png)
    if cn is not None and cn > NOISE_LIMIT:
        why.append(f'coloured static (chroma noise {cn:.1f})')
    return why


def diffstat(a_png, b_png, level):
    a = Image.open(a_png).convert('RGB')
    b = Image.open(b_png).convert('RGB')
    r, g, bl = ImageChops.difference(a, b).split()
    hist = ImageChops.lighter(ImageChops.lighter(r, g), bl).histogram()
    n = sum(hist[level + 1:])
    maxd = max(i for i, c in enumerate(hist) if c) if any(hist[1:]) else 0
    return n, maxd


LAST_OUT = ''


XFORM_KNOWN = os.path.join(ROOT, 'refs', 'frames', 'xform_known.json')


def xform_allow(name, check, n, maxd):
    ""


    try:
        k = json.load(open(XFORM_KNOWN)).get(name, {}).get(check)
    except (OSError, ValueError):
        k = None
    if k and n <= k['pixels'] and maxd <= k['max']:
        print(f'[KNOWN] {name}: {check}: {n} pixels (max {maxd}) within the measured {k["pixels"]} (max {k["max"]}): {k["why"][:120]}')
        return True
    return False


def xform(d, level, tol):
    ""


    if not os.path.exists(REPLAY):
        subprocess.run(['make', '-s', '-C', ROOT, 'gxreplay'], check=True)
    caps = sorted(glob.glob(os.path.join(d, '*.gxc')) + glob.glob(os.path.join(d, '*.gxc.gz')))
    bad = 0
    for gxc in caps:
        base = gxc[:-7] if gxc.endswith('.gz') else gxc[:-4]
        render(gxc, base + '.xf0.new.png', {'GPU': '1', 'GPU_XFORM': '0'})
        render(gxc, base + '.xf1.new.png', {'GPU': '1', 'GPU_XFORM': '1'})
        n, maxd = diffstat(base + '.xf0.new.png', base + '.xf1.new.png', level)
        ok = n <= tol or xform_allow(os.path.basename(base), 'xform', n, maxd)
        bad += not ok
        print(f'[{"PASS" if ok else "FAIL"}] {os.path.basename(base)}: GPU transform vs CPU transform: {n} pixels differ '
              f'by more than {level} (max {maxd})')

        render(gxc, base + '.xf0.new.png', {'GPU': '1', 'GPU_COPIES': '0'})
        n, maxd = diffstat(base + '.xf0.new.png', base + '.xf1.new.png', 0)
        ok = n <= tol or xform_allow(os.path.basename(base), 'copies', n, maxd)
        bad += not ok
        print(f'[{"PASS" if ok else "FAIL"}] {os.path.basename(base)}: GPU-side EFB copies vs RAM copies: {n} pixels differ '
              f'(exact, max {maxd})')



        render(gxc, base + '.xf0.new.png', {'GPU': '1', 'STATE_FASTPATH': '0', 'FUSED_DECODE': '0'})
        n, maxd = diffstat(base + '.xf0.new.png', base + '.xf1.new.png', 0)
        ok = n <= tol
        bad += not ok
        print(f'[{"PASS" if ok else "FAIL"}] {os.path.basename(base)}: fast paths vs reference path: {n} pixels differ '
              f'(exact, max {maxd})')


        render(gxc, base + '.xf0.new.png', {'GPU': '1', 'VIA_PIPE': '1'})
        pe = 'PE sync PASS' in LAST_OUT and 'GX thread on' in LAST_OUT
        n, maxd = diffstat(base + '.xf0.new.png', base + '.xf1.new.png', 0)
        ok = n <= tol and pe
        bad += not ok
        print(f'[{"PASS" if ok else "FAIL"}] {os.path.basename(base)}: GX thread (pipe) vs direct parse: {n} pixels differ '
              f'(exact, max {maxd}){"" if pe else ", DRAW-DONE DID NOT WAIT FOR THE GX THREAD"}')

        render(gxc, base + '.xf0.new.png', {'GPU': '1', 'GPU_XFORM': '0', 'XF_FUZZ': '1'})
        render(gxc, base + '.xf1.new.png', {'GPU': '1', 'GPU_XFORM': '1', 'XF_FUZZ': '1'})
        n, maxd = diffstat(base + '.xf0.new.png', base + '.xf1.new.png', level)
        ok = n <= tol or xform_allow(os.path.basename(base), 'fuzz', n, maxd)
        bad += not ok
        print(f'[{"PASS" if ok else "FAIL"}] {os.path.basename(base)}: same with lights 4-7 (XF_FUZZ): {n} pixels differ '
              f'by more than {level} (max {maxd})')
    print('rendercheck xform:', 'PASS' if not bad else f'FAIL ({bad} frames)')
    return 1 if bad else 0


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    tol = 0
    level = 0
    for a in sys.argv[1:]:
        if a.startswith('--level='):
            level = int(a.split('=', 1)[1])
        if a.startswith('--tolerance='):
            tol = int(a.split('=', 1)[1])
    if len(args) == 2 and args[0] == 'xform':
        sys.exit(xform(args[1], level or 4, tol))
    if len(args) != 2 or args[0] not in ('save', 'check'):
        print(__doc__)
        sys.exit(2)
    mode, d = args
    if not os.path.exists(REPLAY):
        subprocess.run(['make', '-s', '-C', ROOT, 'gxreplay'], check=True)
    caps = sorted(glob.glob(os.path.join(d, '*.gxc')) + glob.glob(os.path.join(d, '*.gxc.gz')))
    if not caps:
        sys.exit(f'no .gxc captures in {d}')
    bad = 0
    for gxc in caps:
        base = gxc[:-7] if gxc.endswith('.gz') else gxc[:-4]
        if mode == 'save':
            dt, st, why = render(gxc, base + '.ref.png')
            if why and '--accept-dirty' not in sys.argv:
                os.remove(base + '.ref.png')
                print(f'REFUSED {os.path.basename(base)}: the frame shows {", ".join(why)} - a reference must be correct, '
                      f'not just current. Fix the bug or recapture (--accept-dirty overrides, with a note in 02).')
                bad += 1
                continue
            print(f'saved {os.path.basename(base)}.ref.png  {dt:.2f}s  {st}')
            continue
        dt, st, why = render(gxc, base + '.new.png')
        if why:
            print(f'[DIRTY] {os.path.basename(base)}: {", ".join(why)} (a reference frame must pass the bug detectors)')
            bad += 1
            continue
        ref = base + '.ref.png'
        if not os.path.exists(ref):
            print(f'[NEW ] {os.path.basename(base)}: no reference (run save)')
            continue
        a = Image.open(ref).convert('RGB')
        b = Image.open(base + '.new.png').convert('RGB')
        dch = ImageChops.difference(a, b)
        r, g, bl = dch.split()
        dmax = ImageChops.lighter(ImageChops.lighter(r, g), bl)
        hist = dmax.histogram()
        n = sum(hist[level + 1:])
        maxd = max(i for i, c in enumerate(hist) if c) if any(hist[1:]) else 0
        mean = sum(i * c for i, c in enumerate(hist)) / max(1, a.width * a.height)
        diff = dmax.point(lambda v: 255 if v > level else 0)
        ok = n <= tol
        bad += not ok
        print(f'[{"PASS" if ok else "FAIL"}] {os.path.basename(base)}: {n} pixels differ'
              f'{" by more than " + str(level) if level else ""} (max {maxd}, mean {mean:.2f})'
              f'{" bbox " + str(diff.getbbox()) if n else ""}  {dt:.2f}s  {st}')
    print('rendercheck:', 'PASS' if not bad else f'FAIL ({bad} frames)')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
