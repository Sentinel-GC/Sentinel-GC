#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""



























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, re, struct, sys

RV = 5

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def jam_tree(b):
    ""
    if b[:4] != b'LJAM':
        return {}
    out = {}

    def table(o, path, depth):
        if depth > 16 or o + 4 > len(b):
            return
        nf = struct.unpack('<I', b[o:o + 4])[0]; o += 4
        if nf > 100000:
            return
        for _ in range(nf):
            name = b[o:o + 12].split(b'\0')[0].decode('latin-1'); off, size = struct.unpack('<II', b[o + 12:o + 20]); o += 20
            if 0 < off and off + size <= len(b):
                out[path + name] = (off, size)
        nd = struct.unpack('<I', b[o:o + 4])[0]; o += 4
        for _ in range(min(nd, 10000)):
            name = b[o:o + 12].split(b'\0')[0].decode('latin-1'); sub = struct.unpack('<I', b[o + 12:o + 16])[0]; o += 16
            table(sub, path + name + '/', depth + 1)
    table(4, '', 0)
    return out


def jam_paths(path):
    ""
    return jam_file(path)[1]


def jam_file(path):
    ""
    try:
        with open(path, 'rb') as fh:
            head = fh.read(4)
            if head != b'LJAM':
                return b'', {}
            fh.seek(0)
            b = fh.read()
    except OSError:
        return b'', {}
    return b, jam_tree(b)


def models(folder):
    out, actors = [], {}
    for dp, _dn, fn in os.walk(folder):
        for f in sorted(fn):
            if f.upper().endswith('.JAM'):
                p = os.path.join(dp, f); rel = os.path.relpath(p, folder).replace(os.sep, '/')
                jb, T = jam_file(p)
                for path in sorted(T):


                    if path.upper().endswith('.AGG') and b'TriangleGroup' in jb[T[path][0]:T[path][0] + T[path][1]]:
                        out.append(('hvs_' + hashlib.sha1(f'{rel}|{path}'.encode()).hexdigest()[:12], rel, path))
                for d in sorted({q.rsplit('/', 1)[0] for q in T if q.upper().endswith('.AKC') and '/' in q}):
                    if d.split('/')[0].upper() in ACTOR_TOPS and d not in actors and any(q.startswith(d + '/') and q.upper().endswith('.ASN') for q in T):
                        actors[d] = rel
    out += [('hvs_' + hashlib.sha1(f'{rel}|{d}|actor'.encode()).hexdigest()[:12], rel, d + '/' + ACTOR) for d, rel in sorted(actors.items())]
    return out


ACTOR_TOPS = {'HUNTERS', 'MONSTERS', 'WEAPONS', 'KEYS', 'CONBALL'}


ACTOR = '@whole'
RV_ACTOR = 1


def _text(b, tree, p):
    return b[tree[p][0]:tree[p][0] + tree[p][1]].split(b'\0')[0].decode('latin-1') if p in tree else ''


def actor_parts(b, tree, d):
    ""

    meshes, named = [], {}
    for q in sorted(p for p in tree if p.startswith(d + '/') and p.upper().endswith('.AGG')):
        mn = re.search(r'Mesh "([^"]+)"', _text(b, tree, q)[:400])
        if mn:
            named.setdefault(mn.group(1).lower(), q)
    for q in sorted(p for p in tree if p.startswith(d + '/') and p.upper().endswith('.ASN')):
        for m in re.findall(r'Mesh "([^"]+)"', _text(b, tree, q)):
            f = named.get(m.lower()) or f'{d}/{m.upper()}.AGG'
            if f in tree and f not in meshes:
                meshes.append(f)
    akc = next((p for p in sorted(tree) if p.startswith(d + '/') and p.upper().endswith('.AKC')), None)
    aka = akc[:-4] + '.AKA' if akc and akc[:-4] + '.AKA' in tree else None
    return meshes, akc, aka


def read_akc(t):
    ""
    t = t.replace('\r', '')
    out = []
    for head, body in blocks(t, 'RotTransCoordSys'):
        nm = re.search(r'"([^"]*)"', head)
        if not nm:
            continue
        def g(k, dflt):
            m = re.search(k + r'([^\n]*)', body)
            return nums(m.group(1)) if m else dflt
        par = re.search(r'Parent "([^"]*)"', body)
        out.append({'name': nm.group(1), 'pos': g('Position', [0.0, 0.0, 0.0]), 'q': g('Orientation', [0.0, 0.0, 0.0, 1.0]),
                    'parent': par.group(1) if par else None, 'ldt': g('LocalDrawingTransform', [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0])})
    return out


