#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --force --from env: -"""










import os
import shutil
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TC = os.path.join(os.path.dirname(ROOT), 'toolchains')
ITEMS = [
    ('llvm-mingw', 'https://github.com/mstorsjo/llvm-mingw/releases/download/20240619/'
                   'llvm-mingw-20240619-ucrt-ubuntu-20.04-x86_64.tar.xz',
     'llvm-mingw-20240619-ucrt-ubuntu-20.04-x86_64', 'bin/x86_64-w64-mingw32-gcc'),
    ('sdl2', 'https://github.com/libsdl-org/SDL/releases/download/release-2.30.9/SDL2-devel-2.30.9-mingw.tar.gz',
     None, 'SDL2-2.30.9/x86_64-w64-mingw32/lib/libSDL2.a'),
]


STAGED = 'work/Desktop/Project Sentinel/cloud_tools'


def unpack_backup(src, force=False):
    ""

    arc = os.path.join(src, 'toolchains.tar.gz')
    if not os.path.isfile(arc):
        return False
    home = os.path.dirname(TC)
    for name, check in (('toolchains.tar.gz', os.path.join(TC, ITEMS[0][0], ITEMS[0][3])),
                        ('vk.tar.gz', os.path.join(home, 'vk'))):
        a = os.path.join(src, name)
        if not os.path.isfile(a):
            print(f'{name}: not in {src} (skipped)')
            continue
        if os.path.exists(check) and not force:
            print(f'{name}: already present')
            continue
        with tarfile.open(a) as t:
            t.extractall(home, filter="tar") if hasattr(tarfile, "data_filter") else t.extractall(home)
        print(f'{name}: unpacked from {src}')
    return all(os.path.exists(os.path.join(TC, n, c)) for n, _, _, c in ITEMS)


def main():
    if any(x in ('-h', '--help') for x in sys.argv[1:]):
        print(__doc__); return 0
    force = '--force' in sys.argv
    a = sys.argv[1:]
    if '--from' in a:
        src = a[a.index('--from') + 1] if a.index('--from') + 1 < len(a) else ''
        if not os.path.isdir(src):
            sys.stderr.write(f'fetch_toolchains.py: error: --from {src!r} is not a folder\n'); sys.exit(2)
        if not unpack_backup(src, force):
            sys.stderr.write(f'fetch_toolchains.py: error: no complete toolchains backup in {src}\n'); sys.exit(1)
        print('toolchains: ok (from the backup, no download)'); return 0
    if os.path.isdir(STAGED) and unpack_backup(STAGED, force):
        print('toolchains: ok (from the staged backup, no download)'); return 0
    os.makedirs(TC, exist_ok=True)
    for name, url, topdir, check in ITEMS:
        dest = os.path.join(TC, name)
        if os.path.exists(os.path.join(dest, check)) and not force:
            print(f'{name}: already present ({dest})')
            continue
        arc = os.path.join(TC, os.path.basename(url))
        print(f'{name}: downloading {url}', flush=True)
        subprocess.run(['curl', '-sSL', '--fail', '-o', arc, url], check=True)
        tmp = dest + '.tmp'
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        with tarfile.open(arc) as t:
            t.extractall(tmp, filter="tar") if hasattr(tarfile, "data_filter") else t.extractall(tmp)
        shutil.rmtree(dest, ignore_errors=True)
        if topdir:
            os.rename(os.path.join(tmp, topdir), dest)
            shutil.rmtree(tmp)
        else:
            os.rename(tmp, dest)
        os.remove(arc)
        ok = os.path.exists(os.path.join(dest, check))
        print(f'{name}: {"ok" if ok else "MISSING " + check} -> {dest}')
        if not ok:
            sys.exit(1)
    print('next: the imports of every game in config/games.json (notes 14 J7.2); Windows builds happen on the player\'s PC (Sentinel), not here')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
