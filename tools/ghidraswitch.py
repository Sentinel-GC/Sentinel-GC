#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --fresh env: -"""




















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
RESULT = 'ghidra_switches.json'


def gdir(game):
    import libpaths
    return libpaths.game_dir(game, os.path.join(ROOT, 'games'))


def program(game):
    ""

    g = gdir(game)
    up = os.path.join(g, 'prepare', 'main.unpacked.dol')
    if os.path.exists(up):
        return up
    L = json.load(open(os.path.join(g, 'launch.json'), encoding='utf-8'))
    return next((a for a in L.get('args', []) if a.lower().endswith('.dol')), None)


def ours(dol):
    ""
    from elfimg import Image
    from funcs import Analysis
    a = Analysis(Image(dol), log=lambda *x: None)
    a.find_jumptables()
    return {bc: sorted(set(tg)) for bc, (_t, tg) in a.jumptables.items()}


def parse(text):
    out = {}
    for ln in text.splitlines():
        p = ln.split()
        if len(p) >= 2 and p[1].isdigit():
            out[int(p[0], 16)] = sorted({int(x, 16) for x in p[2:]})
    return out


def project_of(dol):
    ""
    return os.path.join(ROOT, 'build', 'ghidra', os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(dol)))) or 'game')


def ghidra(dol, fresh=False):
    ""
    cache = os.path.join(project_of(dol), 'switches.txt')
    if not fresh and os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(os.path.join(TOOLS, 'ghidra', 'SwitchList.java')):
        return parse(open(cache).read()), ''
    import ghidra_decomp
    ok, text = ghidra_decomp.decompile(dol, [], fresh=fresh, script='SwitchList.java')
    if not ok:
        return None, text[-300:]
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    open(cache, 'w').write(text)
    return parse(text), ''


def compare(o, g):
    ""
    res = {'agree': 0, 'differ': [], 'ghidra_only': [], 'ours_only': []}
    for bc in sorted(set(o) | set(g)):
        a, b = o.get(bc), g.get(bc)
        if a and b:
            if a == b:
                res['agree'] += 1
            else:
                oo, og = set(a) - set(b), set(b) - set(a)



                res['differ'].append({'bctr': f'{bc:08x}', 'kind': 'conflict' if oo and og else 'superset' if oo else 'subset',
                                      'ours': len(a), 'ghidra': len(b),
                                      'only_ours': [f'{x:08x}' for x in sorted(set(a) - set(b))][:4],
                                      'only_ghidra': [f'{x:08x}' for x in sorted(set(b) - set(a))][:4]})
        elif b:
            res['ghidra_only'].append(f'{bc:08x}')
        elif a:
            res['ours_only'].append(f'{bc:08x}')
    return res


def check(game, fresh=False, log=print):
    dol = program(game)
    if not dol or not os.path.exists(dol):
        return None
    g, why = ghidra(dol, fresh)
    if g is None:
        log(f'ghidraswitch: {game}: Ghidra gave no result ({why.strip()[-200:]})')
        return None
    res = compare(ours(dol), g)
    res.update({'game': game, 'program': os.path.basename(dol), 'when': time.strftime('%Y-%m-%d %H:%M')})
    json.dump(res, open(os.path.join(gdir(game), RESULT), 'w'), indent=1)
    log(f'ghidraswitch: {game}: {res["agree"]} agree, {len(res["differ"])} differ, {len(res["ghidra_only"])} Ghidra only, '
        f'{len(res["ours_only"])} ours only')
    return res


def load(game, gd=None):
    try:
        return json.load(open(os.path.join(gd or gdir(game), RESULT), encoding='utf-8'))
    except (OSError, ValueError):
        return None


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'check' and len(a) >= 2:
        return 0 if check(a[1], '--fresh' in a) else 1
    if a[0] == 'show' and len(a) == 2:
        r = load(a[1])
        if not r:
            print(f'ghidraswitch: {a[1]}: not checked yet'); return 1
        print(f'{a[1]} ({r["when"]}): {r["agree"]} agree, {len(r["differ"])} differ, {len(r["ghidra_only"])} Ghidra only, {len(r["ours_only"])} ours only')
        for d in r['differ']:
            print(f'  DIFFER ({d.get("kind", "?")}) {d["bctr"]}: ours {d["ours"]} cases, Ghidra {d["ghidra"]} (only ours {d["only_ours"]}, only Ghidra {d["only_ghidra"]})')
        return 0
    if a[0] == 'all':
        import sentinel_operator
        for game in sentinel_operator.games_here():
            try:
                check(game)
            except Exception as ex:
                print(f'ghidraswitch: {game}: {type(ex).__name__}: {ex}')
        return 0
    sys.stderr.write('ghidraswitch: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
