#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all --family env: -"""
































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, json, os, re, statistics, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
NOTES = os.environ.get('NOTES', 'notes')
STATE = os.path.join(ROOT, 'build', 'oplearn')
SNAP = os.path.join(STATE, 'known.json')
LOG = os.path.join(STATE, 'log.json')
ROLEFILE = os.path.join(ROOT, 'config', 'operator_roles.json')
FEED_BASE = 722
PREDICT_BASE = 964
KEEP_MEDIAN = 0.10
KEEP_WORST = 0.25
MIN_MEMBERS = 5
KNN = 15
MIN_INSNS = 16
TOPM = 5
GUESS_MIN = -0.05
GUESSES = 8
NAMED_KEEP = 40



FAMILIES = {
    'camera': ('the game camera: where the view is, what it looks at', r'camera|dcam|(^|_)cam(_|[A-Z0-9])'),
    'cull_frustum': ('deciding what is in view (culling, the view frustum, clipping)', r'frustum|cull|(^|_)clip(_|[A-Z])|visib'),
    'collision': ('collision: what touches what, the ground, walls, rays', r'collision|collide|(^|_)coll(_|[A-Z])|hitcheck|chkcol|(^|_)bgs|dbgw|raycast|linecheck'),
    'sound_engine': ('the game\'s own sound code (effects, music sequences)', r'(^|_)snd|sound|audio|jaudio|(^|_)se_|(^|_)bgm|sfx|(^|_)seq(_|[A-Z])'),
    'particle': ('particle effects and emitters', r'particle|emitter|(^|_)jpa|(^|_)ptcl'),
    'shadow': ('shadows', r'shadow'),
    'lighting': ('the game\'s lights', r'light'),
    'text_message': ('fonts, on-screen text and message boxes', r'font|(^|_)msg|message|(^|_)text(_|[A-Z])'),
    'animation': ('skeletal animation (joints, motions)', r'anim|motion|(^|_)joint|skelet'),
    'memory_card': ('saving / loading on the memory card', r'memcard|(^|_)card(_|[A-Z])|savedata|(^|_)save(_|[A-Z])'),
    'controller': ('reading the controller, rumble', r'(^|_)pad(_|[A-Z])|controller|rumble'),
    'heap': ('the game\'s own memory heaps', r'heap|(^|_)alloc|(^|_)free(_|[A-Z])'),
}


def _json(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return default


def _save(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    json.dump(obj, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, p)



def entries_02(notes=None):
    ""
    p = os.path.join(notes or NOTES, '02_PITFALLS_AND_FIXES.md')
    if not os.path.exists(p):
        return []
    t = open(p, encoding='utf-8', errors='replace').read()


    ms = list(re.finditer(r'^(?:(\d+)\. \*\*|#{2,4} #(\d+)\b ?)(.*)$', t, re.M))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(t)
        nxt = re.search(r'^#{1,4} (?!#\d)', t[m.end():end], re.M)
        body = t[m.start():m.end() + nxt.start()] if nxt else t[m.start():end]
        out.append((int(m.group(1) or m.group(2)), m.group(3), body))
    return out


def feed_problems(notes=None):
    ""
    out = []
    for n, first, body in entries_02(notes):
        if n >= FEED_BASE and not re.search(r'\bOperator:\s*\S', body):
            out.append(f'02 #{n} does not say what the Operator learns - add "Operator: <what it learns>" or '
                       f'"Operator: none - <why>": {first[:70]}')
        elif n >= PREDICT_BASE:
            line = re.search(r'\bOperator:\**\s*(.*)', body).group(1)
            named = re.findall(r'\bP\d+\b', line)
            if not named and not re.match(r'\**\s*none\b', line, re.I):
                out.append(f'02 #{n}: its Operator line names no prediction - add one (opscore.py add ...) and write '
                           f'"Operator: ... (P<n>)", or "Operator: none - <why>": {first[:60]}')
            else:
                import opscore
                have = opscore.ids()
                out += [f'02 #{n}: prediction {x} is not in config/operator_predictions.json' for x in named if x not in have]
    return out


def case_problems():
    ""
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'config', '*.bugs.json'))):
        j = _json(p)
        if not isinstance(j, dict) or not isinstance(j.get('bugs'), list):
            out.append(f'{os.path.basename(p)}: the case library cannot read it (no "bugs" list)')
            continue
        for b in j['bugs']:
            if not (b.get('symptom') or '').strip():
                out.append(f'{os.path.basename(p)} {b.get("id", "?")}: no symptom - the Operator cannot match it to a new problem')
    return out



