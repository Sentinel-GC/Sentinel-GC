#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""


















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, re, struct, sys, zlib


class Pak:
    ""
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            d = f.read(1 << 20)
        self.d = None
        if struct.unpack('>I', d[:4])[0] != 0x00030005:
            raise ValueError(f'{os.path.basename(path)}: not a Metroid Prime .pak')
        n, = struct.unpack('>I', d[8:12]); o = 12
        self.names = {}
        for _ in range(n):
            t, rid, ln = struct.unpack('>4sII', d[o:o + 12]); self.names[d[o + 12:o + 12 + ln].decode('latin1')] = (t.decode('latin1'), rid); o += 12 + ln
        m, = struct.unpack('>I', d[o:o + 4]); o += 4
        self.res = {}
        for _ in range(m):
            c, t, rid, sz, off = struct.unpack('>I4sIII', d[o:o + 20]); o += 20
            self.res.setdefault(rid, (c, t.decode('latin1'), sz, off))

    def get(self, rid):
        c, t, sz, off = self.res[rid]
        with open(self.path, 'rb') as f:
            f.seek(off); b = f.read(sz)
        if not c:
            return t, b
        try:
            return t, zlib.decompress(b[4:])
        except zlib.error:
            return t, mp2_resource(b)


def lzo1x(src):
    ""


    out = bytearray(); ip = 0; n = len(src)
    def run(base):
        nonlocal ip
        z = 0
        while src[ip] == 0:
            z += 1; ip += 1
        v = src[ip]; ip += 1
        return base + z * 255 + v
    state = 0
    t = src[ip]
    if t >= 18:
        ip += 1; L = t - 17
        out += src[ip:ip + L]; ip += L
        state = 4 if L >= 4 else L
    while ip < n:
        t = src[ip]; ip += 1
        if t < 16:
            if state == 0:
                L = 3 + (t if t else run(15))
                out += src[ip:ip + L]; ip += L; state = 4
                continue
            S = t & 3; D = (t >> 2) & 3; H = src[ip]; ip += 1
            if state < 4:
                L, dist = 2, (H << 2) + D + 1
            else:
                L, dist = 3, (H << 2) + D + 2049
        elif t < 32:
            Lb = t & 7; L = 2 + (Lb if Lb else run(7))
            le = src[ip] | (src[ip + 1] << 8); ip += 2
            dist = 16384 + ((t & 8) << 11) + (le >> 2); S = le & 3
            if dist == 16384:
                break
        elif t < 64:
            Lb = t & 31; L = 2 + (Lb if Lb else run(31))
            le = src[ip] | (src[ip + 1] << 8); ip += 2
            dist = (le >> 2) + 1; S = le & 3
        elif t < 128:
            L = 3 + ((t >> 5) & 1); D = (t >> 2) & 7; S = t & 3; H = src[ip]; ip += 1
            dist = (H << 3) + D + 1
        else:
            L = 5 + ((t >> 5) & 3); D = (t >> 2) & 7; S = t & 3; H = src[ip]; ip += 1
            dist = (H << 3) + D + 1
        st = len(out) - dist
        if st < 0:
            raise ValueError('lzo: distance before the start')
        for k in range(L):
            out.append(out[st + k])
        if S:
            out += src[ip:ip + S]; ip += S
        state = S
    return bytes(out)


def mp2_resource(b):
    ""
    size = struct.unpack('>I', b[:4])[0]; o = 4; out = bytearray()
    while len(out) < size and o + 2 <= len(b):
        s = struct.unpack('>h', b[o:o + 2])[0]; o += 2
        if s < 0:
            out += b[o:o - s]; o += -s
        else:
            out += lzo1x(b[o:o + s]); o += s
    return bytes(out[:size])


def paks(folder):
    out = []
    for f in sorted(os.listdir(folder)):
        if f.lower().endswith('.pak'):
            try:
                out.append(Pak(os.path.join(folder, f)))
            except (ValueError, struct.error):
                pass
    return out


