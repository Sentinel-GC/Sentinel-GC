#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""



























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, struct, sys
import readerkit

RV = 2
GX_FMT = {0: 4, 1: 14, 2: 5, 3: 0, 4: 1, 5: 2, 6: 3, 7: 6}
PRIMS = {0x80, 0x88, 0x90, 0x98, 0xa0, 0xa8, 0xb0, 0xb8}
GROUPS = (('pikis', 'Pikmin and Olimar'), ('tekis', 'Creatures'), ('bosses', 'Creatures'), ('ufoparts', 'Ship parts'),
          ('courses', 'Areas'), ('objects', 'Objects'), ('effects', 'Effects'), ('shapes', 'Interface shapes'))


def blocks(b):
    ""
    o, out = 0, {}
    while o + 8 <= len(b):
        cid, ln = struct.unpack('>II', b[o:o + 8])
        out.setdefault(cid, []).append((o + 8, ln))
        if cid == 0xffff or ln > len(b):
            break
        o += 8 + ln
    return out


def body(b, ch, cid):
    ""
    if cid not in ch:
        return 0, None
    s = ch[cid][0][0]
    return struct.unpack('>I', b[s:s + 4])[0], s - 8 + 0x20


def is_mod(b):
    return len(b) > 0x40 and b[:4] == b'\0\0\0\0' and 0xffff in blocks(b) and 0x50 in blocks(b)


def stride(vd):
    return 4 + (vd & 1) + ((vd >> 1) & 1) + 2 * bin((vd >> 2) & 0x3fff).count('1')


def draw_list(d, st):
    ""
    o, prims = 0, []
    while o < len(d):
        op = d[o]
        if op == 0:
            return prims if not any(d[o:]) else None
        if op & 0xf8 not in PRIMS or o + 3 > len(d):
            return None
        n = struct.unpack('>H', d[o + 1:o + 3])[0]
        o += 3
        if o + n * st > len(d):
            return None
        prims.append((op & 0xf8, [d[o + i * st:o + (i + 1) * st] for i in range(n)]))
        o += n * st
    return prims


def triangles(op, idx):
    if op == 0x90:
        return [idx[i:i + 3] for i in range(0, len(idx) - 2, 3)]
    if op == 0x98:
        return [(idx[i], idx[i + 1], idx[i + 2]) if i % 2 == 0 else (idx[i + 1], idx[i], idx[i + 2]) for i in range(len(idx) - 2)]
    if op == 0xa0:
        return [(idx[0], idx[i], idx[i + 1]) for i in range(1, len(idx) - 1)]
    if op == 0x80:
        return [t for i in range(0, len(idx) - 3, 4) for t in ((idx[i], idx[i + 1], idx[i + 2]), (idx[i], idx[i + 2], idx[i + 3]))]
    return []


def meshes(b, ch):
    n, o = body(b, ch, 0x50)
    out = []
    for _ in range(n):
        joint, vd, ng = struct.unpack('>III', b[o:o + 12]); o += 12
        groups = []
        for _ in range(ng):
            nd = struct.unpack('>I', b[o:o + 4])[0]; o += 4
            deps = list(struct.unpack(f'>{nd}h', b[o:o + 2 * nd])); o += 2 * nd
            nl = struct.unpack('>I', b[o:o + 4])[0]; o += 4
            lists = []
            for _ in range(nl):
                _fl, _cull, size = struct.unpack('>III', b[o:o + 12]); o += 12
                o = (o + 31) & ~31
                lists.append(b[o:o + size]); o += size
            groups.append((deps, lists))
        out.append((joint, vd, groups))
    return out


def joint_records(b, ch):
    n, o = body(b, ch, 0x60)
    out = []
    for _ in range(n):
        parent, _flags = struct.unpack('>iI', b[o:o + 8])
        f = struct.unpack('>16f', b[o + 8:o + 72])
        npair = struct.unpack('>I', b[o + 72:o + 76])[0]
        pairs = [struct.unpack('>HH', b[o + 76 + 4 * i:o + 80 + 4 * i]) for i in range(npair)]
        o += 76 + 4 * npair
        out.append({'parent': parent, 'box': (f[0:3], f[3:6]), 'scale': f[7:10],
                    'rot': [math.degrees(a) for a in f[10:13]],
                    'pos': f[13:16], 'pairs': pairs})
    return out


