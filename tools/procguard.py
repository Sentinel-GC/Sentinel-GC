"""Part of Sentinel GC (see README.md). usage: options:  env: -"""










import os
import platform
import subprocess
import sys
import time

IS_WIN = platform.system() == 'Windows'


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def running(exe):
    want = _norm(exe)
    pids = []
    if IS_WIN:
        name = os.path.basename(exe).replace("'", "''")
        cmd = ['powershell', '-NoProfile', '-NonInteractive', '-Command',
               f"Get-CimInstance Win32_Process -Filter \"Name='{name}'\" | ForEach-Object {{ \"$($_.ProcessId)|$($_.ExecutablePath)\" }}"]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            return []
        for line in out.splitlines():
            pid, _, path = line.strip().partition('|')
            if pid.isdigit() and path and _norm(path) == want:
                pids.append(int(pid))
        return pids
    for d in os.listdir('/proc') if os.path.isdir('/proc') else []:
        if not d.isdigit() or int(d) == os.getpid():
            continue
        try:
            if _norm(os.readlink(f'/proc/{d}/exe')) == want:
                pids.append(int(d))
        except OSError:
            pass
    return pids


def _kill(pid):
    if IS_WIN:
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True, timeout=30)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def end_leftovers(exe, wait=10.0):
    pids = running(exe)
    for pid in pids:
        _kill(pid)
    t0 = time.time()
    left = pids
    while left and time.time() - t0 < wait:
        time.sleep(0.5)
        left = [p for p in running(exe) if p in pids]
    return [p for p in pids if p not in left], left


def ensure_ended(proc, wait=10.0):
    ""
    try:
        proc.wait(timeout=wait)
        return True
    except subprocess.TimeoutExpired:
        _kill(proc.pid)
        try:
            proc.wait(timeout=wait)
            return True
        except subprocess.TimeoutExpired:
            return False


def main():
    a = sys.argv[1:]
    if len(a) != 2 or a[0] not in ('running', 'end'):
        print(__doc__); sys.exit(2)
    if a[0] == 'running':
        print(' '.join(map(str, running(a[1]))) or 'none')
    else:
        ended, left = end_leftovers(a[1])
        print(f'procguard: ended {len(ended)}, still running {len(left)}')
        sys.exit(1 if left else 0)


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
