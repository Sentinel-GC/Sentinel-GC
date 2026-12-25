#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --sys env: -"""








import os
import re
import sys
import zlib


def crc(path):
    c = 0
    with open(path, 'rb') as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                return c & 0xFFFFFFFF
            c = zlib.crc32(b, c)


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(2)
    man, folder = a[0], a[1]
    sysdir = a[a.index('--sys') + 1] if '--sys' in a else None
    head, entries = '', []
    for l in open(man, errors='replace'):
        if l.startswith('#'):
            head = l.strip()
            continue
        m = re.match(r'^([0-9a-f]{8}) +(\d+) (.*)$', l.rstrip('\r\n'))
        if m:
            entries.append((m.group(1), int(m.group(2)), m.group(3)))
    print(head)
    match, diff, missing, problems, seen = 0, 0, 0, [], set()
    for c, s, p in entries:
        if p.startswith('files/'):
            q = os.path.join(folder, p[6:])
        elif p.startswith('sys/') and sysdir:
            q = os.path.join(sysdir, p[4:])
        else:
            continue
        seen.add(os.path.normpath(q))
        if not os.path.exists(q):
            missing += 1; problems.append(f'MISSING   {p} ({s} bytes)')
        elif os.path.getsize(q) != s or f'{crc(q):08x}' != c:
            diff += 1; problems.append(f'DIFFERENT {p}: disc {s} bytes crc {c}, folder {os.path.getsize(q)} bytes crc {crc(q):08x}')
        else:
            match += 1
    extra = [os.path.relpath(os.path.join(dp, f), folder) for dp, _, fs in os.walk(folder) for f in fs
             if os.path.normpath(os.path.join(dp, f)) not in seen]
    for p in problems[:20]:
        print(p)
    print(f'manifestcmp: {match} match, {diff} different, {missing} missing, {len(extra)} extra in the folder'
          + (f' (e.g. {", ".join(extra[:3])})' if extra else ''))
    sys.exit(1 if diff or missing else 0)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
