#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""



































import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
PROG = os.environ.get('SENTINEL_PROG') or os.path.dirname(ROOT)
GAMES = os.path.join(ROOT, 'games')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
LAYERS = {'pack': 'hdtex', 'ai': 'hdtex_ai', 'fill': 'hdtex_fill', 'mine': 'hdtex_mine', 'try': 'hdtex_try'}
AI_MARK = 'made by Sentinel'
PNG_TAG = b'Sentinel AI'
MODES = ('', '1', 'pack', 'fill', 'ai')
DROP = 'Dolphin HD Textures drop here'
IS_WIN = platform.system() == 'Windows'


def drop_folder():
    return os.path.join(os.environ.get('SENTINEL_PROG') or PROG, DROP)


def converter():
    ""
    src = os.path.join(TOOLS, 'hdtexconv.c')
    exe = os.path.join(ROOT, 'build', 'hdtexconv' + ('.exe' if IS_WIN else ''))



    import hashlib


    bc7 = [os.path.join(TOOLS, 'bc7enc', n) for n in ('bc7enc.cpp', 'bc7decomp.cpp', 'bc7wrap.cpp')]
    h = hashlib.sha1()
    for f in [src] + bc7:
        h.update(open(f, 'rb').read())
    want = h.hexdigest()
    stamp = exe + '.src'
    try:
        have = open(stamp).read().strip()
    except OSError:
        have = ''
    if os.path.exists(exe) and have == want:
        return exe
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    if IS_WIN:
        sys.path.insert(0, TOOLS)
        import build
        lm = build.find_toolchain('llvm-mingw')
        cc = os.path.join(lm, 'bin', 'x86_64-w64-mingw32-g++.exe') if lm else None
        if not cc or not os.path.exists(cc):
            raise RuntimeError('no compiler found (toolchain\\llvm-mingw) - run the engine self-test in the Doctor tab')
        cmd = [cc, '-O2', '-I' + os.path.join(ROOT, 'runtime'), '-o', None, '-x', 'c', src, '-x', 'c++'] + bc7 + ['-static']
    else:
        cc = os.environ.get('HDTEX_CXX') or shutil.which('g++') or shutil.which('clang++') or 'g++'
        cmd = [cc, '-O2', '-I' + os.path.join(ROOT, 'runtime'), '-o', None, '-x', 'c', src, '-x', 'c++'] + bc7 + ['-lm']


    tmp = exe + f'.{os.getpid()}.tmp' + ('.exe' if IS_WIN else '')
    cmd[cmd.index(None)] = tmp
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or not os.path.exists(tmp):
        raise RuntimeError('could not build the HD texture converter: ' + (r.stdout + r.stderr)[-400:])
    try:
        os.replace(tmp, exe)
    except OSError:
        os.remove(tmp)
        if not os.path.exists(exe):
            raise
    open(stamp, 'w').write(want)
    return exe


def pack_game_id(zpath):
    ""
    try:
        with open(zpath, 'rb') as f:
            f.seek(0, 2); n = f.tell(); tail = min(n, 65557); f.seek(n - tail); t = f.read(tail)
            e = t.rfind(b'PK\x05\x06')
            if e < 0:
                return ''
            cdsize, cdoff = struct.unpack('<II', t[e + 12:e + 20])
            if cdoff == 0xFFFFFFFF or cdsize == 0xFFFFFFFF:
                l = t.rfind(b'PK\x06\x07', 0, e)
                if l < 0:
                    return ''
                eo = struct.unpack('<Q', t[l + 8:l + 16])[0]
                f.seek(eo); z = f.read(56)
                if z[:4] != b'PK\x06\x06':
                    return ''
                cdsize, cdoff = struct.unpack('<QQ', z[40:56])
            f.seek(cdoff); cd = f.read(min(cdsize, 1 << 20))
        p = 0
        while p + 46 <= len(cd) and cd[p:p + 4] == b'PK\x01\x02':
            nl, xl, cl = struct.unpack('<HHH', cd[p + 28:p + 34])
            name = cd[p + 46:p + 46 + nl].decode('utf-8', 'replace').replace('\\', '/')
            if '/' in name and name.split('/')[0]:
                top = name.split('/')[0]
                if len(top) == 6 and top.isalnum():
                    return top.upper()
            p += 46 + nl + xl + cl
    except OSError:
        pass
    return ''


