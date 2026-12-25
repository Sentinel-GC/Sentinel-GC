#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""





























































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import array, hashlib, json, math, os, re, struct, sys, zlib
import clothhang

RV = 6
DRAW = (0x80, 0x90, 0x98, 0xa0, 0xa8, 0xb0, 0xb8)
F_TEX, F_NBT, F_P16, F_N16, F_T16 = 0x80000000, 0x10000000, 0x10000, 0x20000, 0x80000
NRM_SCALE, UV_SCALE = 1 / 64, 1 / 256
GLASS = [0.62, 0.72, 0.82, 0.35]
SHIPS = {'awing': 'A-wing', 'bwing': 'B-wing', 'cloudcar': 'Cloud Car', 'falcon': 'Millennium Falcon',
         'falcongun': 'Millennium Falcon (gun turret)', 'nsf': 'Naboo Starfighter', 'rudi': 'Buick Electra',
         'shuttle': 'Imperial Shuttle', 'slave': 'Slave I', 'skyhopper': 'T-16 Skyhopper', 'snowspeeder': 'Snowspeeder',
         'tie': 'TIE Fighter', 'vader': 'TIE Advanced (Vader)', 'xwing': 'X-wing', 'ywing': 'Y-wing', 'pilot': 'Pilot'}
KIND = {'ha': 'hangar', 'wm': 'wingmen', 'base': 'in flight'}
VERSION = {'ha': 'Hangar', 'base': 'In flight', 'wm': 'Wingmen'}
GROUP = 'Player ships'
GROUPS = {'R': 'Rebel craft', 'I': 'Imperial craft', 'O': 'Other craft', 'V': 'Vehicles', 'C': 'Characters and creatures',
          'B': 'Buildings', 'S': 'Space', 'D': 'The Death Star', 'X': 'Scenery', 'K': 'Sky and effects', 'P': 'Small parts'}
ONE_ENTRY = set('RIOVC')
NAMES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config', 'rl_model_names.json')


def u32(d, o):
    return struct.unpack_from('>I', d, o)[0]




def index(folder):
    ""
    p = os.path.join(folder, 'Rogue2', 'data.dir')
    if not os.path.isfile(p) or not os.path.isfile(os.path.join(folder, 'Rogue2', 'data.dat')):
        return {}
    out = {}
    for ln in open(p, encoding='latin-1').read().splitlines()[1:]:
        f = ln.split()
        if len(f) >= 4 and f[1].isdigit() and f[2].isdigit() and not int(f[3]) & 128:
            out[f[0]] = (int(f[1]), int(f[2]))
    return out


def entry(folder, name, idx=None):
    off, ln = (idx or index(folder))[name]
    with open(os.path.join(folder, 'Rogue2', 'data.dat'), 'rb') as f:
        f.seek(off); raw = f.read(ln)
    return zlib.decompress(raw) if raw[:2] == b'\x78\xda' else raw




def walk(d, i, end, stride):
    ""
    n = 0
    while i < end:
        op = d[i]
        if op == 0:
            i += 1; continue
        if op & 0xf8 not in DRAW or i + 3 > end:
            return 0
        i += 3 + struct.unpack_from('>H', d, i + 1)[0] * stride; n += 1
    return n if i == end else 0


def stride(flags):
    return ((2 if flags & F_P16 else 1) + (3 if flags & F_NBT else 1) * (2 if flags & F_N16 else 1)
            + ((2 if flags & F_T16 else 1) if flags & F_TEX else 0))


def mesh_at(d, o, base, skinned=False):
    ""

    if o < 12 or o + 28 > len(d):
        return None
    pos, nrm, _clr, tex, _bnd, dl, sz = struct.unpack_from('>7I', d, o)
    flags = u32(d, o - 12)
    skin = u32(d, o - 4) if skinned else 0
    if skinned and not 0 < skin < len(d):
        return None
    if not (0 < sz < 0x80000 and base + dl + sz <= len(d) and 0 <= base + pos < len(d) and base + nrm < len(d)):
        return None
    if d[base + dl] & 0xf8 not in DRAW or not walk(d, base + dl, base + dl + sz, stride(flags) + (1 if skinned else 0)):
        return None
    if flags & F_TEX and not tex:
        return None
    return {'at': o, 'flags': flags, 'lod': flags & 0xff, 'pos': base + pos, 'nrm': base + nrm, 'bnd': base + _bnd,
            'tex': base + tex if flags & F_TEX else None, 'dl': base + dl, 'size': sz, 'skin': skin}


def data_start(d):
    ""
    end = u32(d, 4) + u32(d, 8)
    if not 0 < end < len(d):
        raise ValueError('not a Rogue Leader model (its header points outside it)')
    for b in range((end + 31) & ~31, min(len(d) - 0x60, end + 0x200), 0x20):
        if mesh_at(d, b + 0x44, b):
            return b
    raise ValueError('not a Rogue Leader model (no mesh description after its code)')


def meshes(d, base=None):
    ""
    base = data_start(d) if base is None else base
    out, o = [], base + 0x44
    stop = d.find(b'ABME', base)
    stop = len(d) - 28 if stop < 0 else stop
    while o < stop:
        m = mesh_at(d, o, base)
        if m:
            out.append(m); o += 28
        else:
            o += 4
    return out


