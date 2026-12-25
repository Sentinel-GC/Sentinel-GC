#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""



















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import os, re, struct, sys

import haldat

FMT = {0: ('f', 4), 1: ('h', 2), 2: ('H', 2), 3: ('b', 1), 4: ('B', 1)}


def bank_path(folder, rel):
    ""
    m = re.match(r'(Pl[A-Z][a-z])', os.path.basename(rel))
    if not m:
        return None
    p = os.path.join(folder, os.path.dirname(rel), m.group(1) + 'AJ.dat')
    return p if os.path.isfile(p) else None


def bank(path):
    ""
    b = open(path, 'rb').read()
    out, o = [], 0
    while o + 0x20 <= len(b):
        sz = struct.unpack('>I', b[o:o + 4])[0]
        if sz < 0x20 or o + sz > len(b):
            break
        try:
            d = haldat.Dat(b[o:o + sz])
            name = next((n for _r, n in [(r, n) for n, r in d.roots] if n.endswith('_figatree')), None)
        except (ValueError, struct.error, IndexError):
            name = None
        if name:
            mv = name[:-len('_figatree')]
            mv = mv.split('_ACTION_', 1)[1] if '_ACTION_' in mv else mv
            out.append((mv, o, sz))
        o = (o + sz + 0x1F) & ~0x1F
    return out


def _val(d, q, f):
    kind, n = FMT.get(f >> 5, ('f', 4))
    v = struct.unpack('<' + kind, d.at(q, n))[0]
    return (v if kind == 'f' else v / float(1 << (f & 0x1F))), q + n


def _varint(d, q):
    v, sh = 0, 0
    while True:
        c = d.b[0x20 + q]; q += 1
        v |= (c & 0x7F) << sh; sh += 7
        if not c & 0x80:
            return v, q


def keys(d, q, end, vf, sf):
    ""
    out, fr, slope = [], 0.0, 0.0
    while q < end:
        op = d.b[0x20 + q]; q += 1
        typ, n, sh = op & 0x0F, (op >> 4) & 7, 3
        while op & 0x80:
            op = d.b[0x20 + q]; q += 1
            n += (op & 0x7F) << sh; sh += 7
        n += 1
        if typ == 0:
            break
        for _ in range(n):
            if typ == 5:
                slope, q = _val(d, q, sf)
                continue
            v, q = _val(d, q, vf)
            s_out = 0.0
            if typ == 4:
                s_out, q = _val(d, q, sf)
            out.append([fr, v, slope, s_out, typ])
            slope = s_out
            if typ != 6:
                w, q = _varint(d, q)
                fr += w
    return out


def sample(ks, f):
    ""
    if not ks:
        return None
    if f <= ks[0][0]:
        return ks[0][1]
    for i in range(len(ks) - 1):
        a, b = ks[i], ks[i + 1]
        if a[0] <= f < b[0]:
            dt = b[0] - a[0]
            if a[4] == 1 or dt <= 0:
                return a[1]
            t = (f - a[0]) / dt
            if a[4] == 2:
                return a[1] + (b[1] - a[1]) * t
            s0 = a[3] if a[4] == 4 else 0.0
            s1 = b[2] if a[4] == 4 else 0.0
            t2, t3 = t * t, t * t * t
            return (2 * t3 - 3 * t2 + 1) * a[1] + (t3 - 2 * t2 + t) * s0 * dt + (-2 * t3 + 3 * t2) * b[1] + (t3 - t2) * s1 * dt
    return ks[-1][1]


