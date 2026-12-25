#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --prog env: -"""





















import glob
import json
import os
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import enginepaths

PC_FILE = 'enginepaths_pc.json'


def _prog():
    ""
    return os.path.dirname(ROOT)


def pc_store(prog=None):
    return os.path.join(prog or _prog(), 'support', PC_FILE)


def load_pc(path):
    try:
        d = json.load(open(path, encoding='utf-8'))
        if isinstance(d.get('games'), dict):
            return d
    except (OSError, ValueError, AttributeError):
        pass
    return {'_doc': 'tools/featrecord.py: the engine features each game used in the sessions played on this PC', 'games': {}}


def _engine():
    try:
        return open(os.path.join(ROOT, 'VERSION'), encoding='utf-8').read().split('\n')[0].strip()[:80]
    except OSError:
        return ''


def add(d, game, feats, when=None):
    ""
    when = when or time.strftime('%Y-%m-%d %H:%M')
    g = d['games'].setdefault(game, {'paths': [], 'sessions': 0, 'first': when})
    old = set(g.get('paths', []))
    g['paths'] = sorted(old | set(feats))
    g['sessions'] = int(g.get('sessions', 0)) + 1
    g['last'] = when
    e = _engine()
    if e:
        g['engine'] = e
    return set(feats) - old


def save_pc(d, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    d['games'] = dict(sorted(d['games'].items()))
    tmp = path + '.tmp'
    json.dump(d, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, path)


def after_session(game, log, prog=None):
    ""

    try:
        text = open(log, encoding='utf-8', errors='replace').read()
        if '[sys] engine' not in text and '[gx]' not in text and '[render]' not in text:
            return ''
        path = pc_store(prog)
        d = load_pc(path)
        new = add(d, game, enginepaths.paths(text))
        save_pc(d, path)
        n = len(d['games'][game]['paths'])
        return (f'engine features of this game: {n}' + (f' ({len(new)} new: {", ".join(sorted(new)[:6])})' if new else '')
                + ' - kept for the release checks (support\\enginepaths_pc.json)')
    except Exception as e:
        return f'(engine features not recorded: {e})'


def session_logs(games_dir):
    ""
    out = {}
    for gd in sorted(glob.glob(os.path.join(games_dir, '*', ''))):
        game = os.path.basename(os.path.dirname(gd))
        logs = sorted(set(glob.glob(os.path.join(gd, 'recordings', '*_log.txt')) + glob.glob(os.path.join(gd, '*_log.txt'))))
        if logs:
            out[game] = logs
    return out


def collect(prog=None, games_dir=None):
    prog = prog or _prog()
    games_dir = games_dir or os.path.join(ROOT, 'games')
    path = pc_store(prog)
    d = load_pc(path)
    seen = d.setdefault('logs_read', {})
    n_logs = 0
    for game, logs in session_logs(games_dir).items():
        for lg in logs:
            try:
                st = os.stat(lg)
            except OSError:
                continue
            key = f'{game}/{os.path.basename(lg)}'
            stamp = f'{st.st_size}:{int(st.st_mtime)}'
            if seen.get(key) == stamp:
                continue
            text = open(lg, encoding='utf-8', errors='replace').read()
            if '[gx]' not in text and '[render]' not in text:
                continue
            add(d, game, enginepaths.paths(text), time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime)))
            seen[key] = stamp
            n_logs += 1
    save_pc(d, path)
    print(f'featrecord: {n_logs} session log(s) read; {len(d["games"])} game(s) in the record ({path})')
    for g, v in d['games'].items():
        print(f'  {g:22s} {len(v["paths"]):3d} features  {v.get("sessions", 0)} session(s)')
    return 0


def merge(pc_file, store=None):
    ""
    d = load_pc(pc_file)
    if not d['games']:
        print(f'featrecord: no games in {pc_file}')
        return None
    import gamelist
    store = store or enginepaths.STORE
    try:
        t = json.load(open(store, encoding='utf-8'))
    except (OSError, ValueError):
        t = enginepaths.load()
    t.setdefault('games', {})
    merged, added = [], []
    for pc, v in d['games'].items():
        g = gamelist.cloud_name(pc)
        e = t['games'].get(g)
        if e is None:
            e = t['games'][g] = {'paths': [], 'from': {}}
            added.append(g)
        e['from_pc'] = sorted(set(e.get('from_pc', [])) | set(v.get('paths', [])))
        e['paths'] = sorted(set(e.get('paths', [])) | set(e['from_pc']))
        e.setdefault('from', {})['pc'] = v.get('last', '')
        e['pc_sessions'] = int(v.get('sessions', 0))
        merged.append(g)
    t['games'] = dict(sorted(t['games'].items()))
    tmp = store + '.tmp'
    json.dump(t, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, store)
    print(f'featrecord: merged {len(merged)} game(s) from the PC into {os.path.relpath(store, ROOT)}'
          + (f' ({len(added)} new: {", ".join(added)})' if added else ''))
    return merged, added


def main(a):
    if a[:1] == ['collect']:
        prog = a[a.index('--prog') + 1] if '--prog' in a else None
        return collect(prog)
    if a[:1] == ['merge'] and len(a) == 2:
        return 0 if merge(a[1]) else 1
    if a[:1] == ['show']:
        d = load_pc(a[1] if len(a) > 1 else pc_store())
        for g, v in d['games'].items():
            print(f'  {g:22s} {len(v["paths"]):3d} features  {v.get("sessions", 0)} session(s), last {v.get("last", "?")}')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
