#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""

















import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ENGINE, 'tools')
sys.path.insert(0, TOOLS)
import libpaths

PROG = libpaths.program()
GAMES = os.path.join(ENGINE, 'games')
IMPORT = os.path.join(PROG, 'import')
TEXT_EXT = ('.json', '.txt', '.bat', '.d', '.ini', '.cfg')


def say(m):
    print(m, flush=True)


def tree_size(d):
    n = files = 0
    for dp, _, fs in os.walk(d):
        for f in fs:
            try:
                n += os.path.getsize(os.path.join(dp, f)); files += 1
            except OSError:
                pass
    return n, files


def gb(n):
    return f'{n / 1e9:.1f} GB' if n >= 1e8 else f'{n / 1e6:.0f} MB'


def libraries():
    ""
    roots = [PROG] + libpaths.extra_roots(PROG)
    return list(zip(roots, libpaths.games_dirs(GAMES, PROG), libpaths.import_dirs(IMPORT, PROG)))


def _n(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def plan(game, dest):
    ""
    out = {'ok': False, 'why': '', 'moves': [], 'game': game}
    if not game or os.sep in game or '/' in game or game.startswith('.'):
        out['why'] = 'unknown game'; return out
    src_gd = libpaths.game_dir(game, GAMES, PROG)
    gj = os.path.join(src_gd, 'game.json')
    if not os.path.exists(gj):
        out['why'] = f'{game} is not built (no game.json)'; return out
    j = json.load(open(gj, encoding='utf-8'))
    out['title'] = j.get('short_title') or j.get('title') or game
    src_imp = j.get('import_dir', '')
    if not src_imp or not os.path.isdir(src_imp):
        out['why'] = f'its imported disc files are missing ({src_imp or "no import folder recorded"}) - import the disc again'; return out
    libs = libraries()
    dl = [L for L in libs if _n(L[0]) == _n(dest)]
    if not dl:
        out['why'] = f'{dest} is not a library folder - add it in Settings -> Library folders first'; return out
    root, dgames, dimport = dl[0]
    here = libpaths.library_of(src_gd, GAMES, IMPORT, PROG)
    if here is not None and _n(libs[here][0]) == _n(root):
        out['why'] = f'{out["title"]} is already in {root}'; return out
    for g, d in libpaths.all_games(GAMES, PROG):
        if g == game:
            continue
        try:
            if _n(json.load(open(os.path.join(d, 'game.json'), encoding='utf-8')).get('import_dir', '')) == _n(src_imp):
                out['why'] = f'its disc files are shared with {g} - move that game first'; return out
        except (OSError, ValueError):
            pass
    dst_gd, dst_imp = os.path.join(dgames, game), os.path.join(dimport, os.path.basename(os.path.normpath(src_imp)))
    for d in (dst_gd, dst_imp):
        if os.path.exists(d):
            out['why'] = f'{d} already exists (left from an earlier move?) - delete or rename it first'; return out
    same = libpaths.drive_of(src_gd) == libpaths.drive_of(dgames) and libpaths.drive_of(src_imp) == libpaths.drive_of(dimport)
    total = 0
    for s, d in ((src_imp, dst_imp), (src_gd, dst_gd)):
        b, f = tree_size(s); total += b
        out['moves'].append((s, d, b, f))
    free = libpaths.free_bytes(root)
    need = 0 if same else total + (1 << 30)
    out.update(src_gd=src_gd, src_imp=src_imp, dst_gd=dst_gd, dst_imp=dst_imp, total=total, need=need, free=free,
               same_drive=same, dest=root, exe=j.get('exe', ''))
    if need > free:
        out['why'] = f'not enough free space in {root}: needs {gb(need)}, {gb(free)} free'; return out
    out['ok'] = True
    return out


def copy_tree(src, dst, done, total):
    ""
    for dp, dns, fs in os.walk(src):
        rel = os.path.relpath(dp, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in fs:
            s = os.path.join(dp, f)
            shutil.copy2(s, os.path.join(dst, rel, f))
            done += os.path.getsize(s)
            if total and (done * 50 // total) != ((done - os.path.getsize(s)) * 50 // total):
                say(f'[move] copy {done * 100 // total}% ({gb(done)} of {gb(total)})')
    return done


def same_files(a, b):
    ""
    for dp, _, fs in os.walk(a):
        for f in fs:
            s = os.path.join(dp, f)
            d = os.path.join(b, os.path.relpath(s, a))
            if not os.path.isfile(d) or os.path.getsize(d) != os.path.getsize(s):
                return d
    return None


def rewrite_paths(gd, pairs):
    ""
    forms = []
    for old, new in pairs:
        old, new = os.path.normpath(old), os.path.normpath(new)
        forms += [(old, new), (old.replace('\\', '\\\\'), new.replace('\\', '\\\\')),
                  (old.replace('\\', '/'), new.replace('\\', '/'))]
    changed = []
    for dp, dns, fs in os.walk(gd):
        for f in fs:
            p = os.path.join(dp, f)
            if not f.lower().endswith(TEXT_EXT) or os.path.getsize(p) > 32 << 20:
                continue
            try:
                t = open(p, encoding='utf-8', errors='surrogateescape').read()
            except OSError:
                continue
            t2 = t
            for o, n in forms:
                if o and o != n:
                    t2 = re.sub(re.escape(o) + r'(?=[\\/"\'\s;,]|$)', lambda m: n, t2, flags=re.M)
            if t2 != t:
                open(p, 'w', encoding='utf-8', errors='surrogateescape').write(t2); changed.append(os.path.relpath(p, gd))
    return changed


def test_start(gd, secs=20):
    ""
    lj = os.path.join(gd, 'launch.json')
    j = json.load(open(lj, encoding='utf-8'))
    for p in [j['exe']] + j['args'][:2]:
        if not os.path.exists(p):
            return False, f'missing after the move: {p}'
    tmp = tempfile.mkdtemp(prefix='sentinel_move_')
    env = dict(os.environ, HIDDENWINDOW='1', NOWINDOW='1', VOLUME='0', RUN_SECONDS=str(secs),
               MEMCARD_A=os.path.join(tmp, 'card.raw'), SHADER_CACHE=os.path.join(tmp, 'shaders.bin'))
    log = os.path.join(tmp, 'log.txt')
    try:
        with open(log, 'w', encoding='utf-8', errors='replace') as f:
            p = subprocess.Popen([j['exe']] + j['args'], cwd=j.get('cwd') or gd, stdout=f, stderr=subprocess.STDOUT, env=env)
            try:
                p.wait(timeout=secs + 60)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait()
            try:
                import procguard
                procguard.ensure_ended(p)
            except Exception:
                pass
        t = open(log, encoding='utf-8', errors='replace').read()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    root = re.findall(r'\[dvd\] disc root: (.*)', t)
    files = re.findall(r'\[dvd\] virtual disc: (\d+) files', t)
    vi = re.findall(r'vi_fields=(\d+)', t)
    if not files or int(files[-1]) == 0:
        return False, 'the game did not find its disc files'
    if '[dvd] read of file not copied yet' in t or '[dvd] short read' in t:
        return False, 'the game could not read all of its disc files'
    if vi and int(vi[-1]) < 30:
        return False, f'the game showed only {vi[-1]} pictures'
    return True, f'disc root {root[-1].strip() if root else "?"}, {files[-1]} disc files, {vi[-1] if vi else "?"} pictures'


def move(game, dest):
    pl = plan(game, dest)
    if not pl['ok']:
        say(f'[move] cannot move: {pl["why"]}'); return 1
    try:
        import procguard
        if pl['exe'] and procguard.running(pl['exe']):
            say(f'[move] cannot move: {pl["title"]} is running - close the game first'); return 1
    except Exception:
        pass
    say(f'[move] {pl["title"]}: {gb(pl["total"])} -> {pl["dest"]}' + (' (same drive: renamed, instant)' if pl['same_drive'] else ''))
    made, t0 = [], time.time()
    try:
        if pl['same_drive']:
            for s, d, _, _ in pl['moves']:
                os.makedirs(os.path.dirname(d), exist_ok=True)
                os.rename(s, d); made.append((s, d))
        else:
            done = 0
            for s, d, _, _ in pl['moves']:
                made.append((None, d))
                done = copy_tree(s, d, done, pl['total'])
            for s, d, _, _ in pl['moves']:
                bad = same_files(s, d)
                if bad:
                    raise RuntimeError(f'copy check failed: {bad}')
            say('[move] copy checked: every file arrived complete')
        changed = rewrite_paths(pl['dst_gd'], [(pl['src_imp'], pl['dst_imp']), (pl['src_gd'], pl['dst_gd'])])
        say(f'[move] paths updated in {len(changed)} file(s): {", ".join(changed[:6])}{" ..." if len(changed) > 6 else ""}')
        if os.environ.get('GAMEMOVE_NOTEST') != '1':
            say('[move] test start (hidden, sound off, 20 s) ...')
            ok, why = test_start(pl['dst_gd'])
            if not ok:
                raise RuntimeError(f'test start failed: {why}')
            say(f'[move] test start OK: {why}')
    except Exception as e:
        say(f'[move] FAILED: {e} - putting everything back')
        renamed = False
        for s, d in reversed(made):
            if s is None:
                shutil.rmtree(d, ignore_errors=True)
            else:
                try:
                    os.rename(d, s); renamed = True
                except OSError as e2:
                    say(f'[move] could not move {d} back ({e2}) - move it back to {s} by hand')
        if renamed and os.path.isdir(pl['src_gd']):
            rewrite_paths(pl['src_gd'], [(pl['dst_imp'], pl['src_imp']), (pl['dst_gd'], pl['src_gd'])])
        return 1
    if not pl['same_drive']:
        for s, _, _, _ in pl['moves']:
            shutil.rmtree(s, ignore_errors=True)
            if os.path.exists(s):
                say(f'[move] note: some old files could not be deleted ({s}) - delete that folder by hand')
    say(f'[move] done in {time.time() - t0:.0f} s: {pl["title"]} is now in {pl["dest"]} (HD and AI textures, saves and '
        'recordings moved with it)')
    return 0


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a[0] not in ('plan', 'move') or len(a) != 3:
        sys.stderr.write('gamemove.py: error: usage: gamemove.py plan|move <game> <library folder>\n'); return 2
    if a[0] == 'plan':
        pl = plan(a[1], a[2])
        for s, d, b, f in pl['moves']:
            say(f'  {s} -> {d}  ({gb(b)}, {f} files)')
        say(f'{"OK" if pl["ok"] else "cannot move: " + pl["why"]}' + (f' - needs {gb(pl["need"])}, {gb(pl["free"])} free'
                                                                        if pl.get('total') is not None and pl['ok'] else ''))
        return 0 if pl['ok'] else 1
    return move(a[1], a[2])


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
