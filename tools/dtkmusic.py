#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""











import json
import os
import struct
import sys

RATE = 48000
FRAME = 32


def _looks_dtk(b):
    ""
    n = len(b) // FRAME
    if n < 16:
        return False
    good = 0
    for i in range(n):
        f = b[i * FRAME:i * FRAME + 4]
        good += f[0] == f[2] and f[1] == f[3] and f[0] >> 4 < 4 and f[1] >> 4 < 4 and f[0] & 15 <= 12 and f[1] & 15 <= 12
    return good >= n * 0.98 and any(b[4:FRAME * 16])


def _zsnd_entries(path):
    ""
    try:
        with open(path, 'rb') as f:
            h = f.read(0x48)
            if len(h) < 0x48 or h[:8] != b'ZSNDGCUB':
                return []
            n, body = struct.unpack('>II', h[0x20:0x28])
            if not 0 < n <= 200:
                return []
            f.seek(body)
            t = f.read(8 * n)
            size = os.path.getsize(path)
            out = []
            for i in range(n):
                o, s = struct.unpack('>II', t[8 * i:8 * i + 8])
                if o + s > size or s < FRAME * 64:
                    return []
                f.seek(o)
                if not _looks_dtk(f.read(FRAME * 256)):
                    return []
                out.append((o, s))
            return out
    except (OSError, struct.error):
        return []


def playlist(files):
    ""
    out = []
    for dp, dn, fn in os.walk(files):
        if dp[len(files):].count(os.sep) > 4:
            dn[:] = []; continue
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, files)
            low = f.lower()
            if low.endswith(('.adp', '.dtk')):
                try:
                    size = os.path.getsize(p)
                    with open(p, 'rb') as h:
                        ok = _looks_dtk(h.read(FRAME * 256))
                except OSError:
                    continue
                if ok and size >= FRAME * 1024:
                    out.append({'file': rel, 'offset': 0, 'size': size - size % FRAME,
                                'title': os.path.splitext(f)[0], 'artist': '', 'secs': secs(size)})
            elif low.endswith('.zsd'):
                ents = _zsnd_entries(p)
                for i, (o, s) in enumerate(ents):
                    out.append({'file': rel, 'offset': o, 'size': s, 'title': f'Track {i + 1}', 'artist': '', 'secs': secs(s)})
    return out


def secs(size):
    return round(size // FRAME * 28 / RATE, 1)


def pcm_chunks(path, offset, size, chunk_frames=1024):
    ""
    import array
    st = [0, 0, 0, 0]
    with open(path, 'rb') as f:
        f.seek(offset)
        left = size - size % FRAME
        while left > 0:
            b = f.read(min(left, FRAME * chunk_frames))
            if len(b) < FRAME:
                break
            left -= len(b)
            n = len(b) // FRAME
            a = array.array('h', bytes(n * 112))
            k = 0
            h1l, h2l, h1r, h2r = st
            for fi in range(n):
                base = fi * FRAME
                ql, qr = b[base], b[base + 1]
                fl, sl, fr, sr = ql >> 4, ql & 15, qr >> 4, qr & 15
                for i in range(base + 4, base + FRAME):
                    v = b[i]

                    x = v & 15
                    x = ((x - 16 if x > 7 else x) << 12) >> sl << 6
                    if fl == 1:
                        hh = (h1l * 0x3c + 0x20) >> 6
                    elif fl == 2:
                        hh = (h1l * 0x73 - h2l * 0x34 + 0x20) >> 6
                    elif fl == 3:
                        hh = (h1l * 0x62 - h2l * 0x37 + 0x20) >> 6
                    else:
                        hh = 0
                    hh = 0x1fffff if hh > 0x1fffff else -0x200000 if hh < -0x200000 else hh
                    x += hh; h2l = h1l; h1l = x; x >>= 6
                    a[k] = 32767 if x > 32767 else -32768 if x < -32768 else x

                    y = v >> 4
                    y = ((y - 16 if y > 7 else y) << 12) >> sr << 6
                    if fr == 1:
                        hh = (h1r * 0x3c + 0x20) >> 6
                    elif fr == 2:
                        hh = (h1r * 0x73 - h2r * 0x34 + 0x20) >> 6
                    elif fr == 3:
                        hh = (h1r * 0x62 - h2r * 0x37 + 0x20) >> 6
                    else:
                        hh = 0
                    hh = 0x1fffff if hh > 0x1fffff else -0x200000 if hh < -0x200000 else hh
                    y += hh; h2r = h1r; h1r = y; y >>= 6
                    a[k + 1] = 32767 if y > 32767 else -32768 if y < -32768 else y
                    k += 2
            st = [h1l, h2l, h1r, h2r]
            if sys.byteorder != 'little':
                a.byteswap()
            yield a.tobytes()


def pcm_from(path, offset, size, start_frame):
    ""

    blk = min(start_frame // 28, max(0, size // FRAME - 1))
    return blk * 28, pcm_chunks(path, offset + blk * FRAME, size - blk * FRAME)


def frames(t):
    return t['size'] // FRAME * 28


def wav_stream(path, offset, size, rate=RATE):
    ""
    import eamusic
    nfr = size // FRAME * 28
    total = 44 + nfr * 4

    def gen():
        yield eamusic.wav_header(2, rate, nfr)
        left = total - 44
        for chunk in pcm_chunks(path, offset, size):
            if left <= 0:
                break
            chunk = chunk[:left]; left -= len(chunk)
            yield chunk
        if left > 0:
            yield b'\0' * left
    return total, gen()


def main(a):
    if len(a) >= 2 and a[0] == 'playlist':
        p = playlist(a[1])
        print(json.dumps(p, indent=1))
        return 0 if p else 1
    if len(a) >= 4 and a[0] == 'decode':
        p = playlist(a[1])
        t = p[int(a[2])]
        lim = int(float(a[4]) * RATE) * 4 if len(a) > 4 else None
        import eamusic
        with open(a[3], 'wb') as o:
            data = b''
            for c in pcm_chunks(os.path.join(a[1], t['file']), t['offset'], t['size']):
                data += c
                if lim and len(data) >= lim:
                    data = data[:lim]; break
            o.write(eamusic.wav_header(2, RATE, len(data) // 4) + data)
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
