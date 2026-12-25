#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""

















import json
import os
import sys

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ENGINE, 'tools')
sys.path.insert(0, TOOLS)
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import libpaths
import mkdisc

GAMES = os.path.join(ENGINE, 'games')
CHUNK = 1 << 20


def say(m):
    print(m, flush=True)


def game_dir(game):
    return libpaths.game_dir(game, GAMES, libpaths.program())


def read_index(vdisc):
    ""
    lines = mkdisc.host_path_text(open(os.path.join(vdisc, 'disc.idx'), 'rb').read()).split('\n')
    rows = []
    for ln in lines[1:]:
        if ln.strip():
            off, size, host = ln.split(' ', 2)
            rows.append((int(off), int(size), host))
    return lines[0], rows


def write_index(vdisc, head, rows):
    p = os.path.join(vdisc, 'disc.idx')
    with open(p + '.new', 'wb') as f:
        f.write(head.encode('ascii') + b'\n')
        for off, size, host in rows:
            f.write(f'{off} {size} '.encode('ascii') + mkdisc.host_path_bytes(host) + b'\n')
    os.replace(p + '.new', p)


def rel_of(host):
    return host.split('|', 1)[1] if host.startswith('@') else host[1:] if host.startswith('?') else host


def same_bytes(path, image_f, at, size):
    ""
    if os.path.getsize(path) != size:
        return False
    image_f.seek(at)
    with open(path, 'rb') as f:
        left = size
        while left:
            a = f.read(min(CHUNK, left))
            if not a or image_f.read(len(a)) != a:
                return False
            left -= len(a)
    return True


def plan(game, image):
    ""

    gd = game_dir(game)
    vdisc = os.path.join(gd, 'vdisc')
    if not os.path.exists(os.path.join(vdisc, 'disc.idx')):
        raise ValueError(f'{game} has no virtual disc yet (build the game first)')
    if not os.path.isfile(image):
        raise ValueError(f'the disc image is not there: {image}')
    try:
        in_image = mkdisc.image_files(image)
    except ValueError as e:
        raise ValueError(f'{os.path.basename(image)} cannot be read as a disc image ({e}). Shrunken images (.nkit, .gcz, '
                         '.rvz, .ciso) keep their files in another layout - this game keeps its unpacked copy')
    root = mkdisc.read_path_file(os.path.join(vdisc, 'root.txt'))
    head, rows = read_index(vdisc)
    out, n = [], {'image': 0, 'bytes': 0, 'kept': 0, 'differ': 0, 'absent': 0, 'missing': 0}
    differ = []
    with open(image, 'rb') as imf:
        for off, size, host in rows:
            rel = rel_of(host)
            at = in_image.get(b'/'.join(mkdisc.fst_name_bytes(p) for p in rel.split('/')))
            local = os.path.join(root, rel)
            have = os.path.isfile(local)
            if not at or at[1] != size:
                n['absent' if have else 'missing'] += 1
                out.append((off, size, rel if have else '?' + rel)); continue
            if have and not same_bytes(local, imf, at[0], size):
                n['differ'] += 1; differ.append(rel)
                out.append((off, size, rel)); continue
            n['image'] += 1; n['bytes'] += size; n['kept'] += have
            out.append((off, size, f'@{at[0]}|{rel}'))
    if not n['image']:
        raise ValueError(f'{os.path.basename(image)} holds none of this game\'s files - it is another disc')
    return head, out, n, differ


def apply(gd, quiet=False):
    ""

    pj = os.path.join(gd, 'disc_image.json')
    if not os.path.exists(pj):
        return False
    try:
        image = json.load(open(pj, encoding='utf-8'))['image']
        head, rows, n, differ = plan(os.path.basename(gd), image)
    except (ValueError, KeyError, OSError) as e:
        if not quiet:
            say(f'[discimage] this game read from its disc image before; not this time: {e}')
        return False
    vdisc = os.path.join(gd, 'vdisc')
    write_index(vdisc, head, rows)
    mkdisc.write_path_file(os.path.join(vdisc, 'image.txt'), image)
    if not quiet:
        say(f'[discimage] {n["image"]} files are read from the disc image again ({image})')
    return True


def off(game, quiet=False):
    gd = game_dir(game)
    vdisc = os.path.join(gd, 'vdisc')
    head, rows = read_index(vdisc)
    root = mkdisc.read_path_file(os.path.join(vdisc, 'root.txt'))
    out, gone = [], 0
    for o, size, host in rows:
        rel = rel_of(host)
        have = os.path.isfile(os.path.join(root, rel))
        gone += host.startswith('@') and not have
        out.append((o, size, rel if have else '?' + rel))
    write_index(vdisc, head, out)
    for p in (os.path.join(vdisc, 'image.txt'), os.path.join(gd, 'disc_image.json')):
        if os.path.exists(p):
            os.remove(p)
    if not quiet:
        say(f'[discimage] {game} reads its unpacked copy again' + (f' - {gone} file(s) are not unpacked on this PC' if gone else ''))
    return gone