def snapshot(libs):
    ""
    import sentinel_operator as so
    k = {}
    for lib in libs:
        for e in lib['entries']:
            key = f'{lib["game"]}|{e["role"]}|{e["addr"] or "-"}'
            if key not in k or so.SURE.index(e['sure']) < so.SURE.index(k[key]):
                k[key] = e['sure']
    return {'findings': k, 'cases': sorted(f'{c["game"]}|{c["id"]}' for c in so.cases()),
            'roles': sorted(kept_roles()),
            'lessons': sorted(n for n, _f, body in entries_02() if n >= FEED_BASE
                              and not re.search(r'\bOperator:\**\s*\**\s*none\b', body, re.I))}


def compare(old, new):
    ""
    import sentinel_operator as so
    of, nf = (old or {}).get('findings', {}), new['findings']
    newf = sorted(k for k in nf if k not in of and nf[k] != 'refuted')
    surer = sorted(k for k in nf if k in of and of[k] in so.SURE and nf[k] in so.SURE and so.SURE.index(nf[k]) < so.SURE.index(of[k]))
    return {'new': newf, 'surer': surer,
            'cases': sorted(set(new['cases']) - set((old or {}).get('cases', []))),
            'roles': sorted(set(new['roles']) - set((old or {}).get('roles', []))),

            'lessons': sorted(set(new.get('lessons', [])) - set(old['lessons'])) if old and 'lessons' in old else []}


def lesson_line(stage, d, first=False):
    def roles(keys):
        c = {}
        for k in keys:
            r = k.split('|')[1]
            c[r] = c.get(r, 0) + 1
        return ', '.join(f'{r} {n}' for r, n in sorted(c.items(), key=lambda x: -x[1])[:6])
    if first:
        return f'the Operator learned ({stage}): first look - it now knows {len(d["new"])} finding(s) and {len(d["cases"])} case(s)'
    parts = []
    if d['new']:
        parts.append(f'{len(d["new"])} new finding(s) ({roles(d["new"])})')
    if d['surer']:
        parts.append(f'{len(d["surer"])} now surer ({roles(d["surer"])})')
    if d['cases']:
        parts.append(f'{len(d["cases"])} new case(s)')
    if d['roles']:
        parts.append('new role(s): ' + ', '.join(d['roles']))
    if d.get('lessons'):
        parts.append(f'{len(d["lessons"])} lesson(s) written (02 #{min(d["lessons"])}-#{max(d["lessons"])})')
    return f'the Operator learned ({stage}): ' + ('; '.join(parts) if parts else 'nothing new this time')


def after(stage, games=None):
    ""
    import sentinel_operator as so
    gs = games or so.games_here()
    libs = []
    for g in gs:
        try:
            libs.append(so.collect(g))
        except Exception as ex:
            so.say(f'{g}: could not be read ({ex})')
    if games is None:
        so.build_index(libs)
    old = _json(SNAP)
    new = snapshot(libs)
    if games is not None and old:
        mine = {f'{g}|' for g in gs}
        keep = {k: v for k, v in old.get('findings', {}).items() if not any(k.startswith(m) for m in mine)}
        keep.update(new['findings'])
        new['findings'] = keep
    d = compare(old, new)
    line = lesson_line(stage, d, first=old is None)
    _save(SNAP, new)
    log = _json(LOG, []) or []
    try:
        import opscore
        line += ' | ' + opscore.score_lines()[0] + '; ' + opscore.ledger_line()
    except Exception as ex:
        line += f' | scoreboard: could not look ({type(ex).__name__})'
    log.append({'when': time.strftime('%Y-%m-%d %H:%M'), 'stage': stage, 'line': line,
                'new': d['new'][:200], 'surer': d['surer'][:200], 'cases': d['cases'], 'roles': d['roles']})
    _save(LOG, log[-200:])
    return line


def after_quiet(stage, games=None):
    ""
    if os.environ.get('OPLEARN') == '0':
        return f'the Operator learned ({stage}): not asked (OPLEARN=0)'
    try:
        return after(stage, games)
    except Exception as ex:
        return f'the Operator learned ({stage}): could not look ({type(ex).__name__}: {ex})'







