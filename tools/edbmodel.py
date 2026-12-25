#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""





































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, math, os, re, struct, sys

RV = 1
LIST_V = 2
MARK = b'\xb0\x00\x00\x0c\x00\x00\x00\x0f'
PLACED = True
HIDDEN = 0x10
GLOW = 0x200
SKY = 0x2a
SKY_FLAG = 0x2
GX_FMT = {8: 14, 7: 6}
LEVEL_KIND, GROUPS = 1, {0: 'Weapons and items', 2: 'Characters and objects', 11: 'Weapons and items'}
WHOLE = 'Whole levels'


def u32(d, o):
    return struct.unpack('>I', d[o:o + 4])[0]




def chunks(d):
    ""
    h, n = struct.unpack('>II', d[:8]); p = 0x20; o = h + 0x20; out = []
    for _ in range(n):
        sz = struct.unpack('<I', d[p:p + 4])[0]; k = d[p + 4]; e = d.index(b'\0', p + 5)
        out.append((d[p + 5:e].decode('latin-1'), o, sz, k)); p = e + 1; o += sz
    if o != len(d):
        raise ValueError('the chunk table does not cover the file')
    return out


def meshes(d, lo, hi):
    ""

    out, i = [], d.find(MARK, lo)
    while 0 <= i < hi:
        f = i + 4
        if f + 0x90 <= len(d):
            ok = u32(d, f + 0x18) < 256 and u32(d, f + 0x1c) < 200000 and u32(d, f + 0x20) < 200000
            offs = [f + u32(d, f + k) for k in range(0x70, 0x90, 4)]
            if ok and all(0 < x < len(d) for x in offs):
                out.append(f)
        i = d.find(MARK, i + 1)
    return out


def mesh_name(d, f):
    return d[f + 4:f + 0x18].split(b'\0')[0].decode('latin-1')


def mesh(d, f):
    ""

    ng, nc, npos = u32(d, f + 0x18), u32(d, f + 0x1c), u32(d, f + 0x20)
    o = [f + u32(d, f + k) for k in range(0x70, 0x90, 4)]
    sh, ush = u32(d, f + 0x58), u32(d, f + 0x5c)
    mid = struct.unpack('>3f', d[f + 0x60:f + 0x6c])
    if sh == 0xFFFFFFFF:
        pos = [struct.unpack('>3f', d[o[3] + 16 * i:o[3] + 16 * i + 12]) for i in range(npos)]
        nrm = None
    elif sh < 32:
        s = 2.0 ** (sh - 16)
        raw = [struct.unpack('>6h', d[o[3] + 12 * i:o[3] + 12 * i + 12]) for i in range(npos)]
        pos = [(r[0] * s + mid[0], r[1] * s + mid[1], r[2] * s + mid[2]) for r in raw]
        nrm = [(r[3] / 16384, r[4] / 16384, r[5] / 16384) for r in raw]
    else:
        raise ValueError(f'{mesh_name(d, f)}: position scale {sh}')
    us = 2.0 ** (ush - 16) if ush < 32 else 1.0 / 4096
    groups = [struct.unpack('>3H', d[o[0] + 20 * g:o[0] + 20 * g + 6]) for g in range(ng)]
    nstrips = sum(g[0] & 0xFFF for g in groups)
    lens = struct.unpack(f'>{nstrips}H', d[o[1]:o[1] + 2 * nstrips])
    pidx = struct.unpack(f'>{nc}H', d[o[2]:o[2] + 2 * nc])
    tidx = struct.unpack(f'>{nc}H', d[o[4]:o[4] + 2 * nc])
    nuv = max(tidx) + 1 if tidx else 0
    uv = [(a * us, b * us) for a, b in (struct.unpack('>2h', d[o[5] + 4 * i:o[5] + 4 * i + 4]) for i in range(nuv))]
    tris, k, c = [], 0, 0
    for ns, _nt, slot in groups:
        for _ in range(ns & 0xFFF):
            n = lens[k] + 2; k += 1
            for j in range(n - 2):
                a, b, e = c + j, c + j + 1, c + j + 2
                if j & 1:
                    a, b = b, a
                if len({pidx[a], pidx[b], pidx[e]}) == 3:
                    tris.append(((pidx[a], tidx[a]), (pidx[b], tidx[b]), (pidx[e], tidx[e]), slot))
            c += n
    if c != nc:
        raise ValueError(f'{mesh_name(d, f)}: strips use {c} corners of {nc}')
    return {'name': mesh_name(d, f), 'flags': u32(d, f + 0x30), 'pos': pos, 'nrm': nrm, 'uv': uv, 'tris': tris}




