#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""
















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))

def group(rel, name):
    ""

    r, n = rel.lower(), name.upper()
    if re.search(r'/st\d+/', '/' + r):
        return 'Stages'
    if '/bg/' in '/' + r:
        return 'Backgrounds'
    if re.search(r'/(boy|aiai|baby|gal|gon|mee|monkey)', '/' + r) or n.startswith(('BOY_', 'AIAI', 'MEEMEE', 'BABY', 'GONGON')):
        return 'Monkeys'
    if n.startswith('FONT') or 'roll' in r:
        return 'Small parts'
    return 'Items and effects'

if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import re, hashlib, json, math, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def gma_models(b):
    ""
    n, base = struct.unpack('>II', b[:8])
    if n > 10000 or 8 + 8 * n > len(b):
        return []
    out = []
    for i in range(n):
        mo, no = struct.unpack('>II', b[8 + 8 * i:16 + 8 * i])
        if mo == 0xFFFFFFFF:
            continue
        s = 8 + 8 * n + no
        e = b.find(b'\0', s)
        name = b[s:e].decode('latin-1') if 0 <= s < e else f'model{i}'
        if b[base + mo:base + mo + 4] == b'GCMF':
            out.append((name, base + mo))
    return out


def drawable(b, m):
    ""


    attrs, = struct.unpack('>I', b[m + 4:m + 8])
    nop, ntr = struct.unpack('>HH', b[m + 0x1A:m + 0x1E])
    return not attrs & 0x1C and nop + ntr > 0


def models(folder, readable=True):
    ""



    out = []
    for dp, _dn, fn in os.walk(folder):
        for f in sorted(fn):
            if f.lower().endswith('.gma'):
                p = os.path.join(dp, f); rel = os.path.relpath(p, folder).replace(os.sep, '/')
                try:
                    gb = open(p, 'rb').read()
                    for name, _o in gma_models(gb):
                        if readable and not drawable(gb, _o):
                            continue
                        out.append(('gma_' + hashlib.sha1(f'{rel}|{name}'.encode()).hexdigest()[:12], rel, name))
                except (OSError, struct.error):
                    continue
    return out


def tpl(path):
    try:
        b = open(path, 'rb').read()
    except OSError:
        return []
    n = struct.unpack('>I', b[:4])[0]
    out = []
    for i in range(min(n, 4096)):
        fmt, off, w, h, _lv = struct.unpack('>IIHHH', b[4 + 16 * i:18 + 16 * i])
        out.append({'fmt': fmt, 'w': w, 'h': h, 'data': b[off:] if 0 < off < len(b) and w and h else b''})
    return out


ATTR_SIZE = {9: 12, 10: 12, 11: 4, 12: 4}


def mesh_tris(b, o, end, bits):
    ""
    tris = []
    order = [a for a in range(0, 21) if bits & (1 << a)]
    while o < end:
        op = b[o]
        if op == 0:
            o += 1; continue
        if op & 0xF8 not in (0x80, 0x90, 0x98, 0xA0) or op & 7 > 1:
            break
        cnt = struct.unpack('>H', b[o + 1:o + 3])[0]; o += 3
        short = (op & 7) == 1
        op &= 0xF8
        verts = []
        for _ in range(cnt):
            pos, uv = (0.0, 0.0, 0.0), (0.0, 0.0)
            for a in order:
                if a == 0:
                    o += 1
                elif a == 9:
                    if short:
                        pos = tuple(v / 8192 for v in struct.unpack('>3h', b[o:o + 6])); o += 6
                    else:
                        pos = struct.unpack('>3f', b[o:o + 12]); o += 12
                elif a == 10:
                    o += 6 if short else 12
                elif a == 13:
                    if short:
                        uv = tuple(v / 8192 for v in struct.unpack('>2h', b[o:o + 4])); o += 4
                    else:
                        uv = struct.unpack('>2f', b[o:o + 8]); o += 8
                elif a in (14, 15, 16, 17, 18, 19, 20):
                    o += 4 if short else 8
                else:
                    o += ATTR_SIZE.get(a, 0)
            verts.append((pos, uv))
        if op == 0x90:
            idx = [(j, j + 1, j + 2) for j in range(0, cnt - 2, 3)]
        elif op == 0x98:
            idx = [(j, j + 1, j + 2) if j % 2 == 0 else (j + 1, j, j + 2) for j in range(cnt - 2)]
        elif op == 0xA0:
            idx = [(0, j, j + 1) for j in range(1, cnt - 1)]
        else:
            idx = [t for j in range(0, cnt - 3, 4) for t in ((j, j + 1, j + 2), (j, j + 2, j + 3))]
        tris += [[verts[j] for j in t] for t in idx]
    return tris






