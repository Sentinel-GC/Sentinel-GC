#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""






















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import math, struct, sys

KIND = [18, 19, 2, 2, 2, 2, 2, 2, 6, 2, 2, 2, 6, 2, 2, 2, 6, 2, 2, 2, 6, 2, 2, 20, 21, 3, 22, 3, 22, 3, 22, 3, 22, 3, 22,
        3, 22, 3, 22, 3, 22, 3, 22, 0]
NCH = {18: 0, 19: 4, 2: 3, 6: 1, 20: 3, 21: 3, 3: 3, 22: 3, 0: 0}
FIRST_BONE = 2


class Bits:
    ""
    def __init__(self, b, p):
        self.b, self.p, self.bit = b, p, 0

    def read(self, n):
        v = 0
        while n > 0:
            left, cur = 8 - self.bit, self.b[self.p] if self.p < len(self.b) else 0

            if left < n:
                v |= (cur & ((1 << left) - 1)) << (n - left); n -= left; self.p += 1; self.bit = 0
            else:
                v |= (cur >> (left - n)) & ((1 << n) - 1); self.bit += n
                if self.bit > 7:
                    self.bit = 0; self.p += 1
                n = 0
        return v

    def back(self, n):
        self.bit -= n & 7; self.p -= n >> 3
        if self.bit < 0:
            self.p -= 1; self.bit += 8


def _table(bs):
    lens = [bs.read(4) for _ in range(18)]
    mx, ent, code, step = max(lens), [], 0, 1
    for L in range(mx, 0, -1):
        for sym, ln in enumerate(lens):
            if ln == L:
                ent.append((code, L, sym)); code += step
        step <<= 1
    return mx, ent


def _sym(bs, mx, ent):
    v, i = bs.read(mx), len(ent) - 1
    while i > 0 and v < ent[i][0]:
        i -= 1
    bs.back(mx - ent[i][1]); return ent[i][2]


def _s16(x):
    x &= 0xffff
    return x - 0x10000 if x & 0x8000 else x