def _hdr_ok(d, p, w, h):
    if p + 0x60 > len(d):
        return False
    W, H = struct.unpack('>HH', d[p + 0x1c:p + 0x20])
    return W == w and H == h and 0 < u32(d, p + 0x18) < 0x400000 and u32(d, p + 0x20) < 32 and u32(d, p + 0x38) < 16


def textures(d, o):
    ""
    nt = u32(d, o + 0x14)
    ent = [struct.unpack('>4H', d[o + 0x1c + 12 * e:o + 0x24 + 12 * e]) for e in range(nt)]
    p, out = o + 0x1c + 12 * nt, []
    for e, (_id, w1, h1, _x) in enumerate(ent):
        hit = next((p + a for a in range(0, 0x40000 if not out else 0x800, 4) if _hdr_ok(d, p + a, w1 + 1, h1 + 1)), None)
        if hit is None:
            out.append((None, False)); continue
        sz = u32(d, hit + 0x18); nx = ent[e + 1] if e + 1 < nt else None
        if nx and any(_hdr_ok(d, hit + 0x5c + a, nx[1] + 1, nx[2] + 1) for a in range(0, 0x20, 4)) and \
                not any(_hdr_ok(d, hit + 0x5c + sz + a, nx[1] + 1, nx[2] + 1) for a in range(0, 0x40, 4)):
            out.append((hit, False)); p = hit + 0x5c
        else:
            out.append((hit, True)); p = hit + 0x5c + sz
    return out


def tex_format(d, r):
    ""

    f, fl = u32(d, r + 0x20), u32(d, r + 0x24)
    w, h = struct.unpack('>HH', d[r + 0x1c:r + 0x20])
    g = GX_FMT.get(f) or (5 if f == 6 and fl & 0xC0000000 else 4 if f == 6 else None)
    return g, w, h, d[r + 4:r + 0x14].split(b'\0')[0].decode('latin-1')


def level_textures(d):
    ""


    import gxtex
    out, seen = [], set()
    for n, o, _s, _k in chunks(d):
        if not (n.startswith('01') and u32(d, o + 4) == 0x1400000e):
            continue
        for r, has in textures(d, o):
            if not r or not has:
                continue
            g, w, h, _nm = tex_format(d, r)
            if g is None:
                continue
            raw = d[r + 0x5c:r + 0x5c + gxtex.tex_bytes(w, h, g)]
            name = f'tex1_{w}x{h}_{gxtex.xxh64(raw):016x}_{g}.png'
            if name in seen:
                continue
            try:
                px = gxtex.decode_rgba(raw, w, h, g)
            except (ValueError, KeyError, IndexError):
                continue
            seen.add(name); out.append((name, w, h, px))
    return out


def disc_textures(folder, out, levels=None):
    ""

    import discmodel
    os.makedirs(out, exist_ok=True)
    names = set()
    for d in (levels if levels is not None else (unpacked(folder, lid) for lid, _p in level_files(folder))):
        for name, w, h, px in level_textures(d):
            if name not in names:
                discmodel.write_png(os.path.join(out, name), w, h, px); names.add(name)
    return names




