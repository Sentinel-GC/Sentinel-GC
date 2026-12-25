#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --help env: -"""











import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_AGE_S = 12 * 3600
IDLE_PRIORITY_CLASS = 0x00000040
CREATE_NO_WINDOW = 0x08000000


def mark_path(root=None):
    return os.path.join(root or ROOT, 'cache', 'game_playing.json')


def set_playing(on, game='', root=None):
    ""
    p = mark_path(root)
    try:
        if on:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8') as f:
                json.dump({'game': game, 'pid': os.getpid(), 'since': time.time()}, f)
        elif os.path.exists(p):
            os.remove(p)
    except OSError:
        pass


def playing(root=None):
    ""
    p = mark_path(root)
    try:
        with open(p, encoding='utf-8') as f:
            m = json.load(f)
        if time.time() - float(m.get('since', 0)) > MAX_AGE_S:
            return ''
        return str(m.get('game') or 'a game')
    except (OSError, ValueError, TypeError, AttributeError):
        return ''


def wait_while_playing(say=None, poll_s=5.0, root=None, max_s=None, sleep=time.sleep):
    ""
    t0 = time.time()
    told = False
    while True:
        g = playing(root)
        if not g:
            return time.time() - t0
        if say and not told:
            say(f'waiting while {g} is played (background work never runs beside a game)')
            told = True
        if max_s is not None and time.time() - t0 >= max_s:
            return time.time() - t0
        sleep(poll_s)


def background_flags():
    ""
    return (CREATE_NO_WINDOW | IDLE_PRIORITY_CLASS) if os.name == 'nt' else 0


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    if argv[0] == 'status':
        g = playing()
        print(f'playguard: {g} is playing' if g else 'playguard: no game is playing')
        return 0 if g else 1
    print(f'playguard: unknown command {argv[0]!r} (see --help)', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