INSN = re.compile(r'/\* ([0-9a-f]{8}) ([0-9a-f]{8}) \*/')
FNHEAD = re.compile(r'^void f_([0-9a-f]{8})\(Ctx \*c\) \{')
X31 = {28: 'logic', 60: 'logic', 124: 'logic', 284: 'logic', 316: 'logic', 412: 'logic', 444: 'logic', 476: 'logic',
       24: 'bits', 536: 'bits', 792: 'bits', 824: 'bits', 26: 'bits', 235: 'muldiv', 491: 'muldiv', 459: 'muldiv',
       75: 'muldiv', 11: 'muldiv', 23: 'load', 87: 'load', 279: 'load', 343: 'load', 55: 'load', 119: 'load', 151: 'store',
       215: 'store', 407: 'store', 183: 'store', 247: 'store', 535: 'fload', 599: 'fload', 663: 'fstore', 727: 'fstore',
       339: 'spr', 467: 'spr', 371: 'spr', 0: 'cmp', 32: 'cmp'}


def insn_class(w):
    ""
    op = w >> 26
    if op in (4, 56, 57, 60, 61):
        return 'ps'
    if 48 <= op <= 51:
        return 'fload'
    if 52 <= op <= 55:
        return 'fstore'
    if op == 59:
        x = (w >> 1) & 0x1f
        return 'fdiv' if x in (18, 22, 24) else 'fmadd' if 28 <= x <= 31 else 'farith'
    if op == 63:
        x, x5 = (w >> 1) & 0x3ff, (w >> 1) & 0x1f
        if x in (0, 32):
            return 'fcmp'
        if x in (12, 14, 15):
            return 'fconv'
        if x5 in (18, 22, 26):
            return 'fdiv'
        return 'fmadd' if 28 <= x5 <= 31 else 'farith'
    if op in (32, 33, 34, 35, 40, 41, 42, 43, 46):
        return 'load'
    if op in (36, 37, 38, 39, 44, 45, 47):
        return 'store'
    if op == 16:
        return 'branch'
    if op == 18:
        return 'call' if w & 1 else 'jump'
    if op == 19:
        return 'indirect' if ((w >> 1) & 0x3ff) == 528 else 'branch'
    if op in (10, 11):
        return 'cmp'
    if op in (24, 25, 26, 27, 28, 29):
        return 'logic'
    if op in (20, 21, 23):
        return 'bits'
    if op == 7:
        return 'muldiv'
    if op == 31:
        return X31.get((w >> 1) & 0x3ff, 'arith')
    return 'arith'


def shapes(game):
    ""
    import opfinger
    stamp = opfinger._stamp(game)
    cp = os.path.join(STATE, f'shape_{game}.json')
    j = _json(cp)
    if j and j.get('stamp') == stamp:
        return {int(a, 16): v for a, v in j['shapes'].items()}
    out, cur, seen = {}, None, set()
    for p in sorted(glob.glob(os.path.join(opfinger._src(game), 'code_*.c'))):
        for ln in open(p, encoding='utf-8', errors='replace'):
            m = FNHEAD.match(ln)
            if m:
                cur = int(m.group(1), 16); out.setdefault(cur, {}); seen = set(); continue
            if cur is None or '/*' not in ln:
                continue
            for a, w in INSN.findall(ln):
                if a in seen:
                    continue
                seen.add(a)
                k = insn_class(int(w, 16))
                out[cur][k] = out[cur].get(k, 0) + 1
    _save(cp, {'stamp': stamp, 'shapes': {f'{a:08x}': v for a, v in out.items()}})
    return out


def shape_fp(sh, a, calls, w_own=3.0, w_callee=1.5):
    ""
    fp = {}
    own = sh.get(a) or {}
    n = sum(own.values())
    if n:
        for k, v in own.items():
            fp['op:' + k] = w_own * v / n
        fp['size:%d' % min(12, n.bit_length())] = 0.5
    agg = {}
    for c in calls.get(a, ()):
        for k, v in (sh.get(c) or {}).items():
            agg[k] = agg.get(k, 0) + v
    m = sum(agg.values())
    if m:
        for k, v in agg.items():
            fp['callee:' + k] = w_callee * v / m
    return fp


class Senses:
    ""
    def __init__(self, game):
        import opfinger
        self.G = opfinger.Game(game)
        self.sh = shapes(game)
        self.calls = self.G.calls

    def fp(self, a):
        f = dict(self.G.fingerprint(a))
        f.update(shape_fp(self.sh, a, self.calls))


        for c in list(self.G.callers.get(a, ()))[:8]:
            for k, d in self.G.reach(c).items():
                key = 'up:' + k
                f[key] = max(f.get(key, 0), 0.5 / d)
        return f

    def own(self):
        return self.G.own()



