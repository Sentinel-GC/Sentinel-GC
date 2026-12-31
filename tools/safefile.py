#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""















import json
import os
import sys
import time

GENERATIONS = ('.bak', '.day')


def _parse(path, want=dict):
    ""
    try:
        with open(path, 'rb') as f:
            raw = f.read()
    except OSError:
        return False, None
    if not raw.strip(b'\x00 \t\r\n'):
        return False, None
    try:
        v = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return False, None
    return (True, v) if want is None or isinstance(v, want) else (False, None)


def _sync_write(path, data):
    with open(path, 'wb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())


REPLACE_TRIES, REPLACE_WAIT = 12, 0.08


def _replace(tmp, dst):
    ""



    for k in range(REPLACE_TRIES):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if k == REPLACE_TRIES - 1:
                raise
            time.sleep(REPLACE_WAIT)


def _copy_good(src, dst):
    ""
    with open(src, 'rb') as f:
        data = f.read()
    import threading
    t_ = f'{dst}.{os.getpid()}.{threading.get_ident()}.tmp'
    _sync_write(t_, data)
    _replace(t_, dst)


def write_json(path, obj, indent=1, want=dict):
    data = json.dumps(obj, indent=indent).encode('utf-8')
    json.loads(data.decode('utf-8'))
    if os.path.exists(path) and _parse(path, want)[0]:
        try:
            day = path + '.day'
            if not os.path.exists(day) or time.time() - os.path.getmtime(day) > 86400 or not _parse(day, want)[0]:
                _copy_good(path, day)
            _copy_good(path, path + '.bak')
        except OSError:
            pass
    import threading
    tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        _sync_write(tmp, data)
        _replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def read_json(path, default=None, want=dict, log=None):
    ok, v = _parse(path, want)
    if ok:
        return v
    if not os.path.exists(path):
        return {} if default is None and want is dict else default
    say = log or (lambda m: print(m, file=sys.stderr, flush=True))
    cands = [path + g for g in GENERATIONS if os.path.exists(path + g)]
    cands.sort(key=lambda p: -os.path.getmtime(p))
    for c in cands:
        ok, v = _parse(c, want)
        if not ok:
            continue
        try:
            if os.path.exists(path):
                os.replace(path, path + '.damaged')
            _copy_good(c, path)
            say(f'[safefile] {os.path.basename(path)} was damaged: restored from {os.path.basename(c)} '
                f'(saved {time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(c)))})')
        except OSError as e:
            say(f'[safefile] {os.path.basename(path)} is damaged; using {os.path.basename(c)} (could not put it back: {e})')
        return v
    say(f'[safefile] {os.path.basename(path)} is damaged and there is no backup: starting from the defaults')
    return {} if default is None and want is dict else default


def remove(path):
    ""
    for q in [path] + [path + g for g in GENERATIONS] + [path + '.damaged', path + '.tmp']:
        try:
            os.remove(q)
        except OSError:
            pass


def main():
    if len(sys.argv) != 2:
        print(__doc__); return 2
    p = sys.argv[1]
    for q in [p] + [p + g for g in GENERATIONS]:
        print(f'{"good   " if _parse(q)[0] else ("damaged" if os.path.exists(q) else "none   ")} {q}')
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
