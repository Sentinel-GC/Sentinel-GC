#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --ext --game --max-files --top env: -"""






















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import collections, json, math, os, re, struct, sys, zlib

DRAW = {0x80: 'quads', 0x90: 'triangles', 0x98: 'strips', 0xa0: 'fans', 0xa8: 'lines', 0xb0: 'line strips', 0xb8: 'points'}
ZLIB = (b'\x78\x01', b'\x78\x5e', b'\x78\x9c', b'\x78\xda')
TAG = re.compile(rb'[A-Z][A-Z0-9_]{3}')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_SCAN = 24 << 20


NOT_MODELS = {'.h4m', '.thp', '.bik', '.sfd', '.mpg', '.str', '.adp', '.dsp', '.hps', '.ast', '.wav', '.brstm', '.afc', '.sdt', '.mp3', '.ogg'}


def unpacked(b):
    ""
    if b[:2] in ZLIB:
        try:
            return zlib.decompress(b), 'zlib'
        except zlib.error:
            pass
    if b[:4] in (b'Yaz0', b'Yay0'):
        import readerkit
        try:
            return (readerkit.yaz0 if b[:4] == b'Yaz0' else readerkit.yay0)(b), b[:4].decode().lower()
        except (readerkit.Short, IndexError, ValueError, struct.error):
            pass
    return b, ''


def archive_entries(b, name, most=4):
    ""


    import readerkit
    t = readerkit.archive_table(b)
    if len(t) < 2 or all(k is None for _o, _s, k in t):
        return None, []
    kinds = readerkit.learn_kinds(b, t)
    ends = [o for o, _s, _k in t[1:]] + [len(b)]
    got = []
    for (o, size, kind), end in sorted(zip(t, ends), key=lambda x: -(x[0][1] or 0))[:most]:
        how = kinds.get(kind)
        if not how or not size:
            continue
        hits = [d for nm, d in readerkit.unpack_any(b[o + 8:end], size, avail=end - o - 8) if nm == how]
        if hits:
            got.append((f'{name}@{o:#x}', hits[0], how))
    return {'entries': len(t), 'kinds': {str(k): sum(1 for e in t if e[2] == k) for k in sorted({e[2] for e in t if e[2] is not None})},
            'compression': {str(k): v for k, v in kinds.items()}}, got


def text_index(path):
    ""
    try:
        raw = open(path, 'rb').read(1 << 20)
    except OSError:
        return []
    if not raw or b'\0' in raw[:4096]:
        return []
    out = []
    for ln in raw.decode('latin-1').splitlines()[:20000]:
        f = ln.split()
        if len(f) >= 3 and f[1].isdigit() and f[2].isdigit():
            out.append((f[0], int(f[1]), int(f[2])) + ((int(f[3]),) if len(f) > 3 and f[3].isdigit() else ()))
    return out if len(out) >= 3 else []


def tags(d, top=24):
    ""
    c = collections.OrderedDict()
    for m in TAG.finditer(d[:MAX_SCAN]):
        o = m.start()
        if o % 4:
            continue
        t = m.group().decode()
        if len(set(t)) <= 2:
            continue
        if t not in c:
            c[t] = [0, o]
        c[t][0] += 1
    keep = sorted(c.items(), key=lambda kv: -kv[1][0])
    return {k: v for k, v in keep[:top] if v[0] <= 4096}


