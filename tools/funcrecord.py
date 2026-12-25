#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --since env: -"""



















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import bisect, collections, glob, json, os, re, subprocess, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
STORE = os.path.join(ROOT, 'config', 'engine_functions.json')
DEF_RE = re.compile(r'^(?:static\s+|inline\s+|extern\s+|const\s+|unsigned\s+|signed\s+|struct\s+\w+\s*\*?\s*)*'
                    r'[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*\{?\s*(?:/\*.*)?$')
ONE_RE = re.compile(r'^[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*\{.*\}\s*(?:/\*.*)?$')
NOT_FN = {'if', 'for', 'while', 'switch', 'return', 'sizeof', 'do', 'else'}


def runtime_functions(root=ROOT):
    ""

    out = {}
    for f in sorted(glob.glob(os.path.join(root, 'runtime', '*.c')) + glob.glob(os.path.join(root, 'runtime', '*.inc'))):
        lines = open(f, errors='replace').read().split('\n')
        i = 0
        while i < len(lines):
            l = lines[i]
            ok = l and not l[0].isspace() and not l.startswith(('#', '/', '}', '"'))
            m1 = ONE_RE.match(l) if ok else None
            if m1 and m1.group(1) not in NOT_FN and '=' not in l.split('(')[0]:
                out.setdefault(m1.group(1), (os.path.relpath(f, root), i + 1, i + 1)); i += 1; continue
            m = DEF_RE.match(l) if ok else None
            if m and m.group(1) not in NOT_FN and ('{' in l or (i + 1 < len(lines) and lines[i + 1].startswith('{'))):
                j = i + 1
                if l.rstrip().endswith('}') and l.count('{') == l.count('}'):
                    j = i
                else:
                    while j < len(lines) and lines[j] != '}':
                        j += 1
                out.setdefault(m.group(1), (os.path.relpath(f, root), i + 1, j + 1))
                i = j + 1
                continue
            i += 1
    return out


def callers(root=ROOT, fns=None):
    ""


    fns = fns or runtime_functions(root)
    names = set(fns)
    texts = {}
    for n, (f, a, b) in fns.items():
        texts.setdefault(f, open(os.path.join(root, f), errors='replace').read().split('\n'))
    out = collections.defaultdict(set)
    word = re.compile(r'\b([A-Za-z_]\w*)\b')
    for n, (f, a, b) in fns.items():
        body = '\n'.join(texts[f][a:b])
        for c in set(word.findall(body)) & names:
            if c != n:
                out[c].add(n)
    return out


def reach(fn, cl, depth=4):
    ""
    seen, edge = {fn}, {fn}
    for _ in range(depth):
        edge = {c for e in edge for c in cl.get(e, ())} - seen
        seen |= edge
    return seen


def read_pair(prof, syms):
    ""
    import profreport
    head = {}
    for l in open(prof, errors='replace'):
        if not l.startswith('#'):
            break
        p = l.split()
        if len(p) >= 3 and p[1] == 'sentinel-profile':
            head['base'] = int(p[p.index('base') + 1], 16); head['image'] = int(p[p.index('imagebase') + 1], 16)
        elif len(p) >= 4 and p[1] == 'anchor':
            head['anchor'] = (p[2], int(p[3], 16))
    sy = profreport.load_syms(syms)
    if not sy or 'base' not in head:
        return None
    addrs = [a for a, _ in sy]
    names = dict((n, a) for a, n in sy)
    if 'anchor' not in head or head['anchor'][0] not in names:
        return None
    an, aa = head['anchor']
    pe = 0x140000000 if names[an] >= 0x140000000 else 0
    if names[an] - pe != aa - head['base']:
        return None
    shift = names[an] - aa
    known = runtime_functions()
    cnt = collections.Counter()
    for l in open(prof, errors='replace'):
        if l.startswith('#'):
            continue
        p = l.split()
        if len(p) < 4:
            continue
        rel = int(p[0], 16) + shift
        i = bisect.bisect_right(addrs, rel) - 1
        if i >= 0 and rel - addrs[i] < 0x100000:
            n = sy[i][1]
            if n in known:
                cnt[n] += int(p[3])
    return dict(cnt)