def find(folder, rid):
    for p in paks(folder):
        if rid in p.res:
            return p.get(rid)
    return None, None


PAK_GROUP = {'ggui': 'Menus and HUD', 'frontend': 'Menus and HUD', 'noaram': 'Samus and common things', 'samusgun': "Samus's arm cannon",
             'samgunfx': "Samus's arm cannon", 'slideshow': 'Gallery', 'testanim': 'Small parts'}


def strg_first(b):
    ""
    try:
        nl = struct.unpack('>I', b[8:12])[0]; base = 16 + 8 * nl
        st = base + 4 + struct.unpack('>I', b[base + 4:base + 8])[0]; e = st
        while b[e:e + 2] != b'\0\0':
            e += 2
        return b[st:e].decode('utf-16-be').strip()
    except (struct.error, UnicodeDecodeError, IndexError):
        return ''


def pak_group(folder, pk):
    ""

    stem = os.path.splitext(os.path.basename(pk.path))[0].lower()
    for k, v in PAK_GROUP.items():
        if stem.startswith(k):
            return v
    ml = [r for r, v in pk.res.items() if v[1] == 'MLVL']
    if ml:
        t, b = pk.get(ml[0])
        t2, sb = find(folder, struct.unpack('>I', b[8:12])[0])
        if t2 == 'STRG' and strg_first(sb):
            return strg_first(sb)
    return 'Other models'







SUIT_PART = re.compile(r'^CMDL_Inv(Fusion_?)?(Power|Varia|Gravity|Phazon)?(Suit[123]|Boots)$')
SUIT_PIECES = ('Suit1', 'Suit2', 'Suit3', 'Boots')
SUIT_GROUP = "Samus's suits"


def suit_key(name):
    ""
    m = SUIT_PART.match(name)
    return m and ('Fusion_' if m.group(1) else '') + (m.group(2) or 'Power')


def suit_title(key):
    k = key.split('_')[-1]
    return f'Samus - {k} Suit' if not key.startswith('Fusion_') else ('Samus - Fusion Suit' if k == 'Power' else f'Samus - Fusion Suit ({k})')


def suit_variant(name):
    ""
    if not name.startswith('SUIT_'):
        return None
    return 'Samus', suit_title(name[5:])[8:]


def suits(folder):
    ""
    got = {}
    for pk in paks(folder):
        for n, (t, r) in pk.names.items():
            k = t == 'CMDL' and suit_key(n)
            if k:
                got.setdefault(k, {})[SUIT_PART.match(n).group(3)] = r
    return {k: [(p, v[p]) for p in SUIT_PIECES] for k, v in got.items() if all(p in v for p in SUIT_PIECES)}


SUIT_BEAMS = ('Power', 'Ice', 'Wave', 'Plasma')


def suit_bones(folder):
    ""

    for pk in paks(folder):
        for r, v in pk.res.items():
            if v[1] != 'CINF':
                continue
            try:
                b = pk.get(r)[1]; n = struct.unpack('>I', b[:4])[0]; o = 4; pos = {}
                for _ in range(n):
                    bid = struct.unpack('>I', b[o:o + 4])[0]; pos[bid] = struct.unpack('>3f', b[o + 8:o + 20])
                    o += 24 + 4 * struct.unpack('>I', b[o + 20:o + 24])[0]
                o += 4 + 4 * struct.unpack('>I', b[o:o + 4])[0]; nn = struct.unpack('>I', b[o:o + 4])[0]; o += 4; out = {}
                for _ in range(nn):
                    e = b.index(b'\0', o); s = b[o:e].decode('ascii', 'replace'); o = e + 1
                    out[s] = pos.get(struct.unpack('>I', b[o:o + 4])[0]); o += 4
            except (struct.error, ValueError):
                continue
            if out.get('GUN_LCTR') and out.get('VISOR_LCTR'):
                return out
    return {}


