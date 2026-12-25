#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""



























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, re, struct, sys

LEVELS_WHOLE = True
RV = 10







ISZ = {0: 0, 1: 1, 2: 1, 3: 2}
STAGE_NEAR = 300
PRIMS = {0x80, 0x90, 0x98, 0xa0, 0xa8, 0xb0, 0xb8}


def olk_path(folder):
    for p in (os.path.join(folder, 'root.olk'), os.path.join(folder, 'files', 'root.olk')):
        if os.path.isfile(p):
            return p
    return None


def walk(f, base=0, size=None, path=(), out=None):
    ""
    out = [] if out is None else out
    f.seek(base)
    h = f.read(0x20)
    if len(h) < 0x20 or h[4:8] != b'olnk':
        out.append((path, base, size))
        return out
    n = struct.unpack('<I', h[:4])[0]
    hs = struct.unpack('<I', h[0x10:0x14])[0]
    f.seek(base + 0x20)
    tab = f.read(16 * n)
    for i in range(n):
        off, sz, _t, _z = struct.unpack('<4I', tab[16 * i:16 * i + 16])
        if sz:
            walk(f, base + hs + off, sz, path + (i,), out)
    return out


def find_vmg(f, base, size, limit=0x20000):
    ""
    f.seek(base)
    b = f.read(min(size, limit))
    out, o = [], b.find(b'VMG.')
    while o >= 0:
        if o % 0x20 == 0 and b[o + 4:o + 5] == b'\x03':
            out.append(base + o)
        o = b.find(b'VMG.', o + 4)
    return out


def ident(path, k):
    return 'sc2_' + hashlib.sha1(f'{"/".join(map(str, path))}:{k}'.encode()).hexdigest()[:12]


def models(folder):
    ""
    p = olk_path(folder)
    if not p:
        return []
    out = []
    with open(p, 'rb') as f:
        for path, base, size in walk(f, 0, os.path.getsize(p)):
            for k, _v in enumerate(find_vmg(f, base, size)):
                rel = '/'.join(map(str, path))
                out.append((ident(path, k), f'{rel}:{k}', f'slot {rel}' + (f' model {k + 1}' if k else '')))
    return out


def locate(folder, ident_):
    p = olk_path(folder)
    with open(p, 'rb') as f:
        for path, base, size in walk(f, 0, os.path.getsize(p)):
            for k, v in enumerate(find_vmg(f, base, size)):
                if ident(path, k) == ident_:
                    return p, path, v, base + size - v
    raise KeyError(f'no Soul Calibur II model {ident_}')


def draw_list(d, isz):
    ""
    st, o, prims = sum(isz), 0, []
    while o + 3 <= len(d):
        op = d[o]
        if op == 0:
            o += 1
            continue
        if op & 0xf8 not in PRIMS:
            break
        n = struct.unpack('>H', d[o + 1:o + 3])[0]
        o += 3
        if o + n * st > len(d):
            break
        cs = []
        for _ in range(n):
            vals, q = [], o
            for s in isz:
                vals.append(d[q] if s == 1 else struct.unpack('>H', d[q:q + 2])[0] if s == 2 else None)
                q += s
            cs.append(vals)
            o += st
        prims.append((op & 0xf8, cs))
    return prims


def triangles(op, cs):
    if op == 0x90:
        return [cs[i:i + 3] for i in range(0, len(cs) - 2, 3)]
    if op == 0x98:
        return [((cs[i], cs[i + 1], cs[i + 2]) if i % 2 == 0 else (cs[i + 1], cs[i], cs[i + 2])) for i in range(len(cs) - 2)]
    if op == 0xa0:
        return [(cs[0], cs[i], cs[i + 1]) for i in range(1, len(cs) - 1)]
    return []


def vmg_meshes(V, extra=False):
    ""

    nm = struct.unpack('>H', V[0xC:0xE])[0]
    rs = 0x34 if V[4] == 2 else 0x38
    if extra and struct.unpack('>I', V[0x30:0x34])[0] == 0x4C + rs * nm:
        nm += struct.unpack('>H', V[0xE:0x10])[0]
    out = []
    for i in range(nm):
        r = V[0x4C + rs * i:0x4C + rs * (i + 1)].ljust(0x38, b'\0')
        isz = [ISZ.get(b, 0) for b in r[10:14]]
        cnt = struct.unpack('>H', r[14:16])[0]
        o = struct.unpack('>10I', r[16:56])
        out.append({'isz': isz, 'dl': V[o[8]:o[8] + 32 * cnt], 'mat': o[1], 'pos': o[2], 'nrm': o[4], 'col': o[6], 'uv': o[7],
                    'stride': r[1] or 16, 'mtx': o[0] if r[1] == 0x0c else None})
    return out