class Move:
    ""
    def __init__(self, path, off, size):
        b = open(path, 'rb').read()[off:off + size]
        d = haldat.Dat(b)
        ro = next(r for n, r in d.roots if n.endswith('_figatree'))
        self.frames = struct.unpack('>f', d.at(ro + 8, 4))[0]
        cnt, trk = d.u32(ro + 0xC), d.u32(ro + 0x10)
        self.joints = []
        while True:
            c = d.b[0x20 + cnt]; cnt += 1
            if c == 0xFF:
                break
            J = {}
            for _ in range(c):
                ln, _start, kind, vf, sf, _p, ad = struct.unpack('>HhBBBBI', d.at(trk, 12)); trk += 12
                try:
                    J[kind] = keys(d, ad, ad + ln, vf, sf)
                except (IndexError, struct.error):
                    pass
            self.joints.append(J)

    def local(self, j, f, rest):
        ""
        s, r, t = [list(x) for x in rest]
        J = self.joints[j] if j < len(self.joints) else {}
        for kind, ks in J.items():
            v = sample(ks, f)
            if v is None:
                continue
            if 1 <= kind <= 3:
                r[kind - 1] = v
            elif 5 <= kind <= 7:
                t[kind - 5] = v
            elif 8 <= kind <= 10:
                s[kind - 8] = v
        return s, r, t


def inv(m):
    ""
    a = [r[:3] for r in m[:3]]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0])) or 1e-12
    b = [[(a[(j + 1) % 3][(i + 1) % 3] * a[(j + 2) % 3][(i + 2) % 3] - a[(j + 1) % 3][(i + 2) % 3] * a[(j + 2) % 3][(i + 1) % 3]) / det
          for j in range(3)] for i in range(3)]
    t = [-sum(b[i][k] * m[k][3] for k in range(3)) for i in range(3)]
    return [b[0] + [t[0]], b[1] + [t[1]], b[2] + [t[2]], [0, 0, 0, 1]]


NAMES = [('Wait', 'Idle'), ('WalkSlow', 'Walk slow'), ('WalkMiddle', 'Walk'), ('WalkFast', 'Walk fast'), ('Dash', 'Dash'),
         ('RunBrake', 'Stop running'), ('Run', 'Run'), ('TurnRun', 'Turn while running'), ('Turn', 'Turn'), ('JumpF', 'Jump forward'),
         ('JumpB', 'Jump back'), ('JumpAerialF', 'Double jump forward'), ('JumpAerialB', 'Double jump back'), ('Fall', 'Fall'),
         ('Landing', 'Land'), ('Squat', 'Crouch'), ('Attack11', 'Jab 1'), ('Attack12', 'Jab 2'), ('Attack13', 'Jab 3'),
         ('Attack100', 'Rapid jab'), ('AttackDash', 'Dash attack'), ('AttackS3', 'Forward tilt'), ('AttackHi3', 'Up tilt'),
         ('AttackLw3', 'Down tilt'), ('AttackS4', 'Forward smash'), ('AttackHi4', 'Up smash'), ('AttackLw4', 'Down smash'),
         ('AttackAirN', 'Neutral air'), ('AttackAirF', 'Forward air'), ('AttackAirB', 'Back air'), ('AttackAirHi', 'Up air'),
         ('AttackAirLw', 'Down air'), ('SpecialN', 'Neutral special'), ('SpecialAirN', 'Neutral special (air)'),
         ('SpecialS', 'Side special'), ('SpecialAirS', 'Side special (air)'), ('SpecialHi', 'Up special'),
         ('SpecialAirHi', 'Up special (air)'), ('SpecialLw', 'Down special'), ('SpecialAirLw', 'Down special (air)'),
         ('Appeal', 'Taunt'), ('Guard', 'Shield'), ('Escape', 'Dodge'), ('Catch', 'Grab'), ('ThrowF', 'Forward throw'),
         ('ThrowB', 'Back throw'), ('ThrowHi', 'Up throw'), ('ThrowLw', 'Down throw'), ('Damage', 'Hurt'), ('Down', 'Knocked down'),
         ('Cliff', 'Ledge'), ('Passive', 'Tech'), ('Pass', 'Drop through'), ('Ottotto', 'Teeter'), ('Item', 'Item'), ('Heavy', 'Heavy item'),
         ('Swing', 'Swing'), ('Fire', 'Shoot')]