def read_aka(t):
    ""
    t = t.replace('\r', '')

    def arr(name):
        for _h, body in blocks(t, re.escape(name) + r'\[\d+\]'):
            return body
        return ''
    rb = re.sub(r'//[^\n]*', '', arr('RotationKey'))
    rot = nums(rb); tr = nums(re.sub(r'//[^\n]*', '', arr('TranslationKey')))
    if rot and '.' not in rb:
        rot = [(v - 65536 if v >= 32768 else v) / 32767.0 for v in rot]
    rows = lambda s: [[int(x) for x in ln.split()] for ln in s.strip().split('\n') if ln.strip()]
    out = {'rot': [rot[i:i + 4] for i in range(0, len(rot) - 3, 4)], 'tr': [tr[i:i + 3] for i in range(0, len(tr) - 2, 3)],
           'fr': [int(x) for x in nums(arr('FrameNumber'))], 'rc': rows(arr('RotAnimComponent')), 'tc': rows(arr('TransAnimComponent')),
           'notes': re.findall(r'"([^"]*)"', arr('NoteKey')), 'nc': rows(arr('NoteAnimComponent')), 'anims': {}}
    for h, body in blocks(t, 'Animation'):
        nm = re.search(r'"([^"]*)"', h)
        if not nm:
            continue
        rng = lambda k: [int(x) for x in re.search(k + r' (\d+) (\d+)', body).groups()] if re.search(k + r' (\d+) (\d+)', body) else [0, 0]
        ln, rt = re.search(r'Length (\d+)', body), re.search(r'Rate ([\d.]+)', body)
        out['anims'][nm.group(1)] = {'rot': rng('RotAnimComponent'), 'tr': rng('TransAnimComponent'), 'note': rng('NoteAnimComponent'),
                                    'len': int(ln.group(1)) if ln else 0, 'rate': float(rt.group(1)) if rt else 30.0}
    return out


def _q2m(q):
    x, y, z, w = -q[0], -q[1], -q[2], q[3]
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def _mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _inv(M):
    R = [[M[j][i] for j in range(3)] for i in range(3)]; t = [-sum(R[i][k] * M[k][3] for k in range(3)) for i in range(3)]
    return [R[0] + [t[0]], R[1] + [t[1]], R[2] + [t[2]], [0, 0, 0, 1]]


def _worlds(S, Q=None, P=None):
    idx = {s['name']: i for i, s in enumerate(S)}; W = {}
    for i, s in enumerate(S):
        R = _q2m((Q or {}).get(i, s['q'])); p = (P or {}).get(i, s['pos'])
        L = [[R[0][0], R[0][1], R[0][2], p[0]], [R[1][0], R[1][1], R[1][2], p[1]], [R[2][0], R[2][1], R[2][2], p[2]], [0, 0, 0, 1]]
        W[i] = _mm(W[idx[s['parent']]], L) if s['parent'] in idx else L
    return W


def _slerp(a, b, u):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b = [-x for x in b]; d = -d
    if d > 0.9995:
        r = [x + (y - x) * u for x, y in zip(a, b)]
    else:
        th = math.acos(min(1.0, d)); s = math.sin(th); r = [(math.sin((1 - u) * th) * x + math.sin(u * th) * y) / s for x, y in zip(a, b)]
    n = math.sqrt(sum(x * x for x in r)) or 1
    return [x / n for x in r]


def _sample(A, row, keys, f, lerp):
    fs, ks, n, bone = row[:4]
    F, K = A['fr'][fs:fs + n], keys[ks:ks + n]
    if not K:
        return bone, None
    if n == 1 or f <= F[0]:
        return bone, K[0]
    for i in range(n - 1):
        if F[i] <= f <= F[i + 1]:
            return bone, lerp(K[i], K[i + 1], (f - F[i]) / max(1e-9, F[i + 1] - F[i]))
    return bone, K[-1]


def pose_at(A, name, f):
    ""
    a = A['anims'][name]; Q, P = {}, {}
    for row in A['rc'][a['rot'][0]:a['rot'][0] + a['rot'][1]]:
        bone, q = _sample(A, row, A['rot'], f, _slerp)
        if q:
            Q[bone] = q
    for row in A['tc'][a['tr'][0]:a['tr'][0] + a['tr'][1]]:
        bone, p = _sample(A, row, A['tr'], f, lambda x, y, u: [p0 + (p1 - p0) * u for p0, p1 in zip(x, y)])
        if p:
            P[bone] = p
    return Q, P


def note_cues(A, name):
    ""
    a = A['anims'][name]; out = []
    for row in A['nc'][a['note'][0]:a['note'][0] + a['note'][1]]:
        fs, ks, n = row[:3]
        out += [(A['fr'][fs + k], A['notes'][ks + k]) for k in range(n) if fs + k < len(A['fr']) and ks + k < len(A['notes'])]
    return out


def _actor_ident(folder, ident):
    ident = split_ident(ident)[0]
    hit = next(((rel, p) for i, rel, p in models(folder) if i == ident), None)
    if not hit or not hit[1].endswith('/' + ACTOR):
        raise ValueError(f'no Hunter character {ident}')
    rel, path = hit
    b = open(os.path.join(folder, rel), 'rb').read()
    return rel, path[:-len(ACTOR) - 1], b, jam_tree(b)


