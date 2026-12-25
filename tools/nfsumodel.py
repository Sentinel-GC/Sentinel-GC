#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, re, struct, sys

RV = 5
PAINT = [0.70, 0.73, 0.78, 1.0]
GLASS = [0.06, 0.07, 0.09, 0.8]


def bhash(s):
    ""
    h = 0xFFFFFFFF
    for c in s.encode('latin-1'):
        h = (h * 33 + c) & 0xFFFFFFFF
    return h


def look_of(h, car):
    ""
    if h is None or h in (bhash(car + '_SKIN1'), bhash(car + '_SKIN2')):
        return {'dif': PAINT}
    if h in (bhash('WINDOW_FRONT'), bhash('WINDOW_REAR'), bhash('WINDOW_LEFT'), bhash('WINDOW_RIGHT'), bhash(car + '_WINDOW'),
             bhash('WINDOW_LEFT_FRONT'), bhash('WINDOW_LEFT_REAR'), bhash('WINDOW_RIGHT_FRONT'), bhash('WINDOW_RIGHT_REAR')):
        return {'dif': GLASS, 'see': 'xlu'}
    return {'dif': [0.25, 0.25, 0.27, 1.0]}
SOLID, SOLID_HEAD, SOLID_TEX, MESH = 0x80134010, 0x134011, 0x134012, 0x80134100
MESH_HEAD, MESH_STRIPS, MESH_DATA = 0x134800, 0x134801, 0x134802


def jdlz(src):
    ""

    if src[:4] != b'JDLZ':
        raise ValueError('not JDLZ')
    n = struct.unpack('<I', src[8:12])[0]
    out = bytearray(); i = 16; f1 = f2 = 1
    while i < len(src) and len(out) < n:
        if f1 == 1:
            f1 = src[i] | 0x100; i += 1
        if f2 == 1:
            f2 = src[i] | 0x100; i += 1
        if f1 & 1:
            a, c = src[i], src[i + 1]; i += 2
            if f2 & 1:
                ln, back = (c | ((a & 0xF0) << 4)) + 3, (a & 0x0F) + 1
            else:
                back, ln = (c | ((a & 0xE0) << 3)) + 17, (a & 0x1F) + 3
            if back > len(out):
                raise ValueError('JDLZ copy before the start')
            for _ in range(ln):
                out.append(out[-back])
            f2 >>= 1
        else:
            out.append(src[i]); i += 1
        f1 >>= 1
    return bytes(out[:n])


def chunks(b, o, end):
    while o + 8 <= end:
        cid, sz = struct.unpack('<II', b[o:o + 8])
        if o + 8 + sz > end:
            return
        yield o, cid, sz
        o += 8 + sz


def skip11(b, o):
    while o < len(b) and b[o] == 0x11:
        o += 1
    return o


def solids(b):
    ""
    out = []
    for o, cid, sz in chunks(b, 0, len(b)):
        if cid & 0x80000000:
            for o2, c2, s2 in chunks(b, o + 8, o + 8 + sz):
                if c2 == SOLID:
                    d = {c: (x, s) for x, c, s in chunks(b, o2 + 8, o2 + 8 + s2)}
                    if SOLID_HEAD in d:
                        h = d[SOLID_HEAD][0] + 8
                        out.append((b[h + 0x94:h + 0xB0].split(b'\0')[0].decode('latin-1'), d))
    return out