TEX_EXT = ('.png', '.dds')


def is_texture(name):
    ""
    b = name.replace('\\', '/').rsplit('/', 1)[-1].lower()
    return b.startswith('tex1_') and b.endswith(TEX_EXT)


def archive_kind(name):
    ""
    n = name.lower()
    if n.endswith('.zip'):
        return 'zip'
    if n.endswith('.7z') or re.search(r'\.7z\.0*1$', n):
        return '7z'
    if n.endswith('.rar') and not re.search(r'\.part0*[2-9]\d*\.rar$', n):
        return 'rar'
    return ''


def built_ids():
    ""
    out = {}
    try:
        for g, _ in libpaths.all_games(GAMES):
            i = game_id(g)
            if i:
                out[i.upper()] = g
    except OSError:
        pass
    return out


def ids_in(names, want=None):
    ""
    want = want if want is not None else built_ids()
    found = []
    for n in names:
        for tok in re.split(r'[^A-Za-z0-9]+', n):
            t = tok.upper()
            if len(t) == 6 and t.isalnum() and t not in found and (t in want or re.match(r'^[GDPR][A-Z0-9]{3}[0-9A-Z]{2}$', t)):
                found.append(t)
    return sorted(found, key=lambda t: t not in want)


def describe(names):
    ""
    import collections
    c = collections.Counter()
    for n in names:
        b = n.replace('\\', '/').rsplit('/', 1)[-1]
        if not b:
            continue
        ext = b.rsplit('.', 1)[-1].lower() if '.' in b else '(no extension)'
        c['.7z (split)' if re.match(r'^\d{3}$', ext) and '.7z.' in b.lower() else '.' + ext if ext[0] != '(' else ext] += 1
    if not c:
        return 'it is empty'
    parts = ', '.join(f'{n} {e}' for e, n in c.most_common(6))
    hint = ''
    if any(e in c for e in ('.jpg', '.jpeg', '.bmp', '.tga', '.webp')):
        hint = ' - Dolphin packs use PNG or DDS pictures named tex1_...; JPG/BMP/TGA files are not used by Dolphin either'
    elif c.get('.png') or c.get('.dds'):
        hint = ' - the pictures are not named the way Dolphin names them (tex1_<width>x<height>_<code>_<format>.png)'
    return f'it holds {parts}{hint}'


def find_7z():
    ""
    cands = [shutil.which(x) for x in ('7z', '7za', '7zr')]
    if IS_WIN:
        for v in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432'):
            if os.environ.get(v):
                cands.append(os.path.join(os.environ[v], '7-Zip', '7z.exe'))
    cands.append(os.path.join(ROOT, 'build', '7zr.exe' if IS_WIN else '7zr'))
    return next((c for c in cands if c and os.path.exists(c)), None)


def get_7zr():
    ""
    if not IS_WIN:
        return None
    import urllib.request
    dst = os.path.join(ROOT, 'build', '7zr.exe')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    print('  this pack is a 7-Zip archive: downloading the small official 7-Zip extractor (7zr.exe) from 7-zip.org once ...', flush=True)
    try:
        with urllib.request.urlopen('https://www.7-zip.org/a/7zr.exe', timeout=60) as r, open(dst + '.part', 'wb') as f:
            shutil.copyfileobj(r, f)
        os.replace(dst + '.part', dst)
        return dst
    except Exception as e:
        print(f'  (download failed: {e})')
        return None


