#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --env --fields --out --pad env: -"""





















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import collections, glob, json, math, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELDS_A_SECOND = 60


def _np():
    import numpy as np
    return np


def load(path):
    ""
    import capmodel
    np = _np()
    tex, tris = capmodel.read(path)
    P, U, D = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    for t, d, v in tris:
        k = tex[t]['tex'] if t >= 0 else 'none'
        P[k] += [v[0:3], v[5:8], v[10:13]]
        U[k] += [v[3:5], v[8:10], v[13:15]]
        D[k].append(d)
    dims = {t['tex']: (t['w'], t['h']) for t in tex}
    return {k: (np.array(P[k], float), np.array(U[k], float), D[k], dims.get(k)) for k in P}


def fit(Pa, Pb):
    ""
    np = _np()
    ca, cb = Pa.mean(0), Pb.mean(0)
    U, _S, Vt = np.linalg.svd((Pa - ca).T @ (Pb - cb))
    R = Vt.T @ np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))]) @ U.T
    t = cb - R @ ca
    return R, t, float(np.abs((R @ Pa.T).T + t - Pb).max()) if len(Pa) else 0.0


def camera(A, B):
    ""
    np = _np()
    same = [k for k in A if k in B and k != 'none' and A[k][0].shape == B[k][0].shape and len(A[k][0]) >= 9]
    best = None
    for ref in sorted(same, key=lambda k: -len(A[k][0]))[:25]:
        R, t, _e = fit(A[ref][0], B[ref][0])
        agree = [k for k in same if np.abs((R @ A[k][0].T).T + t - B[k][0]).max() <= 1e-3 * max(1.0, float(np.ptp(A[k][0])))]
        if best is None or len(agree) > len(best[3]):
            best = (R, t, ref, agree)
    return best