def bones(V):
    ""


    out = []
    tb = struct.unpack('>I', V[0x40:0x44])[0] if len(V) >= 0x44 else 0
    if not 0x4c <= tb < len(V) - 0x40:
        tb = 0x4260
    for i in range(256):
        b = V[tb + 0x40 * i:tb + 0x40 * (i + 1)]
        if len(b) < 0x40:
            break
        nm = struct.unpack('>I', b[44:48])[0]
        name = V[nm:nm + 24].split(b'\0')[0] if 0 < nm < len(V) else b''
        if not name or not all(48 <= c < 123 for c in name):
            break
        out.append((name.decode(), b[61], struct.unpack('>3f', b[16:28]), struct.unpack('>3f', b[32:44])))
    return out


def _r(ax, a):
    c, s = math.cos(a), math.sin(a)
    return {'x': [[1, 0, 0], [0, c, -s], [0, s, c]], 'y': [[c, 0, s], [0, 1, 0], [-s, 0, c]], 'z': [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[ax]


def _mm(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _mv(A, v):
    return [sum(A[i][k] * v[k] for k in range(3)) for i in range(3)]


def world(B):
    ""

    W = []
    for _n, p, t, e in B:
        Rl = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        for ax in 'zyx':
            Rl = _mm(Rl, _r(ax, e['xyz'.index(ax)] * 2 * math.pi))
        if 0 <= p < len(W):
            Rp, Tp = W[p]
            W.append((_mm(Rp, Rl), [a + b for a, b in zip(Tp, _mv(Rp, t))]))
        else:
            W.append((Rl, list(t)))
    Q = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
    return [(_mm(Q, Rw), _mv(Q, tw)) for Rw, tw in W]


def rest_matrix(V, o):
    ""


    if o + 0x40 > len(V):
        return None
    m = struct.unpack('>12f', V[o + 16:o + 64])
    if not all(math.isfinite(x) and abs(x) < 1000 for x in m):
        return None
    R = [list(m[0:3]), list(m[4:7]), list(m[8:11])]
    n = [math.sqrt(sum(a * a for a in row)) for row in R]

    if not 0.3 < n[0] < 3 or any(abs(x - n[0]) > 0.02 * n[0] for x in n):
        return None
    return R, [m[3] / 10, m[7] / 10, m[11] / 10]


def palettes(V, vg, ent):
    ""

    po = struct.unpack('>I', V[ent:ent + 4])[0]
    out = []
    for k in range(8):
        d = V[vg + po + 12 * k:vg + po + 12 * k + 12]
        if len(d) < 12:
            break
        z, off, n = struct.unpack('>IIH', d[:10])
        if z or not off or not 0 < n <= 0x4000 or vg + off + 2 * n > len(V):
            break
        out.append(V[vg + off:vg + off + 2 * n])
    return out


def _rough(px, w, h):
    s = 0
    for y in range(0, h, max(1, h // 32)):
        r = px[4 * w * y:4 * w * (y + 1)]
        g = [r[i] * 3 + r[i + 1] * 6 + r[i + 2] for i in range(0, len(r), 4)]
        s += sum(abs(g[i] - g[i + 1]) for i in range(len(g) - 1))
    return s


def palette(V, vg, ent, data, w, h, fmt):
    ""

    import gxtex
    P = palettes(V, vg, ent)
    if not P:
        raise ValueError('palette not found')
    best = min((0, 1, 2), key=lambda tf: _rough(gxtex.decode_rgba(data, w, h, fmt, P[0], tf), w, h))
    return P[0], best


FIGHTERS = ['Mitsurugi', 'Seung Mina', 'Taki', 'Maxi', 'Voldo', 'Sophitia', 'Ivy', 'Kilik', 'Xianghua', 'Yoshimitsu',
            'Nightmare', 'Astaroth', 'Cervantes', 'Raphael', 'Talim', 'Cassandra', 'Necrid', 'Yunsung', 'Charade', 'Inferno',
            'Lizardman', 'Assassin', 'Berserker', 'Link']
"""the fighters of root.olk slot 4, block k = slots 7 + 39k .. 45 + 39k (k = 1..24) - each block's first costume drawn and
looked at (2026-12-23: Voldo, Cervantes with the hat, Necrid green, Charade silver, Link in green); the game's own
profile list in main.dol has them in another order (Inferno 13th), so the names are matched by eye, not by position"""
BLOCK = 39
COSTUME_SLOTS = (0, 1, 2)
COSTUME_2P = 8
WEAPON_SLOTS = range(16, 28)
WEAPON_GROUP = {**{k: k - 1 for k in range(1, 19)}, 24: 18}
"""a block's place in the weapon list (root.olk 2/399): groups start at a '/1P' name; the list has 21 groups - the 18
fighters with their own weapons, Link, and two fighters not on this disc (the GameCube's list kept them)"""
WEAPON_TEXT = (2, 399)


def block_of(path):
    if len(path) == 2 and path[0] == 4 and path[1] >= 7:
        k, s = divmod(path[1] - 7, BLOCK)
        if 1 <= k <= len(FIGHTERS):
            return k, s
    return None, None


_CAT = {}


def catalog(folder):
    ""

    p = olk_path(folder)
    if not p:
        return {}
    key = (p, os.path.getmtime(p))
    if _CAT.get('key') != key:
        out = {}
        with open(p, 'rb') as f:
            for path, base, size in walk(f, 0, os.path.getsize(p)):
                f.seek(base + 0x80)
                out[path] = (base, size, 'model' if f.read(4) == b'VMG.' else None)
        _CAT.clear(); _CAT.update(key=key, leaves=out)
    return _CAT['leaves']


def weapon_names(folder):
    ""

    p, cat = olk_path(folder), catalog(folder)
    if WEAPON_TEXT not in cat:
        return []
    base, size, _k = cat[WEAPON_TEXT]
    with open(p, 'rb') as f:
        f.seek(base)
        d = f.read(size)
    strs = [m.group().decode('latin-1').strip() for m in re.finditer(rb'[ -~\x80-\xff]{3,}', d)]
    i0 = next((i for i, s in enumerate(strs) if s.endswith('/1P')), None)
    if i0 is None:
        return []
    names, i = [], i0
    while i < len(strs) and not strs[i].startswith('AAAA'):
        if strs[i].endswith('/1P') or not names:
            names.append([])
        if not strs[i].startswith('AAAA'):
            names[-1].append(strs[i])
        i += 1
    return [[(n, '') for n in g] for g in names]


def nice(n):
    ""
    n = n.strip()
    for k in ('1P', '2P'):
        if n.endswith('/' + k):
            return f'{n[:-3]} ({k} colours)'
    return n


def entries(folder):
    ""


    cat = catalog(folder)
    W = weapon_names(folder)
    out = []
    for path, (_b, _s, kind) in sorted(cat.items()):
        if kind != 'model':
            continue
        i, rel = ident(path, 0), '/'.join(map(str, path))
        k, s = block_of(path)
        if k:
            who = FIGHTERS[k - 1]
            wl = W[WEAPON_GROUP[k]] if k in WEAPON_GROUP and WEAPON_GROUP[k] < len(W) else []
            if s in COSTUME_SLOTS or s - COSTUME_2P in COSTUME_SLOTS:
                n = (s % COSTUME_2P) + 1
                var = f'Costume {n}' + (' (2P colours)' if s >= COSTUME_2P else '')
                ws = [w for w in WEAPON_SLOTS if cat.get((4, 7 + BLOCK * k + w), (0, 0, None))[2] == 'model']
                e = {'id': i, 'rel': rel, 'title': f'{who} - {var[0].lower()}{var[1:]}', 'group': 'Fighters', 'base': f'sc2:{k}',
                     'btitle': who, 'variant': var, 'vkind': 'Costume'}
                if ws:
                    e['weapons'] = [f'w{w - WEAPON_SLOTS[0]}' for w in ws]
                    e['wnames'] = {f'w{w - WEAPON_SLOTS[0]}': (nice(wl[w - WEAPON_SLOTS[0]][0]) if w - WEAPON_SLOTS[0] < len(wl)
                                                               else f'weapon {w - WEAPON_SLOTS[0] + 1}') for w in ws}
                out.append(e)
            elif s in WEAPON_SLOTS:
                j = s - WEAPON_SLOTS[0]
                nm = nice(wl[j][0]) if j < len(wl) else f'weapon {j + 1}'
                out.append({'id': i, 'rel': rel, 'title': f'{who} - {nm}', 'group': 'Weapons', 'base': f'sc2w:{k}',
                            'btitle': f"{who}'s weapons", 'variant': nm, 'vkind': 'Weapon'})
            else:
                out.append({'id': i, 'rel': rel, 'title': f'{who} - model {s + 1}', 'group': 'Fighter extras'})
        elif path[:1] == (3,):
            out.append({'id': i, 'rel': rel, 'title': f'Stage {len([x for x in out if x["group"] == "Stages"]) + 1}',
                        'group': 'Stages'})
        else:
            out.append({'id': i, 'rel': rel, 'title': f'model {rel}', 'group': 'Other models'})
    return out


def models(folder):
    ""
    return [(e['id'], e['rel'], e['title']) for e in entries(folder)]


def group(folder, ident_):
    return next((e['group'] for e in entries(folder) if e['id'] == ident_), 'Other models')


def _read(folder, path):
    p, cat = olk_path(folder), catalog(folder)
    base, size, kind = cat[path]
    if kind != 'model':
        raise KeyError(f'slot {path} holds no model')
    with open(p, 'rb') as f:
        f.seek(base + 0x80)
        return f.read(min(size - 0x80, 0x400000))


def fighter_rig(V):
    ""

    import sc2motion
    B = bones(V)
    ms = vmg_meshes(V)
    sk = [m for m in ms if m['stride'] == 16]
    if not B or not sk:
        return None
    S = sc2motion.skin(V)
    if not S or sc2motion.skin_unsure(S) > len(S) // 100:
        return None
    pos = sk[0]['pos']
    P = [struct.unpack('>3f', V[pos + 16 * i:pos + 16 * i + 12]) for i in range(len(S)) if pos + 16 * i + 12 <= len(V)]
    r = sc2motion.rig(V, B, P)
    if not r:
        return None
    hip, follow, nj = r
    rest = sc2motion.skeleton_world(B)
    rigid = {}
    for m in ms:
        if m['mtx'] is not None and m['mtx'] + 2 <= len(V):
            bb = V[m['mtx'] + 1]
            rigid[bb] = bb if bb < len(B) else follow.get(bb, min(range(len(B)), key=lambda k: _near(V, m['mtx'], rest[k], hip)))
    names = [b[0] for b in B]
    hr = names.index('TE_R') if 'TE_R' in names else 0
    hl = names.index('TE_L') if 'TE_L' in names else 0
    return {'vj': sc2motion.vertex_joints(V, B, follow), 'rigid': rigid, 'hand': (hr, hl), 'hip': hip, 'joints': nj,
            'hang': sc2motion.hang(B, S, P, follow, hip)}


def _near(V, mtx, rest, hip):
    r = rest_matrix(V, mtx)
    if not r:
        return 1e9
    return sum((r[1][j] - rest[1][j] - (hip if j == 1 else 0)) ** 2 for j in range(3))


def hands(V):
    ""



    rg = fighter_rig(V)
    B = bones(V)
    names = [b[0] for b in B]
    if rg and 'TE_R' in names:
        import sc2motion
        rest = sc2motion.skeleton_world(B)
        def at(n):
            R, t = rest[names.index(n)]
            return R, [t[0], t[1] + rg['hip'], t[2]]
        return at('TE_R'), at('TE_L' if 'TE_L' in names else 'TE_R')
    ms = []
    for k in range(64):
        o = 0xfa0 + 0x150 * k
        if o + 0x40 > len(V) or V[o] != 2:
            continue
        r = rest_matrix(V, o)
        if r:
            ms.append(r)
    if not ms:
        return None, None
    return min(ms, key=lambda r: r[1][0]), max(ms, key=lambda r: r[1][0])


class _Pics:
    def __init__(self, out, log):
        self.out, self.log, self.keys, self.see, self.n = out, log, {}, {}, 0

    def get(self, V, vg, ent, cache):
        import discmodel, gxtex
        if ent in cache:
            return cache[ent]
        cache[ent] = None
        if not ent or ent + 0x14 > len(V):
            return None
        v2 = V[4] == 2 and ent + 0x20 <= len(V)
        if v2:
            doff, fmt = struct.unpack('>I', V[ent + 0xC:ent + 0x10])[0], struct.unpack('>I', V[ent + 0x14:ent + 0x18])[0]
            wd, ht = struct.unpack('>HH', V[ent + 0x18:ent + 0x1C])
            if not (fmt in (0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 12, 14) and 0 < wd <= 1024 and 0 < ht <= 1024):
                return None
        else:
            w0, doff = struct.unpack('>II', V[ent + 0xC:ent + 0x14])
            fmt, wd, ht = (w0 >> 20) & 0xf, (w0 & 0x3ff) + 1, ((w0 >> 10) & 0x3ff) + 1
        data = V[vg + doff:]
        try:
            pal, tf = b'', 2
            if fmt in (8, 9, 10) and v2:

                r = vg + struct.unpack('>I', V[ent:ent + 4])[0]
                po, nb, tf = struct.unpack('>I', V[r:r + 4])[0], struct.unpack('>H', V[r + 10:r + 12])[0], struct.unpack('>H', V[r + 14:r + 16])[0]
                pal = V[vg + po:vg + po + nb]
                if len(pal) != nb or not nb or tf > 2:
                    raise ValueError('version-2 palette not read')
            elif fmt in (8, 9, 10):
                pal, tf = palette(V, vg, ent, data, wd, ht, fmt)
            if v2 and fmt == 12:
                fmt = 14
                px = bytearray(gxtex.decode_rgba(data, wd, ht, 14, None, 2))
                am = gxtex.decode_rgba(V[vg + struct.unpack('>I', V[ent + 0x10:ent + 0x14])[0]:], wd, ht, 14, None, 2)
                if sum(1 for a in range(1, len(am), 4) if 40 < am[a] < 215) < 0.15 * wd * ht:
                    px[3::4] = am[1::4]
                px = bytes(px)
            else:
                px = gxtex.decode_rgba(data, wd, ht, fmt, pal or None, tf)
            if pal and tf == 0 and not v2:
                px = bytearray(px)
                px[3::4] = b'\xff' * (len(px) // 4)
                px = bytes(px)
            self.n += 1
            t = f'{self.n:04x}'
            discmodel.write_png(os.path.join(self.out, f'tex_{t}.png'), wd, ht, px)
            raw = data[:gxtex.tex_bytes(wd, ht, fmt)]
            self.keys[t] = {'w': wd, 'h': ht, 'fmt': fmt, 'tex': f'{gxtex.xxh64(raw):016x}',
                            'tlut': f'{gxtex.tlut_hash(raw, fmt, pal):016x}' if pal else '0' * 16}
            self.see[t] = any(px[a] < 250 for a in range(3, len(px), 4))
            cache[ent] = t
        except (ValueError, KeyError, IndexError, struct.error) as ex:
            self.log(f'sc2model: picture at {ent:#x} ({wd}x{ht} fmt {fmt}): {ex}')
        return cache[ent]


def tex_motion(V, mat):
    ""







    try:
        r = struct.unpack('>I', V[mat + 0x14:mat + 0x18])[0]
        kind, size = struct.unpack('>HH', V[r:r + 4]) if r else (0, 0)
        if size != 0x24 or kind not in (1, 2, 3, 4):
            return (1.0, 1.0), None, None
        f = struct.unpack('>8f', V[r + 4:r + 36])
        rep_ = tuple(x if math.isfinite(x) and 0 < abs(x) <= 256 else 1.0 for x in f[:2])
        sc = (f[6], f[7]) if kind == 2 and all(math.isfinite(x) and abs(x) < 16 for x in f[6:8]) and (f[6] or f[7]) else None
        fl = None
        if kind == 3 and all(math.isfinite(x) for x in f[4:7]) and 0 < rep_[0] <= 1 and 0 < rep_[1] <= 1:
            cols, rows = round(1 / rep_[0]), round(1 / rep_[1])
            if 1 < f[5] <= cols * rows <= 1024 and 0 < f[6] <= 120 and f[5] == int(f[5]):
                fl = (int(f[4]) % int(f[5]), int(f[5]), round(f[6], 3), cols)
        return rep_, sc, fl
    except struct.error:
        return (1.0, 1.0), None, None


def node_spin(V, node):
    ""



    try:
        p = struct.unpack('>I', V[node + 4:node + 8])[0]
        if not p or p + 8 > len(V) or V[p] != 4:
            return None
        sp = struct.unpack('>f', V[p + 4:p + 8])[0]
        return sp if math.isfinite(sp) and 0 < abs(sp) < 10 else None
    except struct.error:
        return None


def read_surfaces(V, pics, surfaces, bysurf, place=None, only=None, extra=False, rigs=None):
    ""


    import capmodel
    vg = struct.unpack('>I', V[0x18:0x1c])[0]
    cache, unplaced, bad = {}, 0, 0
    lim = 1e5 if extra else 100

    for m in vmg_meshes(V, extra):
        st, M, bb = m['stride'], None, None
        if m['mtx'] is not None:
            M = rest_matrix(V, m['mtx'])
            if M is not None and extra:
                M = (M[0], [x * 10 for x in M[1]])
            if M is not None and not extra:
                k = math.sqrt(sum(r[0] * r[0] for r in M[0])) or 1
                M = ([[a / k for a in r] for r in M[0]], M[1])
            bb = V[m['mtx'] + 1]
            if M is None:
                unplaced += 1
                continue
        if only is not None and bb not in only:
            continue
        ent = struct.unpack('>I', V[m['mat'] + 8:m['mat'] + 12])[0] if m['mat'] + 12 <= len(V) else 0
        tid = pics.get(V, vg, ent, cache)
        (ru, rv), scroll, flip = tex_motion(V, m['mat']) if extra else ((1.0, 1.0), None, None)


        mode = struct.unpack('>I', V[m['mat'] + 4:m['mat'] + 8])[0] if extra and m['mat'] + 8 <= len(V) else 0
        spin = node_spin(V, m['mtx']) if extra and M is not None else None
        key = (tid or 'c') if not scroll and not flip and mode not in (2, 11) and not spin else (tid or 'c', scroll, flip, mode, spin and m['mtx'])
        for op, cs in draw_list(m['dl'], m['isz']):
            for tri in triangles(op, cs):
                sf = bysurf.get(key)
                if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                    sf = bysurf[key] = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': [], **({'sj': [], 'sw': []} if rigs else {})}
                    if tid and pics.see.get(tid):
                        sf['see'] = 'xlu'
                    if not tid:
                        sf['dif'] = [0.8, 0.8, 0.8, 1.0]
                    if scroll:
                        sf['scroll'] = [round(scroll[0], 5), round(scroll[1], 5)]
                    if spin:
                        ax = [M[0][0][1], M[0][1][1], M[0][2][1]]; la = math.sqrt(sum(a * a for a in ax)) or 1
                        sf['spin'] = {'tps': round(spin, 5), 'axis': [round(a / la, 5) for a in ax], 'pivot': list(M[1])}
                    if flip:
                        sf['frames'] = {'first': flip[0], 'cells': flip[1], 'fps': flip[2], 'cols': flip[3], 'cell': [round(ru, 5), round(rv, 5)]}
                    if mode == 2:
                        sf['see'] = 'add'
                    elif mode == 11:
                        sf['see'] = 'mul'
                    surfaces.append(sf)
                if any(not all(math.isfinite(a) and abs(a) < lim for a in
                               struct.unpack('>3f', V[m['pos'] + st * c[0]:m['pos'] + st * c[0] + 12])) for c in tri):
                    bad += 1
                    continue
                for c in tri:
                    pi, ni, _ci, ti = c
                    pp = struct.unpack('>3f', V[m['pos'] + st * pi:m['pos'] + st * pi + 12])
                    nn = struct.unpack('>3f', V[m['nrm'] + st * ni:m['nrm'] + st * ni + 12]) if ni is not None and m['nrm'] else (0.0, 1.0, 0.0)
                    if M:
                        pp = [a + b for a, b in zip(_mv(M[0], pp), M[1])]
                        nn = _mv(M[0], nn)
                        if place:
                            pp, nn = place(bb, pp, False), place(bb, nn, True)
                    elif rigs and len(rigs) > 2 and pi in rigs[2]:
                        import clothhang
                        pp, nn = clothhang.apply(rigs[2], pi, pp, nn)
                    elif place:
                        pp, nn = place(0, pp, False), place(0, nn, True)
                    uv = struct.unpack('>2h', V[m['uv'] + 4 * ti:m['uv'] + 4 * ti + 4]) if ti is not None else (0, 0)
                    ln = math.sqrt(sum(a * a for a in nn)) or 1
                    sf['indices'].append(len(sf['positions']) // 3)
                    sf['positions'] += list(pp)
                    sf['normals'] += [round(a / ln, 4) for a in nn]
                    sf['uvs'] += [uv[0] / 2048.0 * ru, uv[1] / 2048.0 * rv]
                    if rigs:
                        if M is not None:
                            sf['sj'] += [rigs[1].get(bb, 0), 0, 0, 0]; sf['sw'] += [1, 0, 0, 0]
                        else:
                            vj = rigs[0][pi] if pi < len(rigs[0]) else ([rigs[1].get(0, 0), 0, 0, 0], [1, 0, 0, 0])
                            sf['sj'] += vj[0]; sf['sw'] += vj[1]
    return unplaced, bad


def stage_ambience(folder, path):
    ""

    if not path or path[0] != 3:
        return []
    p = olk_path(folder)
    cat = catalog(folder)
    if not p or path not in cat:
        return []
    with open(p, 'rb') as f:
        S = mmg_sounds(_bank(f, path, cat[path][0], cat[path][1]))
    key = 'sc2_st_' + '_'.join(map(str, path))
    return [{'k': f'{key}_{i}', 'loop': bool(s[4])} for i, s in enumerate(S) if s[1] / s[3] >= 0.02]


def stage_music(folder, rel):
    ""


    try:
        M = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config', 'sc2_stage_music.json')))
        L = M.get(rel) or []
        p = os.path.join(folder, 'bgm.afs')
        if not L or not os.path.isfile(p):
            return None
        with open(p, 'rb') as f:
            h = f.read(8)
            if h[:4] != b'AFS\0':
                return None
            n = struct.unpack('<I', h[4:8])[0]
            E = [struct.unpack('<II', f.read(8)) for _ in range(n)]
        L = [k for k in L if 0 <= k < len(E)]
        return {'file': 'bgm.afs', 'offset': E[L[0]][0], 'track': L[0], 'alt': [E[k][0] for k in L[1:]]} if L else None
    except (OSError, ValueError, struct.error):
        return None


def extract(folder, ident_, out, log=print):
    ""

    base_id, _, wsel = ident_.partition('.')
    E = {e['id']: e for e in entries(folder)}
    if base_id not in E:
        raise KeyError(f'no Soul Calibur II model {ident_}')
    e = E[base_id]
    path = tuple(int(x) for x in e['rel'].split('/'))
    V = _read(folder, path)
    os.makedirs(out, exist_ok=True)
    pics = _Pics(out, log)
    surfaces, bysurf = [], {}
    rg = fighter_rig(V) if e['group'] == 'Fighters' else None
    unplaced, bad = read_surfaces(V, pics, surfaces, bysurf, extra=e['group'] == 'Stages', rigs=rg and (rg['vj'], rg['rigid'], rg['hang']))
    title = e['title']
    if wsel.startswith('w') and wsel[1:].isdigit() and e.get('weapons') and wsel in e['weapons']:
        k, _s = block_of(path)
        wp = (4, 7 + BLOCK * k + WEAPON_SLOTS[0] + int(wsel[1:]))
        W = _read(folder, wp)
        R, L = hands(V)
        if R:
            def place(bb, v, nrm):
                Hm = R if bb == 0 else L
                q = _mv(Hm[0], v)
                return q if nrm else [a + b for a, b in zip(q, Hm[1])]
            u2, b2 = read_surfaces(W, pics, surfaces, {}, place=place,
                                   rigs=rg and ([], {0: rg['hand'][0], **{x: rg['hand'][1] for x in range(1, 256)}}))
            unplaced += u2; bad += b2
            title += ' with ' + e.get('wnames', {}).get(wsel, wsel)
    surfaces = [s for s in surfaces if s['indices']]
    if not surfaces:
        raise ValueError(f'{ident_}: no triangles read')
    allp = [v for s in surfaces for v in s['positions']]
    if not all(math.isfinite(v) and abs(v) < 1e7 for v in allp):
        raise ValueError(f'{ident_}: the vertices did not read as numbers')
    nearp = allp
    if e['group'] == 'Stages':
        nearp = [v for i in range(0, len(allp), 3) if max(map(abs, allp[i:i + 3])) < STAGE_NEAR for v in allp[i:i + 3]] or allp
    lo = [min(nearp[i::3]) for i in range(3)]; hi = [max(nearp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    far = {}
    if len(nearp) < len(allp):
        far = {'near': round(max(abs(v - c[i % 3]) for i, v in enumerate(nearp)) / sc, 4),
               'reach': round(max(abs(v - c[i % 3]) for i, v in enumerate(allp)) / sc, 3)}
    for s in surfaces:
        s['positions'] = [round((v - c[i % 3]) / sc, 5) for i, v in enumerate(s['positions'])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
        if s.get('spin'):
            s['spin']['pivot'] = [round((v - c[i]) / sc, 5) for i, v in enumerate(s['spin']['pivot'])]
    res = {'name': title, 'title': title, 'id': ident_, 'group': e['group'],
           'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': pics.keys, 'rv': RV,
           'from': "the player's own disc (tools/sc2model.py, Soul Calibur II root.olk)",
           **far, **({'parts_unplaced': unplaced} if unplaced else {}), **({'triangles_unread': bad} if bad else {}),

           **({'level': True, 'origin': [round(-c[i] / sc, 5) for i in range(3)]} if e['group'] == 'Stages' else {}),

           **({'skel': {'joints': rg['joints'], 'hip': round(rg['hip'], 5), 'norm': [round(v, 6) for v in c] + [round(sc, 6)]}} if rg else {}),
           **({'ambience': amb} if (amb := stage_ambience(folder, path)) else {}),
           **({'music': mus} if (mus := stage_music(folder, e['rel'])) else {})}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'sc2model: {title}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(pics.keys)} texture(s) -> {out}')
    return res


SOUND_SLOTS = range(30, 37)


def mmg_sounds(B):
    ""



    if B[:4] != b'mmg\0' or len(B) < 0x40:
        return []
    H = struct.unpack('>16I', B[:0x40])
    ch, d0 = H[6], H[8]
    if B[ch:ch + 4] != b'CHDp':
        return []
    n = struct.unpack('>H', B[ch + 8:ch + 10])[0]
    out = []
    for k in range(min(n, 1024)):
        r = ch + 0x10 + 0xB0 * k
        if r + 0x94 > len(B):
            break
        off = struct.unpack('>I', B[r:r + 4])[0]
        ns, nn, rate = struct.unpack('>III', B[r + 0x50:r + 0x5c])
        loop = struct.unpack('>H', B[r + 0x5c:r + 0x5e])[0]
        coefs = list(struct.unpack('>16h', B[r + 0x6c:r + 0x8c]))
        _g, ps, h1, h2 = struct.unpack('>HHhh', B[r + 0x8c:r + 0x94])
        if not (0 < ns < 1 << 24 and 4000 <= rate <= 96000 and d0 + off + nn // 2 <= len(B) + 8):
            continue
        out.append((d0 + off, ns, nn, rate, loop, coefs, ps, [h1, h2]))
    return out


def _bank(f, path, base, size):
    ""


    f.seek(base)
    b = f.read(size)
    if b[:4] != b'mmg\0' and path and path[0] == 3:
        o = b.find(b'mmg\0')
        b = b[o:] if o >= 0 and o % 0x20 == 0 else b''
    return b


def sound_banks(folder):
    ""
    cat = catalog(folder)
    p = olk_path(folder)
    out = {}
    if not p:
        return out
    with open(p, 'rb') as f:
        for path, (base, size, kind) in sorted(cat.items()):
            k, s = block_of(path)
            if not k or s not in SOUND_SLOTS:
                continue
            f.seek(base)
            if f.read(4) == b'mmg\0':
                out[f'sc2_{k}_{s - SOUND_SLOTS[0] + 1}'] = (path, f'{FIGHTERS[k - 1]} - sounds {s - SOUND_SLOTS[0] + 1}')
        for e in entries(folder):
            if e['group'] != 'Stages':
                continue
            path = tuple(int(x) for x in e['rel'].split('/'))
            if path in cat and mmg_sounds(_bank(f, path, cat[path][0], cat[path][1])):
                out[f'sc2_st_{"_".join(map(str, path))}'] = (path, f'{e["title"]} - stage sounds')
    return out


def recordings(folder):
    ""
    p = olk_path(folder)
    out = {}
    with open(p, 'rb') as f:
        cat = catalog(folder)
        for key, (path, _t) in sound_banks(folder).items():
            base, size, _k = cat[path]
            out[key] = [(i, s[3], 1, round(s[1] / s[3], 2)) for i, s in enumerate(mmg_sounds(_bank(f, path, base, size)))
                        if s[1] / s[3] >= 0.02]
    return out


def wav(folder, key):
    ""
    import array, io, wave
    import discmusic
    bank, idx = key.split(':')
    path, _t = sound_banks(folder)[bank]
    base, size, _k = catalog(folder)[path]
    with open(olk_path(folder), 'rb') as f:
        B = _bank(f, path, base, size)
    o, ns, nn, rate, _l, coefs, ps, h = mmg_sounds(B)[int(idx)]
    raw = B[o:o + nn // 2 + 8]
    if raw[:1] != bytes([ps & 0xFF]):
        raise ValueError(f'{key}: the sound does not start where the bank says')
    pcm = array.array('h', discmusic._dsp_decode(raw, ns, coefs, list(h)))
    if sys.byteorder != 'little':
        pcm.byteswap()
    bio = io.BytesIO()
    w = wave.open(bio, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm.tobytes()); w.close()
    return bio.getvalue()


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, rel, n in models(a[1]):
            if g in (rel + n).lower():
                print(f'  {i}  {rel:20} {n}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