def pos_reader(d, m, count):
    ""
    try:
        cx, cy, cz, r = struct.unpack_from('>4f', d, m['bnd'])
    except struct.error:
        cx = cy = cz = 0.0; r = 0.0
    ok_r = r if 1e-6 < r < 1e6 else None
    if ok_r and m['pos'] + 12 * count <= len(d):
        F = [struct.unpack_from('>3f', d, m['pos'] + 12 * i) for i in range(count)]
        if all(all(math.isfinite(v) for v in p) for p in F):
            far = max(math.dist(p, (cx, cy, cz)) for p in F) if F else 0
            if far <= ok_r * 1.25 + 1e-4:
                return lambda i: F[i]
    S = [struct.unpack_from('>3h', d, m['pos'] + 6 * i) for i in range(count)] if m['pos'] + 6 * count <= len(d) else []
    n = 11
    if ok_r and S:
        best = None
        for k in range(4, 16):
            sc = 1 / (1 << k)
            far = max(math.dist((p[0] * sc, p[1] * sc, p[2] * sc), (cx, cy, cz)) for p in S)
            if far <= ok_r * 1.25 + 1e-4 and (best is None or abs(far / ok_r - 1) < best[0]):
                best = (abs(far / ok_r - 1), k)
        n = best[1] if best else 11
    sc = 1 / (1 << n)
    return lambda i: tuple(v * sc for v in S[i])


def corners(d, m):
    ""
    f = m['flags']
    lay = [2 if f & F_P16 else 1] + [2 if f & F_N16 else 1] * (3 if f & F_NBT else 1)
    if f & F_TEX:
        lay.append(2 if f & F_T16 else 1)
    mx = 1 if m.get('skin') else 0
    lay = [1] * mx + lay
    i, end, out = m['dl'], m['dl'] + m['size'], []
    while i < end:
        op = d[i]
        if op == 0:
            i += 1; continue
        c = struct.unpack_from('>H', d, i + 1)[0]; i += 3; vs = []
        for _k in range(c):
            v = []
            for s in lay:
                v.append(d[i] if s == 1 else struct.unpack_from('>H', d, i)[0]); i += s
            vs.append((v[mx], v[mx + 1], v[-1] if f & F_TEX else None) + ((v[0],) if mx else ()))
        out.append((op & 0xf8, vs))
    return out


def triangles(prim, vs):
    c = len(vs)
    if prim == 0x80:
        return [t for q in range(0, c - 3, 4) for t in ((vs[q], vs[q + 1], vs[q + 2]), (vs[q], vs[q + 2], vs[q + 3]))]
    if prim == 0x90:
        return [(vs[q], vs[q + 1], vs[q + 2]) for q in range(0, c - 2, 3)]
    if prim == 0x98:
        return [(vs[q], vs[q + 1], vs[q + 2]) if q % 2 == 0 else (vs[q + 1], vs[q], vs[q + 2]) for q in range(c - 2)]
    if prim == 0xa0:
        return [(vs[0], vs[q], vs[q + 1]) for q in range(1, c - 1)]
    return []




def materials(d, every=False, at=0):
    ""


    a = d.find(b'ABME', at)
    if a < 0:
        return []
    out = []
    for k in range(min(u32(d, a + 4), 256)):
        r = a + 8 + 0x110 * k
        if r + 0x5c > len(d):
            break
        name = d[r:r + 16].split(b'\0')[0].decode('latin-1', 'replace')
        has = u32(d, r + 0x30) >= 1
        w, h = struct.unpack_from('>HH', d, r + 0x34) if has else (0, 0)
        if every:
            out.append((name, w, h, d[r + 0x39] if has else 0, d[r + 0x48:r + 0x5c] if has else None, tuple(d[r + 0x18:r + 0x1c])))
        elif has:
            out.append((name, w, h, d[r + 0x39], d[r + 0x48:r + 0x5c]))
    return out


def material_of(d, base):
    ""
    out = {}
    for pass_ in struct.unpack_from('>2I', d, base + 4):
        if not pass_ or base + pass_ + 12 > len(d):
            continue
        g, k = u32(d, base + pass_ + 4), 0
        while g and k < 256 and base + g + 12 <= len(d):
            nxt, mat, it = struct.unpack_from('>3I', d, base + g)
            j = 0
            while it and j < 4096 and base + it + 12 <= len(d):
                inx, rec, _x = struct.unpack_from('>3I', d, base + it)
                out[base + rec + 16] = mat >> 16
                it = inx; j += 1
            g = nxt; k += 1
    return out


def pictures(t):
    ""
    n = u32(t, 4)
    if not 0 < n < 4096 or t[:4] != b'SMMJ':
        return {}
    start = (8 + 24 * n + 31) & ~31
    body = len(t) - start
    offs = [(t[8 + 24 * k:28 + 24 * k], u32(t, 28 + 24 * k)) for k in range(n)]
    offs = [(h, o) for h, o in offs if o < body]
    ends = sorted({o for _h, o in offs} | {body})
    return {h: t[start + o:start + next(e for e in ends if e > o)] for h, o in offs}




def ships(folder):
    ""
    idx = index(folder)
    if not idx:
        return []
    out = []
    for ship, title in SHIPS.items():
        for kind in ('ha', 'base', 'wm'):
            name = f'plCraft/{ship}_{kind}'
            if name in idx:
                out.append((f'rl_{ship}', name, title, GROUP)); break
    return out


def models(folder):
    ""
    out = ships(folder)
    if out:
        out += [(i, e, t, g) for i, e, _b, t, g in level_models(folder)]
    return out


PILOT_NAMES = {'luke': 'Luke Skywalker', 'vader': 'Darth Vader'}


def pilots(folder):
    ""
    idx, out = index(folder), []
    for n in sorted(idx):
        m = re.fullmatch(r'pilots/pil(\w+)/(\w+)_setup_ge', n)
        if m and f'pilots/pil{m.group(1)}_tpi' in idx:
            out.append((f'rl_pil_{m.group(1).lower()}', n[:-3], PILOT_NAMES.get(m.group(1).lower(), m.group(1))))
    return out