def moves(folder, ident):
    ""
    _rel, d, b, tree = _actor_ident(folder, ident)
    _m, _akc, aka = actor_parts(b, tree, d)
    if not aka:
        return []
    A = read_aka(_text(b, tree, aka))
    return [(i, n, a['len'] + 1, a['rate'], note_cues(A, n)) for i, (n, a) in enumerate(A['anims'].items())]






WK = {'m': 'melee', 'p': 'pistol', 'r': 'rifle', 'rr': 'rapid fire', 's': 'shotgun'}
SIDE = {'l': 'left', 'r': 'right', 'f': 'forward', 'b': 'back', '': ''}
MOVE_WORDS = [
    (r'^edge([a-z])$', lambda g: f'Edge power {g[0].upper()}'),
    (r'^attkj(\d|f)$', lambda g: f'Jump attack {g[0]}'), (r'^attkf(\d)$', lambda g: f'Forward attack {g[0]}'),
    (r'^attkbk$', lambda g: 'Back kick'), (r'^attkb(\d)$', lambda g: f'Back attack {g[0]}'),
    (r'^attk(l|r)$', lambda g: f'Attack {SIDE[g[0]]}'), (r'^w?attk(\d)([ab]?)$', lambda g: f'Attack {g[0]}{g[1].upper()}'),
    (r'^wattkb(l|r)$', lambda g: f'Attack back {SIDE[g[0]]}'),
    (r'^sawr?at(\d)$', lambda g: f'Chainsaw attack {g[0]}'), (r'^saw(.*)$', lambda g: 'Chainsaw move'),
    (r'^firs(l|r)(m|p)?$', lambda g: f'Fire standing, {SIDE[g[0]]} hand' + (f' ({WK[g[1]]})' if g[1] else '')),
    (r'^firb(l|r)$', lambda g: f'Fire backwards, {SIDE[g[0]]}'), (r'^firsfp$', lambda g: 'Fire forward (pistol)'),
    (r'^draw(rr|m|p|r)(\d)$', lambda g: f'Draw weapon ({WK[g[0]]}) {g[1]}'), (r'^wdraw(m)(l|r)$', lambda g: f'Draw weapon ({WK[g[0]]}), {SIDE[g[1]]}'),
    (r'^(run|walk)w(m|p|r|s)$', lambda g: f'{g[0].capitalize()} with a {WK[g[1]]}'),
    (r'^(run|walk)(b|l|r|p)$', lambda g: f'{g[0].capitalize()} ' + ({'p': 'with a pistol'}.get(g[1]) or SIDE[g[1]])),
    (r'^stndg(\d)(m|r)$', lambda g: f'Guard stance {g[0]} ({WK[g[1]]})'), (r'^stndi(\d)$', lambda g: f'Idle {g[0]}'),
    (r'^stndf(\d)$', lambda g: f'Stand facing {g[0]}'), (r'^stndt$', lambda g: 'Taunt'), (r'^stndw$', lambda g: 'Stand and wait'),
    (r'^[lr]?idle(\d?)$', lambda g: f'Idle {g[0]}'),
    (r'^she(m|p|rr|r)(\d)$', lambda g: f'Holster ({WK[g[0]]}) {g[1]}'), (r'^wshem(l|r)$', lambda g: f'Holster (melee), {SIDE[g[0]]}'),
    (r'^(w?rel.*|wreload|wrload\d|wrrelod)$', lambda g: 'Reload'),
    (r'^dive(l|r)(a|m|m2)?$', lambda g: f'Dive {SIDE[g[0]]}' + {'a': ' (aiming)', 'm': ' (melee)', 'm2': ' (melee 2)', None: ''}[g[1]]),
    (r'^roll$', lambda g: 'Roll'), (r'^jump(\w*)$', lambda g: 'Jump' + (f' {g[0]}' if g[0] else '')),
    (r'^fall(f|b)$', lambda g: f'Fall {SIDE[g[0]]}'), (r'^(getup|gtup)(\w*)$', lambda g: 'Get up'),
    (r'^hit(f|b|l|r)(m|r)$', lambda g: f'Hit from the {SIDE[g[0]]}'), (r'^hit(\d)$', lambda g: f'Hit {g[0]}'),
    (r'^(death|fatal|fatl)(\d*)$', lambda g: 'Death' + (f' {g[1]}' if g[1] else '')), (r'^crit(\d)\s*$', lambda g: f'Critical hit {g[0]}'),
    (r'^stun\d$', lambda g: 'Stunned'), (r'^move(\d)$', lambda g: f'Move {g[0]}'), (r'^spec(\d)([ab]?)$', lambda g: f'Special {g[0]}{g[1].upper()}'),
    (r'^chaim\d$', lambda g: 'Aim'), (r'^charg(l|r)\d$', lambda g: f'Charge {SIDE[g[0]]}'), (r'^cough$', lambda g: 'Cough'),
    (r'^lunge\d$', lambda g: 'Lunge'), (r'^entr\d$', lambda g: 'Entrance'), (r'^wall(f|b)$', lambda g: f'Hit a wall, {SIDE[g[0]]}'),
    (r'^[hlm]swep\w*$', lambda g: 'Sweep'), (r'^(tranb|transf)$', lambda g: 'Transform'), (r'^fta(f|b)$', lambda g: f'Finishing move, {SIDE[g[0]]}'),
    (r'^atg(f|b)$', lambda g: f'Attack on the ground, {SIDE[g[0]]}'), (r'^pwrup\d$', lambda g: 'Power up'), (r'^rotate$', lambda g: 'Turn'),
    (r'^still\d$', lambda g: 'Stand still'), (r'^(dblhand|moshand|melhand|rnghand|spchand|sawhand|mlhand2|rghand2)$', lambda g: 'Hand pose'),
    (r'^(melshth|rngshth|mlshth2|rgshth2)$', lambda g: 'Sheathe'), (r'^(waxbost|waxcon)$', lambda g: 'Axe power'),
    (r'^wcham(\d)(l|r)$', lambda g: f'Aim {g[0]}, {SIDE[g[1]]}'), (r'^rngat$|^wrngat$', lambda g: 'Ranged attack')]