def extract_archive(path, dest, kind):
    ""


    os.makedirs(dest, exist_ok=True)
    if kind == '7z':
        sys.path.insert(0, TOOLS)
        import sevenzip
        try:
            n = sevenzip.extract_all(path, dest, lambda k: k % 500 == 0 and print(f'  unpacked {k} files ...', flush=True))
            print(f'  unpacked {n} files', flush=True)
            return
        except sevenzip.Unsupported as e:
            print(f'  ({os.path.basename(path)} uses {e} - handing it to 7-Zip)', flush=True)
        except ValueError as e:
            raise RuntimeError(f'{os.path.basename(path)}: {e}')
    tool = find_7z() or (get_7zr() if kind == '7z' else None)
    if not tool or (kind == 'rar' and os.path.basename(tool).lower().startswith('7zr')):
        raise RuntimeError(f'{os.path.basename(path)} is a {".rar" if kind == "rar" else ".7z"} archive Sentinel cannot open by '
                           f'itself - install 7-Zip (free, 7-zip.org) and import again'
                           + ('' if kind == '7z' else ' (or unpack it and choose the folder)'))
    r = subprocess.run([tool, 'x', '-y', '-o' + dest, path], capture_output=True, text=True, errors='replace')
    if r.returncode:
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        raise RuntimeError(f'7-Zip could not unpack {os.path.basename(path)}: ' + ' / '.join(tail)
                           + (' (a volume of the split archive missing?)' if re.search(r'\.0*1$', path) else ''))


def resolve_pack(src, work, depth=0):
    ""
    import zipfile
    notes = []
    if depth > 3:
        raise RuntimeError('archives nested more than 3 deep - unpack the pack by hand')
    if os.path.isdir(src):
        names, inner = [], []
        for dp, dn, fn in os.walk(src):
            for f in fn:
                rel = os.path.relpath(os.path.join(dp, f), src).replace('\\', '/')
                names.append(rel)
                if archive_kind(f):
                    inner.append(os.path.join(dp, f))
        if any(is_texture(n) for n in names):
            return src, notes
        for i, a in enumerate(sorted(inner)):
            notes.append(f'unpacking {os.path.basename(a)} (inside the pack)')
            sub = os.path.join(work, f'in{depth}_{i}')
            if archive_kind(a) != 'zip':
                print(f'  unpacking {os.path.basename(a)} ...', flush=True)
                extract_archive(a, sub, archive_kind(a))
                return resolve_pack(sub, work, depth + 1)
            r, n2 = resolve_pack(a, work, depth + 1)
            return r, notes + n2
        raise RuntimeError(f'no HD textures found in {os.path.basename(src)}: {describe(names)}')
    kind = archive_kind(os.path.basename(src))
    if kind == 'zip':
        try:
            with zipfile.ZipFile(src) as z:
                names = [n for n in z.namelist() if not n.endswith('/')]
                if any(is_texture(n) for n in names):
                    return src, notes
                inner = [n for n in names if archive_kind(n.rsplit('/', 1)[-1])]
                if inner:
                    sub = os.path.join(work, f'z{depth}')
                    os.makedirs(sub, exist_ok=True)
                    first = inner[0]
                    stem = re.sub(r'\.0*1$', '', first)
                    take = [n for n in names if n == first or (stem != first and n.startswith(stem + '.'))]
                    print(f'  unpacking {first.rsplit("/", 1)[-1]} from {os.path.basename(src)} ({len(take)} file(s)) ...', flush=True)
                    for n in take:
                        z.extract(n, sub)
                    notes.append(f'{os.path.basename(src)} holds {first.rsplit("/", 1)[-1]}' + (f' in {len(take)} parts' if len(take) > 1 else ''))
                    r, n2 = resolve_pack(os.path.join(sub, first), work, depth + 1)
                    return r, notes + n2
        except zipfile.BadZipFile:
            raise RuntimeError(f'{os.path.basename(src)} is not a working zip file (damaged, or still downloading?)')
        raise RuntimeError(f'no HD textures found in {os.path.basename(src)}: {describe(names)}')
    if kind in ('7z', 'rar'):
        sub = os.path.join(work, f'x{depth}')
        print(f'  unpacking {os.path.basename(src)} ...', flush=True)
        extract_archive(src, sub, kind)
        r, n2 = resolve_pack(sub, work, depth + 1)
        return r, [f'unpacked {os.path.basename(src)}'] + n2
    raise RuntimeError(f'{os.path.basename(src)} is not a pack Sentinel can read (a .zip, .7z, .7z.001, .rar or a folder)')