def things(d, o, s, nmesh):
    ""
    out, p = [], d.find(b'\xff\xff\xff\xff', o)
    while 0 <= p < o + s - 0x40:
        if p % 4 == 0 and p >= o + 4:
            x, cls = u32(d, p - 4), u32(d, p + 4)
            if cls < 0x10000 and (x >> 16) < nmesh:
                sc = struct.unpack('>3f', d[p + 0x30:p + 0x3c])
                t = struct.unpack('>3f', d[p + 0x14:p + 0x20]); q = struct.unpack('>4f', d[p + 0x20:p + 0x30])
                if all(0.001 < abs(v) < 1000 for v in sc) and all(abs(v) < 7 for v in t) and abs(sum(v * v for v in q) - 1) < 0.01:
                    out.append((x >> 16, cls, struct.unpack('>3f', d[p + 8:p + 0x14]), t, sc))
                    p = d.find(b'\xff\xff\xff\xff', p + 0x40); continue
        p = d.find(b'\xff\xff\xff\xff', p + 1)
    return out


def turn_matrix(t):
    ""

    a, b, c = t
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    X = ((1, 0, 0), (0, ca, -sa), (0, sa, ca)); Y = ((cb, 0, sb), (0, 1, 0), (-sb, 0, cb)); Z = ((cc, -sc, 0), (sc, cc, 0), (0, 0, 1))
    mul = lambda A, B: tuple(tuple(sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)) for i in range(3))
    return mul(mul(X, Y), Z)




def level_names(folder):
    ""
    out, mission = {}, ''
    try:
        txt = open(os.path.join(folder, 'common', 'def_Startup.cfg'), encoding='latin-1').read()
    except OSError:
        return out
    for line in txt.splitlines():
        m = re.match(r'\s*//\s*(.+?)\s*$', line)
        if m and 'LoadMap' not in m.group(1) and 'load first' not in m.group(1):
            mission = m.group(1); continue
        m = re.match(r'\s*\[LoadMap:0x([0-9a-fA-F]+)\]\s+HT_Level_(\w+)', line)
        if m:
            nm = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', m.group(2)).replace('_', ' ')
            out.setdefault(int(m.group(1), 16), (mission, nm))
        elif not line.strip():
            if mission and out and list(out.values())[-1][0] == mission:
                mission = ''
    return out


def level_files(folder):
    ""
    g = os.path.join(folder, 'gc')
    out = []
    for f in sorted(os.listdir(g)) if os.path.isdir(g) else []:
        m = re.fullmatch(r'(07000[0-9a-fA-F]{3})\.bin', f)
        if m:
            try:
                with open(os.path.join(g, f), 'rb') as h:
                    if h.read(3) == b'EDL':
                        out.append((int(m.group(1), 16), os.path.join(g, f)))
            except OSError:
                pass
    return out


def cache_dir(folder):
    import guestunpack
    game = guestunpack.game_of_files(folder)
    gd = guestunpack.game_dir(game) if game else None
    return os.path.join(gd, 'models') if gd else os.path.join(folder, '..', 'edb_list'), game


_LAST = [None, None]


def unpacked(folder, lid):
    ""

    if _LAST[0] == (folder, lid):
        return _LAST[1]
    src = dict(level_files(folder)).get(lid)
    _cd, game = cache_dir(folder)
    if not src or not game:
        raise ValueError(f'level {lid:08x}: no packed file or no ported game to unpack it with')
    import guestunpack, shutil, tempfile
    t = tempfile.mkdtemp(prefix='edb_'); ti = os.path.join(t, 'in'); os.makedirs(ti)
    try:
        shutil.copyfile(src, os.path.join(ti, os.path.basename(src)))
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            guestunpack.run(game, ti, t)
        got = os.path.join(t, os.path.basename(src) + '.u')
        if not os.path.exists(got):
            raise ValueError(f'level {lid:08x}: the game\'s unpacker gave nothing')
        d = open(got, 'rb').read()
    finally:
        shutil.rmtree(t, ignore_errors=True)
    _LAST[0], _LAST[1] = (folder, lid), d
    return d