WEAPON_KIND = {'AXE': 'm', 'KATANA': 'm', 'PSWORD': 'm', 'LKNIFE': 'm', 'RKNIFE': 'm', 'MHOOK': 'm', 'CAIN': 'm', 'CHANSAW': 'saw',
               'DBSHOT': 's', 'MOSSL': 's', 'RIOTSHT': 's', 'ZSHTGUN': 's', 'LEAGLE': 'p', 'REAGLE': 'p', 'HEVYPST': 'p', 'MPISTOL': 'p',
               'M16': 'r', 'FAMAS': 'r', 'RIFLE': 'r', 'CROSSBW': 'r', 'RCKTLNC': 'r', 'FLMTHRW': 'r', 'ZFLAME': 'r', 'MP5': 'rr', 'UZI': 'rr'}


def move_kind(name):
    ""
    n = name.strip()
    if n.startswith('saw'):
        return 'saw'
    m = (re.match(r'^(?:firs[lr]|draw|wdraw|she|stndg\d|dive[lr])(rr|m|p|r|s)', n) or re.match(r'^(?:run|walk)w(m|p|r|s)$', n))
    if m:
        return m.group(1)
    if re.match(r'^(attk|wattk|[hlm]swep|waxbost|waxcon|melhand|melshth)', n):
        return 'm'
    if re.match(r'^(fir|w?rel|wreload|wrload|wrrelod|chaim|wcham|rngat|wrngat|runp|walkp)', n):
        return 'gun'
    return ''


def move_title(name):
    ""
    n = name.strip()
    for pat, fn in MOVE_WORDS:
        m = re.match(pat, n)
        if m:
            try:
                t = re.sub(r'\s+', ' ', fn([x if x is not None else None for x in m.groups()])).strip()
            except (KeyError, TypeError, IndexError):
                continue
            return f'{t} ({n})'
    return n


def export_move(folder, ident, idx, model):
    ""


    _rel, d, b, tree = _actor_ident(folder, ident)
    _m, akc, aka = actor_parts(b, tree, d)
    S = read_akc(_text(b, tree, akc)); A = read_aka(_text(b, tree, aka))
    name = list(A['anims'])[idx]; a = A['anims'][name]
    L = [[[s['ldt'][r + 4 * c] if c < 3 else s['ldt'][12 + r] for c in range(4)] for r in range(3)] + [[0, 0, 0, 1]] for s in S]
    R0 = _inv(_worlds(S)[0])
    c, sc = model['skel']['centre'], model['skel']['size']
    Y = [[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]]
    N = _mm(Y, [[1 / sc, 0, 0, -c[0] / sc], [0, 1 / sc, 0, -c[1] / sc], [0, 0, 1 / sc, -c[2] / sc], [0, 0, 0, 1]])
    Ni = [[sc, 0, 0, c[0]], [0, sc, 0, c[1]], [0, 0, sc, c[2]], [0, 0, 0, 1]]
    Ni = _mm(Ni, [[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]])
    I12 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]
    out = bytearray(); n = a['len'] + 1
    for f in range(n):
        Q, P = pose_at(A, name, f)
        W = _worlds(S, Q, P)
        out += struct.pack('<12f', *I12)
        for i in range(len(S)):
            D = _mm(N, _mm(_mm(R0, _mm(W[i], L[i])), Ni))
            out += struct.pack('<12f', *(D[0] + D[1] + D[2]))
    return {'name': name, 'frames': n, 'joints': len(S) + 1, 'fps': a['rate']}, bytes(out)








WEAPON_HAND = 'rhandR'
WEAPON_SKIP = {'BOLT', 'BULLET', 'RCKTSHL'}
_WEAPONS = {}