def rig_wiring(su):
    ""


    cs, sz = u32(su, 4), u32(su, 8)
    curve_slot, stores, r3, r4, lfs = {}, [], None, None, None
    for w in struct.unpack_from(f'>{sz // 4}I', su, cs):
        op, rd, ra, dd = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xffff
        dd = dd - 0x10000 if dd & 0x8000 else dd
        if op == 32 and rd == 3 and ra in (28, 29):
            r3 = dd // 4
        elif op == 14 and rd == 4 and ra == 30:
            r4 = dd // 16
        elif op == 31 and (w >> 1) & 0x3ff == 444 and ra == 4 and rd == 30 and (w >> 11) & 31 == 30:
            r4 = 0
        elif w == 0x4e800021:
            if r3 is not None and r4 is not None:
                curve_slot[r3] = r4
            r3 = r4 = None
        elif op == 48 and rd == 0 and ra == 30:
            lfs = dd // 16
        elif op == 52 and rd == 0 and lfs is not None:
            stores.append((lfs, ra, dd)); lfs = None
    return curve_slot, stores


def _f24(b):
    ""
    return struct.unpack('>f', b + b'\0')[0] if len(b) == 3 else 0.0


def curve(d, a):
    ""




    fl, n = d[a], struct.unpack_from('>H', d, a + 2)[0]
    sc, end = struct.unpack_from('>2f', d, a + 4)
    if fl & 2:
        return ('c', sc)
    step = ((8 if fl & 8 else 5 if fl & 4 else 4) + (2 if fl & 9 else 1)) * 2
    keys, o = [], a + 12
    for k in range(min(n, 65535) + 1):
        if o + (4 if fl & 9 else 2) + 2 > len(d):
            break
        if fl & 9:
            tk, p = struct.unpack_from('>f', d, o)[0], o + 4
        else:
            tk, p = struct.unpack_from('>H', d, o)[0] / 128, o + 2
        if k == n and fl & 8 and not (keys and keys[-1][0] + 1e-3 < tk <= end + 1e-3):
            break
        if fl & 8:
            if p + 16 > len(d):
                break
            keys.append([tk, *struct.unpack_from('>4f', d, p)])
        else:
            dv = struct.unpack_from('>h', d, p)[0] * sc / 16384
            cv = struct.unpack_from('>h', d, p + 8)[0] * sc / 16384 if fl & 4 and p + 10 <= len(d) else None
            keys.append([tk, _f24(d[p + 2:p + 5]), _f24(d[p + 5:p + 8]), cv, dv])
        o += step
    for i, k in enumerate(keys):
        if k[3] is None:
            dt = keys[i + 1][0] - k[0] if i + 1 < len(keys) else 0
            k[3] = (keys[i + 1][4] - k[4]) / dt - (k[1] * dt + k[2]) * dt if dt else 0.0
    return ('s', end, keys, len(keys) > n) if keys else ('c', 0.0)


def an_curves(d):
    ""

    ob = u32(d, 0)
    if ob + 16 > len(d):
        raise ValueError('not a Rogue Leader clip')
    end = struct.unpack_from('>f', d, ob + 8)[0]
    first = u32(d, ob + 12)
    out = []
    for o in range(ob + 12, min(ob + first, len(d) - 3), 4):
        out.append(curve(d, ob + u32(d, o)))
    if end <= 0:
        end = max([c[1] for c in out if c[0] == 's'] + [0.0])
    return end, out


def curve_at(c, t):
    if c[0] == 'c':
        return c[1]
    K = c[2]
    if t <= K[0][0]:
        return K[0][4]
    k = K[0]
    for kk in K:
        if kk[0] <= t:
            k = kk
    if k is K[-1] and (len(c) < 4 or c[3]):
        return k[4]
    u = min(t, c[1]) - k[0]
    return ((k[1] * u + k[2]) * u + k[3]) * u + k[4]


def _mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _inv(m):
    ""
    a = [r[:3] for r in m[:3]]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    c = [[(a[(j + 1) % 3][(i + 1) % 3] * a[(j + 2) % 3][(i + 2) % 3] - a[(j + 1) % 3][(i + 2) % 3] * a[(j + 2) % 3][(i + 1) % 3]) / det
          for j in range(3)] for i in range(3)]
    t = [-sum(c[i][k] * m[k][3] for k in range(3)) for i in range(3)]
    return [c[0] + [t[0]], c[1] + [t[1]], c[2] + [t[2]], [0, 0, 0, 1]]


def _rot(ax, a):
    c, s = math.cos(a), math.sin(a)
    M = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]
    i, j = {'x': (1, 2), 'y': (2, 0), 'z': (0, 1)}[ax]
    M[i][i] = c; M[i][j] = -s; M[j][i] = s; M[j][j] = c
    return M


