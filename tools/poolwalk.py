#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json env: -"""











import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, struct, sys

BASE = 0x80000000


def pools(mem):
    ""
    out = []; n = len(mem)
    for a in range(0, n - 0x90 + 1, 4):
        if mem[a + 0x30] != 0x80 + ((a + 0x90) >> 24):
            continue
        st, en, sz = struct.unpack_from('>III', mem, a + 0x30)
        if st != BASE + a + 0x90 or en <= st or en - st != sz or sz < 0x1000 or en > BASE + n:
            continue
        p = {'addr': BASE + a, 'size': sz, 'used_blocks': 0, 'used_bytes': 0, 'free_bytes': 0, 'largest': 0}
        q = struct.unpack_from('>I', mem, a + 0x78)[0]; k = 0
        while k <= sz // 16 and st <= q and q + 16 <= en and not q & 3:
            s, _, nx = struct.unpack_from('>III', mem, q - BASE + 4)
            if s > sz:
                break
            p['free_bytes'] += s; p['largest'] = max(p['largest'], s); q = nx; k += 1
        q = struct.unpack_from('>I', mem, a + 0x80)[0]; k = 0
        while k <= sz // 16 and st <= q and q + 16 <= en and not q & 3:
            if mem[q - BASE:q - BASE + 2] != b'HM':
                break
            s, _, nx = struct.unpack_from('>III', mem, q - BASE + 4)
            p['used_blocks'] += 1; p['used_bytes'] += s; q = nx; k += 1
        if not p['used_blocks']:
            continue
        p['full'] = full(p)
        out.append(p)
    return out


def full(p):
    return p['used_blocks'] >= 64 and p['largest'] < p['size'] // 1024


def main(argv):
    files = [a for a in argv if not a.startswith('--')]
    if not files:
        print(__doc__); return 2
    rc = 0; res = {}
    for f in files:
        try:
            mem = open(f, 'rb').read()
        except OSError as x:
            print(f'poolwalk: cannot read {f} ({x.strerror})'); return 2
        ps = pools(mem); res[f] = ps
        if '--json' not in argv:
            print(f'{f}: {len(ps)} pool(s)')
            for p in ps:
                print(f'  pool {p["addr"]:08x}  {p["size"] / 1048576:6.2f} MB  in use {p["used_bytes"]:>9,} bytes in {p["used_blocks"]:>6,} pieces'
                      f'  free {p["free_bytes"]:>9,}  largest free piece {p["largest"]:>9,}{"   FULL" if p["full"] else ""}')
        rc = max(rc, 1 if any(p['full'] for p in ps) else 0)
    if '--json' in argv:
        print(json.dumps(res, indent=1))
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
