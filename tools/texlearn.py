#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --extract --id --out --recipes --selftest --unpack --work env: -"""




















import collections
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
sys.path.insert(0, TOOLS)
LIBRARY = os.path.join(ROOT, 'config', 'texrecipes')
LOCAL = os.path.join(ROOT, 'texrecipes')
MIN_SAMPLES = 6
MAX_W, MAX_PLACES = 24, 3
LAST = {}
PAL_FMTS = (8, 9, 10)
BLOCK = {0: (8, 8, 4), 1: (8, 4, 8), 2: (8, 4, 8), 3: (4, 4, 16), 4: (4, 4, 16), 5: (4, 4, 16), 6: (4, 4, 32),
         8: (8, 8, 4), 9: (8, 4, 8), 10: (4, 4, 16), 14: (8, 8, 4)}


def say(m):
    print(f'[texlearn] {m}', flush=True)


def tex_bytes(w, h, fmt):
    bw, bh, bpp = BLOCK[fmt]
    return ((w + bw - 1) // bw) * ((h + bh - 1) // bh) * (bw * bh * bpp // 8)



def answers(d):
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not f.endswith('.raw'):
            continue
        b = open(os.path.join(d, f), 'rb').read()
        if b[:4] != b'SRAW' or len(b) < 18:
            continue
        w, h = struct.unpack_from('<HH', b, 4)
        fmt, tf = b[8], b[9]
        n, np_ = struct.unpack_from('<II', b, 10)
        tex, pal = b[18:18 + n], b[18 + n:18 + n + np_]
        if fmt not in BLOCK or len(tex) != n or n < 64 or len(set(tex[:64])) < 4:
            continue
        out.append({'name': f[:-4] + '.png', 'w': w, 'h': h, 'fmt': fmt, 'tf': tf, 'tex': tex, 'pal': pal})
    return out


def used_range(s):
    t = s['tex']
    if s['fmt'] == 8:
        idx = [x >> 4 for x in t] + [x & 15 for x in t]
    elif s['fmt'] == 9:
        idx = t
    else:
        idx = [((t[i] << 8) | t[i + 1]) & 0x3FFF for i in range(0, len(t), 2)]
    return min(idx), max(idx)



def converter():
    import hdtex
    return hdtex.converter()


def sources(files, work):
    ""
    unp = os.path.join(work, 'unpacked')
    os.makedirs(work, exist_ok=True)
    if not os.path.isdir(unp):
        subprocess.run([converter(), '--unpack', files, unp], capture_output=True)
    try:
        import guestunpack
        guestunpack.unpack_all(files, unp)
    except Exception as e:
        say(f'(unpacking with the game\'s own routines skipped: {e})')
    out = []
    for root in (files, unp):
        for dp, dn, fn in os.walk(root):
            for f in fn:
                out.append(os.path.join(dp, f))
    return out, unp


def routes(ans_dir, files=None, smp=None):
    ""


    out = {}
    p = os.path.join(ans_dir, 'routes.txt')
    if not os.path.exists(p):
        return out
    tex = {s['name']: s['tex'] for s in (smp if smp is not None else answers(ans_dir))}
    for l in open(p, encoding='utf-8', errors='replace'):
        parts = l.rstrip('\n').split('\t')
        if len(parts) != 3 or parts[0] not in tex or not parts[2].isdigit():
            continue
        path = parts[1]
        if not os.path.isfile(path) and files:
            rel = path.replace('\\', '/').split('/files/')[-1]
            path = os.path.join(files, *rel.split('/'))
        try:
            with open(path, 'rb') as f:
                f.seek(int(parts[2])); b = f.read(len(tex[parts[0]]))
        except OSError:
            continue
        if b == tex[parts[0]]:
            out[parts[0]] = (path, int(parts[2]))
    return out


def find_hits(paths, smp):
    ""
    keys = collections.defaultdict(list)
    for s in smp:
        keys[s['tex'][:32]].append(s)
    hits = []
    for p in paths:
        try:
            b = open(p, 'rb').read()
        except OSError:
            continue
        mine = []
        for k, ss in keys.items():
            i = b.find(k)
            while i >= 0:
                for s in ss:
                    if b[i:i + len(s['tex'])] == s['tex']:
                        mine.append((i, s))
                i = b.find(k, i + 1)
        if mine:
            hits.append((p, b, mine))
    return hits



def rd(b, at, bits):
    nb = bits // 8
    if at < 0 or at + nb > len(b):
        return None
    return int.from_bytes(b[at:at + nb], 'big')


def where(kind, b, W, po, bits, c):
    if kind == 'direct':
        return W + c
    v = rd(b, W + po, bits)
    if v is None:
        return None
    return (W if kind == 'ptrW' else 0) + v + c


def candidates(b, T, s, reach=0x20000):
    ""

    out = set()
    wb = struct.pack('>H', s['w'])
    lo, hi = max(0, T - reach), min(len(b) - 8, T + reach)
    i, ws = b.find(wb, lo, hi), []
    while i >= 0:
        if any(rd(b, i + dh, 16) == s['h'] for dh in (2, 4)):
            ws.append(i)
        i = b.find(wb, i + 1, hi)


    for i in sorted(ws, key=lambda x: abs(T - x))[:MAX_W]:
        for dh in (2, 4):
            if rd(b, i + dh, 16) == s['h']:
                out.add(('direct', dh, 0, 0, T - i))
                for po in range(-32, 36):
                    for bits in (32, 24, 16):
                        v = rd(b, i + po, bits)
                        if v:
                            out.add(('ptrW', dh, po, bits, T - i - v))
                            if v < len(b):
                                out.add(('ptrAbs', dh, po, bits, T - v))
    return out


def explain(hits, core):
    ""
    kind, dh, po, bits, c = core
    out = []
    for p, b, mine in hits:
        for T, s in mine:
            wb = struct.pack('>H', s['w'])
            lo, hi = max(0, T - 0x20000), min(len(b) - 8, T + 0x20000)
            i = b.find(wb, lo, hi)
            while i >= 0:
                if rd(b, i + dh, 16) == s['h'] and where(kind, b, i, po, bits, c) == T:
                    out.append((b, i, T, s)); break
                i = b.find(wb, i + 1, hi)
    return out


def learn_field(ex, target, skip, spans=(8, 16, 32)):
    ""

    best = None
    for off in range(-16, 33):
        for bits in spans:
            nb = bits // 8
            if any(o in skip for o in range(off, off + nb)):
                continue
            m = {}
            ok = True
            for b, W, T, s in ex:
                v = rd(b, W + off, bits)
                if v is None or v > 255 or m.setdefault(v, target(s)) != target(s):
                    ok = False; break
            if not ok or not m:
                continue
            exact = all(k == v for k, v in m.items())
            score = (len(set(m.values())), exact, -abs(off), -bits)
            if best is None or score > best[0]:
                best = (score, off, bits, m)
    return best


def learn_palette(ex, kind):
    cands = collections.Counter(); n = 0
    for b, W, T, s in ex:
        if s['fmt'] not in PAL_FMTS or not s['pal']:
            continue
        lo, hi = used_range(s)
        seg = s['pal'][lo * 2:hi * 2 + 2]
        if len(seg) < 4:
            continue
        n += 1
        mine = set()
        j = b.find(seg, max(0, W - 0x40000), min(len(b), W + 0x40000))
        while j >= 0:
            P = j - lo * 2
            mine.add(('direct', 0, 0, P - W))
            for po in range(-32, 36):
                for bits in (32, 24, 16):
                    v = rd(b, W + po, bits)
                    if v:
                        mine.add(('ptrW', po, bits, P - W - v))
                        mine.add(('ptrAbs', po, bits, P - v))
            j = b.find(seg, j + 1, min(len(b), W + 0x40000))
        cands.update(mine)
    if not n:
        return None, 0
    if not cands:
        return None, n
    top = max(cands.values())
    best = max((c for c, k in cands.items() if k == top), key=lambda c: (c[0] == 'direct', c[2] if c[0] != 'direct' else 0))
    if top < max(2, n // 2):
        return None, n
    return best, n


def align(xs):
    for a in (32, 16, 8, 4, 2):
        if len({x % a for x in xs}) == 1:
            return a, xs[0] % a
    return 1, 0


def scope(ex, paths_of):
    ""

    bufs = {}
    for b, W, T, s in ex:
        bufs[id(b)] = b
    magics = collections.Counter(b[:4] for b in bufs.values() if len(b) >= 4)
    exts = collections.Counter(paths_of.get(i, '') for i in bufs)
    lenhdr = sum(1 for b in bufs.values() if len(b) >= 8 and rd(b, 0, 32) == len(b))
    total = len(bufs)
    out = {}
    keep_m = [m for m, k in magics.most_common(8) if k >= 2 or total < 4]
    if sum(magics[m] for m in keep_m) * 10 >= total * 5:
        out['magic'] = keep_m
    keep_e = [e for e, k in exts.most_common(8) if e and (k >= 2 or total < 4)]
    if keep_e:
        out['ext'] = keep_e
    if lenhdr * 10 >= total * 8:
        out['lenhdr'] = 1
    return out


def orig_ext(path):
    ""
    n = os.path.basename(path)
    if n.endswith('.u'):
        n = n[:-2].split('@')[0]
    n = n.split('#')[-1]
    return os.path.splitext(n)[1].lower()


def build(core, ex, hits_all):
    ""
    kind, dh, po, bits, c = core
    skip = {0, 1, dh, dh + 1}
    if kind != 'direct':
        skip |= set(range(po, po + bits // 8))
    f = learn_field(ex, lambda s: s['fmt'], skip)
    if not f:
        return None
    _, fo, fb, fmap = f
    if sum(1 for k, v in fmap.items() if k == v) >= 3 and all(k == v for k, v in fmap.items()):
        fmap = {k: k for k in BLOCK}
    skip |= set(range(fo, fo + fb // 8))
    rec = {'kind': kind, 'dh': dh, 'ptr': (po, bits, c), 'fmt': (fo, fb), 'fmt_map': fmap}
    pal, npal = learn_palette(ex, kind)
    if pal:
        rec['pal'] = pal
        if pal[0] != 'direct':
            skip |= set(range(pal[1], pal[1] + pal[2] // 8))
        pex = [e for e in ex if e[3]['fmt'] in PAL_FMTS]
        tf = learn_field(pex, lambda s: s['tf'], skip, (8,)) if pex else None
        tfs = {e[3]['tf'] for e in pex}
        if len(tfs) == 1:
            rec['tlut_const'] = tfs.pop()
        elif tf:
            rec['tlut'] = (tf[1], tf[2]); rec['tlut_map'] = tf[3]
            skip |= {tf[1]}

    inv = {}
    if len({id(e[3]) for e in ex}) >= 12:
        for off in range(-16, 40):
            if off in skip:
                continue
            vals = {e[0][e[1] + off] if 0 <= e[1] + off < len(e[0]) else None for e in ex}
            if len(vals) == 1 and None not in vals:
                inv[off] = vals.pop()
    rec['inv'] = inv
    rec['scope'] = scope(ex, {id(b): orig_ext(p) for p, b, _ in hits_all})
    rec['walign'] = align([e[1] for e in ex])
    rec['talign'] = align([e[2] for e in ex])

    for p, b, mine in hits_all:
        for T, s in mine:
            for b2, W, T2, s2 in explain([(p, b, [(T, s)])], core):
                v = rd(b2, W + fo, fb)
                if v not in fmap:
                    continue
                for off, val in list(inv.items()):
                    if not (0 <= W + off < len(b2)) or b2[W + off] != val:
                        del inv[off]
                if W % rec['walign'][0] != rec['walign'][1]:
                    rec['walign'] = (1, 0)
                if T2 % rec['talign'][0] != rec['talign'][1]:
                    rec['talign'] = (1, 0)
    return rec


def learn(hits):
    ""
    feats = collections.defaultdict(set)
    per = collections.Counter()
    for p, b, mine in hits:
        for T, s in mine:
            if per[s['name']] >= MAX_PLACES:
                continue
            per[s['name']] += 1
            for c in candidates(b, T, s):
                feats[c].add(s['name'])
    left = {s['name'] for _, _, mine in hits for _, s in mine}
    recipes = []
    while left:
        core = max(feats, key=lambda c: (len(feats[c] & left), c[0] == 'direct', -abs(c[2])), default=None)
        if core is None or len(feats[core] & left) < MIN_SAMPLES:
            break
        ex = explain(hits, core)
        rec = build(core, ex, hits)
        names = feats[core] & left
        left -= names
        if rec:
            rec['explains'] = len(names)
            recipes.append(rec)
    return recipes, left



def recipe_text(rec, name, gid):
    po, bits, c = rec['ptr']
    lines = [f'# learned by tools/texlearn.py from {gid} ({rec.get("explains", 0)} textures the game used)',
             f'name {name}', f'kind {rec["kind"]}', f'dh {rec["dh"]}', f'ptr {po} {bits} {c}',
             f'fmt {rec["fmt"][0]} {rec["fmt"][1]}', 'fmt_map ' + ' '.join(f'{k}={v}' for k, v in sorted(rec['fmt_map'].items()))]
    if 'pal' in rec:
        k, ppo, pbits, pc = rec['pal']
        lines.append(f'pal {k} {ppo} {pbits} {pc}')
        if 'tlut' in rec:
            lines.append(f'tlut {rec["tlut"][0]} {rec["tlut"][1]}')
            lines.append('tlut_map ' + ' '.join(f'{k}={v}' for k, v in sorted(rec['tlut_map'].items())))
        else:
            lines.append(f'tlut_const {rec.get("tlut_const", 2)}')
    if rec['inv']:
        lines.append('inv ' + ' '.join(f'{o}:{v}' for o, v in sorted(rec['inv'].items())))
    sc = rec.get('scope', {})
    if sc.get('magic'):
        lines.append('scope_magic ' + ' '.join(m.hex() for m in sc['magic']))
    if sc.get('ext'):
        lines.append('scope_ext ' + ' '.join(sc['ext']))
    if sc.get('lenhdr'):
        lines.append('scope_lenhdr 1')
    lines.append(f'walign {rec["walign"][0]} {rec["walign"][1]}')
    lines.append(f'talign {rec["talign"][0]} {rec["talign"][1]}')
    return '\n'.join(lines) + '\n'


def core_key(text):
    ""
    keep = ('kind', 'dh', 'ptr', 'fmt', 'fmt_map', 'pal', 'tlut', 'tlut_map', 'tlut_const')
    return tuple(l for l in text.splitlines() if l.split(' ')[0] in keep)


def base_key(text):
    ""
    return tuple(l for l in text.splitlines() if l.split(' ')[0] in ('kind', 'dh', 'ptr', 'fmt'))


def merge(old, new):
    ""

    def parse(t):
        d = collections.OrderedDict()
        for l in t.splitlines():
            if l and not l.startswith('#'):
                k, _, v = l.partition(' ')
                d[k] = v
        return d
    a, b = parse(old), parse(new)
    out = collections.OrderedDict(a)
    fm = dict(x.split('=') for x in a.get('fmt_map', '').split()) ; fm.update(dict(x.split('=') for x in b.get('fmt_map', '').split()))
    out['fmt_map'] = ' '.join(f'{k}={fm[k]}' for k in sorted(fm, key=int))
    for k in ('pal', 'tlut', 'tlut_map', 'tlut_const'):
        if k in b and k not in a:
            out[k] = b[k]
    ia = dict(x.split(':') for x in a.get('inv', '').split()); ib = dict(x.split(':') for x in b.get('inv', '').split())
    inv = {k: v for k, v in ia.items() if ib.get(k) == v}
    out.pop('inv', None)
    if inv:
        out['inv'] = ' '.join(f'{k}:{v}' for k, v in sorted(inv.items(), key=lambda x: int(x[0])))
    for k in ('scope_magic', 'scope_ext'):
        vals = list(dict.fromkeys(a.get(k, '').split() + b.get(k, '').split()))
        if vals:
            out[k] = ' '.join(vals)
    if 'scope_lenhdr' in a or 'scope_lenhdr' in b:
        out['scope_lenhdr'] = '1'
    for k in ('walign', 'talign'):
        if a.get(k) != b.get(k):
            (a1, r1), (a2, r2) = (tuple(int(x) for x in a.get(k, '1 0').split()), tuple(int(x) for x in b.get(k, '1 0').split()))
            m = next((m for m in (32, 16, 8, 4, 2) if a1 % m == 0 and a2 % m == 0 and r1 % m == r2 % m), 1)
            out[k] = f'{m} {r1 % m}'
    head = [l for l in old.splitlines() if l.startswith('#')] + [l for l in new.splitlines() if l.startswith('# learned')]
    return '\n'.join(head + [f'{k} {v}' for k, v in out.items()]) + '\n'


def library(dirs=None):
    out = {}
    for d in dirs or (LIBRARY, LOCAL):
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.endswith('.txt'):
                out[os.path.join(d, f)] = open(os.path.join(d, f)).read()
    return out


def recipes_dir(dirs=None):
    ""
    tmp = tempfile.mkdtemp(prefix='texrecipes_')
    for i, (p, t) in enumerate(library(dirs).items()):
        open(os.path.join(tmp, f'{i:03d}_{os.path.basename(p)}'), 'w').write(t)
    return tmp








EXTRACT_MAX = 60000
MIN_FREE_GB = 5.0
LAST_EXTRACT = {'stopped': False}


class DiskLow(Exception):
    pass


def disk_guard(path, usage=shutil.disk_usage):
    ""
    need = float(os.environ.get('TEXLEARN_MIN_FREE_GB', MIN_FREE_GB))
    p = os.path.abspath(path)
    while p and not os.path.isdir(p):
        q = os.path.dirname(p)
        if q == p:
            break
        p = q
    try:
        free = usage(p).free / 2 ** 30
    except OSError:
        return
    if free < need:
        raise DiskLow(f'only {free:.1f} GB free on the drive of {path} (the texture work needs {need:.0f} GB to spare) - nothing written')


def _extract_run(files, out, work, dirs, names_file):
    ""
    disk_guard(work)
    srcs, unp = sources(files, work)
    rd_ = recipes_dir(dirs)
    try:
        if not os.listdir(rd_):
            return None
        env = dict(os.environ, EXTRACT_MAX=str(os.environ.get('EXTRACT_MAX') or EXTRACT_MAX))
        if names_file:
            env['EXTRACT_NAMES'] = names_file
        else:
            env.pop('EXTRACT_NAMES', None)
            disk_guard(out)
        rc = subprocess.run([converter(), '--extract', rd_, out, files, unp], env=env).returncode
        LAST_EXTRACT['stopped'] = rc == 3
        if rc == 3:
            say(f'the recipes read more than {env["EXTRACT_MAX"]} "textures" - more than a disc holds: they read noise; stopped there')
        return rc
    finally:
        shutil.rmtree(rd_, ignore_errors=True)


def extract(files, out, work, dirs=None):
    ""

    LAST_EXTRACT['stopped'] = False
    tmp = out.rstrip('/\\') + '_extract'
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        _extract_run(files, tmp, work, dirs, None)
        if not LAST_EXTRACT['stopped'] and os.path.isdir(tmp):
            os.makedirs(out, exist_ok=True)
            for f in os.listdir(tmp):
                dst = os.path.join(out, f)
                if not os.path.exists(dst):
                    os.replace(os.path.join(tmp, f), dst)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return len([f for f in os.listdir(out) if f.startswith('tex1_')]) if os.path.isdir(out) else 0


def extract_names(files, work, dirs=None):
    ""

    LAST_EXTRACT['stopped'] = False
    fd, nf = tempfile.mkstemp(prefix='texnames_', suffix='.txt'); os.close(fd)
    try:
        if _extract_run(files, os.path.join(work, 'check'), work, dirs, nf) is None:
            return set()
        with open(nf, encoding='utf-8', errors='replace') as f:
            return {l.strip() for l in f if l.startswith('tex1_')}
    finally:
        try:
            os.remove(nf)
        except OSError:
            pass


def cmd_learn(files, ans, gid='GAME', out=None, work=None, known=None):
    out = out or LOCAL
    work = work or tempfile.mkdtemp(prefix='texlearn_')
    smp = answers(ans)
    say(f'{len(smp)} textures the game used (answers)')
    if len(smp) < MIN_SAMPLES:
        say('too few answers to learn from - play / record more, then try again'); return []
    paths, unp = sources(files, work)
    hits = find_hits(paths, smp)
    found = {s['name'] for _, _, mine in hits for _, s in mine}
    LAST.update(found=len(found), answers=len(smp))
    say(f'{len(found)} of them found in the disc files ({len(hits)} files / blocks)')
    recipes, left = learn(hits)
    os.makedirs(out, exist_ok=True)
    saved = []
    for i, rec in enumerate(recipes):
        name = f'{gid}-{i + 1}'
        text = recipe_text(rec, name, gid)
        lib = library((known if known is not None else [LIBRARY, LOCAL]) + [out])
        same = [p for p, t in lib.items() if core_key(t) == core_key(text)]
        if same:
            say(f'recipe {i + 1} ({rec["explains"]} textures): already in the library ({os.path.basename(same[0])})')
            continue
        base = [p for p, t in lib.items() if base_key(t) == base_key(text)]
        mine = [p for p in base if os.path.dirname(os.path.abspath(p)) == os.path.abspath(out)]
        if mine:
            p = mine[0]
            merged = merge(open(p).read(), text)
            open(p, 'w').write(merged)
            saved.append(p)
            say(f'recipe {i + 1}: the layout of {os.path.basename(p)} again - merged (it now knows what {gid} taught it)')
            continue
        p = os.path.join(out, f'{name}.txt')
        if base:
            text = merge(open(base[0]).read(), text)
            if core_key(text) == core_key(lib[base[0]]):
                say(f'recipe {i + 1} ({rec["explains"]} textures): {os.path.basename(base[0])} already knows all of it')
                continue
            say(f'recipe {i + 1}: improves {os.path.basename(base[0])} - saved as {name} (both known)')
        open(p, 'w').write(text)
        saved.append(p)
        say(f'recipe {i + 1}: {rec["kind"]} explains {rec["explains"]} textures -> {p}')
    if left:
        say(f'{len(left)} found textures fit no recipe (fewer than {MIN_SAMPLES} of their kind)')
    return saved


def cmd_check(files, ans, dirs=None):
    smp = answers(ans)
    work = tempfile.mkdtemp(prefix='texcheck_')
    got = extract_names(files, work, dirs)
    n = len(got)
    hit = [s for s in smp if s['name'] in got]
    say(f'the recipe library reads {n} textures from this disc; {len(hit)} of the {len(smp)} answers among them')
    shutil.rmtree(work, ignore_errors=True)
    return n, len(hit), len(smp)


def answers_dir(game):
    return os.path.join(libpaths.game_dir(game, os.path.join(ROOT, 'games')), 'hdauto', 'answers')


def drop_bad_recipes(game):
    ""


    import hdtex
    gid = hdtex.game_id(game) or game
    work = os.path.join(libpaths.game_dir(game, os.path.join(ROOT, 'games')), 'hdauto', 'texlearn')
    try:
        st0 = json.load(open(os.path.join(work, 'auto_state.json'), encoding='utf-8')).get('result') or {}
    except (OSError, ValueError):
        return 0
    if not (st0.get('learned') and not st0.get('known')):
        return 0
    gone = [f for f in os.listdir(LOCAL) if f.upper().startswith(gid.upper() + '-') and f.endswith('.txt')] if os.path.isdir(LOCAL) else []
    for f in gone:
        try:
            os.remove(os.path.join(LOCAL, f))
        except OSError:
            pass
    try:
        os.remove(os.path.join(work, 'auto_state.json'))
    except OSError:
        pass
    say(f'{game}: {len(gone)} recipe(s) learned earlier read none of the textures the game showed - removed')
    return len(gone)


def auto(game, force=False):
    ""

    import hdauto
    import playguard
    playguard.wait_while_playing(say)
    files = hdauto.disc_files(game)
    ans = answers_dir(game)
    smp = answers(ans)
    if not files or len(smp) < MIN_SAMPLES:
        say(f'{game}: not enough textures seen yet to learn from ({len(smp)}) - they come with Prepare shaders / recordings')
        return None
    work = os.path.join(libpaths.game_dir(game, os.path.join(ROOT, 'games')), 'hdauto', 'texlearn')



    import hdtex
    gid = hdtex.game_id(game) or game
    drop_bad_recipes(game)
    key = auto_key(files, smp, gid)
    kp = os.path.join(work, 'auto_state.json')
    if not force:
        try:
            st = json.load(open(kp, encoding='utf-8'))
            if st.get('key') == key and isinstance(st.get('result'), dict):
                r = st['result']
                say(f'{game}: nothing changed since the last check (disc, textures seen, recipes) - the library reads '
                    f'{r.get("known")} of the {r.get("answers")} (kept, no disc scan)')
                return r
        except (OSError, ValueError):
            pass
    res = auto_scan(game, files, ans, smp, work, force)
    if res is not None:
        os.makedirs(work, exist_ok=True)
        json.dump({'key': auto_key(files, smp, gid), 'result': res}, open(kp, 'w', encoding='utf-8'), indent=1)
    return res


def auto_key(files, smp, gid=None):
    ""



    import hashlib
    h = hashlib.sha1()
    for dp, _, fs in sorted(os.walk(files)):
        for f in sorted(fs):
            try:
                h.update(f'{os.path.relpath(os.path.join(dp, f), files)}:{os.path.getsize(os.path.join(dp, f))};'.encode())
            except OSError:
                pass
    h.update(('|' + ','.join(sorted(s['name'] for s in smp))).encode())
    for p, txt in sorted(library().items()):
        if gid and not key_recipe(p, gid):
            continue
        h.update(f'|{os.path.basename(p)}:{len(txt)}:'.encode() + hashlib.sha1(txt.encode()).digest())
    h.update(hashlib.sha1(open(os.path.abspath(__file__), 'rb').read()).digest())
    return h.hexdigest()


def lock_owner_gone(lock):
    ""

    try:
        pid = int(open(lock).read().strip() or 0)
    except (OSError, ValueError):
        return False
    if pid <= 0:
        return False
    import bgwork
    return bgwork.started(pid) is None


def auto_background(game):
    ""

    import time
    if os.environ.get('TEXLEARN_TEST_SLEEP'):
        time.sleep(float(os.environ['TEXLEARN_TEST_SLEEP'])); return 0
    os.makedirs(LOCAL, exist_ok=True)
    try:
        import bgwork
        bgwork.enter('Texture format check', game, os.path.join(libpaths.game_dir(game, os.path.join(ROOT, 'games')), 'hdauto', 'texlearn', 'auto_log.txt'))
    except Exception:
        pass
    lock = os.path.join(LOCAL, '.auto.lock')
    t0 = time.time()
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(fd, str(os.getpid()).encode()); os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > 4 * 3600:
                    os.remove(lock); continue
                if lock_owner_gone(lock):
                    os.remove(lock); continue
            except OSError:
                pass
            if time.time() - t0 > 6 * 3600:
                say(f'{game}: texture learning gave up waiting for another game\'s turn'); return 1
            time.sleep(5)
    try:
        r = auto(game)
        try:
            import discovery
            discovery.run(game, say=say)
        except Exception as e:
            say(f'{game}: discovery stopped - {e}')
        return 0
    except OSError as e:
        try:
            say(f'{game}: texture format check stopped - {e}')
        except OSError:
            pass
        return 1
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass


def start_background(game, py=None):
    ""

    work = os.path.join(libpaths.game_dir(game, os.path.join(ROOT, 'games')), 'hdauto', 'texlearn')
    os.makedirs(work, exist_ok=True)
    logp = os.path.join(work, 'auto_log.txt')
    out = open(logp, 'a', encoding='utf-8')
    kw = {}
    if os.name == 'nt':


        kw['creationflags'] = 0x08000000 | 0x00000040 | 0x00000200
    else:
        kw['start_new_session'] = True
    subprocess.Popen([py or sys.executable, os.path.abspath(__file__), 'auto', game], stdin=subprocess.DEVNULL,
                     stdout=out, stderr=subprocess.STDOUT, close_fds=True, cwd=ROOT, **kw)
    out.close()
    return logp


def key_recipe(path, gid):
    ""

    if os.path.dirname(os.path.abspath(path)) != os.path.abspath(LOCAL):
        return True
    return os.path.basename(path).upper().startswith(gid.upper() + '-')


def auto_scan(game, files, ans, smp, work, force):
    had_unpacked = os.path.isdir(os.path.join(work, 'unpacked'))
    try:
        got = extract_names(files, work)
        n, stop1 = len(got), LAST_EXTRACT['stopped']
        if stop1:
            import hdtex
            gid0 = (hdtex.game_id(game) or game).upper()
            mine = [f for f in os.listdir(LOCAL) if f.upper().startswith(gid0 + '-') and f.endswith('.txt')] if os.path.isdir(LOCAL) else []
            for f in mine:
                try:
                    os.remove(os.path.join(LOCAL, f))
                except OSError:
                    pass
            if mine:
                say(f'{game}: {len(mine)} recipe(s) learned for this game earlier read more than a disc holds - removed')
                got = extract_names(files, work)
                n, stop1 = len(got), LAST_EXTRACT['stopped']
        known = len([s for s in smp if s['name'] in got])
        say(f'{game}: the recipe library already reads {known} of the {len(smp)} textures the game showed ({n} in all)')
        if known * 10 >= len(smp) * 8 and not force:
            return {'read': n, 'known': known, 'answers': len(smp), 'learned': 0}
        import hdtex
        saved = cmd_learn(files, ans, hdtex.game_id(game) or game, LOCAL, work)
        got = extract_names(files, work)
        n2, stop2 = len(got), LAST_EXTRACT['stopped']
        known2 = len([s for s in smp if s['name'] in got])
        say(f'{game}: after learning, the library reads {known2} of the {len(smp)} ({n2} textures in all)')





        if saved and (known2 <= known or (stop2 and not stop1)):
            for p in saved:
                try:
                    os.remove(p)
                except OSError:
                    pass
            say(f'{game}: the {len(saved)} learned recipe(s) ' + ('read far more than a disc holds' if stop2 and not stop1 else
                'read none of the textures the game really showed') + ' - not kept (they would only find bytes that look '
                'like textures); HD textures come from what the game shows')
            return {'read': n, 'known': known, 'answers': len(smp), 'learned': 0, 'rejected': len(saved)}
        return {'read': n2, 'known': known2, 'answers': len(smp), 'learned': len(saved)}
    except DiskLow as e:
        say(f'{game}: texture format check NOT RUN - {e}')
        return None
    finally:
        shutil.rmtree(os.path.join(work, 'check'), ignore_errors=True)
        if not had_unpacked:
            shutil.rmtree(os.path.join(work, 'unpacked'), ignore_errors=True)


def yaz0_store(data):
    ""

    out = bytearray(b'Yaz0' + struct.pack('>I', len(data)) + b'\0' * 8)
    i, n = 0, len(data)
    while i < n:
        flags_at = len(out); out.append(0); flags = 0
        for bit in range(8):
            if i >= n:
                break
            best_len, best_d = 0, 0
            for dist in range(1, min(i, 4096) + 1):
                ln = 0
                while ln < 0x111 and i + ln < n and data[i + ln] == data[i + ln - dist]:
                    ln += 1
                if ln > best_len:
                    best_len, best_d = ln, dist
                if best_len >= 0x40:
                    break
            if best_len >= 3:
                d1 = best_d - 1
                if best_len >= 0x12:
                    out += bytes([d1 >> 8, d1 & 255, best_len - 0x12])
                else:
                    out += bytes([((best_len - 2) << 4) | (d1 >> 8), d1 & 255])
                i += best_len
            else:
                flags |= 0x80 >> bit; out.append(data[i]); i += 1
        out[flags_at] = flags
    return bytes(out)


def selftest():
    ""



    import random
    import gxtex
    rnd = random.Random(5)
    d = tempfile.mkdtemp(prefix='texlearn_selftest_')
    files, a6, a1 = os.path.join(d, 'files'), os.path.join(d, 'ans6'), os.path.join(d, 'ans1')
    for k in (files, a6, a1):
        os.makedirs(k)
    names = []
    for fi in range(3):
        texs = []
        for k in range(6):
            fmt = (6, 1)[k % 2]; w, h = rnd.choice(((32, 32), (64, 32), (16, 64)))
            a, bb = rnd.randrange(1, 7), rnd.randrange(1, 7)
            t = bytearray()
            if fmt == 1:
                for by in range(0, h, 4):
                    for bx in range(0, w, 8):
                        for y in range(4):
                            for x in range(8):
                                t.append(((bx + x) * a + (by + y) * bb + fi * 40 + k * 9) & 255)
            else:
                for by in range(0, h, 4):
                    for bx in range(0, w, 4):
                        px = [((bx + x) * a + fi * 30, (by + y) * bb + k * 20, (bx + x + by + y) * 2) for y in range(4) for x in range(4)]
                        t += bytes(v for r, g, b2 in px for v in (255, r & 255)) + bytes(v for r, g, b2 in px for v in (g & 255, b2 & 255))
            texs.append((fmt, w, h, bytes(t)))
        hdr = bytearray(b'TXF1' + struct.pack('>I', len(texs)) + b'\0' * 8)
        data_off = 16 + 16 * len(texs); data_off += -data_off % 32
        blob = bytearray()
        for fmt, w, h, t in texs:
            ptr = data_off + len(blob)
            hdr += bytes([fmt, 0]) + struct.pack('>HH', w, h) + b'\0\0' + struct.pack('>I', ptr) + b'\xAB\xCD\0\0'
            blob += t + b'\0' * (-len(t) % 32)
        hdr += b'\0' * (data_off - len(hdr))
        body = bytes(hdr + blob)
        open(os.path.join(files, f'f{fi}.txf'), 'wb').write(yaz0_store(body) if fi == 2 else body)
        for fmt, w, h, t in texs:
            nm = gxtex.dolphin_name(w, h, fmt, t)
            names.append(nm)
            open(os.path.join(a6 if fmt == 6 else a1, nm[:-4] + '.raw'), 'wb').write(b'SRAW' + struct.pack('<HHBBII', w, h, fmt, 0, len(t), 0) + t)
    rdir = os.path.join(d, 'recipes')
    s1 = cmd_learn(files, a6, 'TEST01', rdir, os.path.join(d, 'w', 'deeper', 'one'))
    f1 = dict(LAST)
    s2 = cmd_learn(files, a1, 'TEST02', rdir, os.path.join(d, 'w', 'deeper', 'two'))
    f2 = dict(LAST)
    both = os.path.join(d, 'both'); os.makedirs(both)
    for f in os.listdir(a6) + os.listdir(a1):
        shutil.copy(os.path.join(a6 if os.path.exists(os.path.join(a6, f)) else a1, f), both)
    n, hit, tot = cmd_check(files, both, [rdir])
    recs = os.listdir(rdir) if os.path.isdir(rdir) else []
    txt = open(os.path.join(rdir, recs[0])).read() if len(recs) == 1 else ''
    bad = int(len(recs) != 1) + int(hit != tot) + int(n != len(set(names)))
    bad += int(f1.get('found') != f1.get('answers') or f2.get('found') != f2.get('answers'))
    bad += int('kind ptrAbs' not in txt or 'ptr 6 32 0' not in txt or 'fmt -2 8' not in txt or '1=1' not in txt or '6=6' not in txt)
    shutil.rmtree(d, ignore_errors=True)
    print(f'texlearn selftest: {"FAIL" if bad else "PASS"} ({bad} wrong; {len(recs)} recipe after learning twice (merged), '
          f'read back {hit}/{tot} incl. a Yaz0 file, {n} textures)')
    return 1 if bad else 0


def main():
    a = sys.argv[1:]
    if '--selftest' in a:
        return selftest()
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d
    if len(a) >= 3 and a[0] in ('learn', 'check'):
        import clierr
        clierr.need(a[1], a[2])
    if len(a) >= 2 and a[0] == 'auto':
        return auto_background(a[1])
    if len(a) >= 3 and a[0] == 'learn':
        cmd_learn(a[1], a[2], opt('--id', 'GAME'), opt('--out'), opt('--work')); return 0
    if len(a) >= 3 and a[0] == 'check':
        cmd_check(a[1], a[2], [opt('--recipes')] if opt('--recipes') else None); return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
