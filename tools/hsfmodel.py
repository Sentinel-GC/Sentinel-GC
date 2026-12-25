#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""
























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, re, struct, sys

RV = 1
MAGIC = b'HSFV037'
SECTIONS = ('scene', 'color', 'material', 'attribute', 'vertex', 'normal', 'st', 'face', 'object', 'bitmap', 'palette',
            'motion', 'cenv', 'skeleton', 'part', 'cluster', 'shape', 'mapattr', 'matrix', 'symbol', 'string')
GX_FMT = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 14}
PAL_FMT = {9: 1, 10: 2, 11: 0}
CHARS = {'mario': 'Mario', 'luigi': 'Luigi', 'peach': 'Peach', 'yoshi': 'Yoshi', 'wario': 'Wario', 'daisy': 'Daisy',
         'waluigi': 'Waluigi', 'donkey': 'Donkey Kong'}



from readerkit import lz_ring as lz, slide


def entries(b):
    ""
    n, = struct.unpack('>I', b[:4])
    if not 0 < n < 4096 or 4 + 4 * n > len(b):
        return []
    out = []
    for o in struct.unpack(f'>{n}I', b[4:4 + 4 * n]):
        if o + 8 > len(b):
            return []
        size, kind = struct.unpack('>II', b[o:o + 8]); out.append((o, size, kind))
    return out


def is_archive(path):
    ""
    try:
        with open(path, 'rb') as f:
            hb = f.read(8)
            if len(hb) < 8:
                return False
            n, o = struct.unpack('>II', hb)
            if not 0 < n < 4096 or o < 4 + 4 * n:
                return False
            f.seek(o)
            e = f.read(8 + 0x200)
        size, kind = struct.unpack('>II', e[:8])
        return unpack(e, 0, size, kind, 8)[:7] == MAGIC
    except (OSError, ValueError, IndexError, struct.error):
        return False


def unpack(b, o, size, kind, need=None):
    ""
    s, n = b[o + 8:], min(size, need or size)
    if kind == 0:
        return s[:n]
    if kind == 1:
        return lz(s, n)
    if kind == 4:
        return slide(s[4:], n)
    raise ValueError(f'compression {kind} not read yet')


def header(u):
    return {k: struct.unpack('>II', u[8 + 8 * i:16 + 8 * i]) for i, k in enumerate(SECTIONS)}


def is_model(head):
    ""
    if head[:7] != MAGIC or len(head) < 0xB0:
        return False
    h = header(head)
    return h['vertex'][1] > 0 and h['face'][1] > 0 and h['object'][1] > 0


def group(rel, idx=0):
    base = os.path.splitext(os.path.basename(rel))[0].lower()
    for k, v in CHARS.items():
        if base.startswith(k):
            return f'Characters / {v}'
    if base.startswith('w') and base[1:3].isdigit() or base == 'board':
        return 'Boards'
    if base.startswith('m') and base[1:4].isdigit():
        return 'Mini-games'
    return 'Menus and story'


def models(folder, readable=True):
    ""
    out = []
    d = os.path.join(folder, 'data')
    if not os.path.isdir(d):
        return out
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith('.bin'):
            continue
        rel = 'data/' + f
        try:
            b = open(os.path.join(d, f), 'rb').read()
        except OSError:
            continue
        for k, (o, size, kind) in enumerate(entries(b)):
            try:
                if not is_model(unpack(b, o, size, kind, 0xB0)):
                    continue
            except (ValueError, IndexError):
                continue
            name = f'{os.path.splitext(f)[0]} {k}'
            out.append(('hsf_' + hashlib.sha1(f'{rel}|{k}'.encode()).hexdigest()[:12], rel, name))
    return out