def read_suit(folder, key):
    ""


    key, _d, beam = key.partition('.')
    beam = beam if beam in SUIT_BEAMS else 'Power'
    S = suits(folder).get(key)
    if not S:
        raise ValueError(f'no suit {key!r} in {folder}')
    out = {'aabb': None, 'textures': [], 'surfaces': []}
    for _p, rid in S:
        t, b = find(folder, rid)
        m = read_cmdl(b)
        a = m['aabb']
        out['aabb'] = a if out['aabb'] is None else tuple(min(out['aabb'][i], a[i]) for i in range(3)) + tuple(max(out['aabb'][i + 3], a[i + 3]) for i in range(3))
        out['textures'] += [x for x in m.get('textures', []) if x not in out['textures']]
        out['surfaces'] += m['surfaces']
    B = suit_bones(folder)
    visor = 'CMDL_InvFusionVisor' if key.startswith('Fusion_') else {'Gravity': 'CMDL_InvGravityVisor', 'Phazon': 'CMDL_InvPhazonVisor'}.get(key, 'CMDL_InvVisor')
    names = {n: r for p in paks(folder) for n, (t, r) in p.names.items() if t == 'CMDL'}
    for part, bone in ((f'CMDL_Inv{beam}Beam', 'GUN_LCTR'), (visor, 'VISOR_LCTR')):
        if part in names and B.get(bone):
            m = read_cmdl(find(folder, names[part])[1]); p = B[bone]
            for s in m['surfaces']:
                P = s['positions']; s['positions'] = [P[i] + p[i % 3] for i in range(len(P))]
                out['surfaces'].append(s)
            out['textures'] += [x for x in m.get('textures', []) if x not in out['textures']]
            a = m['aabb']
            out['aabb'] = tuple(min(out['aabb'][i], a[i] + p[i]) for i in range(3)) + tuple(max(out['aabb'][i + 3], a[i + 3] + p[i]) for i in range(3))
    return out


def models_all(folder):
    ""

    out, seen = [], set()
    for pk in paks(folder):
        g = pak_group(folder, pk)
        named = {r: n for n, (t, r) in pk.names.items() if t == 'CMDL'}
        for r, v in sorted(pk.res.items()):
            if v[1] != 'CMDL' or r in seen:
                continue
            seen.add(r)
            if r in named:
                out.append((named[r], named[r].replace('CMDL_', '').replace('_cmdl', '').replace('CMDL', ''), g))
            else:
                out.append((f'{r:08x}', f'{g} model {r:08x}', g))
    out += [(f'SUIT_{k}', suit_title(k), SUIT_GROUP) for k in sorted(suits(folder))]
    return out