IDENT16 = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def bind_pose(meshes, S):
    ""



    W = _worlds(S)
    R0 = _inv(W[0]) if W else None
    M = {}
    for i, sb in enumerate(S):
        d = sb['ldt']
        L = [[d[r + 4 * c] if c < 3 else d[12 + r] for c in range(4)] for r in range(3)] + [[0, 0, 0, 1]]
        M[i + 1] = _mm(R0, _mm(W[i], L))
    for m in meshes:
        tris = []
        for ti, (corner, mi) in enumerate(m['tris']):
            sk = m['skin'][ti] if ti < len(m.get('skin', [])) else None
            T = M.get(sk[0][0]) if sk and sk[0] else None
            if T:
                corner = [(tuple(sum(T[r][k] * h[k] for k in range(3)) + T[r][3] for r in range(3)), uv) for h, uv in corner]
            tris.append((corner, mi))
        m['tris'] = tris
    return meshes


def split_ident(ident):
    ""
    base, _d, w = ident.partition('.')
    return (base, w.upper()) if w and re.match(r'^[A-Z0-9_]{1,16}$', w.upper()) else (ident, None)


def weapons(folder):
    ""
    if folder not in _WEAPONS:
        W = {}
        for dp, _dn, fn in os.walk(folder):
            for f in sorted(fn):
                if not f.upper().endswith('.JAM'):
                    continue
                p = os.path.join(dp, f); rel = os.path.relpath(p, folder).replace(os.sep, '/')
                for q in jam_paths(p):
                    s = q.split('/')
                    if len(s) == 3 and s[0].upper() == 'WEAPONS' and s[2].upper().endswith('.AGG') and s[1].upper() not in WEAPON_SKIP:
                        W.setdefault(s[1].upper(), rel)
        _WEAPONS[folder] = W
    return _WEAPONS[folder]


