#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --feature env: -"""





















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import bisect, collections, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEATURES = [('widescreen', r'Wide|TvSize|[Aa]spect'),
            ('pointer / remote', r'^mReCPd|Dpd|Csr|Calibration'),
            ('remote speaker', r'^Spk|SpkSound|Z2AudioCS'),
            ('console-memory saves', r'NAND|[Nn]and'),
            ('HOME menu', r'HomeButton|homebutton')]


def feature_of(cls, name):
    s = (cls + '::' if cls else '') + name
    for f, rx in FEATURES:
        if re.search(rx, s):
            return f
    return None


def main_symbols(cfg):
    ""
    import oppcport
    out = []
    for k, hits in oppcport.symbols(cfg).items():
        out += [(a, s, k) for m, a, s in hits if m == 'main.dol']
    return sorted(out)


def build(game, here_cfg, other_cfg, other_dol, label):
    import oppcport
    from elfimg import Image
    from funcs import Analysis, branch_target
    here = oppcport.symbols(here_cfg)
    other = main_symbols(other_cfg)
    other_all = oppcport.symbols(other_cfg)
    only_other = {k for k in other_all if k not in here}
    feats = {a: (k, feature_of(*k)) for a, _s, k in other if k in only_other and feature_of(*k)}
    starts = [a for a, _s, _k in other]
    a = Analysis(Image(other_dol), log=lambda *x: None)
    callers = collections.defaultdict(lambda: collections.defaultdict(set))
    for pc, w in a.words.items():
        t, kind = branch_target(w, pc)
        if kind not in ('bl', 'b') or t not in feats:
            continue
        i = bisect.bisect_right(starts, pc) - 1
        if i < 0 or not (other[i][0] <= pc < other[i][0] + other[i][1]):
            continue
        k, f = feats[t]
        callers[other[i][2]][f].add(k[1])
    rows = []
    for k, fs in callers.items():
        if k not in here:
            continue
        main = [(m, ad) for m, ad, _s in here[k] if m == 'main.dol']
        mods = sorted({m for m, _a, _s in here[k]})
        rows.append({'name': (k[0] + '::' if k[0] else '') + k[1], 'features': sorted(fs),
                     'uses': sorted({u for v in fs.values() for u in v}),
                     'here': f'{main[0][1]:08x}' if len(main) == 1 and len(here[k]) == 1 else None,
                     'modules': mods, 'ambiguous': len(here[k]) > 1})
    rows.sort(key=lambda r: (r['features'], r['name']))
    by = collections.Counter(f for _k, f in feats.values())
    doc = {'game': game, 'other': label, 'when': time.strftime('%Y-%m-%d %H:%M'),
           '_why': 'where another version of the game added a feature: routines only it has (sorted by name into '
                   'features) and their callers this version also has - names / addresses / counts only (reference, '
                   'rule 14); the other version\'s main program only (its REL modules\' calls are not read); '
                   'tools/opversions.py, 02 #559',
           'routines_here': len(here), 'routines_other': len(other_all), 'only_other': len(only_other),
           'only_here': sum(1 for k in here if k not in other_all),
           'feature_routines': dict(by.most_common()), 'routines': rows}
    json.dump(doc, open(os.path.join(ROOT, 'config', f'{game}.versions.json'), 'w', encoding='utf-8'), indent=1)
    return doc


def load(game):
    try:
        return json.load(open(os.path.join(ROOT, 'config', f'{game}.versions.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'build' and len(a) == 6:
        d = build(*a[1:6])
        print(f'opversions: {a[1]} vs {a[5]}: {d["only_other"]} routines only there ({d["feature_routines"]} in features); '
              f'{len(d["routines"])} of their callers exist here, {sum(1 for r in d["routines"] if r["here"])} with an address')
        return 0
    if a[0] == 'show' and len(a) >= 2:
        d = load(a[1])
        if not d:
            print(f'opversions: {a[1]}: no config/{a[1]}.versions.json'); return 1
        f = a[a.index('--feature') + 1] if '--feature' in a else None
        rows = [r for r in d['routines'] if not f or f in r['features']]
        for r in rows:
            print(f'  {r["name"][:44]:44} {r["here"] or "-":8} {", ".join(r["features"]):22} uses {", ".join(r["uses"])[:60]}')
        print(f'opversions: {len(rows)} routine(s) here that {d["other"]} changed for a feature ({d["when"]})')
        return 0
    sys.stderr.write('opversions: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