def moving(a, b, fields=None):
    ""
    np = _np()
    if fields is None:
        fa, fb = (re.search(r'(\d+)\D*$', os.path.basename(x)) for x in (a, b))
        fields = int(fb.group(1)) - int(fa.group(1)) if fa and fb else 0
    if fields <= 0:
        raise ValueError('say how many fields apart the snapshots are (--fields N)')
    sec = fields / FIELDS_A_SECOND
    A, B = load(a), load(b)
    cam = camera(A, B)
    if not cam:
        return []
    R, t, ref, agree = cam
    out = []
    for k in sorted(k for k in A if k in B and k != 'none'):
        Pa, Ua, Da, dim = A[k]
        Pb, Ub, _Db, _ = B[k]
        if Pa.shape != Pb.shape:
            continue
        size = max(1.0, float(np.ptp(Pa)))
        still = np.abs((R @ Pa.T).T + t - Pb).max() <= 1e-3 * size
        du = (Ub - Ua).mean(0) if Ua.shape == Ub.shape else np.zeros(2)
        spread = np.abs((Ub - Ua) - du).max() if Ua.shape == Ub.shape else 1.0
        row = {'key': k, 'tris': len(Pa) // 3, 'size': dim}
        if still and np.abs(du).max() > 1e-4 and spread < 1e-3:

            lo_a, lo_b = Ua.min(0), Ub.min(0)
            cell = next(((cu, cv) for cu in (0.125, 0.25, 0.5) for cv in (0.125, 0.25, 0.5)
                         if all(abs(x / c - round(x / c)) < 2e-3 for x, c in ((lo_a[0], cu), (lo_a[1], cv), (lo_b[0], cu), (lo_b[1], cv)))
                         and (np.ptp(Ua[:, 0]) <= cu + 1e-3 and np.ptp(Ua[:, 1]) <= cv + 1e-3)), None)
            if cell:
                cols = round(1 / cell[0])
                ca = round(lo_a[0] / cell[0]) % cols + cols * (round(lo_a[1] / cell[1]) % round(1 / cell[1]))
                cb = round(lo_b[0] / cell[0]) % cols + cols * (round(lo_b[1] / cell[1]) % round(1 / cell[1]))
                row.update(kind='sheet', cell=list(cell), cells=[ca, cb], note=f'cell {ca} -> {cb} in {fields} fields')
            else:
                row.update(kind='scroll', per_second=[round(float(du[0]) / sec, 4), round(float(du[1]) / sec, 4)])
            out.append(row)
            continue
        if still:
            continue
        Rk, _tk, e = fit((R @ Pa.T).T + t, Pb)
        ang = math.degrees(math.acos(max(-1.0, min(1.0, (float(np.trace(Rk)) - 1) / 2))))
        if e <= 2e-3 * size and ang > 0.05:
            w, v = np.linalg.eig(Rk)
            ax = np.real(v[:, int(np.argmin(np.abs(w - 1)))])
            X = Pb - Pb.mean(0)
            _u, _s, pcs = np.linalg.svd(X, full_matrices=False)
            row.update(kind='turn', degrees_a_second=round(ang / sec, 2), thin_axis=round(float(abs(pcs[2] @ ax)), 3),
                       note='axis along the part\'s thin direction' if abs(pcs[2] @ ax) > 0.9 else '')
        else:
            row.update(kind='move', moved=round(float(np.abs((R @ Pa.T).T + t - Pb).max()) / size, 4))
        out.append(row)
    return [{'camera_reference': ref, 'still_textures': len(agree), 'fields': fields}] + out


def match(snap, dirs):
    ""
    from PIL import Image
    np = _np()
    import capmodel
    tex, _t = capmodel.read(snap)
    W = [np.asarray(Image.frombytes('RGBA', (t['w'], t['h']), t['rgba']).convert('RGB').resize((16, 16)), float) for t in tex]
    out = []
    for d in dirs:
        Ps = [np.asarray(Image.open(p).convert('RGB').resize((16, 16)), float) for p in glob.glob(os.path.join(d, 'tex_*.png'))]
        out.append((d, sum(1 for w in W if any(np.abs(p - w).mean() < 6 for p in Ps)), len(W)))
    return sorted(out, key=lambda r: -r[1])


def capture(game, fields, pad=None, env=(), out=None):
    gd = os.path.join(ROOT, 'games', game)
    L = json.load(open(os.path.join(gd, 'launch.json')))
    out = out or os.path.join(ROOT, 'build', 'framemotion', game)
    os.makedirs(out, exist_ok=True)
    e = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', CAPTURE_FIELDS=','.join(map(str, fields)),
             CAPTURE_FILE=os.path.join(out, 'c'))
    if pad:
        e['PAD_SCRIPT'] = pad
    for kv in env:
        k, _, v = kv.partition('=')
        e[k] = v
    last = max(fields)
    p = subprocess.Popen([L['exe']] + L['args'], cwd=L.get('cwd', gd), env=e, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    want = [os.path.join(out, f'c_{f}.gxc') for f in fields]
    import time
    t0, limit = time.time(), 300 + last / 20
    while time.time() - t0 < limit and p.poll() is None and not all(os.path.isfile(w) for w in want):
        time.sleep(5)
    time.sleep(5)
    p.kill(); p.wait()
    made = []
    for f, w in zip(fields, want):
        if not os.path.isfile(w):
            print(f'framemotion: field {f}: no capture (the game did not reach it)'); continue
        s = os.path.join(out, f'f{f}.smdl')
        subprocess.run([os.path.join(ROOT, 'build', 'gxreplay'), w, os.path.join(out, f'f{f}.png')], env=dict(os.environ, MODELDUMP_FILE=s),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
        if os.path.isfile(s):
            made.append(s); os.remove(w)
    return made


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    def opt(name, default=None):
        return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default
    if a[0] == 'moving' and len(a) >= 3:
        for r in moving(a[1], a[2], int(opt('--fields')) if opt('--fields') else None):
            print(json.dumps(r))
        return 0
    if a[0] == 'match' and len(a) >= 3:
        for d, n, m in match(a[1], a[2:]):
            print(f'{n:4} of {m} textures  {d}')
        return 0
    if a[0] == 'capture' and len(a) >= 3:
        env = [a[i + 1] for i, x in enumerate(a) if x == '--env' and i + 1 < len(a)]
        for s in capture(a[1], [int(x) for x in a[2].split(',')], opt('--pad'), env, opt('--out')):
            print(s)
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
