#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --top env: -"""




















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, hashlib, json, os, re, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
CACHE = os.path.join(ROOT, 'build', 'operator')
FN = re.compile(r'^void f_([0-9a-f]{8})\(Ctx \*c\) \{', re.M)
CALL = re.compile(r'\bf_([0-9a-f]{8})\(c\)')
HILO = re.compile(r'R\((\d+)\) = 0x([0-9a-f]{4})0000u;|R\((\d+)\) = R\((\d+)\) \+ 0x([0-9a-f]{8})u;')
SDA = re.compile(r'R\(\d+\) = R\((13|2)\) \+ 0x([0-9a-f]{8})u;')
DEPTH, UP = 3, 2
WORDS = ('movie', 'video', 'thp', 'film', 'music', 'song', 'sound', 'bgm', 'seq', 'stream', 'save', 'card', 'level', 'stage',
         'map', 'load', 'menu', 'title', 'debug', 'pad', 'font', 'texture')


def _src(game):
    import sentinel_operator
    return os.path.join(sentinel_operator.gdir(game), 'src')


def _stamp(game):
    h = hashlib.sha1()
    for p in sorted(glob.glob(os.path.join(_src(game), 'code_*.c'))):
        st = os.stat(p); h.update(f'{os.path.basename(p)}:{st.st_size}:{int(st.st_mtime)}'.encode())
    return h.hexdigest()


def _image(game):
    import elfimg
    import sentinel_operator
    L = json.load(open(os.path.join(sentinel_operator.gdir(game), 'launch.json'), encoding='utf-8'))
    dol = next((a for a in L.get('args', []) if a.lower().endswith('.dol')), None)
    return elfimg.Image(dol) if dol and os.path.exists(dol) else None


def _cstr(img, a):
    s = img.section_at(a) if img else None
    if not s or s.exec or s.nobits:
        return None
    off = a - s.addr; b = s.data[off: off + 96]; z = b.find(b'\0')
    if z < 4 or not all(32 <= c < 127 for c in b[:z]):
        return None
    return b[:z].decode('latin-1')


def analyse(game):
    ""
    os.makedirs(CACHE, exist_ok=True)
    cp, stamp = os.path.join(CACHE, game + '.json'), _stamp(game)
    try:
        c = json.load(open(cp, encoding='utf-8'))
        if c.get('stamp') == stamp:
            return {'calls': {int(k): v for k, v in c['calls'].items()}, 'strings': {int(k): v for k, v in c['strings'].items()}}
    except (OSError, ValueError, KeyError):
        pass
    files = sorted(glob.glob(os.path.join(_src(game), 'code_*.c')))
    img, sda = _image(game), {}
    for p in files[:2]:
        tx = open(p, errors='replace').read()
        for r in ('13', '2'):
            m = re.search(r'R\(' + r + r'\) = 0x([0-9a-f]{4})0000u;[\s\S]{0,200}?R\(' + r + r'\) = R\(' + r + r'\) \| 0x([0-9a-f]+)u;', tx)
            if m and r not in sda:
                sda[r] = (int(m.group(1), 16) << 16) | int(m.group(2), 16)
    calls, strings = {}, {}
    for p in files:
        t = open(p, errors='replace').read()
        ms = list(FN.finditer(t))
        for i, m in enumerate(ms):
            body = t[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(t)]
            a = int(m.group(1), 16)
            calls[a] = sorted({int(x, 16) for x in CALL.findall(body)} - {a})
            ss, hi = set(), {}
            for mm in HILO.finditer(body):
                if mm.group(1) is not None:
                    hi[mm.group(1)] = int(mm.group(2), 16) << 16
                elif mm.group(4) in hi:
                    s = _cstr(img, (hi[mm.group(4)] + int(mm.group(5), 16)) & 0xffffffff)
                    if s:
                        ss.add(s)
            for mm in SDA.finditer(body):
                if mm.group(1) in sda:
                    s = _cstr(img, (sda[mm.group(1)] + int(mm.group(2), 16)) & 0xffffffff)
                    if s:
                        ss.add(s)
            if ss:
                strings[a] = sorted(ss)
    json.dump({'stamp': stamp, 'calls': calls, 'strings': strings}, open(cp, 'w', encoding='utf-8'))
    return {'calls': calls, 'strings': strings}


def sdk_names(game):
    ""
    import addrnames
    out = {}
    for g in addrnames.aliases(game):
        p = os.path.join(ROOT, 'config', g + '.sdk.names')
        if os.path.exists(p):
            for ln in open(p, errors='replace'):
                m = re.match(r'\s*([0-9a-fA-F]{8})\s+(\S+)', ln)
                if m:
                    out.setdefault(int(m.group(1), 16), m.group(2))
    return out


