#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""





















import json
import os
import re
import shutil
import struct
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)

TGC_MAGIC = 0xAE0F38A2
ROM_EXT = ('.z64', '.v64', '.n64')
BIG_FILE = 100_000_000



def tgc_files(path):
    ""

    with open(path, 'rb') as f:
        h = struct.unpack('>16I', f.read(0x40))
        if h[0] != TGC_MAGIC:
            return None
        f.seek(h[4]); fst = f.read(h[5])
    n = struct.unpack('>I', fst[8:12])[0]
    strs = 12 * n
    out, stack = [], [('', n)]
    for i in range(1, n):
        while i >= stack[-1][1]:
            stack.pop()
        t, no = fst[12 * i], int.from_bytes(fst[12 * i + 1:12 * i + 4], 'big')
        off, sz = struct.unpack('>II', fst[12 * i + 4:12 * i + 12])
        e = fst.index(b'\0', strs + no)
        name = stack[-1][0] + fst[strs + no:e].decode('ascii', 'replace')
        if t:
            out.append((name, 0, 0, True)); stack.append((name + '/', sz))
        else:
            out.append((name, off - h[13] + h[9], sz, False))
    return out


def tgc_header(path):
    with open(path, 'rb') as f:
        return struct.unpack('>16I', f.read(0x40))


def host_rom_name(names):
    ""

    roms = sorted(n for n in names if n.lower().endswith('.n64') and '/' not in n)
    ura = [n for n in roms if n.lower().startswith('ura')]
    return (ura or roms or [''])[0]


def hosts(import_dirs):
    ""
    out = []
    for d in import_dirs:
        try:
            gid = open(os.path.join(d, 'sys', 'boot.bin'), 'rb').read(6).decode('ascii', 'replace')
        except OSError:
            continue
        for root, _, files in os.walk(os.path.join(d, 'files')):
            for fn in files:
                if not fn.lower().endswith('.tgc'):
                    continue
                p = os.path.join(root, fn)
                try:
                    fl = tgc_files(p)
                except (OSError, ValueError, struct.error):
                    continue
                names = [x[0] for x in fl or [] if not x[3]]
                if fl and host_rom_name(names):
                    out.append({'import_dir': d, 'id': gid, 'tgc': p, 'rom_name': host_rom_name(names),
                                'tgc_name': fn})



    out.sort(key=lambda h: (h['id'][:3] != 'PZL', h['id'], not h['rom_name'].lower().startswith('zle'), h['tgc_name']))
    return out


def make_host(import_dir, out, tgc=None, log=print):
    ""

    hs = [h for h in hosts([import_dir]) if tgc is None or os.path.samefile(h['tgc'], tgc)]
    if not hs:
        raise ValueError(f'{import_dir}: no .tgc with Nintendo\'s N64 emulator')
    h = hs[0]
    hd = tgc_header(h['tgc'])
    os.makedirs(os.path.join(out, 'sys'), exist_ok=True)
    os.makedirs(os.path.join(out, 'files'), exist_ok=True)
    pending = []
    with open(h['tgc'], 'rb') as f:
        def rd(o, n):
            f.seek(o); return f.read(n)
        open(os.path.join(out, 'sys', 'boot.bin'), 'wb').write(rd(hd[2], 0x440))
        open(os.path.join(out, 'sys', 'bi2.bin'), 'wb').write(rd(hd[2] + 0x440, 0x2000))
        ap = rd(hd[2] + 0x2440, 0x20)
        asz, atr = struct.unpack('>II', ap[0x14:0x1C])
        open(os.path.join(out, 'sys', 'apploader.img'), 'wb').write(rd(hd[2] + 0x2440, 0x20 + asz + atr))
        open(os.path.join(out, 'sys', 'main.dol'), 'wb').write(rd(hd[7], hd[8]))
        for name, off, sz, isdir in tgc_files(h['tgc']):
            dst = os.path.join(out, 'files', *name.split('/'))
            if isdir:
                os.makedirs(dst, exist_ok=True); continue
            if name == h['rom_name'] or name.lower().endswith('.n64'):
                continue
            if sz > BIG_FILE:
                pending.append((name, sz)); continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as g:
                f.seek(off); left = sz
                while left:
                    b = f.read(min(left, 1 << 22))
                    if not b:
                        break
                    g.write(b); left -= len(b)
    with open(os.path.join(out, 'pending.txt'), 'w') as p:
        for name, sz in pending:
            p.write(f'{name} {sz}\n')
    desc = {'from_import': os.path.abspath(import_dir), 'from_id': h['id'], 'tgc': h['tgc_name'], 'rom_name': h['rom_name'],
            'pending': pending}
    json.dump(desc, open(os.path.join(out, 'n64host.json'), 'w'), indent=1)
    log(f'[n64] the emulator in {h["tgc_name"]} ({h["id"]}) extracted to {out} (it loads {h["rom_name"]})')
    return desc