def weapon_grip(wb, wt, d):
    ""


    ak = next((p for p in sorted(wt) if p.startswith(d + '/') and p.upper().endswith('.AKA')), None)
    if ak:
        try:
            A = read_aka(_text(wb, wt, ak))
            if A['anims']:
                Q, Pp = pose_at(A, next(iter(A['anims'])), 0)
                q, p = Q.get(0, [0.0, 0.0, 0.0, 1.0]), Pp.get(0, [0.0, 0.0, 0.0])
                R = _q2m(q)
                return [R[r] + [sum(R[r][k] * p[k] for k in range(3))] for r in range(3)] + [[0, 0, 0, 1]]
        except (ValueError, KeyError, IndexError):
            pass
    return [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


def weapon_meshes(folder, name, hand_ldt, joint):
    ""

    rel = weapons(folder).get(name)
    if not rel:
        raise ValueError(f'no Hunter weapon {name}')
    wb = open(os.path.join(folder, rel), 'rb').read(); wt = jam_tree(wb); d = 'WEAPONS/' + name
    agg = sorted(p for p in wt if p.startswith(d + '/') and p.upper().endswith('.AGG'))
    L = [[hand_ldt[r + 4 * c] if c < 3 else hand_ldt[12 + r] for c in range(4)] for r in range(3)] + [[0, 0, 0, 1]]
    Li = _mm(_inv(L), weapon_grip(wb, wt, d))
    mat_tex, mat_look = {}, {}
    for p in sorted(q for q in wt if q.startswith(d + '/') and q.upper().endswith('.AGM')):
        for k, v in read_agm(_text(wb, wt, p), mat_look).items():
            mat_tex.setdefault(k, v)
    out = []
    for p in agg:
        for m in read_agg(_text(wb, wt, p)):
            tris = []
            for corner, mi in m['tris']:
                tris.append(([(tuple(sum(Li[r][k] * h[k] for k in range(3)) + Li[r][3] for r in range(3)), uv) for h, uv in corner], mi))
            m['tris'] = tris; m['skin'] = [([joint], [1.0, 1.0, 1.0]) for _t in tris]
            m['src'] = (wb, wt, d + '/', mat_tex, mat_look)
            out.append(m)
    return out


def title(rel, path):
    if path.endswith('/' + ACTOR):
        path = path[:-len(ACTOR) - 1]
        base = path.split('/')[-1].lower() + ' - whole'
        where = os.path.splitext(os.path.basename(rel))[0].lower()
        return base if where in ('kernel',) else f'{base} ({where})'
    base = os.path.splitext(path.split('/')[-1])[0].lower()
    where = os.path.splitext(os.path.basename(rel))[0].lower()
    return base if where in ('kernel',) else f'{base} ({where})'



def blocks(t, key):
    ""
    out = []
    pat = key if '\\' in key or '(' in key else re.escape(key) + r'(?!\[)'
    for m in re.finditer(r'(?m)^\s*' + pat + r'(?!\w)[^\n{]*\n\s*\{', t):
        i, depth = m.end(), 1
        while i < len(t) and depth:
            c = t[i]
            depth += c == '{'; depth -= c == '}'; i += 1
        out.append((m.group(0), t[m.end():i - 1]))
    return out


def nums(s):
    return [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?(?:e[-+]?\d+)?', s)]


VF = {'Pos3D': 3, 'Normal': 3, 'DiffuseColor': 4}


def read_agg(t):
    ""
    t = re.sub(r'//[^\r\n]*', '', t).replace('\r', '')
    meshes = []
    mi = re.search(r'(?m)^Mesh(?:\[\d+\])?\s*$', t)
    shared = t[:mi.start()] if mi else ''
    for head, body in blocks(t, 'Mesh'):
        if shared and not blocks(body, 'VertexArray'):
            body = shared + body
        nm = re.search(r'"([^"]*)"', head)
        mats = []
        ma = blocks(body, r'MatAssignment(?:\[\d+\])')
        if ma:
            mats = re.findall(r'"([^"]*)"', ma[0][1])
        arrays, weights = [], []
        for _h, va in blocks(body, 'VertexArray'):
            vf = re.search(r'VertexFormat \{([^}]*)\}', va)
            if not vf:
                continue
            toks = vf.group(1).split()
            lay, k, uv_at, bw_at = [], 0, None, None
            i = 0
            while i < len(toks):
                tk = toks[i]
                if tk in VF:
                    lay.append((tk, k, VF[tk])); k += VF[tk]; i += 1
                elif tk in ('BlendWeight', 'TxtCoord'):
                    n = int(toks[i + 1]) if i + 1 < len(toks) and toks[i + 1].isdigit() else 1
                    w = n * (2 if tk == 'TxtCoord' else 1)
                    if tk == 'TxtCoord' and n and uv_at is None:
                        uv_at = k
                    if tk == 'BlendWeight' and n:
                        bw_at = k
                    k += w; i += 2
                else:
                    raise ValueError(f'vertex format word {tk!r} not known')
            vb = blocks(va, r'Vertex(?:\[\d+\])?')
            vals = nums(vb[0][1]) if vb else []
            vs, ws = [], []
            for j in range(0, len(vals) - k + 1, k):
                v = vals[j:j + k]
                vs.append((tuple(v[0:3]), (v[uv_at], v[uv_at + 1]) if uv_at is not None else (0.0, 0.0)))
                ws.append(v[bw_at] if bw_at is not None else 1.0)
            arrays.append(vs); weights.append(ws)
        idx_arrays = []
        for _h, ia in blocks(body, 'IndexArray'):
            ib = blocks(ia, r'Index(?:\[\d+\])?')
            idx_arrays.append([int(x) for x in nums(ib[-1][1])] if ib else [])
        tris, skin = [], []
        for _h, mc in blocks(body, 'MeshComponent'):
            pt = [int(a) for a, _s in sorted(re.findall(r'PosTransform (\d+) (\d+)', mc), key=lambda x: int(x[1]))]
            mat = re.search(r'MatAssignment (\d+)', mc)
            vg = re.search(r'VertexGroup (\d+) (\d+) (\d+)', mc)
            if not vg:
                continue
            arr, vstart, vcount = (int(x) for x in vg.groups())
            for kind, a, s, c in re.findall(r'(ZeroBasedIndexedTriangleGroup|IndexedTriangleGroup) (\d+) (\d+) (\d+)', mc):
                ids = idx_arrays[int(a)][int(s):int(s) + int(c)] if int(a) < len(idx_arrays) else []
                base = 0 if kind.startswith('ZeroBased') else vstart
                V = arrays[arr] if arr < len(arrays) else []
                for j in range(0, len(ids) - 2, 3):
                    tri = [base + ids[j + q] for q in range(3)]
                    if all(0 <= x < len(V) for x in tri):
                        tris.append(([V[x] for x in tri], int(mat.group(1)) if mat else 0))
                        Wt = weights[arr] if arr < len(weights) else []
                        skin.append((pt, [Wt[x] if x < len(Wt) else 1.0 for x in tri]))
        meshes.append({'name': nm.group(1) if nm else '', 'mats': mats, 'tris': tris, 'skin': skin})
    return meshes


def read_agm(t, looks=None):
    ""




    t = re.sub(r'//[^\r\n]*', '', t).replace('\r', '')
    st = blocks(t, r'StagedShaderTexture(?:\[\d+\])')
    texnames = [q if q else None for q in re.findall(r'"([^"]*)"|\bDefault\b', st[0][1])] if st else []
    out = {}
    for head, body in blocks(t, 'Material'):
        nm = re.search(r'"([^"]*)"', head)
        if not nm:
            continue
        k = re.search(r'SimpleTextureShader (\d+)', body) or re.search(r'Shader "[^"]*" \d+ \d+ (\d+) \d+', body)
        if k and int(k.group(1)) < len(texnames) and texnames[int(k.group(1))]:
            out[nm.group(1)] = texnames[int(k.group(1))]
        if looks is not None:
            L = {}
            bl = re.search(r'\bBlend (\w+)', body)
            if bl and bl.group(1) == 'BlendAlpha':
                L['see'] = 'xlu'
            elif bl and bl.group(1) == 'Add':
                L['see'] = 'add'
            dc = re.search(r'DiffuseColor (\d+) (\d+) (\d+) (\d+)', body)
            if dc:
                L['dif'] = [round(int(v) / 255, 4) for v in dc.groups()]
            looks.setdefault(nm.group(1), L)
    return out


def read_tpl(b):
    ""
    if b[:4] != b'\x00\x20\xaf\x30':
        return None
    n, to = struct.unpack('>II', b[4:12])
    if not n:
        return None
    io, po = struct.unpack('>II', b[to:to + 8])
    h, w, fmt, do = struct.unpack('>HHII', b[io:io + 12])
    pal, pfmt = b'', 2
    if po:
        cnt, _u, pfmt, pd = struct.unpack('>HBxII', b[po:po + 12])
        pal = b[pd:pd + 2 * cnt]
    return {'w': w, 'h': h, 'fmt': fmt, 'data': b[do:], 'pal': pal, 'pfmt': pfmt}


def read_tga(b):
    ""
    if len(b) < 18:
        return None
    idl, cmt, it = b[0], b[1], b[2]
    w, h, bpp, desc = struct.unpack('<HHBB', b[12:18])
    if cmt or it not in (2, 3, 10, 11) or not w or not h or bpp not in (8, 16, 24, 32) or (it in (3, 11)) != (bpp == 8):
        return None
    n, px, p = w * h, bytearray(), 18 + idl
    step = bpp // 8

    def one(q):
        if step == 1:
            return bytes((b[q], b[q], b[q], 255))
        if step == 2:
            v = b[q] | b[q + 1] << 8
            return bytes((((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31, 255))
        return bytes((b[q + 2], b[q + 1], b[q], b[q + 3] if step == 4 else 255))
    if it in (2, 3):
        if p + n * step > len(b):
            return None
        for i in range(n):
            px += one(p + i * step)
    else:
        while len(px) < 4 * n:
            if p >= len(b):
                return None
            c = b[p]; p += 1; k = (c & 127) + 1
            if c & 128:
                if p + step > len(b):
                    return None
                px += one(p) * k; p += step
            else:
                if p + k * step > len(b):
                    return None
                for i in range(k):
                    px += one(p + i * step)
                p += k * step
        del px[4 * n:]
    if not desc & 0x20:
        r = 4 * w
        px = b''.join(bytes(px[y * r:(y + 1) * r]) for y in range(h - 1, -1, -1))
    return w, h, bytes(px)


def extract(folder, ident, out, log=print):
    import capmodel, discmodel, gxtex
    base_id, wpn = split_ident(ident)
    hit = next(((rel, p) for i, rel, p in models(folder) if i == base_id), None)
    if not hit:
        raise ValueError(f'no Hunter model {ident}')
    rel, path = hit
    b = open(os.path.join(folder, rel), 'rb').read()
    tree = jam_tree(b)
    get = lambda p: b[tree[p][0]:tree[p][0] + tree[p][1]].split(b'\0')[0] if p in tree else None
    whole = path.endswith('/' + ACTOR)
    if whole:
        mpaths, akc, _aka = actor_parts(b, tree, path[:-len(ACTOR) - 1])
        meshes = [m for mp in mpaths for m in read_agg(get(mp).decode('latin-1'))]
        S = read_akc(_text(b, tree, akc)) if akc else []
        nbones = len(S)
        path0 = mpaths[0] if mpaths else path
        if wpn:
            hi = next((k for k, s in enumerate(S) if s['name'] == WEAPON_HAND), None)
            if hi is None:
                raise ValueError(f'{path}: no {WEAPON_HAND} bone for a weapon')
            meshes += weapon_meshes(folder, wpn, S[hi]['ldt'], hi + 1)
    else:
        meshes = read_agg(get(path).decode('latin-1'))
        path0 = path
        akc = path[:-4] + '.AKC'
        if akc in tree:
            Sk = read_akc(_text(b, tree, akc))
            if Sk and all(sb['ldt'] == IDENT16 for sb in Sk):
                meshes = bind_pose(meshes, Sk)
    folder_of = path0.rsplit('/', 1)[0] + '/' if '/' in path0 else ''
    mat_tex, mat_look = {}, {}
    for p in sorted(tree, key=lambda q: q != path0[:-4] + '.AGM'):
        if p.upper().endswith('.AGM') and p.rsplit('/', 1)[0] + '/' == folder_of:
            for k, v in read_agm(get(p).decode('latin-1'), mat_look).items():
                mat_tex.setdefault(k, v)
    kernel = None

    def tpl_bytes(name, ext='.TPL', src=None):
        nonlocal kernel
        f = name.upper() + ext
        sb, st, sf_ = (src[0], src[1], src[2]) if src else (b, tree, folder_of)
        for p in [sf_ + f] + [q for q in st if q.split('/')[-1] == f]:
            if p in st:
                return sb[st[p][0]:st[p][0] + st[p][1]]
        if kernel is None:
            kp = next((os.path.join(dp, x) for dp, _d, fn in os.walk(folder) for x in fn if x.upper() == 'KERNEL.JAM'), None)
            kb = open(kp, 'rb').read() if kp else b''
            kernel = (kb, jam_tree(kb))
        kb, kt = kernel
        p = next((q for q in kt if q.split('/')[-1] == f), None)
        return kb[kt[p][0]:kt[p][0] + kt[p][1]] if p else None
    os.makedirs(out, exist_ok=True)
    tex_id, keys, surfaces = {}, {}, []
    for mesh in meshes:
        by_mat = {}
        for ti, (corner, mi) in enumerate(mesh['tris']):
            by_mat.setdefault(mi, []).append((corner, mesh['skin'][ti] if whole and ti < len(mesh.get('skin', [])) else None))
        src = mesh.get('src')
        for mi, tris in by_mat.items():
            mname = mesh['mats'][mi] if mi < len(mesh['mats']) else ''
            tname = (src[3] if src else mat_tex).get(mname, mname)
            if tname not in tex_id:
                tex_id[tname] = None
                tb = tpl_bytes(tname, src=src) if tname else None
                x = read_tpl(tb) if tb else None
                if not x and tname:
                    tg = tpl_bytes(tname, '.TGA', src)
                    g = read_tga(tg) if tg else None
                    if g:
                        tid = f'{len(tex_id):08x}'
                        discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), g[0], g[1], g[2])
                        tex_id[tname] = tid
                if x:
                    tid = f'{len(tex_id):08x}'
                    try:
                        px = gxtex.decode_rgba(x['data'], x['w'], x['h'], x['fmt'], x['pal'], x['pfmt'])
                        discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), x['w'], x['h'], px)
                        raw = x['data'][:gxtex.tex_bytes(x['w'], x['h'], x['fmt'])]
                        keys[tid] = {'w': x['w'], 'h': x['h'], 'fmt': x['fmt'], 'tex': f'{gxtex.xxh64(raw):016x}',
                                     'tlut': f'{gxtex.tlut_hash(raw, x["fmt"], x["pal"]):016x}' if x['fmt'] in (8, 9, 10) else '0' * 16}
                        tex_id[tname] = tid
                    except (ValueError, KeyError, IndexError):
                        pass
            tid = tex_id[tname]
            L = (src[4] if src else mat_look).get(mname, {})
            sf = None
            for corner, sk in tris:
                if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                    sf = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}; surfaces.append(sf)
                    if L.get('see'):
                        sf['see'] = L['see']
                    if not tid and L.get('dif'):
                        sf['dif'] = L['dif']
                    if whole:
                        sf['sj'], sf['sw'] = [], []
                if whole:
                    bones = [x if 0 <= x <= nbones else 0 for x in (sk[0] if sk else [0])]
                    for w in (sk[1] if sk else [1.0, 1.0, 1.0]):
                        ww = [w, 1 - w] if len(bones) > 1 else [1.0]
                        sf['sj'] += (bones[:2] + [0, 0, 0])[:4]; sf['sw'] += [round(x, 4) for x in (ww + [0, 0, 0])[:4]]
                p = [c[0] for c in corner]
                u = [p[1][i] - p[0][i] for i in range(3)]; w = [p[2][i] - p[0][i] for i in range(3)]
                nv = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
                ln = math.sqrt(sum(a * a for a in nv)) or 1
                for pos, uv in corner:
                    sf['indices'].append(len(sf['positions']) // 3)
                    sf['positions'] += [float(v) for v in pos]; sf['uvs'] += [float(uv[0]), float(uv[1])]
                    sf['normals'] += [round(a / ln, 4) for a in nv]
    if not surfaces:
        raise ValueError(f'{rel} {path}: no triangles read')
    allp = [v for s in surfaces for v in s['positions']]
    lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:

        P = s['positions']; s['positions'] = [round(v, 5) for i in range(0, len(P), 3)
                                              for v in ((P[i] - c[0]) / sc, (P[i + 2] - c[2]) / sc, -(P[i + 1] - c[1]) / sc)]
        N = s['normals']; s['normals'] = [v for i in range(0, len(N), 3) for v in (N[i], N[i + 2], -N[i + 1])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
    res = {'name': title(rel, path) + (f' with {wpn.lower()}' if wpn else ''), 'id': ident, 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV,
           'from': "the player's own disc (tools/hunterjam.py, Hunter's JAM archives)"}
    if whole:
        res['skel'] = {'joints': nbones + 1, 'centre': c, 'size': sc, 'kind': 'hvs'}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'hunterjam: {res["name"]}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def group(rel, path):
    ""

    top = path.split('/')[0].upper()
    return {'HUNTERS': 'Hunters', 'MONSTERS': 'Monsters', 'SCENES': 'Levels', 'WEAPONS': 'Weapons and items',
            'KEYS': 'Weapons and items', 'CONBALL': 'Weapons and items'}.get(top, 'Small parts')


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, rel, p in models(a[1]):
            if g in (rel + p).lower():
                print(f'  {i}  {rel:22} {p}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
