"""Part of Sentinel GC (see README.md). usage: options:  env: -"""









import os
import struct
import sys
import zlib

SIZE = 128
MAGIC = b'SDI1'


def png_rgba(data):
    ""
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    p, w = 8, 0
    idat, plte, trns = [], b'', b''
    while p + 8 <= len(data):
        n, typ = struct.unpack('>I4s', data[p:p + 8])
        body = data[p + 8:p + 8 + n]
        p += 12 + n
        if typ == b'IHDR':
            w, h, depth, ct, _, _, il = struct.unpack('>IIBBBBB', body)
            if depth != 8 or il or ct not in (0, 2, 3, 4, 6):
                return None
        elif typ == b'PLTE':
            plte = body
        elif typ == b'tRNS':
            trns = body
        elif typ == b'IDAT':
            idat.append(body)
        elif typ == b'IEND':
            break
    if not w or not idat or w * h > 4096 * 4096:
        return None
    try:
        raw = zlib.decompress(b''.join(idat))
    except zlib.error:
        return None
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
    stride = w * bpp
    if len(raw) < h * (stride + 1):
        return None
    out = bytearray(w * h * 4)
    prev = bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif f == 3:
            for i in range(stride):
                line[i] = (line[i] + ((line[i - bpp] if i >= bpp else 0) + prev[i]) // 2) & 255
        elif f == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif f != 0:
            return None
        o = y * w * 4
        for x in range(w):
            if ct == 6:
                px = line[4 * x:4 * x + 4]
            elif ct == 2:
                px = line[3 * x:3 * x + 3] + b'\xff'
            elif ct == 0:
                px = bytes((line[x],) * 3) + b'\xff'
            elif ct == 4:
                px = bytes((line[2 * x],) * 3) + bytes((line[2 * x + 1],))
            else:
                i = line[x]
                px = plte[3 * i:3 * i + 3] + bytes((trns[i] if i < len(trns) else 255,))
            out[o + 4 * x:o + 4 * x + 4] = px
        prev = line
    return w, h, bytes(out)


def icon(w, h, rgba, size=SIZE):
    ""
    out = bytearray(size * size * 4)
    r0 = size / 2.0
    for y in range(size):
        y0, y1 = y * h // size, max(y * h // size + 1, (y + 1) * h // size)
        for x in range(size):
            dx, dy = x + 0.5 - r0, y + 0.5 - r0
            if dx * dx + dy * dy > r0 * r0:
                continue
            x0, x1 = x * w // size, max(x * w // size + 1, (x + 1) * w // size)
            s = [0, 0, 0, 0]
            n = 0
            for yy in range(y0, y1, max(1, (y1 - y0) // 4)):
                for xx in range(x0, x1, max(1, (x1 - x0) // 4)):
                    q = 4 * (yy * w + xx)
                    for k in range(4):
                        s[k] += rgba[q + k]
                    n += 1
            o = 4 * (y * size + x)
            out[o:o + 4] = bytes(v // max(n, 1) for v in s)
    return bytes(out)


def make(png_path, out_path):
    ""
    try:
        img = png_rgba(open(png_path, 'rb').read())
    except OSError:
        img = None
    if not img:
        try:
            os.remove(out_path)
        except OSError:
            pass
        return False
    data = MAGIC + struct.pack('<HH', SIZE, SIZE) + icon(*img)
    tmp = out_path + '.tmp'
    open(tmp, 'wb').write(data)
    os.replace(tmp, out_path)
    return True


def main():
    a = sys.argv[1:]
    if len(a) != 3 or a[0] != 'make':
        print(__doc__); return 2
    ok = make(a[1], a[2])
    print(f'discicon: {"wrote " + a[2] if ok else "no usable disc picture - the game shows the generic disc"}')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
