#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --selftest env: -"""








import ctypes
import os
import struct
import subprocess
import sys

try:
    import numpy as np
except ImportError:
    np = None

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
BLOCK = {0: (8, 8, 4), 1: (8, 4, 8), 2: (8, 4, 8), 3: (4, 4, 16), 4: (4, 4, 16), 5: (4, 4, 16), 6: (4, 4, 32),
         8: (8, 8, 4), 9: (8, 4, 8), 10: (4, 4, 16), 14: (8, 8, 4)}


def tex_bytes(w, h, fmt):
    bw, bh, bpp = BLOCK[fmt]
    return ((w + bw - 1) // bw) * ((h + bh - 1) // bh) * (bw * bh * bpp // 8)


_xx = None


def _lib():
    global _xx
    if _xx is not None:
        return _xx
    src = open(os.path.join(ROOT, 'runtime', 'hdtex.c')).read()
    a = src.index('#define P1 0x9E3779B185EBCA87ull'); b = src.index('u64 hd_xxh64('); e = src.index('\n}\n', b) + 3
    d = os.path.join(ROOT, 'build'); os.makedirs(d, exist_ok=True)
    c = os.path.join(d, 'gxtex_xx.c'); so = os.path.join(d, 'gxtex_xx' + ('.dll' if sys.platform.startswith('win') else '.so'))
    try:
        text = ('#include <stdint.h>\n#include <string.h>\n#include <stddef.h>\ntypedef uint8_t u8; typedef uint32_t u32; '
                'typedef uint64_t u64;\n' + ('__declspec(dllexport) ' if sys.platform.startswith('win') else '').join(['', src[a:e]]) + '\n')
        try:
            same = open(c).read() == text
        except OSError:
            same = False

        if not os.path.exists(so) or not same:
            open(c, 'w').write(text)
            cc = os.environ.get('CC') or 'cc'
            subprocess.run([cc, '-O2', '-shared', '-fPIC', '-o', so, c], check=True, capture_output=True)
        lib = ctypes.CDLL(so); lib.hd_xxh64.restype = ctypes.c_uint64
        lib.hd_xxh64.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint64]
        _xx = lambda b: lib.hd_xxh64(bytes(b), len(b), 0)
    except Exception:
        _xx = _xxh64_py
    return _xx


def _xxh64_py(data):
    P1, P2, P3, P4, P5, M = 0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5, (1 << 64) - 1
    rotl = lambda x, r: ((x << r) | (x >> (64 - r))) & M
    def rnd(acc, inp):
        return (rotl((acc + inp * P2) & M, 31) * P1) & M
    def merge(acc, v):
        return ((acc ^ rnd(0, v)) * P1 + P4) & M
    n, p = len(data), 0
    if n >= 32:
        v = [(P1 + P2) & M, P2, 0, (-P1) & M]
        while p + 32 <= n:
            for i in range(4):
                v[i] = rnd(v[i], struct.unpack_from('<Q', data, p + 8 * i)[0])
            p += 32
        h = (rotl(v[0], 1) + rotl(v[1], 7) + rotl(v[2], 12) + rotl(v[3], 18)) & M
        for x in v:
            h = merge(h, x)
    else:
        h = P5
    h = (h + n) & M
    while p + 8 <= n:
        h = (rotl(h ^ rnd(0, struct.unpack_from('<Q', data, p)[0]), 27) * P1 + P4) & M; p += 8
    if p + 4 <= n:
        h = (rotl(h ^ (struct.unpack_from('<I', data, p)[0] * P1 & M), 23) * P2 + P3) & M; p += 4
    while p < n:
        h = (rotl(h ^ (data[p] * P5 & M), 11) * P1) & M; p += 1
    h ^= h >> 33; h = h * P2 & M; h ^= h >> 29; h = h * P3 & M; h ^= h >> 32
    return h


CAPTURE = None



def xxh64(b):
    h = _lib()(b)
    if CAPTURE is not None and len(CAPTURE) < 20000:
        CAPTURE[h] = bytes(b)
    return h


def tlut_hash(tex, fmt, pal):
    ""
    if np is None:
        if fmt == 8:
            idx = [b >> 4 for b in tex] + [b & 15 for b in tex]
        elif fmt == 9:
            idx = list(tex)
        else:
            idx = [(tex[i] << 8 | tex[i + 1]) & 0x3FFF for i in range(0, len(tex) - 1, 2)]
        lo, hi = (min(idx), max(idx)) if idx else (0, 0)
        seg = pal[lo * 2:lo * 2 + (hi - lo + 1) * 2]
        return xxh64(seg) if seg else 0
    t = np.frombuffer(tex, np.uint8)
    if fmt == 8:
        idx = np.concatenate([t >> 4, t & 15])
    elif fmt == 9:
        idx = t
    else:
        idx = (t[0::2].astype(np.int32) << 8 | t[1::2]) & 0x3FFF
    lo, hi = (int(idx.min()), int(idx.max())) if len(idx) else (0, 0)
    nb = (hi - lo + 1) * 2
    seg = pal[lo * 2:lo * 2 + nb]
    return xxh64(seg) if seg else 0