def cloud_name(game):
    try:
        import gamelist
        for x in gamelist.games():
            if game in (x.get('pc'), x.get('cloud')):
                return x['cloud']
    except Exception:
        pass
    return game


def load(store=STORE):
    try:
        return json.load(open(store))
    except (OSError, ValueError):
        return {'_doc': 'tools/funcrecord.py: the runtime functions each game runs (from its sampling profiles; a union)', 'games': {}}


def record(game, pairs, store=STORE):
    d = load(store)
    g = cloud_name(game)
    got, refused = set(), []
    for prof, syms in pairs:
        c = read_pair(prof, syms)
        if c is None:
            refused.append(os.path.basename(prof)); continue
        got |= set(c)
    if not got:
        return 0, refused
    e = d['games'].setdefault(g, {'functions': []})
    e['functions'] = sorted(set(e['functions']) | got)
    e['runs'] = e.get('runs', 0) + len(pairs) - len(refused)
    e['last'] = time.strftime('%Y-%m-%d %H:%M')
    json.dump(d, open(store, 'w'), indent=1, sort_keys=True)
    open(store, 'a').write('\n')
    return len(got), refused


def merge(pc_file, store=STORE):
    ""
    d, n = load(store), 0
    for g, e in (json.load(open(pc_file)).get('games') or {}).items():
        c = cloud_name(g)
        x = d['games'].setdefault(c, {'functions': []})
        new = set(e.get('functions', [])) - set(x['functions'])
        x['functions'] = sorted(set(x['functions']) | new)
        x['runs'] = x.get('runs', 0) + e.get('runs', 0); x['last'] = e.get('last', x.get('last', ''))
        n += bool(new)
    json.dump(d, open(store, 'w'), indent=1, sort_keys=True)
    open(store, 'a').write('\n')
    return n


def changed(since, root=ROOT, git=subprocess.run):
    ""

    r = git(['git', 'diff', '-U0', since, 'HEAD', '--', 'runtime'], cwd=root, capture_output=True, text=True)
    fns = runtime_functions(root)
    spans = collections.defaultdict(list)
    for n, (f, a, b) in fns.items():
        spans[f].append((a, b, n))
    hit, other, cur = set(), [], None
    for l in r.stdout.split('\n'):
        if l.startswith('+++ '):
            cur = l[6:] if l.startswith('+++ b/') else None
        m = re.match(r'@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@', l)
        if m and cur:
            a, n = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
            for ln in range(a, a + max(n, 1)):
                inside = [nm for s, e, nm in spans.get(cur, []) if s <= ln <= e]
                if inside:
                    hit.add(inside[0])
                else:
                    other.append((cur, ln))
    return hit, other


def main(a):
    if a[:1] == ['record'] and len(a) >= 4 and len(a[2:]) % 2 == 0:
        n, refused = record(a[1], list(zip(a[2::2], a[3::2])))
        print(f'funcrecord: {a[1]}: {n} runtime functions' + (f'; refused (another build): {", ".join(refused)}' if refused else ''))
        return 0 if n else 1
    if a[:1] == ['merge'] and len(a) == 2:
        print(f'funcrecord: {merge(a[1])} game(s) gained functions from {a[1]}')
        return 0
    if a[:1] == ['changed']:
        import deeprun
        since = a[a.index('--since') + 1] if '--since' in a else deeprun.last_release()
        hit, other = changed(since)
        print(f'funcrecord: since {since[:10]}: {len(hit)} function(s) changed: {", ".join(sorted(hit)[:40])}')
        print(f'  outside functions: {len(other)} line(s)' + (': ' + ', '.join(sorted({f for f, _ in other})) if other else ''))
        return 0
    if a[:1] == ['show']:
        for g, e in sorted(load()['games'].items()):
            print(f'  {g:20s} {len(e["functions"]):5d} functions ({e.get("runs", 0)} runs, {e.get("last", "")})')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