def pack_names(path, limit=20000):
    ""
    import zipfile
    names = [os.path.basename(path.rstrip('/\\'))]
    try:
        if os.path.isdir(path):
            for dp, dn, fn in os.walk(path):
                rel = os.path.relpath(dp, path).replace('\\', '/')
                names += [rel + '/' + x for x in dn] + [rel + '/' + x for x in fn]
                if len(names) > limit:
                    break
        elif archive_kind(path) == 'zip':
            with zipfile.ZipFile(path) as z:
                names += z.namelist()[:limit]
    except (OSError, zipfile.BadZipFile):
        pass
    return names


def short_codes(names):
    ""

    out = []
    for n in names:
        for part in re.split(r'[\\/]', n)[:-1] or []:
            t = part.upper()
            if len(t) == 3 and t.isalnum() and t[0] in 'GDPR' and t not in out:
                out.append(t)
    return out


def tex_keys(names):
    ""
    out = set()
    for n in names:
        b = n.replace('\\', '/').rsplit('/', 1)[-1]
        m = re.match(r'tex1_(\d+)x(\d+)_(?:m_)?([0-9a-fA-F]{16})', b)
        if m:
            out.add((int(m.group(1)), int(m.group(2)), m.group(3).lower()))
    return out


def game_tex_keys(game):
    ""
    names = []
    try:
        import hdauto
        for d in (os.path.join(hdauto.work_dir(game), 'orig'), hdauto.new_dir(game)):
            if os.path.isdir(d):
                names += os.listdir(d)
    except Exception:
        pass
    return tex_keys(names)


def pack_match(game, path):
    ""
    g = game_tex_keys(game)
    if not g:
        return 0, 0
    return len(g), len(g & tex_keys(pack_names(path)))


def pack_ids(path):
    ""
    import zipfile
    names = [os.path.basename(path.rstrip('/\\'))]
    try:
        if os.path.isdir(path):
            for dp, dn, fn in os.walk(path):
                names += dn
                names += fn[:50]
                if len(names) > 2000:
                    break
        elif archive_kind(path) == 'zip':
            with zipfile.ZipFile(path) as z:
                names += [n for n in z.namelist()[:5000]]
    except (OSError, zipfile.BadZipFile):
        pass
    return ids_in(names)


def packs():
    ""
    d = drop_folder()
    if not os.path.isdir(d):
        return []
    out = []
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        if f.endswith('.part') or f.startswith('.'):
            continue
        if archive_kind(f) or os.path.isdir(p):
            ids = pack_ids(p)
            sc = short_codes(pack_names(p, 3000)) if not ids else []
            out.append((p, ids[0] if ids else sc[0] if sc else ''))
    return out


def dolphin_folders():
    ""
    roots = []
    home = os.path.expanduser('~')
    for b in (os.path.join(home, 'Documents', 'Dolphin Emulator'), os.path.join(os.environ.get('APPDATA', ''), 'Dolphin Emulator'),
              os.path.join(home, '.local', 'share', 'dolphin-emu'), os.path.join(home, '.dolphin-emu'),
              os.environ.get('DOLPHIN_USER_DIR', '')):
        if b and os.path.isdir(os.path.join(b, 'Load', 'Textures')):
            roots.append(os.path.join(b, 'Load', 'Textures'))
    out = {}
    for r in roots:
        for f in sorted(os.listdir(r)):
            p = os.path.join(r, f)
            if os.path.isdir(p) and len(f) == 6 and f.isalnum():
                out.setdefault(f.upper(), p)
    return out


def game_id(game):
    try:
        return json.load(open(os.path.join(libpaths.game_dir(game, GAMES), 'game.json'), encoding='utf-8')).get('id', '')
    except (OSError, ValueError):
        return ''


