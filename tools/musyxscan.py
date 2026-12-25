#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""
















import os
import re
import sys

if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)


def _s16(x):
    return x - 0x10000 if x & 0x8000 else x


_RA_XO = {444, 28, 60, 316, 24, 536, 792, 824, 26, 954, 922, 412, 476, 124}
_ST_XO = {151, 215, 247, 183, 407, 439, 150, 662, 918, 964, 662, 727, 759, 695, 663, 983, 86, 54, 278, 1014, 470, 758}


def _writes(x):
    ""
    op = x >> 26
    if op in (7, 12, 13, 14, 15, 32, 33, 34, 35, 40, 41, 42, 43, 46):
        return (x >> 21) & 31
    if op in (20, 21, 23, 24, 25, 26, 27, 28, 29):
        return (x >> 16) & 31
    if op == 31:
        xo = (x >> 1) & 0x3FF
        if xo in _ST_XO or xo in (0, 32, 4, 19, 83, 144, 146, 210, 242, 467, 595, 659):
            return (x >> 21) & 31 if xo in (19, 83, 595, 659) else None
        return (x >> 16) & 31 if xo in _RA_XO else (x >> 21) & 31
    return None


def scan(words):
    ""

    found = {}
    for a, w in words.items():
        if w >> 26 != 38:
            continue
        rv, f = (w >> 16) & 31, w & 0xFFFF
        if not 0x100 <= f <= 0x180:
            continue
        add_at = None
        for k in range(1, 161):
            x = words.get(a - 4 * k)
            if x is None:
                break
            if x >> 26 == 31 and (x >> 1) & 0x3FF == 266 and (x >> 21) & 31 == rv:
                add_at = a - 4 * k; ra, rb = (x >> 16) & 31, (x >> 11) & 31; break
            if _writes(x) == rv:
                break
        if add_at is None:
            continue
        d = z = None
        for k in range(1, 9):
            x = words.get(add_at - 4 * k)
            if x is None:
                break
            rt = (x >> 21) & 31
            if x >> 26 == 32 and (x >> 16) & 31 == 13 and rt in (ra, rb):
                d = _s16(x & 0xFFFF)
            elif x >> 26 == 7 and rt in (ra, rb) and 0x300 <= (x & 0xFFFF) <= 0x600:
                z = x & 0xFFFF
        if d is not None and z is not None:
            found.setdefault((d, z, f), []).append(a)

    pairs = {k: v for k, v in found.items() if any(0 < b - a <= 0x100 for a in v for b in v)}
    best = max(pairs.items(), key=lambda kv: len(kv[1]), default=None)
    if not best:
        return None
    (d, z, f), at = best
    return {'sv_r13': d, 'sv_size': z, 'fx_off': f, 'at': sorted(at)}


def words_from_src(src):
    ""
    out = {}
    for fn in os.listdir(src):
        if fn.startswith('code_') and fn.endswith('.c'):
            for m in re.finditer(r'/\* ([0-9a-f]{8}) ([0-9a-f]{8}) \*/', open(os.path.join(src, fn), errors='replace').read()):
                out[int(m.group(1), 16)] = int(m.group(2), 16)
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__); return 2
    r = scan(words_from_src(sys.argv[1]))
    print(f'musyxscan: {r}' if r else 'musyxscan: no MusyX voice flag found')
    return 0


if __name__ == '__main__':
    sys.exit(main())
