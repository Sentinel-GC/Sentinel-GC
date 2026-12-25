#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --flip --hide --hole --mm --paint --pose env: -"""























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import array, io, json, math, os, struct, sys, zipfile







def load(d):
    import modelpack
    return modelpack.unpack(d)


def _rows(flat, k, conv=float):
    return [[conv(flat[i + j]) for j in range(k)] for i in range(0, len(flat) // k * k, k)]


def _mat(pose, j):
    ""
    n = len(pose); j = 0 if j < 0 else n - 1 if j >= n else j
    M = pose[j]
    return [[float(M[r][c]) for c in range(4)] for r in range(3)]


def _skin(s, V, pose, w_point):
    sj = _rows(s['sj'], 4, int); sw = _rows(s['sw'], 4)
    cache = {}
    out = []
    for i, v in enumerate(V):
        ax = ay = az = 0.0
        jj, ww = (sj[i] if i < len(sj) else [0, 0, 0, 0]), (sw[i] if i < len(sw) else [0, 0, 0, 0])
        for k in range(4):
            w = ww[k]
            if not w:
                continue
            M = cache.get(jj[k]) or cache.setdefault(jj[k], _mat(pose, jj[k]))
            t = (M[0][3], M[1][3], M[2][3]) if w_point else (0.0, 0.0, 0.0)
            ax += w * (M[0][0] * v[0] + M[0][1] * v[1] + M[0][2] * v[2] + t[0])
            ay += w * (M[1][0] * v[0] + M[1][1] * v[1] + M[1][2] * v[2] + t[1])
            az += w * (M[2][0] * v[0] + M[2][1] * v[1] + M[2][2] * v[2] + t[2])
        out.append([ax, ay, az])
    return out


def _flip(V):
    return [[x, -y, -z] for x, y, z in V]


def surface_points(s, pose=None, flip=False):
    ""

    P = _rows(s['positions'], 3)
    if pose is not None and len(pose) and s.get('sj'):
        P = _skin(s, P, pose, True)
    return _flip(P) if flip else P


def surface_normals(s, pose=None, flip=False):
    N = _rows(s['normals'], 3)
    if pose is not None and len(pose) and s.get('sj'):
        N = [[x / L, y / L, z / L] if (L := math.sqrt(x * x + y * y + z * z)) else [x, y, z] for x, y, z in _skin(s, N, pose, False)]
    return _flip(N) if flip else N


def shown(m, hide=()):
    hide = set(hide or ())
    return [(i, s) for i, s in enumerate(m['surfaces']) if i not in hide and len(s.get('indices') or []) >= 3]




def _f32(rows):
    return array.array('f', (float(x) for r in rows for x in r)).tobytes() if sys.byteorder == 'little' else \
        struct.pack('<%df' % sum(len(r) for r in rows), *(float(x) for r in rows for x in r))


def glb(m, d, out, hide=(), pose=None, flip=False, paint=None):
    ""
    bin_ = bytearray(); views, accs, meshes_p, mats, texs, imgs, img_of = [], [], [], [], [], [], {}

    def add(data, target=None):
        while len(bin_) % 4:
            bin_.append(0)
        o = len(bin_); bin_.extend(data)
        v = {'buffer': 0, 'byteOffset': o, 'byteLength': len(data)}
        if target:
            v['target'] = target
        views.append(v); return len(views) - 1

    def acc(rows, ctype, typ, target, mm=False):
        data = _f32(rows) if ctype == 5126 else struct.pack('<%dI' % len(rows), *rows)
        a = {'bufferView': add(data, target), 'componentType': ctype, 'count': len(rows), 'type': typ}
        if mm:
            R = [[struct.unpack('<f', struct.pack('<f', x))[0] for x in r] for r in rows]
            a['min'] = [min(r[k] for r in R) for k in range(len(R[0]))]; a['max'] = [max(r[k] for r in R) for k in range(len(R[0]))]
        accs.append(a); return len(accs) - 1
    ntri = 0
    for i, s in shown(m, hide):
        P = surface_points(s, pose, flip)
        idx = [int(x) for x in s['indices']]
        idx = idx[:len(idx) // 3 * 3]
        prim = {'attributes': {'POSITION': acc(P, 5126, 'VEC3', 34962, True)}, 'indices': acc(idx, 5125, 'SCALAR', 34963)}
        if s.get('normals') and len(s['normals']) == len(s['positions']):
            prim['attributes']['NORMAL'] = acc(surface_normals(s, pose, flip), 5126, 'VEC3', 34962)
        mat = {'name': f'surface {i}', 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': 0.8}, 'doubleSided': True}
        dif = paint if (paint and s.get('paint')) else s.get('dif')
        if dif:
            mat['pbrMetallicRoughness']['baseColorFactor'] = [float(x) for x in dif[:4]]
        tp = os.path.join(d, f"tex_{s['texture']}.png") if s.get('texture') else None
        if tp and os.path.exists(tp) and s.get('uvs') and len(s['uvs']) // 2 == len(P):
            prim['attributes']['TEXCOORD_0'] = acc(_rows(s['uvs'], 2), 5126, 'VEC2', 34962)
            if tp not in img_of:
                imgs.append({'bufferView': add(open(tp, 'rb').read()), 'mimeType': 'image/png'}); img_of[tp] = len(imgs) - 1
                w = s.get('wrap') or [1, 1]
                mode = {0: 33071, 1: 10497, 2: 33648}
                texs.append({'source': img_of[tp], 'sampler': len(texs)})
                img_of[tp + '#t'] = len(texs) - 1
                texs[-1]['_wrap'] = [mode.get(w[0], 10497), mode.get(w[1], 10497)]
            mat['pbrMetallicRoughness']['baseColorTexture'] = {'index': img_of[tp + '#t']}
        if s.get('see'):
            mat['alphaMode'] = 'BLEND'
        mats.append(mat); prim['material'] = len(mats) - 1
        meshes_p.append(prim); ntri += len(idx) // 3
    if not meshes_p:
        raise ValueError('nothing to export (every part hidden?)')
    samplers = [{'wrapS': t['_wrap'][0], 'wrapT': t['_wrap'][1]} for t in texs]
    for t in texs:
        t.pop('_wrap')
    g = {'asset': {'version': '2.0', 'generator': 'Sentinel modelexport (from the player\'s own disc)'},
         'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': m.get('name') or 'model'}],
         'meshes': [{'name': m.get('name') or 'model', 'primitives': meshes_p}], 'materials': mats,
         'accessors': accs, 'bufferViews': views, 'buffers': [{'byteLength': len(bin_)}]}
    if texs:
        g.update(textures=texs, images=imgs, samplers=samplers)
    while len(bin_) % 4:
        bin_.append(0)
    g['buffers'][0]['byteLength'] = len(bin_)
    js = json.dumps(g, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    with open(out, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack('<II', len(bin_), 0x004E4942)); f.write(bin_)
    return {'format': 'glb', 'file': out, 'pieces': len(meshes_p), 'triangles': ntri, 'pictures': len(imgs), 'bytes': os.path.getsize(out)}


def read_glb(path):
    ""
    b = open(path, 'rb').read()
    magic, ver, n = struct.unpack('<III', b[:12])
    if magic != 0x46546C67 or ver != 2 or n != len(b):
        raise ValueError('not a glTF 2 binary')
    jl, jt = struct.unpack('<II', b[12:20]); j = json.loads(b[20:20 + jl])
    o = 20 + jl; bl, bt = struct.unpack('<II', b[o:o + 8])
    return j, b[o + 8:o + 8 + bl]




def join(m, hide=(), pose=None, flip=False):
    ""
    Ps, Ts, base = [], [], 0
    for _i, s in shown(m, hide):
        P = surface_points(s, pose, flip); idx = [int(x) for x in s['indices']]
        idx = idx[:len(idx) // 3 * 3]
        Ps.extend(P); Ts.extend([idx[k] + base, idx[k + 1] + base, idx[k + 2] + base] for k in range(0, len(idx), 3)); base += len(P)
    if not Ps:
        raise ValueError('nothing to export (every part hidden?)')
    return Ps, Ts


def _ptp(P):
    return [max(p[k] for p in P) - min(p[k] for p in P) for k in range(3)] if P else [0.0, 0.0, 0.0]


def weld(P, T, tol=None):
    ""
    size = float(max(_ptp(P))) or 1.0
    tol = tol or size * 1e-5
    first, inv = {}, []
    P2 = []
    for p in P:
        q = (round(p[0] / tol), round(p[1] / tol), round(p[2] / tol))
        k = first.get(q)
        if k is None:
            k = first[q] = len(P2); P2.append(list(p))
        inv.append(k)
    T2, seen = [], set()
    for t in T:
        a, b, c = inv[t[0]], inv[t[1]], inv[t[2]]
        if a == b or b == c or a == c:
            continue
        A, B, C = P2[a], P2[b], P2[c]
        u = (B[0] - A[0], B[1] - A[1], B[2] - A[2]); v = (C[0] - A[0], C[1] - A[1], C[2] - A[2])
        cx, cy, cz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
        if math.sqrt(cx * cx + cy * cy + cz * cz) <= tol * tol:
            continue
        key = tuple(sorted((a, b, c)))
        if key in seen:
            continue
        seen.add(key); T2.append([a, b, c])
    used = sorted({i for t in T2 for i in t})
    remap = {o: n for n, o in enumerate(used)}
    return [P2[i] for i in used], [[remap[a], remap[b], remap[c]] for a, b, c in T2]


def edges(T):
    ""
    E = {}
    for t in T:
        for i in range(3):
            a, b = int(t[i]), int(t[(i + 1) % 3])
            E.setdefault((min(a, b), max(a, b)), []).append((a, b))
    return E


def boundary_loops(T):
    ""
    E = edges(T)
    nxt = {}
    for k, v in E.items():
        if len(v) == 1:
            a, b = v[0]
            nxt.setdefault(b, []).append(a)
    loops, seen = [], set()
    for s in list(nxt):
        if s in seen:
            continue
        loop, cur = [], s
        while cur not in seen and cur in nxt:
            seen.add(cur); loop.append(cur); cur = nxt[cur][0]
        if loop and cur == s:
            loops.append(loop)
    return loops


def close_holes(P, T, max_edges=24):
    ""
    P, T = [list(map(float, p)) for p in P], [[int(x) for x in t] for t in T]
    closed, left = 0, 0
    for loop in boundary_loops(T):
        if len(loop) > max_edges:
            left += 1; continue
        if len(loop) == 3:
            T.append([loop[0], loop[1], loop[2]])
        else:
            n = len(loop); P.append([sum(P[i][k] for i in loop) / n for k in range(3)]); ci = len(P) - 1
            for i in range(n):
                T.append([loop[i], loop[(i + 1) % n], ci])
        closed += 1
    return P, T, closed, left


def shells(T, n):
    par = list(range(n))

    def f(x):
        while par[x] != x:
            par[x] = par[par[x]]; x = par[x]
        return x
    for a, b, c in T:
        for u, v in ((a, b), (b, c)):
            ru, rv = f(int(u)), f(int(v))
            if ru != rv:
                par[ru] = rv
    return len({f(int(i)) for t in T for i in t})


def watertight(P, T):
    ""
    E = edges(T)
    open_ = sum(1 for v in E.values() if len(v) == 1)
    over = sum(1 for v in E.values() if len(v) > 2)
    flipped = sum(1 for v in E.values() if len(v) == 2 and v[0] == v[1])
    sh = shells(T, len(P))
    ok = open_ == 0 and over == 0 and flipped == 0
    words = ('watertight: ready for a slicer' if ok else
             'not watertight: ' + ', '.join(x for x in (f'{open_} open edges' if open_ else '', f'{over} edges shared by 3+ triangles' if over else '',
                                                         f'{flipped} edges where faces point opposite ways' if flipped else '') if x)
             + ' - most slicers repair this; a part may print hollow or be left out')
    return {'watertight': ok, 'open_edges': open_, 'overused_edges': over, 'flipped_edges': flipped, 'shells': sh,
            'triangles': int(len(T)), 'points': int(len(P)), 'words': words + (f'; {sh} separate pieces' if sh > 1 else '')}


def printable(m, hide=(), pose=None, mm=100.0, hole=24, flip=False):
    ""
    P, T = join(m, hide, pose, flip)
    n0 = len(T)
    P, T = weld(P, T)
    P, T, closed, left = close_holes(P, T, hole)
    P = [[x, -z, y] for x, y, z in P]

    size = float(max(_ptp(P))) or 1.0
    lo = [min(p[k] for p in P) for k in range(3)]
    P = [[(p[0] - lo[0]) * (mm / size), (p[1] - lo[1]) * (mm / size), (p[2] - lo[2]) * (mm / size)] for p in P]
    rep = watertight(P, T)
    rep.update(holes_closed=closed, holes_left=left, triangles_in=int(n0), size_mm=[round(float(x), 1) for x in _ptp(P)])
    return P, T, rep


def write_stl(P, T, out, name='Sentinel'):
    b = bytearray()
    for t in T:
        a, bb, c = P[t[0]], P[t[1]], P[t[2]]
        u = (bb[0] - a[0], bb[1] - a[1], bb[2] - a[2]); v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]); L = math.sqrt(sum(x * x for x in n)) or 1.0
        b += struct.pack('<12fH', n[0] / L, n[1] / L, n[2] / L, *a, *bb, *c, 0)
    with open(out, 'wb') as f:
        f.write(name.encode()[:80].ljust(80, b' ')); f.write(struct.pack('<I', len(T))); f.write(b)


def read_stl(path):
    b = open(path, 'rb').read(); n = struct.unpack('<I', b[80:84])[0]
    P, T, at = [], [], {}
    for i in range(n):
        f = struct.unpack_from('<12f', b, 84 + 50 * i)
        tri = []
        for k in range(3):
            v = f[3 + 3 * k:6 + 3 * k]; q = (round(v[0] * 1e4), round(v[1] * 1e4), round(v[2] * 1e4))
            j = at.get(q)
            if j is None:
                j = at[q] = len(P); P.append([float(x) for x in v])
            tri.append(j)
        T.append(tri)
    return P, T


def write_3mf(P, T, out, name='Sentinel'):
    vs = '\n'.join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in P)
    ts = '\n'.join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in T)
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
             f'<metadata name="Title">{_xml(name)}</metadata>\n<metadata name="Application">Sentinel</metadata>\n'
             f'<resources>\n<object id="1" type="model" name="{_xml(name)}">\n<mesh>\n<vertices>\n{vs}\n</vertices>\n'
             f'<triangles>\n{ts}\n</triangles>\n</mesh>\n</object>\n</resources>\n<build>\n<item objectid="1"/>\n</build>\n</model>\n')
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
                   'relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-'
                   '3dmodel+xml"/></Types>')
        z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.'
                   'microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr('3D/3dmodel.model', model)