def layer(game, name, games=None):
    ""
    d = os.path.join(libpaths.game_dir(game, games or GAMES), LAYERS[name])
    idx, binf = os.path.join(d, 'hdtex.idx'), os.path.join(d, 'hdtex.bin')
    try:
        with open(idx, 'rb') as f:
            h = f.read(12)
        if h[:8] != b'SHDIDX1\x00' or not os.path.exists(binf):
            return None
        label = ''
        try:
            label = open(os.path.join(d, 'pack.txt'), encoding='utf-8').read().strip()
        except OSError:
            pass
        q = 'best' if os.path.exists(os.path.join(d, QUALITY_FILE)) and open(os.path.join(d, QUALITY_FILE)).read().strip() == 'best' else 'standard'
        return {'textures': struct.unpack('<I', h[8:12])[0], 'mb': round(os.path.getsize(binf) / 1048576), 'label': label, 'quality': q}
    except OSError:
        return None






QUALITY_FILE = 'quality.txt'


def quality(game, games=None):
    ""
    try:
        e = json.load(open(os.path.join(libpaths.game_dir(game, games or GAMES), 'env.json'), encoding='utf-8'))
    except (OSError, ValueError):
        e = {}
    return 'best' if isinstance(e, dict) and e.get('HDTEX_QUALITY') == 'best' else 'standard'


def set_quality(game, q, games=None):
    if q not in ('best', 'standard'):
        raise RuntimeError(f'quality must be standard or best (not {q})')
    p = os.path.join(libpaths.game_dir(game, games or GAMES), 'env.json')
    try:
        e = json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        e = {}
    if q == 'best':
        e['HDTEX_QUALITY'] = 'best'
    else:
        e.pop('HDTEX_QUALITY', None)
    import safefile; safefile.write_json(p, e)


def requality(game, q):
    ""


    set_quality(game, q)
    out = {}
    stale = [n for n in LAYERS if (layer(game, n) or {}).get('quality', q) != q]
    if not stale:
        print(f'HD texture quality for {game}: {q} - nothing to prepare again')
        return out
    if 'pack' in stale:
        try:
            import_pack(game, quiet=True)
            out['pack'] = 'done'
        except RuntimeError as e:
            out['pack'] = f'kept: {e}'
            print(f'  the pack stays at its old quality: {e}')
    if 'ai' in stale or 'fill' in stale:
        import hdauto
        if hdauto.has_ai_work(game):
            hdauto.build_layers(game)
            for n in ('ai', 'fill'):
                if n in stale:
                    out[n] = 'done'
        else:
            for n in ('ai', 'fill'):
                if n in stale:
                    out[n] = 'kept: the AI results are not there any more - Remake HD textures (AI)'
    if 'mine' in stale:
        import hdpick
        hdpick.rebuild(game); out['mine'] = 'done'
    if 'try' in stale:
        import hdpick
        hdpick.rebuild_try(game); out['try'] = 'done'
    print(f'HD texture quality for {game}: {q} - ' + ', '.join(f'{n} {v}' for n, v in out.items()))
    return out


def migrate(game):
    ""
    g = libpaths.game_dir(game, GAMES)
    cur, ai = os.path.join(g, LAYERS['pack']), os.path.join(g, LAYERS['ai'])
    try:
        label = open(os.path.join(cur, 'pack.txt'), encoding='utf-8').read()
    except OSError:
        return False
    if AI_MARK in label and not os.path.exists(ai):
        os.replace(cur, ai)
        return True
    return False


def mode_dirs(game, mode, games=None):
    ""
    have = {n: layer(game, n, games) is not None for n in LAYERS}
    path = lambda n: os.path.join(libpaths.game_dir(game, games or GAMES), LAYERS[n])
    if mode in ('', '0', None):
        return []
    if mode == 'pack':
        names = ['pack']
    elif mode == 'fill':
        names = ['pack', 'fill'] if have['pack'] else ['ai']
    elif mode == 'ai':
        names = ['ai']
    elif mode == 'mine':
        names = ['mine']
    else:
        names = ['pack', 'fill'] if have['pack'] else ['ai']
    return [path(n) for n in names if have[n]]


