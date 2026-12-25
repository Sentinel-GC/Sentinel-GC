#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --callers --refs env: -"""










import bisect
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FN = re.compile(r'^void f_([0-9a-f]{8})\(Ctx', re.M)
INS = re.compile(r'/\* ([0-9a-f]{8}) [0-9a-f]{8} \*/ ([^\n]*)')


def load(game):
    src = os.path.join(ROOT, 'games', game, 'src')
    files = sorted(glob.glob(os.path.join(src, '**', 'code_*.c'), recursive=True))
    if not files:
        sys.exit(f'whereis: no {src}/code_*.c (port the game first: gcport.py port <import> --name {game})')
    starts, where = [], {}
    texts = {}
    for f in files:
        t = open(f, errors='replace').read()
        texts[f] = t
        for m in FN.finditer(t):
            a = int(m.group(1), 16)
            starts.append(a)
            where[a] = (f, t.count('\n', 0, m.start()) + 1)
    starts.sort()
    return starts, where, texts


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); return 2
    starts, where, texts = load(a[0])
    fn = lambda x: starts[bisect.bisect_right(starts, x) - 1] if starts and x >= starts[0] else None
    if a[1] == '--callers':
        target = 'f_%08x(c)' % int(a[2], 16)
        for f, t in texts.items():
            for m in INS.finditer(t):
                if target in m.group(2):
                    s = int(m.group(1), 16)
                    print(f'  {m.group(1)} in f_{fn(s):08x}   {m.group(2)[:90]}')
        return 0
    if a[1] == '--refs':
        v = int(a[2], 16)
        pats = {f'0x{v:08x}u', f'0x{v & 0xFFFF:08x}u', f'0x{(v & 0xFFFF) | 0xFFFF0000:08x}u'}
        for f, t in texts.items():
            for m in INS.finditer(t):
                if any(p in m.group(2) for p in pats):
                    s = int(m.group(1), 16)
                    print(f'  {m.group(1)} in f_{fn(s):08x}   {m.group(2)[:90]}')
        print('  (low-half matches include unrelated uses of the same 16-bit number: check the lis/addis before it)')
        return 0
    for x in a[1:]:
        v = int(x, 16)
        s = fn(v)
        if s is None:
            print(f'{v:08x}: below the first function'); continue
        f, line = where[s]
        print(f'{v:08x}: in f_{s:08x} (+0x{v - s:x})   {os.path.relpath(f, ROOT)}:{line}')
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
