#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""












import os
import re
import shutil
import sys
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)

NAME = re.compile(r'#([0-9A-Fa-f]{8})#(\d)#(\d)(?:#([0-9A-Fa-f]{8}))?_')


def pack_index(src):
    ""
    paths = []
    if os.path.isfile(src):
        paths = [l.strip() for l in open(src, encoding='utf-8') if l.strip()]
    else:
        for root, _, files in os.walk(src):
            paths += [os.path.join(root, f) for f in files if f.lower().endswith(('.png', '.dds'))]
    idx = {}
    for p in sorted(paths):
        m = NAME.search(os.path.basename(p))
        if m:
            idx.setdefault((m[1].upper(), int(m[2]), int(m[3])), p)
    return idx


def read_map(path):
    ""
    out, seen = [], set()
    for line in open(path, encoding='utf-8', errors='replace'):
        if '|' not in line:
            continue
        a, b = line.split('|', 1)
        p = a.split()
        if len(p) < 5 or p[0] in seen:
            continue
        seen.add(p[0])
        out.append((p[0], int(p[2]), int(p[4]), [c.split(':')[0].upper() for c in b.split()]))
    return out


def matches(idx, maps):
    found = {}
    for m in maps:
        for name, fmt, siz, crcs in read_map(m):
            if name in found:
                continue
            for c in crcs:
                if (c, fmt, siz) in idx:
                    found[name] = idx[(c, fmt, siz)]
                    break
    return found








ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINK, MAP = 'n64hd.json', 'n64texmap.txt'


def entry_maps(gdir, gid):
    ""
    out = [os.path.join(gdir, MAP)]
    code = (gid or '').upper().replace('N64-', '')
    out.append(os.path.join(ROOT, 'config', 'n64maps', code + '.txt'))
    return [m for m in out if os.path.isfile(m)]


def map_names(maps):
    return {n for m in maps for n, _, _, _ in read_map(m)}


def zip_index(path):
    ""
    import zipfile
    idx = {}
    with zipfile.ZipFile(path) as z:
        for n in sorted(z.namelist()):
            if n.lower().endswith(('.png', '.dds')):
                m = NAME.search(n.rsplit('/', 1)[-1])
                if m:
                    idx.setdefault((m[1].upper(), int(m[2]), int(m[3])), n)
    return idx


def any_index(src):
    return zip_index(src) if os.path.isfile(src) and src.lower().endswith('.zip') else pack_index(src)


def link_info(gdir):
    try:
        import json
        return json.load(open(os.path.join(gdir, LINK), encoding='utf-8'))
    except (OSError, ValueError):
        return None


def app_prepare(gdir, gid, pack, src, out):
    ""

    import json
    idx = any_index(src)
    if not idx:
        return None
    maps = entry_maps(gdir, gid)
    found = matches(idx, maps)
    os.makedirs(out, exist_ok=True)
    if os.path.isfile(src):
        import zipfile
        with zipfile.ZipFile(src) as z:
            for name, mem in found.items():
                with z.open(mem) as f, open(os.path.join(out, name + os.path.splitext(mem)[1].lower()), 'wb') as g:
                    shutil.copyfileobj(f, g)
    else:
        for name, p in found.items():
            shutil.copyfile(p, os.path.join(out, name + os.path.splitext(p)[1].lower()))
    info = {'pack': pack, 'pictures': len(idx), 'seen': len(map_names(maps)), 'matched': len(found)}
    json.dump(info, open(os.path.join(gdir, LINK), 'w', encoding='utf-8'), indent=1)
    print(f'  N64 texture pack ({len(idx)} pictures, GLideN64 / Rice names): {len(found)} of the {info["seen"]} textures '
          f'seen in play so far are in it' + ('' if found else ' - none yet') + '. Sentinel learns which picture belongs to '
          'which texture while you play; new ones are added when the game closes.', flush=True)
    return len(found), info


def play_env(gdir):
    ""
    return {'N64TEX_MAP': os.path.join(gdir, MAP)} if link_info(gdir) else {}


def after_play(game, gdir, gid):
    ""

    info = link_info(gdir)
    if not info or not os.path.exists(info.get('pack', '')):
        return 0
    maps = entry_maps(gdir, gid)
    if len(map_names(maps)) <= info.get('seen', 0):
        return 0
    src = info['pack']
    if not (os.path.isdir(src) or src.lower().endswith('.zip')):
        new = None
    else:
        new = len(matches(any_index(src), maps)) - info.get('matched', 0)
        if new <= 0:
            info['seen'] = len(map_names(maps))
            import json
            json.dump(info, open(os.path.join(gdir, LINK), 'w', encoding='utf-8'), indent=1)
            return 0
    print(f'  N64 HD textures: this play showed {"" if new is None else str(new) + " "}more textures the pack has - '
          'adding them for the next start ...', flush=True)
    import hdtex
    hdtex.import_pack(game, src)
    return new or 1


def main(argv):
    if len(argv) >= 4 and argv[1] == 'convert':
        idx = pack_index(argv[2])
        found = matches(idx, argv[4:])
        os.makedirs(argv[3], exist_ok=True)
        for name, src in found.items():
            shutil.copyfile(src, os.path.join(argv[3], name + os.path.splitext(src)[1].lower()))
        total = sum(len(read_map(m)) for m in argv[4:])
        print(f'[n64tex] {len(found)} of {total} texture(s) seen in play are in the pack ({len(idx)} pictures) -> {argv[3]}')
        return 0
    if len(argv) == 4 and argv[1] == 'match':
        idx = pack_index(argv[2])
        found = matches(idx, [argv[3]])
        print(f'[n64tex] {len(found)} of {len(read_map(argv[3]))} texture(s) are in the pack ({len(idx)} pictures)')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
