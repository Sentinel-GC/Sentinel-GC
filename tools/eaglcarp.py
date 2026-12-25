#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""
























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import struct, sys

UP_ONLY = True
FRACS = (8, 8)




def unpack(raw):
    ""
    if len(raw) > 2 and raw[1] == 0xFB and raw[0] in (0x10, 0x11, 0x90, 0x91):
        import guestunpack
        return guestunpack.unrefpack(raw) or b''
    return raw


def is_carp(d):
    return d[:4] == b'CARP'


def rows_of(d):
    ""
    i, rows = 16, []
    while i + 16 <= len(d) and len(rows) < 200000:
        r = d[i:i + 16]
        if r[:4] == b'\0\0\0\0':
            break
        size = int.from_bytes(r[5:8], 'big'); cnt, off = struct.unpack('>II', r[8:16])
        rows.append((r[:4], r[4], size, cnt, off, i)); i += 16
    return rows


def data(d, r):
    return d[r[5] + r[4]:r[5] + r[4] + r[2]]


def elf(d, rows=None):
    ""
    g = {r[0]: r for r in (rows or rows_of(d)) if r[0] in (b'ELFd', b'ELFr')}
    if b'ELFd' not in g or b'ELFr' not in g:
        return b''
    return data(d, g[b'ELFd']) + data(d, g[b'ELFr'])


def articles(d, rows=None):
    ""
    rows = rows or rows_of(d)
    out = {}
    for j, r in enumerate(rows):
        if r[0] != b'Arti':
            continue
        sub = rows[j + r[4]:j + r[4] + r[3]]
        name, sr, asr = None, {}, {}
        for x in sub:
            if x[0] == b'Name':
                name = data(d, x).rstrip(b'\0').decode('latin-1')
            elif x[0][:2] == b'sr':
                sr[x[0]] = data(d, x).rstrip(b'\0').decode('latin-1')
        for x in sub:
            if x[0][:2] == b'as':
                b = data(d, x)
                refs = [b[k:k + 4] for k in range(0, len(b) - 3, 4) if b[k:k + 2] == b'sr']
                syms = [sr[t][6:] for t in refs if sr.get(t, '').startswith('EAGL::')]
                asr[x[0]] = syms[:1]
        inst, seen = [], set()
        for x in sub:
            if x[0][:2] == b'in':
                b = data(d, x)
                for k in range(len(b) // 64):
                    f = struct.unpack('>16f', b[64 * k:64 * k + 64])
                    for s in asr.get(b[64 * k + 28:64 * k + 32], []):
                        key = (s.rsplit('.', 1)[0], f[:7] + f[8:])
                        if key in seen:
                            continue
                        seen.add(key); inst.append((s, f))
        if name:
            out[name] = inst
    return out


def layout(d, rows=None):
    ""
    rows = rows or rows_of(d)
    names = {}
    for r in rows:
        if r[0][:2] == b'sr':
            v = data(d, r).rstrip(b'\0').decode('latin-1')
            if v.startswith('CARP::') and '{' not in v:
                names.setdefault(r[0], v[6:])
    out = []
    for r in rows:
        if r[0][:2] == b'ci':
            b = data(d, r)
            for k in range(len(b) // 64):
                nm = names.get(b[64 * k + 28:64 * k + 32])
                if nm:
                    out.append((nm, struct.unpack('>16f', b[64 * k:64 * k + 64])))
    return out


def half_sizes(d, rows=None):
    ""

    return {nm: (f[3], f[5], f[11]) for nm, f in layout(d, rows)}


def apply(p, f, up_only=False):
    x, y, z = p
    if up_only:
        return (x * f[0] + z * f[8] + f[12], y + f[13], x * f[2] + z * f[10] + f[14])
    return (x * f[0] + y * f[4] + z * f[8] + f[12], x * f[1] + y * f[5] + z * f[9] + f[13], x * f[2] + y * f[6] + z * f[10] + f[14])


def piece_tris(e, syms, inst, read, cache=None):
    ""
    cache = {} if cache is None else cache
    out = []
    for sym, f in inst:
        if sym not in syms:
            continue
        if sym not in cache:
            cache[sym] = read(e, syms[sym])
        for key, tri in cache[sym]:
            out.append((key, [(apply(p, f), uv) for p, uv in tri]))
    return out


def level_tris(e, d, read, skip=('sky',), rows=None):
    ""
    rows = rows or rows_of(d)
    syms = dict(e.model_syms()); arts = articles(d, rows)
    cache, pc, out = {}, {}, []
    for name, f in layout(d, rows):
        if name not in arts or any(s in name.lower() for s in skip):
            continue
        if name not in pc:
            pc[name] = piece_tris(e, syms, arts[name], read, cache)
        for key, tri in pc[name]:
            out.append((key, [(apply(p, f, UP_ONLY), uv) for p, uv in tri]))
    return out


def level_groups(e, d, read, skip=('sky',), rows=None):
    ""


    rows = rows or rows_of(d)
    syms = dict(e.model_syms()); arts = articles(d, rows)
    cache, order, places = {}, [], {}
    for name, f in layout(d, rows):
        if name not in arts or any(s in name.lower() for s in skip):
            continue
        if name not in places:
            places[name] = []; order.append(name)
        places[name].append(f)
    out = []
    for name in order:
        pt = piece_tris(e, syms, arts[name], read, cache)
        if pt:
            out.append((pt, places[name]))
    return out


def up_matrix(f):
    ""
    return (f[0], 0.0, f[2], 0.0, 0.0, 1.0, 0.0, 0.0, f[8], 0.0, f[10], 0.0, f[12], f[13], f[14], 1.0)


def main(a):
    if len(a) < 2 or a[0] not in ('list', 'info'):
        print(__doc__); return 0 if not a or a[0] in ('-h', '--help') else 2
    import eaglmodel
    L = eaglmodel.big(open(a[1], 'rb').read())
    for k, v in sorted(L.items()):
        if not k.lower().endswith('.crp') or (a[0] == 'info' and k != a[2]):
            continue
        d = unpack(v)
        if not is_carp(d):
            continue
        rows = rows_of(d); arts = articles(d, rows); lay = layout(d, rows)
        print(f'{k}: {len(arts)} article(s), {len(lay)} placed' + (f' - {", ".join(list(arts)[:6])}' if a[0] == 'list' else ''))
        if a[0] == 'info':
            for n, inst in arts.items():
                print(f'  {n}: {len(inst)} instance(s)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