def materials(b, ch):
    ""

    if 0x30 not in ch:
        return []
    s, ln = ch[0x30][0]
    nm = struct.unpack('>I', b[s:s + 4])[0]
    end = s + ln
    if nm == 0:
        return []

    def walk(o, kf):
        mats = []
        for _ in range(nm):
            if o + 12 > end:
                return None
            fl, word, col = struct.unpack('>IiI', b[o:o + 12]); o += 12
            if fl & 0xfff00000:
                return None
            m = {'flags': fl, 'word': word, 'colour': col, 'tex': []}
            mats.append(m)
            if not fl & 1:
                continue
            o += 64
            n = struct.unpack('>I', b[o:o + 4])[0]; o += 4
            if n > 8:
                return None
            o += 4 * n
            nd = struct.unpack('>I', b[o:o + 4])[0]; o += 4
            if nd > 8:
                return None
            for _ in range(nd):
                m['tex'].append(struct.unpack('>I', b[o:o + 4])[0])
                o += 52
                for _ in range(3):
                    c = struct.unpack('>I', b[o:o + 4])[0]; o += 4
                    if c > 1000:
                        return None
                    if c:
                        o += 4 + c * kf
            if o > end:
                return None
        return mats, o
    for kf in (16, 12):
        for o in range(s + 0x18, end - 11, 4):
            if b[o] or b[o + 1] & 0xf0:
                continue
            r = walk(o, kf)
            if r and end - 0x40 < r[1] <= end and not any(b[r[1]:end]):
                return r[0]
    return None


def pictures(b, ch):
    ""
    n, o = body(b, ch, 0x20)
    out = []
    for _ in range(n):
        w, h, fmt = struct.unpack('>HHI', b[o:o + 8])
        size = struct.unpack('>I', b[o + 0x1c:o + 0x20])[0]
        out.append((w, h, GX_FMT.get(fmt), b[o + 0x20:o + 0x20 + size]))
        o += 0x20 + size
    return out


def settings(b, ch):
    ""
    n, o = body(b, ch, 0x22)
    return [(struct.unpack('>H', b[o + 12 * i:o + 12 * i + 2])[0], (b[o + 12 * i + 4], b[o + 12 * i + 5])) for i in range(n)]


def _dir(path):
    b = open(path, 'rb').read()
    _tot, n = struct.unpack('>II', b[:8])
    o, out = 8, []
    for _ in range(n):
        off, size, nl = struct.unpack('>III', b[o:o + 12])
        out.append((off, size, b[o + 12:o + 12 + nl].split(b'\0')[0].decode('ascii', 'replace')))
        o += 12 + nl
    return out


def ident(rel):
    return 'pkm_' + hashlib.sha1(rel.encode()).hexdigest()[:12]


def group(rel):
    r = rel.lower()
    return next((g for k, g in GROUPS if f'{k}/' in r or r.startswith(k)), 'Other models')


def models(folder):
    ""
    out, seen = [], set()
    for dp, _dn, fn in sorted(os.walk(folder)):
        for f in sorted(fn):
            if f.lower().endswith('.mod'):
                rel = os.path.relpath(os.path.join(dp, f), folder).replace('\\', '/')
                seen.add(rel.split('dataDir/', 1)[-1])
                out.append((ident(rel), rel, rel.rsplit('/', 1)[-1][:-4]))
    for dp, _dn, fn in sorted(os.walk(folder)):
        for f in sorted(fn):
            if f.lower().endswith('.dir') and f[:-4] + '.arc' in fn:
                arc = os.path.relpath(os.path.join(dp, f[:-4] + '.arc'), folder).replace('\\', '/')
                for _off, size, name in _dir(os.path.join(dp, f)):
                    if name.lower().endswith('.mod') and size and name not in seen:
                        seen.add(name)
                        rel = f'{arc}:{name}'
                        out.append((ident(rel), rel, name.rsplit('/', 1)[-1][:-4]))
    return out


def read(folder, rel):
    if ':' in rel:
        arc, name = rel.split(':', 1)
        for off, size, n in _dir(os.path.join(folder, arc[:-4] + '.dir')):
            if n == name:
                with open(os.path.join(folder, arc), 'rb') as f:
                    f.seek(off)
                    return f.read(size)
        raise KeyError(rel)
    return open(os.path.join(folder, rel), 'rb').read()


def find(folder, ident_):
    for i, rel, name in models(folder):
        if i == ident_:
            return rel, name
    raise KeyError(f'no Pikmin model {ident_}')