def status(game):
    gd = game_dir(game)
    vdisc = os.path.join(gd, 'vdisc')
    if not os.path.exists(os.path.join(vdisc, 'disc.idx')):
        return {'state': 'none'}
    _, rows = read_index(vdisc)
    n = sum(1 for r in rows if r[2].startswith('@'))
    image = ''
    try:
        image = mkdisc.read_path_file(os.path.join(vdisc, 'image.txt'))
    except OSError:
        pass
    return {'state': 'image' if n else 'unpacked', 'files': len(rows), 'from_image': n,
            'bytes': sum(r[1] for r in rows if r[2].startswith('@')), 'image': image, 'image_there': bool(image) and os.path.isfile(image)}


def gb(n):
    return f'{n / 2**30:.2f} GB' if n >= 2**30 else f'{n / 2**20:.0f} MB'


def test_start(gd, secs=20):
    ""
    import re
    import shutil
    import subprocess
    import tempfile
    j = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
    tmp = tempfile.mkdtemp(prefix='sentinel_discimage_')
    env = dict(os.environ, HIDDENWINDOW='1', NOWINDOW='1', VOLUME='0', RUN_SECONDS=str(secs),
               MEMCARD_A=os.path.join(tmp, 'card.raw'), SHADER_CACHE=os.path.join(tmp, 'shaders.bin'))
    for k in ('REC', 'REPLAY', 'DISC_IMAGE'):
        env.pop(k, None)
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
    m = re.findall(r'\[dvd\] (\d+) of them are read from the disc image', t)
    vi = re.findall(r'vi_fields=(\d+)', t)
    if not m or int(m[-1]) == 0:
        return False, 'the game did not read from the disc image'
    if 'THE IMAGE CANNOT BE OPENED' in t:
        return False, 'the game could not open the disc image'
    if '[dvd] read of file not copied yet' in t or '[dvd] short read' in t:
        return False, 'the game could not read all of its disc files'
    if vi and int(vi[-1]) < 30:
        return False, f'the game showed only {vi[-1]} pictures'
    return True, f'{m[-1]} files read from the disc image, {vi[-1] if vi else "?"} pictures'


def use(game, image):
    image = os.path.abspath(image)
    gd = game_dir(game)
    head, rows, n, differ = plan(game, image)
    vdisc = os.path.join(gd, 'vdisc')
    say(f'[discimage] {game}: {n["image"]} files ({gb(n["bytes"])}) will be read from {image}'
        + (f'; {n["differ"]} differ from the image and stay with your copy ({", ".join(differ[:3])}{" ..." if len(differ) > 3 else ""})' if n['differ'] else '')
        + (f'; {n["absent"]} are not in the image and stay with your copy' if n['absent'] else ''))
    write_index(vdisc, head, rows)
    mkdisc.write_path_file(os.path.join(vdisc, 'image.txt'), image)
    json.dump({'image': image}, open(os.path.join(gd, 'disc_image.json'), 'w', encoding='utf-8'))
    if not os.environ.get('DISCIMAGE_NOTEST'):
        say('[discimage] test start (hidden, sound off, 20 s) ...')
        ok, why = test_start(gd)
        if not ok:
            off(game, quiet=True)
            raise ValueError(f'the test start failed ({why}) - {game} reads its unpacked copy again, nothing else changed')
        say(f'[discimage] test start OK: {why}')
    say(f'[discimage] done. Nothing was deleted: the unpacked copy is still on this PC ({n["kept"]} of those files).')
    return n


def main():
    a = sys.argv[1:]
    try:
        if len(a) == 3 and a[0] == 'check':
            head, rows, n, differ = plan(a[1], os.path.abspath(a[2]))
            say(f'{a[1]}: {n["image"]} files ({gb(n["bytes"])}) can be read from the image; {n["differ"]} differ (your copy wins), '
                f'{n["absent"]} are not in the image, {n["missing"]} are neither unpacked nor in the image')
            for d in differ[:20]:
                say(f'  differs: {d}')
            return 0
        if len(a) == 3 and a[0] == 'use':
            use(a[1], a[2]); return 0
        if len(a) == 2 and a[0] == 'off':
            off(a[1]); return 0
        if len(a) == 2 and a[0] == 'status':
            say(json.dumps(status(a[1]))); return 0
    except ValueError as e:
        say(f'discimage: {e}'); return 1
    sys.stderr.write(__doc__.split('usage:')[1].split('env:')[0].join(['usage:', ''])); return 2


if __name__ == '__main__':
    sys.exit(main())
