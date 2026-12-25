#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --mb env: -"""








import os
import sys


def split(disc, out, mb):
    n = 0
    lim = mb * 1024 * 1024
    for dp, _, fs in os.walk(disc):
        for f in fs:
            p = os.path.join(dp, f)
            size = os.path.getsize(p)
            if size <= 400 * 1024 * 1024:
                continue
            rel = os.path.relpath(p, disc)
            dst = os.path.join(out, os.path.basename(disc), rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            k = 0
            with open(p, 'rb') as fi:
                while True:
                    b = fi.read(lim)
                    if not b:
                        break
                    with open(f'{dst}.part{k:02d}', 'wb') as fo:
                        fo.write(b)
                    k += 1
            with open(dst + '.sizes', 'w') as fo:
                fo.write(f'{size} {k}\n')
            print(f'split {rel}: {size} bytes -> {k} pieces')
            n += 1
    print(f'done: {n} big file(s) split into {out}' if n else 'no file over 400 MB - nothing to split')


def join(parts, dest):
    import clierr
    clierr.need(parts)
    n = 0
    for dp, _, fs in os.walk(parts):
        for f in fs:
            if not f.endswith('.sizes'):
                continue
            base = os.path.join(dp, f[:-6])
            size, k = map(int, open(os.path.join(dp, f)).read().split())
            rel = os.path.relpath(base, parts)
            out = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, 'wb') as fo:
                for i in range(k):
                    fo.write(open(f'{base}.part{i:02d}', 'rb').read())
            got = os.path.getsize(out)
            print(f'joined {rel}: {got} bytes' + ('' if got == size else f'  SIZE MISMATCH (want {size})'))
            n += 1
    print(f'{n} file(s) joined into {dest}')
    if not n:
        sys.exit('splitbig join: no .sizes lists found - is this the staged parts folder?')


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'join':
        if len(a) < 3:
            print(__doc__); return 2
        join(a[1], a[2]); return 0
    mb = int(a[a.index('--mb') + 1]) if '--mb' in a else 380
    rest = [x for x in a if not x.startswith('--') and x != str(mb)]
    disc = rest[0]
    import clierr
    clierr.need(disc)
    out = rest[1] if len(rest) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(disc))), 'support', 'parts')
    split(disc, out, mb)
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