def _listing(folder, cache=True):
    ""

    cd, _game = cache_dir(folder)
    lf = level_files(folder)
    key = [[f'{i:08x}', os.path.getsize(p)] for i, p in lf]
    cf = os.path.join(cd, 'edb_list.json')
    try:
        c = json.load(open(cf))
        if cache and c.get('key') == key and c.get('rv') == RV and c.get('lv') == LIST_V:
            return [tuple(x) for x in c['models']]
    except (OSError, ValueError):
        pass
    names = level_names(folder); out, seen = [], set()
    for lid, _p in lf:
        try:
            d = unpacked(folder, lid); C = chunks(d)
        except (OSError, ValueError):
            continue
        mi, nm = names.get(lid, ('', f'level {lid:08x}'))
        for n, o, s, k in C:
            if not n.startswith('01'):
                continue
            ms = [f for f in meshes(d, o, o + s) if not u32(d, f + 0x30) & HIDDEN and u32(d, f + 0x1c)]
            if k == LEVEL_KIND and ms:
                out.append((f'edb_{lid:08x}', lid, None, f'{mi} - {nm} - whole level' if mi else f'{nm} - whole level', WHOLE))
            elif ms and n not in seen:
                seen.add(n)
                first = mesh_name(d, ms[0]).strip() or n
                out.append((f'edb_{lid:08x}_{n}', lid, n, first.replace('_', ' ') + (f' (+{len(ms) - 1} parts)' if len(ms) > 1 else ''),
                            GROUPS.get(k, 'Weapons and items')))
    try:
        os.makedirs(cd, exist_ok=True)
        json.dump({'key': key, 'rv': RV, 'lv': LIST_V, 'models': out}, open(cf, 'w'))
    except OSError:
        pass
    return out


def models(folder):
    ""
    if not level_files(folder):
        return []
    return _listing(folder)


def title(folder, ident):
    return next((t for i, _l, _c, t, _g in models(folder) if i == ident), ident)


def group(folder, ident):
    return next((g for i, _l, _c, _t, g in models(folder) if i == ident), 'Weapons and items')




def pieces(d, C, lid, chunk):
    ""

    by = {n: (o, s, k) for n, o, s, k in C}
    if chunk:
        o, s, _k = by[chunk]
        return [(o, f, None) for f in meshes(d, o, o + s)]
    o, s, _k = next((o, s, k) for n, o, s, k in C if k == LEVEL_KIND)
    ms = meshes(d, o, o + s)
    out = []
    for mi, cls, p, t, sc in things(d, o, s, len(ms)):
        if cls != SKY and not u32(d, ms[mi] + 0x30) & SKY_FLAG:
            out.append((o, ms[mi], (p, turn_matrix(t), sc)))
    return out or [(o, f, None) for f in ms]