def _xml(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def export(d, fmt, out, hide=(), pose=None, mm=100.0, hole=24, flip=False, paint=None):
    m = load(d)
    if fmt == 'glb':
        return glb(m, d, out, hide, pose, flip, paint)
    P, T, rep = printable(m, hide, pose, mm, hole, flip)
    (write_stl if fmt == 'stl' else write_3mf)(P, T, out, m.get('name') or 'Sentinel')
    rep.update(format=fmt, file=out, bytes=os.path.getsize(out))
    return rep


def main(a):
    def opt(n, dflt=None):
        return a[a.index(n) + 1] if n in a else dflt
    hide = [int(x) for x in (opt('--hide', '') or '').split(',') if x.strip()]
    pp = opt('--pose'); fl = array.array('f', open(pp, 'rb').read()) if pp else None
    pose = [[[fl[j * 12 + r * 4 + c] for c in range(4)] for r in range(3)] for j in range(len(fl) // 12)] if pp else None
    if a[:1] in (['glb'], ['stl'], ['3mf']) and len(a) >= 3:
        pt = [float(x) for x in opt('--paint').split(',')] if opt('--paint') else None
        print(json.dumps(export(a[1], a[0], a[2], hide, pose, float(opt('--mm', '100')), int(opt('--hole', '24')), '--flip' in a, pt), indent=1))
        return 0
    if a[:1] == ['check'] and len(a) >= 2:
        P, T = read_stl(a[1]); print(json.dumps(watertight(P, T), indent=1)); return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
