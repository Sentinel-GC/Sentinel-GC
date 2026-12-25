#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""
















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import math

HANG = math.radians(72)


def _mv(R, v):
    return [R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2],
            R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2],
            R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2]]


def hang(P, groups, body, height, solid=None):
    ""

    groups = {g: [i for i in vs if i < len(P)] for g, vs in groups.items()}
    groups = {g: vs for g, vs in groups.items() if vs}
    body = [i for i in body if i < len(P)]
    if not groups or len(body) < 8 or not height > 0:
        return {}
    ax = sum(P[i][0] for i in body) / len(body), sum(P[i][2] for i in body) / len(body)
    flat, margin = height * 0.035, height * 0.018
    rel = lambda p: (p[0] - ax[0], p[2] - ax[1])
    rad = lambda p: math.hypot(*rel(p))
    cand = {}
    for g, vs in groups.items():
        ys = [P[i][1] for i in vs]
        if max(ys) - min(ys) > flat:
            continue
        y0 = sum(ys) / len(ys)
        outline = sorted(rad(P[i]) for i in body if abs(P[i][1] - y0) < flat)
        if len(outline) < 8:
            continue
        r0 = outline[int(len(outline) * .9)]
        if sum(rad(P[i]) for i in vs) / len(vs) >= r0 + margin:
            cand[g] = (y0, r0, {int((math.atan2(rel(P[i])[1], rel(P[i])[0]) + math.pi) / (math.pi / 6)) % 12 for i in vs})
    out = {}
    c, s = math.cos(HANG), math.sin(HANG)
    for g, (y0, r0, _d) in cand.items():
        if len(set().union(*(d for h, (y1, _r, d) in cand.items() if abs(y1 - y0) < flat))) < 4:
            continue
        for i in groups[g]:
            x, z = rel(P[i]); r = math.hypot(x, z)
            if r <= r0:
                continue
            u = (x / r, 0.0, z / r); t = (-u[2], 0.0, u[0])

            R = [[c + (1 - c) * t[0] * t[0], -s * t[2] + (1 - c) * t[0] * t[1], s * t[1] + (1 - c) * t[0] * t[2]],
                 [s * t[2] + (1 - c) * t[1] * t[0], c + (1 - c) * t[1] * t[1], -s * t[0] + (1 - c) * t[1] * t[2]],
                 [-s * t[1] + (1 - c) * t[2] * t[0], s * t[0] + (1 - c) * t[2] * t[1], c + (1 - c) * t[2] * t[2]]]
            if _mv(R, u)[1] > 0:
                R = [[R[0][0], R[1][0], R[2][0]], [R[0][1], R[1][1], R[2][1]], [R[0][2], R[1][2], R[2][2]]]
            out[i] = (R, (ax[0] + u[0] * r0, P[i][1], ax[1] + u[2] * r0), (0.0, 0.0, 0.0))
    return _clear(P, out, solid if solid is not None else body, ax, height)


SECT = 24


def _clear(P, out, solid, ax, height):
    ""




    if not out:
        return out
    step, gap = height * 0.035, height * 0.01
    sec = lambda x, z: int((math.atan2(z, x) + math.pi) / (2 * math.pi / SECT)) % SECT
    prof = {}
    for i in solid:
        if i < len(P) and i not in out:
            x, z = P[i][0] - ax[0], P[i][2] - ax[1]; k = (int(P[i][1] // step), sec(x, z))
            prof[k] = max(prof.get(k, 0.0), math.hypot(x, z))
    for i, (R, pv, _push) in list(out.items()):
        q = [a + b for a, b in zip(_mv(R, [x - y for x, y in zip(P[i], pv)]), pv)]
        x, z = q[0] - ax[0], q[2] - ax[1]; r = math.hypot(x, z)
        if r < 1e-9:
            continue
        hb, sc = int(q[1] // step), sec(x, z)
        need = max([prof.get((hb + dh, (sc + ds) % SECT), 0.0) for dh in (-1, 0, 1) for ds in (-2, -1, 0, 1, 2)]) + gap
        if r < need <= r + height * 0.06:
            out[i] = (R, pv, (x / r * (need - r), 0.0, z / r * (need - r)))
    return out


def apply(hg, i, p, n):
    ""
    if i not in hg:
        return p, n
    R, pv, push = hg[i]
    return [a + b + c for a, b, c in zip(_mv(R, [x - y for x, y in zip(p, pv)]), pv, push)], _mv(R, n)


if __name__ == '__main__':
    print(__doc__)
