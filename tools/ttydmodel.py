#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""

































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, struct, sys

RV = 1


GROUPS = (('c_', 'Characters'), ('e_', 'Enemies'), ('b_', 'Battle'), ('a_', 'Stages'), ('o_', 'Objects'), ('i_', 'Items'),
          ('k_', 'Characters'), ('n_', 'Characters'), ('p_', 'Partners'), ('m_', 'Mario'))
S_SHAPE, S_POLY, S_POS, S_PIDX, S_NRM, S_NIDX, S_COL, S_CIDX, S_UVIDX0, S_UV = 0, 1, 2, 3, 4, 5, 6, 7, 8, 16
S_TSET, S_TEX, S_GROUP, S_VIS, S_XF, S_NODE = 18, 19, 20, 21, 22, 23


def header(b):
    ""
    if len(b) < 0x1b0 or not 0x1b0 <= struct.unpack('>I', b[:4])[0] <= len(b):
        return None
    cnt = struct.unpack('>25I', b[0xe8:0x14c])
    off = struct.unpack('>25I', b[0x14c:0x1b0])
    if off[0] != 0x1b0 or any(o > len(b) for o, n in zip(off, cnt) if n):
        return None
    return cnt, off


def is_model(b):
    return header(b) is not None


def u32s(b, off, cnt, s):
    return struct.unpack(f'>{cnt[s]}I', b[off[s]:off[s] + 4 * cnt[s]])


def vecs(b, off, cnt, s, k):
    return [struct.unpack(f'>{k}f', b[off[s] + 4 * k * i:off[s] + 4 * k * (i + 1)]) for i in range(cnt[s])]


def rot(deg):
    ""
    x, y, z = (math.radians(a) for a in deg)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    Rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    Ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    Rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    return mul3(Rz, mul3(Ry, Rx))


def mul3(A, B):
    return [[sum(A[r][k] * B[k][c] for k in range(3)) for c in range(3)] for r in range(3)]


def local(f, joint):
    ""
    T, S, R, O, RP, SP, PT1, PT2 = (f[i:i + 3] for i in range(0, 24, 3))
    Rm = mul3(rot(O), rot(R)) if joint else mul3(rot(R), rot(O))
    M = [[Rm[r][c] * S[c] for c in range(3)] for r in range(3)]

    q = [S[c] * -SP[c] + SP[c] - RP[c] for c in range(3)]
    t = [sum(Rm[r][c] * q[c] for c in range(3)) + RP[r] + T[r] + PT1[r] + PT2[r] for r in range(3)]
    return [M[r] + [t[r]] for r in range(3)]


def compose(A, B):
    return [[sum(A[r][k] * B[k][c] for k in range(3)) + (A[r][3] if c == 3 else 0) for c in range(4)] for r in range(3)]


def apply(M, p):
    return [M[r][0] * p[0] + M[r][1] * p[1] + M[r][2] * p[2] + M[r][3] for r in range(3)]