def stored_frames(M):
    ""
    fr, fl = struct.unpack('>H', M[:2])[0], struct.unpack('>I', M[4:8])[0]
    nb = struct.unpack('>h', M[0x1c:0x1e])[0] // 2
    return max(1, min(nb * 8, fr if not fl & 0xc else fr // (2 if fl & 4 else 4)))


def frame(M, f):
    ""
    nch = struct.unpack('>H', M[2:4])[0] >> 1
    blk, tab = f >> 3, 0x1c
    off = tab + sum(struct.unpack('>%dh' % (blk + 1), M[tab:tab + 2 * (blk + 1)]))
    val, vel, k = list(struct.unpack('>%dh' % nch, M[off:off + 2 * nch])), [0] * nch, f & 7
    if k:
        bs = Bits(M, off + 2 * nch); mx, ent = _table(bs)
        for _ in range(k):
            for c in range(nch):
                s = _sym(bs, mx, ent)
                if s < 4:
                    d = s - 2
                else:
                    n = s - 2; v = bs.read(n); m = (1 << n) - 1
                    d = _s16(~(m ^ (v - (1 << n) if v >> (n - 1) & 1 else v)))
                vel[c] = _s16(vel[c] + d); val[c] = _s16(val[c] + vel[c])
    return val


def bank(P):
    ""
    n = struct.unpack('>I', P[:4])[0]
    offs = struct.unpack('>%dI' % n, P[4:4 + 4 * n])
    B = P[offs[1]:offs[2]] if n > 2 else P[offs[1]:]
    m = struct.unpack('>I', B[:4])[0]
    o = list(struct.unpack('>%dI' % m, B[8:8 + 4 * m])) + [len(B)]
    return [B[o[i]:o[i + 1]] for i in range(m)]


def _q(ax, ang):
    s = math.sin(math.pi * ang)
    return (ax[0] * s, ax[1] * s, ax[2] * s, math.cos(math.pi * ang))


def _qaxis(a, b, c):
    ca, sa, cb, sb = math.cos(2 * math.pi * a), math.sin(2 * math.pi * a), math.cos(2 * math.pi * b), math.sin(2 * math.pi * b)
    return _q((cb * ca, sb, -sa * cb), c)


def qmat(q):
    x, y, z, w = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def joints(M, f):
    ""
    mask, v = struct.unpack('>Q', M[8:16])[0], frame(M, f)
    fine = struct.unpack('>I', M[4:8])[0] & 0x4000
    rot, root, i = {}, None, 0
    for k in range(44):
        if not (mask >> k) & 1:
            continue
        kd = KIND[k]; c = v[i:i + NCH[kd]]; i += NCH[kd]
        if kd == 2:
            rot[k] = qmat(_qaxis(c[1] / 65536, c[2] / 65536, c[0] / 65536))
        elif kd == 6:
            rot[k] = qmat(_q((0, 0, 1), c[0] / 65536))
        elif kd == 19:
            sc = 1 / 16000 if fine else 0.001
            root = ([c[0] * sc, c[1] * sc, c[2] * sc], c[3] / 65536)
    return rot, root


def skin(V):
    ""
    if len(V) < 0x2c:
        return None
    d = struct.unpack('>I', V[0x28:0x2c])[0]
    if not 0 < d < len(V) - 44:
        return None
    h = struct.unpack('>11I', V[d:d + 44])
    ns, p, out = h[2:6], h[6], []
    if not 0 < p < len(V) or sum(n * (k + 1) for k, n in enumerate(ns)) * 16 + p > len(V):
        return None
    for k, n in enumerate(ns):
        per = k + 1
        for _ in range(n):
            infl, last = [], False
            for _j in range(per):
                if p + 16 > len(V):
                    return None
                x, y, z, w, _a, _b, _c, bn = struct.unpack('>8h', V[p:p + 16]); p += 16
                last = last or (k == 3 and bool(bn & 0xFF00))
                infl.append((bn & 0xFF, w / 8192, (x / 8192, y / 8192, z / 8192)))
            out.append(infl)
            if last:
                per += 1
    return out


def skin_unsure(S):
    ""

    return sum(1 for infl in S or [] if abs(sum(w for _b, w, _o in infl) - 1) > 0.002)


def _mm(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _mv(A, v):
    return [sum(A[i][k] * v[k] for k in range(3)) for i in range(3)]


def _tr(A):
    return [[A[j][i] for j in range(3)] for i in range(3)]


Q = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]


def _rest_rot(e):
    import sc2model
    R = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    for ax in 'zyx':
        R = _mm(R, sc2model._r(ax, e['xyz'.index(ax)] * 2 * math.pi))
    return R


def skeleton_world(B, rot=None, root=None):
    ""

    W = []
    for bi, (_n, par, t, e) in enumerate(B):
        R = (rot or {}).get(bi + FIRST_BONE) or _rest_rot(e)
        if 0 <= par < len(W):
            Rp, Tp = W[par]; W.append((_mm(Rp, R), [a + b for a, b in zip(Tp, _mv(Rp, t))]))
        else:
            W.append((R, [0.0, 0.0, 0.0]))
    if root is not None:
        c, s_ = math.cos(2 * math.pi * root[1]), math.sin(2 * math.pi * root[1])
        Y = [[c, 0, s_], [0, 1, 0], [-s_, 0, c]]
        return [(_mm(Y, _mm(Q, R)), [a + b for a, b in zip(_mv(Y, _mv(Q, t)), root[0])]) for R, t in W]
    return [(_mm(Q, R), _mv(Q, t)) for R, t in W]


def rig(V, B, positions):
    ""



    S = skin(V)
    if not S or not B:
        return None
    rest = skeleton_world(B)
    lifts, share, sums = [], {}, {}
    for i, infl in enumerate(S):
        if i >= len(positions):
            break
        bs = [b for b, _w, _o in infl]
        for b, w, o in infl:
            if w > 0.999 and b < len(B):
                R, t = rest[b]; q = _mv(R, o)
                lifts.append([positions[i][k] - q[k] - t[k] for k in range(3)])
            if b >= len(B):
                sk = [x for x in bs if x < len(B)]
                for x in sk:
                    share.setdefault(b, {}).setdefault(x, 0); share[b][x] += 1
                sums.setdefault(b, [0.0, 0.0, 0.0, 0]); p = positions[i]
                sums[b][0] += p[0]; sums[b][1] += p[1]; sums[b][2] += p[2]; sums[b][3] += 1
    if not lifts:
        return None
    lifts.sort(key=lambda v: v[1]); hip = lifts[len(lifts) // 2][1]
    follow = {}
    for b in set(share) | set(sums):
        if share.get(b):
            follow[b] = max(share[b], key=share[b].get)
        else:
            c = [v / sums[b][3] for v in sums[b][:3]]
            follow[b] = min(range(len(B)), key=lambda k: sum((rest[k][1][j] + (hip if j == 1 else 0) - c[j]) ** 2 for j in range(3)))
    return hip, follow, len(B)


HIP_BONES = ('KOSHI', 'MUNE1', 'MOMO_L', 'MOMO_R')


def hang(B, S, P, follow, hip):
    ""



    import clothhang
    names = [b[0] for b in B]
    hipj = {names.index(n) for n in HIP_BONES if n in names}
    groups, body, solid = {}, [], []
    for i, infl in enumerate(S[:len(P)]):
        b = max(infl, key=lambda x: x[1])[0] if infl else 0
        if b >= len(B) and follow.get(b) in hipj:
            groups.setdefault(b, []).append(i)
        elif b in hipj:
            body.append(i)
        if b < len(B):
            solid.append(i)
    ys = [p[1] for p in P] or [0]
    return clothhang.hang(P, groups, body, max(ys) - min(ys), solid)


def vertex_joints(V, B, follow):
    ""
    out = []
    for infl in skin(V) or []:
        acc = {}
        for b, w, _o in infl:
            j = b if b < len(B) else follow.get(b, 0)
            acc[j] = acc.get(j, 0) + w
        top = sorted(acc.items(), key=lambda x: -x[1])[:4]; tot = sum(w for _j, w in top) or 1
        sj = [j for j, _w in top] + [0] * (4 - len(top)); sw = [round(w / tot, 4) for _j, w in top] + [0] * (4 - len(top))
        out.append((sj, sw))
    return out


def export_move(M, B, hip, norm, njoints):
    ""

    c, sc = norm[:3], norm[3]
    rest = skeleton_world(B)
    restI = [(_tr(R), [-x for x in _mv(_tr(R), [t[0], t[1] + hip, t[2]])]) for R, t in rest]
    fl = struct.unpack('>I', M[4:8])[0]
    nf = stored_frames(M); out = bytearray()
    for f in range(nf):
        rot, root = joints(M, f)
        W = skeleton_world(B, rot, root if root else ([0.0, hip, 0.0], 0.0))
        for j in range(njoints):
            R, t = W[j]; Ri, ti = restI[j]
            A = _mm(R, Ri); b = [a + d for a, d in zip(_mv(R, ti), t)]

            bb = [(b[i] + sum(A[i][m] * c[m] for m in range(3)) - c[i]) / sc for i in range(3)]
            out += struct.pack('<12f', A[0][0], A[0][1], A[0][2], bb[0], A[1][0], A[1][1], A[1][2], bb[1], A[2][0], A[2][1], A[2][2], bb[2])
    fps = 30 if fl & 4 else 15 if fl & 8 else 60
    return {'frames': nf, 'joints': njoints, 'fps': fps}, bytes(out)


def _fighter(folder, ident):
    ""
    import sc2model
    base = ident.partition('.')[0]
    e = next((x for x in sc2model.entries(folder) if x['id'] == base), None)
    if not e or e['group'] != 'Fighters':
        return None, None
    path = tuple(int(x) for x in e['rel'].split('/'))
    k, _s = sc2model.block_of(path)
    if not k:
        return None, None
    cat = sc2model.catalog(folder)
    mp = (4, 7 + sc2model.BLOCK * k + 28)
    if mp not in cat:
        return None, None
    base, size, _kind = cat[mp]
    with open(sc2model.olk_path(folder), 'rb') as f:
        f.seek(base)
        P = f.read(size)
    return sc2model._read(folder, path), bank(P)


def moves(folder, ident):
    ""
    _V, Ms = _fighter(folder, ident)
    out = []
    for i, M in enumerate(Ms or []):
        fl = struct.unpack('>I', M[4:8])[0]
        out.append((i, stored_frames(M), 30 if fl & 4 else 15 if fl & 8 else 60))
    return out


def export(folder, ident, i, model):
    ""
    import sc2model
    V, Ms = _fighter(folder, ident)
    sk = model.get('skel') or {}
    if V is None or not 0 <= i < len(Ms) or not sk.get('norm'):
        raise KeyError(f'no move {i} for {ident}')
    return export_move(Ms[i], sc2model.bones(V), sk['hip'], sk['norm'], sk['joints'])


def main():
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == 'list':
        import sc2model
        cat = sc2model.catalog(a[1]); f = open(sc2model.olk_path(a[1]), 'rb')
        b, sz, _ = cat[(4, 7 + 39 * int(a[2]) + 28)]; f.seek(b)
        for i, M in enumerate(bank(f.read(sz))):
            print(i, stored_frames(M), M[4:8].hex())
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main())