def walk(d, i, stride, lim):
    ""
    n, start = 0, i
    while i < lim:
        op = d[i]
        if op == 0:
            break
        if op & 0xf8 not in DRAW or i + 3 > lim:
            return None
        c = struct.unpack_from('>H', d, i + 1)[0]
        if not 0 < c < 0x4000:
            return None
        i += 3 + c * stride; n += 1
    if i > lim or n == 0:
        return None
    nb = min(lim, (i + 31) // 32 * 32)
    return (i, n) if not any(d[i:nb]) and i - start >= 9 else None


def draw_lists(d, step=32, strides=range(1, 25)):
    ""

    out, i, lim = [], 0, min(len(d), MAX_SCAN)
    while i < lim - 3:
        if d[i] & 0xf8 in DRAW and d[i] & 0x07 == 0:
            best = None
            for s in strides:
                r = walk(d, i, s, lim)
                if r and r[1] >= 1 and (best is None or r[1] > best[2]):
                    best = (s, r[0], r[1])
            if best and best[1] - i >= 9:
                out.append((i, best[1] - i, best[0], best[2]))
                i = (best[1] + step - 1) // step * step
                continue
        i += step
    return out


MAX_SAME_SIZE, MAX_PAIRS = 256, 200000


def descriptors(d, D):
    ""

    found = collections.defaultdict(list)
    sizes = collections.defaultdict(list)
    for o, sz, _s, _n in D:
        for z in {sz, (sz + 31) // 32 * 32}:
            sizes[z].append(o)
    common = {z for z, L in sizes.items() if len(L) > MAX_SAME_SIZE}
    kept = 0
    for at in range(4, min(len(d), MAX_SCAN) - 4, 4):
        v = struct.unpack_from('>I', d, at)[0]
        if v in sizes and v not in common and kept < MAX_PAIRS:
            prev = struct.unpack_from('>I', d, at - 4)[0]
            for o in sizes[v]:
                base = o - prev
                if 0 <= base <= o and base % 4 == 0:
                    found[base].append((at - 4, o, v))
                    kept += 1
    lists = {b: len({o for _a, o, _z in L}) for b, L in found.items()}
    return dict(sorted(found.items(), key=lambda kv: -lists[kv[0]]))


def base_tag(d, bases):
    ""
    T = {d[b:b + 4] for b in bases}
    if len(T) == 1:
        t = next(iter(T))
        if TAG.fullmatch(t) and len(set(t)) > 2:
            return t.decode()
    return ''


def record_around(d, at, words=14):
    ""
    s = max(0, at - 4 * (words - 2))
    return [f'{x:08x}' for x in struct.unpack_from(f'>{(at + 8 - s) // 4}I', d, s)]


def position_guess(d, pos, bnd, count=32):
    ""
    try:
        cx, cy, cz, r = struct.unpack_from('>4f', d, bnd)
    except struct.error:
        return ''
    if not (1e-5 < r < 1e6 and all(math.isfinite(v) for v in (cx, cy, cz))):
        return ''
    try:
        F = [struct.unpack_from('>3f', d, pos + 12 * i) for i in range(count)]
        if all(all(math.isfinite(v) and abs(v) < 1e7 for v in p) for p in F) and max(math.dist(p, (cx, cy, cz)) for p in F) <= r * 1.3:
            return 'float'
        S = [struct.unpack_from('>3h', d, pos + 6 * i) for i in range(count)]
    except struct.error:
        return ''
    best = None
    for k in range(0, 16):
        sc = 1 / (1 << k)
        far = max(math.dist((p[0] * sc, p[1] * sc, p[2] * sc), (cx, cy, cz)) for p in S)
        if r * 0.3 <= far <= r * 1.3 and (best is None or abs(far / r - 1) < best[0]):
            best = (abs(far / r - 1), k)
    return f's16 / 2^{best[1]}' if best else ''


def corner_hint(stride):
    ""
    opts = []
    for mx in (0, 1):
        for p in (1, 2):
            for n in (0, 1, 2, 3, 6):
                for t in (0, 1, 2):
                    if mx + p + n + t == stride:
                        opts.append(('matrix 1 + ' if mx else '') + f'position {p}' + (f' + normal{"s" if n in (3, 6) else ""} {n}' if n else '') + (f' + uv {t}' if t else ''))
    return opts[:4]


def probe_bytes(d, name):
    import readerkit
    D = draw_lists(d)
    rep = {'file': name, 'size': len(d), 'tags': tags(d), 'draw_lists': len(D)}

    be = le = 0
    for q in range(0, min(len(d) - 4, 1 << 16), 4):
        w = d[q:q + 4]
        for order, add in (('>', 1), ('<', 0)):
            v = struct.unpack(order + 'I', w)[0]; f = struct.unpack(order + 'f', w)[0]
            ok = (0 < v < len(d)) or (1e-4 < abs(f) < 1e5)
            if ok:
                if add:
                    be += 1
                else:
                    le += 1
    rep['endian'] = 'big' if be > le * 1.2 else 'little' if le > be * 1.2 else 'unclear'
    bc = readerkit.block_chain(d)
    if bc:
        rep['blocks'] = {'endian': bc[0], 'count': len(bc[1]), 'ids': [f'{c:#x}' for c in dict.fromkeys(c for c, _o, _l in bc[1])][:16]}
    m = 0
    while m < min(16, len(d)) and 0x20 <= d[m] < 0x7F:
        m += 1
    if m >= 4:
        rep['magic'] = d[:m].decode('latin-1')
        at, pairs = readerkit.section_table(d)
        if pairs:
            rep['sections'], rep['sections_at'] = pairs, f'{at:#x}'
    if D:
        cs = collections.Counter(s for _o, _z, s, _n in D)
        rep['corner_sizes'] = {str(s): {'lists': n, 'could hold': corner_hint(s)} for s, n in cs.most_common(4)}
        rep['first_lists'] = [{'at': f'{o:#x}', 'size': z, 'corner': s, 'draws': n, 'kind': DRAW.get(d[o] & 0xf8)} for o, z, s, n in D[:4]]
        desc = descriptors(d, D)
        if desc:
            base, L = next(iter(desc.items()))
            at, o, z = L[0]
            rec = record_around(d, at)
            covered = {o for LL in desc.values() for _a, o, _z in LL}
            rep['descriptors'] = {'base': f'{base:#x}', 'records': len(L), 'of_lists': len(D),
                                  'top_bases': {f'{b:#x}': len({o for _a, o, _z in LL}) for b, LL in list(desc.items())[:3]},
                                  'lists_with_a_record': len(covered),
                                  'base_is_tag': base_tag(d, [b for b, LL in list(desc.items())[:3]
                                                               if len({o for _a, o, _z in LL}) >= 2]),
                                  'first': {'pair_at': f'{at:#x}', 'dl': f'{o:#x}', 'size': z, 'words_before': rec}}

            ws = [int(w, 16) for w in rec[:-2]]
            ptrs = [w for w in ws if w and base + w < len(d)]
            for pos in ptrs:
                nxt = min([w for w in ptrs if w > pos] or [pos + 6 * 32])
                for bnd in ptrs:
                    g = position_guess(d, base + pos, base + bnd, count=max(1, min(32, (nxt - pos) // 6)))
                    if g:
                        rep['descriptors']['positions'] = {'at': f'{base + pos:#x}', 'bounds': f'{base + bnd:#x}', 'as': g}
                        break
                if 'positions' in rep['descriptors']:
                    break
    return rep


def probe(target, game=None, max_files=40, log=print, exts=None):
    files = []
    if os.path.isdir(target):
        for dp, _dn, fn in os.walk(target):
            files += [os.path.join(dp, f) for f in fn]
    else:
        files = [target]
    files.sort(key=lambda p: -os.path.getsize(p))
    reps, seen_ext = [], collections.Counter()
    for p in files:
        idx = text_index(p)
        if idx:
            dat = next((q for q in (p[:-4] + '.dat', p[:-4] + '.bin') if os.path.isfile(q)), None)
            reps.append({'file': os.path.relpath(p, target) if os.path.isdir(target) else p, 'index': len(idx), 'data': os.path.basename(dat) if dat else None})
            if dat:
                with open(dat, 'rb') as f:
                    for nm, off, ln, *_r in sorted((e for e in idx if not (len(e) > 3 and e[3] & 128)), key=lambda e: -e[2])[:max(4, max_files // 4)]:
                        f.seek(off); b, how = unpacked(f.read(min(ln, MAX_SCAN)))
                        r = probe_bytes(b, f'{os.path.basename(dat)}:{nm}'); r['packed'] = how
                        reps.append(r)
            continue
        ext = os.path.splitext(p)[1].lower()
        if (exts and ext not in exts) or (not exts and ext in NOT_MODELS):
            continue
        if seen_ext[ext] >= 3 or len(reps) >= max_files:
            continue
        seen_ext[ext] += 1
        with open(p, 'rb') as f:
            b, how = unpacked(f.read(MAX_SCAN))
        nm = os.path.relpath(p, target) if os.path.isdir(target) else p
        arc, inner = archive_entries(b, nm)
        if arc:
            reps.append({'file': nm, 'archive': arc})
            for en, eb, eh in inner:
                r = probe_bytes(eb, en); r['packed'] = eh
                reps.append(r)
            continue
        r = probe_bytes(b, nm); r['packed'] = how
        reps.append(r)
    hits = [r for r in reps if r.get('draw_lists') or r.get('sections') or r.get('blocks')]
    out = {'target': target, 'files': len(files), 'looked_at': len(reps), 'with_draw_lists': len(hits),
           'best': sorted(hits, key=lambda r: -(r['draw_lists'] + 10 * len(r.get('sections') or [])))[:8], 'indexes': [r for r in reps if 'index' in r],
           'archives': [r for r in reps if 'archive' in r][:8],
           'method': 'notes 15 "Working out a model format" (02 #805)'}
    for r in out['best']:
        d = r.get('descriptors', {})
        if r.get('blocks'):
            log(f"formatprobe: {r['file']}: {r['blocks']['count']} numbered blocks ({r['blocks']['endian']}-endian u32 id + u32 length) to the end, ids {', '.join(r['blocks']['ids'][:10])}")
        if r.get('sections'):
            log(f"formatprobe: {r['file']}: magic {r.get('magic')!r}, a table of {len(r['sections'])} (offset, count) sections at "
                f"{r['sections_at']} - index-pool faces likely if no draw lists ({r['draw_lists']}); unpacked: {r.get('packed') or 'no'}")
        log(f"formatprobe: {r['file']}: {r['draw_lists']} draw lists, corner sizes {list(r.get('corner_sizes', {}))}"
            + (f", {d['lists_with_a_record']} of {d['of_lists']} with an (offset, size) record; offsets counted from {d['top_bases']} (0 = the file's start; else a data block - one per model)" if d else ', no descriptor found')
            + (f" - each base is where a '{d['base_is_tag']}' block starts" if d.get('base_is_tag') else '')
            + (f", positions {d['positions']['as']}" if d.get('positions') else '') + (f", tags {list(r['tags'])[:6]}" if r.get('tags') else ''))
    for r in out['archives']:
        log(f"formatprobe: {r['file']}: an archive of {r['archive']['entries']} entries, compression by kind {r['archive']['compression'] or 'none found'}")
    if not hits:
        log('formatprobe: no GameCube draw lists or section tables found (compressed in another way, or not models)')
    if game:
        gd = os.path.join(ROOT, 'games', game)
        if os.path.isdir(gd):
            json.dump(out, open(os.path.join(gd, 'formatprobe.json'), 'w'), indent=1)
            log(f'formatprobe: -> games/{game}/formatprobe.json')
    return out


def main(a):
    if len(a) >= 2 and a[0] == 'probe':
        g = a[a.index('--game') + 1] if '--game' in a else None
        mf = int(a[a.index('--max-files') + 1]) if '--max-files' in a else 40
        ex = {('.' + x.strip('.')).lower() for x in a[a.index('--ext') + 1].split(',')} if '--ext' in a else None
        probe(a[1], g, mf, exts=ex)
        return 0
    if len(a) >= 2 and a[0] == 'dl':
        top = int(a[a.index('--top') + 1]) if '--top' in a else 20
        b, _h = unpacked(open(a[1], 'rb').read(MAX_SCAN))
        for o, z, s, n in draw_lists(b)[:top]:
            print(f'  {o:#10x} {z:7} bytes  corner {s:2}  {n:4} draws  {DRAW.get(b[o] & 0xf8)}')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
