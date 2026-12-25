#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --no-learn --out env: -"""
























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, re, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.environ.get('SENTINEL_GAMES') or os.path.join(ROOT, 'games')
TRI_OFF = 0.10
SHAPE_OFF = 0.10
COMP = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def png_size(b):
    return struct.unpack('>II', b[16:24]) if b[:8] == b'\x89PNG\r\n\x1a\n' and len(b) >= 24 else None


EXPORTS = ('.glb', '.dae')


def read_dae(path, data=None):
    ""


    import xml.etree.ElementTree as ET
    root = ET.fromstring(data if data is not None else open(path, 'rb').read())
    q = lambda e: e.tag.rsplit('}', 1)[-1]
    tris = prims = meshes = 0
    lo, hi = [1e30] * 3, [-1e30] * 3
    for geo in root.iter():
        if q(geo) != 'mesh':
            continue
        meshes += 1
        src = {s.get('id'): s for s in geo if q(s) == 'source'}
        verts = {v.get('id'): v for v in geo if q(v) == 'vertices'}
        pos = set()
        for v in verts.values():
            for i in v:
                if q(i) == 'input' and i.get('semantic') == 'POSITION':
                    pos.add(i.get('source', '').lstrip('#'))
        for sid in pos:
            fa = next((e for e in src.get(sid, []) if q(e) == 'float_array'), None)
            if fa is not None and fa.text:
                f = [float(x) for x in fa.text.split()]
                for k in range(0, len(f) - 2, 3):
                    for a in range(3):
                        lo[a] = min(lo[a], f[k + a]); hi[a] = max(hi[a], f[k + a])
        for pr in geo:
            kind = q(pr)
            if kind not in ('triangles', 'polylist', 'polygons', 'tristrips', 'trifans'):
                continue
            prims += 1
            if kind == 'triangles':
                tris += int(pr.get('count', 0))
            elif kind == 'polylist':
                vc = next((e for e in pr if q(e) == 'vcount'), None)
                tris += sum(max(0, int(x) - 2) for x in (vc.text or '').split()) if vc is not None else 0
            else:
                ni = len({i.get('offset') for i in pr if q(i) == 'input'}) or 1
                tris += sum(max(0, len((p.text or '').split()) // ni - 2) for p in pr if q(p) == 'p')
    return {'triangles': tris, 'meshes': meshes, 'primitives': prims, 'textures': [], 'box': [lo, hi] if lo[0] < 1e29 else None}


def read_export(path, data=None):
    return read_dae(path, data) if str(path).lower().endswith('.dae') else read_glb(path, data)


def read_glb(path, data=None):
    ""

    b = data if data is not None else open(path, 'rb').read()
    if b[:4] != b'glTF':
        raise ValueError(f'{path}: not a binary glTF')
    o, J, B = 12, None, b''
    while o + 8 <= len(b):
        n, kind = struct.unpack('<I4s', b[o:o + 8]); o += 8
        if kind == b'JSON':
            J = json.loads(b[o:o + n].decode('utf-8'))
        elif kind == b'BIN\x00':
            B = b[o:o + n]
        o += n
    if J is None:
        raise ValueError(f'{path}: no JSON chunk')
    acc, views = J.get('accessors', []), J.get('bufferViews', [])
    tris, prims, lo, hi = 0, 0, [1e30] * 3, [-1e30] * 3

    world = {}

    def node_m(i, parent):
        nd = J['nodes'][i]
        if 'matrix' in nd:
            M = nd['matrix']
        else:
            t, r, s = nd.get('translation', [0, 0, 0]), nd.get('rotation', [0, 0, 0, 1]), nd.get('scale', [1, 1, 1])
            x, y, z, w = r
            R = [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0, 2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0,
                 2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0]
            M = [R[0] * s[0], R[1] * s[0], R[2] * s[0], 0, R[4] * s[1], R[5] * s[1], R[6] * s[1], 0, R[8] * s[2], R[9] * s[2], R[10] * s[2], 0, t[0], t[1], t[2], 1]
        if parent is not None:
            P = parent
            M = [sum(P[k * 4 + r] * M[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]
        world[i] = M
        for ch in nd.get('children', []):
            node_m(ch, M)
    roots = set(range(len(J.get('nodes', [])))) - {c for nd in J.get('nodes', []) for c in nd.get('children', [])}
    for r in sorted(roots):
        node_m(r, None)
    uses = []
    for i, nd in enumerate(J.get('nodes', [])):
        if 'mesh' in nd:
            uses.append((nd['mesh'], world.get(i), 'skin' in nd))
    if not uses:
        uses = [(k, None, False) for k in range(len(J.get('meshes', [])))]
    for mi, M, skinned in uses:
        for p in J['meshes'][mi].get('primitives', []):
            if p.get('mode', 4) != 4:
                continue
            prims += 1
            pa = acc[p['attributes']['POSITION']]
            tris += (acc[p['indices']]['count'] if 'indices' in p else pa['count']) // 3
            if 'min' in pa and 'max' in pa:
                for cx in (pa['min'][0], pa['max'][0]):
                    for cy in (pa['min'][1], pa['max'][1]):
                        for cz in (pa['min'][2], pa['max'][2]):
                            v = (cx, cy, cz)
                            if M and not skinned:
                                v = tuple(M[0 + k] * cx + M[4 + k] * cy + M[8 + k] * cz + M[12 + k] for k in range(3))
                            for k in range(3):
                                lo[k] = min(lo[k], v[k]); hi[k] = max(hi[k], v[k])
    texs = []
    for im in J.get('images', []):
        data = None
        if 'bufferView' in im:
            bv = views[im['bufferView']]; s0 = bv.get('byteOffset', 0); data = B[s0:s0 + bv['byteLength']]
        elif im.get('uri') and not im['uri'].startswith('data:'):
            f = os.path.join(os.path.dirname(path), im['uri'])
            data = open(f, 'rb').read(64) if os.path.exists(f) else None
        sz = png_size(data) if data else None
        if sz:
            texs.append(tuple(sz))
    return {'triangles': tris, 'meshes': len(J.get('meshes', [])), 'primitives': prims, 'textures': sorted(texs),
            'box': [lo, hi] if lo[0] < 1e29 else None}


def ours(game):
    ""
    import libpaths
    d = os.path.join(libpaths.game_dir(game, GAMES), 'models')
    out, files = [], disc_names(game)
    for i in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        mj = os.path.join(d, i, 'model.json')
        if not os.path.exists(mj):
            continue
        try:
            m = json.load(open(mj, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        tris, lo, hi = 0, [1e30] * 3, [-1e30] * 3
        binp = os.path.join(d, i, 'model.bin')
        bb = open(binp, 'rb').read() if m.get('bin') and os.path.exists(binp) else None
        for s in m.get('surfaces', []):
            if 'indices' in s:
                tris += len(s['indices']) // 3 * max(1, len(s.get('inst') or [1]))
            elif s.get('bin', {}).get('indices'):
                tris += s['bin']['indices'][2] // 3 * max(1, len(s.get('inst') or [1]))
            P = s.get('positions')
            if P is None and bb and s.get('bin', {}).get('positions'):
                _t, o, n = s['bin']['positions']; P = struct.unpack(f'<{n}f', bb[o:o + 4 * n])
            for k in range(0, len(P or []) - 2, 3):
                for a in range(3):
                    lo[a] = min(lo[a], P[k + a]); hi[a] = max(hi[a], P[k + a])
            tris -= flat_triangles(s, P, bb) * max(1, len(s.get('inst') or [1]))
        name = m.get('name') or i
        out.append({'id': i, 'name': name, 'stem': stem(name), 'file': files.get(i), 'triangles': tris,
                    'textures': sorted((v.get('w'), v.get('h')) for v in (m.get('tex_keys') or {}).values()), 'box': [lo, hi] if lo[0] < 1e29 else None})
    return out


def flat_triangles(s, P, bb):
    ""


    I = s.get('indices')
    if I is None and bb and s.get('bin', {}).get('indices'):
        t, o, n = s['bin']['indices']; c = {'u': 'H', 'i': 'I'}.get(t, 'I'); I = struct.unpack(f'<{n}{c}', bb[o:o + n * struct.calcsize(c)])
    if not I or not P:
        return 0
    n = 0
    for k in range(0, len(I) - 2, 3):
        a, b, c = (tuple(P[3 * I[k + j]:3 * I[k + j] + 3]) for j in range(3))
        n += a == b or b == c or a == c
    return n


def disc_names(game):
    ""

    out = {}
    try:
        import haldat
        import opprove
        root = opprove.disc_files_dir(game)
        for i, rel, _n in haldat.models(root) if root else []:
            out.setdefault(i, stem(rel))
    except Exception:
        pass
    return out


def disc_paths(game):
    ""

    out = {}
    try:
        import j3dmodel
        import opprove
        try:
            root = opprove.disc_files_dir(game)
        except OSError:
            root = None
        if not root:
            gj = json.load(open(os.path.join(GAMES, game, 'game.json'), encoding='utf-8'))
            root = os.path.join(gj['import_dir'], 'files') if gj.get('import_dir') else None
        for i, arc, nm in j3dmodel.models(root) if root and os.path.isdir(root) else []:
            out[i] = {w for w in re.split(r'[^a-z0-9]+', (os.path.splitext(arc)[0] + '/' + os.path.splitext(nm)[0]).lower()) if w}
    except Exception:
        pass
    return out


def stem(name):
    return re.sub(r'[^a-z0-9]+', '_', re.sub(r'\s*\(.*\)$', '', os.path.splitext(os.path.basename(str(name)))[0]).lower()).strip('_')


def shape(box):
    ""
    if not box:
        return None
    s = sorted((box[1][k] - box[0][k] for k in range(3)), reverse=True)
    return [round(x / s[0], 3) for x in s] if s[0] > 0 else None


def judge(a, t):
    why = []
    if t['triangles'] and abs(a['triangles'] - t['triangles']) > TRI_OFF * max(a['triangles'], t['triangles']):
        why.append(f'triangles {a["triangles"]} here, {t["triangles"]} in MeltyTool')
    if t['textures'] and a['textures'] and set(map(tuple, a['textures'])) != set(map(tuple, t['textures'])):
        why.append(f'texture sizes {sorted(set(map(tuple, a["textures"])))[:4]} here, {sorted(set(map(tuple, t["textures"])))[:4]} in MeltyTool')
    sa, st = shape(a['box']), shape(t['box'])
    if sa and st and max(abs(x - y) for x, y in zip(sa, st)) > SHAPE_OFF:
        why.append(f'shape {sa} here, {st} in MeltyTool')
    return why


def _glbs(folder):
    ""

    if '.zip' in folder.lower():
        import zipfile
        zp, _, inner = folder.partition('.zip')
        zp += '.zip'; inner = inner.lstrip(':')
        with zipfile.ZipFile(zp) as z:
            for n in sorted(z.namelist()):
                if n.lower().endswith(EXPORTS) and n.startswith(inner):
                    yield n[len(inner):], os.path.basename(n), z.read(n)
        return
    for dp, _dn, fn in os.walk(folder):
        for f in sorted(fn):
            if f.lower().endswith(EXPORTS):
                yield os.path.join(dp, f), f, None


def compare(game, folder, log=print):
    mine = ours(game)
    paths = disc_paths(game)
    by = {}
    for m in mine:
        by.setdefault(m['stem'], []).append(m)
        by.setdefault(m['stem'].replace('_', ''), []).append(m)
        if m.get('file') and m['file'] != m['stem']:
            by.setdefault(m['file'], []).append(m)
    rows, seen = [], 0
    for p, f, data in _glbs(folder):
            seen += 1
            rel = p if data is not None else os.path.relpath(p, folder)
            try:
                t = read_export(p, data)
            except (OSError, ValueError, KeyError, IndexError, struct.error) as ex:
                rows.append({'glb': rel, 'verdict': 'unreadable', 'why': [str(ex)]}); continue
            cand = by.get(stem(f), [])
            if not cand:
                parts = [stem(x) for x in rel.replace('\\', '/').split('/')[:-1]]
                for q in reversed(parts):
                    cand = (by.get(q + '_' + stem(f), []) or by.get(q, [])
                            or by.get(q.replace('_', ''), []))
                    if cand:
                        break
            if not cand:
                rows.append({'glb': rel, 'verdict': 'only MeltyTool', 'theirs': t}); continue
            words = {w for w in re.split(r'[^a-z0-9]+', os.path.dirname(rel).lower()) if w}
            a = min(cand, key=lambda m: (-len(words & paths.get(m['id'], set())), abs(m['triangles'] - t['triangles'])))
            why = judge(a, t)
            rows.append({'glb': rel, 'model': a['id'], 'name': a['name'], 'verdict': 'look at' if why else 'agree',
                         'why': why, 'ours': {k: a[k] for k in ('triangles', 'textures')}, 'theirs': {k: t[k] for k in ('triangles', 'textures', 'primitives')}})
    matched = {r.get('model') for r in rows if r.get('model')}
    rep = {'game': game, 'glb_files': seen, 'our_models': len(mine), 'matched': len(matched),
           'agree': sum(r['verdict'] == 'agree' for r in rows), 'look_at': [r for r in rows if r['verdict'] == 'look at'],
           'only_meltytool': [r['glb'] for r in rows if r['verdict'] == 'only MeltyTool'],
           'only_ours': sorted(m['name'] for m in mine if m['id'] not in matched)[:200], 'rows': rows}
    log(f'meltycheck {game}: {seen} MeltyTool model(s), {len(mine)} of ours, {len(matched)} matched by name: {rep["agree"]} agree, '
        f'{len(rep["look_at"])} to look at, {len(rep["only_meltytool"])} only MeltyTool read')
    for r in rep['look_at'][:30]:
        log(f'  look at {r["name"]} ({r["model"]}): ' + '; '.join(r['why']))
    return rep


MELTY = os.path.join(ROOT, 'build', 'melty')


def release_step(root=None, log=lambda *_: None, learn=False):
    ""

    root = root or MELTY
    if not os.path.isdir(root):
        return 'meltycheck: no MeltyTool files here (build/melty/<game>/ - its second opinion skipped)'
    out = []
    for g in sorted(x for x in os.listdir(root) if os.path.isdir(os.path.join(root, x))):
        try:
            rep = compare(g, os.path.join(root, g), log=log)
            json.dump(rep, open(os.path.join(root, g + '.json'), 'w'), indent=1)
            if learn:
                import readerkit
                readerkit.record_comparison(g, 'MeltyTool', rep, reader=_reader_of(g))
            out.append(f'{g}: {rep["agree"]} agree, {len(rep["look_at"])} to look at')
        except Exception as ex:
            out.append(f'{g}: not compared ({ex})')
    return 'meltycheck (MeltyTool\'s second opinion): ' + ('; '.join(out) if out else 'no game folders in build/melty')


def _reader_of(game):
    ""
    try:
        return (json.load(open(os.path.join(GAMES, game, 'discovery.json'))).get('models') or {}).get('reader', '')
    except (OSError, ValueError):
        return ''


def main(a):
    if len(a) >= 3 and a[0] == 'compare':
        rep = compare(a[1], a[2])
        if '--no-learn' not in a:
            import readerkit
            readerkit.record_comparison(a[1], 'MeltyTool', rep, reader=_reader_of(a[1]))
            print(f'meltycheck: -> config/reader_ledger.json comparisons ({a[1]} vs MeltyTool)')
        if '--out' in a:
            json.dump(rep, open(a[a.index('--out') + 1], 'w'), indent=1)
        return 0
    if a == ['release']:
        print(release_step(log=print)); return 0
    if len(a) == 2 and a[0] == 'glb':
        print(json.dumps(read_glb(a[1]))); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
