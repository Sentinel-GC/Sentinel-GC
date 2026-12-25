#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""

























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, hashlib, json, math, os, re, struct, sys

RV = 2
DRAW = (0x80, 0x90, 0x98, 0xa0)
NUT_FMT = {4: 14, 5: 8, 6: 9, 10: 1, 11: 5}
NUT_PAL = {1: 1, 2: 2, 3: 0, 11: 0}

PACKS = {24: ('Fox McCloud', 'Characters'), 25: ('Falco Lombardi', 'Characters'), 26: ('Slippy Toad', 'Characters'),
         27: ('Krystal', 'Characters'), 28: ('Peppy Hare', 'Characters'), 29: ('Wolf O\'Donnell', 'Characters'),
         62: ('Falco Lombardi (second set)', 'Characters'), 65: ('Peppy Hare (second set)', 'Characters')}
PACKS.update({n: (f'Soldier (pack {n})', 'Soldiers') for n in range(30, 41)})
PACKS.update({n: (f'Aparoid (pack {n})', 'Enemies') for n in range(42, 52)})
PACKS.update({n: (f'Stage parts (pack {n:02d})', 'Stages') for n in range(0, 24)})
_INDEX = {}


def u32(d, o):
    return struct.unpack_from('>I', d, o)[0]


def packs(folder):
    ""
    out = []
    for p in sorted(glob.glob(os.path.join(folder, 'nud_pack_*.pac'))):
        m = re.search(r'nud_pack_(\d+)\.pac$', p)
        if m:
            out.append((int(m.group(1)), p))
    return out


def entries(d):
    ""
    out, o, k = [], 0, 0
    while o + 0x20 <= len(d) and d[o:o + 4] == b'NPAC':
        size = u32(d, o + 4)
        if d[o + 0x20:o + 0x24] == b'NUDC':
            out.append((k, o + 0x20))
        if size < 0x20:
            break
        o += size; k += 1
    return out


def meshes(d, o):
    n = struct.unpack_from('>H', d, o + 10)[0]
    out = []
    for k in range(min(n, 512)):
        r = o + 0x20 + 0x80 * k
        if r + 0x80 > len(d):
            break
        w = struct.unpack_from('>32I', d, r)
        out.append({'flags': w[5], 'mat': w[8], 'dl': w[22], 'size': w[23],
                    'gid': u32(d, o + w[8] + 4) if 0 < w[8] < len(d) - o - 8 else 0,
                    'uv': (u32(d, o + w[7]), struct.unpack_from('>H', d, o + w[7] + 4)[0]) if 0 < w[7] < len(d) - o - 8 else (0, 0),
                    'arr': [(w[24 + 2 * j], w[25 + 2 * j] >> 16) for j in range(4)]})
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


def layout(d, o, m):
    ""



    (_po, pn), (_no, nn), (co, _cn), _x = m['arr']
    uo = m['uv'][0]
    textured = bool(m.get('gid'))
    for k in (4, 3, 5, 2, 1, 6):
        lay = ['p'] + (['n'] if nn and k >= 2 else [])
        rest = k - len(lay)
        if rest < 0:
            continue
        if textured and uo:
            lay += (['c'] if rest >= 2 else []) + ['t', 'u', 'v', 'w'][:rest - (1 if rest >= 2 else 0)]
        else:
            lay += ['c'] + ['x'] * (rest - 1) if rest else []
        if len(lay) != k:
            continue
        i, end, st, ok, n = o + m['dl'], o + m['dl'] + m['size'], 2 * k, True, 0
        while i < end and ok:
            op = d[i]
            if op == 0:
                i += 1; continue
            if op & 0xf8 not in DRAW or i + 3 > end:
                ok = False; break
            c = struct.unpack_from('>H', d, i + 1)[0]; i += 3
            if i + c * st > end:
                ok = False; break
            for _ in range(c):
                v = struct.unpack_from(f'>{k}H', d, i); i += st
                if v[0] >= pn or (lay[1:2] == ['n'] and v[1] >= nn):
                    ok = False; break
            n += 1
        if ok and n and not any(d[i:end]):
            return tuple(lay)
    return None


def corners(d, o, m):
    ""
    lay = layout(d, o, m)
    if not lay:
        return []
    i, end, out = o + m['dl'], o + m['dl'] + m['size'], []
    while i < end:
        op = d[i]
        if op == 0:
            i += 1; continue
        if op & 0xf8 not in DRAW or i + 3 > end:
            break
        c = struct.unpack_from('>H', d, i + 1)[0]; i += 3
        vs = []
        for _ in range(c):
            vs.append(dict(zip(lay, struct.unpack_from(f'>{len(lay)}H', d, i)))); i += 2 * len(lay)
        out.append((op & 0xf8, vs))
    return out




