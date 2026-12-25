#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --files --save --select --since env: -"""


























import glob
import json
import os
import subprocess
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
CFG = os.path.join(ROOT, 'config', 'gate_baseline.json')
STAMP = os.path.join(ROOT, 'build', 'deepcheck.json')


FILE_TAGS = {
    'runtime/dtk.c': ['dvd_streaming'], 'runtime/modules.c': ['rel'], 'runtime/rjit.c': ['rel'],
    'runtime/ax.c': ['ucode:4e8a8b21', 'ucode:3daf59b9'], 'runtime/zelda.c': ['ucode:07f88145'],
    'runtime/osctx.c': ['setjmp', 'stack'], 'runtime/controls.inc': ['*'], 'runtime/pad.c': ['*'],
    'runtime/wavrate.c': ['*'], 'runtime/wavrate.h': ['*'],
    'runtime/clipsync.c': ['*'], 'runtime/clipsync.h': ['*'],
    'runtime/sounddebt.c': ['*'],
}
GROUP_KEYS = ('dvd_streaming', 'rel', 'ucode', 'middleware', 'locked_cache', 'nonlocal_jumps')


def cfg():
    try:
        return json.load(open(CFG, encoding='utf-8'))
    except (OSError, ValueError):
        return {'baseline': [], 'genres': {}, 'full_sweep_days': 7}


def deep_games():
    return sorted(os.path.basename(c)[:-len('.deep.json')] for c in glob.glob(os.path.join(ROOT, 'config', '*.deep.json')))


def features(game):
    ""
    try:
        ft = json.load(open(os.path.join(ROOT, 'games', game, 'preflight.json'), encoding='utf-8')).get('features', {})
    except (OSError, ValueError):
        ft = {}
    out = set()
    for k in GROUP_KEYS:
        v = ft.get(k)
        if not v:
            continue
        if k in ('ucode', 'middleware'):
            out |= {f'{k}:{x}' for x in v}
        elif v and v != ['no']:
            out.add(k)
    try:
        import enginepaths
        out |= {'path:' + p for p in enginepaths.game_paths(game)}
    except ImportError:
        pass
    try:
        if json.load(open(os.path.join(ROOT, 'games', game, 'game.json'), encoding='utf-8')).get('stack_sites'):
            out.add('stack')
    except (OSError, ValueError):
        pass
    return out


def groups(games=None):
    ""
    out = {}
    for g in games or deep_games():
        for t in features(g):
            out.setdefault(t, []).append(g)
    return out


def cover(games=None, others=None):
    ""
    c = cfg()
    games = games or deep_games()
    gr = groups(games)
    left = set(gr)
    genres, old = c.get('genres', {}), set(c.get('baseline', []))
    feats = {g: features(g) for g in games}
    picked = []
    while left:
        have = {genres.get(g) for g, _ in picked}
        best = max((g for g in games if g not in dict(picked)),
                   key=lambda g: (len(feats[g] & left), genres.get(g) not in have, g in old, [-ord(ch) for ch in g]))
        new = sorted(feats[best] & left)
        if not new:
            break
        picked.append((best, new))
        left -= set(new)
    have = {genres.get(g) for g, _ in picked}
    for gen in sorted({genres.get(g) for g in games} - have - {None}):
        best = max((g for g in games if genres.get(g) == gen), key=lambda g: (len(feats[g]), g in old, [-ord(ch) for ch in g]))
        picked.append((best, [f'genre {gen}']))
    if others is None:
        import gamelist
        others = [x['cloud'] for x in gamelist.games() if x['cloud'] not in games]
    unc = {}
    for g in others:
        for t in features(g) - set(gr):
            unc.setdefault(t, []).append(g)
    return picked, unc


def changed_since(commit):
    r = subprocess.run(['git', 'diff', '--name-only', commit, 'HEAD'], cwd=ROOT, capture_output=True, text=True)
    return [l for l in r.stdout.split('\n') if l]