class HSF:
    def __init__(self, u):
        self.u, self.h = u, header(u)
        so, sn = self.h['string']
        self.strs = u[so:so + sn]
        yo, yn = self.h['symbol']
        self.sym = struct.unpack(f'>{yn}I', u[yo:yo + 4 * yn]) if yn else ()

    def s(self, o):
        if o >= len(self.strs):
            return ''
        e = self.strs.find(b'\0', o)
        return self.strs[o:e if e >= 0 else None].decode('latin-1')

    def groups(self, sec):
        ""
        of, n = self.h[sec]
        base = of + 12 * n
        return [(lambda a, c, d: (self.s(a), c, base + d))(*struct.unpack('>III', self.u[of + 12 * k:of + 12 * k + 12])) for k in range(n)]

    def objects(self):
        of, n = self.h['object']
        out = []
        for k in range(n):
            r = self.u[of + 324 * k:of + 324 * k + 324]
            I = struct.unpack('>81i', r); F = struct.unpack('>81f', r)
            out.append({'name': self.s(I[0]), 'type': I[1], 'flags': I[3], 'parent': I[4], 'pos': F[7:10], 'rot': F[10:13], 'scale': F[13:16],
                        'face': I[65], 'vertex': I[66], 'normal': I[67], 'color': I[68], 'st': I[69]})
        return out

    def material_bitmap(self, m):
        ""
        of, n = self.h['material']; ao, an = self.h['attribute']
        if not 0 <= m < n:
            return None
        cnt, first = struct.unpack('>II', self.u[of + 60 * m + 52:of + 60 * m + 60])
        for j in range(cnt):
            if first + j < len(self.sym):
                a = self.sym[first + j]
                if 0 <= a < an:
                    bm, = struct.unpack('>i', self.u[ao + 132 * a + 128:ao + 132 * a + 132])
                    if bm >= 0:
                        return bm
        return None

    def material_colour(self, m):
        ""
        of, n = self.h['material']
        if not 0 <= m < n:
            return (255, 255, 255)
        return tuple(self.u[of + 60 * m + 13:of + 60 * m + 16])

    def bitmap(self, k):
        ""
        of, n = self.h['bitmap']; po, pn = self.h['palette']
        r = self.u[of + 32 * k:of + 32 * k + 32]
        _name, _lod, fmt, bits, w, h = struct.unpack('>IIBBHH', r[:14])
        pal, = struct.unpack('>i', r[20:24]); dof, = struct.unpack('>I', r[28:32])
        data = self.u[of + 32 * n + dof:]
        if fmt in PAL_FMT:
            if not 0 <= pal < pn:
                raise ValueError(f'bitmap {k}: palette {pal} missing')
            _pn, _pf, pcnt, pd = struct.unpack('>IIII', self.u[po + 16 * pal:po + 16 * pal + 16])
            p = self.u[po + 16 * pn + pd:po + 16 * pn + pd + 2 * pcnt]
            return w, h, 9 if bits == 8 else 8, data, p, PAL_FMT[fmt]
        if fmt not in GX_FMT:
            raise ValueError(f'bitmap {k}: format {fmt} not read yet')
        return w, h, GX_FMT[fmt], data, None, 0

    def faces(self, g):
        ""

        fo, fn = self.h['face']
        G = self.groups('face')
        pool = max(a + 48 * c for _n, c, a in G) if G else 0
        _n, c, a = G[g]
        out = []
        for f in range(c):
            r = self.u[a + 48 * f:a + 48 * f + 48]
            t, m = struct.unpack('>HH', r[:4]); m &= 0x0FFF
            cs = [struct.unpack('>4h', r[4 + 8 * i:12 + 8 * i]) for i in range(4)]
            t &= 7
            if t == 2:
                out.append((m, [cs[0], cs[1], cs[2]]))
            elif t == 3:
                out += [(m, [cs[0], cs[1], cs[2]]), (m, [cs[1], cs[3], cs[2]])]
            elif t == 4:
                cnt, ofs = struct.unpack('>II', r[28:36])
                st = cs[:3] + [struct.unpack('>4h', self.u[pool + 8 * (ofs + j):pool + 8 * (ofs + j) + 8]) for j in range(cnt)]
                for i in range(len(st) - 2):
                    tri = [st[i], st[i + 1], st[i + 2]] if i % 2 == 0 else [st[i + 1], st[i], st[i + 2]]
                    out.append((m, tri))
        return out


def mat_trs(pos, rot, scale):
    ""
    rx, ry, rz = (math.radians(a) for a in rot)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    R = [[cy * cz, sx * sy * cz - cx * sz, cx * sy * cz + sx * sz],
         [cy * sz, sx * sy * sz + cx * cz, cx * sy * sz - sx * cz],
         [-sy, sx * cy, cx * cy]]
    return [[R[i][0] * scale[0], R[i][1] * scale[1], R[i][2] * scale[2], pos[i]] for i in range(3)]


def mat_mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) + (A[i][3] if j == 3 else 0) for j in range(4)] for i in range(3)]


def apply(M, v):
    return [M[i][0] * v[0] + M[i][1] * v[1] + M[i][2] * v[2] + M[i][3] for i in range(3)]