def rom_order(head):
    ""
    return {b'\x80\x37\x12\x40': 'z64', b'\x37\x80\x40\x12': 'v64', b'\x40\x12\x37\x80': 'n64'}.get(bytes(head[:4]))


def to_z64(data, order):
    b = bytearray(data)
    if order == 'v64':
        b[0::2], b[1::2] = b[1::2], b[0::2]
    elif order == 'n64':
        b[0::4], b[1::4], b[2::4], b[3::4] = b[3::4], b[2::4], b[1::4], b[0::4]
    return bytes(b)


def rom_info(path):
    try:
        with open(path, 'rb') as f:
            head = f.read(0x40)
        size = os.path.getsize(path)
    except OSError:
        return None
    order = rom_order(head)
    if not order or size < 0x101000 or size > 64 << 20:
        return None
    h = to_z64(head, order)
    code = h[0x3B:0x3F].decode('ascii', 'replace')
    title = h[0x20:0x34].decode('ascii', 'replace').strip(' \0')
    crc = f'{struct.unpack(">I", h[0x10:0x14])[0]:08X}{struct.unpack(">I", h[0x14:0x18])[0]:08X}'
    if not re.match(r'^[A-Z0-9]{4}$', code):
        return None
    return {'path': os.path.abspath(path), 'order': order, 'code': code, 'title': title, 'crc': crc, 'size': size,
            'region': {'E': 'US', 'P': 'Europe', 'J': 'Japan', 'D': 'Germany', 'F': 'France', 'U': 'Australia'}.get(code[3], code[3])}


def roms(folder):
    out = []
    for root, _, files in os.walk(folder or '.'):
        for fn in sorted(files):
            if fn.lower().endswith(ROM_EXT):
                i = rom_info(os.path.join(root, fn))
                if i:
                    i['file'] = fn
                    out.append(i)
    return out