def remove(game, which='pack'):
    ""
    g = libpaths.game_dir(game, GAMES)
    names = {'pack': ['pack'], 'ai': ['ai', 'fill'], 'fill': ['fill'], 'all': ['pack', 'ai', 'fill']}.get(which)
    if not names:
        raise RuntimeError(f'remove what? pack, ai, fill or all (not {which})')
    for n in names:
        shutil.rmtree(os.path.join(g, LAYERS[n]), ignore_errors=True)
    return names


def status(game):
    ""
    try:
        migrate(game)
    except OSError:
        pass
    d = os.path.join(libpaths.game_dir(game, GAMES), 'hdtex')
    st = {'imported': False, 'textures': 0, 'mb': 0, 'pack': '', 'available': '', 'unsure': '', 'drop': DROP, 'id': '',
          'dolphin': ''}
    gid = game_id(game)
    st['id'] = gid
    for z, i in packs():
        if gid and (i == gid or (len(i) == 3 and gid[:3].upper() == i)):
            st['available'] = os.path.basename(z); break
    if not st['available']:
        st['unsure'] = next((os.path.basename(z) for z, i in packs() if not i), '')
    st['dolphin'] = dolphin_folders().get(gid.upper(), '') if gid else ''
    idx = os.path.join(d, 'hdtex.idx')
    if os.path.exists(idx) and os.path.exists(os.path.join(d, 'hdtex.bin')):
        with open(idx, 'rb') as f:
            h = f.read(12)
        if h[:8] == b'SHDIDX1\x00':
            st['imported'] = True
            st['textures'] = struct.unpack('<I', h[8:12])[0]
            st['mb'] = round(os.path.getsize(os.path.join(d, 'hdtex.bin')) / 1048576)
            try:
                st['pack'] = open(os.path.join(d, 'pack.txt'), encoding='utf-8').read().strip()
            except OSError:
                pass
    st['layers'] = {n: layer(game, n) for n in LAYERS}
    st['quality'] = quality(game)
    st['imported'] = any(st['layers'].values())
    if not st['layers']['pack']:
        st['textures'] = (st['layers']['ai'] or {}).get('textures', 0); st['mb'] = (st['layers']['ai'] or {}).get('mb', 0)
    try:
        import hdauto
        st['ai'] = hdauto.status(game)
    except Exception:
        st['ai'] = {}
    return st


def size_mb(path):
    ""
    if os.path.isdir(path):
        n = 0
        for dp, dn, fn in os.walk(path):
            for f in fn:
                try:
                    n += os.path.getsize(os.path.join(dp, f))
                except OSError:
                    pass
        return n / 1048576
    try:
        return os.path.getsize(path) / 1048576
    except OSError:
        return 0.0


def room_check(where, need_mb, what):
    ""

    d = where
    while d and not os.path.isdir(d):
        d = os.path.dirname(d)
    free = float(os.environ['HD_ROOM_MB']) if os.environ.get('HD_ROOM_MB') else shutil.disk_usage(d or '.').free / 1048576
    if free < need_mb + 500:
        raise RuntimeError(f'not enough room on the drive for {what}: about {need_mb:.0f} MB needed (+ 500 MB to spare), '
                           f'{free:.0f} MB free on {os.path.splitdrive(os.path.abspath(d or "."))[0] or d} - free some space first')
    return free


def pick_pack(game, gid):
    ""
    pk = packs()


    unnamed = []
    for z, i in pk:
        if not i:
            known, hit = pack_match(game, z)
            if known and hit * 50 > known:
                unnamed.append(z)
    cand = ([z for z, i in pk if i == gid] or [z for z, i in pk if len(i) == 3 and gid[:3].upper() == i] or unnamed
            or [p for i, p in dolphin_folders().items() if i == gid])
    if not cand and any(not i for z, i in pk):
        raise RuntimeError(f'the HD pack waiting in the drop folder does not say which game it is for, and its texture names '
                           f'do not match {game}\'s (or this game has not shown its textures yet) - if it IS for this game, '
                           f'press "Choose an HD pack" and pick it yourself')
    if not cand:
        raise RuntimeError(f'no HD texture pack for disc {gid} in "{drop_folder()}" - put the pack there (.zip, .7z, '
                           f'.rar or its folder; a pack for this game names {gid} somewhere), or press "Choose a pack"')
    return cand[0]