def nodes(b, off, cnt):
    ""
    out = []
    for i in range(cnt[S_NODE]):
        o = off[S_NODE] + 88 * i
        prev, child, shape, xf, xo, jf = struct.unpack('>iiiIII', b[o + 64:o + 88])
        out.append({'name': b[o:o + 64].split(b'\0')[0].decode('ascii', 'replace'), 'prev': prev, 'child': child,
                    'shape': shape, 'xf': xo // 24 if xo % 24 == 0 else xf, 'joint': jf & 1, 'parent': -1})
    for i, n in enumerate(out):
        c = n['child']
        seen = set()
        while 0 <= c < len(out) and c not in seen:
            seen.add(c)
            out[c]['parent'] = i
            c = out[c]['prev']
    return out


def world(b, off, cnt, nd, add=None):
    F = list(struct.unpack(f'>{cnt[S_XF]}f', b[off[S_XF]:off[S_XF] + 4 * cnt[S_XF]]))
    for i, v in (add or {}).items():
        if 0 <= i < len(F):
            F[i] += v
    W = [None] * len(nd)

    def w(i, depth=0):
        if W[i] is None:
            f = F[24 * nd[i]['xf']:24 * nd[i]['xf'] + 24]
            L = local(f, nd[i]['joint']) if len(f) == 24 else [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]]
            p = nd[i]['parent']
            W[i] = compose(w(p, depth + 1), L) if 0 <= p < len(nd) and depth < 64 else L
        return W[i]
    for i in range(len(nd)):
        w(i)
    return W


def clips(b, off, cnt):
    ""
    out = []
    for i in range(cnt[24] if len(cnt) > 24 else 0):
        o = off[24] + 64 * i
        out.append((b[o:o + 60].split(b'\0')[0].decode('ascii', 'replace'), struct.unpack('>I', b[o + 60:o + 64])[0]))
    return out


def clip(b, co):
    ""

    h = struct.unpack('>17I', b[co:co + 0x44])
    cn, of = h[1:9], h[9:17]
    loop, t0, t1 = struct.unpack('>Iff', b[co + of[0]:co + of[0] + 12]) if cn[0] else (0, 0.0, 0.0)
    keys = []
    for k in range(cn[1]):
        r = b[co + of[1] + 44 * k:co + of[1] + 44 * k + 44]
        w = struct.unpack('>10I', r[4:44])
        keys.append((struct.unpack('>f', r[:4])[0], [(w[2 * j], w[2 * j + 1]) for j in range(5)]))
    return {'size': h[0], 'counts': cn, 'offs': of, 'box': struct.unpack('>6f', b[co + 0x44:co + 0x5c]), 'loop': loop,
            'start': t0, 'end': t1, 'keys': keys}


def key_deltas(b, co, c, k):
    ""


    xs, vs = {}, {}
    if k >= len(c['keys']):
        return xs, vs
    pairs = c['keys'][k][1]
    s, n = pairs[4]
    i = 0
    for r in range(s, s + n):
        o = co + c['offs'][6] + 4 * r
        sk, v = b[o], struct.unpack('>b', b[o + 1:o + 2])[0]
        if b[o:o + 4] == b'\xff\0\0\0':
            i += 255
            continue
        i += sk
        xs[i] = xs.get(i, 0.0) + v / 16.0
    s, n = pairs[3]
    j = 0
    for r in range(s, s + n):
        o = co + c['offs'][5] + 2 * r
        j += b[o]
        vs[j] = vs.get(j, 0) + struct.unpack('>b', b[o + 1:o + 2])[0]
    return xs, vs


def ident(rel):
    return 'ttyd_' + hashlib.sha1(rel.encode()).hexdigest()[:12]


def group(name):
    return next((g for k, g in GROUPS if name.startswith(k)), 'Other models')


def models(folder):
    ""
    a = os.path.join(folder, 'a') if os.path.isdir(os.path.join(folder, 'a')) else folder
    out = []
    for f in sorted(os.listdir(a)):
        p = os.path.join(a, f)
        if f.endswith('-') or not os.path.isfile(p):
            continue
        with open(p, 'rb') as fh:
            h = fh.read(0x1b0)
        if len(h) == 0x1b0 and 0x1b0 <= struct.unpack('>I', h[:4])[0] <= os.path.getsize(p) and struct.unpack('>I', h[0x14c:0x150])[0] == 0x1b0:
            rel = os.path.relpath(p, folder).replace('\\', '/')
            out.append((ident(rel), rel, f))
    return out


def find(folder, ident_):
    for i, rel, name in models(folder):
        if i == ident_:
            return rel, name
    raise KeyError(f'no Paper Mario model {ident_}')


def tpl_pictures(t):
    ""
    if len(t) < 12 or t[:4] != b'\x00\x20\xaf\x30':
        return []
    n, o = struct.unpack('>II', t[4:12])
    out = []
    for i in range(n):
        io, po = struct.unpack('>II', t[o + 8 * i:o + 8 * i + 8])
        h, w, fmt, d = struct.unpack('>HHII', t[io:io + 12])
        out.append((w, h, fmt, t[d:], po))
    return out


def triangles(corners):
    ""

    return [(corners[0], corners[i], corners[i + 1]) for i in range(1, len(corners) - 1)]


def extract(folder, ident_, out, log=print, show_hidden=False, pose=''):
    import capmodel, discmodel, gxtex
    rel, name = find(folder, ident_)
    b = open(os.path.join(folder, rel), 'rb').read()
    cnt, off = header(b)
    P, N, UV = vecs(b, off, cnt, S_POS, 3), vecs(b, off, cnt, S_NRM, 3), vecs(b, off, cnt, S_UV, 2)
    PI, NI, TI = u32s(b, off, cnt, S_PIDX), u32s(b, off, cnt, S_NIDX), u32s(b, off, cnt, S_UVIDX0)
    POLY = [struct.unpack('>II', b[off[S_POLY] + 8 * i:off[S_POLY] + 8 * i + 8]) for i in range(cnt[S_POLY])]
    TSET = [struct.unpack('>II', b[off[S_TSET] + 8 * i:off[S_TSET] + 8 * i + 8]) for i in range(cnt[S_TSET])]
    vis = bytearray(b[off[S_VIS]:off[S_VIS] + cnt[S_VIS]])
    nd = nodes(b, off, cnt)
    add, vadd = {}, {}
    if pose:
        cl = clips(b, off, cnt)
        pick = cl[0] if pose == 'first' and cl else next((x for x in cl if pose in x[0]), None)
        if pick:
            c = clip(b, pick[1])
            add, vadd = key_deltas(b, pick[1], c, 0)
    W = world(b, off, cnt, nd, add)
    tp = os.path.join(folder, rel + '-')
    pics = tpl_pictures(open(tp, 'rb').read()) if os.path.isfile(tp) else []
    os.makedirs(out, exist_ok=True)
    texid, keys, seeth = {}, {}, {}

    def picture(k):
        if k in texid:
            return texid[k]
        texid[k] = None
        if 0 <= k < len(pics):
            w, h, fmt, data, _po = pics[k]
            try:
                px = gxtex.decode_rgba(data, w, h, fmt)
                t = f'{k:04x}'
                discmodel.write_png(os.path.join(out, f'tex_{t}.png'), w, h, px)
                raw = data[:gxtex.tex_bytes(w, h, fmt)]
                keys[t] = {'w': w, 'h': h, 'fmt': fmt, 'tex': f'{gxtex.xxh64(raw):016x}', 'tlut': '0' * 16}
                seeth[t] = any(px[a] < 250 for a in range(3, len(px), 4))
                texid[k] = t
            except (ValueError, KeyError, IndexError, struct.error) as ex:
                log(f'ttydmodel: picture {k}: {ex}')
        return texid[k]
    for j, dv in vadd.items():
        if 0 <= j < len(vis):
            vis[j] = 1 if vis[j] + dv > 0 else 0
    surfaces, bysurf, hidden = [], {}, 0
    for ni, n in enumerate(nd):
        si = n['shape']
        if si < 0 or si >= cnt[S_SHAPE]:
            continue
        if ni < len(vis) and not vis[ni] and not show_hidden:
            hidden += 1
            continue
        so = off[S_SHAPE] + 168 * si
        sf_ = struct.unpack('>26I', b[so + 64:so + 168])
        pos0, nrm0, uv0 = sf_[0], sf_[2], sf_[6]
        g0, gn = sf_[22], sf_[23]
        M = W[ni]
        for gi in range(g0, min(g0 + gn, cnt[S_GROUP])):
            go = off[S_GROUP] + 108 * gi
            gw = struct.unpack('>27I', b[go:go + 108])
            ts, p0, pn, ib_p, ib_n, _ib_c, ib_t = gw[4], gw[14], gw[15], gw[16], gw[17], gw[18], gw[19]
            tid = picture(TSET[ts][0]) if 0 <= ts < len(TSET) else None
            key = tid or 'c'
            for pi_ in range(p0, min(p0 + pn, len(POLY))):
                st, nc = POLY[pi_]
                corners = []
                for k in range(st, st + nc):
                    a = PI[ib_p + k] + pos0 if ib_p + k < len(PI) else 0
                    p = apply(M, P[a]) if a < len(P) else [0.0, 0.0, 0.0]
                    nn = (N[NI[ib_n + k] + nrm0] if ib_n + k < len(NI) and NI[ib_n + k] + nrm0 < len(N) else (0.0, 1.0, 0.0))
                    nn = [M[r][0] * nn[0] + M[r][1] * nn[1] + M[r][2] * nn[2] for r in range(3)]
                    ln = math.sqrt(sum(x * x for x in nn)) or 1
                    t = (UV[TI[ib_t + k] + uv0] if tid and ib_t + k < len(TI) and TI[ib_t + k] + uv0 < len(UV) else (0.0, 0.0))
                    corners.append((p, [round(x / ln, 4) for x in nn], t))
                for tri in triangles(corners):
                    sf = bysurf.get(key)
                    if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                        sf = bysurf[key] = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}
                        if tid and seeth.get(tid):
                            sf['see'] = 'xlu'
                        if not tid:
                            sf['dif'] = [1.0, 1.0, 1.0, 1.0]
                        surfaces.append(sf)
                    for p, nn, t in tri:
                        sf['indices'].append(len(sf['positions']) // 3)
                        sf['positions'] += list(p)
                        sf['normals'] += nn
                        sf['uvs'] += [t[0], t[1]]
    surfaces = [s for s in surfaces if s['indices']]
    if not surfaces and hidden and not show_hidden:
        res = extract(folder, ident_, out, log, show_hidden=True, pose=pose)
        res['all_hidden'] = True
        open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
        return res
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
    res = {'name': name, 'title': name, 'id': ident_, 'group': group(name), 'surfaces': surfaces, 'levelled_deg': 0,
           'tex_keys': keys, 'rv': RV, 'from': "the player's own disc (tools/ttydmodel.py, Paper Mario TTYD models)",
           **({'hidden_nodes': hidden} if hidden else {})}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'ttydmodel: {name}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, rel, n in models(a[1]):
            if g in (rel + n).lower():
                print(f'  {i}  {rel:32} {n}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