def pretty(mv):
    ""
    for k, v in NAMES:
        if mv.startswith(k):
            rest = mv[len(k):]
            return v + (' ' + rest if rest else '')
    return mv


def chains(names):
    ""

    at = {n: i for i, n in enumerate(names)}
    out = []
    for n in names:
        if not n.endswith('Start') or len(n) <= 5:
            continue
        b = n[:-5]
        mid = next((b + x for x in ('Hold', 'Loop') if b + x in at), None)
        end = next((b + x for x in ('End', 'Fire', '') if b + x in at), None)
        parts = [(at[n], 1)] + ([(at[mid], 3)] if mid else []) + ([(at[end], 1)] if end else [])
        if len(parts) >= 2:
            out.append((pretty(b) + ' - start to finish', parts))
    return out


class AnimMove(Move):
    ""


    def __init__(self, d, aj):
        self.joints, self.frames, self.shape = [], 0.0, []
        self._walk(d, aj, 0)

    def _walk(self, d, aj, depth):
        while aj and len(self.joints) < 1024 and depth < 128:
            ch, nx, ao = d.u32(aj), d.u32(aj + 4), d.u32(aj + 8)
            self.shape.append((bool(ch), bool(nx)))
            J = {}
            if ao:
                self.frames = max(self.frames, d.f(ao + 4)[0])
                fo, n = d.u32(ao + 8), 0
                while fo and n < 32:
                    nxt, ln = d.u32(fo), d.u32(fo + 4)
                    kind, vf, sf = d.b[0x20 + fo + 0xC], d.b[0x20 + fo + 0xD], d.b[0x20 + fo + 0xE]
                    ad = d.u32(fo + 0x10)
                    try:
                        J[kind] = keys(d, ad, ad + ln, vf, sf)
                    except (IndexError, struct.error):
                        pass
                    fo, n = nxt, n + 1
            self.joints.append(J)
            if ch:
                self._walk(d, ch, depth + 1)
            aj = nx


def joint_shape(dat, jo, out=None):
    ""
    out = [] if out is None else out
    while jo and len(out) < 4096:
        ch, nx = dat.u32(jo + 8), dat.u32(jo + 12)
        out.append((bool(ch), bool(nx)))
        if ch:
            joint_shape(dat, ch, out)
        jo = nx
    return out


def item_moves(dat, root, njoints):
    ""

    m = re.fullmatch(r'item(\d)_(\d+)', root)
    pub = next((a for n, a in dat.roots if n == 'itPublicData'), None)
    if not m or pub is None:
        return []
    t = haldat.ptr(dat, pub + 4 * int(m.group(1)))
    rec = haldat.ptr(dat, t + 4 * int(m.group(2))) if t is not None else None
    st = haldat.ptr(dat, rec + 0xC) if rec is not None else None
    trees = dict(haldat.model_sources(dat)).get(root, [])
    shape = joint_shape(dat, trees[0]) if trees else []
    out = []
    for k in range(32 if st is not None else 0):
        aj = haldat.ptr(dat, st + 16 * k)
        if not aj:
            break
        try:
            mv = AnimMove(dat, aj)
        except (IndexError, struct.error):
            break
        if len(mv.joints) != njoints or mv.shape != shape:
            break
        if mv.frames > 1 and any(mv.joints):
            out.append((f'Move {len(out) + 1}', mv))
    return out


def effect_moves(dat, root, njoints):
    ""

    m = re.fullmatch(r'effect(\d+)', root)
    tab = next((a for n, a in dat.roots if n.startswith('eff') and n.endswith('DataTable')), None)
    if not m or tab is None:
        return []
    aj = haldat.ptr(dat, tab + 8 + 0x14 * int(m.group(1)) + 8)
    trees = dict(haldat.model_sources(dat)).get(root, [])
    if not aj or not trees:
        return []
    try:
        mv = AnimMove(dat, aj)
    except (IndexError, struct.error):
        return []
    if len(mv.joints) != njoints or mv.shape != joint_shape(dat, trees[0]) or not (mv.frames > 1 and any(mv.joints)):
        return []
    return [('Play', mv)]