def import_pack(game, zpath=None, quiet=False):
    ""
    gdir = libpaths.game_dir(game, GAMES)
    if not os.path.isdir(gdir):
        raise RuntimeError(f'{game} is not built here')
    gid = game_id(game)
    if not zpath:
        zpath = pick_pack(game, gid)
    if not os.path.exists(zpath):
        raise RuntimeError(f'{zpath} does not exist')
    mb = size_mb(zpath)
    room_check(gdir, mb * 2.5, f'this HD pack ({mb:.0f} MB)')
    print(f'HD pack {os.path.basename(zpath.rstrip("/" + chr(92)))} ({mb:.0f} MB): unpacked into {os.path.join(gdir, "hdtex.unpack")} '
          f'(removed afterwards), converted into {os.path.join(gdir, "hdtex")}', flush=True)
    ids = pack_ids(zpath)
    if ids and gid and gid.upper() not in ids:
        other = built_ids().get(ids[0])
        print(f'note: the pack names {ids[0]}' + (f' ({other})' if other else '') + f', this game is {gid}'
              + (' - a PAL / Japanese / other-region pack? ' if ids[0][:3] == gid[:3] else ' - ')
              + 'textures that do not belong to it are simply unused')
    exe = converter()
    work = os.path.join(gdir, 'hdtex.unpack')
    shutil.rmtree(work, ignore_errors=True)
    try:
        if gid.upper().startswith('N64-'):
            import n64tex
            n64src = zpath
            if not os.path.isdir(zpath) and archive_kind(os.path.basename(zpath)) in ('7z', 'rar'):
                n64src = os.path.join(work, 'x64')
                print(f'  unpacking {os.path.basename(zpath)} ...', flush=True)
                extract_archive(zpath, n64src, archive_kind(os.path.basename(zpath)))
            r = n64tex.app_prepare(gdir, gid, zpath, n64src, os.path.join(work, 'n64'))
            if r is not None:
                if not r[0]:
                    shutil.rmtree(os.path.join(gdir, LAYERS['pack']), ignore_errors=True)
                    st = status(game)
                    print(f'HD textures for {game}: the pack is linked; play the game and its textures are added as they '
                          'appear (when the game closes).')
                    return st
                st = convert_layer(game, os.path.join(work, 'n64'), 'pack', os.path.basename(zpath.rstrip('/' + chr(92))),
                                   quiet, label_src=os.path.join(work, 'n64'))
                after_pack_import(game)
                st = status(game)
                print(f'HD textures ready for {game}: {st["textures"]} textures, {st["mb"]} MB. Switch "HD textures" on above Play.')
                return st
        src, notes = resolve_pack(zpath, work)
        for n in notes:
            print(f'  {n}')
        target = 'ai' if is_ai_pack(src) else 'pack'
        if target == 'ai':
            print('  this pack was made by Sentinel\'s "Make HD textures (AI)" - it becomes the AI layer, not the pack')
            import hdauto
            hdauto.adopt(game, src)
            st = dict(layer(game, 'ai') or {'textures': 0, 'mb': 0}, imported=True)
        else:
            st = convert_layer(game, src, target, os.path.basename(zpath.rstrip('/' + chr(92))), quiet, label_src=zpath)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if target == 'pack':
        after_pack_import(game)
        st = status(game)
    print(f'HD textures ready for {game}: {st["textures"]} textures, {st["mb"]} MB. Switch "HD textures" on above Play.')
    return st


def is_ai_pack(src):
    ""
    if not os.path.isdir(src):
        return False
    pngs, tagged = 0, 0
    for dp, dn, fn in os.walk(src):
        if 'sentinel_ai.json' in fn:
            return True
        for f in fn:
            if f.lower().endswith('.png') and pngs < 40:
                pngs += 1
                try:
                    with open(os.path.join(dp, f), 'rb') as h:
                        tagged += PNG_TAG in h.read(256)
                except OSError:
                    pass
    return pngs >= 4 and tagged * 2 > pngs