def mesh(b, d):
    ""
    if MESH not in d:
        return [], [], []
    mo, ms = d[MESH]
    md = {c: (x, s) for x, c, s in chunks(b, mo + 8, mo + 8 + ms)}
    if not all(k in md for k in (MESH_HEAD, MESH_STRIPS, MESH_DATA)):
        return [], [], []
    hp = skip11(b, md[MESH_HEAD][0] + 8)
    _magic, nrec, _nv, _end, po, _co, no, uo = struct.unpack('>IHHIIIII', b[hp:hp + 28])
    base, rp = skip11(b, md[MESH_DATA][0] + 8), skip11(b, md[MESH_STRIPS][0] + 8)
    npos, nuv = max(0, (no - po) // 12), max(0, (_co - uo) // 4)
    P = [struct.unpack('>3f', b[base + po + 12 * i:base + po + 12 * i + 12]) for i in range(npos)]
    U = [struct.unpack('>2h', b[base + uo + 4 * i:base + uo + 4 * i + 4]) for i in range(nuv)]
    S = []
    for r in range(nrec):
        off, sz, _z, cnt, _grp, slot = struct.unpack('>IHHBBB', b[rp + 16 * r:rp + 16 * r + 11])


        if not cnt or sz % cnt or (sz // cnt) not in (4, 8):
            continue
        st = sz // cnt; fmt = '>4H' if st == 8 else '>4B'
        S.append((slot, [struct.unpack(fmt, b[base + off + st * k:base + off + st * (k + 1)]) for k in range(cnt)]))
    return P, U, S


def tpk(path):
    ""
    try:
        b = open(path, 'rb').read()
    except OSError:
        return {}
    out, where = {}, {}
    for o, cid, sz in chunks(b, 0, len(b)):
        if not cid & 0x80000000:
            continue
        for o2, c2, s2 in chunks(b, o + 8, o + 8 + sz):
            if not c2 & 0x80000000:
                continue
            for o3, c3, s3 in chunks(b, o2 + 8, o2 + 8 + s2):
                if c3 == 0x33310003:
                    for k in range(s3 // 20):
                        h, off, csz, _f = struct.unpack('<IIII', b[o3 + 8 + 20 * k:o3 + 24 + 20 * k])
                        where[h] = (off, csz)
                elif c3 == 0x33310004:
                    for k in range(s3 // 124):
                        e = o3 + 8 + 124 * k
                        nm = b[e + 0x0C:e + 0x24].split(b'\0')[0].decode('latin-1')
                        h, = struct.unpack('<I', b[e + 0x24:e + 0x28]); w, hh = struct.unpack('<HH', b[e + 0x44:e + 0x48])
                        out[h] = [nm, w, hh, b[e + 0x4A], None]
    for h, v in out.items():
        if h in where:
            off, csz = where[h]
            v[4] = (b, off, csz)
    return out


def picture(t):
    ""
    import gxtex
    nm, w, h, f, src = t
    if not src or not w or not h:
        return None
    b, off, csz = src
    raw = jdlz(b[off:off + csz])
    if f == 0x22:
        return gxtex.decode_rgba(raw, w, h, 14, b'', 2), raw[:w * h // 2], 14
    if f in (0x08, 0x80):
        return gxtex.decode_rgba(raw[:w * h], w, h, 9, raw[w * h:w * h + 512], 2), raw[:w * h], 9
    return None


def car_dirs(folder):
    c = os.path.join(folder, 'CARS')
    return sorted(d for d in os.listdir(c) if os.path.isfile(os.path.join(c, d, 'GEOMETRY.BIN'))
                  and d.upper() != 'WHEELS') if os.path.isdir(c) else []


def models(folder):
    return [('nfsu_' + hashlib.sha1(f'CARS/{d}'.encode()).hexdigest()[:12], f'CARS/{d}/GEOMETRY.BIN', d) for d in car_dirs(folder)]


def title(rel, car):
    return car.replace('_', ' ').title() if car.isalpha() and len(car) > 4 else car.replace('_', ' ')


def group(rel, car):
    return 'Cars'


TRIM = (('k', 'kit'), ('w', 'wide'), ('s', 'spoiler'), ('h', 'hood'), ('r', 'roof'))


def split_ident(ident):
    ""
    base, *rest = ident.split('.')
    names = dict(TRIM); opts = {}
    for t in rest:
        m = re.fullmatch(r'([kwshr])(\d{1,2})', t)
        if m and int(m.group(2)):
            opts[names[m.group(1)]] = int(m.group(2))
    return base, opts


def trim_ident(base, opts):
    ""
    return base + ''.join(f'.{k}{int(opts[n]):02d}' for k, n in TRIM if opts.get(n))


def trims(S):
    ""



    out = {'kit': set(), 'wide': set(), 'spoiler': set(), 'hood': set(), 'roof': set()}
    for nm, _d in S:
        m = re.search(r'_KIT(\d\d)_(FRONT_BUMPER|REAR_BUMPER|SKIRT)', nm)
        if m and m.group(1) != '00':
            out['kit'].add(int(m.group(1)))
        m = re.search(r'_KITW(\d\d)_BODY', nm)
        if m:
            out['wide'].add(int(m.group(1)))
        m = re.search(r'_STYLE(\d\d)_(SPOILER|HOOD|ROOF)', nm)
        if m:
            out[m.group(2).lower()].add(int(m.group(1)))
    return {k: sorted(v) for k, v in out.items()}


def stock_parts(S, opts=None):
    ""


    o = opts or {}
    swap = []
    if o.get('kit'):
        swap += [(f'_KIT00_{p}', f'_KIT{o["kit"]:02d}_{p}') for p in ('FRONT_BUMPER', 'REAR_BUMPER', 'SKIRT')]
    if o.get('wide'):
        swap += [('_KIT00_BODY', f'_KITW{o["wide"]:02d}_BODY')]
    for k, part in (('spoiler', 'SPOILER'), ('hood', 'HOOD'), ('roof', 'ROOF')):
        if o.get(k):
            swap += [(f'_KIT00_{part}', f'_STYLE{o[k]:02d}_{part}')]
    drop = [a for a, _b in swap]; take = [b for _a, b in swap]
    best = {}
    for nm, d in S:
        if re.search(r'_[BCD]$', nm):
            continue
        mine = any(t in nm for t in take)
        if not mine and (not re.search(r'_(BASE|KIT00)_', nm) or any(a in nm for a in drop)):
            continue
        key = re.sub(r'_A$', '', nm)
        nrec = len(mesh_strips_count(d))
        if key not in best or nrec > best[key][0]:
            best[key] = (nrec, nm, d)
    return [(nm, d) for _n, nm, d in best.values()]


CAR_INFO = 0x34600


def car_wheels(folder, car, wide=False):
    ""



    try:
        b = open(os.path.join(folder, 'GLOBAL', 'GLOBALB.BUN'), 'rb').read()
    except OSError:
        return []
    for o, cid, sz in chunks(b, 0, len(b)):
        if cid != CAR_INFO:
            continue
        seg = b[o + 8:o + 8 + sz]
        m = re.search(rb'CARS\\' + re.escape(car.encode('latin-1')) + rb'\\GEOMETRY\.BIN\x00', seg)
        if not m or m.start() < 0x40 or m.start() + 0xE0 + 0xC0 > len(seg):
            return []
        p = m.start() - 0x40 + 0x120
        W = [struct.unpack('<8f', seg[p + 0x30 * i:p + 0x30 * i + 32]) for i in range(4)]
        if not all(0.1 < w[4] < 1.0 and abs(w[0]) < 6 and abs(w[1]) < 2 for w in W):
            return []
        if wide:
            return [(w[0], w[7] if abs(w[7]) > abs(w[1]) and abs(w[7]) < 2 else w[1], w[2], w[4], w[5]) for w in W]
        return [(w[0], w[1], w[2], w[4], w[5]) for w in W]
    return []


PART_TABLE, PART_ATTRS = 0x34604, 0x34605
PAINT_SLOT = 0x1E
PAINT_KINDS = {bhash('GLOSS'): 'Gloss', bhash('METAL'): 'Metallic', bhash('PEARL'): 'Pearl'}
CAR_PAINT_AT = 0xC5C


def paints(folder):
    ""



    try:
        b = open(os.path.join(folder, 'GLOBAL', 'GLOBALB.BUN'), 'rb').read()
    except OSError:
        return []
    T = A = None
    for o, cid, sz in chunks(b, 0, len(b)):
        if cid & 0x80000000:
            for o2, c2, s2 in chunks(b, o + 8, o + 8 + sz):
                if c2 == PART_TABLE:
                    T = (o2 + 8, s2)
                elif c2 == PART_ATTRS:
                    A = (o2 + 8, s2)
    if not T or not A:
        return []
    R, G, B = bhash('RED'), bhash('GREEN'), bhash('BLUE')
    out = []
    for k in range(T[1] // 0x30):
        r = b[T[0] + 0x30 * k:T[0] + 0x30 * k + 0x30]
        h, kind = struct.unpack('<II', r[8:16])
        if r[16] != PAINT_SLOT or kind not in PAINT_KINDS:
            continue
        ai, = struct.unpack('<I', r[20:24]); n, = struct.unpack('<I', r[28:32])
        at = {}
        for j in range(ai, ai + n):
            if (j + 1) * 8 <= A[1]:
                a, v = struct.unpack('<II', b[A[0] + 8 * j:A[0] + 8 * j + 8])
                at.setdefault(a, v)
        if all(c in at and at[c] < 256 for c in (R, G, B)):
            out.append((h, PAINT_KINDS[kind], r[17], (at[R], at[G], at[B])))
    return out


def car_paint(folder, car):
    ""

    try:
        b = open(os.path.join(folder, 'GLOBAL', 'GLOBALB.BUN'), 'rb').read()
    except OSError:
        return None
    for o, cid, sz in chunks(b, 0, len(b)):
        if cid != CAR_INFO:
            continue
        seg = b[o + 8:o + 8 + sz]
        m = re.search(rb'CARS\\' + re.escape(car.encode('latin-1')) + rb'\\GEOMETRY\.BIN\x00', seg)
        if not m or m.start() < 0x40 or m.start() - 0x40 + CAR_PAINT_AT + 4 > len(seg):
            return None
        return struct.unpack('<I', seg[m.start() - 0x40 + CAR_PAINT_AT:m.start() - 0x40 + CAR_PAINT_AT + 4])[0]
    return None


def paint_list(folder, car):
    ""
    P = paints(folder); f = car_paint(folder, car)
    return [[k, '#%02x%02x%02x' % c] for _h, k, _l, c in P], next((i for i, p in enumerate(P) if p[0] == f), 0)


def wheel_spots(pts, radius):
    ""



    if not pts:
        return []
    W = max(abs(p[1]) for p in pts); z0 = min(p[2] for p in pts)
    low = {}
    for x, y, z in pts:
        if abs(y) > 0.75 * W:
            k = round(x * 20); low[k] = min(low.get(k, 9e9), z)
    up = sorted(k for k, z in low.items() if z > z0 + 0.25)
    axles = []
    for side in (1, -1):
        ks = sorted((k for k in up if k * side > 4), key=lambda v: -v * side)
        run = []
        for k in ks:
            if run and abs(k - run[-1]) > 2:
                if len(run) >= 6 and sum(1 for q in run if low[q] > z0 + 0.45) >= 3:
                    break
                run = []
            run.append(k)
        if len(run) < 6:
            return []
        top = max(low[q] for q in run)
        crown = [q for q in run if low[q] > top - 0.04]
        axles.append(sum(crown) / len(crown) / 20)
    zc = z0 + radius
    return [(ax, sy * W, zc, sy > 0) for ax in axles for sy in (1, -1)]



def place_wheels(WP, WS, spots):
    ""

    out = []
    for x, yo, z, mir, k in spots:
        P2 = [(p[0] * k + x, (-p[1] if mir else p[1]) * k + yo, p[2] * k + z) for p in WP]
        S2 = [(sl, V) for sl, V in WS] if not mir else [(sl, [V[0]] + V) for sl, V in WS]
        out.append((P2, S2))
    return out


def mesh_strips_count(d):
    return [0] * (d[MESH][1] // 64 if MESH in d else 0)


def extract(folder, ident, out, log=print):
    import capmodel, discmodel, gxtex
    base, opts = split_ident(ident)
    hit = next(((rel, c) for i, rel, c in models(folder) if i == base), None)
    if not hit:
        raise ValueError(f'no NFSU car {ident}')
    rel, car = hit
    b = open(os.path.join(folder, rel), 'rb').read()
    parts = stock_parts(solids(b), opts)
    wheel = [p for p in parts if '_WHEEL' in p[0]]
    parts = [p for p in parts if '_WHEEL' not in p[0]]
    if wheel:
        body = [q for nm, d in parts if 'ENGINE' not in nm for q in mesh(b, d)[0]]
        WP, WU, WS = mesh(b, wheel[0][1])
        r = max((abs(p[0]) for p in WP), default=0)
        CW = car_wheels(folder, car, bool(opts.get('wide')))


        spots = [(x, y, z, y > 0, rr / r if r else 1) for x, y, z, rr, _w in CW] or \
                [(x, y - 0.06 * (1 if y > 0 else -1), z, mir, 1) for x, y, z, mir in wheel_spots(body, r)]
        for i, (P2, S2) in enumerate(place_wheels(WP, WS, spots)):
            parts.append((f'{wheel[0][0]}#{i}', {'_mesh': (P2, WU, S2), **wheel[0][1]}))
    pics = {**tpk(os.path.join(folder, 'CARS', 'TEXTURES.BIN')), **tpk(os.path.join(folder, 'CARS', 'WHEELS', 'TEXTURES.BIN')),
            **tpk(os.path.join(folder, 'CARS', car, 'TEXTURES.BIN'))}
    PL, p0 = paint_list(folder, car)
    body = [round(int(PL[p0][1][i:i + 2], 16) / 255, 4) for i in (1, 3, 5)] + [1.0] if PL else PAINT
    os.makedirs(out, exist_ok=True)
    surfaces, keys, tex_id = [], {}, {}
    for nm, d in parts:
        P, U, S = d['_mesh'] if '_mesh' in d else mesh(b, d)
        th = d.get(SOLID_TEX)
        hashes = [struct.unpack('<I', b[th[0] + 8 + 8 * k:th[0] + 12 + 8 * k])[0] for k in range(th[1] // 8)] if th else []
        by_tex = {}
        for slot, V in S:
            h = hashes[slot] if slot < len(hashes) else None
            if h not in tex_id:
                tex_id[h] = None
                if h in pics:
                    try:
                        r = picture(pics[h])
                    except (ValueError, IndexError, struct.error):
                        r = None
                    if r:
                        tid = f'{len(tex_id):08x}'; px, raw, fmt = r
                        discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), pics[h][1], pics[h][2], px)
                        keys[tid] = {'w': pics[h][1], 'h': pics[h][2], 'fmt': fmt, 'tex': f'{gxtex.xxh64(raw):016x}', 'tlut': '0' * 16}
                        tex_id[h] = tid
            for k in range(len(V) - 2):
                t = (V[k], V[k + 1], V[k + 2]) if k % 2 == 0 else (V[k + 1], V[k], V[k + 2])
                if len({c[0] for c in t}) < 3 or any(c[0] >= len(P) for c in t):
                    continue
                by_tex.setdefault((tex_id[h], None if tex_id[h] else h), []).append([(P[c[0]], U[c[3]] if c[3] < len(U) else (0, 0)) for c in t])
        for (tid, lk), tris in by_tex.items():
            sf = None
            for corner in tris:
                if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                    sf = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}; surfaces.append(sf)
                    if not tid:
                        L = look_of(lk, car); sf['dif'] = L['dif']; sf['layers'] = []
                        if L['dif'] is PAINT:
                            sf['dif'] = body; sf['paint'] = True
                        if L.get('see'):
                            sf['see'] = L['see']
                p = [c[0] for c in corner]
                u = [p[1][i] - p[0][i] for i in range(3)]; w = [p[2][i] - p[0][i] for i in range(3)]
                nv = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
                ln = math.sqrt(sum(a * a for a in nv)) or 1
                for pos, uv in corner:
                    sf['indices'].append(len(sf['positions']) // 3)
                    sf['positions'] += [float(v) for v in pos]; sf['uvs'] += [uv[0] / 4096, uv[1] / 4096]
                    sf['normals'] += [round(a / ln, 4) for a in nv]
    if not surfaces:
        raise ValueError(f'{rel}: no triangles read')
    allp = [v for s in surfaces for v in s['positions']]
    lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        P2 = s['positions']; s['positions'] = [round(v, 5) for i in range(0, len(P2), 3)
                                               for v in ((P2[i] - c[0]) / sc, (P2[i + 2] - c[2]) / sc, -(P2[i + 1] - c[1]) / sc)]
        N = s['normals']; s['normals'] = [v for i in range(0, len(N), 3) for v in (N[i], N[i + 2], -N[i + 1])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
    res = {'name': title(rel, car), 'id': ident, 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV,
           'paints': PL, 'paint': p0,
           'from': "the player's own disc (tools/nfsumodel.py, EA bChunk geometry + TPK pictures)"}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'nfsumodel: {res["name"]}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if len(a) >= 2 and a[0] == 'list':
        for i, rel, c in models(a[1]):
            print(i, rel, title(rel, c))
        return 0
    if len(a) >= 4 and a[0] == 'extract':
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
