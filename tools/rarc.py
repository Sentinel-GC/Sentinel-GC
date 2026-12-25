#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --extract env: -"""






import os
import struct
import sys


def yaz0(d):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import rel
    return rel.yaz0(d)


def members(data):
    ""
    if data[:4] == b'Yaz0':
        data = yaz0(data)
    if data[:4] != b'RARC':
        raise ValueError('not a RARC archive')
    data_off = struct.unpack('>I', data[12:16])[0] + 0x20
    nn, noff, ne, eoff, ssz, soff = struct.unpack('>IIIIII', data[0x20:0x38])
    noff += 0x20; eoff += 0x20; soff += 0x20
    name = lambda o: data[soff + o:data.index(b'\0', soff + o)].decode('latin-1')
    nodes = [struct.unpack('>4sIHHI', data[noff + 16 * i:noff + 16 * i + 16]) for i in range(nn)]
    def walk(ni, prefix):
        _, nmo, _, cnt, first = nodes[ni]
        for k in range(first, first + cnt):
            idx, h, fl_name, doff, size = struct.unpack('>HHIII', data[eoff + 20 * k:eoff + 20 * k + 16])
            flags, nm = fl_name >> 24, name(fl_name & 0xFFFFFF)
            if nm in ('.', '..'):
                continue
            if flags & 0x02:
                yield from walk(doff, prefix + nm + '/')
            else:
                b = data[data_off + doff:data_off + doff + size]
                yield prefix + nm, (yaz0(b) if b[:4] == b'Yaz0' else b)
    yield from walk(0, '')


def rel_members(path):
    ""


    with open(path, 'rb') as f:
        head = f.read(0x40)
        if head[:4] == b'RARC' and len(head) >= 0x38:
            ssz, soff = struct.unpack('>II', head[0x30:0x38])
            f.seek(soff + 0x20)
            if b'.rel' not in f.read(ssz).lower():
                return []
        elif head[:4] == b'Yaz0':
            if 'rel' not in os.path.basename(path).lower():
                return []
        else:
            return []
    return [(p, b) for p, b in members(open(path, 'rb').read()) if p.lower().endswith('.rel')]


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    out = a[a.index('--extract') + 1] if '--extract' in a else None
    for p, b in members(open(a[0], 'rb').read()):
        print(f'{len(b):9d} {p}')
        if out:
            f = os.path.join(out, p)
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, 'wb').write(b)
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