def dolphin_name(w, h, fmt, tex, pal=None):
    if fmt in (8, 9, 10):
        return f'tex1_{w}x{h}_{xxh64(tex):016x}_{tlut_hash(tex, fmt, pal or b""):016x}_{fmt}.png'
    return f'tex1_{w}x{h}_{xxh64(tex):016x}_{fmt}.png'



def _untile(blocks, w, h, bw, bh):
    ""
    nbx, nby = (w + bw - 1) // bw, (h + bh - 1) // bh
    img = blocks.reshape(nby, nbx, bh, bw, 4).transpose(0, 2, 1, 3, 4).reshape(nby * bh, nbx * bw, 4)
    return img[:h, :w]


def _c5a3(v):
    v = v.astype(np.uint32)
    op = (v & 0x8000) != 0
    r = np.where(op, ((v >> 10) & 31) * 255 // 31, ((v >> 8) & 15) * 17)
    g = np.where(op, ((v >> 5) & 31) * 255 // 31, ((v >> 4) & 15) * 17)
    b = np.where(op, (v & 31) * 255 // 31, (v & 15) * 17)
    a = np.where(op, 255, ((v >> 12) & 7) * 255 // 7)
    return np.stack([r, g, b, a], -1).astype(np.uint8)


def _c565(v):
    v = v.astype(np.uint32)
    return np.stack([((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31,
                     np.full(v.shape, 255)], -1).astype(np.uint8)


def _cia8(v):
    v = v.astype(np.uint32)
    i, a = v & 255, v >> 8
    return np.stack([i, i, i, a], -1).astype(np.uint8)


def palette_rgba(pal, tfmt):
    v = np.frombuffer(pal[:len(pal) // 2 * 2], '>u2')
    return {0: _cia8, 1: _c565, 2: _c5a3}[tfmt](v)


def decode(data, w, h, fmt, pal=None, tfmt=2):
    if np is None:
        raise ValueError('decoding GameCube textures here needs numpy, which this Python does not have')
    bw, bh, bpp = BLOCK[fmt]
    nb = ((w + bw - 1) // bw) * ((h + bh - 1) // bh)
    d = np.frombuffer(data[:tex_bytes(w, h, fmt)], np.uint8)
    if fmt == 5:
        px = _c5a3(d.view('>u2').reshape(nb, bh, bw))
    elif fmt == 4:
        px = _c565(d.view('>u2').reshape(nb, bh, bw))
    elif fmt == 3:
        v = d.view('>u2').reshape(nb, bh, bw).astype(np.uint32)
        px = _cia8(v)
    elif fmt == 6:
        t = d.reshape(nb, 2, 16, 2)
        a, r, g, b = t[:, 0, :, 0], t[:, 0, :, 1], t[:, 1, :, 0], t[:, 1, :, 1]
        px = np.stack([r, g, b, a], -1).reshape(nb, 4, 4, 4)
    elif fmt == 1:
        i = d.reshape(nb, bh, bw); px = np.stack([i, i, i, i], -1)
    elif fmt == 0:
        i = np.stack([d >> 4, d & 15], -1).reshape(nb, bh, bw) * 17; px = np.stack([i, i, i, i], -1).astype(np.uint8)
    elif fmt == 2:
        a, i = (d >> 4) * 17, (d & 15) * 17
        px = np.stack([i, i, i, a], -1).reshape(nb, bh, bw, 4).astype(np.uint8)
    elif fmt in (8, 9, 10):
        p = palette_rgba(pal or b'\0\0' * 256, tfmt)
        if fmt == 9:
            idx = d.reshape(nb, bh, bw).astype(np.int32)
        elif fmt == 8:
            idx = np.stack([d >> 4, d & 15], -1).reshape(nb, bh, bw).astype(np.int32)
        else:
            idx = (d.view('>u2').reshape(nb, bh, bw) & 0x3FFF).astype(np.int32)
        px = p[np.clip(idx, 0, len(p) - 1)]
    elif fmt == 14:
        blk = d.reshape(nb, 4, 8)
        c0 = blk[:, :, 0].astype(np.uint32) << 8 | blk[:, :, 1]; c1 = blk[:, :, 2].astype(np.uint32) << 8 | blk[:, :, 3]
        e0, e1 = _c565(c0).astype(np.int32), _c565(c1).astype(np.int32)
        gt = (c0 > c1)[..., None]
        e2 = np.where(gt, (2 * e0 + e1) // 3, (e0 + e1) // 2)
        e3 = np.where(gt, (e0 + 2 * e1) // 3, 0)
        e2[..., 3] = 255; e3[..., 3] = np.where(gt[..., 0], 255, 0)
        pal4 = np.stack([e0, e1, e2, e3], 2).astype(np.uint8)
        bits = blk[:, :, 4:8]
        idx = np.stack([(bits >> s) & 3 for s in (6, 4, 2, 0)], -1)
        sub = pal4[np.arange(nb)[:, None, None, None], np.arange(4)[None, :, None, None], idx]
        sub = sub.reshape(nb, 2, 2, 4, 4, 4).transpose(0, 1, 3, 2, 4, 5).reshape(nb, 8, 8, 4)
        px = sub
    else:
        raise ValueError(f'texture format {fmt}')
    return _untile(px.reshape(nb, bh, bw, 4), w, h, bw, bh)





def _py_c5a3(v):
    if v & 0x8000:
        return ((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31, 255
    return ((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17, ((v >> 12) & 7) * 255 // 7


def _py_c565(v):
    return ((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31, 255


def _py_decode(data, w, h, fmt, pal, tfmt):
    bw, bh, bpp = BLOCK[fmt]
    nbx, nby = (w + bw - 1) // bw, (h + bh - 1) // bh
    d = data[:tex_bytes(w, h, fmt)]
    out = bytearray(w * h * 4)
    if fmt in (8, 9, 10):
        pe = pal or b'\0\0' * 256
        pv = [pe[i] << 8 | pe[i + 1] for i in range(0, len(pe) - 1, 2)]
        cv = {0: lambda v: (v & 255, v & 255, v & 255, v >> 8), 1: _py_c565, 2: _py_c5a3}[tfmt]
        pc = [cv(v) for v in pv] or [(0, 0, 0, 0)]
    tb = bw * bh * bpp // 8
    for by in range(nby):
        for bx in range(nbx):
            t = (by * nbx + bx) * tb
            px = []
            if fmt in (0, 8):
                for i in range(bw * bh // 2):
                    b = d[t + i]; px += [b >> 4, b & 15]
                px = [pc[min(i, len(pc) - 1)] for i in px] if fmt == 8 else [(i * 17,) * 4 for i in px]
            elif fmt in (1, 9):
                q = d[t:t + bw * bh]
                px = [pc[min(i, len(pc) - 1)] for i in q] if fmt == 9 else [(i, i, i, i) for i in q]
            elif fmt == 2:
                px = [((b & 15) * 17,) * 3 + ((b >> 4) * 17,) for b in d[t:t + bw * bh]]
            elif fmt in (3, 4, 5, 10):
                vs = [d[t + 2 * i] << 8 | d[t + 2 * i + 1] for i in range(bw * bh)]
                if fmt == 3:
                    px = [(v & 255, v & 255, v & 255, v >> 8) for v in vs]
                elif fmt == 4:
                    px = [_py_c565(v) for v in vs]
                elif fmt == 5:
                    px = [_py_c5a3(v) for v in vs]
                else:
                    px = [pc[min(v & 0x3FFF, len(pc) - 1)] for v in vs]
            elif fmt == 6:
                px = [(d[t + 2 * i + 1], d[t + 32 + 2 * i], d[t + 32 + 2 * i + 1], d[t + 2 * i]) for i in range(16)]
            elif fmt == 14:
                px = [None] * 64
                for sb in range(4):
                    o = t + 8 * sb
                    c0, c1 = d[o] << 8 | d[o + 1], d[o + 2] << 8 | d[o + 3]
                    e0, e1 = _py_c565(c0), _py_c565(c1)
                    if c0 > c1:
                        e2 = tuple((2 * a + b) // 3 for a, b in zip(e0, e1))[:3] + (255,)
                        e3 = tuple((a + 2 * b) // 3 for a, b in zip(e0, e1))[:3] + (255,)
                    else:
                        e2 = tuple((a + b) // 2 for a, b in zip(e0, e1))[:3] + (255,); e3 = (0, 0, 0, 0)
                    cs = (e0, e1, e2, e3)
                    for r in range(4):
                        bits = d[o + 4 + r]
                        for c in range(4):
                            px[((sb >> 1) * 4 + r) * 8 + (sb & 1) * 4 + c] = cs[(bits >> (6 - 2 * c)) & 3]
            else:
                raise ValueError(f'texture format {fmt}')
            for r in range(bh):
                y = by * bh + r
                if y >= h:
                    break
                for c in range(bw):
                    x = bx * bw + c
                    if x < w:
                        out[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes(px[r * bw + c])
    return bytes(out)


def decode_rgba(data, w, h, fmt, pal=None, tfmt=2):
    if np is not None:
        return np.ascontiguousarray(decode(data, w, h, fmt, pal, tfmt)).tobytes()
    return _py_decode(data, w, h, fmt, pal, tfmt)


def selftest():
    bad = 0
    bad += _xxh64_py(b'') != 0xEF46DB3751D8E999 or xxh64(b'') != 0xEF46DB3751D8E999
    bad += _xxh64_py(bytes(range(100))) != xxh64(bytes(range(100)))
    bad += tex_bytes(128, 128, 14) != 8192 or tex_bytes(32, 32, 9) != 1024 or tex_bytes(16, 16, 6) != 1024
    img = decode(bytes([0xFF, 0xFF] * 16), 4, 4, 5); bad += tuple(img[0, 0]) != (255, 255, 255, 255)
    img = decode(bytes([0xF8, 0x00, 0x00, 0x1F] + [0] * 4) * 4, 8, 8, 14); bad += tuple(img[0, 0]) != (255, 0, 0, 255)
    print(f'gxtex selftest: {"FAIL" if bad else "PASS"} ({bad} wrong)')
    return 1 if bad else 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    print(__doc__)
