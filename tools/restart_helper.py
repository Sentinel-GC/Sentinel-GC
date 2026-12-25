#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --selftest env: -"""













import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import os
import subprocess
import sys
import time


def log(path, msg):
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + '[restart] ' + msg + '\n')
    except OSError:
        pass


def alive(pid):
    if os.name == 'nt':
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000 | 0x1000, False, pid)
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 0x102
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:
        return os.waitpid(pid, os.WNOHANG) == (0, 0)
    except ChildProcessError:
        return True


def stamp(bat):
    p = os.path.join(os.path.dirname(os.path.abspath(bat)), 'engine', 'engine_zip.stamp')
    try:
        return open(p, encoding='utf-8', errors='replace').read().strip()
    except OSError:
        return ''


def run_bat(bat, logf):
    if os.name == 'nt':
        cmd = ['cmd', '/c', 'call', bat]
        flags = 0x08000000
    else:
        cmd = ['sh', bat]
        flags = 0
    r = subprocess.run(cmd, cwd=os.path.dirname(os.path.abspath(bat)), capture_output=True, text=True,
                       errors='replace', timeout=600, creationflags=flags)
    for l in (r.stdout + r.stderr).splitlines():
        if l.strip():
            log(logf, '  | ' + l.rstrip())
    return r.returncode


def main(a):
    if '-h' in a[1:] or '--help' in a[1:]:
        print(__doc__); return 0
    if len(a) == 2 and a[1] == '--selftest':
        return selftest()
    if len(a) != 4 or not a[1].isdigit():
        print(__doc__); return 2
    pid, bat, logf = int(a[1]), a[2], a[3]
    log(logf, f'helper started: waiting for the old Sentinel (process {pid}) to close')
    t0 = time.time()
    while alive(pid) and time.time() - t0 < 60:
        time.sleep(0.25)
    if alive(pid):
        log(logf, f'the old Sentinel (process {pid}) is still running after 60 s - starting anyway')
    else:
        log(logf, f'the old Sentinel closed after {time.time() - t0:.1f} s')
    time.sleep(1.0)
    before = stamp(bat)
    for attempt in (1, 2):
        log(logf, f'running {os.path.basename(bat)} (try {attempt}): installs a waiting engine.zip, opens the window')
        try:
            rc = run_bat(bat, logf)
        except (OSError, subprocess.SubprocessError) as e:
            log(logf, f'{os.path.basename(bat)} could not be run: {e!r}'); rc = -1
        after = stamp(bat)
        log(logf, f'{os.path.basename(bat)} ended (exit {rc}); engine {"installed: " + after if after != before else "stamp unchanged"}')
        if rc == 0:
            return 0
        time.sleep(3)
    log(logf, 'the restart did not work - open Sentinel by hand (Sentinel.bat); this log says what failed')
    return 1


def selftest():
    import tempfile
    d = tempfile.mkdtemp(prefix='restarthelper_')
    logf = os.path.join(d, 'log.txt')
    os.makedirs(os.path.join(d, 'engine'))
    bat = os.path.join(d, 'Sentinel.bat')
    open(bat, 'w').write('echo installing\necho stamp > engine/engine_zip.stamp\necho started > started.txt\n')
    old = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(1.5)'])
    t0 = time.time()
    rc = main(['x', str(old.pid), bat, logf])
    took = time.time() - t0
    txt = open(logf).read()
    ok = (rc == 0 and os.path.exists(os.path.join(d, 'started.txt')) and took >= 1.4 and 'the old Sentinel closed' in txt
          and '  | installing' in txt and 'engine installed' in txt)
    print(txt.rstrip())
    print('restart_helper selftest: ' + ('PASS' if ok else f'FAIL (rc {rc}, {took:.1f} s)'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
