#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --mb --out env: -"""







import os
import sys


def split(path, out, mb=100):
    lim = mb * 1024 * 1024
    size = os.path.getsize(path)
    os.makedirs(out, exist_ok=True)
    dst = os.path.join(out, os.path.basename(path))
    k = 0
    with open(path, 'rb') as fi:
        while True:
            b = fi.read(lim)
            if not b:
                break
            with open(f'{dst}.part{k:02d}', 'wb') as fo:
                fo.write(b)
            k += 1
            print(f'piece {k}: {len(b)} bytes')
    with open(dst + '.sizes', 'w') as fo:
        fo.write(f'{size} {k}\n')
    print(f'done: {os.path.basename(path)} ({size} bytes) -> {k} piece(s) in {out}')
    return k


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 2
    out = a[a.index('--out') + 1] if '--out' in a else None
    mb = int(a[a.index('--mb') + 1]) if '--mb' in a else 100
    rest = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in ('--out', '--mb'))]
    if not rest or not os.path.isfile(rest[0]):
        print('Drag the big file onto "Split A File For the developer.bat" (one file, not a folder).'); return 2

    out = out or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'support', 'parts')
    split(rest[0], out, mb)
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
