#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --go --json env: -"""

















import json
import os
import shutil
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

KINDS = [
    ('texcheck', 'Texture check leftovers', 'Scratch pictures and unpacked disc files of the texture check. Made again when needed.', True),
    ('bench', 'Speed test logs', 'The log of every Speed test run. The results themselves are kept in the support folder.', True),
    ('temp', 'Temporary work folders', "Sentinel's own work folders in the temporary folder, older than a day.", True),
    ('build', 'Build work files', "Each game's compiler work files. Safe - but that game's next Update takes minutes longer.", False),
]
TEMP_PREFIXES = ('texrecipes_', 'texcheck_', 'texlearn_', 'texnames_', 'speedab_', 'fullshots_', 'hdauto_', 'sentinel_tmp_')
TEMP_AGE = 86400


def size_of(path):
    ""
    if os.path.isfile(path):
        try:
            return 1, os.path.getsize(path)
        except OSError:
            return 0, 0
    n = b = 0
    for dp, dn, fn in os.walk(path, onerror=lambda e: None):
        for f in fn:
            try:
                b += os.path.getsize(os.path.join(dp, f)); n += 1
            except OSError:
                pass
    return n, b


def game_paths(kind, gd):
    ""
    out = []
    if kind == 'texcheck':
        ha = os.path.join(gd, 'hdauto')
        for p in (os.path.join(ha, 'texlearn', 'check'), os.path.join(ha, 'texlearn', 'unpacked')):
            if os.path.isdir(p):
                out.append(p)
        for base in (ha, os.path.join(ha, 'texlearn')):
            for f in sorted(os.listdir(base)) if os.path.isdir(base) else []:
                if f.endswith('_extract') and os.path.isdir(os.path.join(base, f)):
                    out.append(os.path.join(base, f))
    elif kind == 'bench':
        b = os.path.join(gd, 'bench')
        out += [os.path.join(b, f) for f in sorted(os.listdir(b))] if os.path.isdir(b) else []
    elif kind == 'build':
        if os.path.isdir(os.path.join(gd, 'obj')):
            out.append(os.path.join(gd, 'obj'))
    return out


def temp_paths(tmp=None, now=None):
    tmp = tmp or tempfile.gettempdir(); now = now or time.time()
    out = []
    for f in sorted(os.listdir(tmp)) if os.path.isdir(tmp) else []:
        p = os.path.join(tmp, f)
        try:
            if f.startswith(TEMP_PREFIXES) and now - os.path.getmtime(p) > TEMP_AGE:
                out.append(p)
        except OSError:
            pass
    return out


def scan(games=None, tmp=None, kinds=None):
    ""
    import libpaths
    all_g = list(libpaths.all_games(games or os.path.join(ROOT, 'games')))
    res = []
    for kind, title, why, default in KINDS:
        if kinds and kind not in kinds:
            continue
        e = {'kind': kind, 'title': title, 'why': why, 'default': default, 'files': 0, 'bytes': 0, 'games': {}, 'paths': []}
        if kind == 'temp':
            for p in temp_paths(tmp):
                n, b = size_of(p); e['files'] += n; e['bytes'] += b; e['paths'].append(p)
        else:
            for g, gd in all_g:
                for p in game_paths(kind, gd):
                    n, b = size_of(p); e['files'] += n; e['bytes'] += b; e['paths'].append(p)
                    e['games'][g] = e['games'].get(g, 0) + b
        res.append(e)
    return res


def clean(kinds, games=None, tmp=None, dry=True):
    ""

    known = {k[0] for k in KINDS}
    bad = [k for k in kinds if k not in known]
    if bad:
        raise ValueError(f'not a kind of leftover: {", ".join(bad)} (kinds: {", ".join(sorted(known))})')
    out = {'files': 0, 'bytes': 0, 'failed': []}
    for e in scan(games, tmp, kinds):
        for p in e['paths']:
            n, b = size_of(p)
            if not dry:
                try:
                    if os.path.isdir(p) and not os.path.islink(p):
                        shutil.rmtree(p)
                    else:
                        os.remove(p)
                except OSError:
                    out['failed'].append(p)
                    n2, b2 = size_of(p); n -= n2; b -= b2
            out['files'] += n; out['bytes'] += b
    return out


def gb(b):
    return f'{b / 2 ** 30:.1f} GB' if b >= 2 ** 30 else f'{b / 2 ** 20:.0f} MB'


def main(argv):
    a = [x for x in argv[1:] if not x.startswith('--')]
    if not a or a[0] not in ('scan', 'clean'):
        print(__doc__); return 2
    if a[0] == 'scan':
        res = scan()
        if '--json' in argv:
            print(json.dumps(res, indent=1)); return 0
        for e in res:
            top = ', '.join(f'{g} {gb(b)}' for g, b in sorted(e['games'].items(), key=lambda x: -x[1])[:4])
            print(f'{e["kind"]:9} {gb(e["bytes"]):>9}  {e["files"]:>8} file(s)  {e["title"]}' + (f'  ({top})' if top else ''))
        print(f'tidy: {gb(sum(e["bytes"] for e in res if e["default"]))} can go without any cost '
              f'(+ {gb(sum(e["bytes"] for e in res if not e["default"]))} build work files): tidy.py clean <kind> --go')
        return 0
    if len(a) < 2:
        print('tidy: clean needs the kinds to remove (tidy.py scan lists them)'); return 2
    try:
        r = clean(a[1:], dry='--go' not in argv)
    except ValueError as e:
        print(f'tidy: {e}'); return 2
    print(f'tidy: {"removed" if "--go" in argv else "would remove"} {r["files"]} file(s), {gb(r["bytes"])}'
          + (f'; {len(r["failed"])} could not be removed (in use?): {r["failed"][0]}' if r['failed'] else '')
          + ('' if '--go' in argv else '  (--go does it)'))
    return 1 if r['failed'] else 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv))