def hidden_parts(objs, boxes=None):
    ""




    hid, sets, meshes = set(), {}, [i for i, ob in enumerate(objs) if ob['type'] == 2]
    for i in meshes:
        ob = objs[i]
        if ob['flags'] & 0x400:
            hid.add(i); continue
        if 0 <= ob['parent'] < len(objs) and 'nvisib' in objs[ob['parent']]['name'].lower():
            hid.add(i); continue
        m = re.match(r'^(.*?\D)(_?frame)?(\d+)$', ob['name'].lower())
        if m:
            sets.setdefault((ob['parent'], m[1], bool(m[2])), []).append((int(m[3]), i))

    def overlap(a, b):
        if not boxes or a not in boxes or b not in boxes:
            return False
        (l1, h1), (l2, h2) = boxes[a], boxes[b]
        inter = va = vb = 1.0
        for k in range(3):
            w = min(h1[k], h2[k]) - max(l1[k], l2[k])
            if w <= 0:
                return False
            inter *= w; va *= max(h1[k] - l1[k], 1e-6); vb *= max(h2[k] - l2[k], 1e-6)
        return inter >= 0.5 * min(va, vb)
    def vol(i):
        if not boxes or i not in boxes:
            return None
        lo, hi = boxes[i]
        return max(hi[0] - lo[0], 1e-6) * max(hi[1] - lo[1], 1e-6) * max(hi[2] - lo[2], 1e-6)
    allv = None
    if boxes:
        lo = [min(b[0][k] for b in boxes.values()) for k in range(3)]; hi = [max(b[1][k] for b in boxes.values()) for k in range(3)]
        allv = max(hi[0] - lo[0], 1e-6) * max(hi[1] - lo[1], 1e-6) * max(hi[2] - lo[2], 1e-6)
    firsts = set()
    for (_p, _stem, frames), mem in sets.items():
        mem.sort()
        nums = [n for n, _i in mem]
        if len(mem) < 2 or nums != list(range(1, len(mem) + 1)):
            continue
        idx = [i for _n, i in mem]
        if allv is None or any(vol(i) is None or vol(i) > 0.02 * allv for i in idx):
            continue
        if not all(overlap(idx[0], j) for j in idx[1:]):
            continue
        firsts.add(idx[0])
        hid.update(idx[1:] if frames else idx)
    if meshes and all(i in hid for i in meshes):
        hid -= firsts
    return hid


def find(folder, ident):
    for i, rel, name in models(folder, readable=False):
        if i == ident:
            return rel, name
    raise ValueError(f'no HSF model {ident}')


