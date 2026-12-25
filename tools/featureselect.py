#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --since env: -"""

























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, subprocess, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
REPLAY = os.path.join(ROOT, 'build', 'replay_problems.json')
PROTECT = 2


def release_count(git=subprocess.run):
    r = git(['git', 'log', '--oneline', '--grep=^Release (v'], cwd=ROOT, capture_output=True, text=True)
    return len([l for l in r.stdout.split('\n') if l.strip()])


def replay_problems():
    try:
        return json.load(open(REPLAY)).get('games', {})
    except (OSError, ValueError):
        return {}


def plan(files, since, games=None, git=subprocess.run, records=None, count=None):
    ""
    import gateselect
    import funcrecord
    games = games or gateselect.deep_games()
    rt = [f for f in files if f.startswith('runtime/') or f in ('tools/emit.py', 'tools/recomp.py', 'Makefile')]
    if not rt:
        return {'games': [], 'why': {}, 'full': False, 'kind': 'none', 'unseen': []}
    old = gateselect.plan(files, games)
    if old.get('full'):
        return {**old, 'unseen': []}
    why = {}
    tags = set()
    for f in rt:
        tags |= set(gateselect.FILE_TAGS.get(f) or [])
    gr = gateselect.groups(games)
    for t in sorted(tags - {'*'}):
        for g in gr.get(t, []) + [g for k, v in gr.items() if k.startswith(t + ':') for g in v]:
            why.setdefault(g, f'uses {t}')
    rec = records if records is not None else funcrecord.load()['games']
    hit, other = funcrecord.changed(since, ROOT, git)
    cl = funcrecord.callers()
    unseen = []
    for fn in sorted(hit):
        r = funcrecord.reach(fn, cl)
        gs = [g for g in games if r & set((rec.get(g) or {}).get('functions', []))]
        if not gs:
            unseen.append(fn)
        for g in gs:
            why.setdefault(g, f'runs {fn}' + ('' if fn in rec.get(g, {}).get('functions', []) else ' (through a caller)'))
    other = [(f, ln) for f, ln in other if f.endswith(('.c', '.inc', '.h', '.cpp'))]
    if not hit and not other and not tags:
        other = [(f, 0) for f in rt]
    no_record = [g for g in games if g not in rec]
    if unseen or other or '*' in tags:
        for g in old['games']:
            why.setdefault(g, 'wider set (' + (f'changed and in no game\'s record: {", ".join(unseen[:3])}' if unseen
                           else 'a change outside any function: ' + ', '.join(sorted({f for f, _ in other})[:3]) if other else 'a change for every game') + ')')
    for g in no_record:
        if hit:
            why.setdefault(g, 'no function record yet (its profiles: funcrecord.py record)')
    for g, p in sorted(replay_problems().items()):
        if g in games:
            why.setdefault(g, f'the replay check: {p}')
    rest = sorted(g for g in games if g not in why)
    if rest:
        k = (count if count is not None else release_count(git)) * PROTECT
        for i in range(min(PROTECT, len(rest))):
            why[rest[(k + i) % len(rest)]] = 'protection game (rotates every release)'
    return {'games': sorted(why), 'why': why, 'full': set(why) >= set(games), 'kind': 'feature' if not (unseen or other) else 'broad',
            'unseen': unseen}


def save_replay(path):
    d = json.load(open(path))
    probs = {}
    for key, runs in (d.get('recordings') or {}).items():
        r = (runs or [{}])[-1]
        v = (r.get('verdict') or r.get('result') or '').upper()
        if v.startswith('EARLIER') or (v.startswith('FAILED') and r.get('why') != 'no replay output'):
            g, _, rec = key.partition('/')
            probs.setdefault(g, f'{v.lower()} ({rec}{": " + r["why"] if r.get("why") else ""})')
    import funcrecord
    probs = {funcrecord.cloud_name(g): p for g, p in probs.items()}
    os.makedirs(os.path.dirname(REPLAY), exist_ok=True)
    json.dump({'_doc': 'the replay check (tools/replaycheck.py on the PC): sessions that played back EARLIER / FAILED after an update - '
               'deep-tested by the next release (featureselect.py)', 'when': time.strftime('%Y-%m-%d %H:%M'), 'games': probs},
              open(REPLAY, 'w'), indent=1)
    open(REPLAY, 'a').write('\n')
    return probs


def main(a):
    if a[:1] == ['plan']:
        import deeprun
        since = a[a.index('--since') + 1] if '--since' in a else deeprun.last_release()
        p = plan(deeprun.runtime_changed_since(since), since)
        print(f'featureselect: {p["kind"]} change - {len(p["games"])} games' + (' (all)' if p['full'] else ''))
        for g in p['games']:
            print(f'  {g:20s} {p["why"][g]}')
        return 0
    if a[:1] == ['replay'] and len(a) == 2:
        p = save_replay(a[1])
        print(f'featureselect: {len(p)} game(s) with a replay problem: ' + (', '.join(f'{g} ({v})' for g, v in p.items()) or 'none'))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
