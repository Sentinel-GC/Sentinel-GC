#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --prog env: -"""











import json
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)


def png_size(b):
    if b[:8] != b'\x89PNG\r\n\x1a\n' or b[12:16] != b'IHDR':
        return None
    return struct.unpack('>II', b[16:24])


def ico_from_png(png, out):
    ""
    b = open(png, 'rb').read()
    sz = png_size(b)
    if not sz:
        raise ValueError(f'{png}: not a PNG')
    w, h = sz
    entry = struct.pack('<BBBBHHII', w if w < 256 else 0, h if h < 256 else 0, 0, 0, 1, 32, len(b), 6 + 16)
    tmp = out + '.new'
    with open(tmp, 'wb') as f:
        f.write(struct.pack('<HHH', 0, 1, 1) + entry + b)
    os.replace(tmp, out)
    return out


def picture(gid, prog, prefer='disc'):
    ""
    kinds = ('disc', 'cover') if prefer != 'cover' else ('cover', 'disc')
    for k in kinds:
        own = os.path.join(prog, 'Artwork', f'{gid}{"" if k == "cover" else "_" + k}.png')
        dl = os.path.join(prog, 'cache', 'art', gid, f'{k}.png')
        for p in (own, dl):
            if os.path.isfile(p):
                try:
                    if png_size(open(p, 'rb').read(32)):
                        return p, k
                except OSError:
                    pass
    return None, None


def make(gdir, prog, prefer='disc', pick=None):
    ""

    try:
        gid = json.load(open(os.path.join(gdir, 'game.json'), encoding='utf-8')).get('id', '')
    except (OSError, ValueError):
        return None
    src, kind = None, None
    if pick:
        for k in (('disc', 'cover') if prefer != 'cover' else ('cover', 'disc')):
            p = pick(gid, k)
            try:
                if p and png_size(open(p, 'rb').read(32)):
                    src, kind = p, k; break
            except OSError:
                pass
    else:
        src, kind = picture(gid, prog, prefer)
    if not src:
        return None
    ico, meta = os.path.join(gdir, 'icon.ico'), os.path.join(gdir, 'icon.json')
    want = {'from': src, 'mtime': int(os.path.getmtime(src)), 'kind': kind}
    try:
        if os.path.isfile(ico) and json.load(open(meta, encoding='utf-8')) == want:
            return ico
    except (OSError, ValueError):
        pass
    ico_from_png(src, ico)
    json.dump(want, open(meta, 'w', encoding='utf-8'))
    return ico


def desktop_dir():
    home = os.environ.get('USERPROFILE') or os.path.expanduser('~')
    for d in (os.path.join(home, 'Desktop'), os.path.join(home, 'OneDrive', 'Desktop')):
        if os.path.isdir(d):
            return d
    return os.path.join(home, 'Desktop')


def desktop_shortcut(gdir, game, title, prog, py, cli, prefer='disc', where=None, pick=None):
    ""
    import mkshortcut
    ico = make(gdir, prog, prefer, pick)
    pyw = os.path.join(os.path.dirname(py), 'pythonw.exe')
    exe = pyw if os.path.isfile(pyw) else py
    name = ''.join(c for c in title if c not in '<>:"/\\|?*').strip() or game
    out = os.path.join(where or desktop_dir(), name + '.lnk')
    data = mkshortcut.make_lnk(exe, workdir=os.path.dirname(cli), icon=ico, args=f'"{cli}" play {game}', desc=f'Play {title} (Project Sentinel)')
    open(out, 'wb').write(data)
    return out, ico


def main(a):
    if len(a) >= 3 and a[0] == 'ico':
        print(ico_from_png(a[1], a[2])); return 0
    if len(a) >= 2 and a[0] == 'make':
        prog = a[a.index('--prog') + 1] if '--prog' in a else os.path.dirname(ROOT)
        sys.path.insert(0, TOOLS)
        import libpaths
        p = make(libpaths.game_dir(a[1], os.path.join(ROOT, 'games')), prog)
        print(p or f'{a[1]}: no disc or cover picture yet (Get artwork first)')
        return 0 if p else 1
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
