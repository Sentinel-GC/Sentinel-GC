#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""










import json
import os
import re
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(ROOT, 'games')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths

SLOTS = 10
NAME = re.compile(r'^(slot(0[1-9]|10)|keep_\d{8}_\d{6}(_\d+)?|undo|auto[12]|quick)\.state$')


THUMB = re.compile(NAME.pattern.replace(r'\.state$', r'\.bmp$'))


def folder(game, games=None):
    return os.path.join(libpaths.game_dir(game, games or GAMES), 'states')


def session_env(game, games=None):
    ""
    d = folder(game, games)
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return {'SAVESTATE_DIR': d}


def _meta(path):
    try:
        j = json.load(open(os.path.splitext(path)[0] + '.json', encoding='utf-8'))
        return j if isinstance(j, dict) else {}
    except (OSError, ValueError):
        return {}


def _entry(d, f, engine=None):
    p = os.path.join(d, f)
    st = os.stat(p)
    m = _meta(p)
    base = f[:-6]
    when = m.get('when') or time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime))
    e = {'file': f, 'name': base, 'when': when, 'size_mb': round(st.st_size / 1048576, 1), 'label': m.get('label', ''),
         'thumb': base + '.bmp' if os.path.exists(os.path.join(d, base + '.bmp')) else '',
         'engine': m.get('engine', ''), 'mtime': st.st_mtime}
    if engine and e['engine'] and e['engine'] != engine:
        e['older'] = True
    if os.path.exists(os.path.join(d, base + '.lock')):
        e['locked'] = True
    if base.startswith('slot'):
        e['slot'] = int(base[4:])
    if base.startswith('auto'):
        e['auto'] = int(base[4:])
    return e


def ago(mtime, now=None):
    ""

    s = (now if now is not None else time.time()) - mtime
    if s < 60:
        return 'just now'
    if s < 3600:
        return f'{int(s // 60)} min ago'
    if s < 86400:
        return f'{int(s // 3600)} h ago'
    return time.strftime('%Y-%m-%d', time.localtime(mtime))


def game_engine(game, games=None):
    ""
    try:
        return json.load(open(os.path.join(libpaths.game_dir(game, games or GAMES), 'game.json'), encoding='utf-8')).get('engine', '')
    except (OSError, ValueError):
        return ''


def listing(game, games=None, engine=None):
    engine = engine or game_engine(game, games)
    d = folder(game, games)
    have = set(os.listdir(d)) if os.path.isdir(d) else set()
    slots = []
    for n in range(1, SLOTS + 1):
        f = f'slot{n:02d}.state'
        slots.append(_entry(d, f, engine) if f in have else {'slot': n, 'file': '', 'name': f'slot{n:02d}'})
    kept = sorted((_entry(d, f, engine) for f in have if f.startswith('keep_') and NAME.match(f)),
                  key=lambda e: e['mtime'], reverse=True)
    undo = _entry(d, 'undo.state', engine) if 'undo.state' in have else None
    auto = [_entry(d, f'auto{n}.state', engine) if f'auto{n}.state' in have else {'auto': n, 'file': '', 'name': f'auto{n}'}
            for n in (1, 2)]
    quick = _entry(d, 'quick.state', engine) if 'quick.state' in have else None
    if quick:
        quick['quick'] = 1
    now = time.time()
    every = [e for e in slots + kept + auto + ([quick] if quick else []) if e.get('file')]
    for e in every + ([undo] if undo else []):
        e['ago'] = ago(e['mtime'], now)
    newest = max(every, key=lambda e: e['mtime'])['file'] if every else ''
    return {'slots': slots, 'kept': kept, 'undo': undo, 'auto': auto, 'quick': quick, 'newest': newest, 'folder': d}


def _files(d, base):
    return [os.path.join(d, base + x) for x in ('.state', '.bmp', '.json')]


def change(game, body, games=None, engine=None, pick=None):
    ""

    d = folder(game, games)
    f = body.get('delete') or body.get('keep') or body.get('label') or body.get('export') or body.get('lock') or ''
    if not NAME.match(f) or not os.path.exists(os.path.join(d, f)):
        raise ValueError('no such save state')
    base = f[:-6]
    out = {}
    lock = os.path.join(d, base + '.lock')
    if body.get('lock'):
        if body.get('on', True):
            open(lock, 'w').write('locked in Sentinel - F5 and the in-game menu do not save over this state\n')
        elif os.path.exists(lock):
            os.remove(lock)
    elif body.get('delete') and os.path.exists(lock):
        raise ValueError('this save state is locked - unlock it first')
    elif body.get('delete'):
        for p in _files(d, base):
            if os.path.exists(p):
                os.remove(p)
    elif body.get('keep'):
        new = time.strftime('keep_%Y%m%d_%H%M%S', time.localtime(os.path.getmtime(os.path.join(d, f))))
        k, n = new, 1
        while os.path.exists(os.path.join(d, k + '.state')):
            n += 1; k = f'{new}_{n}'
        for src, dst in zip(_files(d, base), _files(d, k)):
            if os.path.exists(src):
                shutil.copy2(src, dst)
        out['copy'] = k + '.state'
    elif body.get('label') is not None and 'text' in body:
        p = os.path.join(d, base + '.json')
        m = _meta(os.path.join(d, f))
        m['label'] = str(body.get('text', ''))[:60]
        json.dump(m, open(p, 'w', encoding='utf-8'), indent=1)
    elif body.get('export'):
        dest = pick() if pick else body.get('to', '')
        if not dest:
            return {**listing(game, games, engine), 'cancelled': True}
        if not os.path.isdir(dest):
            raise ValueError('that folder does not exist')
        stem = f'{game}_{base}' if base.startswith(('slot', 'undo', 'auto', 'quick')) else f'{game}_{base[5:]}'
        copied = []
        for src, x in zip(_files(d, base), ('.state', '.bmp', '.json')):
            if os.path.exists(src):
                dst = os.path.join(dest, stem + x)
                shutil.copy2(src, dst); copied.append(dst)
        out['exported'] = copied
    return {**listing(game, games, engine), **out}


def main(argv):
    if '-h' in argv or '--help' in argv:
        print(__doc__); return 0
    if len(argv) == 3 and argv[1] == 'list':
        if not os.path.isdir(os.path.dirname(folder(argv[2]))):
            sys.stderr.write(f'savestates.py: error: no game folder for {argv[2]!r} ({os.path.dirname(folder(argv[2]))})\n'); return 1
        print(json.dumps(listing(argv[2]), indent=1))
        return 0
    print(__doc__)
    return 0 if argv[1:2] in (['-h'], ['--help']) else 1


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv))
