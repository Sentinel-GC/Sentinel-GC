#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --id env: -"""


















import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
LISTS = os.path.join(ROOT, 'config', 'shaderlists')
KEY = 288
MAGIC = b'SKEY1\0\0\0'


def cache_keys(path):
    ""
    try:
        d = open(path, 'rb').read()
    except OSError:
        return []
    out, p = [], 16
    if d[:8] in (b'SSHC1\0\0\0', b'SSHC2\0\0\0'):
        hdr = KEY + 8 + (8 if d[:8] == b'SSHC2\0\0\0' else 0)
        while p + hdr <= len(d):
            ln = struct.unpack_from('<I', d, p + KEY + 4)[0]
            if p + hdr + ln > len(d):
                break
            out.append((d[p:p + KEY], ln > 0)); p += hdr + ln
    elif d[:8] == b'SVKC1\0\0\0':
        while p + KEY + 12 <= len(d):
            nw = struct.unpack_from('<I', d, p + KEY + 8)[0]
            if p + KEY + 12 + nw * 4 > len(d):
                break
            out.append((d[p:p + KEY], nw > 0)); p += KEY + 12 + nw * 4
    return out


def built(path):
    ""
    return len({k for k, b in cache_keys(path) if b})


def path_of(game):
    return os.path.join(LISTS, f'{game}.keys')


def read(game, lists=None):
    ""
    try:
        d = open(os.path.join(lists or LISTS, f'{game}.keys'), 'rb').read()
    except OSError:
        return '', []
    if len(d) < 24 or d[:8] != MAGIC:
        return '', []
    ks, n = struct.unpack_from('<II', d, 8)
    if ks != KEY or len(d) != 24 + n * KEY:
        return '', []
    did = d[16:24].rstrip(b'\0').decode('ascii', 'replace')
    return did, [d[24 + i * KEY:24 + (i + 1) * KEY] for i in range(n)]


def write(game, keys, did='', lists=None):
    ks = sorted(set(k for k in keys if len(k) == KEY))
    d = lists or LISTS
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, f'.{game}.keys.tmp')
    with open(tmp, 'wb') as f:
        f.write(MAGIC + struct.pack('<II', KEY, len(ks)) + did.encode('ascii')[:8].ljust(8, b'\0') + b''.join(ks))
    os.replace(tmp, os.path.join(d, f'{game}.keys'))
    return len(ks)


def seed(game, cache, did='', lists=None):
    ""


    lid, keys = read(game, lists)
    if not keys or (lid and did and lid != did):
        return 0
    if any(os.path.exists(x) and os.path.getsize(x) > 16 for x in (cache, cache + '.vk')):
        return 0
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    z8 = b'\0' * 8
    gl = b'SSHC2\0\0\0' + z8 + b''.join(k + struct.pack('<II', 0, 0) + z8 for k in keys)
    vk = b'SVKC1\0\0\0' + z8 + b''.join(k + z8 + struct.pack('<I', 0) for k in keys)
    for p, data in ((cache, gl), (cache + '.vk', vk)):
        with open(p + '.tmp', 'wb') as f:
            f.write(data)
        os.replace(p + '.tmp', p)
    return len(keys)


def main(a):
    if not a or '-h' in a or '--help' in a:
        print(__doc__); return 0 if a else 2
    if len(a) >= 3 and a[0] == 'collect':
        did = ''
        if '--id' in a:
            i = a.index('--id')
            if i + 1 >= len(a) or a[i + 1].startswith('-'):
                print('shaderlist: --id needs a value (the disc id, e.g. GM4E01)'); return 2
            did = a[i + 1]; a = a[:i] + a[i + 2:]
        game, files = a[1], a[2:]
        keys = [k for f in files for k, _ in cache_keys(f)]
        old_id, old = read(game)
        n = write(game, keys + old, did or old_id)
        print(f'shaderlist: {game}: {n} keys ({len(set(keys))} from {len(files)} file(s), {len(old)} already listed) -> {path_of(game)}')
        return 0
    if a and a[0] == 'show':
        names = [a[1]] if len(a) > 1 else sorted(f[:-5] for f in os.listdir(LISTS) if f.endswith('.keys')) if os.path.isdir(LISTS) else []
        tot = 0
        for g in names:
            did, ks = read(g); tot += len(ks)
            print(f'  {g:24s} {len(ks):5d} keys  {did or "(any disc)"}')
        print(f'shaderlist: {len(names)} game(s), {tot} keys')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
