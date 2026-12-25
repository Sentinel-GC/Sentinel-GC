#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""











import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(ROOT, 'games')
NAME = re.compile(r'^shot_\d{8}_\d{6}(_\d+)?\.(jpg|bmp)$')
ROLES = ('banner', 'details')


def folder(game, prog):
    ""
    return os.path.join(prog, 'Screenshots', game)


def _prefs_path(game, games):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import libpaths
    return os.path.join(libpaths.game_dir(game, games), 'pictures.json')


def load(game, games=GAMES):
    try:
        p = json.load(open(_prefs_path(game, games), encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    out = {}
    for r in ROLES:
        e = p.get(r) if isinstance(p, dict) else None
        if isinstance(e, dict) and isinstance(e.get('file'), str) and NAME.match(e['file']):
            try:
                pos = min(100.0, max(0.0, float(e.get('pos', 50))))
            except (TypeError, ValueError):
                pos = 50.0
            out[r] = {'file': e['file'], 'pos': round(pos, 1)}
    return out


def _save(game, prefs, games):
    p = _prefs_path(game, games)
    tmp = p + '.tmp'
    json.dump(prefs, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, p)


def assigned(game, prog, games=GAMES):
    ""
    d = folder(game, prog)
    out = {}
    for r, e in load(game, games).items():
        p = os.path.join(d, e['file'])
        if os.path.isfile(p):
            out[r] = dict(e, m=int(os.path.getmtime(p)))
    return out


def listing(game, prog, games=GAMES):
    d = folder(game, prog)
    pics = []
    try:
        names = [f for f in os.listdir(d) if NAME.match(f)]
    except OSError:
        names = []
    for f in names:
        p = os.path.join(d, f)
        try:
            st = os.stat(p)
        except OSError:
            continue
        pics.append({'file': f, 'mtime': int(st.st_mtime), 'kb': st.st_size // 1024,
                     'when': time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime))})
    pics.sort(key=lambda e: (e['mtime'], e['file']), reverse=True)
    return {'pics': pics, **assigned(game, prog, games)}


def change(game, body, prog, games=GAMES):
    ""

    act, prefs = body.get('action'), load(game, games)
    role, f = body.get('role'), body.get('file')
    if act in ('use', 'pos', 'clear') and role not in ROLES:
        raise ValueError('role must be banner or details')
    if act in ('use', 'delete') and not (isinstance(f, str) and NAME.match(f) and os.path.isfile(os.path.join(folder(game, prog), f))):
        raise ValueError('no such picture')
    if act in ('use', 'pos'):
        try:
            pos = min(100.0, max(0.0, float(body.get('pos', 50))))
        except (TypeError, ValueError):
            raise ValueError('pos must be a number 0-100')
        if act == 'pos' and role not in prefs:
            raise ValueError('no picture is in use there')
        prefs[role] = {'file': f if act == 'use' else prefs[role]['file'], 'pos': round(pos, 1)}
    elif act == 'clear':
        prefs.pop(role, None)
    elif act == 'delete':
        os.remove(os.path.join(folder(game, prog), f))
        prefs = {r: e for r, e in prefs.items() if e['file'] != f}
    else:
        raise ValueError('action must be use, pos, clear or delete')
    _save(game, prefs, games)
    return listing(game, prog, games)


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    if len(sys.argv) == 3 and sys.argv[1] == 'list':
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import sentinel_cli
        print(json.dumps(listing(sys.argv[2], sentinel_cli.PROG), indent=1))
    else:
        sys.exit(__doc__)