def own_moves(dat, root, njoints):
    ""
    return item_moves(dat, root, njoints) if root.startswith('item') else effect_moves(dat, root, njoints) if root.startswith('effect') else []


def moves_for(folder, rel, root=None):
    ""

    if root and root.startswith(('item', 'effect')):
        dat = haldat.Dat(open(os.path.join(folder, rel), 'rb').read())
        order = {}
        for ro in dict(haldat.model_sources(dat)).get(root, []):
            haldat.skeleton(dat, ro, order)
        return [(i, n, int(round(mv.frames))) for i, (n, mv) in enumerate(own_moves(dat, root, len(order)))]
    p = bank_path(folder, rel)
    out = []
    for i, (mv, off, sz) in enumerate(bank(p) if p else []):
        try:
            out.append((i, mv, int(round(Move(p, off, sz).frames))))
        except (ValueError, struct.error, IndexError, StopIteration):
            pass
    return out


def export(folder, ident, idx, model):
    ""

    base_id = ident[:-4] if ident.endswith('.all') else ident
    hit = next(((rel, n) for i, rel, n in haldat.models(folder) if i == base_id), None)
    if not hit or not model.get('skel'):
        raise ValueError(f'no moves for {ident}')
    rel, root = hit
    dat = haldat.Dat(open(os.path.join(folder, rel), 'rb').read())
    info, order = [], {}
    for ro in dict(haldat.model_sources(dat))[root]:
        haldat.skeleton(dat, ro, order, None, info)
    if root.startswith(('item', 'effect')):
        mv, m = own_moves(dat, root, len(info))[idx]
    else:
        p = bank_path(folder, rel); mv, off, sz = bank(p)[idx]
        m = Move(p, off, sz)
    I = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]

    def worlds(f):
        W = []
        for j, (_jo, par, s0, r0, t0) in enumerate(info):
            s_, r_, t_ = (s0, r0, t0) if f is None else m.local(j, f, (s0, r0, t0))
            W.append(haldat.mul(W[par] if par is not None else I, haldat.srt(s_, r_, t_)))
        return W
    B = [inv(w) for w in worlds(None)]
    c, sc = model['skel']['centre'], model['skel']['size']
    N = [[1 / sc, 0, 0, -c[0] / sc], [0, 1 / sc, 0, -c[1] / sc], [0, 0, 1 / sc, -c[2] / sc], [0, 0, 0, 1]]
    Ni = [[sc, 0, 0, c[0]], [0, sc, 0, c[1]], [0, 0, sc, c[2]], [0, 0, 0, 1]]
    out = bytearray()
    n = max(1, int(round(m.frames)))
    for f in range(n):
        for j, w in enumerate(worlds(float(f))):
            D = haldat.mul(N, haldat.mul(haldat.mul(w, B[j]), Ni))
            out += struct.pack('<12f', *(D[0] + D[1] + D[2]))
    return {'name': mv, 'frames': n, 'joints': len(info), 'fps': 60}, bytes(out)


def main(a):
    if len(a) >= 3 and a[0] == 'list':
        p = bank_path(a[1], a[2])
        for mv, off, sz in bank(p) if p else []:
            print(f'{mv:30s} {Move(p, off, sz).frames:6.0f} frames')
        return 0
    if len(a) >= 5 and a[0] == 'frame':
        p = bank_path(a[1], a[2])
        hit = next((x for x in bank(p) if x[0] == a[3]), None)
        m = Move(p, hit[1], hit[2])
        for j in range(min(6, len(m.joints))):
            print(j, {k: round(sample(v, float(a[4])), 3) for k, v in m.joints[j].items()})
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
