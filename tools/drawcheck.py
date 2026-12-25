#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json --save env: -"""




















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, gzip, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q = 512


def _key(m, tid):
    k = (m.get('tex_keys') or {}).get(tid)
    return (k['tex'], k.get('tlut', '0' * 16)) if k else None


def signatures(m):
    ""
    out = {}
    for s in m.get('surfaces', []):
        k = _key(m, s.get('texture'))
        if not k or s.get('uvgen'):
            continue
        uv, idx, P = s.get('uvs', []), s.get('indices', []), s.get('positions') or []
        S = out.setdefault(k, set())
        for i in range(0, len(idx) - 2, 3):
            if P and len(P) >= 3 * (max(idx[i:i + 3]) + 1) and len({tuple(P[3 * idx[i + j]:3 * idx[i + j] + 3]) for j in range(3)}) < 3:
                continue

            S.add(norm((round(uv[2 * idx[i + j]] * Q), round(uv[2 * idx[i + j] + 1] * Q)) for j in range(3)))
    return out


def norm(c):
    ""
    c = sorted(c)
    fu, fv = (c[0][0] // Q) * Q, (min(x[1] for x in c) // Q) * Q
    return tuple((x - fu, y - fv) for x, y in c)


def _shift_match(drawn, disc):
    ""
    if not drawn or not disc:
        return 0
    from collections import Counter
    dc = Counter()
    disc_l = list(disc)[:400]
    for t in list(drawn)[:400]:
        for u in disc_l:
            dc[(t[0][0] - u[0][0], t[0][1] - u[0][1])] += 1
    (dx, dy), _n = dc.most_common(1)[0]
    if (dx, dy) == (0, 0):
        return 0
    return sum(1 for t in drawn if norm((a - dx, b - dy) for a, b in t) in disc)


def _affine_match(drawn, disc):
    ""


    if not drawn or not disc:
        return 0, None
    from collections import Counter
    votes = Counter()
    disc_l = list(disc)[:300]
    for t in list(drawn)[:120]:
        for u in disc_l:
            du0, du1 = u[1][0] - u[0][0], u[2][0] - u[0][0]; dv0, dv1 = u[1][1] - u[0][1], u[2][1] - u[0][1]
            if not du0 and not du1 or not dv0 and not dv1:
                continue
            a = (t[1][0] - t[0][0]) / du0 if du0 else (t[2][0] - t[0][0]) / du1
            c = (t[1][1] - t[0][1]) / dv0 if dv0 else (t[2][1] - t[0][1]) / dv1
            if a <= 0 or c <= 0 or any(abs((t[i][0] - t[0][0]) - a * (u[i][0] - u[0][0])) > 2 or
                                       abs((t[i][1] - t[0][1]) - c * (u[i][1] - u[0][1])) > 2 for i in (1, 2)):
                continue
            key = (round(a * 64) / 64, round(t[0][0] - a * u[0][0]), round(c * 64) / 64, round(t[0][1] - c * u[0][1]))
            if not key[0] or not key[2] or (key[0] == 1 and key[2] == 1 and key[1] == 0 and key[3] == 0):
                continue
            votes[key] += 1
    if not votes:
        return 0, None
    (a, b, c, d), _n = votes.most_common(1)[0]
    back = {norm((round((x - b) / a), round((y - d) / c)) for x, y in t) for t in drawn}
    return len(back & set(disc)), (a, b / Q, c, d / Q)


def compare(drawn_m, disc_models):
    ""
    D = signatures(drawn_m)
    index = {}
    for name, m in disc_models:
        for k, S in signatures(m).items():
            index.setdefault(k, []).append((name, S))
    rows, seen_keys = [], set(D)
    for name, m in disc_models:
        sg = signatures(m)
        keys = set(sg)
        hit = keys & seen_keys
        if not keys or len(hit) < max(1, len(keys) // 2):
            continue
        tot = sum(len(sg[k]) for k in keys)
        found = sum(len(sg[k] & D[k]) for k in hit)
        allk = {k: set().union(*[S for _n, S in index[k]]) for k in hit}
        hit = {k for k in hit if sg[k] & D[k] or len(D[k]) <= 5 * len(sg[k])}

        if not hit:
            continue
        foreign = {k: D[k] - allk[k] for k in hit}
        nf = sum(len(v) for v in foreign.values())
        shifted = sum(_shift_match(foreign[k], allk[k]) for k in hit)
        aff = {k: _affine_match(foreign[k], allk[k]) for k in hit if foreign[k]}
        stretched = sum(n for n, _t in aff.values())
        ndrawn = sum(len(D[k]) for k in hit)
        if not found and not nf:
            continue
        rows.append({'_same_as': hash(frozenset((k, frozenset(v)) for k, v in sg.items())), '_keys': set(hit), 'model': name, 'textures': f'{len(hit)}/{len(keys)}', 'found': round(found / max(1, tot), 3),
                     'foreign': round(nf / max(1, ndrawn), 3), 'shifted': shifted, 'stretched': stretched, 'triangles': tot,
                     'matrix': next((list(t) for n, t in sorted(aff.values(), key=lambda x: -x[0]) if n), None),
                     'verdict': verdict(found / max(1, tot), nf / max(1, ndrawn), max(shifted, stretched), nf, m.get('tex_anim'))})
    best = {}
    for r in rows:
        f = r.pop('_same_as')
        if f not in best or RANK.index(_rank(r['verdict'])) < RANK.index(_rank(best[f]['verdict'])):
            best[f] = dict(r, copies=best.get(f, {}).get('copies', 0))
        best[f]['copies'] = best[f].get('copies', 0) + 1
    rows = list(best.values())
    good = [r for r in rows if _rank(r['verdict']) in ('same', 'animated', 'moved')]
    rows = [r for r in rows if not (_rank(r['verdict']) in ('coordinates', 'drawn') and not r['found']
            and all(any(k in g['_keys'] for g in good) for k in r['_keys']))]
    for r in rows:
        r.pop('_keys', None)
    rows.sort(key=lambda r: (r['verdict'] == 'same', -r['foreign'], r['found']))
    tex = {}
    for k, S in D.items():
        if k in index:
            nf = len(S - set().union(*[x for _n, x in index[k]]))
            tex['-'.join(k)] = {'drawn': len(S), 'foreign': nf}
    same = sum(1 for t in tex.values() if t['foreign'] <= max(2, 0.05 * t['drawn']))
    differ = sorted((k for k, t in tex.items() if t['foreign'] > max(20, 0.2 * t['drawn'])), key=lambda k: -tex[k]['foreign'])
    return {'drawn_keys': len(D), 'matched': len(rows), 'rows': rows, 'textures': tex, 'tex_same': same,
            'tex_differ': differ, 'tex_on_disc': len(tex)}


def save(game, frame_name, r, root=None):
    ""


    import time
    p = os.path.join(root or os.path.join(ROOT, 'config', 'drawcheck'), game + '.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    try:
        d = json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    verdicts = {}
    for x in r['rows']:
        verdicts[_rank(x['verdict'])] = verdicts.get(_rank(x['verdict']), 0) + 1
    d.setdefault('frames', {})[frame_name] = {
        'at': time.strftime('%Y-%m-%d %H:%M'), 'models': r['matched'], 'verdicts': verdicts,
        'tex_on_disc': r.get('tex_on_disc', 0), 'tex_same': r.get('tex_same', 0), 'tex_differ': r.get('tex_differ', [])[:10],
        'not_same': [{k: x[k] for k in ('model', 'verdict', 'found', 'foreign')} for x in r['rows'] if x['verdict'] != 'same'][:20]}
    json.dump(d, open(p, 'w', encoding='utf-8'), indent=1)
    return p


RANK = ['same', 'animated', 'moved', 'partly', 'drawn', 'coordinates']


def _rank(v):
    return next((r for r in RANK if v.startswith(r)), 'coordinates')


def verdict(found, foreign, shifted, nf, anim=None):
    if found >= 0.9 and foreign <= 0.05:
        return 'same'
    if anim and foreign > 0.05:
        return f'animated by the game ({anim})'
    if nf and shifted >= 0.8 * nf:
        return 'moved by a texture matrix'
    if found < 0.05 and foreign > 0.5:
        return 'coordinates disagree'
    if foreign > 0.2:
        return 'drawn differently'
    return 'partly drawn'


def load(path):
    if path.endswith('.smdl'):
        import capmodel
        d = tempfile.mkdtemp(prefix='drawcheck_')
        try:
            capmodel.convert(path, d, log=lambda *a: None)
            return json.load(open(os.path.join(d, 'model.json')))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    if os.path.isdir(path):
        path = os.path.join(path, 'model.json')
    return unpacked(path)


def unpacked(path):
    ""


    m = json.load(open(path, encoding='utf-8'))
    if m.get('bin'):
        import modelpack
        m = modelpack.unpack(os.path.dirname(path))
    return m


def disc_dir(d, keys=None):
    ""

    out = []
    for p in sorted(glob.glob(os.path.join(d, '*', 'model.json'))):
        if os.path.basename(os.path.dirname(p)).startswith('frame_'):
            continue
        try:
            m = json.load(open(p, encoding='utf-8'))
            if keys is not None and not any(_key(m, t) in keys for t in (m.get('tex_keys') or {})):
                continue
            if m.get('bin'):
                import modelpack
                m = modelpack.unpack(os.path.dirname(p))
        except (OSError, ValueError):
            continue
        out.append((m.get('name') or os.path.basename(os.path.dirname(p)), m))
    return out


def frame(gxc, out):
    exe = os.path.join(ROOT, 'build', 'gxreplay')
    if not os.path.exists(exe):
        raise SystemExit('drawcheck: build/gxreplay missing (make gxreplay)')
    d = tempfile.mkdtemp(prefix='drawcheck_')
    try:
        src = gxc
        if gxc.endswith('.gz'):
            src = os.path.join(d, 'f.gxc'); open(src, 'wb').write(gzip.open(gxc).read())
        smdl = os.path.join(d, 'f.smdl')
        subprocess.run([exe, src, os.path.join(d, 'f.png')], env=dict(os.environ, MODELDUMP_FILE=smdl),
                       capture_output=True, timeout=600)
        if not os.path.exists(smdl):
            raise SystemExit('drawcheck: the replay wrote no model (MODELDUMP)')
        import capmodel
        capmodel.convert(smdl, out, log=lambda *a: None)
        return out
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main(a):
    if len(a) >= 3 and a[0] == 'compare':
        dm = load(a[1])
        r = compare(dm, disc_dir(a[2], set(signatures(dm))))
        if '--json' in a:
            json.dump(r, open(a[a.index('--json') + 1], 'w'), indent=1)
        if '--save' in a:
            print('drawcheck: kept ->', save(a[a.index('--save') + 1], os.path.basename(a[1].rstrip('/')), r))
        print(f'drawcheck: {r["drawn_keys"]} drawn textures, {r["matched"]} disc model(s) in the frame; of the '
              f'{r["tex_on_disc"]} pictures a disc model has, {r["tex_same"]} drawn the same'
              + (f', {len(r["tex_differ"])} differ: {", ".join(r["tex_differ"][:4])}' if r['tex_differ'] else ''))
        for x in r['rows']:
            print(f'  {x["verdict"]:26s} {x["model"][:40]:40s} textures {x["textures"]:>6s} found {x["found"]:.0%} '
                  f'foreign {x["foreign"]:.0%} (moved {x["shifted"]}, stretched {x["stretched"]}{" " + str([round(v, 3) for v in x["matrix"]]) if x["matrix"] else ""})')
        return 0
    if len(a) == 3 and a[0] == 'frame':
        print('drawcheck: ->', frame(a[1], a[2])); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
