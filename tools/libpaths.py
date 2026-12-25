#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --program env: -"""















import json
import os
import shutil
import sys

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_GAMES = os.path.join(ENGINE, 'games')


def program(prog=None):
    return prog or os.environ.get('SENTINEL_PROGRAM') or os.environ.get('SENTINEL_PROG') or os.path.dirname(ENGINE)


def settings(prog=None):
    try:
        import safefile
        return safefile.read_json(os.path.join(program(prog), 'sentinel_settings.json'))
    except (OSError, ValueError):
        return {}


def _norm(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def extra_roots(prog=None, existing=True):
    ""

    out, seen = [], set()
    for r in settings(prog).get('library_folders') or []:
        if not isinstance(r, str) or not r.strip():
            continue
        r = os.path.abspath(r.strip())
        if _norm(r) in seen or (existing and not os.path.isdir(r)):
            continue
        seen.add(_norm(r)); out.append(r)
    return out


def games_dirs(default_games=None, prog=None):
    return [default_games or DEFAULT_GAMES] + [os.path.join(r, 'games') for r in extra_roots(prog)]


def import_dirs(default_import=None, prog=None):
    return [default_import or os.path.join(program(prog), 'import')] + [os.path.join(r, 'import') for r in extra_roots(prog)]


def games_root(game, default_games=None, prog=None):
    ""
    dirs = games_dirs(default_games, prog)
    have = [d for d in dirs if game and os.path.isdir(os.path.join(d, game))]
    for d in have:
        if any(os.path.exists(os.path.join(d, game, f)) for f in ('launch.json', 'game.json')):
            return d
    return have[0] if have else dirs[0]


def game_dir(game, default_games=None, prog=None):
    return os.path.join(games_root(game, default_games, prog), game)


def all_games(default_games=None, prog=None):
    ""
    out, seen = [], set()
    for d in games_dirs(default_games, prog):
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for g in names:
            p = os.path.join(d, g)
            if g.lower() not in seen and os.path.isdir(p):
                seen.add(g.lower()); out.append((g, p))
    for i, (g, p) in enumerate(out):
        r = games_root(g, default_games, prog)
        if os.path.normcase(os.path.join(r, g)) != os.path.normcase(p):
            out[i] = (g, os.path.join(r, g))
    return out


IMPORTING = '.importing'


def half_import(stem, default_import=None, prog=None):
    ""
    for d in import_dirs(default_import, prog):
        p = os.path.join(d, stem)
        if stem and os.path.isdir(p) and os.path.exists(p + IMPORTING):
            return p
    return ''


def all_imports(default_import=None, prog=None):
    ""
    out = []
    for d in import_dirs(default_import, prog):
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        out += [(n, os.path.join(d, n)) for n in names if os.path.isdir(os.path.join(d, n))
                and not os.path.exists(os.path.join(d, n + IMPORTING))]
    return out


def library_of(path, default_games=None, default_import=None, prog=None):
    ""
    p = _norm(path)
    for i, (g, im) in enumerate(zip(games_dirs(default_games, prog), import_dirs(default_import, prog))):
        for base in (g, im):
            if p == _norm(base) or p.startswith(_norm(base) + os.sep):
                return i
    return None


def games_root_for_import(import_dir, default_games=None, default_import=None, prog=None):
    ""

    i = library_of(import_dir, default_games, default_import, prog)
    return games_dirs(default_games, prog)[i or 0]


def _pkey(p):
    ""
    k = str(p).replace('\\', '/').rstrip('/')
    return k.lower() if os.name == 'nt' else k


def _rebase(p, pairs):
    ""
    if not isinstance(p, str):
        return p
    k = _pkey(p)
    for old, new in pairs:
        ok = _pkey(old)
        if ok and (k == ok or k.startswith(ok + '/')):
            rest = str(p).replace('\\', '/').rstrip('/')[len(ok):].lstrip('/')
            return os.path.join(new, *rest.split('/')) if rest else new
    return p


def relocate(gd, default_games=None, default_import=None, prog=None):
    ""





    lj = os.path.join(gd, 'launch.json')
    try:
        L = json.load(open(lj, encoding='utf-8'))
    except (OSError, ValueError):
        return None
    exe = L.get('exe') or ''
    if not exe or os.path.exists(exe):
        return None
    base = str(exe).replace('\\', '/').rsplit('/', 1)[-1]
    if not os.path.exists(os.path.join(gd, base)):
        return None
    old_gd = L.get('cwd') or str(exe).replace('\\', '/').rsplit('/', 1)[0]
    pairs = [(old_gd, gd)]
    gj = os.path.join(gd, 'game.json')
    try:
        G = json.load(open(gj, encoding='utf-8'))
    except (OSError, ValueError):
        G = None
    old_imp = (G or {}).get('import_dir') or ''
    if old_imp and not os.path.isdir(old_imp):
        name = str(old_imp).replace('\\', '/').rstrip('/').rsplit('/', 1)[-1]
        lib = library_of(gd, default_games, default_import, prog)
        cands = [d for n, d in all_imports(default_import, prog) if n == name]
        cands.sort(key=lambda d: library_of(d, default_games, default_import, prog) != lib)
        if cands:
            pairs.append((old_imp, cands[0]))
    L2 = dict(L, exe=_rebase(exe, pairs), cwd=_rebase(L.get('cwd'), pairs) if L.get('cwd') else gd,
              args=[_rebase(a, pairs) for a in L.get('args') or []])
    json.dump(L2, open(lj, 'w', encoding='utf-8'), indent=1)
    if G is not None:
        for k in ('exe', 'vdisc', 'import_dir'):
            if k in G:
                G[k] = _rebase(G[k], pairs)
        json.dump(G, open(gj, 'w', encoding='utf-8'), indent=1)
    rt = os.path.join(gd, 'vdisc', 'root.txt')
    if os.path.exists(rt):
        t = open(rt, encoding='utf-8', errors='replace').read()
        open(rt, 'w', encoding='utf-8').write(_rebase(t.strip(), pairs) + ('\n' if t.endswith('\n') else ''))
    pb = os.path.join(gd, 'Play.bat')
    if os.path.exists(pb):
        a = ' '.join(f'"{x}"' for x in L2['args'])
        g = os.path.basename(gd)
        open(pb, 'w', newline='').write(f'@echo off\r\ncd /d "%~dp0"\r\n"{base}" {a} > {g}_log.txt 2>&1\r\n')
    return old_gd


def relocate_all(default_games=None, default_import=None, prog=None, log=None):
    ""
    moved = []
    for g, gd in all_games(default_games, prog):
        try:
            old = relocate(gd, default_games, default_import, prog)
        except Exception as e:
            if log:
                log(f'[library] {g}: could not update its folder paths ({e})')
            continue
        if old:
            moved.append((g, old))
            if log:
                log(f'[library] {g}: its folder moved (was {old}) - paths updated to {gd}')
    return moved


def free_bytes(path):
    p = os.path.abspath(path)
    while p and not os.path.exists(p):
        q = os.path.dirname(p)
        if q == p:
            break
        p = q
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return 0


def drive_of(path):
    d = os.path.splitdrive(os.path.abspath(path))[0]
    if d:
        return d.upper()
    try:
        p = os.path.abspath(path)
        while not os.path.ismount(p):
            p = os.path.dirname(p)
        return p
    except OSError:
        return '/'


def import_dir_for_new(default_import=None, prog=None, need=0):
    ""

    dirs = import_dirs(default_import, prog)
    want = settings(prog).get('new_games_to') or ''
    if want == 'most_space':
        return max(dirs, key=lambda d: free_bytes(d))
    if want:
        for r, d in zip([None] + extra_roots(prog), dirs):
            if r and _norm(r) == _norm(want):
                return d
    return dirs[0]


def describe(default_games=None, default_import=None, prog=None):
    ""
    out = []
    roots = [program(prog)] + extra_roots(prog)
    for i, (r, g, im) in enumerate(zip(roots, games_dirs(default_games, prog), import_dirs(default_import, prog))):
        try:
            names = sorted(n for n in os.listdir(g) if os.path.isfile(os.path.join(g, n, 'game.json')))
        except OSError:
            names = []
        out.append({'path': r, 'games_dir': g, 'import_dir': im, 'drive': drive_of(r), 'free': free_bytes(r),
                    'games': names, 'main': i == 0})
    missing = [r for r in extra_roots(prog, existing=False) if not os.path.isdir(r)]
    for r in missing:
        out.append({'path': r, 'games_dir': os.path.join(r, 'games'), 'import_dir': os.path.join(r, 'import'),
                    'drive': drive_of(r), 'free': 0, 'games': [], 'main': False, 'missing': True})
    return out


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a[0] != 'show':
        sys.stderr.write(f'libpaths.py: error: unknown command {a[0]!r} (see libpaths.py --help)\n'); return 2
    prog = a[a.index('--program') + 1] if '--program' in a and a.index('--program') + 1 < len(a) else None
    if prog and not os.path.isdir(prog):
        sys.stderr.write(f'libpaths.py: error: no such folder: {prog}\n'); return 1
    for L in describe(prog=prog):
        tag = 'Project Sentinel folder' if L['main'] else ('NOT FOUND (drive not connected?)' if L.get('missing') else 'library folder')
        print(f'{L["path"]}  [{tag}]  {L["free"] / 1e9:.1f} GB free  - {len(L["games"])} game(s): {", ".join(L["games"]) or "-"}')
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())


def rel_name(path, base):
    ""



    f, bs = path.replace('\\', '/').rstrip('/'), base.replace('\\', '/').rstrip('/')
    return f[len(bs) + 1:] if f.lower().startswith(bs.lower() + '/') else '/'.join(f.split('/')[-2:])


def disc_copy_missing(gd):
    ""


    import json
    try:
        j = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return ''
    a = j.get('args') or []
    dol = a[0] if a and isinstance(a[0], str) else ''
    if dol.replace('\\', '/').lower().endswith('/sys/main.dol') and not os.path.isfile(dol):
        return os.path.dirname(os.path.dirname(dol))
    return ''
