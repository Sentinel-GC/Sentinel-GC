#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --thresh env: -"""















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def draws(gxc):
    ""
    exe = os.path.join(ROOT, 'build', 'gxreplay')
    r = subprocess.run([exe, gxc, os.devnull], capture_output=True, text=True, timeout=600,
                       stdin=subprocess.DEVNULL)
    m = re.search(r'\[replay\] FIFO draws: (\d+)', r.stderr or '')
    if not m:
        raise RuntimeError('the replay did not count its draws (build/gxreplay older than v2.02c C4? make -s gxreplay)')
    return int(m.group(1))


def pair(gxc, n, out, draw=None):
    ""
    import dolphinframe
    draw = draw or dolphinframe
    os.makedirs(out, exist_ok=True)
    s, d = os.path.join(out, f'n{n}.sentinel.png'), os.path.join(out, f'n{n}.dolphin.png')
    draw.sentinel_draw(gxc, s, env_add={'DRAW_LIMIT': str(n)})
    draw.dolphin_draw(gxc, d, env_add={'FIFO_OBJ_END': str(n - 1)}, log=lambda *a: None)
    c = draw.compare(s, d, os.path.join(out, f'n{n}.marked.png'), lines=draw.picture_lines(gxc))
    return {'n': n, 'differ': round(c['differ'], 5), 'sentinel': s, 'dolphin': d}


def find(gxc, out, thresh=0.005, total=None, at=None, log=print):
    ""
    total = total or draws(gxc)
    at = at or (lambda n: pair(gxc, n, out))
    seen = {}

    def get(n):
        if n not in seen:
            seen[n] = at(n)
            log(f'drawstep: first {n} of {total} draws -> {seen[n]["differ"]:.2%} of the picture differs')
        return seen[n]
    res = {'frame': os.path.basename(gxc), 'draws': total, 'thresh': thresh}
    if get(total)['differ'] <= thresh:
        res.update(first=None, why='the whole frame is drawn alike')
    elif get(1)['differ'] > thresh:
        res.update(first=1, why='the first draw already differs (or what every draw shares: the clear, the copy)')
    else:
        lo, hi = 1, total
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if get(mid)['differ'] > thresh:
                hi = mid
            else:
                lo = mid
        res.update(first=hi, before=seen[lo], at_first=seen[hi],
                   why=f'draw {hi} is the first that makes the pictures differ ({seen[lo]["differ"]:.2%} -> {seen[hi]["differ"]:.2%})')
    res['tried'] = sorted(seen)
    json.dump(res, open(os.path.join(out, 'drawstep.json'), 'w'), indent=1, default=str)
    log('drawstep: ' + res['why'])
    return res


def main(a):
    if len(a) >= 3 and a[0] == 'find':
        t = float(a[a.index('--thresh') + 1]) if '--thresh' in a else 0.005
        find(a[1], a[2], thresh=t)
        return 0
    if len(a) == 4 and a[0] == 'at':
        r = pair(a[1], int(a[2]), a[3])
        print(f'drawstep: first {r["n"]} draws: {r["differ"]:.2%} of the picture differs ({r["sentinel"]}, {r["dolphin"]})')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