def extract(folder, ident, out, log=print):
    import capmodel, discmodel, gxtex
    rel, name = find(folder, ident)
    k = int(name.rsplit(' ', 1)[1])
    b = open(os.path.join(folder, rel), 'rb').read()
    o, size, kind = entries(b)[k]
    H = HSF(unpack(b, o, size, kind))
    u = H.u
    objs = H.objects()
    world = {}

    def W(i):
        if i in world:
            return world[i]
        world[i] = None
        ob = objs[i]
        M = mat_trs(ob['pos'], ob['rot'], ob['scale'])
        if 0 <= ob['parent'] < len(objs) and ob['parent'] != i:
            P = W(ob['parent'])
            if P:
                M = mat_mul(P, M)
        world[i] = M
        return M
    VG, NG, SG = H.groups('vertex'), H.groups('normal'), H.groups('st')
    boxes = {}
    for i, ob in enumerate(objs):
        if ob['type'] == 2 and 0 <= ob['vertex'] < len(VG):
            try:
                _n, vc, va = VG[ob['vertex']]
                M = W(i)
                P = [apply(M, struct.unpack('>3f', u[va + 12 * j:va + 12 * j + 12])) if M else
                     struct.unpack('>3f', u[va + 12 * j:va + 12 * j + 12]) for j in range(vc)]
                if P:
                    boxes[i] = ([min(p[k] for p in P) for k in range(3)], [max(p[k] for p in P) for k in range(3)])
            except struct.error:
                pass
    hidden = hidden_parts(objs, boxes)
    os.makedirs(out, exist_ok=True)
    surfaces, keys, texid, seeth = [], {}, {}, {}
    for i, ob in enumerate(objs):
        if ob['type'] != 2 or not 0 <= ob['face'] < H.h['face'][1] or not 0 <= ob['vertex'] < len(VG):
            continue
        if i in hidden:
            continue
        _n, vc, va = VG[ob['vertex']]
        try:
            V = [struct.unpack('>3f', u[va + 12 * j:va + 12 * j + 12]) for j in range(vc)]
        except struct.error:
            log(f'hsfmodel: {ob["name"]}: its vertices run past the file'); continue
        N = []
        if 0 <= ob['normal'] < len(NG):
            _n, nc, na = NG[ob['normal']]
            N = [struct.unpack('>3f', u[na + 12 * j:na + 12 * j + 12]) for j in range(nc) if na + 12 * j + 12 <= len(u)]
        S = []
        if 0 <= ob['st'] < len(SG):
            _n, sc, sa = SG[ob['st']]
            S = [struct.unpack('>2f', u[sa + 8 * j:sa + 8 * j + 8]) for j in range(sc) if sa + 8 * j + 8 <= len(u)]



        M = W(i)
        if M:
            V = [apply(M, v) for v in V]
        Rn = [[M[r][c] for c in range(3)] for r in range(3)] if M else None
        bysurf = {}
        try:
            FACES = H.faces(ob['face'])
        except struct.error:
            log(f'hsfmodel: {ob["name"]}: its faces run past the file'); FACES = []
        for m, tri in FACES:
            if any(not 0 <= c[0] < len(V) for c in tri):
                continue
            bm = H.material_bitmap(m)
            tid = None
            if bm is not None:
                if bm not in texid:
                    texid[bm] = None
                    try:
                        w, h, fmt, data, pal, pf = H.bitmap(bm)
                        px = gxtex.decode_rgba(data, w, h, fmt, pal, pf)
                        t = f'{bm:04x}'
                        discmodel.write_png(os.path.join(out, f'tex_{t}.png'), w, h, px)
                        raw = data[:gxtex.tex_bytes(w, h, fmt)]
                        keys[t] = {'w': w, 'h': h, 'fmt': fmt, 'tex': f'{gxtex.xxh64(raw):016x}',
                                   'tlut': f'{gxtex.tlut_hash(raw, fmt, pal):016x}' if pal else '0' * 16}
                        texid[bm] = t
                        seeth[t] = any(px[a] < 250 for a in range(3, len(px), 4))
                    except (ValueError, KeyError, IndexError, struct.error) as ex:
                        log(f'hsfmodel: bitmap {bm}: {ex}')
                tid = texid[bm]
            key = tid if tid else ('c', m)
            sf = bysurf.get(key)
            if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                sf = bysurf[key] = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}
                if tid and seeth.get(tid):
                    sf['see'] = 'xlu'
                if not tid:
                    sf['dif'] = [round(x / 255, 3) for x in H.material_colour(m)] + [1.0]
                surfaces.append(sf)
            for c in tri:
                sf['indices'].append(len(sf['positions']) // 3)
                sf['positions'] += list(V[c[0]])
                st = S[c[3]] if 0 <= c[3] < len(S) else (0.0, 0.0)
                sf['uvs'] += [st[0], st[1]]
                n = N[c[1]] if 0 <= c[1] < len(N) else (0.0, 1.0, 0.0)
                if Rn:
                    n = [Rn[r][0] * n[0] + Rn[r][1] * n[1] + Rn[r][2] * n[2] for r in range(3)]
                ln = math.sqrt(sum(a * a for a in n)) or 1
                if not math.isfinite(ln):
                    n, ln = (0.0, 1.0, 0.0), 1.0
                sf['normals'] += [round(a / ln, 4) for a in n]
    surfaces = [s for s in surfaces if s['indices']]
    if not surfaces:
        raise ValueError(f'{rel} {name}: no triangles read')
    allp = [v for s in surfaces for v in s['positions']]
    if not all(math.isfinite(v) and abs(v) < 1e7 for v in allp):
        raise ValueError(f'{rel} {name}: the vertices did not read as numbers')
    lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        s['positions'] = [round((v - c[i % 3]) / sc, 5) for i, v in enumerate(s['positions'])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
    title = next((ob['name'] for ob in objs if ob['type'] == 2 and ob['name']), name)
    res = {'name': name, 'title': title, 'id': ident, 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV,
           'from': "the player's own disc (tools/hsfmodel.py, Hudson HSF)"}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'hsfmodel: {name}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, rel, n in models(a[1]):
            if g in (rel + n).lower():
                print(f'  {i}  {rel:24} {n}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