def after_pack_import(game):
    ""

    try:
        import hdauto
        if hdauto.has_ai_work(game):
            hdauto.build_layers(game)
    except Exception as e:
        print(f'  (AI fill not updated: {e})')
    try:
        import sentinel_settings
        p = os.path.join(libpaths.game_dir(game, GAMES), 'env.json')
        env = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
        if env.get('HDTEX') == 'ai':
            env['HDTEX'] = '1'
            import safefile; safefile.write_json(p, env)
            print('  HD textures mode: Pack + AI fill (was AI only)')
        _ = sentinel_settings
    except (OSError, ValueError, ImportError):
        pass


def convert_layer(game, src, target, label, quiet=False, extra=(), label_src=''):
    ""

    gdir = libpaths.game_dir(game, GAMES)
    gid = game_id(game)
    exe = converter()
    new, cur = os.path.join(gdir, LAYERS[target] + '.new'), os.path.join(gdir, LAYERS[target])
    shutil.rmtree(new, ignore_errors=True)
    os.makedirs(new)
    try:
        if label_src and not os.path.isdir(label_src) and archive_kind(label_src) != 'zip':
            free = shutil.disk_usage(gdir).free
            if free < 3 * os.path.getsize(label_src):
                print(f'  note: {free / 2**30:.1f} GB free on this drive - unpacking may need more', flush=True)
        best = quality(game) == 'best'
        print(f'Converting {label} for {gid or game} ' + ('at Best quality (BC7 - several times slower) ...' if best else
              '(about a minute per GB of pack) ...'), flush=True)
        r = subprocess.run([exe, src, gid or 'GAME', new] + (['--quiet'] if quiet else []) + list(extra) + (['--bc7'] if best else []))
        if r.returncode or not os.path.exists(os.path.join(new, 'hdtex.idx')):
            raise RuntimeError('conversion failed - see the lines above')
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise
    used = os.path.join(cur, 'hdtex_used.txt')
    if os.path.exists(used):
        shutil.copy(used, os.path.join(new, 'hdtex_used.txt'))
    open(os.path.join(new, 'pack.txt'), 'w', encoding='utf-8').write(label + '\n')
    if best:
        open(os.path.join(new, QUALITY_FILE), 'w').write('best\n')
    shutil.rmtree(cur, ignore_errors=True)
    os.replace(new, cur)
    return status(game) if target == 'pack' else dict(layer(game, target) or {}, imported=True)


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    try:
        if a[0] == 'packs':
            for z, i in packs():
                print(f'{i or "?":7s} {z}')
            if not packs():
                print(f'(no .zip in "{drop_folder()}")')
            return 0
        if a[0] == 'dolphin':
            for i, p in sorted(dolphin_folders().items()):
                print(f'{i} {p}')
            if not dolphin_folders():
                print('(no Dolphin Load/Textures folder found on this PC)')
            return 0
        if a[0] == 'converter':
            print(converter()); return 0
        if a[0] == 'import' and len(a) > 1:
            import_pack(a[1], a[2] if len(a) > 2 else None); return 0
        if a[0] == 'status' and len(a) > 1:
            print(json.dumps(status(a[1]), indent=1)); return 0
        if a[0] == 'remove' and len(a) > 1:
            print('removed:', ', '.join(LAYERS[n] for n in remove(a[1], a[2] if len(a) > 2 else 'pack'))); return 0
        if a[0] == 'quality' and len(a) > 2:
            requality(a[1], a[2]); return 0
        if a[0] == 'layers' and len(a) > 1:
            migrate(a[1])
            for n in LAYERS:
                print(f'{n:5s} {LAYERS[n]:11s} {layer(a[1], n) or "-"}')
            for m in MODES[1:]:
                print(f'mode {m:5s}: {[os.path.basename(d) for d in mode_dirs(a[1], m)]}')
            return 0
    except RuntimeError as e:
        print(f'hdtex: {e}'); return 1
    print(__doc__); return 2


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