def extract(folder, ident, out, log=print, level_file=None):
    import capmodel, discmodel, gxtex
    m = re.fullmatch(r'edb_([0-9a-f]{8})(?:_(\w+))?', ident)
    if not m:
        raise ValueError(f'not an on-foot model id: {ident}')
    lid, chunk = int(m.group(1), 16), m.group(2)
    d = open(level_file, 'rb').read() if level_file else unpacked(folder, lid)
    C = chunks(d)
    os.makedirs(out, exist_ok=True)
    tex_of, keys, soft, surfaces, cur, slots_of = {}, {}, set(), [], {}, {}

    def texture(co, slot):
        if co not in slots_of:
            slots_of[co] = textures(d, co)
        S = slots_of[co]
        if slot >= len(S) or not S[slot][0]:
            return None
        r = S[slot][0]
        if not S[slot][1]:
            if 'by_name' not in slots_of:
                slots_of['by_name'] = {}
                for _n, o2, _s2, _k2 in C:
                    if _n.startswith('01') and u32(d, o2 + 4) == 0x1400000e:
                        for r2, has in slots_of.setdefault(o2, textures(d, o2)):
                            if r2 and has:
                                slots_of['by_name'].setdefault(d[r2 + 4:r2 + 0x20], r2)
            r = slots_of['by_name'].get(d[r + 4:r + 0x20])
            if not r:
                return None
        if r in tex_of:
            return tex_of[r]
        tex_of[r] = None
        g, w, h, _nm = tex_format(d, r)
        if g is None:
            return None
        raw = d[r + 0x5c:r + 0x5c + gxtex.tex_bytes(w, h, g)]
        try:
            px = gxtex.decode_rgba(raw, w, h, g)
        except (ValueError, KeyError, IndexError):
            return None
        hk = (gxtex.xxh64(raw), g, w, h)
        hit = next((t for t, k in keys.items() if (k['tex'], k['fmt'], k['w'], k['h']) == (f'{hk[0]:016x}', g, w, h)), None)
        if hit:
            tex_of[r] = hit; return hit
        tid = f'{len(keys) + 1:08x}'
        discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), w, h, px)
        keys[tid] = {'w': w, 'h': h, 'fmt': g, 'tex': f'{hk[0]:016x}', 'tlut': '0' * 16}
        import eaglmodel
        if eaglmodel.soft_alpha(px):
            soft.add(tid)
        tex_of[r] = tid
        return tid

    ntri = 0
    for co, f, place in pieces(d, C, lid, chunk):
        if u32(d, f + 0x30) & HIDDEN:
            continue
        try:
            M = mesh(d, f)
        except (ValueError, struct.error, IndexError):
            continue
        P, N = M['pos'], M['nrm']
        if place:
            t, R, sc = place
            P = [tuple(R[i][0] * x * sc[0] + R[i][1] * y * sc[1] + R[i][2] * z * sc[2] + t[i] for i in range(3)) for x, y, z in P]
            if N:
                N = [tuple(R[i][0] * x + R[i][1] * y + R[i][2] * z for i in range(3)) for x, y, z in N]
        glow = bool(M['flags'] & GLOW)
        for a, b, c, slot in M['tris']:
            tid = texture(co, slot)
            if glow and not tid:
                continue
            see = 'add' if glow else 'xlu' if tid in soft else None
            sf = cur.get((tid, see))
            if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                sf = cur[(tid, see)] = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}
                surfaces.append(sf)
                if see:
                    sf['see'] = see
                if not tid:
                    sf['layers'] = []; sf['dif'] = [0.55, 0.55, 0.57, 1.0]
            corner = (a, b, c)
            if N:
                nv = [N[k[0]] for k in corner]
            else:
                p0, p1, p2 = (P[k[0]] for k in corner)
                u = [p1[i] - p0[i] for i in range(3)]; w = [p2[i] - p0[i] for i in range(3)]
                n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
                ln = math.sqrt(sum(x * x for x in n)) or 1
                nv = [[x / ln for x in n]] * 3
            for k, nn in zip(corner, nv):
                sf['indices'].append(len(sf['positions']) // 3)
                sf['positions'] += list(P[k[0]])
                uv = M['uv'][k[1]] if k[1] < len(M['uv']) else (0.0, 0.0)
                sf['uvs'] += [round(uv[0], 5), round(uv[1], 5)]
                sf['normals'] += [round(x, 4) for x in nn]
            ntri += 1
    if not surfaces:
        raise ValueError(f'{ident}: no triangles read')
    allp = [v for s in surfaces if s.get('see') != 'add' for v in s['positions']] or [v for s in surfaces for v in s['positions']]
    lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        P = s['positions']; s['positions'] = [round((P[i] - c[i % 3]) / sc, 5) for i in range(len(P))]
    names = level_names(folder) if folder else {}
    res = {'name': title(folder, ident) if folder and not level_file else (names.get(lid, ('', ident))[1]), 'id': ident,
           'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV, **({'level': True} if not chunk else {}),
           'from': "the player's own disc (tools/edbmodel.py, Eurocom's level files)"}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'edbmodel: {res["name"]}: {ntri} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if len(a) >= 2 and a[0] == 'list':
        for i, lid, ch, t, g in models(a[1]):
            print(f'  {i:28} {g:24} {t}')
        return 0
    if len(a) >= 4 and a[0] == 'extract':
        extract(a[1], a[2], a[3]); return 0
    if len(a) >= 2 and a[0] == 'info':
        d = open(a[1], 'rb').read()
        for n, o, s, k in chunks(d):
            if n.startswith('01'):
                ms = meshes(d, o, o + s)
                print(f'  {n} kind {k:2} {s:9} bytes  {len(ms):4} meshes  {", ".join(mesh_name(d, f) for f in ms[:4])}')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
