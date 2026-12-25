#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --save --top env: -"""



















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, 'config')


WORDS = [
    (r'\bfog\b.*\brange\b|range adjust', 'gfx-fog-range-adjustment'),
    (r'\bfog\b', 'gfx-fog'),
    (r'\bindirect\b', 'gfx-indirect-textures'),
    (r'z[ -]?textures?\b|\bztex', 'gfx-z-textures'),
    (r'z[ -]?freeze|zfreeze|co-?planar', 'gfx-z-freeze-co-planar-decals-shadows'),
    (r'\blit colou?r\b|\blighting\b|\blights?\b|specular|light channel', 'gfx-lighting'),
    (r'\bTEV\b|\bkonst\b|colour combin', 'gfx-tev-stages'),
    (r'mip-?map', 'gfx-mipmaps'),
    (r'alpha test', 'gfx-alpha-test'),
    (r'\bblend', 'gfx-blend'),
    (r'efb copy|screen cop|copied picture|render to texture', 'gfx-screen-copies-to-textures-efb-copy'),
    (r'\bline(s)?\b.*\bpoint|\bpoints?\b.*\blines?\b|line width', 'gfx-lines-points'),
    (r'\btlut\b|palette', 'gfx-palettes'),
    (r'texture matrix|tex_mtx|texture coordinates', 'gfx-texture-post-transform'),
    (r'\bxfb\b', 'xfb'),
    (r'depth (buffer|read)|efb peek|\bpeek\b', 'efb-depth-read'),
    (r'\bAX\b|mixer|\bDSP\b|sound|audio|loudness|pitch', 'sound-mix'),
    (r'\bARAM\b', 'aram-dma'),
    (r'memory card|memcard', 'memcard'),
]


def features_of(text):
    t = text or ''
    return sorted({f for pat, f in WORDS if re.search(pat, t, re.I)})


def _json(p, default):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return default


def uses(cfg=CFG):
    ""
    g = _json(os.path.join(cfg, 'enginepaths.json'), {}).get('games') or {}
    return {k: set(v.get('paths') or []) for k, v in g.items()}


def differences(cfg=CFG):
    ""
    out = []
    for p in sorted(glob.glob(os.path.join(cfg, 'chain', '*.json'))):
        game = os.path.basename(p)[:-5]
        for fr, x in sorted((_json(p, {}).get('frames') or {}).items()):
            for c in x.get('cases') or []:
                txt = ' '.join(str(c.get(k) or '') for k in ('what', 'evidence')) + ' ' + json.dumps(c.get('where') or {})
                fs = features_of(txt) or (['sound-mix'] if c.get('kind') == 'sound' else [])
                out += [(game, f, f'{fr}: {c.get("what")}') for f in fs]
    return out


def past_bugs(cfg=CFG):
    ""
    out = []
    for p in sorted(glob.glob(os.path.join(cfg, '*.bugs.json'))):
        game = os.path.basename(p)[:-len('.bugs.json')]
        d = _json(p, [])
        for b in (d.get('bugs') if isinstance(d, dict) else d) or []:
            if str(b.get('id', '')).startswith('tools-'):
                continue
            txt = ' '.join(str(b.get(k) or '') for k in ('symptom', 'cause')) + ' ' + ' '.join(b.get('classes') or [])
            out += [(game, f, b.get('id')) for f in features_of(txt)]
    return out


def breaks(cfg=CFG):
    ""

    d = _json(os.path.join(cfg, 'sparring_breaks.json'), {})
    return [(b['game'], f, f'{b["source"]}: {b["text"][:120]}') for b in d.get('breaks') or [] if b.get('source') != 'postmortem'
            for f in b.get('features') or []]


def tests(cfg=CFG):
    return _json(os.path.join(cfg, 'sparring_tests.json'), {}).get('tests') or {}


def plan(cfg=CFG):
    ""
    U, D, B, T = uses(cfg), differences(cfg), past_bugs(cfg), tests(cfg)
    B = B + breaks(cfg)
    feats = {f for s in U.values() for f in s} | {f for _g, f, _w in D} | {f for _g, f, _w in B}
    rows = []
    for f in sorted(feats):
        games = sorted({g for g, s in U.items() if f in s} | {g for g, ff, _w in D if ff == f} | {g for g, ff, _w in B if ff == f})
        dif = [w for _g, ff, w in D if ff == f]
        bugs = [w for _g, ff, w in B if ff == f]
        score = max(1, len(games)) * (1 + len(dif) + 2 * len(bugs))
        row = {'feature': f, 'score': score, 'games': games, 'differences': dif[:8], 'n_differences': len(dif),
               'bugs': bugs[:8], 'n_bugs': len(bugs), 'covered': (T.get(f) or {}).get('status') in ('written', 'passing'),
               'breaks': [w for g, ff, w in breaks(cfg) if ff == f][:5]}
        if f in T:
            row['test'] = T[f]
        rows.append(row)
    rows.sort(key=lambda r: (r['covered'], -r['score'], r['feature']))
    return {'at': time.strftime('%Y-%m-%d %H:%M'), 'features': rows}


def coverage(game, cfg=CFG, p=None):
    p = p or plan(cfg)
    mine = [r for r in p['features'] if game in r['games']]
    return {'game': game, 'features': mine, 'covered': sum(r['covered'] for r in mine), 'total': len(mine)}


def main(a):
    if a and a[0] == 'plan':
        top = int(a[a.index('--top') + 1]) if '--top' in a else 20
        p = plan()
        todo = [r for r in p['features'] if not r['covered']]
        print(f'sparring: {len(p["features"])} features, {len(p["features"]) - len(todo)} covered by a test; the to-do list:')
        for i, r in enumerate(todo[:top], 1):
            sp = f' - planned: {r["test"]["test"]}' if r.get('test') else ''
            print(f'  {i:2}. {r["feature"]}  score {r["score"]}  ({len(r["games"])} game(s), {r["n_differences"]} difference(s), {r["n_bugs"]} past bug(s)){sp}')
        if '--save' in a:
            json.dump(p, open(os.path.join(CFG, 'sparring_plan.json'), 'w', encoding='utf-8'), indent=1)
            print('sparring: kept in config/sparring_plan.json')
        return 0
    if len(a) == 2 and a[0] == 'coverage':
        c = coverage(a[1])
        print(f'sparring coverage {a[1]}: {c["covered"]} of {c["total"]} features it uses have a test')
        for r in c['features']:
            print(f'  {"[x]" if r["covered"] else "[ ]"} {r["feature"]} (score {r["score"]})')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