def named_games():
    ""
    import addrnames
    import opfinger
    import sentinel_operator as so
    out = {}
    for g in so.games_here():
        try:
            n = addrnames.load(g)
        except Exception:
            continue
        sdk = set(opfinger.sdk_names(g))
        tab = {a: nm for a, nm in (n.tab.get('') or {}).items() if a not in sdk}
        if len(tab) >= 1000:
            out[g] = tab
    return out


def members(tab, rx):
    r = re.compile(rx, re.I)
    return sorted(a for a, nm in tab.items() if r.search(nm))


class Space:
    ""

    def __init__(self, games):
        import numpy as np
        self.np = np
        self.games, self.addrs, rows, vocab = [], [], [], {}
        for g in games:
            S = Senses(g)
            for a in S.own():
                if sum((S.sh.get(a) or {}).values()) < MIN_INSNS:
                    continue
                f = S.fp(a)
                if not f:
                    continue
                rows.append({vocab.setdefault(k, len(vocab)): v for k, v in f.items()})
                self.games.append(g); self.addrs.append(a)
        X = np.zeros((len(rows), len(vocab)), dtype=np.float32)
        for i, r in enumerate(rows):
            for j, v in r.items():
                X[i, j] = v
        X /= np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-9)
        self.X, self.G, self.A = X, np.array(self.games), np.array(self.addrs, dtype=np.int64)
        self._nn = {}

    def neighbours(self, game, refs, k=KNN):
        ""

        key = (game, tuple(sorted(refs)))
        if key not in self._nn:
            np = self.np
            q = np.where(self.G == game)[0]
            r = np.where(np.isin(self.G, list(refs)))[0]
            R = self.X[r]
            idx = np.zeros((len(q), k), dtype=np.int64)
            sim = np.zeros((len(q), k), dtype=np.float32)
            for s in range(0, len(q), 2048):
                m = self.X[q[s:s + 2048]] @ R.T
                part = np.argpartition(-m, k, axis=1)[:, :k]
                idx[s:s + 2048] = r[part]
                sim[s:s + 2048] = np.take_along_axis(m, part, axis=1)
            self._nn[key] = (q, idx, sim)
        return self._nn[key]

    def scores(self, game, refs, label, m=TOPM):
        ""



        np = self.np
        q, idx, sim = self.neighbours(game, refs)
        base = -np.sort(-sim, axis=1)[:, :m].mean(axis=1)
        L = np.where(np.isin(self.G, list(refs)) & (label == 1))[0]
        if not len(L):
            return q, np.full(len(q), -1.0, dtype=np.float32)
        lab = np.zeros(len(q), dtype=np.float32)
        mm = min(m, len(L))
        for s in range(0, len(q), 4096):
            x = self.X[q[s:s + 4096]] @ self.X[L].T
            lab[s:s + 4096] = -np.sort(-x, axis=1)[:, :mm].mean(axis=1) if x.shape[1] > mm else x.mean(axis=1)
        return q, lab - base


def test_family(name, rx, named, space):
    ""
    np = space.np
    label = np.zeros(len(space.A), dtype=np.float32)
    per = {}
    for g, tab in named.items():
        ms = set(members(tab, rx))
        rows = (space.G == g) & np.isin(space.A, list(ms) or [-1])
        label[rows] = 1
        if rows.sum() >= MIN_MEMBERS:
            per[g] = int(rows.sum())
    res = {'role': name, 'what': FAMILIES.get(name, ('', ''))[0], 'regex': rx, 'when': time.strftime('%Y-%m-%d %H:%M'),
           'games': per, 'heldout': {}, 'kept': False}
    if len(per) < 2:
        res['why'] = f'named in {len(per)} game(s) - needs 2 to learn in one and test in another'
        return res, label
    from scipy.stats import rankdata
    for g in per:
        rows, sc = space.scores(g, [o for o in named if o != g], label)
        ranks = rankdata(-sc) - 1
        pct = ranks[label[rows] == 1] / max(1, len(sc))
        res['heldout'][g] = round(float(np.median(pct)), 4) if len(pct) else 1.0
    meds = list(res['heldout'].values())
    res['median'] = round(statistics.median(meds), 4)
    res['worst'] = round(max(meds), 4)
    good = sum(1 for v in meds if v <= KEEP_WORST)
    res['kept'] = res['median'] <= KEEP_MEDIAN and good * 3 >= len(meds) * 2
    res['why'] = (f'kept: the hidden games\' {name} routines rank in the top {res["median"] * 100:.1f} % (median; chance 50 %)'
                  if res['kept'] else
                  f'rejected: median {res["median"] * 100:.1f} %, {good} of {len(meds)} games in the top {KEEP_WORST * 100:.0f} % (needs <= {KEEP_MEDIAN * 100:.0f} % and 2 of 3)')
    return res, label


