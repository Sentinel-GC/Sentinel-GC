#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dest --force env: -"""














import hashlib
import http.client
import os
import time
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = [
    {'name': 'llvm-mingw', 'url': 'https://github.com/mstorsjo/llvm-mingw/releases/download/20240619/llvm-mingw-20240619-ucrt-x86_64.zip',
     'sha256': '810703594a7e3eea03385b5329c7ea3bd65f5e496b44cf1b68c17ff436d265e7', 'size': 142797010,
     'top': 'llvm-mingw-20240619-ucrt-x86_64', 'dest': 'llvm-mingw', 'check': 'bin/x86_64-w64-mingw32-gcc.exe'},
    {'name': 'SDL2', 'url': 'https://github.com/libsdl-org/SDL/releases/download/release-2.30.9/SDL2-devel-2.30.9-mingw.tar.gz',
     'sha256': 'b188d165dc4a0372042bff3d0c18e9bb90772581e92a7b8b47b521b47714f75c', 'size': 7423223,
     'top': None, 'dest': 'sdl2', 'check': 'SDL2-2.30.9/x86_64-w64-mingw32/lib/libSDL2.a'},
]

PYTHON = {'url': 'https://github.com/astral-sh/python-build-standalone/releases/download/20241016/'
                 'cpython-3.12.7+20241016-x86_64-pc-windows-msvc-install_only.tar.gz',
          'sha256': 'f05531bff16fa77b53be0776587b97b466070e768e6d5920894de988bdcd547a', 'size': 38116958}


def say(m):
    ""

    line = f'[setup] {m}'
    print(line, flush=True)
    try:
        with open(os.path.join(ROOT, 'setup_log.txt'), 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + line + '\n')
    except OSError:
        pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def download(url, path, size):

    for left in (2, 1, 0):
        try:
            return _download(url, path, size)
        except (OSError, http.client.HTTPException) as e:
            if not left:
                raise SystemExit(f'[setup] FAILED could not download {os.path.basename(path)} ({type(e).__name__}) - check the '
                                 'internet connection and press Try again') from None
            say(f'the download of {os.path.basename(path)} stopped ({type(e).__name__}) - trying again')
            time.sleep(RETRY_WAIT)


RETRY_WAIT = 3


def _download(url, path, size):
    tmp = path + '.part'
    with urllib.request.urlopen(url, timeout=60) as r, open(tmp, 'wb') as f:
        got, last = 0, -1
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b); got += len(b)
            pct = got * 100 // max(size, 1)
            if pct // 10 != last:
                last = pct // 10
                say(f'downloading {os.path.basename(path)}: {pct}% of {size / 2**20:.0f} MB')
    os.replace(tmp, path)


def install(item, tc, force):
    dest = os.path.join(tc, item['dest'])
    if os.path.exists(os.path.join(dest, item['check'])) and not force:
        say(f'{item["name"]}: already installed')
        return
    dl = os.path.join(tc, 'downloads')
    os.makedirs(dl, exist_ok=True)
    arc = os.path.join(dl, os.path.basename(item['url']))
    if not (os.path.exists(arc) and sha256(arc) == item['sha256']):
        download(item['url'], arc, item['size'])
    got = sha256(arc)
    if got != item['sha256']:
        os.remove(arc)
        raise SystemExit(f'[setup] FAILED {item["name"]}: checksum mismatch (got {got[:16]}..., expected '
                         f'{item["sha256"][:16]}...) - download damaged or changed; deleted, run Setup again')
    say(f'{item["name"]}: checksum OK, unpacking')
    tmp = dest + '.tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    if arc.endswith('.zip'):
        with zipfile.ZipFile(arc) as z:
            z.extractall(tmp)
    else:
        with tarfile.open(arc) as t:
            t.extractall(tmp, filter='tar') if hasattr(tarfile, 'data_filter') else t.extractall(tmp)
    shutil.rmtree(dest, ignore_errors=True)
    if item['top']:
        os.rename(os.path.join(tmp, item['top']), dest)
        shutil.rmtree(tmp)
    else:
        os.rename(tmp, dest)
    if not os.path.exists(os.path.join(dest, item['check'])):
        raise SystemExit(f'[setup] FAILED {item["name"]}: {item["check"]} missing after unpacking')
    say(f'{item["name"]}: installed')


def selftest(tc):
    cc = os.path.join(tc, 'llvm-mingw', 'bin', 'x86_64-w64-mingw32-gcc.exe')
    sdl = os.path.join(tc, 'sdl2', 'SDL2-2.30.9', 'x86_64-w64-mingw32')
    d = tempfile.mkdtemp(prefix='sentinel_selftest_')
    try:
        c = os.path.join(d, 't.c')
        open(c, 'w').write('#include <stdio.h>\n#include "SDL.h"\nint main(int argc, char **argv) { (void)argc; (void)argv;\n'
                           ' SDL_version v; SDL_GetVersion(&v); printf("selftest ok SDL %d.%d.%d\\n", v.major, v.minor, v.patch);'
                           ' return 0; }\n')
        exe = os.path.join(d, 't.exe')
        libs = ['-lkernel32', '-luser32', '-lgdi32', '-lwinmm', '-limm32', '-lole32', '-loleaut32', '-lversion', '-luuid',
                '-ladvapi32', '-lsetupapi', '-lshell32', '-ldinput8']
        r = subprocess.run([cc, '-O1', '-DSDL_MAIN_HANDLED', '-I' + os.path.join(sdl, 'include', 'SDL2'), c, '-o', exe, '-static',
                            os.path.join(sdl, 'lib', 'libSDL2.a')] + libs, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit('[setup] FAILED self-test compile: ' + ' | '.join(r.stderr.strip().splitlines()[:6]))
        out = subprocess.run([exe], capture_output=True, text=True, timeout=60).stdout.strip()
        if 'selftest ok' not in out:
            raise SystemExit(f'[setup] FAILED self-test run: "{out}"')
        say(f'self-test: compiled and ran a Windows program with SDL2 ({out.split("SDL ")[-1]})')
    finally:
        shutil.rmtree(d, ignore_errors=True)
    g = os.path.join(os.path.dirname(ROOT), 'gciso.exe')
    if os.path.exists(g):
        r = subprocess.run([g], capture_output=True, text=True)
        say('self-test: gciso.exe starts' if r.returncode == 2 and 'usage' in r.stderr else '[warning] gciso.exe did not print its usage')


def main():
    try:
        _main()
    except SystemExit as e:
        if isinstance(e.code, str):
            say(e.code.replace('[setup] ', ''))
            sys.exit(1)
        raise


def _main():
    a = sys.argv[1:]
    if not a or a[0] not in ('install', 'check'):
        print(__doc__); sys.exit(2)
    tc = os.path.abspath(a[a.index('--dest') + 1]) if '--dest' in a else os.path.join(ROOT, 'toolchain')
    if a[0] == 'check':
        missing = 0
        for it in ITEMS:
            ok = os.path.exists(os.path.join(tc, it['dest'], it['check']))
            missing += not ok
            say(f'{it["name"]}: {"installed" if ok else "MISSING"}')
        sys.exit(1 if missing else 0)
    os.makedirs(tc, exist_ok=True)
    for it in ITEMS:
        install(it, tc, '--force' in a)
    if platform.system() == 'Windows':
        selftest(tc)
    else:
        say('self-test skipped (not Windows)')
    say('READY')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
