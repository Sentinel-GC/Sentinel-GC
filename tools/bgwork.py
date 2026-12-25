#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json env: -"""














import atexit
import json
import os
import subprocess
import sys
import tempfile
import time


def folder():
    return os.environ.get('BGWORK_DIR') or os.path.join(tempfile.gettempdir(), 'sentinel_bgwork')


def started(pid):
    ""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = wintypes.HANDLE
        h = k.OpenProcess(0x1000, False, int(pid))
        if not h:
            return None
        try:
            c, e, kt, ut = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
            code = wintypes.DWORD()
            if not k.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(kt), ctypes.byref(ut)):
                return None
            if k.GetExitCodeProcess(h, ctypes.byref(code)) and code.value != 259:
                return None
            return (c.dwHighDateTime << 32) | c.dwLowDateTime
        finally:
            k.CloseHandle(h)
    try:
        f = open(f'/proc/{int(pid)}/stat').read()
        if f.rsplit(')', 1)[1].split()[0] == 'Z':
            return None
        return int(f.rsplit(')', 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        try:
            os.kill(int(pid), 0); return 0
        except OSError:
            return None


def enter(kind, game='', log=''):
    ""
    d = folder()
    try:
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f'{os.getpid()}.json')
        with open(p, 'w', encoding='utf-8') as f:
            json.dump({'pid': os.getpid(), 'kind': kind, 'game': game, 'log': log, 'since': time.time(), 'started': started(os.getpid())}, f)
    except OSError:
        return ''

    def leave():
        try:
            os.remove(p)
        except OSError:
            pass
    atexit.register(leave)
    return p


def running():
    ""
    d, out = folder(), []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        p = os.path.join(d, f)
        try:
            j = json.load(open(p, encoding='utf-8'))
            pid = int(j['pid'])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if f != f'{pid}.json' or started(pid) is None or started(pid) != j.get('started'):
            try:
                os.remove(p)
            except OSError:
                pass
            continue
        out.append({k: j.get(k, '') for k in ('pid', 'kind', 'game', 'log', 'since')})
    return sorted(out, key=lambda j: j['since'])


def stop(pid):
    ""

    if not any(j['pid'] == int(pid) for j in running()):
        return False
    pid = int(pid)
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True, creationflags=0x08000000)
    else:
        import signal
        try:
            os.killpg(pid, signal.SIGTERM) if os.getpgid(pid) == pid else os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    for _ in range(50):
        if started(pid) is None:
            break
        time.sleep(0.1)
    else:
        if os.name != 'nt':
            import signal
            try:
                os.killpg(pid, signal.SIGKILL) if os.getpgid(pid) == pid else os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
            time.sleep(0.3)
    gone = started(pid) is None
    if gone:
        try:
            os.remove(os.path.join(folder(), f'{pid}.json'))
        except OSError:
            pass
    return gone


def stop_all():
    ""
    n = bad = 0
    for j in running():
        if stop(j['pid']):
            n += 1
        else:
            bad += 1
    return n, bad


def main(argv):
    a = [x for x in argv[1:] if not x.startswith('--')]
    if not a or a[0] not in ('list', 'stop') or (a[0] == 'stop' and len(a) != 2):
        print(__doc__); return 2
    if a[0] == 'list':
        r = running()
        if '--json' in argv:
            print(json.dumps(r, indent=1)); return 0
        for j in r:
            print(f'{j["pid"]:>7}  {j["kind"]}' + (f' - {j["game"]}' if j['game'] else '') + f'  (for {max(0, time.time() - j["since"]) / 60:.0f} min)')
        print(f'bgwork: {len(r)} running' + ('' if r else ' - nothing works in the background'))
        return 0
    if a[1] == 'all':
        n, bad = stop_all()
        print(f'bgwork: {n} stopped' + (f', {bad} could not be stopped' if bad else '')); return 1 if bad else 0
    if not a[1].isdigit():
        print('bgwork: stop needs a number from `bgwork.py list`, or all'); return 2
    ok = stop(int(a[1]))
    print(f'bgwork: {a[1]} ' + ('stopped' if ok else 'is not background work of Sentinel that is running (bgwork.py list)'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv))
