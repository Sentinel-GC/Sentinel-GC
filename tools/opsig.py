#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dol --funcs --min --out --profile --syms --to --top env: -"""










































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, hashlib, json, os, re, struct, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
CACHE = os.path.join(ROOT, 'build', 'operator')
FN = re.compile(r'^void f_([0-9a-f]{8})\(Ctx \*c\) \{', re.M)
MIN_WORDS = 6
MAX_WORDS = 20000


def mask(w):
    ""
    op = w >> 26
    if op == 18:
        return w & 0xFC000003
    if op == 16:
        return w & 0xFFFF0003
    ra = (w >> 16) & 31
    if op == 15:
        return w & 0xFFFF0000
    if op in (14, 24, 25) or 32 <= op <= 55:
        if op in (24, 25) or ra != 1:
            return w & 0xFFFF0000
    return w


def _gd(game):
    import sentinel_operator
    return sentinel_operator.gdir(game)


def _dol(game):
    try:
        L = json.load(open(os.path.join(_gd(game), 'launch.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return next((a for a in L.get('args', []) if str(a).lower().endswith('.dol') and os.path.exists(a)), None)


def _stamp(game):
    h = hashlib.sha1()
    h.update(open(os.path.abspath(__file__), 'rb').read())
    for p in sorted(glob.glob(os.path.join(_gd(game), 'src', 'code_*.c'))):
        st = os.stat(p); h.update(f'{os.path.basename(p)}:{st.st_size}:{int(st.st_mtime)}'.encode())
    d = _dol(game)
    if d:
        h.update(f'{os.path.getsize(d)}'.encode())
    return h.hexdigest()


def starts(game):
    ""
    out = set()
    for p in glob.glob(os.path.join(_gd(game), 'src', 'code_*.c')):
        out.update(int(m.group(1), 16) for m in FN.finditer(open(p, errors='replace').read()))
    return sorted(out)


def _text(dol):
    ""
    d = open(dol, 'rb').read()
    offs = struct.unpack('>7I', d[0:28]); addrs = struct.unpack('>7I', d[0x48:0x64]); sizes = struct.unpack('>7I', d[0x90:0xAC])
    return [(a, d[o:o + s]) for o, a, s in zip(offs, addrs, sizes) if s and o]


def build(game, force=False):
    ""
    os.makedirs(CACHE, exist_ok=True)
    cp = os.path.join(CACHE, game + '.sig.json')
    st = _stamp(game)
    if not force:
        try:
            c = json.load(open(cp, encoding='utf-8'))
            if c.get('stamp') == st:
                return {'stamp': st, 'sigs': {int(k): v for k, v in c['sigs'].items()},
                        'calls': {int(k): v for k, v in c['calls'].items()}}
        except (OSError, ValueError, KeyError):
            pass
    dol = _dol(game)
    S = starts(game)
    sigs, calls = {}, {}
    if dol and S:
        secs = _text(dol)
        for (a, b) in secs:
            end = a + len(b)
            inside = [x for x in S if a <= x < end]
            for i, x in enumerate(inside):
                y = inside[i + 1] if i + 1 < len(inside) else end
                n = (y - x) // 4
                if n < 1 or n > MAX_WORDS:
                    continue
                ws = struct.unpack(f'>{n}I', b[x - a: x - a + 4 * n])
                h = hashlib.sha1(struct.pack(f'>{n}I', *[mask(w) for w in ws])).hexdigest()[:16]
                sigs[x] = [h, n]
                cs = []
                for k, w in enumerate(ws):
                    if w >> 26 == 18 and w & 1 and not w & 2:
                        li = w & 0x03FFFFFC
                        if li & 0x02000000:
                            li -= 0x04000000
                        t = (x + 4 * k + li) & 0xFFFFFFFF
                        if t != x:
                            cs.append(t)
                calls[x] = sorted(set(cs))
    json.dump({'stamp': st, 'sigs': sigs, 'calls': calls}, open(cp, 'w', encoding='utf-8'))
    return {'stamp': st, 'sigs': sigs, 'calls': calls}


def games_here():
    ""
    import sentinel_operator
    try:
        import libpaths
        names = sorted({n for n, f in libpaths.all_games(sentinel_operator.GAMES) if os.path.exists(os.path.join(f, 'launch.json'))})
    except Exception:
        names = []
    return [g for g in (names or sentinel_operator.games_here()) if _dol(g)]


def index(games=None):
    ""
    idx = {}
    for g in games or games_here():
        for a, (h, n) in build(g)['sigs'].items():
            if n >= MIN_WORDS:
                idx.setdefault(h, []).append((g, a))
    return idx


def twins(game, addr, idx=None):
    ""
    idx = idx or index()
    s = build(game)['sigs'].get(addr)
    if not s:
        return {}
    out = {}
    for g, a in idx.get(s[0], []):
        if g != game:
            out.setdefault(g, []).append(a)
    return out


def reach(calls, a, depth=2):
    ""
    seen, front = set(), {a}
    for _ in range(depth):
        nxt = set()
        for x in front:
            for y in calls.get(x, []):
                if y not in seen and y != a:
                    seen.add(y); nxt.add(y)
        front = nxt
    return seen


def walk_candidates(src_game, src_addr, dst_game, idx=None, depth=3, top=10):
    ""


    idx = idx or index()
    A, B = build(src_game), build(dst_game)
    sdk_a, sdk_b = _sdk(src_game), _sdk(dst_game)
    ng = max(1, len({g for v in idx.values() for g, _ in v}))
    lib = {}
    for x in reach(A['calls'], src_addr, depth):
        s = A['sigs'].get(x)
        if not s or s[1] < MIN_WORDS:
            continue
        tw = [a for g, a in idx.get(s[0], []) if g == dst_game]
        G = len({g for g, _ in idx.get(s[0], [])})


        if len(tw) == 1 and G <= max(3, int(RARE * ng)) and not CORE.match(hash_names().get(s[0], '')):
            lib[x] = (tw[0], 1.0 / G)
    want = {b: w for b, w in lib.values()}
    if len(want) < 2:
        return []
    tot = sum(want.values())
    up = {}
    for y in B['sigs']:
        if y in want or y in sdk_b:
            continue
        r = reach(B['calls'], y, depth)
        hit = r.keys() & want.keys() if isinstance(r, dict) else r & want.keys()
        if hit:
            up[y] = (sum(want[h] for h in hit), len(hit), len(r))
    ranked = sorted(up.items(), key=lambda kv: (-kv[1][0], kv[1][2]))
    return [(a, round(w / tot, 3), k, len(want)) for a, (w, k, _n) in ranked[:top]]


RARE = 0.4


CORE = re.compile(r'^_*(GX|OS|VI|DVD|PAD|SI|EXI|CARD|AI|ARQ|AR|DSP|DB|MTX|PSMTX|PSVEC|PSQUAT|C_MTX|C_VEC|C_QUAT|VEC|Mtx|PPC|LC|'
                  r'div2|mod2|shr2|shl2|cvt|mem|str|sprintf|vsprintf|printf|vprintf|pformatter|InsertAlarm|setVerticalRegs|'
                  r'OSYield|save_|restore_|_savegpr|_restgpr|__ptmf|__construct|__destroy|__dl__|__nw__|SelectThreadToRun|'
                  r'Decrementer|__kernel|__ieee|sqrt|sin|cos|tan|atan|acos|asin|floor|ceil|fmod|frexp|ldexp|modf)')
_HN = {}


def hash_names():
    ""
    if not _HN:
        import addrnames
        for g in games_here():
            try:
                N = addrnames.load(g)
            except Exception:
                continue
            t = N.tab.get('') or {}
            for a, (h, n) in build(g)['sigs'].items():
                nm = t.get(a)
                if nm and n >= MIN_WORDS and h not in _HN:
                    _HN[h] = nm
        _HN.setdefault('', '')
    return _HN
ROLES = ('movie_player', 'song_player', 'file_loader')
_SPREAD = {}


def _spread(game, addr):
    ""
    if not _SPREAD:
        for h, v in index().items():
            _SPREAD[h] = len({g for g, _ in v})
    s = build(game)['sigs'].get(addr)
    return _SPREAD.get(s[0], 1) if s and s[1] >= MIN_WORDS else 1


def guess(game, idx=None):
    ""
    idx = idx or index()
    out = {'when': __import__('time').strftime('%Y-%m-%d %H:%M'), 'roles': {}}
    for role in ROLES:
        L = role_guesses(role, game, idx).get(game, [])
        out['roles'][role] = [{**c, 'addr': f'0x{c["addr"]:08x}', 'from': [c['from'][0], f'0x{c["from"][1]:08x}', c['from'][2]]}
                              for c in L[:8]]
    json.dump(out, open(os.path.join(_gd(game), 'twins.json'), 'w', encoding='utf-8'), indent=1)
    return out


def load(game, gd=None):
    try:
        return json.load(open(os.path.join(gd or _gd(game), 'twins.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _sdk(game):
    ""
    try:
        import opfinger
        return set(opfinger.sdk_names(game))
    except Exception:
        return set()


ROLE_SURE = ('proven', 'learned', 'seen')


def known(role, games=None):
    ""
    import sentinel_operator
    out = []
    for g in games or games_here():
        try:
            j = json.load(open(os.path.join(_gd(g), 'operator.json'), encoding='utf-8'))
        except (OSError, ValueError):
            continue
        best = {}
        for e in j.get('entries', []):
            if e.get('role') == role and e.get('addr') and e.get('sure') in ROLE_SURE:
                a = int(e['addr'], 16)
                if a not in best or ROLE_SURE.index(e['sure']) < ROLE_SURE.index(best[a]):
                    best[a] = e['sure']
        refuted = {int(e['addr'], 16) for e in j.get('entries', []) if e.get('role') == role and e.get('sure') == 'refuted' and e.get('addr')}
        sdk = _sdk(g)
        out += [(g, a, s) for a, s in best.items()
                if not (s == 'seen' and a in refuted) and a not in sdk
                and not (s == 'seen' and _spread(g, a) > 2)]
    _ = sentinel_operator
    return out


def role_guesses(role, to=None, idx=None):
    ""
    idx = idx or index()
    K = known(role)
    have = {g for g, _a, _s in K}
    out = {}
    for dst in ([to] if to else games_here()):
        if dst in have and not to:
            continue
        for g, a, s in K:
            if g == dst:
                continue
            for b in twins(g, a, idx).get(dst, []):
                out.setdefault(dst, []).append({'addr': b, 'how': 'twin', 'from': [g, a, s], 'score': 1.0})
            for b, sc, k, n in walk_candidates(g, a, dst, idx, top=5):
                if sc >= 0.5 and k >= 3:
                    out.setdefault(dst, []).append({'addr': b, 'how': 'library', 'from': [g, a, s], 'score': sc,
                                                    'matched': f'{k} of {n}'})
    for dst, L in out.items():
        best = {}
        for c in L:
            if c['addr'] not in best or (c['how'], c['score']) > (best[c['addr']]['how'], best[c['addr']]['score']):
                best[c['addr']] = c
        out[dst] = sorted(best.values(), key=lambda c: (c['how'] != 'twin', -c['score']))
    return out







NEAR_MIN_WORDS = 32
NEAR_K = 4
NEAR_PERMS = 32
NEAR_BANDS = 8
_NP = 2147483647


def _shape(ws):
    import numpy as np
    return np.asarray(ws, dtype=np.uint32) >> 26


def _shingles(ws):
    import numpy as np
    s = _shape(ws).astype(np.uint64)
    if len(s) < NEAR_K:
        return np.zeros(0, dtype=np.uint64)
    h = np.zeros(len(s) - NEAR_K + 1, dtype=np.uint64)
    for k in range(NEAR_K):
        h = (h * np.uint64(1000003) + s[k:len(s) - NEAR_K + 1 + k]) & np.uint64(0x7FFFFFFF)
    return np.unique(h)


def words_of(game=None, dol=None, starts_=None):
    ""
    dol = dol or _dol(game)
    S = starts_ if starts_ is not None else starts(game)
    out = {}
    for (a, b) in _text(dol):
        end = a + len(b)
        inside = [x for x in S if a <= x < end]
        for i, x in enumerate(inside):
            y = inside[i + 1] if i + 1 < len(inside) else end
            n = (y - x) // 4
            if 1 <= n <= MAX_WORDS:
                out[x] = struct.unpack(f'>{n}I', b[x - a: x - a + 4 * n])
    return out


def near_index(game=None, W=None):
    ""
    import numpy as np
    cp = os.path.join(CACHE, game + '.near.npz') if game else None
    st = _stamp(game) if game else ''
    if cp and os.path.exists(cp):
        try:
            z = np.load(cp, allow_pickle=False)
            if str(z['stamp']) == st:
                addrs, mh, off, sh = z['addrs'], z['mh'], z['off'], z['sh']
                return {int(a): (sh[off[i]:off[i + 1]], mh[i]) for i, a in enumerate(addrs)}
        except (OSError, ValueError, KeyError):
            pass
    W = W if W is not None else words_of(game)
    rng = np.random.RandomState(20261206)
    pa = rng.randint(1, _NP, NEAR_PERMS).astype(np.uint64)
    pb = rng.randint(0, _NP, NEAR_PERMS).astype(np.uint64)
    out = {}
    for a, ws in W.items():
        if len(ws) < NEAR_MIN_WORDS:
            continue
        sh = _shingles(ws)
        if not len(sh):
            continue
        mh = ((pa[:, None] * sh[None, :] + pb[:, None]) % np.uint64(_NP)).min(axis=1)
        out[a] = (sh, mh)
    if cp:
        addrs = sorted(out)
        off = np.cumsum([0] + [len(out[a][0]) for a in addrs])
        np.savez(cp, stamp=st, addrs=np.array(addrs, dtype=np.uint64), off=off,
                 sh=np.concatenate([out[a][0] for a in addrs]) if addrs else np.zeros(0, dtype=np.uint64),
                 mh=np.array([out[a][1] for a in addrs]) if addrs else np.zeros((0, NEAR_PERMS), dtype=np.uint64))
    return out


def near(A, B, min_sim=0.5):
    ""

    import numpy as np
    rows = NEAR_PERMS // NEAR_BANDS
    bucket = {}
    for b, (_sh, mh) in B.items():
        for k in range(NEAR_BANDS):
            bucket.setdefault((k, mh[k * rows:(k + 1) * rows].tobytes()), []).append(b)
    out = {}
    for a, (sha, mha) in A.items():
        cands = set()
        for k in range(NEAR_BANDS):
            cands.update(bucket.get((k, mha[k * rows:(k + 1) * rows].tobytes()), ()))
        best = None
        for b in cands:
            shb = B[b][0]
            inter = len(np.intersect1d(sha, shb, assume_unique=True))
            j = inter / (len(sha) + len(shb) - inter)
            if j >= min_sim and (best is None or j > best[1]):
                best = (b, j)
        if best:
            out[a] = best
    return out


def compare(game_a, game_b=None, sigs_b=None, near_b=None, min_sim=0.7):
    ""
    Sa = build(game_a)['sigs']
    Sb = sigs_b if sigs_b is not None else build(game_b)['sigs']
    ha = {v[0] for v in Sa.values() if v[1] >= MIN_WORDS}
    Na = near_index(game_a)
    Nb = near_b if near_b is not None else near_index(game_b)
    big = {b: v for b, v in Sb.items() if v[1] >= NEAR_MIN_WORDS}
    same = {b for b, v in big.items() if v[0] in ha}
    nr = near({b: Nb[b] for b in big if b not in same and b in Nb}, Na, min_sim)
    words = lambda L: sum(big[b][1] for b in L)
    new = [b for b in big if b not in same and b not in nr]
    return {'routines': len(big), 'identical': len(same), 'near': len(nr), 'new': len(new),
            'words': words(big), 'identical_words': words(same), 'near_words': words(nr), 'new_words': words(new),
            'near_pairs': nr, 'sim_hist': [sum(1 for _b, (_a, j) in nr.items() if lo <= j < (lo + 0.1 if lo < 0.9 else 1.01)) for lo in (0.7, 0.8, 0.9)]}








KINDS = [('calls', lambda op, w: op == 18 and w & 1), ('branches', lambda op, w: op in (16, 18, 19) and not (op == 18 and w & 1)),
         ('loads', lambda op, w: 32 <= op <= 35 or 40 <= op <= 43 or op == 46), ('stores', lambda op, w: 36 <= op <= 39 or 44 <= op <= 45 or op == 47),
         ('float loads / stores', lambda op, w: 48 <= op <= 55), ('float maths', lambda op, w: op in (59, 63)),
         ('paired singles (vector maths)', lambda op, w: op == 4 or op in (56, 57, 60, 61)),
         ('compares', lambda op, w: op in (10, 11)), ('integer maths', lambda op, w: op in (7, 8, 12, 13, 14, 15, 20, 21, 23, 24, 25, 26, 27, 28, 29) or op == 31)]


def kinds(ws):
    out = {k: 0 for k, _f in KINDS}
    for w in ws:
        op = w >> 26
        for k, f in KINDS:
            if f(op, w):
                out[k] += 1
                break
    return out


def callees(addr, ws):
    out = []
    for k, w in enumerate(ws):
        if w >> 26 == 18 and w & 1 and not w & 2:
            li = w & 0x03FFFFFC
            if li & 0x02000000:
                li -= 0x04000000
            out.append((addr + 4 * k + li) & 0xFFFFFFFF)
    return out


def guest_time(prof, syms):
    ""
    import bisect
    import profreport
    S = profreport.load_syms(syms)
    addrs = [x for x, _n in S]
    byname = {n: x for x, n in S}
    base = imagebase = 0
    anchor, samples = None, []
    for ln in open(prof, errors='replace'):
        if ln.startswith('#'):
            m = re.search(r'base ([0-9a-f]+)', ln)
            if m:
                base = int(m.group(1), 16)
                mi = re.search(r'imagebase ([0-9a-f]+)', ln)
                imagebase = int(mi.group(1), 16) if mi else 0
            ma = re.match(r'# anchor (\w+) ([0-9a-f]+)', ln)
            if ma:
                anchor = (ma.group(1), int(ma.group(2), 16))
            continue
        p = ln.split()
        if len(p) in (2, 4):
            samples.append((int(p[0], 16), int(p[-1])))
    if anchor and anchor[0] in byname:
        base, imagebase = anchor[1], byname[anchor[0]]
    cnt, tot = {}, 0
    for pc, n in samples:
        i = bisect.bisect_right(addrs, pc - base + imagebase) - 1
        if i < 0:
            continue
        m = re.match(r'^f\w*?_([0-9a-f]{8})$', S[i][1])
        if m:
            g = int(m.group(1), 16)
            cnt[g] = cnt.get(g, 0) + n
            tot += n
    return {g: c / max(1, tot) for g, c in cnt.items()}


def changed(game_a, wa=None, wb=None, sigs_b=None, near_b=None, names_b=None, time_a=None, top=40, min_sim=0.7, name_b='B'):
    ""
    import addrnames
    c = compare(game_a, sigs_b=sigs_b, near_b=near_b, min_sim=min_sim) if sigs_b is not None else compare(game_a, name_b, min_sim=min_sim)
    wa = wa if wa is not None else words_of(game_a)
    Sa = build(game_a)['sigs']
    Na = addrnames.load(game_a)

    def nm_a(x):
        n = Na.name(x)
        return n if n and '+' not in n else f'f_{x:08x}'
    ha = {}
    for x, (h, n) in Sa.items():
        ha.setdefault(h, []).append(x)
    hb = {}
    for x, (h, n) in (sigs_b or {}).items():
        hb.setdefault(h, []).append(x)
    rows = []
    for b, (a, j) in c['near_pairs'].items():
        if a not in wa or b not in wb:
            continue
        ka, kb = kinds(wa[a]), kinds(wb[b])
        diff = sorted(((kb[k] - ka[k], k) for k in ka if kb[k] != ka[k]), key=lambda t: -abs(t[0]))[:4]

        def told_b(t):
            s_ = (sigs_b or {}).get(t)
            tw = ha.get(s_[0]) if s_ else None
            if tw and len(tw) == 1:
                return nm_a(tw[0])
            if t in c['near_pairs']:
                return nm_a(c['near_pairs'][t][0])
            return (names_b or {}).get(t) or f'(no match in A) f_{t:08x}'
        ca = {nm_a(t) for t in callees(a, wa[a])}
        cb = {told_b(t) for t in callees(b, wb[b])}
        t_ = (time_a or {}).get(a, 0.0)
        nm = nm_a(a)
        if nm.startswith('f_') and t_:
            nm = near_name(game_a, a) or nm
        if WAITING.match(nm if not nm.startswith('f_') else (names_b or {}).get(b) or ''):
            t_ = 0.0
        rows.append({'a': f'0x{a:08x}', 'b': f'0x{b:08x}', 'name': nm if not nm.startswith('f_') else (names_b or {}).get(b) or '', 'sim': round(j, 2),
                     'words': [len(wa[a]), len(wb[b])], 'kinds': [f'{d:+d} {k}' for d, k in diff],
                     'calls_new': sorted(cb - ca)[:6], 'calls_gone': sorted(ca - cb)[:6], 'time': round(t_, 4)})
    key = (lambda r: (-r['time'], r['sim'])) if time_a else (lambda r: (-(1 - r['sim']) * r['words'][0],))
    rows.sort(key=key)
    return c, rows[:top]


def changed_page(c, rows, a_name, b_name, profiled):
    L = [f'WHAT CHANGED - {b_name} against {a_name} (leads for {a_name}; never code to copy)',
         f'{c["routines"]} routines of >= {NEAR_MIN_WORDS} words in {b_name}: identical {c["identical"]}, changed (near twins) '
         f'{c["near"]}, new {c["new"]}.', 'Ranked by ' + (f'how much of {a_name}\'s game-code time each takes (its profile)' if profiled
                                                       else 'how much each changed (size x how unlike)') + ':', '']
    for r in rows:
        L.append(f'  {r["a"]} {r["name"] or "(no name)"} -> {b_name} {r["b"]}: {r["sim"]:.2f} alike, {r["words"][0]} -> {r["words"][1]} instructions'
                 + (f', {100 * r["time"]:.1f} % of {a_name}\'s game time' if profiled else ''))
        if r['kinds']:
            L.append(f'      instructions: {", ".join(r["kinds"])}')
        if r['calls_new']:
            L.append(f'      now also calls: {", ".join(r["calls_new"])}')
        if r['calls_gone']:
            L.append(f'      no longer calls: {", ".join(r["calls_gone"])}')
    return '\n'.join(L) + '\n'


_NI, _NN = {}, {}


def near_name(game, addr):
    ""
    import addrnames
    mine = near_index(game).get(addr)
    if mine is None:
        return None
    for g in games_here():
        if g == game:
            continue
        if g not in _NI:
            _NI[g], _NN[g] = near_index(g), addrnames.load(g)
        hit = near({addr: mine}, _NI[g]).get(addr)
        if hit:
            n = _NN[g].name(hit[0])
            if n and '+' not in n:
                return n
    return None


def other_release(dol, funcs_h):
    ""
    st = sorted(int(m, 16) for m in re.findall(r'^void f_([0-9a-f]{8})\(Ctx', open(funcs_h, errors='replace').read(), re.M))
    W = words_of(dol=dol, starts_=st)
    S = {x: (hashlib.sha1(struct.pack(f'>{len(ws)}I', *[mask(w) for w in ws])).hexdigest()[:16], len(ws)) for x, ws in W.items()}
    return W, S, near_index(None, W)












WAITING = re.compile(r'^_*(SelectThread|OSSleepThread|OSWaitForRetrace|VIWaitForRetrace|OSYieldThread|__OSReschedule|OSSuspendThread|'
                     r'OSWaitCond|OSWaitSemaphore|OSReceiveMessage|OSJamMessage|DVDCheckDisk|__OSIdle|Idle|PPCHalt)')
BUCKET_MAX = 200


def families(games=None, min_sim=0.7):
    ""
    import numpy as np
    games = games or games_here()
    N, S = {}, {}
    for g in games:
        for a, v in near_index(g).items():
            N[(g, a)] = v
        S[g] = build(g)['sigs']
    rows = NEAR_PERMS // NEAR_BANDS
    keys = list(N)
    buckets = {}
    for i, k in enumerate(keys):
        mh = N[k][1]
        for b in range(NEAR_BANDS):
            buckets.setdefault((b, mh[b * rows:(b + 1) * rows].tobytes()), []).append(i)
    parent = list(range(len(keys)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    seen = set()
    for L in buckets.values():
        if len(L) < 2 or len(L) > BUCKET_MAX:
            continue
        for x in range(len(L)):
            for y in range(x + 1, len(L)):
                i, j = L[x], L[y]
                if keys[i][0] == keys[j][0] or (i, j) in seen or find(i) == find(j):
                    continue
                seen.add((i, j))
                sa, sb = N[keys[i]][0], N[keys[j]][0]
                inter = len(np.intersect1d(sa, sb, assume_unique=True))
                if inter / (len(sa) + len(sb) - inter) >= min_sim:
                    parent[find(i)] = find(j)
    groups = {}
    for i, k in enumerate(keys):
        groups.setdefault(find(i), []).append(k)
    out = []
    for mem in groups.values():
        if len({g for g, _ in mem}) < 2:
            continue
        ver = {}
        for g, a in mem:
            ver.setdefault(S[g][a][0], []).append((g, a))
        out.append({'members': mem, 'versions': ver})
    return out


def profiles_here(games=None):
    ""
    out = {}
    for g in games or games_here():
        gd = _gd(g)
        ps = sorted(glob.glob(os.path.join(gd, 'recordings', '*.prof')), key=os.path.getmtime)
        try:
            L = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
            exe = L.get('exe', '')
        except (OSError, ValueError):
            exe = ''
        syms = next((p for p in (exe + '.syms', os.path.join(gd, os.path.basename(exe.replace('\\', '/')) + '.syms')) if exe and os.path.exists(p)), None)
        if ps and syms:
            out[g] = (ps[-1], syms)
    return out


def best(games=None, profiles=None, top=30, log=None):
    ""
    import addrnames
    games = games or games_here()
    fam = families(games)
    T = {g: guest_time(p, s) for g, (p, s) in (profiles or {}).items()}
    W = {}
    names = {g: addrnames.load(g) for g in games}
    out = []
    for f in fam:
        if len(f['versions']) < 2:
            continue
        vers = []
        for h, mem in f['versions'].items():
            g0, a0 = mem[0]
            if g0 not in W:
                W[g0] = words_of(g0)
            ws = W[g0].get(a0, ())
            vers.append({'games': sorted({g for g, _ in mem}), 'at': {g: f'0x{a:08x}' for g, a in mem}, 'words': len(ws),
                         'kinds': kinds(ws), 'time': {g: round(T[g].get(a, 0.0), 4) for g, a in mem if g in T}})
        nm = next((n for g, a in f['members'] for n in [names[g].name(a)] if n and '+' not in n), '')
        wait = bool(nm and WAITING.match(nm))
        hot = 0.0 if wait else max((t for v in vers for t in v['time'].values()), default=0.0)
        out.append({'name': nm, 'versions': sorted(vers, key=lambda v: v['words']), 'hot': hot, 'waiting': wait,
                    'games': len({g for g, _ in f['members']})})
    out.sort(key=lambda r: (-r['hot'], -len(r['versions']), -r['games']))
    return out[:top], len(fam)


def best_page(rows, nfam, profiled):
    L = [f'BEST VERSIONS ACROSS THE LIBRARY - {nfam} routine families shared by 2 or more games (near twins); '
         f'{len(rows)} shown, the ones in more than one version' + (f', ranked by the time a profiled game ({", ".join(profiled)}) spends in them'
                                                                     if profiled else ', ranked by how many versions'),
         'Each is a LEAD: read what the other version does, write our own patch for the slow game, prove it by a replay.', '']
    for r in rows:
        L.append(f'  {r["name"] or "(no name)"} - {r["games"]} games, {len(r["versions"])} versions' +
                 (' - WAITING (time here is the game idling, not slow code)' if r.get('waiting') else '') +
                 (f', up to {100 * r["hot"]:.1f} % of a game\'s game time' if r['hot'] else ''))
        base = r['versions'][0]['kinds']
        for v in r['versions']:
            dk = ', '.join(f'{v["kinds"][k] - base[k]:+d} {k}' for k in base if v['kinds'][k] != base[k])
            tm = ', '.join(f'{g} {100 * t:.1f} %' for g, t in v['time'].items() if t)
            L.append(f'      {v["words"]:5d} instructions  {", ".join(f"{g} {v[chr(97) + chr(116)][g]}" for g in v["games"][:5])}'
                     + (f'  (+{len(v["games"]) - 5} more)' if len(v['games']) > 5 else '')
                     + (f'  [{dk}]' if dk else '  [the shortest]') + (f'  time: {tm}' if tm else ''))
    return '\n'.join(L) + '\n'


def main(a):
    if not a:
        print(__doc__); return 2
    cmd = a[0]
    if cmd == 'build':
        for g in a[1:] or games_here():
            b = build(g, force=True)
            print(f'opsig: {g}: {len(b["sigs"])} routines')
        return 0
    if cmd == 'stats':
        idx = index()
        for g in games_here():
            S = build(g)['sigs']
            big = [x for x, (h, n) in S.items() if n >= MIN_WORDS]
            tw = sum(1 for x in big if len({gg for gg, _ in idx[S[x][0]]}) > 1)
            print(f'{g:20s} {len(S):6d} routines, {len(big):6d} of >= {MIN_WORDS} words, {tw:6d} with a twin in another game')
        return 0
    if cmd == 'twins' and len(a) >= 3:
        t = twins(a[1], int(a[2], 16))
        print(json.dumps({g: [f'0x{x:08x}' for x in v] for g, v in t.items()}, indent=1))
        return 0
    if cmd == 'shared':
        n = int(a[a.index('--min') + 1]) if '--min' in a else 3
        idx = index()
        rows = sorted(((len({g for g, _ in v}), h, v) for h, v in idx.items()), reverse=True)
        k = sum(1 for c, _h, _v in rows if c >= n)
        print(f'opsig: {k} routines shared by >= {n} games')
        for c, h, v in rows[:40]:
            if c >= n:
                print(f'  {c:3d} games  {h}  e.g. {v[0][0]} 0x{v[0][1]:08x}')
        return 0
    if cmd == 'guess':
        idx = index()
        for g in a[1:] or games_here():
            r = guess(g, idx)
            print(f'opsig: {g}: ' + ', '.join(f'{k} {len(v)}' for k, v in r['roles'].items()))
        return 0
    if cmd == 'compare' and len(a) >= 3:
        c = compare(a[1], a[2])
        pc = lambda k: f'{100 * c[k + "_words"] / max(1, c["words"]):.1f} %'
        print(f'opsig: {a[2]} against {a[1]}: {c["routines"]} routines of >= {NEAR_MIN_WORDS} words - identical {c["identical"]} '
              f'({pc("identical")} of the code), near twins (changed) {c["near"]} ({pc("near")}), new {c["new"]} ({pc("new")}); '
              f'near twins by similarity 0.7/0.8/0.9: {c["sim_hist"]}')
        return 0
    if cmd == 'changed' and len(a) >= 3:
        opt = lambda k: a[a.index(k) + 1] if k in a else None
        ga, gb = a[1], a[2]
        if opt('--dol') and opt('--funcs'):
            wb, sb, nb = other_release(opt('--dol'), opt('--funcs'))
        else:
            wb, sb, nb = words_of(gb), build(gb)['sigs'], near_index(gb)
        try:
            import addrnames
            NB = addrnames.load(gb)
            names_b = {x: NB.name(x) for x in sb if NB.name(x) and '+' not in NB.name(x)}
        except Exception:
            names_b = {}
        ta = guest_time(opt('--profile'), opt('--syms')) if opt('--profile') and opt('--syms') else None
        c, rows = changed(ga, wb=wb, sigs_b=sb, near_b=nb, names_b=names_b, time_a=ta, top=int(opt('--top') or 40), name_b=gb)
        page = changed_page(c, rows, ga, gb, bool(ta))
        if opt('--out'):
            open(opt('--out'), 'w', encoding='utf-8').write(page)
        print(page)
        return 0
    if cmd == 'best':
        opt = lambda k: a[a.index(k) + 1] if k in a else None
        prof = profiles_here()
        for x in [a[i + 1] for i, v in enumerate(a) if v == '--profile' and i + 1 < len(a)]:
            g, _, ps = x.partition('=')
            p, _, sy = ps.rpartition(':') if ps.count(':') > 1 or not os.path.exists(ps) else (ps, '', '')
            if p and sy:
                prof[g] = (p, sy)
        rows, n = best(profiles=prof, top=int(opt('--top') or 30))
        page = best_page(rows, n, sorted(prof))
        if opt('--out'):
            open(opt('--out'), 'w', encoding='utf-8').write(page)
        print(page)
        return 0
    if cmd == 'role' and len(a) >= 2:
        to = a[a.index('--to') + 1] if '--to' in a else None
        r = role_guesses(a[1], to)
        print(json.dumps({g: [{**c, 'addr': f'0x{c["addr"]:08x}', 'from': [c['from'][0], f'0x{c["from"][1]:08x}', c['from'][2]]}
                              for c in L] for g, L in r.items()}, indent=1))
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
