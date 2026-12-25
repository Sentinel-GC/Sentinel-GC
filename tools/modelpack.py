#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, struct, sys

KINDS = {'positions': 'f', 'uvs': 'f', 'uvs2': 'f', 'normals': 'n', 'sw': 'w', 'indices': 'u', 'sj': 'b'}
PER = {'positions': 3, 'uvs': 2, 'uvs2': 2, 'normals': 3, 'sj': 4, 'sw': 4}
FMT = {'f': ('<{}f', 4), 'u': ('<{}H', 2), 'b': ('<{}B', 1), 'n': ('<{}b', 1), 'w': ('<{}B', 1)}
SCALE = {'n': 127.0, 'w': 255.0}


def dedupe(s):
    ""
    lists = [k for k in PER if isinstance(s.get(k), list) and s[k]]
    n = len(s.get('positions', [])) // 3
    if not n or 'indices' not in s or any(len(s[k]) != n * PER[k] for k in lists):
        return
    seen, new, remap = {}, {k: [] for k in lists}, []
    for c in range(n):
        key = tuple(tuple(s[k][c * PER[k]:(c + 1) * PER[k]]) for k in lists)
        j = seen.get(key)
        if j is None:
            j = seen[key] = len(seen)
            for k, v in zip(lists, key):
                new[k] += v
        remap.append(j)
    for k in lists:
        s[k] = new[k]
    s['indices'] = [remap[i] for i in s['indices']]


def finite(m):
    ""


    import math
    n = 0
    for s in m.get('surfaces', []):
        for k in ('positions', 'normals', 'uvs', 'uvs2'):
            v = s.get(k)
            if not isinstance(v, list):
                continue
            for i, x in enumerate(v):
                if isinstance(x, float) and not math.isfinite(x):
                    v[i] = (1.0 if i % 3 == 1 else 0.0) if k == 'normals' else 0.0
                    n += 1
    if n:
        m['nonfinite'] = m.get('nonfinite', 0) + n
    return n


def pack(d):
    ""
    mp = os.path.join(d, 'model.json')
    m = json.load(open(mp, encoding='utf-8'))
    if m.get('bin'):
        return False
    bad = finite(m)
    blob = bytearray()
    for s in m.get('surfaces', []):
        idx = {}
        dedupe(s)
        for k, kind in KINDS.items():
            v = s.get(k)
            if not isinstance(v, list) or not v:
                continue
            if kind == 'b' and max(v) > 255:
                kind = 'u'
            if kind in ('u', 'b') and (min(v) < 0 or max(v) > 0xFFFF):
                continue
            if kind in SCALE:
                v = [max(-127 if kind == 'n' else 0, min(127 if kind == 'n' else 255, int(round(x * SCALE[kind])))) for x in v]
            while len(blob) % 4:
                blob.append(0)
            f, _sz = FMT[kind]
            idx[k] = [kind, len(blob), len(v)]
            blob += struct.pack(f.format(len(v)), *v)
            del s[k]
        if idx:
            s['bin'] = idx
    m['bin'] = len(blob)
    tmp = os.path.join(d, 'model.bin.tmp')
    open(tmp, 'wb').write(blob)
    os.replace(tmp, os.path.join(d, 'model.bin'))
    tmp = mp + '.tmp'
    json.dump(m, open(tmp, 'w', encoding='utf-8'), separators=(',', ':'))
    os.replace(tmp, mp)
    return True


def unpack(d):
    ""
    m = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
    if not m.get('bin'):
        return m
    b = open(os.path.join(d, 'model.bin'), 'rb').read()
    if len(b) != m['bin']:
        raise ValueError(f'{d}: model.bin is {len(b)} bytes, model.json says {m["bin"]}')
    for s in m.get('surfaces', []):
        for k, (kind, off, n) in (s.pop('bin', None) or {}).items():
            f, sz = FMT[kind]
            v = struct.unpack(f.format(n), b[off:off + sz * n])
            s[k] = [x / SCALE[kind] for x in v] if kind in SCALE else list(v)
    del m['bin']
    return m


def main(a):
    if len(a) == 2 and a[0] == 'pack':
        print('modelpack: ' + ('packed' if pack(a[1]) else 'already packed') + f' {a[1]}')
        return 0
    if len(a) == 2 and a[0] == 'unpack':
        m = unpack(a[1])
        print(f'modelpack: {len(m.get("surfaces", []))} surface(s), {sum(len(s.get("indices", [])) // 3 for s in m["surfaces"])} triangle(s)')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
