#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""
















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
CSIZE = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4}
CFMT = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'f'}


class Dat:
    def __init__(self, b):
        self.b = b
        fs, self.ds, rc, nroot, nref = struct.unpack('>5I', b[:20])
        if fs != len(b) or 0x20 + self.ds > len(b):
            raise ValueError('not a HAL DAT file')
        o = 0x20 + self.ds + rc * 4
        self.rel = set(struct.unpack(f'>{rc}I', b[0x20 + self.ds:o]))
        st = o + (nroot + nref) * 8
        self.roots = []
        for i in range(nroot):
            a, s = struct.unpack('>II', b[o + 8 * i:o + 8 * i + 8])
            e = b.index(b'\0', st + s)
            self.roots.append((b[st + s:e].decode('latin-1'), a))

    def u32(self, o):
        return struct.unpack('>I', self.b[0x20 + o:0x24 + o])[0]

    def u16(self, o):
        return struct.unpack('>H', self.b[0x20 + o:0x22 + o])[0]

    def f(self, o, n=1):
        return struct.unpack(f'>{n}f', self.b[0x20 + o:0x20 + o + 4 * n])

    def at(self, o, n):
        return self.b[0x20 + o:0x20 + o + n]


def model_roots(dat):
    return [(n, a) for n, a in dat.roots if n.endswith('_joint') and 'anim' not in n.lower() and 'matanim' not in n.lower()]


def ptr(dat, o):
    ""
    return dat.u32(o) if o in dat.rel else None


def model_sources(dat):
    ""



    out = [(n, [a]) for n, a in model_roots(dat)]
    for n, a in dat.roots:
        trees = []
        try:
            if n == 'map_head':
                arr, cnt = ptr(dat, a + 8), dat.u32(a + 12)
                if arr is not None and 0 < cnt < 4096:
                    trees = [j for j in (ptr(dat, arr + 0x34 * k) for k in range(cnt)) if j]
            elif n.endswith(('_scene_data', '_scene_models')):
                arr = ptr(dat, a) if n.endswith('_scene_data') else a
                k = 0
                while arr is not None and k < 1024:
                    ms = ptr(dat, arr + 4 * k)
                    if not ms:
                        break
                    j = ptr(dat, ms)
                    if j:
                        trees.append(j)
                    k += 1
        except (struct.error, IndexError):
            trees = []
        if n == 'itPublicData':
            out += item_sources(dat, a)
        if n.startswith('eff') and n.endswith('DataTable'):
            out += effect_sources(dat, a)
        if trees:
            out.append((n, trees))
            if n == 'map_head' and 'coll_data' in dict(dat.roots):
                out.append(('map_head_all', trees))
    return out


def item_sources(dat, a):
    ""



    out = []
    for k in (1, 2, 3):
        t = ptr(dat, a + 4 * k)
        for i in range(256) if t is not None else ():
            rec = ptr(dat, t + 4 * i)
            if rec is None:
                break
            md = ptr(dat, rec + 0x10)
            j = ptr(dat, md) if md is not None else None
            if j and has_mesh(dat, j):
                out.append((f'item{k}_{i}', [j]))
    return out