def extract(folder, ident_, out, log=print):
    import capmodel, discmodel, gxtex
    rel, name = find(folder, ident_)
    b = read(folder, rel)
    ch = blocks(b)
    vec = lambda cid, k: [struct.unpack(f'>{k}f', b[s + 4 * k * i:s + 4 * k * (i + 1)]) for n, s in [body(b, ch, cid)] for i in range(n)]
    P, N, T = vec(0x10, 3), vec(0x11, 3), vec(0x18, 2)
    js = joint_records(b, ch)
    W = readerkit.chain(js) if js else []
    n4, s4 = body(b, ch, 0x40)
    vm = list(struct.unpack(f'>{n4}h', b[s4:s4 + 2 * n4])) if n4 else []
    mats = materials(b, ch)
    mat_of = {}
    for j in js:
        for m, k in j['pairs']:
            mat_of.setdefault(k, m)
    pics, sets = pictures(b, ch), settings(b, ch)
    os.makedirs(out, exist_ok=True)
    texid, keys, seeth = {}, {}, {}

    def picture(k):
        if k in texid:
            return texid[k]
        texid[k] = None
        if 0 <= k < len(pics) and pics[k][2] is not None:
            w, h, fmt, data = pics[k]
            try:
                px = gxtex.decode_rgba(data, w, h, fmt)
                t = f'{k:04x}'
                discmodel.write_png(os.path.join(out, f'tex_{t}.png'), w, h, px)
                raw = data[:gxtex.tex_bytes(w, h, fmt)]
                keys[t] = {'w': w, 'h': h, 'fmt': fmt, 'tex': f'{gxtex.xxh64(raw):016x}', 'tlut': '0' * 16}
                seeth[t] = any(px[a] < 250 for a in range(3, len(px), 4))
                texid[k] = t
            except (ValueError, KeyError, IndexError, struct.error) as ex:
                log(f'pikminmod: picture {k}: {ex}')
        return texid[k]
    surfaces, bysurf, unread = [], {}, 0
    for mi, (jn, vd, groups) in enumerate(meshes(b, ch)):
        st, q = stride(vd), (vd & 1) + ((vd >> 1) & 1)
        has_uv = bool(vd >> 3 & 0xff)
        m = mats[mat_of[mi]] if mats and mi in mat_of and mat_of[mi] < len(mats) else None
        tid, wrap = None, (1, 1)
        if has_uv and pics:
            s_ = (m['tex'][0] if m and m['tex'] else (m['word'] if m and m['word'] >= 0 else 0))
            pic, wrap = sets[s_] if 0 <= s_ < len(sets) else (0, (1, 1))
            tid = picture(pic)
        key = tid if tid else ('c', m['colour'] if m else None)
        slots = [None] * 10
        for deps, lists in groups:
            for k, d in enumerate(deps[:10]):
                if d >= 0:
                    slots[k] = d
            for dl in lists:
                prims = draw_list(dl, st)
                if prims is None:
                    unread += 1
                    log(f'pikminmod: {name}: a draw list of mesh {mi} does not read with corners of {st} bytes (vertex description {vd:#x})')
                for op, corners in prims or []:
                    idx = []
                    for c in corners:
                        sl = (slots[c[0] // 3] if c[0] // 3 < 10 else None) if vd & 1 else slots[0]
                        jm = (vm[sl] if vm and sl is not None and sl < len(vm) else (jn if vm else -1))
                        pi, ni = struct.unpack('>HH', c[q:q + 4])
                        ti = struct.unpack('>H', c[q + 4 + 2 * bool(vd & 4):q + 6 + 2 * bool(vd & 4)])[0] if has_uv else None
                        M = W[jm] if 0 <= jm < len(W) else None
                        p = P[pi] if pi < len(P) else (0.0, 0.0, 0.0)
                        n = N[ni] if ni < len(N) else (0.0, 1.0, 0.0)
                        if M:
                            p = readerkit.apply(M, p)
                            n = [M[r][0] * n[0] + M[r][1] * n[1] + M[r][2] * n[2] for r in range(3)]
                        ln = math.sqrt(sum(a * a for a in n)) or 1
                        idx.append((p, [round(a / ln, 4) for a in n], T[ti] if ti is not None and ti < len(T) else (0.0, 0.0)))
                    for tri in triangles(op, idx):
                        sf = bysurf.get(key)
                        if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                            sf = bysurf[key] = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}
                            if tid and seeth.get(tid):
                                sf['see'] = 'xlu'
                            if tid and wrap != (1, 1):
                                sf['wrap'] = [min(2, x) for x in wrap]
                            if not tid:
                                c_ = m['colour'] if m else 0xffffffff
                                sf['dif'] = [round((c_ >> sh & 255) / 255, 3) for sh in (24, 16, 8)] + [1.0]
                            surfaces.append(sf)
                        for p, n, t in tri:
                            sf['indices'].append(len(sf['positions']) // 3)
                            sf['positions'] += list(p)
                            sf['normals'] += n
                            sf['uvs'] += [t[0], t[1]]
    surfaces = [s for s in surfaces if s['indices']]
    if not surfaces:
        raise ValueError(f'{rel}: no triangles read')
    allp = [v for s in surfaces for v in s['positions']]
    if not all(math.isfinite(v) and abs(v) < 1e7 for v in allp):
        raise ValueError(f'{rel}: the vertices did not read as numbers')
    lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        s['positions'] = [round((v - c[i % 3]) / sc, 5) for i, v in enumerate(s['positions'])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
    res = {'name': name, 'title': name, 'id': ident_, 'group': group(rel), 'surfaces': surfaces, 'levelled_deg': 0,
           'tex_keys': keys, 'rv': RV, 'from': "the player's own disc (tools/pikminmod.py, Pikmin .mod)",
           **({'materials_unread': True} if mats is None else {}), **({'lists_unread': unread} if unread else {})}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'pikminmod: {name}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, rel, n in models(a[1]):
            if g in (rel + n).lower():
                print(f'  {i}  {rel:48} {n}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