class Game:
    def __init__(self, game):
        a = analyse(game)
        self.game, self.calls, self.strings, self.sdk = game, a['calls'], a['strings'], sdk_names(game)
        self.callers = {}
        for f, cs in self.calls.items():
            for c in cs:
                self.callers.setdefault(c, set()).add(f)

    def reach(self, a):
        seen, frontier, out = {a}, {a}, {}
        for d in range(1, DEPTH + 1):
            nxt = set()
            for f in frontier:
                for c in self.calls.get(f, ()):
                    if c in seen:
                        continue
                    seen.add(c); nxt.add(c)
                    if c in self.sdk:
                        out.setdefault(self.sdk[c], d)
            frontier = {x for x in nxt if x not in self.sdk}
        return out

    def text(self, a):
        fs, level = {a}, {a}
        for _ in range(UP):
            level = set().union(*[self.callers.get(f, set()) for f in level]) if level else set()
            fs |= level
        return sorted(set().union(*[set(self.strings.get(f, ())) for f in fs]))

    def fingerprint(self, a):
        fp = {'sdk:' + k: 1.0 / d for k, d in self.reach(a).items()}
        for s in self.text(a):
            low = s.lower()
            m = re.search(r'\.([a-z0-9]{2,4})$', low)
            if m:
                fp['ext:' + m.group(1)] = max(fp.get('ext:' + m.group(1), 0), 2.0)
            for w in WORDS:
                if w in low:
                    fp['word:' + w] = max(fp.get('word:' + w, 0), 1.0)
        return fp

    def own(self):
        return [a for a in self.calls if a not in self.sdk]


def similarity(f, proto):
    keys = set(f) | set(proto)
    num = sum(min(f.get(k, 0), proto.get(k, 0)) for k in keys)
    den = sum(max(f.get(k, 0), proto.get(k, 0)) for k in keys)
    return num / den if den else 0.0


def labelled(role, games=None):
    ""
    import sentinel_operator
    out = {}
    for g in games or sentinel_operator.games_here():
        e = sentinel_operator.lookup(g, role)
        if e and e.get('addr') and e['sure'] in ('proven', 'learned', 'seen'):
            out[g] = int(e['addr'], 16)
    return out


def prototype(role, exclude=(), games=None, cache=None):
    lab = {g: a for g, a in labelled(role, games).items() if g not in exclude}
    proto, n = {}, 0
    for g, a in lab.items():
        G = cache[g] if cache is not None and g in cache else Game(g)
        if cache is not None:
            cache[g] = G
        if a not in G.calls:
            continue
        n += 1
        for k, v in G.fingerprint(a).items():
            proto[k] = proto.get(k, 0) + v
    return {k: v / n for k, v in proto.items()} if n else {}, n


def rank(game, role, top=20, cache=None, exclude_self=True):
    proto, n = prototype(role, exclude=(game,) if exclude_self else (), cache=cache)
    if not n:
        return [], 0
    G = cache[game] if cache is not None and game in cache else Game(game)
    sc = sorted(((similarity(G.fingerprint(a), proto), a) for a in G.own()), reverse=True)
    return sc[:top] if top else sc, n


def heldout(role):
    ""
    cache, out = {}, []
    for g, a in sorted(labelled(role).items()):
        G = cache.setdefault(g, Game(g))
        if a not in G.calls:
            out.append((g, a, None, len(G.calls), 0)); continue
        sc, n = rank(g, role, top=0, cache=cache)
        pos = next((i + 1 for i, (_s, x) in enumerate(sc) if x == a), None)
        out.append((g, a, pos, len(sc), n))
    return out


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'rank' and len(a) >= 3:
        top = int(a[a.index('--top') + 1]) if '--top' in a else 20
        sc, n = rank(a[1], a[2], top)
        if not n:
            print(f'opfinger: no other game knows a {a[2]} yet - nothing to learn from'); return 1
        for s, x in sc:
            print(f'  {x:08x}  {s:.3f}')
        print(f'opfinger: {a[2]} prototype from {n} other game(s)')
        return 0
    if a[0] == 'heldout' and len(a) == 2:
        for g, x, pos, tot, n in heldout(a[1]):
            print(f'  {g:18} {x:08x}  ' + (f'ranked {pos} of {tot} (learned from {n})' if pos else
                                            'a Nintendo SDK routine (named already)' if n else 'not in the main program (a module)'))
        return 0
    if a[0] == 'show' and len(a) == 3:
        G = Game(a[1])
        fp = G.fingerprint(int(a[2], 16))
        for k, v in sorted(fp.items(), key=lambda kv: -kv[1]):
            print(f'  {v:.2f}  {k}')
        return 0
    sys.stderr.write('opfinger: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