def _rgb565(v):
    return ((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31


def _rgb5a3(v):
    if v & 0x8000:
        return ((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31, 255
    return ((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17, ((v >> 12) & 7) * 255 // 7


def decode_txtr(b):
    ""
    fmt, w, h, _mips = struct.unpack('>IHHI', b[:12])
    d = b[12:]
    px = bytearray(w * h * 4)

    def put(x, y, c):
        if x < w and y < h:
            i = (y * w + x) * 4; px[i:i + 4] = bytes(c)
    tiles = {0: (8, 8), 1: (8, 4), 2: (8, 4), 3: (4, 4), 7: (4, 4), 8: (4, 4), 9: (4, 4), 10: (8, 8)}
    if fmt not in tiles:
        raise ValueError(f'texture format {fmt} not read yet')
    tw, th = tiles[fmt]; o = 0
    for ty in range(0, h, th):
        for tx in range(0, w, tw):
            if fmt == 10:
                for by in (0, 4):
                    for bx in (0, 4):
                        c0, c1, bits = struct.unpack('>HHI', d[o:o + 8]); o += 8
                        a, b_ = _rgb565(c0), _rgb565(c1)
                        if c0 > c1:
                            pal = [a + (255,), b_ + (255,), tuple((2 * x + y) // 3 for x, y in zip(a, b_)) + (255,), tuple((x + 2 * y) // 3 for x, y in zip(a, b_)) + (255,)]
                        else:
                            pal = [a + (255,), b_ + (255,), tuple((x + y) // 2 for x, y in zip(a, b_)) + (255,), (0, 0, 0, 0)]
                        for k in range(16):
                            put(tx + bx + (k & 3), ty + by + (k >> 2), pal[(bits >> (30 - 2 * k)) & 3])
            elif fmt == 9:
                ar, gb = d[o:o + 32], d[o + 32:o + 64]; o += 64
                for k in range(16):
                    put(tx + (k & 3), ty + (k >> 2), (ar[2 * k + 1], gb[2 * k], gb[2 * k + 1], ar[2 * k]))
            else:
                for k in range(tw * th):
                    x, y = tx + k % tw, ty + k // tw
                    if fmt == 0:
                        v = (d[o + k // 2] >> (4 if k % 2 == 0 else 0)) & 15; put(x, y, (v * 17,) * 3 + (255,))
                    elif fmt == 1:
                        v = d[o + k]; put(x, y, (v, v, v, 255))
                    elif fmt == 2:
                        v = d[o + k]; put(x, y, ((v & 15) * 17,) * 3 + ((v >> 4) * 17,))
                    elif fmt == 3:
                        put(x, y, (d[o + 2 * k + 1],) * 3 + (d[o + 2 * k],))
                    elif fmt == 7:
                        put(x, y, _rgb565(struct.unpack('>H', d[o + 2 * k:o + 2 * k + 2])[0]) + (255,))
                    elif fmt == 8:
                        put(x, y, _rgb5a3(struct.unpack('>H', d[o + 2 * k:o + 2 * k + 2])[0]))
                o += {0: 32, 1: 32, 2: 32, 3: 32, 7: 32, 8: 32}[fmt]
    return w, h, bytes(px)


def _retro_fmts():
    ""


    import re
    try:
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hdtexconv.c'), encoding='utf-8').read()
        m = re.search(r'static int retro_fmt\(u32 f\) \{\s*static const int m\[\d+\] = \{([\d,\s]+)\}', src)
        return {i: int(v) for i, v in enumerate(m.group(1).split(','))}, 'hdtexconv.c'
    except (OSError, AttributeError, ValueError):
        return {0: 0, 1: 1, 2: 2, 3: 3, 4: 8, 5: 9, 6: 10, 7: 4, 8: 5, 9: 6, 10: 14}, 'built-in'


RETRO2GX, RETRO_SRC = _retro_fmts()


def tex_key(b):
    ""



    import gxtex
    fmt, w, h, _m = struct.unpack('>IHHI', b[:12])
    gf = RETRO2GX.get(fmt)
    if gf is None:
        return None
    o, pal = 12, b''
    if gf in (8, 9, 10):
        _pf, pw, ph = struct.unpack('>IHH', b[12:20]); pal = b[20:20 + pw * ph * 2]; o = 20 + pw * ph * 2
    tex = b[o:o + gxtex.tex_bytes(w, h, gf)]
    return {'w': w, 'h': h, 'fmt': gf, 'tex': f'{gxtex.xxh64(tex):016x}',
            'tlut': f'{gxtex.tlut_hash(tex, gf, pal):016x}' if gf in (8, 9, 10) else '0' * 16}


HD_DXT = {1: 8, 4: 8, 2: 16, 3: 16, 7: 16}


_HDIDX = {}


def _hd_index(d):
    ""

    f = os.path.join(d, 'hdtex.idx')
    try:
        st = os.stat(f)
    except OSError:
        return None
    c = _HDIDX.get(f)
    if c and c[0] == (st.st_mtime_ns, st.st_size):
        return c[1]
    idx = open(f, 'rb').read(); out = {}
    if idx[:8] == b'SHDIDX1\0':
        n = struct.unpack('<I', idx[8:12])[0]
        for i in range(n):
            tex, tl, ow, oh, fmt, codec, _lv, _fl, hw, hh, off, ln = struct.unpack('<QQHHBBBBIIQQ', idx[12 + 64 * i:60 + 64 * i])
            out.setdefault((tex, ow, oh, fmt), []).append((tl, codec, hw, hh, off, ln))
    _HDIDX[f] = ((st.st_mtime_ns, st.st_size), out)
    return out


def _hd_rec(dirs, k):
    want = (int(k['tex'], 16), k['w'], k['h'], k['fmt'], int(k['tlut'], 16))
    for d in dirs:
        ix = _hd_index(d)
        if not ix:
            continue
        for tl, codec, hw, hh, off, ln in ix.get(want[:4], ()):
            if (want[3] in (8, 9, 10) and tl not in (want[4], 2 ** 64 - 1)) or codec not in HD_DXT:
                continue
            return d, codec, hw, hh, off, ln
    return None


def hd_has(dirs, k):
    ""
    r = _hd_rec(dirs, k)
    return bool(r) and r[5] >= ((r[2] + 3) // 4) * ((r[3] + 3) // 4) * HD_DXT[r[1]]


def hd_find(dirs, k):
    ""

    r = _hd_rec(dirs, k)
    if not r:
        return None
    d, codec, hw, hh, off, ln = r
    sz = ((hw + 3) // 4) * ((hh + 3) // 4) * HD_DXT[codec]
    with open(os.path.join(d, 'hdtex.bin'), 'rb') as f:
        f.seek(off); data = f.read(min(sz, ln))
    return (codec, hw, hh, data) if len(data) == sz else None


def write_png(path, w, h, rgba):
    def chunk(t, b):
        return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xFFFFFFFF)
    raw = b''.join(b'\0' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))



def read_cmdl(b):
    ""
    magic, ver, flags = struct.unpack('>III', b[:12])
    if magic != 0xDEADBABE or ver not in (2, 4):
        raise ValueError(f'not a Metroid Prime model (magic {magic:08x} version {ver})')
    aabb = struct.unpack('>6f', b[12:36]); ds, nms = struct.unpack('>II', b[36:44])
    sizes = struct.unpack('>%dI' % ds, b[44:44 + 4 * ds])
    p = (44 + 4 * ds + 31) & ~31; secs = []
    for s in sizes:
        secs.append(b[p:p + s]); p += s
    ms = secs[0]
    nt, = struct.unpack('>I', ms[:4]); tex = list(struct.unpack('>%dI' % nt, ms[4:4 + 4 * nt])); q = 4 + 4 * nt
    nm, = struct.unpack('>I', ms[q:q + 4]); q += 4
    ends = struct.unpack('>%dI' % nm, ms[q:q + 4 * nm]); q += 4 * nm
    mats, start = [], q
    for e in ends:
        mb = ms[start:q + e]; start = q + e
        mflags, mtc = struct.unpack('>II', mb[:8])
        tix = list(struct.unpack('>%dI' % mtc, mb[8:8 + 4 * mtc]))
        vaf, = struct.unpack('>I', mb[8 + 4 * mtc:12 + 4 * mtc])
        mats.append({'flags': mflags, 'textures': [tex[i] for i in tix if i < len(tex)], 'attrs': vaf})
    rest = secs[nms:]
    pos = list(struct.unpack('>%df' % (len(rest[0]) // 4), rest[0]))
    if flags & 2:
        nrm = [v / 16384.0 for v in struct.unpack('>%dh' % (len(rest[1]) // 2), rest[1])]
    else:
        nrm = list(struct.unpack('>%df' % (len(rest[1]) // 4), rest[1]))
    uvf = list(struct.unpack('>%df' % (len(rest[3]) // 4), rest[3]))
    si = 5 if flags & 4 else 4
    ns, = struct.unpack('>I', rest[si][:4])
    surfaces = []
    for k in range(ns):
        sb = rest[si + 1 + k]
        mi, = struct.unpack('>I', sb[12:16]); dls, = struct.unpack('>H', sb[18:20])
        extra, = struct.unpack('>I', sb[28:32])
        h = (44 + extra + 31) & ~31


        if h + dls > len(sb):
            dls = len(sb) - h
        dl = sb[h:h + dls]
        m = mats[mi] if mi < len(mats) else {'attrs': 0x3, 'textures': []}
        att = [(m['attrs'] >> (2 * i)) & 3 for i in range(12)]


        mtx = bin((m['attrs'] >> 24) & 0xFF).count('1')
        present = [i for i, a in enumerate(att) if a]
        P, U, N, I = [], [], [], []
        o = 0
        while o + 3 <= len(dl):
            op = dl[o]
            if op & 0xF8 not in (0x90, 0x98, 0xA0):
                break
            cnt, = struct.unpack('>H', dl[o + 1:o + 3]); o += 3
            if o + cnt * (mtx + 2 * len(present)) > len(dl):
                break
            vs = []
            for _ in range(cnt):
                o += mtx
                ix = {}
                for a in present:
                    ix[a], = struct.unpack('>H', dl[o:o + 2]); o += 2
                pi, ni, ti = ix.get(0, 0), ix.get(1, 0), ix.get(4)
                P.extend(pos[3 * pi:3 * pi + 3]); N.extend(nrm[3 * ni:3 * ni + 3] or [0, 0, 1])
                U.extend(uvf[2 * ti:2 * ti + 2] if ti is not None and 2 * ti + 2 <= len(uvf) else [0, 0])
                vs.append(len(P) // 3 - 1)
            kind = op & 0xF8
            if kind == 0x90:
                I.extend(vs)
            elif kind == 0x98:
                for j in range(len(vs) - 2):
                    I.extend((vs[j], vs[j + 1], vs[j + 2]) if j % 2 == 0 else (vs[j + 1], vs[j], vs[j + 2]))
            else:
                for j in range(1, len(vs) - 1):
                    I.extend((vs[0], vs[j], vs[j + 1]))
        surfaces.append({'texture': m['textures'][0] if m['textures'] else None, 'positions': P, 'uvs': U, 'normals': N, 'indices': I})
    return {'aabb': aabb, 'textures': tex, 'surfaces': surfaces}


def level(surfaces):
    ""


    import math
    acc = {}
    tot = 0.0
    for sf in surfaces:
        P, I = sf['positions'], sf['indices']
        for k in range(0, len(I) - 2, 3):
            a, b, c = (P[3 * I[k + j]:3 * I[k + j] + 3] for j in range(3))
            u = [b[i] - a[i] for i in range(3)]; v = [c[i] - a[i] for i in range(3)]
            nv = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            ln = math.sqrt(sum(x * x for x in nv))
            if ln < 1e-12:
                continue
            key = tuple(round(x / ln, 1) for x in nv)
            e = acc.setdefault(key, [0.0, [0.0, 0.0, 0.0]]); e[0] += ln / 2; tot += ln / 2
            for i in range(3):
                e[1][i] += nv[i] / ln * ln / 2
    best = None
    for area, sv in acc.values():
        ln = math.sqrt(sum(x * x for x in sv)) or 1
        nv = [x / ln for x in sv]
        if area >= 0.1 * tot and nv[1] > math.cos(math.radians(40)) and (best is None or area > best[0]):
            best = (area, nv)
    ang = 0.0
    if best and best[1][1] <= 0.999:
        ang = turn(surfaces, best[1])
    lo = [min(v for sf in surfaces for v in sf['positions'][i::3]) for i in range(3)]
    hi = [max(v for sf in surfaces for v in sf['positions'][i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for sf in surfaces:
        sf['positions'] = [round((v - c[i % 3]) / sc, 5) for i, v in enumerate(sf['positions'])]
    return round(math.degrees(ang), 1)


def turn(surfaces, n):
    ""
    import math; ax = [-n[2], 0.0, n[0]]
    al = math.sqrt(ax[0] ** 2 + ax[2] ** 2); ax = [ax[0] / al, 0.0, ax[2] / al]
    ang = math.acos(max(-1.0, min(1.0, n[1]))); co, si = math.cos(ang), math.sin(ang)

    def rot(vs):
        out = []
        for i in range(0, len(vs), 3):
            x = vs[i:i + 3]; d = sum(ax[j] * x[j] for j in range(3))
            cr = [ax[1] * x[2] - ax[2] * x[1], ax[2] * x[0] - ax[0] * x[2], ax[0] * x[1] - ax[1] * x[0]]
            out += [round(x[j] * co + cr[j] * si + ax[j] * d * (1 - co), 5) for j in range(3)]
        return out
    for sf in surfaces:
        sf['positions'] = rot(sf['positions']); sf['normals'] = rot(sf['normals'])
    return ang


def extract(folder, what, out, log=print):
    os.makedirs(out, exist_ok=True)
    rid, name = None, None
    if what.startswith('SUIT_'):
        m = read_suit(folder, what[5:])
        k, _d, beam = what[5:].partition('.')
        return _extract_model(folder, m, out, suit_title(k) + (f' - {beam} Beam' if beam else ''), 0, log)
    for p in paks(folder):
        for n, (t, r) in p.names.items():
            if t == 'CMDL' and (n.lower() == what.lower() or f'{r:08x}' == what.lower()):
                rid, name = r, n
    if rid is None and re.match(r'^[0-9a-fA-F]{8}$', what):
        rid, name = int(what, 16), what
    if rid is None:
        raise ValueError(f'no model {what!r} in {folder}')
    t, b = find(folder, rid)
    if t != 'CMDL':
        raise ValueError(f'{what}: not a model ({t})')
    return _extract_model(folder, read_cmdl(b), out, name, rid, log)


def _extract_model(folder, m, out, name, rid, log):
    a = m['aabb']; c = [(a[i] + a[i + 3]) / 2 for i in range(3)]; s = max(a[i + 3] - a[i] for i in range(3)) or 1
    def yup(a):
        return [v for i in range(0, len(a), 3) for v in (a[i], a[i + 2], -a[i + 1])]
    keys = {}
    for sf in m['surfaces']:
        sf['positions'] = yup([round((v - c[i % 3]) / s, 5) for i, v in enumerate(sf['positions'])])
        sf['normals'] = yup(sf['normals'])
        sf['uvs'] = [round(v, 5) for v in sf['uvs']]; sf['normals'] = [round(v, 4) for v in sf['normals']]
        if sf['texture'] is not None:
            tt, tb = find(folder, sf['texture'])
            if tt == 'TXTR':
                w, h, px = decode_txtr(tb)
                write_png(os.path.join(out, f'tex_{sf["texture"]:08x}.png'), w, h, px)
                k = tex_key(tb)
                if k:
                    keys[f'{sf["texture"]:08x}'] = k
            sf['texture'] = f'{sf["texture"]:08x}'
    lv = level(m['surfaces'])
    res = {'name': name, 'id': f'{rid:08x}', 'surfaces': m['surfaces'], 'levelled_deg': lv, 'tex_keys': keys, 'from': 'the player\'s own disc (tools/discmodel.py)'}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'discmodel: {name}: {len(m["surfaces"])} surface(s), {sum(len(s["indices"]) // 3 for s in m["surfaces"])} triangle(s), '
        f'{len({s["texture"] for s in m["surfaces"] if s["texture"]})} texture(s) -> {out}')
    return res


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for p in paks(a[1]):
            for n, (t, r) in sorted(p.names.items()):
                if t == 'CMDL' and g in n.lower():
                    print(f'  {n:40} {r:08x}  {os.path.basename(p.path)}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    sys.stderr.write('discmodel: error: unknown command (see --help)\n'); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