def last_release():
    ""


    r = subprocess.run(['git', 'log', '-1', '--format=%H', '--grep=^Release (v'], cwd=ROOT, capture_output=True, text=True)
    return (r.stdout.split() or [None])[0]


def last_full_age_days():
    try:
        j = json.load(open(STAMP))
        t = j.get('last_full') or (j.get('time') if j.get('full', True) and j.get('ok') else None)
        return (time.time() - time.mktime(time.strptime(t, '%Y-%m-%d %H:%M'))) / 86400 if t else 1e9
    except (OSError, ValueError, TypeError):
        return 1e9


def plan(files, games=None):
    ""
    c = cfg()
    games = games or deep_games()
    why = {}
    rt = [f for f in files if f.startswith('runtime/') or f in ('tools/emit.py', 'tools/recomp.py', 'Makefile')]
    if not rt:
        return {'games': [], 'why': {}, 'full': False, 'kind': 'none'}
    if last_full_age_days() > c.get('full_sweep_days', 7):
        return {'games': games, 'why': {g: f'weekly full sweep (no full deep run in {c.get("full_sweep_days", 7)} days)' for g in games},
                'full': True, 'kind': 'broad'}
    for g in c.get('baseline', []):
        if g in games:
            why[g] = 'baseline'
    tags, broad = set(), False
    for f in rt:
        t = FILE_TAGS.get(f)
        if t is None:
            broad = True
        else:
            tags |= set(t)
    if '*' in tags:
        broad = True
    gr = groups(games)
    for t in sorted(tags - {'*'}):
        for g in gr.get(t, []) + [g for k, v in gr.items() if k.startswith(t + ':') for g in v]:
            why.setdefault(g, f'uses {t} (changed: ' + ', '.join(f for f in rt if t in FILE_TAGS.get(f, [])) + ')')
    if broad or tags:
        genres = c.get('genres', {})
        for t, gs in sorted(gr.items()):
            if any(g in why for g in gs):
                continue
            have = {genres.get(g) for g in why}
            pick = sorted(gs, key=lambda g: (genres.get(g) in have, g))[0]
            why[pick] = f'feature group {t}' + ('' if genres.get(pick) in have else f' (genre {genres.get(pick, "?")})')
    return {'games': sorted(why), 'why': why, 'full': set(why) >= set(games), 'kind': 'broad' if broad else 'feature'}


def main(a):
    if a[:1] == ['plan']:
        files = a[a.index('--files') + 1:] if '--files' in a else (changed_since(a[a.index('--since') + 1]) if '--since' in a else changed_since(last_release()) if last_release() else ['runtime/(no earlier release found: everything counts as changed)'])
        p = plan(files)
        print(f'gateselect: {p["kind"]} change - {len(p["games"])} of {len(deep_games())} deep-run games' + (' (all)' if p['full'] else ''))
        for g in p['games']:
            print(f'  {g:20s} {p["why"][g]}')
        return 0
    if a[:1] == ['groups']:
        for t, gs in sorted(groups().items()):
            print(f'  {t:28s} {", ".join(gs)}')
        return 0
    if a[:1] == ['cover']:
        picked, unc = cover()
        print(f'gateselect: {len(picked)} of {len(deep_games())} deep-run games take every disc feature and engine path:')
        for g, new in picked:
            print(f'  {g:20s} ({cfg().get("genres", {}).get(g, "?")}) {len(new)}: {", ".join(new)}')
        for t, gs in sorted(unc.items()):
            print(f'  NOT COVERED {t}: only {", ".join(gs)} (no config/<game>.deep.json - deeprun.py learn <game> --save)')
        if '--save' in a:
            c = cfg()
            c['baseline'] = sorted(g for g, _ in picked)
            c['_why'] = ('the player handed the choice to the developer: the BASELINE is the fewest deep-run games that '
                         'take every disc feature and every engine path (gateselect.py cover --save after enginepaths.py record); '
                         'genres break ties. Rules: notes 14 J5.0.')
            json.dump(c, open(CFG, 'w', encoding='utf-8'), indent=1)
            print(f'gateselect: baseline saved ({", ".join(c["baseline"])})')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
