#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --scale env: -"""






import json
import struct
import sys
import zlib

W, H = 96, 32


def rgb5a3(v):
    if v & 0x8000:
        r, g, b = (v >> 10) & 31, (v >> 5) & 31, v & 31
        return (r << 3 | r >> 2, g << 3 | g >> 2, b << 3 | b >> 2, 255)
    a, r, g, b = (v >> 12) & 7, (v >> 8) & 15, (v >> 4) & 15, v & 15
    return (r * 17, g * 17, b * 17, a << 5 | a << 2 | a >> 1)


def decode(data):
    if data[:3] != b'BNR':
        raise ValueError('not a GameCube banner (no BNR magic)')
    px = [[(0, 0, 0, 0)] * W for _ in range(H)]
    o = 0x20
    for ty in range(0, H, 4):
        for tx in range(0, W, 4):
            for y in range(4):
                for x in range(4):
                    px[ty + y][tx + x] = rgb5a3(struct.unpack_from('>H', data, o)[0])
                    o += 2
    enc = 'cp1252'

    def s(off, n):
        return data[off:off + n].split(b'\0')[0].decode(enc, errors='replace').strip()
    names = {'short_name': s(0x1820, 0x20), 'maker': s(0x1840, 0x20), 'long_name': s(0x1860, 0x40),
             'long_maker': s(0x18A0, 0x40), 'desc': s(0x18E0, 0x80).replace('\n', ' ')}
    return px, names


def write_png(path, px, scale=1):
    h, w = len(px) * scale, len(px[0]) * scale
    raw = bytearray()
    for row in px:
        line = bytearray(b'\0')
        for p in row:
            line += bytes(p) * scale
        raw += bytes(line) * scale
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b'')
    open(path, 'wb').write(png)


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(2)
    scale = int(a[a.index('--scale') + 1]) if '--scale' in a else 1
    px, names = decode(open(a[0], 'rb').read())
    write_png(a[1], px, scale)
    print(json.dumps(names))


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    clierr.run(main)