def guesses(name, rx, named, space, label):
    ""
    np = space.np
    out = {}
    for g in sorted(set(space.games)):
        if g in named:
            out[g] = [[f'{a:08x}', 1.0, 'named'] for a in members(named[g], rx)[:NAMED_KEEP]]
            continue
        rows, sc = space.scores(g, list(named), label)
        best = np.argsort(-sc)[:GUESSES]
        A = space.A[rows]
        out[g] = [[f'{int(A[i]):08x}', round(float(sc[i]), 3), 'guess'] for i in best if sc[i] >= GUESS_MIN]
    return out


def grow(only=None):
    import sentinel_operator as so
    named = named_games()
    space = Space(so.games_here())
    old = _json(ROLEFILE, {}) or {}
    roles = {}
    for name, (what, rx) in FAMILIES.items():
        if only and name != only:
            if name in old.get('roles', {}):
                roles[name] = old['roles'][name]
            continue
        r, label = test_family(name, rx, named, space)
        if r['kept']:
            gz = guesses(name, rx, named, space, label)
            _save(os.path.join(STATE, f'grown_{name}.json'), gz)
            r['found_in'] = sum(1 for v in gz.values() if v)
        roles[name] = r
        print(f'  {name:14} {r["why"]}' + ('  per game: ' + ', '.join(f'{g} {v * 100:.1f}%' for g, v in r['heldout'].items()) if r['heldout'] else ''))
    out = {'about': 'roles the Operator proposed itself (tools/oplearn.py grow): routine-name families tested held-out '
                    '(nearest neighbours in the other named games); kept = the hidden games\' members rank near the top',
           'named_games': sorted(named), 'roles': roles}


    for name, r in roles.items():
        o = (old.get('roles') or {}).get(name)
        if o and {k: v for k, v in o.items() if k != 'when'} == {k: v for k, v in r.items() if k != 'when'}:
            r['when'] = o.get('when', r.get('when'))
    if out != old:
        _save(ROLEFILE, out)
    k = [n for n, r in roles.items() if r.get('kept')]
    print(f'oplearn: {len(k)} role(s) kept ({", ".join(k) or "none"}), {len(roles) - len(k)} rejected; named games: {", ".join(sorted(named))}')
    return out


def kept_roles():
    return {n: r for n, r in ((_json(ROLEFILE, {}) or {}).get('roles') or {}).items() if r.get('kept')}


def grown_entries(game):
    ""
    out = []
    for name, r in kept_roles().items():
        gz = _json(os.path.join(STATE, f'grown_{name}.json'), {}) or {}
        for addr, score, sure in gz.get(game, []):
            ev = (f'named routine in the {name} family (oplearn grow)' if sure == 'named' else
                  f'fingerprint like the named games\' {name} routines: score {score} (held-out median {r.get("median", 0) * 100:.1f} %)')
            out.append({'role': name, 'addr': addr, 'how': 'grown', 'evidence': ev, 'sure': sure})
    return out


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'check' and len(a) == 1:
        p = feed_problems() + case_problems()
        for x in p:
            print('  FAIL ' + x)
        print(f'oplearn: {"FAIL" if p else "PASS"} - {len(p)} problem(s) (02 entries from #{FEED_BASE} say what the Operator learns; every postmortem is a case)')
        return 1 if p else 0
    if a[0] == 'after' and len(a) == 2:
        print(after(a[1]))
        return 0
    if a[0] == 'grow':
        grow(a[a.index('--family') + 1] if '--family' in a else None)
        return 0
    if a[0] == 'roles' and len(a) == 1:
        j = _json(ROLEFILE, {}) or {}
        for n, r in (j.get('roles') or {}).items():
            print(f'  {n:14} {"KEPT    " if r.get("kept") else "rejected"} {r.get("why", "")}')
        return 0
    if a[0] == 'log' and len(a) == 1:
        for e in (_json(LOG, []) or [])[-15:]:
            print(f'  {e["when"]}  {e["line"]}')
        return 0
    sys.stderr.write('oplearn: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