def nut_pictures(d):
    ""
    if d[:4] != b'NUTC':
        return []
    n, o, out = struct.unpack_from('>H', d, 6)[0], 0x20, []
    for _k in range(n):
        if o + 0x18 > len(d):
            break
        tot, _z, dsz, hsz = struct.unpack_from('>IIIH', d, o)
        npal = struct.unpack_from('>H', d, o + 0x0e)[0]
        w, h = struct.unpack_from('>HH', d, o + 0x14)
        hdr = d[o:o + hsz]; g = hdr.find(b'GIDX')
        gid = u32(hdr, g + 8) if g >= 0 and g + 12 <= len(hdr) else None
        out.append((gid, w, h, NUT_FMT.get(d[o + 0x13]), d[o + hsz:o + hsz + dsz],
                    d[o + hsz + dsz:o + hsz + dsz + 2 * npal] if npal else None, NUT_PAL.get(d[o + 0x12], 2)))
        if tot < 0x18:
            break
        o += tot
    return out


def picture_index(folder):
    ""
    key = ('pics', os.path.abspath(folder))
    if key not in _INDEX:
        idx = {}
        for p in sorted(glob.glob(os.path.join(folder, 'tex_pack_*.nut'))):
            for k, (gid, w, h, *_r) in enumerate(nut_pictures(open(p, 'rb').read())):
                if gid is not None and w and h and gid not in idx:
                    idx[gid] = (p, k)
        _INDEX[key] = idx
    return _INDEX[key]




def _bounds(d, o):
    lo, hi = [1e30] * 3, [-1e30] * 3
    for m in meshes(d, o):
        po, pn = m['arr'][0]
        for i in range(min(pn, 65535)):
            if o + po + 12 * i + 12 > len(d):
                break
            p = struct.unpack_from('>3f', d, o + po + 12 * i)
            for j in range(3):
                lo[j] = min(lo[j], p[j]); hi[j] = max(hi[j], p[j])
    return (lo, hi) if lo[0] <= hi[0] else None


def whole_parts(d, ks):
    ""



    O = dict(entries(d))
    B = {k: _bounds(d, O[k]) for k in ks if k in O}
    size = lambda b: max(b[1][j] - b[0][j] for j in range(3)) or 1
    B = {k: b for k, b in B.items() if b and b[1][1] - b[0][1] > 0.02 * size(b)}
    if not B:
        return []
    S = max(max(b[1][j] for b in B.values()) - min(b[0][j] for b in B.values()) for j in range(3)) or 1
    near = lambda a, b, f: all(abs(a[i][j] - b[i][j]) <= f * S for i in range(2) for j in range(3))
    kinds = []
    for k in sorted(B):
        g = next((g for g in kinds if near(B[g[0]], B[k], 0.05)), None)
        (g.append(k) if g is not None else kinds.append([k]))
    detail = lambda k: sum(m['size'] for m in meshes(d, O[k]))
    pick = [max(g, key=lambda k: (detail(k), -k)) for g in kinds]
    if len(pick) >= 3:
        for k in list(pick):
            rest = [x for x in pick if x != k]
            U = ([min(B[x][0][j] for x in rest) for j in range(3)], [max(B[x][1][j] for x in rest) for j in range(3)])
            if near(B[k], U, 0.03):
                pick.remove(k)
                break
    return sorted(pick) if len(pick) >= 2 else []


def models(folder):
    ""
    P = packs(folder)
    if not P:
        return []
    key = ('list', os.path.abspath(folder), tuple((p, os.path.getsize(p)) for _n, p in P))
    if key in _INDEX:
        return _INDEX[key]
    out, seen = [], set()
    for n, p in P:
        d = open(p, 'rb').read()
        title, group = PACKS.get(n, (f'Pack {n:02d}', 'Other models'))
        k_, at, ok = 0, len(out), []
        for k, o in entries(d):
            if struct.unpack_from('>H', d, o + 8)[0] != 0x0403:
                continue
            M = meshes(d, o)
            if not M or not all(0 < m['size'] and 0 < m['dl'] < u32(d, o + 4) for m in M):
                continue
            ok.append(k)
            h = hashlib.sha1(d[o:o + u32(d, o + 4)]).digest()
            if h in seen:
                continue
            seen.add(h); k_ += 1
            small = group != 'Characters' and sum(m['size'] for m in M) < 200
            out.append((f'nud_{n:02d}_{k:03d}', f'{title} - part {k_:03d}', 'Small parts' if small else group))
        W = whole_parts(d, ok) if group == 'Characters' else []
        if W:
            h = hashlib.sha1(b''.join(hashlib.sha1(d[o:o + u32(d, o + 4)]).digest() for k, o in entries(d) if k in W)).digest()
            if h not in seen:
                seen.add(h); out.insert(at, (f'nud_{n:02d}_whole', f'{title} - whole', group))
    _INDEX[key] = out
    return out


def entries_list(folder):
    ""

    out = []
    for i, t, g in models(folder):
        e = {'id': i, 'name': i, 'title': t, 'group': g, 'kind': 'nud'}
        if g == 'Characters':
            who, _s, part = t.partition(' - ')
            e.update(base='nud:' + who, btitle=who, variant=part.capitalize(), vkind='Part')
        out.append(e)
    return out