LEVELS_WHOLE = True
RV = 1


def tex_wrap(f):
    ""
    return [0 if f & 0x08 else 2 if f & 0x04 else 1, 0 if f & 0x20 else 2 if f & 0x10 else 1]


def extract(folder, ident, out, log=print):
    import capmodel, discmodel, gxtex
    hit = next(((rel, n) for i, rel, n in models(folder, readable=False) if i == ident), None)
    if not hit:
        raise ValueError(f'no GMA model {ident}')
    rel, name = hit
    b = open(os.path.join(folder, rel), 'rb').read()
    m = dict(gma_models(b))[name]
    attrs, = struct.unpack('>I', b[m + 4:m + 8])
    if attrs & 0x0C:
        raise ValueError(f'{name}: a skinned GCMF (attributes {attrs:x}: its parts hang on bones) - not read yet')
    if attrs & 0x10:
        raise ValueError(f'{name}: a GCMF of the 0x10 kind (attributes {attrs:x}: another mesh header) - not read yet')
    ntex, nop, ntr, nmat = struct.unpack('>HHHB', b[m + 0x18:m + 0x1F])
    hsize = struct.unpack('>I', b[m + 0x20:m + 0x24])[0]
    slots = [struct.unpack('>H', b[m + 0x40 + 0x20 * k + 4:m + 0x40 + 0x20 * k + 6])[0] for k in range(ntex)]
    wraps = [tex_wrap(b[m + 0x40 + 0x20 * k + 3]) for k in range(ntex)]
    pics = tpl(os.path.join(folder, rel[:-4] + '.tpl'))
    os.makedirs(out, exist_ok=True)
    o = m + hsize
    surfaces, keys, done = [], {}, set()
    for _mesh in range(nop + ntr):
        bits = struct.unpack('>I', b[o + 0x1C:o + 0x20])[0]
        t0 = struct.unpack('>h', b[o + 0x16:o + 0x18])[0]
        s0, s1 = struct.unpack('>II', b[o + 0x28:o + 0x30])
        tris = mesh_tris(b, o + 0x60, o + 0x60 + s0, bits) + mesh_tris(b, o + 0x60 + s0, o + 0x60 + s0 + s1, bits)
        o += 0x60 + s0 + s1
        tid = None
        if 0 <= t0 < len(slots) and slots[t0] < len(pics) and pics[slots[t0]]['data']:
            tid = f'{slots[t0]:08x}'
            if tid not in done:
                done.add(tid)
                x = pics[slots[t0]]
                try:
                    px = gxtex.decode_rgba(x['data'], x['w'], x['h'], x['fmt'])
                    discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), x['w'], x['h'], px)
                    raw = x['data'][:gxtex.tex_bytes(x['w'], x['h'], x['fmt'])]
                    keys[tid] = {'w': x['w'], 'h': x['h'], 'fmt': x['fmt'], 'tex': f'{gxtex.xxh64(raw):016x}', 'tlut': '0' * 16}
                except (ValueError, KeyError, IndexError):
                    tid = None
        sf = None
        for corner in tris:
            if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                sf = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}; surfaces.append(sf)
                if tid and wraps[t0] != [1, 1]:
                    sf['wrap'] = wraps[t0]
            p = [c[0] for c in corner]
            u = [p[1][i] - p[0][i] for i in range(3)]; w = [p[2][i] - p[0][i] for i in range(3)]
            nv = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
            ln = math.sqrt(sum(a * a for a in nv)) or 1
            for pos, uv in corner:
                sf['indices'].append(len(sf['positions']) // 3)
                sf['positions'] += [float(v) for v in pos]; sf['uvs'] += [float(uv[0]), float(uv[1])]; sf['normals'] += [round(a / ln, 4) for a in nv]
    surfaces = [s for s in surfaces if s['indices']]
    if not surfaces:
        raise ValueError(f'{rel} {name}: no triangles read')
    allp = [v for s in surfaces for v in s['positions']]
    if not all(math.isfinite(v) and abs(v) < 1e7 for v in allp):
        raise ValueError(f'{rel} {name}: the vertices did not read as numbers (another vertex layout)')
    lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        s['positions'] = [round((v - c[i % 3]) / sc, 5) for i, v in enumerate(s['positions'])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
    res = {'name': name, 'id': ident, 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV,
           'from': "the player's own disc (tools/gmamodel.py, Amusement Vision GMA)"}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'gmamodel: {name}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, rel, n in models(a[1]):
            if g in (rel + n).lower():
                print(f'  {i}  {rel:28} {n}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
