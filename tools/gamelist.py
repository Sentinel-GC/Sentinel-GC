#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""




import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG = os.path.join(ROOT, 'config', 'games.json')


def games():
    return json.load(open(REG))['games']


def find(name):
    for g in games():
        if name in (g['pc'], g['cloud'], g['import']):
            return g
    return None


def cloud_name(name):
    g = find(name)
    return g['cloud'] if g else name


def import_dir(name):
    g = find(name)
    return f'/home/user/import/{g["import"]}' if g else None


def main():
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); return 0
    if sys.argv[1:]:
        sys.stderr.write(f'gamelist.py: error: unexpected argument {sys.argv[1]} (it takes none; see --help)\n'); return 2
    for g in games():
        print(f'{g["title"]:28s} PC {g["pc"]:18s} cloud {g["cloud"]:18s} import /home/user/import/{g["import"]:10s} '
              f'PC import "{g["pc_import"]}"  notes {g.get("notes") or "-"}{"  (partial import)" if g.get("partial_import") else ""}')
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