class PilotRig:
    ""

    def __init__(self, su, ge):
        n, o = struct.unpack_from('>2I', su, 0x14)
        kids = {}
        for _ in range(min(n, 4096)):
            i, c, off = struct.unpack_from('>HHI', su, o); o += 8
            kids[i] = list(struct.unpack_from(f'>{c}H', su, off)) if c else []
        self.nodes = sorted(kids)
        self.rank = {nd: k for k, nd in enumerate(self.nodes)}
        self.parent = {c: p for p, L in kids.items() for c in L}
        self.E, o, seen, bmax = {}, u32(ge, 0x28), set(), 0
        while 0 < o < len(ge) - 12 and o not in seen:
            seen.add(o)
            nxt, _x, f0, cnt = struct.unpack_from('>IIHH', ge, o)
            for k in range(cnt):
                c, off = struct.unpack_from('>II', ge, o + 12 + 8 * k)
                self.E[f0 + k] = [struct.unpack_from('>HHf', ge, off + 8 * i) for i in range(c)]
                bmax = max([bmax] + [b for _a, b, _w in self.E[f0 + k]])
            o = nxt
        first = u32(ge, 0)
        B = [[list(struct.unpack_from('>4f', ge, first + 48 * k + 16 * r)) for r in range(3)] + [[0, 0, 0, 1]] for k in range(bmax + 1)]
        canon = {}
        for L in self.E.values():
            for a, b, _w in L:
                sc = math.sqrt(sum(B[b][r][0] ** 2 for r in range(3)))
                if a not in canon or abs(sc - 0.075) < abs(canon[a][0] - 0.075):
                    canon[a] = (sc, b)
        self.B = {a: B[b] for a, (_s, b) in canon.items()}
        self.rest = {}
        for nd in self.nodes:
            self._rest(nd)
        self.curve_slot, self.stores = rig_wiring(su)

    def _rest(self, nd):
        if nd not in self.rest:
            self.rest[nd] = (_inv(self.B[nd]) if nd in self.B else self._rest(self.parent[nd]) if nd in self.parent
                             else [[0.075, 0, 0, 0], [0, 0.075, 0, 0], [0, 0, 0.075, 0], [0, 0, 0, 1]])
        return self.rest[nd]

    def moves(self, curves, t):
        ""
        slot = {self.curve_slot[k]: curve_at(curves[k], t) for k in self.curve_slot if k < len(curves)}
        ang = {nd: [0.0, 0.0, 0.0] for nd in self.nodes}
        for sl, ra, dd in self.stores:
            if ra == 31 and dd % 80 in (28, 32, 36) and dd // 80 < len(self.nodes):
                ang[self.nodes[dd // 80]][(dd % 80 - 28) // 4] = slot.get(sl, 0.0)
        W = {}

        def world(nd):
            if nd not in W:
                p = self.parent.get(nd)
                L = _mm(_inv(self.rest[p]), self.rest[nd]) if p is not None else self.rest[nd]
                for ax, a in zip('xyz', ang[nd]):
                    L = _mm(L, _rot(ax, a))
                W[nd] = _mm(world(p), L) if p is not None else L
            return W[nd]
        return {nd: _mm(world(nd), _inv(self.rest[nd])) for nd in self.nodes}


def package(d):
    ""


    if len(d) < 0x30:
        return {}
    size = u32(d, len(d) - 4)
    if not 0x30 <= size <= len(d) or size % 0x30:
        return {}
    out = {}
    for o in range(len(d) - size, len(d) - 0x30, 0x30):
        nm = d[o:o + 0x20].split(b'\0')[0].decode('latin-1')
        off, ln, at = struct.unpack_from('>3I', d, o + 0x20)
        if nm and not at & 0x80 and off + ln <= len(d):
            out[nm] = (off, ln)
    return out


def _quat(x, y, z, w):
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 0],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 0],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), 0], [0, 0, 0, 1]]


def _tr(x, y, z):
    return [[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]]


EULER = {0: 'zyx', 1: 'yzx', 2: 'zxy', 3: 'xzy', 4: 'xyz', 5: 'yxz'}