def known():
    try:
        return json.load(open(os.path.join(TOOLS, 'n64known.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def entry_name(info):
    return 'n64_' + re.sub(r'[^a-z0-9]', '', info['code'].lower())


def nice_title(info):
    k = known().get(info['code'], {})
    if k.get('title'):
        return k['title']
    stem = os.path.splitext(info.get('file') or os.path.basename(info['path']))[0]
    stem = re.sub(r'\s*[\(\[].*$', '', stem).strip()
    return stem or info['title'].title()



def _link(src, dst):
    if os.path.exists(dst):
        return
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def make_entry(rom, host_import, host_game, games_dir, py=sys.executable, log=print):
    ""
    info = rom_info(rom)
    if not info:
        raise ValueError(f'{rom}: not an N64 ROM (.z64 / .v64 / .n64)')
    desc = json.load(open(os.path.join(host_import, 'n64host.json')))
    hj = json.load(open(os.path.join(host_game, 'launch.json')))
    name = entry_name(info)
    gd = os.path.join(games_dir, name)
    files = os.path.join(gd, 'files')
    try:
        if json.load(open(os.path.join(gd, 'game.json'))).get('n64', {}).get('host_tgc') != desc.get('tgc'):
            shutil.rmtree(files, ignore_errors=True)
            shutil.rmtree(os.path.join(gd, 'vdisc'), ignore_errors=True)
    except (OSError, ValueError):
        pass
    os.makedirs(files, exist_ok=True)

    src_files = os.path.join(host_import, 'files')
    for root, dirs, fs in os.walk(src_files):
        rel = os.path.relpath(root, src_files)
        os.makedirs(os.path.join(files, rel), exist_ok=True)
        for fn in fs:
            _link(os.path.join(root, fn), os.path.join(files, rel, fn))

    rp = os.path.join(files, desc['rom_name'])
    data = to_z64(open(rom, 'rb').read(), info['order'])
    if not os.path.exists(rp) or open(rp, 'rb').read(64) != data[:64] or os.path.getsize(rp) != len(data):
        tmp = rp + '.tmp'
        open(tmp, 'wb').write(data)
        os.replace(tmp, rp)
    vdisc = os.path.join(gd, 'vdisc')
    r = subprocess.run([py, os.path.join(TOOLS, 'mkdisc.py'), '--id', 'N64' + info['code'][:3], '--title', nice_title(info),
                        '--sys', os.path.join(host_import, 'sys'), files, os.path.join(host_import, 'sys', 'apploader.img'),
                        os.path.join(host_import, 'sys', 'main.dol'), os.path.join(host_import, 'pending.txt'), vdisc],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f'mkdisc: {r.stderr.strip()[-300:]}')
    k = known().get(info['code'], {})
    game = {'name': name, 'id': 'N64-' + info['code'], 'title': nice_title(info), 'kind': 'n64', 'n64': {
                'code': info['code'], 'crc': info['crc'], 'rom': info['path'], 'region': info['region'],
                'host': os.path.basename(host_game), 'host_id': desc['from_id'], 'host_tgc': desc.get('tgc'),
                'status': k.get('status', 'untested'), 'note': k.get('note', '')},
            'exe': hj['exe'], 'engine': json.load(open(os.path.join(host_game, 'game.json'))).get('engine', '')}
    json.dump(game, open(os.path.join(gd, 'game.json'), 'w'), indent=1)
    json.dump({'exe': hj['exe'], 'args': [os.path.join(host_import, 'sys', 'main.dol'), vdisc, files], 'cwd': gd},
              open(os.path.join(gd, 'launch.json'), 'w'), indent=1)
    write_fix_env(gd, k, desc['rom_name'])
    log(f'[n64] {game["title"]} ({info["code"]}, {info["region"]}, {info["order"]}) -> {gd}')
    return game


FIX_KEYS = ('N64_HACKS', 'N64_JR', 'N64_ROMCODE')


def write_fix_env(gd, k, rom_name='zle_f.n64'):
    ""


    p = os.path.join(gd, 'env.json')
    try:
        env = json.load(open(p, encoding='utf-8'))
        env = env if isinstance(env, dict) else {}
    except (OSError, ValueError):
        env = {}
    want = {key: str(v).replace('{rom}', rom_name) for key, v in (k.get('env') or {}).items() if key in FIX_KEYS}
    new = {key: v for key, v in env.items() if key not in FIX_KEYS}
    new.update(want)
    if new != env or not os.path.exists(p):
        if new or os.path.exists(p):
            import safefile; safefile.write_json(p, new)
    return want


def sync(folder, host_import, host_game, games_dir, log=print):
    made, bad = [], []
    for i in roms(folder):
        try:
            made.append(make_entry(i['path'], host_import, host_game, games_dir, log=log))
        except (OSError, ValueError, RuntimeError) as e:
            bad.append((i['path'], str(e)))
            log(f'[n64] {i["path"]}: {e}')
    log(f'[n64] {len(made)} N64 game(s) in the library' + (f', {len(bad)} not added' if bad else ''))
    return made, bad


def host_game_name(host_id):
    return 'n64host_' + re.sub(r'[^a-z0-9]', '', host_id.lower())


def is_majora(code):
    ""

    return (code or '').upper().startswith('NZS')


def ensure_host(h, games_dir, work_dir, suffix='', py=sys.executable, log=print):
    ""

    hi = os.path.join(work_dir, re.sub(r'[^A-Za-z0-9]', '', h['id']) + suffix)
    name = host_game_name(h['id']) + suffix
    try:
        old = json.load(open(os.path.join(hi, 'n64host.json'))).get('tgc')
    except (OSError, ValueError):
        old = None
    if old and old != h['tgc_name']:
        log(f'[n64] the N64 emulator is now the one in {h["tgc_name"]} (was {old}): extracting and converting it again')
        shutil.rmtree(hi, ignore_errors=True)
        try:
            os.remove(os.path.join(games_dir, name, 'launch.json'))
        except OSError:
            pass
    if not os.path.exists(os.path.join(hi, 'n64host.json')):
        log(f'[n64] step 1/3 the N64 emulator from {h["tgc_name"]}', )
        make_host(h['import_dir'], hi, h['tgc'], log=log)
    gd = os.path.join(games_dir, name)
    if not os.path.exists(os.path.join(gd, 'launch.json')):
        log(f'[n64] step 2/3 converting the N64 emulator in {h["tgc_name"]} (once, like a disc)')
        r = subprocess.run([py, os.path.join(TOOLS, 'gcport.py'), 'port', hi, '--name', name])
        if r.returncode or not os.path.exists(os.path.join(gd, 'launch.json')):
            log('[n64] FAILED converting the N64 emulator'); return None
    try:
        gj = json.load(open(os.path.join(gd, 'game.json')))
        if gj.get('kind') != 'n64host':
            gj['kind'] = 'n64host'
            json.dump(gj, open(os.path.join(gd, 'game.json'), 'w'), indent=1)
    except (OSError, ValueError):
        pass
    return hi, gd


def setup(folder, disc_import, games_dir, work_dir, py=sys.executable, log=print):
    ""



    hs = hosts([disc_import])
    if not hs:
        log(f'[n64] FAILED {disc_import}: no .tgc with Nintendo\'s N64 emulator'); return 1
    main_h = ensure_host(hs[0], games_dir, work_dir, py=py, log=log)
    if not main_h:
        return 1
    log(f'[n64] step 3/3 adding the N64 games in {folder}')
    mm = [h for h in hs if h['rom_name'].lower().startswith('zelda2')]
    rl = roms(folder)
    mm_h = ensure_host(mm[0], games_dir, work_dir, 'mm', py=py, log=log) if mm and any(is_majora(i['code']) for i in rl) else None
    made, bad = [], []
    for i in rl:
        hi, gd = mm_h if mm_h and is_majora(i['code']) else main_h
        try:
            made.append(make_entry(i['path'], hi, gd, games_dir, log=log))
        except (OSError, ValueError, RuntimeError) as e:
            bad.append((i['path'], str(e)))
            log(f'[n64] {i["path"]}: {e}')
    log(f'[n64] {len(made)} N64 game(s) in the library' + (f', {len(bad)} not added' if bad else '') +
        (' (Majora\'s Mask on its own emulator)' if mm_h else ''))
    return 0 if made or not bad else 1


def main():
    a = sys.argv[1:]
    if a[:1] == ['hosts'] and len(a) > 1:
        for h in hosts(a[1:]):
            print(f'{h["id"]}  {h["tgc"]}  (loads {h["rom_name"]})')
        return 0
    if a[:1] == ['host'] and len(a) == 3:
        make_host(a[1], a[2]); return 0
    if a[:1] == ['roms'] and len(a) == 2:
        for i in roms(a[1]):
            print(f'{i["code"]}  {i["region"]:9} {i["order"]}  {i["crc"]}  {nice_title(i)}')
        return 0
    if a[:1] == ['entry'] and len(a) == 5:
        make_entry(*a[1:]); return 0
    if a[:1] == ['setup'] and len(a) == 5:
        return setup(*a[1:])
    if a[:1] == ['sync'] and len(a) == 5:
        _, bad = sync(*a[1:]); return 1 if bad else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main())
