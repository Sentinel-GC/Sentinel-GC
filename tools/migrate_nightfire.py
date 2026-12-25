#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dest --dry-run --program env: -"""












import os
import shutil
import sys

FOLDERS = ['game', 'vdisc', 'bench', 'recordings']
FILES = ['nightfire.exe.syms', 'nightfire_exe.zip', 'nightfire_log.txt', 'nightfire_log.prof',
         'nightfire.ico', 'MemoryCardA.raw', 'controls.txt', 'gamecontrollerdb.txt', 'Play NightFire.bat',
         'Record Mission.bat', 'Benchmark.bat', 'README.txt', 'nightfire_settings.bat',
         'nightfire.exe']

PROTECTED = {'engine', 'import', 'support', 'cache', 'survey', 'reports', 'engine.zip', 'gciso.exe', 'sentinel_log.txt'}


def default_program():
    eng = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.environ.get('SENTINEL_PROGRAM') or os.path.dirname(eng)


def plan(prog, dest):
    ""
    moves, problems = [], []
    if not os.path.isfile(os.path.join(prog, 'nightfire.exe')):
        problems.append(f'no nightfire.exe in {prog} - the hand-built NightFire is not there (already moved?)')
    for name in FOLDERS + FILES:
        if name.lower() in PROTECTED:
            problems.append(f'refusing to move protected item {name}')
            continue
        src = os.path.join(prog, name)
        want_dir = name in FOLDERS
        if not os.path.exists(src):
            continue
        if want_dir != os.path.isdir(src):
            problems.append(f'{name}: expected a {"folder" if want_dir else "file"}')
            continue
        dst = os.path.join(dest, name)
        if os.path.exists(dst):
            problems.append(f'{dst} already exists - not overwriting it')
            continue
        moves.append((src, dst))
    if os.path.normcase(os.path.abspath(dest)).startswith(os.path.normcase(os.path.abspath(prog)) + os.sep):
        problems.append('the target folder is inside the program folder')
    return moves, problems


def migrate(prog, dest, dry_run=False):
    moves, problems = plan(prog, dest)
    print(f'[migrate] hand-built NightFire: {prog} -> {dest}')
    if problems:
        for p in problems:
            print(f'[migrate] STOP: {p}')
        print('[migrate] nothing was moved.')
        return 1
    for src, dst in moves:
        print(f'[migrate] {"would move" if dry_run else "move"} {os.path.basename(src)}{os.sep if os.path.isdir(src) else ""}')
    if dry_run:
        print(f'[migrate] dry run: {len(moves)} items would move.')
        return 0
    os.makedirs(dest, exist_ok=True)
    done = 0
    for src, dst in moves:
        try:
            shutil.move(src, dst)
            done += 1
        except OSError as e:
            print(f'[migrate] FAILED on {os.path.basename(src)}: {e}')
            print(f'[migrate] {done} of {len(moves)} moved; close NightFire / Explorer windows and click again '
                  '(the moved items are already in the target; the rest stay put).')
            return 1
    with open(os.path.join(dest, 'MOVED BY SENTINEL.txt'), 'w', encoding='utf-8') as f:
        f.write(f'The hand-built NightFire (session 2) moved here from {prog} by Sentinel.\r\n'
                'Play NightFire.bat still works from this folder. Sentinel now builds NightFire itself (Library).\r\n')
    print(f'[migrate] OK: {done} items moved. Next: in Sentinel, select NightFire -> Import disc -> Build the PC game.')
    return 0


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    prog = a[a.index('--program') + 1] if '--program' in a else default_program()
    dest = a[a.index('--dest') + 1] if '--dest' in a else os.path.join(os.path.dirname(os.path.abspath(prog)), 'NightFireByHand')
    return migrate(prog, dest, '--dry-run' in a)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