class ShipRig:
    ""








    def __init__(self, su, ge):
        cmd_at, nt, to = u32(su, 0), u32(su, 44), u32(su, 48)
        self.T = [list(struct.unpack_from('>25fI', su, to + 0x68 * i)) for i in range(min(nt, 4096)) if to + 0x68 * (i + 1) <= len(su)]
        self.out, par, o = [], -1, cmd_at
        while o + 2 <= len(su) and len(self.out) < 8192:
            v = struct.unpack_from('>H', su, o)[0]; o += 2
            if v == 0xffff:
                break
            if v & 0x8000:
                par = (v & 0x7fff) - 1
            elif v & 0x4000:
                self.out.append((None, par))
            else:
                self.out.append((v, par))
        self.pal, o, seen = {}, 0x28, set()
        while 0 < o < len(ge) - 10 and o not in seen:
            seen.add(o)
            nd, _bind, ix = struct.unpack_from('>3H', ge, o + 4)
            self.pal[ix] = nd - 1
            o = u32(ge, o)
        self.mesh_out = {}
        for root in (4, 8):
            f, s1 = u32(ge, root), set()
            while 0 < f < len(ge) - 8 and f not in s1:
                s1.add(f); m, s2 = u32(ge, f + 4), set()
                while 0 < m < len(ge) - 12 and m not in s2:
                    s2.add(m); ml, s3 = u32(ge, m + 8), set()
                    while 0 < ml < len(ge) - 10 and ml not in s3:
                        s3.add(ml)
                        ix = struct.unpack_from('>H', ge, ml + 8)[0]
                        if ix in self.pal:
                            self.mesh_out[u32(ge, ml + 4)] = self.pal[ix]
                        ml = u32(ge, ml)
                    m = u32(ge, m)
                f = u32(ge, f)
        self.curve_slot, self.stores = rig_wiring(su)
        self.rest = self.world({})

    def local(self, i, attr):
        R = self.T[i][:25]
        for k, v in attr.get(i, {}).items():
            R[k] = v
        sp, s, spt, rp, q, e, rpt, tt = R[0:3], R[3:6], R[6:9], R[9:12], R[12:16], R[16:19], R[19:22], R[22:25]
        Re = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
        for ax in EULER.get(self.T[i][25], 'zyx'):
            Re = _mm(Re, _rot(ax, e['xyz'.index(ax)]))
        Rm = _mm(Re, _quat(*q) if any(q) else [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])
        S = [[s[0] or 1, 0, 0, 0], [0, s[1] or 1, 0, 0], [0, 0, s[2] or 1, 0], [0, 0, 0, 1]]
        M = _mm(_tr(*[sp[k] + spt[k] - rp[k] for k in range(3)]), _mm(S, _tr(*[-x for x in sp])))
        return _mm(_tr(*[rp[k] + rpt[k] + tt[k] for k in range(3)]), _mm(Rm, M))

    def world(self, attr):
        W = []
        for i, p in self.out:
            L = self.local(i, attr) if i is not None and i < len(self.T) else [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
            W.append(_mm(W[p], L) if 0 <= p < len(W) else L)
        return W

    def pose(self, curves, t):
        ""

        slot = {self.curve_slot[k]: curve_at(curves[k], t) for k in self.curve_slot if k < len(curves)}
        attr = {}
        for sl, ra, dd in self.stores:
            if ra == 31 and dd >= 0 and dd % 4 == 0:
                attr.setdefault(dd // 100, {})[dd % 100 // 4] = slot.get(sl, 0.0)
        return self.world(attr)

    def moves(self, curves, t):
        ""
        return [_mm(w, _inv(r)) for w, r in zip(self.pose(curves, t), self.rest)]

    def place(self, o, p):
        ""
        W = self.rest[o] if 0 <= o < len(self.rest) else None
        return p if W is None else tuple(W[r][0] * p[0] + W[r][1] * p[1] + W[r][2] * p[2] + W[r][3] for r in range(3))

    def turn(self, o, n):
        W = self.rest[o] if 0 <= o < len(self.rest) else None
        return n if W is None else [W[r][0] * n[0] + W[r][1] * n[1] + W[r][2] * n[2] for r in range(3)]


def ship_rig(d):
    ""
    P = package(d)
    try:
        at = data_start(d)
    except ValueError:
        return None
    pre = next((k[:-3] for k, (o, n) in P.items() if k.endswith('_ge') and o <= at < o + n), None)
    su, ge, an = (P.get(f'{pre}_{x}') for x in ('su', 'ge', 'an')) if pre else (None, None, None)
    if not (su and ge):
        return None
    try:
        rig = ShipRig(d[su[0]:su[0] + su[1]], d[ge[0]:ge[0] + ge[1]])
    except (struct.error, IndexError, ZeroDivisionError):
        return None
    return (rig, d[an[0]:an[0] + an[1]] if an else None, ge[0]) if rig.mesh_out else None


def ship_parts(d):
    ""
    r = ship_rig(d)
    return r if r and r[1] and r[0].curve_slot else None


def ship_name(folder, ident, idx=None):
    ""
    idx = idx or index(folder)
    sk = re.fullmatch(r'rl_(\w+?)_(ha|base|wm)', ident)
    if sk and sk.group(1) in SHIPS:
        name = f'plCraft/{sk.group(1)}_{sk.group(2)}'
    else:
        name = next((e for i, e, _t, _g in ships(folder) if i == ident), None)
    return name if name in idx else None


PART_MOVES = {'xwing': 'S-foils', 'bwing': 'Wings', 'awing': 'Moving parts', 'ywing': 'Moving parts', 'speeder': 'Moving parts'}


def moves(folder, ident):
    ""
    if ident.startswith('rl_pil_'):
        return pilot_moves(folder, ident)
    name = ship_name(folder, ident)
    sp = ship_parts(entry(folder, name)) if name else None
    if not sp:
        return []
    end, _c = an_curves(sp[1])
    if end < 1:
        return []
    ship = name.split('/')[1].rsplit('_', 1)[0]
    return [(0, PART_MOVES.get(ship, 'Moving parts'), 2 * int(round(end)) + 1)]


def pilot_moves(folder, ident):
    ""
    pm = next((x for x in pilots(folder) if x[0] == ident), None)
    if not pm:
        return []
    idx, pre = index(folder), pm[1].rsplit('_setup', 1)[0]
    out = []
    for nm in sorted(n for n in idx if n.startswith(pre + '_') and n.endswith('_an') and not n.endswith('_setup_an')):
        fr, _c = an_curves(entry(folder, nm, idx))
        out.append((len(out), nm[len(pre) + 1:-3], int(round(fr)) + 1))
    return out


def export_move(folder, ident, i, model):
    ""

    c, sc = model['skel']['centre'], model['skel']['size']
    N = [[1 / sc, 0, 0, -c[0] / sc], [0, 1 / sc, 0, -c[1] / sc], [0, 0, 1 / sc, -c[2] / sc], [0, 0, 0, 1]]
    Ni = [[sc, 0, 0, c[0]], [0, sc, 0, c[1]], [0, 0, sc, c[2]], [0, 0, 0, 1]]
    if not ident.startswith('rl_pil_'):
        rig, an, _g = ship_parts(entry(folder, ship_name(folder, ident)))
        end, C = an_curves(an)
        i_, name, frames = moves(folder, ident)[i]
        out = bytearray()
        for f in range(frames):
            for D in rig.moves(C, f if f <= end else 2 * end - f):
                D = _mm(N, _mm(D, Ni))
                out += struct.pack('<12f', *(D[0] + D[1] + D[2]))
        return {'name': name, 'frames': frames, 'joints': len(rig.out), 'fps': 24}, bytes(out)
    pm = next(x for x in pilots(folder) if x[0] == ident)
    idx, pre = index(folder), pm[1].rsplit('_setup', 1)[0]
    i_, name, frames = pilot_moves(folder, ident)[i]
    rig = PilotRig(entry(folder, pm[1] + '_su', idx), entry(folder, pm[1] + '_ge', idx))
    _fr, C = an_curves(entry(folder, f'{pre}_{name}_an', idx))
    out = bytearray()
    for f in range(frames):
        M = rig.moves(C, f)
        for nd in rig.nodes:
            D = _mm(N, _mm(M[nd], Ni))
            out += struct.pack('<12f', *(D[0] + D[1] + D[2]))
    return {'name': name, 'frames': frames, 'joints': len(rig.nodes), 'fps': 30}, bytes(out)


def pilot_meshes(d):
    return [m for o in range(12, len(d) - 28, 4) for m in [mesh_at(d, o, 0, skinned=True)] if m]


def ship_versions(folder):
    ""

    idx, out = index(folder), {}
    for i, e, _t, _g in ships(folder):
        ship = i[3:]
        V = [(i, e, VERSION[e.rsplit('_', 1)[1]])]
        for k in ('ha', 'base', 'wm'):
            n = f'plCraft/{ship}_{k}'
            if n in idx and n != e:
                V.append((f'rl_{ship}_{k}', n, VERSION[k]))
        out[ship] = V
    return out


def names():
    try:
        return json.load(open(NAMES, encoding='utf-8')).get('names') or {}
    except (OSError, ValueError):
        return {}


def entries(folder):
    ""


    S = ships(folder)
    if not S:
        return []
    N, LM = names(), level_models(folder)
    ship_of = {t: i[3:] for i, _e, t, _g in S}
    out = []
    for ship, V in ship_versions(folder).items():
        for i, _e, v in V:
            out.append({'id': i, 'title': f'{SHIPS[ship]} ({v})', 'group': GROUP, 'base': 'rl:' + ship, 'btitle': SHIPS[ship], 'variant': v, 'vkind': 'Version'})
    byname = {}
    for i, _e, _b, t, g in LM:
        nm, gl = N.get(i, (None, None))
        byname.setdefault((nm or t, gl if nm else None), []).append((i, g))
    for (nm, gl), L in byname.items():
        if gl is None:
            out += [{'id': i, 'title': next(t for j, _e, _b, t, _g in LM if j == i), 'group': g} for i, g in L]
            continue
        lab = lambda g, k: g + (f', {k + 1}' if k else '')
        if nm in ship_of:
            seen = {}
            for i, g in L:
                k = seen[g] = seen.get(g, -1) + 1
                out.append({'id': i, 'title': f'{nm} ({lab(g, k)})', 'group': GROUP, 'base': 'rl:' + ship_of[nm], 'btitle': nm,
                            'variant': lab(g, k), 'vkind': 'Version'})
        elif gl in ONE_ENTRY and len(L) > 1:
            seen = {}
            for i, g in L:
                k = seen[g] = seen.get(g, -1) + 1
                out.append({'id': i, 'title': f'{nm} ({lab(g, k)})', 'group': GROUPS[gl], 'base': 'rl:' + nm, 'btitle': nm,
                            'variant': lab(g, k), 'vkind': 'Version'})
        elif len(L) == 1:
            out.append({'id': L[0][0], 'title': nm, 'group': GROUPS[gl]})
        else:
            out += [{'id': i, 'title': f'{nm} {k + 1}', 'group': GROUPS[gl]} for k, (i, _g) in enumerate(L)]
    out += [{'id': i, 'title': t, 'group': GROUPS['C']} for i, _e, t in pilots(folder)]
    for e in out:
        e.update(name=e['id'], kind='rl')
    return out


def title(folder, ident):
    t = next((e['title'] for e in entries(folder) if e['id'] == ident), None)
    return t or next((t for i, _e, t, _g in models(folder) if i == ident), ident)


def group(folder, ident):
    return next((e['group'] for e in entries(folder) if e['id'] == ident), GROUP)




LEVEL_ID = re.compile(r'rl_(l\d\d)_(\d\d(?:c\d\d)?)_([0-9a-f]+)')
PLAIN_MAT = re.compile(r'(lambert|phong|blinn|file|material|default|initialshadinggroup)\d*', re.I)
_LEVELS = {}


def level_index(folder):
    ""
    out, r = {}, os.path.join(folder, 'Rogue2')
    for n in range(100):
        p = os.path.join(r, f'lvlPack{n:02d}.dir')
        if not os.path.isfile(p):
            if n > 9:
                break
            continue
        dat = p[:-4] + '.dat'
        for ln in open(p, encoding='latin-1').read().splitlines()[1:]:
            f = ln.split()
            if len(f) >= 4 and f[1].isdigit() and f[2].isdigit() and not int(f[3]) & 128:
                out[f[0]] = (dat, int(f[1]), int(f[2]))
    return out


def level_entry(li, name):
    dat, off, ln = li[name]
    with open(dat, 'rb') as f:
        f.seek(off); raw = f.read(ln)
    return zlib.decompress(raw) if raw[:2] == b'\x78\xda' else raw


def level_bases(d):
    ""

    a = array.array('I'); a.frombytes(d[:len(d) // 32 * 32])
    if sys.byteorder == 'little':
        a.byteswap()
    bank = d.find(b'SMMJ'); bank = len(d) if bank < 0 else bank
    lim, out = min((len(d) - 0x80) // 32, bank // 32), []
    for k, (z, sz) in enumerate(zip(a[0x10::8], a[0x17::8])):
        if k >= lim:
            break
        if z == 0 and 0 < sz < 0x80000 and mesh_at(d, k * 32 + 0x44, k * 32):
            m = d.find(b'ABME', k * 32)
            if 0 <= m < bank:
                out.append((k * 32, m))
    return out


def hint(d, m):
    ""
    for k in range(min(u32(d, m + 4), 64)):
        nm = d[m + 8 + 0x110 * k:m + 24 + 0x110 * k].split(b'\0')[0]
        if nm and all(48 <= c < 123 for c in nm):
            t = nm.decode('ascii')
            if not PLAIN_MAT.fullmatch(t) and not t.lower().startswith('tex'):
                return t.replace('_', ' ')
    return ''


def level_models(folder):
    ""

    li = level_index(folder)
    if not li:
        return []
    key = (os.path.abspath(folder), tuple(sorted({(p, os.path.getsize(p), int(os.path.getmtime(p))) for p, _o, _n in li.values()})))
    if key in _LEVELS:
        return _LEVELS[key]
    out, seen, num = [], set(), {}
    for name in sorted(li, key=lambda n: (n.split('/')[0], n.split('/')[1])):
        try:
            d = level_entry(li, name)
        except (OSError, zlib.error):
            continue
        lv, part = name.split('/')
        for b, m in level_bases(d):
            n = u32(d, m + 4)
            h = hashlib.sha1(d[b:m + 8 + 0x110 * min(n, 256)]).digest()
            if h in seen:
                continue
            seen.add(h)
            num[lv] = num.get(lv, 0) + 1
            hn = hint(d, m)
            t = f'Level {lv[1:]} - object {num[lv]:03d}' + (f' ({hn})' if hn else '')
            out.append((f'rl_{lv}_{part}_{b:x}', name, b, t, f'Level {lv[1:]}'))
    _LEVELS.clear(); _LEVELS[key] = out
    return out


def extract(folder, ident, out, log=print):
    import capmodel, discmodel, gxtex
    lm = LEVEL_ID.fullmatch(ident)
    m = re.fullmatch(r'rl_(\w+)', ident)
    pm = next((x for x in pilots(folder) if x[0] == ident), None) if ident.startswith('rl_pil_') else None
    if pm:
        idx = index(folder)
        name = pm[1] + '_ge'
        d, base, at = entry(folder, name, idx), 0, 0
        si = entry(folder, pm[1] + '_si', idx)
        pil = name.split('/')[1]
        P = pictures(entry(folder, f'pilots/{pil}_tpi', idx) + entry(folder, f'pilots/{pil}_tpd', idx))
        label, where = f'{pm[2]} (pilot)', ''
    elif lm:
        li = level_index(folder)
        name = f'{lm.group(1)}/{lm.group(2)}'
        if name not in li:
            raise ValueError(f'{ident}: not on this disc')
        d, base = level_entry(li, name), int(lm.group(3), 16)
        if not mesh_at(d, base + 0x44, base):
            raise ValueError(f'{ident}: no model there')
        at = d.find(b'ABME', base)
        s = d.find(b'SMMJ')
        P = pictures(d[s:]) if s >= 0 else {}
        want = {x[4] for x in materials(d, every=True, at=at) if x[4]} - set(P)
        for other in sorted(n for n in li if n.split('/')[0] == lm.group(1) and n != name):
            if not want:
                break
            try:
                t = level_entry(li, other)
            except (OSError, zlib.error):
                continue
            s2 = t.find(b'SMMJ')
            Q = pictures(t[s2:]) if s2 >= 0 else {}
            P.update({h: Q[h] for h in want & set(Q)}); want -= set(Q)
        label = title(folder, ident) if ident in {i for i, *_r in level_models(folder)} else f'Level {lm.group(1)[1:]} - {ident}'
        where = f"Level {lm.group(1)[1:]}"
    else:
        sk = re.fullmatch(r'rl_(\w+?)_(ha|base|wm)', ident)
        if sk and sk.group(1) in SHIPS:
            m = re.fullmatch(r'rl_(\w+?)_(?:ha|base|wm)', ident)
        if not m or m.group(1) not in SHIPS:
            raise ValueError(f'not a Rogue Leader model id: {ident}')
        idx = index(folder)
        name = f'plCraft/{sk.group(1)}_{sk.group(2)}' if sk and sk.group(1) in SHIPS else next((e for i, e, _t, _g in ships(folder) if i == ident), None)
        if name and name not in idx:
            name = None
        if not name:
            raise ValueError(f'{ident}: not on this disc')
        d = entry(folder, name, idx)
        crft = f'plCraft/{m.group(1)}_crft'
        s = d.find(b'SMMJ')
        P = pictures(d[s:]) if s >= 0 else {}
        if name.endswith('_base') and crft in idx:
            P.update(pictures(entry(folder, crft, idx)))
        base, at = data_start(d), 0
        label = f"{SHIPS[m.group(1)]} ({VERSION.get(name.rsplit('_', 1)[1], '')})"
        where = ''
    os.makedirs(out, exist_ok=True)
    M, mats, keys, tex_of = material_of(d, base), materials(si if pm else d, every=True, at=at), {}, {}

    def texture(mi):
        if mi in tex_of:
            return tex_of[mi]
        tex_of[mi] = None
        if mi >= len(mats) or not mats[mi][4] or mats[mi][3] not in gxtex.BLOCK:
            return None
        _n, w, h, fmt, hsh, _c = mats[mi]
        b = P.get(hsh)
        if not b or len(b) < gxtex.tex_bytes(w, h, fmt):
            return None
        raw = b[:gxtex.tex_bytes(w, h, fmt)]
        hit = next((t for t, k in keys.items() if k['tex'] == f'{gxtex.xxh64(raw):016x}'), None)
        if hit:
            tex_of[mi] = hit; return hit
        tid = f'{len(keys) + 1:08x}'
        discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), w, h, gxtex.decode_rgba(raw, w, h, fmt))
        keys[tid] = {'w': w, 'h': h, 'fmt': fmt, 'tex': f'{gxtex.xxh64(raw):016x}', 'tlut': '0' * 16}
        tex_of[mi] = tid
        return tid

    surfaces, cur, ntri = [], {}, 0
    rig = PilotRig(entry(folder, pm[1] + '_su', idx), d) if pm else None
    sr = ship_rig(d) if not pm and not lm else None
    sp = sr if sr and sr[1] and sr[0].curve_slot else None
    if rig:
        rpos = {nd: [rig.rest[nd][r][3] for r in range(3)] for nd in rig.nodes}
    for ms in (pilot_meshes(d) if pm else meshes(d, base)):
        if ms['lod']:
            continue
        mi = M.get(ms['at'], -1)
        tid = texture(mi) if ms['flags'] & F_TEX else None
        textured = bool(tid)
        C = corners(d, ms)
        posof = pos_reader(d, ms, 1 + max((v[0] for _p, vs in C for v in vs), default=0))
        for prim, vs in C:
            for tri in triangles(prim, vs):
                sf = cur.get(mi if textured else ('c', mi))
                if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                    sf = cur[mi if textured else ('c', mi)] = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}
                    if rig or sp:
                        sf['sj'], sf['sw'] = [], []
                    if not textured:
                        col = mats[mi][5] if 0 <= mi < len(mats) else (0, 0, 0, 0)
                        see = col[3] < 255 and not mats[mi][0].lower().startswith('tex') if 0 <= mi < len(mats) else True
                        sf['layers'] = []
                        sf['dif'] = list(GLASS) if see and col[3] == 0 else [round(col[0] / 255, 3), round(col[1] / 255, 3), round(col[2] / 255, 3), round(col[3] / 255, 3) if see else 1.0]
                        if see:
                            sf['see'] = 'xlu'
                    surfaces.append(sf)
                part = sr[0].mesh_out.get(ms['at'] - 0x10 - sr[2], 0) if sr else 0
                for cn in tri:
                    p, n, t = cn[:3]
                    sf['indices'].append(len(sf['positions']) // 3)
                    sf['positions'] += list(sr[0].place(part, posof(p)) if sr else posof(p))
                    if rig:
                        sf.setdefault('_m', []).append((ms['at'], textured))
                    if rig:
                        sid = struct.unpack_from('>10H', d, ms['skin'])[min(cn[3] // 3, 9)]
                        W = rig.E.get(sid)
                        if not W:
                            q = posof(p)
                            W = [(min(rpos, key=lambda nd: sum((rpos[nd][k] - q[k]) ** 2 for k in range(3))), 0, 1.0)]
                        J = [(rig.rank[a], w) for a, _b, w in W if a in rig.rank][:4]
                        sf['sj'] += ([j for j, _w in J] + [0, 0, 0, 0])[:4]
                        sf['sw'] += ([round(w, 4) for _j, w in J] + [0, 0, 0, 0])[:4]
                    if sp:
                        sf['sj'] += [part, 0, 0, 0]; sf['sw'] += [1, 0, 0, 0]
                    nv = [x * NRM_SCALE for x in struct.unpack_from('>3b', d, ms['nrm'] + 3 * n)]
                    if sr:
                        nv = sr[0].turn(part, nv)
                    ln = math.sqrt(sum(x * x for x in nv)) or 1
                    sf['normals'] += [round(x / ln, 4) for x in nv]
                    uv = struct.unpack_from('>2h', d, ms['tex'] + 4 * t) if textured else (0, 0)
                    sf['uvs'] += [round(uv[0] * UV_SCALE, 5), round(uv[1] * UV_SCALE, 5)]
                ntri += 1
    if not surfaces:
        raise ValueError(f'{ident}: no triangles read')
    if rig:
        at = [(si, k) for si, sf in enumerate(surfaces) for k in range(len(sf.get('_m', [])))]
        Pc = [surfaces[si]['positions'][3 * k:3 * k + 3] for si, k in at]
        groups, body = {}, []
        for n, (si, k) in enumerate(at):
            piece, tx = surfaces[si]['_m'][k]
            (body.append(n) if tx else groups.setdefault(piece, []).append(n))
        ys = [p[1] for p in Pc] or [0]
        hg = clothhang.hang(Pc, groups, body, max(ys) - min(ys))
        for n, (si, k) in enumerate(at):
            if n in hg:
                sf = surfaces[si]
                p, nv = clothhang.apply(hg, n, Pc[n], sf['normals'][3 * k:3 * k + 3])
                sf['positions'][3 * k:3 * k + 3] = p; sf['normals'][3 * k:3 * k + 3] = [round(x, 4) for x in nv]
    for sf in surfaces:
        sf.pop('_m', None)
    allp = [v for s in surfaces for v in s['positions']]
    lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        P = s['positions']; s['positions'] = [round((P[i] - c[i % 3]) / sc, 5) for i in range(len(P))]
    if rig or sp:
        skel = {'joints': len(rig.nodes) if rig else len(sp[0].out), 'centre': c, 'size': sc, 'kind': 'rl'}
    res = {'name': label, 'id': ident, **({'level': where} if where else {}), **({'skel': skel} if rig or sp else {}), 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV,
           'from': "the player's own disc (tools/rlmodel.py, Rogue Leader's " + (f"lvlPack {name})" if lm else f"data.dat {name})")}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'rlmodel: {res["name"]}: {ntri} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if len(a) >= 2 and a[0] == 'list':
        for e in entries(a[1]):
            print(f"  {e['id']:22} {e['group']:26} {e['title']}")
        return 0
    if len(a) >= 4 and a[0] == 'extract':
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