def effect_sources(dat, a):
    ""




    tg = [dat.u32(o) for o in dat.rel if a <= o < a + 0x1000 and dat.u32(o) > a]
    end = min(tg) if tg else a + 0x100
    out = []
    for k in range(min(256, max(0, (end - a - 8) // 0x14))):
        j = ptr(dat, a + 8 + 0x14 * k + 4)
        try:
            if j and has_mesh(dat, j):
                out.append((f'effect{k}', [j]))
        except (struct.error, IndexError):
            continue
    return out


def coll_box(dat):
    ""
    a = dict(dat.roots).get('coll_data')
    vp = ptr(dat, a) if a is not None else None
    if vp is None:
        return None
    n = dat.u32(a + 4)
    if not 0 < n < 100000:
        return None
    V = [dat.f(vp + 8 * i, 2) for i in range(n)]
    return (min(v[0] for v in V), max(v[0] for v in V), min(v[1] for v in V), max(v[1] for v in V))


def playfield(dat, trees, I):
    ""




    box = coll_box(dat)
    if not box:
        return trees, set()
    w = max(box[1] - box[0], box[3] - box[2]); x0, x1, y0, y1 = box[0] - 1.5 * w, box[1] + 1.5 * w, box[2] - 1.5 * w, box[3] + 1.5 * w



    inside = lambda P: P and min(p[0] for p in P) >= x0 and max(p[0] for p in P) <= x1 and min(p[1] for p in P) >= y0 \
        and max(p[1] for p in P) <= y1 and min(p[2] for p in P) >= -1.5 * w and max(p[2] for p in P) <= 1.5 * w
    keep, drop = [], set()
    for t in trees:
        pieces, world, alltris, per = [], {}, [], []
        walk(dat, t, I, pieces, set(), world)
        for M, _mo, po, _jo in pieces:
            tris = []
            try:
                read_pobj(dat, po, M, tris, NOPLACE, world)
            except (struct.error, IndexError):
                pass
            per.append((po, [c[0] for tri in tris for c in tri])); alltris += tris
        if inside([c[0] for tri in alltris for c in tri]):
            keep.append(t)
            continue
        near = {po for po, P in per if inside(P)}
        if near:
            keep.append(t); drop |= {po for po, P in per if po not in near}
    return (keep, drop) if keep else (trees, set())


def is_dat(path):
    try:
        with open(path, 'rb') as fh:
            h = fh.read(4)
        return len(h) == 4 and int.from_bytes(h, 'big') == os.path.getsize(path)
    except OSError:
        return False


def models(folder):
    out = []
    for dp, _dn, fn in os.walk(folder):
        for f in sorted(fn):
            if not f.lower().endswith(('.dat', '.usd')):
                continue
            p = os.path.join(dp, f)
            if not is_dat(p):
                continue
            try:
                d = Dat(open(p, 'rb').read())
            except (ValueError, struct.error):
                continue
            rel = os.path.relpath(p, folder).replace(os.sep, '/')
            dat_twin = f.lower().endswith('.usd') and os.path.exists(p[:-4] + '.dat')
            for n, trees in model_sources(d):
                if dat_twin and n in twin_roots(p[:-4] + '.dat'):
                    continue
                if not any(has_mesh(d, a) for a in trees):
                    continue
                out.append(('hal_' + hashlib.sha1(f'{rel}|{n}'.encode()).hexdigest()[:12], rel, n))
    return out


def twin_roots(path):
    try:
        return {n for n, _t in model_sources(Dat(open(path, 'rb').read()))}
    except (OSError, ValueError, struct.error):
        return set()


def has_mesh(dat, jo, seen=None):
    ""

    seen = set() if seen is None else seen
    try:
        while jo and jo not in seen:
            seen.add(jo)
            flags, child, nxt, dobj = struct.unpack('>IIII', dat.at(jo + 4, 16))
            d = dobj if not (flags & 0x4000) else 0
            while d:
                _c, dn, _m, pobj = struct.unpack('>IIII', dat.at(d, 16))
                po = pobj
                while po:
                    if dat.u16(po + 0x0E) and dat.u32(po + 0x10) and dat.b[0x20 + dat.u32(po + 0x10)] in (0x80, 0x90, 0x98, 0xA0):
                        return True
                    po = dat.u32(po + 4)
                d = dn
            if child and has_mesh(dat, child, seen):
                return True
            jo = nxt
    except struct.error:
        return False
    return False


FIGHTER = {'Boy': 'Male Wireframe', 'Girl': 'Female Wireframe', 'Captain': 'Captain Falcon', 'Clink': 'Young Link',
           'Crazyhand': 'Crazy Hand', 'Masterhand': 'Master Hand', 'Donkey': 'Donkey Kong', 'Drmario': 'Dr. Mario',
           'Emblem': 'Roy', 'Mars': 'Marth', 'Gamewatch': 'Mr. Game & Watch', 'Ganon': 'Ganondorf', 'Gkoopa': 'Giga Bowser',
           'Koopa': 'Bowser', 'Nana': 'Nana (Ice Climbers)', 'Popo': 'Popo (Ice Climbers)', 'Purin': 'Jigglypuff', 'Seak': 'Sheik'}
FCODE = {'Mr': 'Mario', 'Lg': 'Luigi', 'Ys': 'Yoshi', 'Dk': 'Donkey Kong', 'Lk': 'Link', 'Ss': 'Samus', 'Kb': 'Kirby',
         'Fx': 'Fox', 'Pk': 'Pikachu', 'Pr': 'Jigglypuff', 'Ca': 'Captain Falcon', 'Ns': 'Ness', 'Ic': 'Ice Climbers',
         'Kp': 'Bowser', 'Pe': 'Peach', 'Zd': 'Zelda', 'Sk': 'Sheik', 'Dr': 'Dr. Mario', 'Fc': 'Falco', 'Ms': 'Marth',
         'Mt': 'Mewtwo', 'Pc': 'Pichu', 'Gn': 'Ganondorf', 'Gw': 'Mr. Game & Watch', 'Cl': 'Young Link', 'Fe': 'Roy'}
COLOUR = {'Nr': '', 'Bu': 'blue', 'Gr': 'green', 'Re': 'red', 'Wh': 'white', 'Bk': 'black', 'Gy': 'grey', 'Ye': 'yellow',
          'Or': 'orange', 'Pi': 'pink', 'La': 'lavender', 'Aq': 'aqua', 'Bl': 'black'}
STAGE = {'NBa': 'Battlefield', 'NLa': 'Final Destination', 'Ps': 'Pokémon Stadium', 'Cs': "Princess Peach's Castle",
         'St': "Yoshi's Story", 'Iz': 'Fountain of Dreams', 'Rc': 'Rainbow Cruise', 'Mc': 'Mute City', 'Bb': 'Big Blue',
         'Fs': 'Fourside', 'Ot': 'Onett', 'Ve': 'Venom', 'Cn': 'Corneria', 'Gb': 'Great Bay', 'Gr': 'Green Greens',
         'Sh': 'Hyrule Temple', 'Pu': 'Poké Floats', 'Im': 'Icicle Mountain', 'Hr': 'Home-Run Contest', 'Yt': "Yoshi's Island",
         'Ps1': 'Pokémon Stadium (fire)', 'Ps2': 'Pokémon Stadium (grass)', 'Ps3': 'Pokémon Stadium (rock)',
         'Ps4': 'Pokémon Stadium (water)',


         'Fz': 'Flat Zone', 'Gd': 'Jungle Japes', 'He': 'All-Star rest area', 'I1': 'Mushroom Kingdom', 'I2': 'Mushroom Kingdom II',
         'Kg': 'Kongo Jungle', 'Kr': 'Brinstar Depths', 'Ze': 'Brinstar', 'Ok': 'Kongo Jungle (N64)', 'Op': 'Dream Land (N64)',
         'Oy': "Yoshi's Island (N64)", 'NBr': 'F-Zero Grand Prix (Adventure)', 'NFg': 'Trophy Tussle', 'NKr': 'Mushroom Kingdom (Adventure)',
         'NSr': 'Underground Maze (Adventure)', 'NZr': 'Escape from Zebes (Adventure)'}




ITEMS = {1: ['Capsule', 'Crate', 'Barrel', 'Egg', 'Party Ball', 'Barrel Cannon', 'Bob-omb', 'Mr. Saturn', 'Heart Container',
             'Maxim Tomato', 'Starman', 'Home-Run Bat', 'Beam Sword', 'Parasol', 'Green Shell', 'Red Shell', 'Ray Gun',
             'Freezie', None, 'Motion-Sensor Bomb', 'Flipper', 'Super Scope', 'Star Rod', "Lip's Stick", 'Fan', 'Fire Flower',
             'Super Mushroom', 'Poison Mushroom', 'Hammer', 'Warp Star', 'Screw Attack', 'Bunny Hood', 'Metal Box',
             'Cloaking Device', 'Poke Ball'],
         3: ['Goldeen', 'Chikorita', 'Snorlax', 'Blastoise', 'Weezing', 'Charizard', 'Moltres', 'Zapdos', 'Articuno',
             'Wobbuffet', 'Scizor', 'Unown', 'Entei', 'Raikou', 'Suicune', 'Bellossom', 'Electrode', 'Lugia', 'Ho-Oh',
             'Ditto', 'Clefairy', 'Togepi', 'Mew', 'Celebi', 'Staryu', 'Chansey', 'Porygon2', 'Cyndaquil', 'Marill',
             'Venusaur']}


def title(rel, root):
    ""

    base = os.path.splitext(os.path.basename(rel))[0]
    m = re.fullmatch(r'item(\d)_(\d+)', root)
    if m:
        k, i = int(m.group(1)), int(m.group(2)); L = ITEMS.get(k, [])
        return L[i] if i < len(L) and L[i] else f'Item {k}-{i}'
    m = re.fullmatch(r'effect(\d+)', root)
    if m:
        e = re.fullmatch(r'Ef(Kb)?([A-Z][a-z])(Data)?', base)
        who = ('Kirby as ' + FCODE.get(e.group(2), e.group(2)) if e.group(1) and e.group(2) != 'Da' and not e.group(3) else
               {'Co': 'Shared', 'Fe': 'Roy', 'Mn': 'Menu'}.get(e.group(2), FCODE.get(e.group(2), e.group(2)))) if e else base
        return f'Effect: {who} {int(m.group(1)) + 1}'
    if root in ('map_head', 'map_head_all'):
        code = base[2:] if base.startswith('Gr') else base
        nm = STAGE.get(code) or (('Break the Targets - ' + FCODE[code[1:]]) if code.startswith('T') and code[1:] in FCODE else 'Stage ' + code)
        return nm + (' with background' if root == 'map_head_all' else '')
    for suf in ('_scene_data', '_scene_models'):
        if root.endswith(suf):
            return 'Scene ' + root[:-len(suf)].replace('Sc', '', 1) + ' (' + base + ')'
    n = root[:-len('_joint')] if root.endswith('_joint') else root
    if base.startswith('Ty'):
        t = n.replace('_TopN', '').replace('Model', '')
        t = t[3:] if t.startswith('Toy') else t
        return 'Trophy: ' + (t[:1].upper() + t[1:] if t else base[2:])
    if base.startswith('Pl') and n.startswith('Ply'):
        t = n[3:].replace('_Share', '').replace('_TopN', '')
        nm, _k, col = t.partition('5K')
        hat = re.fullmatch(r'Purin([A-Z][a-z])Hat', nm)
        if hat:
            return "Jigglypuff's hat - " + COLOUR.get(hat.group(1), hat.group(1))
        kb = re.fullmatch(r'Kirby([A-Z][a-z])([A-Z][a-z])?', nm)
        if kb:
            nm, col = "Kirby with " + FCODE.get(kb.group(1), kb.group(1)) + "'s power", kb.group(2) or col
        c = COLOUR.get(col, col.lower())
        return FIGHTER.get(nm, nm) + (' - ' + c if c else '')
    for p in ('Ply', 'Gr', 'It'):
        if n.startswith(p) and len(n) > len(p):
            n = n[len(p):]
    n = n.replace('_Share', '')
    if n.endswith('5K'):
        n = n[:-2]
    return n.replace('_', ' ').strip() or base


def srt(s, r, t):
    cx, sx, cy, sy, cz, sz = math.cos(r[0]), math.sin(r[0]), math.cos(r[1]), math.sin(r[1]), math.cos(r[2]), math.sin(r[2])
    R = [[cy * cz, sx * sy * cz - cx * sz, cx * sy * cz + sx * sz],
         [cy * sz, sx * sy * sz + cx * cz, cx * sy * sz - sx * cz],
         [-sy, sx * cy, cx * cy]]
    return [[R[i][0] * s[0], R[i][1] * s[1], R[i][2] * s[2], t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def read_attrs(dat, o):
    out = []
    while True:
        attr, typ, cnt, ct, frac, stride, ptr = struct.unpack('>IIIIBxHI', dat.at(o, 0x18)); o += 0x18
        if attr == 0xFF:
            return out
        out.append({'attr': attr, 'type': typ, 'cnt': cnt, 'ct': ct, 'frac': frac, 'stride': stride, 'ptr': ptr})


def comps(a):
    if a['attr'] == 9:
        return 3 if a['cnt'] == 1 else 2
    if a['attr'] == 10:
        return 3
    if 13 <= a['attr'] <= 20:
        return 2 if a['cnt'] == 1 else 1
    return 0


def value(dat, a, i):
    n = comps(a)
    if not n:
        return None
    size = CSIZE.get(a['ct'], 4)
    o = a['ptr'] + i * (a['stride'] or n * size)
    v = struct.unpack('>' + CFMT.get(a['ct'], 'f') * n, dat.at(o, n * size))
    sc = 1.0 if a['ct'] == 4 else 1.0 / (1 << a['frac'])
    return tuple(x * sc for x in v)


def inv_bind(dat, jo):
    p = dat.u32(jo + 0x38)
    if not p:
        return None
    m = dat.f(p, 12)
    return [list(m[0:4]), list(m[4:8]), list(m[8:12]), [0, 0, 0, 1]]


def envelopes(dat, o, world, pairs_out=None):
    ""


    out = []
    while True:
        ep = dat.u32(o); o += 4
        if not ep:
            return out
        pairs = []
        q = ep
        while True:
            jo = dat.u32(q)
            if not jo:
                break
            pairs.append((jo, dat.f(q + 4)[0])); q += 8
        if pairs_out is not None:
            pairs_out.append(pairs)
        if len(pairs) == 1:
            out.append(world.get(pairs[0][0]))
            continue
        acc = [[0.0] * 4 for _ in range(4)]
        for jo, w in pairs:
            W, B = world.get(jo), inv_bind(dat, jo)
            if W is None:
                continue
            m = mul(W, B) if B else W
            for r in range(4):
                for c in range(4):
                    acc[r][c] += w * m[r][c]
        acc[3] = [0, 0, 0, 1]
        out.append(acc)


def read_pobj(dat, o, M, tris, scale_uv, world=None, jo=None):
    ""
    world = world or {}
    while o:
        _cls, nxt, attr_ptr = struct.unpack('>III', dat.at(o, 12))
        flags, dlsize = struct.unpack('>HH', dat.at(o + 12, 4))
        dl = dat.u32(o + 0x10)
        attrs = read_attrs(dat, attr_ptr)
        kind = (flags >> 12) & 3
        wp = dat.u32(o + 0x14)
        epairs = []
        env = envelopes(dat, wp, world, epairs) if kind == 2 and wp else []
        PM = world.get(wp, M) if kind == 0 and wp else M
        PJ = [(wp if kind == 0 and wp and wp in world else jo, 1.0)]
        q, end = dl, dl + dlsize * 32
        while q < end:
            op = dat.b[0x20 + q]
            if op not in (0x80, 0x90, 0x98, 0xA0, 0xB8):
                break
            cnt = dat.u16(q + 1); q += 3
            verts = []
            for _ in range(cnt):
                v = {}
                for a in attrs:
                    if a['type'] == 1:
                        if a['attr'] == 0 or a['attr'] < 9:
                            v[a['attr']] = dat.b[0x20 + q]; q += 1
                        elif a['attr'] in (11, 12):
                            q += {0: 2, 1: 3, 2: 4, 3: 2, 4: 3, 5: 4}.get(a['ct'], 4)
                        else:
                            n = comps(a) or 1; sz = CSIZE.get(a['ct'], 4) * n; q += sz
                    elif a['type'] == 2:
                        v[a['attr']] = dat.b[0x20 + q]; q += 1
                    elif a['type'] == 3:
                        v[a['attr']] = dat.u16(q); q += 2
                verts.append(v)
            idx = []
            if op == 0x90:
                idx = [(j, j + 1, j + 2) for j in range(0, cnt - 2, 3)]
            elif op == 0x98:
                idx = [(j, j + 1, j + 2) if j % 2 == 0 else (j + 1, j, j + 2) for j in range(cnt - 2)]
            elif op == 0xA0:
                idx = [(0, j, j + 1) for j in range(1, cnt - 1)]
            elif op == 0x80:
                idx = [t for j in range(0, cnt - 3, 4) for t in ((j, j + 1, j + 2), (j, j + 2, j + 3))]
            pa = next((a for a in attrs if a['attr'] == 9), None)
            ta = next((a for a in attrs if a['attr'] == 13), None)
            for tri in idx:
                corner = []
                for j in tri:
                    p = value(dat, pa, verts[j].get(9, 0)) if pa else (0, 0, 0)
                    p = tuple(p) + (0,) * (3 - len(p))
                    T, sk = PM, PJ
                    if kind == 2:
                        e = verts[j].get(0, 0) // 3
                        T = env[e] if e < len(env) and env[e] is not None else None
                        sk = epairs[e] if e < len(epairs) else []
                    if T is not None:
                        p = tuple(T[r][0] * p[0] + T[r][1] * p[1] + T[r][2] * p[2] + T[r][3] for r in range(3))
                    uv = value(dat, ta, verts[j].get(13, 0)) if ta else (0, 0)
                    uv = (uv[0] * scale_uv[0] + scale_uv[2], (uv[1] if len(uv) > 1 else 0) * scale_uv[1] + scale_uv[3])
                    corner.append((p, uv, sk))
                tris.append(corner)
        o = nxt


def texture(dat, mobj):
    ""
    if not mobj:
        return None
    return tobj_texture(dat, dat.u32(mobj + 8))


def tobjs(dat, mobj):
    ""





    out, t, seen = [], dat.u32(mobj + 8) if mobj else 0, set()
    while t and t not in seen and len(out) < 4:
        seen.add(t)
        fl = dat.u32(t + 0x40)
        if fl & 0xF == 0 and fl & 0x10:
            out.append((t, (fl >> 16) & 0xF, dat.f(t + 0x44)[0], min(dat.u32(t + 0x34), 2), min(dat.u32(t + 0x38), 2)))
        t = dat.u32(t + 4)
    return out


def tobj_texture(dat, tobj):
    ""
    if not tobj:
        return None
    rep = (dat.b[0x20 + tobj + 0x3C] or 1, dat.b[0x20 + tobj + 0x3D] or 1)
    img, tl = dat.u32(tobj + 0x4C), dat.u32(tobj + 0x50)
    uvm = place(dat, tobj, rep)
    if not img:
        return None
    data, w, h, fmt = dat.u32(img), dat.u16(img + 4), dat.u16(img + 6), dat.u32(img + 8)
    pal, pfmt = b'', 2
    if tl:
        pfmt, n = dat.u32(tl + 4), dat.u16(tl + 0xC)
        pal = dat.at(dat.u32(tl), 2 * n)
    return (data, w, h, fmt, tl), {'data': dat.b[0x20 + data:], 'w': w, 'h': h, 'fmt': fmt, 'pal': pal, 'pfmt': pfmt, 'rep': rep, 'uvm': uvm}


LEVELS_WHOLE = True
RV = 6

NOPLACE = (1.0, 1.0, 0.0, 0.0)


def place(dat, tobj, rep):
    ""





    out = []
    for k in (0, 1):
        sc, tr = dat.f(tobj + 0x1C + 4 * k)[0], dat.f(tobj + 0x28 + 4 * k)[0]
        if not (abs(sc) > 1e-6 and math.isfinite(sc) and math.isfinite(tr)):
            sc, tr = 1.0, 0.0
        a = rep[k] / sc
        out.append((a, -tr * a))
    return (out[0][0], out[1][0], out[0][1], out[1][1])


def walk(dat, jo, parent, out, seen, world=None):
    while jo and jo not in seen:
        seen.add(jo)
        flags, child, nxt, dobj = struct.unpack('>IIII', dat.at(jo + 4, 16))
        r, s, t = dat.f(jo + 0x14, 3), dat.f(jo + 0x20, 3), dat.f(jo + 0x2C, 3)
        M = mul(parent, srt(s, r, t))
        if world is not None:
            world[jo] = M
        if not (flags & 0x4000):
            d = dobj
            while d:
                _c, dn, mobj, pobj = struct.unpack('>IIII', dat.at(d, 16))
                out.append((M, mobj, pobj, jo))
                d = dn
        if child:
            walk(dat, child, M, out, seen, world)
        jo = nxt


def skeleton(dat, jo, order, parent=None, info=None):
    ""

    while jo and jo not in order:
        order[jo] = len(order)
        if info is not None:
            info.append((jo, parent, dat.f(jo + 0x20, 3), dat.f(jo + 0x14, 3), dat.f(jo + 0x2C, 3)))
        child, nxt = dat.u32(jo + 8), dat.u32(jo + 12)
        if child:
            skeleton(dat, child, order, order[jo], info)
        jo = nxt








FIGHTER_LOOK = {'PlGw': {'slots': (0, 2, 3), 'flat': 0.06, 'colour': [0.03, 0.03, 0.035, 1.0]}}


def fighter_look(rel):
    m = re.match(r'(Pl[A-Z][a-z])', os.path.basename(rel))
    return FIGHTER_LOOK.get(m.group(1), {}) if m else {}


def detail_hidden(folder, rel, ndobj, far_out=None):
    ""











    m = re.match(r'(Pl[A-Z][a-z])', os.path.basename(rel))
    ff = m and os.path.join(folder, os.path.dirname(rel), m.group(1) + '.dat')
    if not ff or not os.path.isfile(ff):
        return set()
    try:
        d = Dat(open(ff, 'rb').read())
        ro = next((r for n, r in d.roots if n.startswith('ftData')), None)
        if ro is None or ro + 8 not in d.rel:
            return set()
        lk = d.u32(ro + 8)
        n, A = d.u32(lk), d.u32(lk + 4)
        if lk + 4 not in d.rel or not 0 < n < 64:
            return set()
        shown, named, near = set(), set(), set()
        only = fighter_look(rel).get('slots')
        for j in range(4):
            if A + 4 * j not in d.rel:
                continue
            L = d.u32(A + 4 * j)
            for e in range(n):
                ns, sp = d.u32(L + 8 * e), d.u32(L + 8 * e + 4)
                for st in range(min(ns, 64)):
                    c, bp = d.u32(sp + 8 * st), d.u32(sp + 8 * st + 4)
                    x = set(d.at(bp, min(c, 256)))
                    named |= x
                    if j == 0:
                        near |= x
                    if j == 0 and st == 0 and (e in only if only is not None else (e == 0 or ns < 3)):
                        shown |= x

    except (ValueError, IndexError, struct.error):
        return set()
    if not named or max(named) >= ndobj:
        return set()
    if far_out is not None:
        far_out |= named - near

    if only is not None:
        return set(range(ndobj)) - shown
    return named - shown


def part_swaps(folder, rel, ndobj):
    ""



    m = re.match(r'(Pl[A-Z][a-z])', os.path.basename(rel))
    ff = m and os.path.join(folder, os.path.dirname(rel), m.group(1) + '.dat')
    if not ff or not os.path.isfile(ff):
        return []
    try:
        d = Dat(open(ff, 'rb').read())
        ro = next((r for n, r in d.roots if n.startswith('ftData')), None)
        if ro is None or ro + 8 not in d.rel:
            return []
        lk = d.u32(ro + 8)
        n, A = d.u32(lk), d.u32(lk + 4)
        if lk + 4 not in d.rel or not 0 < n < 64 or A not in d.rel:
            return []
        only = fighter_look(rel).get('slots')
        L, out = d.u32(A), []
        for e in range(n):
            ns, sp = d.u32(L + 8 * e), d.u32(L + 8 * e + 4)
            if not 2 <= ns < 64:
                continue
            st = [sorted(set(d.at(d.u32(sp + 8 * k + 4), min(d.u32(sp + 8 * k), 256)))) for k in range(ns)]
            if any(x >= ndobj for S in st for x in S):
                return []
            if sum(1 for S in st if S) < 2:
                continue
            shown = 0 if (e in only if only is not None else (not e or ns <= 2)) else -1
            out.append({'slot': e, 'states': st, 'shown': shown})
        return out
    except (IndexError, struct.error, KeyError):
        return []


def extract(folder, ident, out, log=print):
    import capmodel, discmodel, gxtex
    every = ident.endswith('.all')
    base_id = ident[:-4] if every else ident
    hit = next(((rel, n) for i, rel, n in models(folder) if i == base_id), None)
    if not hit:
        raise ValueError(f'no HAL model {ident}')
    rel, root = hit
    dat = Dat(open(os.path.join(folder, rel), 'rb').read())
    trees = dict(model_sources(dat))[root]
    I = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
    if root == 'map_head' and 'coll_data' in dict(dat.roots):
        trees, far = playfield(dat, trees, I)
    else:
        far = set()
    pieces, world, seen = [], {}, set()
    for ro in trees:
        walk(dat, ro, I, pieces, seen, world)
    os.makedirs(out, exist_ok=True)
    texs, keys, surfaces = {}, {}, []
    smooth, corners = {}, []
    order = {}
    for ro in trees:
        skeleton(dat, ro, order)
    farc = set()
    hide = detail_hidden(folder, rel, len(pieces), farc) if len(trees) == 1 else set()
    def reg(tr):
        k, x = tr
        if k not in texs:
            tid = f'{len(texs):08x}'; texs[k] = tid
            try:
                px = gxtex.decode_rgba(x['data'], x['w'], x['h'], x['fmt'], x['pal'], x['pfmt'])
                discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), x['w'], x['h'], px)
                raw = x['data'][:gxtex.tex_bytes(x['w'], x['h'], x['fmt'])]
                keys[tid] = {'w': x['w'], 'h': x['h'], 'fmt': x['fmt'], 'tex': f'{gxtex.xxh64(raw):016x}',
                             'tlut': f'{gxtex.tlut_hash(raw, x["fmt"], x["pal"]):016x}' if x['fmt'] in (8, 9, 10) else '0' * 16}
            except (ValueError, KeyError, IndexError):
                texs[k] = None
        return texs[k]
    for k, (M, mobj, pobj, pj) in enumerate(pieces):
        if (k in hide and (not every or k in farc)) or pobj in far:
            continue
        tr = texture(dat, mobj)
        tid = reg(tr) if tr else None
        lay = []
        for t, op, bl, ws, wt in tobjs(dat, mobj):
            tx = tobj_texture(dat, t)
            if not tx:
                continue
            m0, mk = tr[1]['uvm'] if tr else NOPLACE, tx[1]['uvm']
            rs = [mk[0] / m0[0], mk[1] / m0[1]]
            lay.append({'t': reg(tx), 'op': op, 'b': round(bl, 3), 'w': [ws, wt], 'r': [round(r, 4) for r in rs],
                        'o': [round(mk[2] - rs[0] * m0[2], 4), round(mk[3] - rs[1] * m0[3], 4)]})
        tris = []
        read_pobj(dat, pobj, M, tris, tr[1]['uvm'] if tr else NOPLACE, world, pj)
        if not tris:
            continue
        sf = None
        for corner in tris:
            if corner[0][0] == corner[1][0] or corner[1][0] == corner[2][0] or corner[0][0] == corner[2][0]:
                continue

            if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                sf = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': [], 'sj': [], 'sw': []}; surfaces.append(sf)
                if k in hide:
                    sf['hid'] = 1
                if every:
                    sf['dobj'] = k
                if mobj:
                    sf['layers'] = lay
                    mat = dat.u32(mobj + 0xC)
                    if mat:
                        sf['dif'] = [round(b / 255, 3) for b in dat.at(mat + 4, 4)]
                    if dat.u32(mobj + 4) & 0x40000000:
                        sf['see'] = 'xlu'
            p = [c[0] for c in corner]
            u = [p[1][i] - p[0][i] for i in range(3)]; w = [p[2][i] - p[0][i] for i in range(3)]
            nv = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
            ln = math.sqrt(sum(a * a for a in nv)) or 1
            for pos, uv, sk in corner:
                ws = sorted(((order.get(a, 0), w) for a, w in sk if a in order), key=lambda x: -x[1])[:4] or [(0, 0.0)]
                tot = sum(w for _a, w in ws) or 1.0
                ws = (ws + [(0, 0.0)] * 4)[:4]
                sf['sj'] += [a for a, _w in ws]; sf['sw'] += [round(w / tot, 4) for _a, w in ws]
                sf['indices'].append(len(sf['positions']) // 3)
                sf['positions'] += [float(v) for v in pos]; sf['uvs'] += [float(uv[0]), float(uv[1])]; sf['normals'] += [round(a / ln, 4) for a in nv]
                kp = (round(pos[0], 4), round(pos[1], 4), round(pos[2], 4))
                acc = smooth.setdefault(kp, [0.0, 0.0, 0.0])
                acc[0] += nv[0]; acc[1] += nv[1]; acc[2] += nv[2]
                corners.append((sf, len(sf['normals']) - 3, kp))
    if not surfaces:
        raise ValueError(f'{rel} {root}: no triangles read')



    for sf, o, kp in corners:
        a = smooth[kp]; la = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
        f = sf['normals'][o:o + 3]
        if la > 1e-12 and (a[0] * f[0] + a[1] * f[1] + a[2] * f[2]) / la > 0.5:
            sf['normals'][o:o + 3] = [round(a[0] / la, 4), round(a[1] / la, 4), round(a[2] / la, 4)]
    look = fighter_look(rel) if hide else {}
    if look.get('flat'):
        zs = [v for s in surfaces for v in s['positions'][2::3]]; zc = (min(zs) + max(zs)) / 2
        for s in surfaces:
            P = s['positions']
            for i in range(2, len(P), 3):
                P[i] = zc + (P[i] - zc) * look['flat']
    if look.get('colour'):
        for s in surfaces:
            s['layers'], s['dif'] = [], look['colour']
    shownS = [s for s in surfaces if not s.get('hid')] or surfaces
    lo = [min(v for s in shownS for v in s['positions'][i::3]) for i in range(3)]
    hi = [max(v for s in shownS for v in s['positions'][i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        s['positions'] = [round((v - c[i % 3]) / sc, 5) for i, v in enumerate(s['positions'])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
    import halanim
    if halanim.bank_path(folder, rel) or (root.startswith(('item', 'effect')) and halanim.own_moves(dat, root, len(order))):
        res_skel = {'joints': len(order), 'centre': c, 'size': sc}
    else:
        res_skel = None
        for s in surfaces:
            del s['sj'], s['sw']
    res = {'name': title(rel, root), 'id': ident, 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'skel': res_skel, 'lod': len(hide), 'nhid': len(hide - farc), 'rv': RV,
           'from': "the player's own disc (tools/haldat.py, HAL DAT)"}
    if every:
        res['swaps'] = part_swaps(folder, rel, len(pieces)) if len(trees) == 1 else []
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'haldat: {res["name"]}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def variant(rel, root):
    ""


    if not os.path.basename(rel).startswith('Pl') or not root.startswith('Ply'):
        return None
    t = title(rel, root)
    b, _s, c = t.partition(' - ')
    return (b, c or 'Default')


def group(rel, root):
    ""
    b = os.path.basename(rel)
    if root.startswith('effect'):
        return 'Effects'
    if root.startswith('item3_'):
        return 'Items: Pokémon' if int(root[6:]) < len(ITEMS[3]) else 'Items'
    if root.startswith('item'):
        return 'Items'
    if root == 'map_head':
        return 'Stages'
    if root == 'map_head_all':
        return 'Stages with background'
    if b.startswith('Pl'):
        t = title(rel, root)
        if t.startswith(('Kirby with', "Jigglypuff's hat")):
            return 'Fighter extras'
        return 'Costumes' if ' - ' in t else 'Fighters'
    if b.startswith('Ty'):
        return 'Trophies'
    if b.startswith('It'):
        return 'Items'
    if b.startswith('Gr'):
        return 'Stage parts'
    if b.startswith('Ef'):
        return 'Small parts'
    return 'Menus and scenes'


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, rel, n in models(a[1]):
            if g in (rel + n).lower():
                print(f'  {i}  {rel:24} {n}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