def title(folder, ident):
    return next((t for i, t, _g in models(folder) if i == ident), ident)


def group(folder, ident):
    return next((g for i, _t, g in models(folder) if i == ident), 'Other models')


def extract(folder, ident, out, log=print):
    import capmodel, discmodel, gxtex
    m_ = re.fullmatch(r'nud_(\d+)_(\d+|whole)', ident)
    if not m_:
        raise ValueError(f'not a Star Fox Assault model id: {ident}')
    n = int(m_.group(1))
    p = os.path.join(folder, f'nud_pack_{n:02d}.pac')
    d = open(p, 'rb').read()
    O = dict(entries(d))
    if m_.group(2) == 'whole':
        ks = whole_parts(d, [k for k, o in entries(d) if struct.unpack_from('>H', d, o + 8)[0] == 0x0403])
    else:
        ks = [int(m_.group(2))] if int(m_.group(2)) in O else []
    if not ks:
        raise ValueError(f'{ident}: no model there')
    os.makedirs(out, exist_ok=True)
    PI, keys, tex_of, nutc = picture_index(folder), {}, {}, {}

    def texture(gid):
        if gid in tex_of:
            return tex_of[gid]
        tex_of[gid] = None
        if gid not in PI:
            return None
        tp, ti = PI[gid]
        if tp not in nutc:
            nutc[tp] = nut_pictures(open(tp, 'rb').read())
        _g, w, h, fmt, px, pal, pf = nutc[tp][ti]
        if fmt not in gxtex.BLOCK or len(px) < gxtex.tex_bytes(w, h, fmt):
            return None
        raw = px[:gxtex.tex_bytes(w, h, fmt)]
        tid = f'{len(keys) + 1:08x}'
        discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), w, h, gxtex.decode_rgba(raw, w, h, fmt, pal, pf))
        keys[tid] = {'w': w, 'h': h, 'fmt': fmt, 'tex': f'{gxtex.xxh64(raw):016x}', 'tlut': f'{gxtex.tlut_hash(raw, fmt, pal or b""):016x}'}
        tex_of[gid] = tid
        return tid

    surfaces, ntri = [], 0
    for o, m in ((O[k], m) for k in ks for m in meshes(d, O[k])):
        gid = m['gid']
        tid = texture(gid) if gid else None
        (po, pn), (no, nn), _c, _x = m['arr']
        uvo, uvn = m['uv']
        sf = None
        for prim, vs in corners(d, o, m):
            for tri in triangles(prim, vs):
                if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                    sf = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}
                    if not tid:
                        sf['layers'] = []; sf['dif'] = [0.8, 0.8, 0.8, 1.0]
                    surfaces.append(sf)
                P = [struct.unpack_from('>3f', d, o + po + 12 * min(v['p'], max(pn - 1, 0))) for v in tri]
                fn = [(P[1][1] - P[0][1]) * (P[2][2] - P[0][2]) - (P[1][2] - P[0][2]) * (P[2][1] - P[0][1]),
                      (P[1][2] - P[0][2]) * (P[2][0] - P[0][0]) - (P[1][0] - P[0][0]) * (P[2][2] - P[0][2]),
                      (P[1][0] - P[0][0]) * (P[2][1] - P[0][1]) - (P[1][1] - P[0][1]) * (P[2][0] - P[0][0])]
                ln = math.sqrt(sum(x * x for x in fn)) or 1
                for v, q in zip(tri, P):
                    sf['indices'].append(len(sf['positions']) // 3)
                    sf['positions'] += list(q)
                    if nn and 'n' in v:
                        nv = struct.unpack_from('>3f', d, o + no + 12 * min(v['n'], nn - 1))
                        l2 = math.sqrt(sum(x * x for x in nv)) or 1
                        sf['normals'] += [round(x / l2, 4) for x in nv]
                    else:
                        sf['normals'] += [round(x / ln, 4) for x in fn]
                    uv = struct.unpack_from('>2f', d, o + uvo + 8 * min(v['t'], max(uvn - 1, 0))) if 't' in v and uvo and tid else (0, 0)
                    sf['uvs'] += [round(uv[0], 5), round(uv[1], 5)]
                ntri += 1
    if not surfaces:
        raise ValueError(f'{ident}: no triangles read')
    allp = [v for s in surfaces for v in s['positions']]
    lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        P = s['positions']; s['positions'] = [round((P[i] - c[i % 3]) / sc, 5) for i in range(len(P))]
    res = {'name': title(folder, ident), 'id': ident, 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV,
           'from': f"the player's own disc (tools/nudmodel.py, Star Fox Assault's nud_pack_{n:02d}.pac)"}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'nudmodel: {res["name"]}: {ntri} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if len(a) >= 2 and a[0] == 'list':
        for i, t, g in models(a[1]):
            print(f'  {i:14} {g:14} {t}')
        return 0
    if len(a) >= 4 and a[0] == 'extract':
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    import clierr; clierr.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
