#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep env: -"""
























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eaglcarp


def big(b):
    ""
    if b[:4] not in (b'BIGF', b'BIG4'):
        return {}
    out = {}
    try:
        n = struct.unpack('>I', b[8:12])[0]; o = 16
        for _ in range(min(n, 100000)):
            off, size = struct.unpack('>II', b[o:o + 8]); e = b.index(b'\0', o + 8)
            if off + size <= len(b):
                out[b[o + 8:e].decode('latin-1')] = b[off:off + size]
            o = e + 1
    except (struct.error, ValueError):
        pass
    return out


class Elf:
    ""

    def __init__(self, o):
        if o[:4] != b'\x7fELF':
            raise ValueError('not an ELF file')
        sh_off = struct.unpack('<I', o[0x20:0x24])[0]; shnum, shstr = struct.unpack('<HH', o[0x30:0x34])
        secs = [struct.unpack('<IIIIIIIIII', o[sh_off + 40 * i:sh_off + 40 * i + 40]) for i in range(shnum)]
        st = secs[shstr]
        nm = lambda x: o[st[4] + x:o.index(b'\0', st[4] + x)].decode('latin-1')
        by = {nm(s[0]): s for s in secs}
        d = by['.data']; self.data = bytes(o[d[4]:d[4] + d[5]])
        sym = by['.symtab']; strt = secs[sym[6]]; self.syms = []
        for i in range(sym[5] // 16):
            a, v, _sz, _info, _oth, shn = struct.unpack('<IIIBBH', o[sym[4] + 16 * i:sym[4] + 16 * i + 16])
            self.syms.append((o[strt[4] + a:o.index(b'\0', strt[4] + a)].decode('latin-1'), v, shn))
        self.rel = set()
        r = by.get('.rel.data')
        if r:
            for i in range(r[5] // 8):
                self.rel.add(struct.unpack('<I', o[r[4] + 8 * i:r[4] + 8 * i + 4])[0])

    def u32(self, a):
        return struct.unpack('>I', self.data[a:a + 4])[0]

    def ptr(self, a):
        ""
        return struct.unpack('<I', self.data[a:a + 4])[0] if a in self.rel else None

    def cstr(self, a):
        return self.data[a:self.data.index(b'\0', a)].decode('latin-1')

    def model_syms(self):
        return [(n[10:], v) for n, v, shn in self.syms if n.startswith('__Model:::') and shn]


def program(e, m):
    ""


    pa = e.ptr(m + 0xCC); na = e.ptr(m + 0xA0)
    if pa is None or pa + 12 > len(e.data) or e.u32(pa) != 0xA0000000:
        return []
    todo = e.u32(pa + 8) // 2; a = pa + 12; out = []; named = 0
    while todo > 0 and a + 8 <= len(e.data):
        op = e.u32(a)
        if op == 0xA0000001:
            np_ = e.ptr(na + 4 * named) if na is not None else None; named += 1
            out.append((e.cstr(np_) if np_ is not None else '', [])); a += 12
        elif op == 0xA000FFFF:
            p = e.ptr(a + 4)
            if not out:
                out.append(('', []))
            if p is not None:
                out[-1][1].append(p)
            a += 8
        else:
            break
        todo -= 1
    return out


def _sizes(n, gap):
    ""
    return [s for s in (6, 4, 2, 12, 8, 3, 1) if (s * n + 31) // 32 * 32 == gap or s * n == gap]


def block(e, p):
    ""
    pairs = []
    a = p + 8
    while a + 8 <= len(e.data) and len(pairs) < 24:
        pairs.append((e.u32(a), e.ptr(a + 4))); a += 8
    best = None
    i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0] and pairs[j][1] is not None:
            j += 1
        if j - i >= 2 and pairs[i][0] >= 3 and (best is None or j - i > best[1] - best[0]):
            best = (i, j)
        i = max(j, i + 1)
    if not best:
        return None
    n = pairs[best[0]][0]; arr = [q for _c, q in pairs[best[0]:best[1]]]
    rest = pairs[best[1]:]
    dl = next(((q, c) for c, q in rest if q is not None and c > 1 and c % 32 == 0 and c < 1 << 22), None)
    if not dl:
        return None
    tex = []
    for c, q in rest:
        if c == 1 and q is not None and q + 8 <= len(e.data):
            nm = e.data[q + 4:q + 8]
            if all(32 < x < 127 for x in nm) and e.u32(q) == 0:
                tex.append(nm.decode('latin-1'))
    ends = sorted(set(arr + [dl[0]] + [q for _c, q in pairs if q is not None and q > max(arr)]))
    arrays = []
    for k, q in enumerate(arr):
        nxt = next((x for x in ends if x > q), q + 12 * n)
        s = _sizes(n, nxt - q)
        if k == 0:
            pick = next((x for x in (6, 12) if x in s), s[0] if s else 0)
        elif 4 in s and q + 4 * n <= len(e.data) and _is_colour(e.data, q, n):
            pick = 4
        elif arrays[0][1] == 12 and 8 in s:
            pick = 8
        else:
            pick = next((x for x in (4, 2, 12, 8, 6, 3) if x in s), 0)
        arrays.append((q, pick))
    return {'n': n, 'arrays': arrays, 'dl': dl, 'tex': tex}


def parse_dl(d, at, size, n, skip, nidx):
    ""
    o = at; end = min(at + size, len(d)); tris = []; stride = skip + 2 * nidx
    while o < end:
        op = d[o]
        if op == 0:
            o += 1; continue
        if op & 0xF8 not in (0x80, 0x90, 0x98, 0xA0, 0xA8, 0xB0, 0xB8) or o + 3 > end:
            return None
        c = struct.unpack('>H', d[o + 1:o + 3])[0]; o += 3
        if o + c * stride > end:
            return None
        vs = []
        for _ in range(c):
            ix = struct.unpack('>%dH' % nidx, d[o + skip:o + stride]); o += stride
            if max(ix) >= n:
                return None
            vs.append(ix)
        op &= 0xF8
        if op == 0x90:
            idx = [(j, j + 1, j + 2) for j in range(0, c - 2, 3)]
        elif op == 0x98:
            idx = [(j, j + 1, j + 2) if j % 2 == 0 else (j + 1, j, j + 2) for j in range(c - 2)]
        elif op == 0xA0:
            idx = [(0, j, j + 1) for j in range(1, c - 1)]
        elif op == 0x80:
            idx = [t for j in range(0, c - 3, 4) for t in ((j, j + 1, j + 2), (j, j + 2, j + 3))]
        else:
            idx = []
        tris += [[vs[k] for k in t] for t in idx]
    return tris


def triangles(e, b):
    ""
    na = len(b['arrays'])
    first = None
    for nidx in [na] + [k for k in range(1, 7) if k != na]:
        for skip in (2, 0, 1, 3):
            t = parse_dl(e.data, b['dl'][0], b['dl'][1], b['n'], skip, nidx)
            if not t:
                continue




            if nidx > 1 and all(len(set(ix)) == 1 for tri in t for ix in tri):
                return t
            if first is None:
                first = t
    return first or []


def _is_colour(d, q, n):
    al = [d[q + 4 * i + 3] for i in range(n)]
    top = max(set(al), key=al.count)
    return top >= 0x40 and al.count(top) >= 0.9 * n


def _uv_set(e, q, s, n, fracs):
    ""
    d = e.data
    if s == 4 and q + 4 * n <= len(d):
        sc = 1.0 / (1 << fracs[1])
        return [tuple(v * sc for v in struct.unpack('>2h', d[q + 4 * i:q + 4 * i + 4])) for i in range(n)]
    if s == 2 and q + 2 * n <= len(d):
        return [tuple(v / 32.0 for v in struct.unpack('>2b', d[q + 2 * i:q + 2 * i + 2])) for i in range(n)]
    if s == 8 and q + 8 * n <= len(d):
        return [struct.unpack('>2f', d[q + 8 * i:q + 8 * i + 8]) for i in range(n)]
    return None


def decode_block(e, b, fracs):
    ""
    d = e.data; n = b['n']
    (pq, ps) = b['arrays'][0]
    if ps == 12:
        pos = [struct.unpack('>3f', d[pq + 12 * i:pq + 12 * i + 12]) for i in range(n)]
    else:
        sc = 1.0 / (1 << fracs[0])
        pos = [tuple(v * sc for v in struct.unpack('>3h', d[pq + 6 * i:pq + 6 * i + 6])) for i in range(n)]
    uv = None
    A = b['arrays']




    skip1 = len(b['tex']) >= 1 and len(A) == 2 + len(b['tex']) and A[1][1] == 4 and all(s_ in (2, 4, 8) for _q, s_ in A[2:])



    first = None
    for k_, (q, s) in enumerate(A[1:], 1):
        if skip1 and k_ == 1:
            continue
        cand = None
        if s == 4 and not _is_colour(d, q, n):
            sc = 1.0 / (1 << fracs[1])
            cand = [tuple(v * sc for v in struct.unpack('>2h', d[q + 4 * i:q + 4 * i + 4])) for i in range(n)]
        elif s == 2:
            cand = [tuple(v / 32.0 for v in struct.unpack('>2b', d[q + 2 * i:q + 2 * i + 2])) for i in range(n)]
        elif s == 8:
            cand = [struct.unpack('>2f', d[q + 8 * i:q + 8 * i + 8]) for i in range(n)]
        if cand is None:
            continue
        if n > 2 and len(set(cand)) == 1:
            first = first or cand
            continue
        uv = cand
        break
    return pos, uv if uv is not None else first


def fracs_for(member):
    ""
    base = member.lower().rsplit('/', 1)[-1]
    return (12, 14) if base.startswith(('car', 'sky')) else (4, 8)


def objects(folder):
    ""
    out = []
    for dp, _dn, fn in os.walk(folder):
        for f in sorted(fn):
            low = f.lower(); p = os.path.join(dp, f); rel = os.path.relpath(p, folder).replace(os.sep, '/')
            if low.endswith('.viv'):
                try:
                    for k, v in big(open(p, 'rb').read()).items():
                        if k.lower().endswith('.o'):
                            v = eaglcarp.unpack(v)
                            if v[:4] == b'\x7fELF':
                                out.append((rel, k, v))
                except OSError:
                    pass
            elif low.endswith('.o'):
                try:
                    v = open(p, 'rb').read()
                except OSError:
                    continue
                if v[:4] == b'\x7fELF':
                    out.append((rel, '', v))
    return out


def ident(rel, member, name):
    return 'eagl_' + hashlib.sha1(f'{rel}|{member}|{name}'.encode()).hexdigest()[:12]


_LIST = {}


def models(folder):
    ""
    key = os.path.abspath(folder)
    if key in _LIST:
        return _LIST[key]
    out = []
    for rel, member, v in objects(folder):
        try:
            e = Elf(v)
        except (ValueError, KeyError, struct.error, IndexError):
            continue
        if re.fullmatch(r'comp\d+ss\.viv', rel.rsplit('/', 1)[-1].lower()):
            continue
        for name, _a in e.model_syms():
            if '.variation' in name or name.startswith('shadow') or not any(b for _n, b in program(e, _a)):
                continue
            out.append((ident(rel, member, name), rel, member, name))
    seen = set()
    for rel, member, d in carps(folder):
        rows = eaglcarp.rows_of(d)
        arts = eaglcarp.articles(d, rows)
        if eaglcarp.layout(d, rows):
            out.append((ident(rel, member, LEVEL), rel, member, LEVEL))
            for nm, inst in arts.items():
                if inst and nm not in seen and 'sky' not in nm.lower():
                    seen.add(nm); out.append((ident(rel, member, PIECE + nm), rel, member, PIECE + nm))
        elif arts and any(arts.values()):
            nm = next(iter(arts))
            if (member.lower(), nm) not in seen:
                seen.add((member.lower(), nm)); out.append((ident(rel, member, OBJECT), rel, member, OBJECT))
    for rel, lvl, _comps in routes(folder):
        out.append((ident(rel, ROUTE, lvl), rel, ROUTE, lvl))
    _LIST[key] = out
    return out


ROUTE = '*route'
_ROUTES = {}
LEVEL, PIECE, OBJECT = '#level', '#piece:', '#object'
_CARPS = {}


def carps(folder):
    ""

    key = os.path.abspath(folder)
    if key in _CARPS:
        return _CARPS[key]
    out, names = [], set()
    for dp, _dn, fn in os.walk(folder):
        for f in sorted(fn):
            if not f.lower().endswith('.viv'):
                continue
            p = os.path.join(dp, f); rel = os.path.relpath(p, folder).replace(os.sep, '/')
            try:
                L = big(open(p, 'rb').read())
            except OSError:
                continue
            for k in sorted(L):
                if not k.lower().endswith('.crp'):
                    continue
                base = k.lower().replace('\\', '/').rsplit('/', 1)[-1]
                if base in names and '/track/' not in k.lower().replace('\\', '/'):
                    continue
                d = eaglcarp.unpack(L[k])
                if eaglcarp.is_carp(d):
                    names.add(base); out.append((rel, k, d))
    _CARPS[key] = out
    return out


def carp_data(folder, rel, member):
    return next((d for r, m, d in carps(folder) if r == rel and m == member), None) or eaglcarp.unpack(big(open(os.path.join(folder, rel), 'rb').read())[member])


def routes(folder):
    ""


    key = os.path.abspath(folder)
    if key in _ROUTES:
        return _ROUTES[key]
    out = _ROUTES[key] = []
    for dp, dn, fn in os.walk(folder):
        if not any(re.fullmatch(r'comp\d+\.viv', f.lower()) for f in fn):
            continue
        seen = set()
        for lv in sorted(d for d in dn if re.fullmatch(r'level\d+', d.lower())):
            try:
                txt = open(os.path.join(dp, lv, 'drvpath.ini'), encoding='latin-1').read()
            except OSError:
                continue
            comps = []
            for v in re.findall(r'(?im)^\s*compartmentId\s*=\s*(\d+)', txt):
                if int(v) not in comps and os.path.isfile(os.path.join(dp, f'comp{int(v):02d}.viv')):
                    comps.append(int(v))
            if len(comps) >= 2 and frozenset(comps) not in seen:
                seen.add(frozenset(comps))
                out.append((os.path.relpath(dp, folder).replace(os.sep, '/'), lv, comps))
    return out


def ai_roads(d):
    ""




    out = []
    for m in re.finditer(rb'AI_[A-Za-z0-9_]+\x00', d):
        h = m.start() + 16
        if h + 40 > len(d):
            continue
        n = struct.unpack('>I', d[h + 16:h + 20])[0]
        if not 2 <= n <= 5000 or h + 40 + 28 * (n - 1) > len(d):
            continue
        pts = [struct.unpack('>3f', d[h + 20:h + 32])]
        o = h + 40
        for _k in range(n - 1):
            pts.append(struct.unpack('>3f', d[o + 8:o + 20])); o += 28
        if all(math.isfinite(v) and abs(v) < 1e6 for p in pts for v in p):
            out.append(pts)
    return out


def piece_offset(viv):
    ""


    r = viv.get('track.rob') or b''
    ident4 = struct.pack('>12f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    i = r.find(ident4)
    if i < 0 or i + 60 > len(r):
        return (0.0, 0.0, 0.0)
    t = struct.unpack('>3f', r[i + 48:i + 60])
    return t if all(math.isfinite(v) and abs(v) < 1e6 for v in t) else (0.0, 0.0, 0.0)


TRAFFIC = {'sedan': 'sedan', 'hatch': 'hatchback', 'coupe': 'coupe', 'bus': 'bus', 'schlbus': 'school bus', 'taxi': 'taxi',
           'suv': 'SUV', 'minivan': 'minivan', 'panvan': 'panel van', 'picktrk': 'pickup truck', 'devtrk': 'delivery truck',
           'firetrk': 'fire truck', 'amblnce': 'ambulance', 'roadstr': 'roadster'}
_NAMES = {}


def text_table(path):
    ""
    try:
        d = open(path, 'rb').read(); n = struct.unpack('>I', d[:4])[0] // 4
        return [d[o:d.index(b'\0', o)].decode('latin-1') for o in struct.unpack('>%dI' % n, d[:4 * n])]
    except (OSError, struct.error, ValueError):
        return []


def car_names(folder):
    ""

    key = os.path.abspath(folder or '.')
    if key in _NAMES:
        return _NAMES[key]
    out = {}
    try:
        ini = open(os.path.join(folder, 'Cars', 'cars.ini'), encoding='latin-1').read()
    except (OSError, TypeError):
        ini = ''
    T = dict(zip(text_table(os.path.join(folder or '.', 'Text', 'text.DBG')), text_table(os.path.join(folder or '.', 'Text', 'text.ENG'))))
    for sec in re.split(r'\n\[', ini)[1:]:
        kv = dict(re.findall(r'^(\w+)=(.*?)\s*$', sec, re.M))
        nm = kv.get('name')
        if nm and kv.get('traffic', 'false').lower() != 'true':
            words = ' '.join(x.strip() for x in (T.get(kv.get('mfrname', '')), T.get(kv.get('displayname', ''))) if x)
            if words:
                out[nm] = words
    _NAMES[key] = out
    return out


def title(rel, member, name, folder=None):
    ""

    if name.startswith('#'):
        stem = member.replace('\\', '/').rsplit('/', 1)[-1].rsplit('.', 1)[0]
        if name == LEVEL:
            m = re.fullmatch(r'([a-z]+)_mis(\w+)', stem.lower())
            return (f'{m.group(1).title()} mission {m.group(2).lstrip("0") or "0"} - whole level' if m else f'{stem} - whole level') + \
                ' (buildings + props; streets not read yet)'
        if name.startswith(PIECE):
            return name[len(PIECE):].replace('_', ' ')
        return stem.replace('_', ' ')
    if member == ROUTE:
        R = [r for r in routes(folder) if r[0] == rel] if folder else []
        k = next((j for j, r in enumerate(R) if r[1] == name), None)
        return f'{rel.rsplit("/", 1)[-1]} race {k + 1 if k is not None else name} - whole track' + (f' ({len(R[k][2])} pieces)' if k is not None else '')
    bits = rel.split('/')
    if len(bits) >= 3 and bits[0].lower() == 'cars' and bits[-1].lower() == 'car.viv':
        code = bits[-2]
        if folder and code in car_names(folder):
            return car_names(folder)[code]
        m = re.fullmatch(r't([a-z]+?)(\d*)', code.lower())
        if m and m.group(1) in TRAFFIC:
            return ('Traffic: ' + TRAFFIC[m.group(1)] + (' ' + m.group(2) if m.group(2) else '')).strip()
    parts = []
    for x in bits[:-1]:
        mm = re.fullmatch(r'model(\d*)', x.lower())
        if mm:
            if mm.group(1) not in ('', '1'):
                parts.append('model ' + mm.group(1))
            continue
        parts.append(x)
    stem = os.path.splitext(bits[-1])[0]
    if parts and parts[0].lower() in ('cars', 'tracks', 'actors'):
        parts = parts[1:]
    words = parts[:]
    if member.lower().startswith('sky'):
        words.append('sky')
    elif member and stem not in ('car',):
        words.append(stem)
    m = re.fullmatch(r'levelft\.0*(\d+)', name)
    if m:
        words.append('piece ' + m.group(1))
    elif name not in ('car', 'trackft', 'skyfs', 'temp3'):
        words.append(name)
    return ' '.join(words) or name


def group(rel, member, name):
    ""
    if member == ROUTE or name == LEVEL:
        return 'Whole tracks'
    if name.startswith(PIECE):
        return 'Level pieces'
    if name == OBJECT:
        m = member.lower().replace('\\', '/')
        return 'Weapons' if '/weapons/' in m else 'Cars' if '/car/' in m else 'Props'
    bits = rel.split('/')
    if bits[0].lower() == 'cars':
        return 'Traffic' if re.fullmatch(r't[a-z]+\d*', bits[-2].lower() if len(bits) > 1 else '') and bits[-2].lower() not in ('ts50',) else 'Cars'
    if bits[0].lower() == 'actors':
        return 'People and animals'
    if member.lower().startswith('sky'):
        return 'Skies'
    if name.startswith('levelft'):
        return 'Small parts'
    return 'Tracks'




def shpg(d):
    ""
    import gxtex
    from hdmake import SHPG_FMT, SHPG_TLUT
    out = {}
    if d[:4] != b'SHPG':
        return out
    try:
        n = struct.unpack('>I', d[8:12])[0]
        for k in range(n if 0 < n < 4096 else 0):
            nm = d[16 + 8 * k:20 + 8 * k].decode('latin-1'); e = struct.unpack('>I', d[20 + 8 * k:24 + 8 * k])[0]
            t = d[e]
            if t not in SHPG_FMT:
                continue
            w, h = struct.unpack('>HH', d[e + 4:e + 8]); fmt = SHPG_FMT[t]
            if not (0 < w <= 1024 and 0 < h <= 1024):
                continue
            tex = d[e + 16:e + 16 + gxtex.tex_bytes(w, h, fmt)]
            pal, tf = None, 2
            if fmt in (8, 9):
                a = e + int.from_bytes(d[e + 1:e + 4], 'big')
                tf = SHPG_TLUT.get(d[a], 2); cnt = struct.unpack('>H', d[a + 4:a + 6])[0]
                pal = d[a + 16:a + 16 + 2 * cnt]
            out.setdefault(nm, (fmt, w, h, tex, pal, tf))
    except (struct.error, IndexError, UnicodeDecodeError):
        pass
    return out


def paints(folder, rel):
    ""


    q = os.path.join(folder, os.path.dirname(rel), 'skin.viv')
    try:
        L = big(open(q, 'rb').read())
    except OSError:
        return []
    out = []
    for k in sorted(L):
        m = re.fullmatch(r'skin(\w+)\.gsh', k.lower())
        if m:
            c = m.group(1)
            out.append((c, str(int(c) + 1) if c.isdigit() else {'cop': 'Police', 'hp': 'Hot Pursuit'}.get(c, c)))
    return out if len(out) > 1 else []


def paint_swatches(folder, rel):
    ""



    here = os.path.join(folder, os.path.dirname(rel))
    out = {}
    try:
        t = open(os.path.join(here, 'vehicle.ini'), encoding='latin-1').read()
    except OSError:
        t = ''
    for m in re.finditer(r'^\[paintcolor(\d+)\]([^\[]*)', t, re.M):
        body = m.group(2); v = {k: x for k, x in re.findall(r'^(paint\w+)\s*=\s*(\S+)', body, re.M)}
        try:
            rgb = [max(0, min(255, int(v[k]))) for k in ('paintr', 'paintg', 'paintb')]
        except (KeyError, ValueError):
            continue
        nm = re.sub(r'^kTxt', '', v.get('paintname', ''))
        nm = re.sub(r'(?<=[a-z])(?=[A-Z0-9])', ' ', nm).strip()
        out[f'{int(m.group(1)):02d}'] = (['#%02x%02x%02x' % tuple(rgb)], nm)
    try:
        L = big(open(os.path.join(here, 'skin.viv'), 'rb').read())
    except OSError:
        L = {}
    import gxtex
    for k in sorted(L):
        mm = re.fullmatch(r'skin(\w+)\.gsh', k.lower())
        if not mm or mm.group(1) in out:
            continue
        S = shpg(L[k])
        if not S:
            continue
        fmt, w, h, tex, pal, tf = max(S.values(), key=lambda x: x[1] * x[2])
        try:
            px = gxtex.decode_rgba(tex, w, h, fmt, pal, tf)
        except (ValueError, KeyError, IndexError):
            continue
        cnt = {}
        for i in range(0, len(px) - 3, 4 * 3):
            if px[i + 3] > 128:
                q = (px[i] >> 4, px[i + 1] >> 4, px[i + 2] >> 4); cnt[q] = cnt.get(q, 0) + 1
        if not cnt:
            continue
        top = sorted(cnt.items(), key=lambda kv: -kv[1])
        a = top[0][0]
        b = next((q for q, n in top[1:] if sum((q[j] - a[j]) ** 2 for j in range(3)) > 64 and n * 8 >= top[0][1]), None)
        out[mm.group(1)] = (['#%02x%02x%02x' % tuple(c * 16 + 8 for c in q) for q in ([a, b] if b else [a])], '')
    return out


def split_paint(ident_):
    ""
    m = re.fullmatch(r'(eagl_[0-9a-f]+)_p(\w+)', ident_)
    return (m.group(1), m.group(2)) if m else (ident_, None)


RV = 8



def texture_sources(folder, rel, member, skin='skin00.gsh'):
    ""

    srcs = []
    p = os.path.join(folder, rel); here = os.path.dirname(p)

    def add_viv(path, pick=None):
        try:
            L = big(open(path, 'rb').read())
        except OSError:
            return
        for k in sorted(L, key=lambda x: (x.lower() != (pick or ''), x)):
            if k.lower().endswith('.gsh') and 'particle' not in k.lower() and (pick is None or k.lower() == pick
                                                                              or not k.lower().startswith('skin')):
                srcs.append(eaglcarp.unpack(L[k]))
    if member:
        add_viv(p)
    try:
        names = sorted(os.listdir(here))
    except OSError:
        names = []
    for f in names:
        q = os.path.join(here, f)
        if f.lower() == 'skin.viv':
            add_viv(q, skin)
        elif f.lower().endswith('.gsh'):
            srcs.append(open(q, 'rb').read())
    for f in names:
        if f.lower() == 'persist.viv' and os.path.join(here, f) != p:
            add_viv(os.path.join(here, f))
    up = here
    for _ in range(3):
        par = os.path.dirname(up)
        if not par.startswith(os.path.abspath(folder)) or par == up:
            break
        for f in ('common.gsh',):
            if os.path.exists(os.path.join(par, f)):
                srcs.append(open(os.path.join(par, f), 'rb').read())
        if os.path.exists(os.path.join(par, 'persist.viv')) and par != here:
            add_viv(os.path.join(par, 'persist.viv'))
        up = par
    return srcs


def read_model(e, m, fracs, car=False):
    ""


    prog = program(e, m)
    keep = [x for x in prog if not car or not any(w in x[0].upper() for w in ('LOD', 'ADDON'))] or prog
    out = []
    for _name, blocks in keep:
        for p in blocks:
            b = block(e, p)
            if not b:
                continue
            pos, uv = decode_block(e, b, fracs)
            tris = triangles(e, b)
            tname = b['tex'][0] if b['tex'] else None
            see = 'trans' if _name.upper().startswith('ALPHA_TRANS') else 'add' if _name.upper().startswith('ALPHA_ADD') else None
            sh, uv2 = None, None
            nt = len(b['tex'])
            if nt >= 2 and len(b['arrays']) == 2 + nt:







                sets = [_uv_set(e, q, s, b['n'], fracs) for q, s in b['arrays'][2:]]
                main = 1 if nt % 2 == 0 else 0
                if all(sets):
                    tname, uv = b['tex'][main], sets[nt - 1 - main]
                    if main:
                        sh, uv2 = b['tex'][0], sets[nt - 1]
            key = (tname, see, sh) if sh else (tname, see) if see else tname
            for t in tris:
                out.append((key, [(pos[v[0]], (uv[v[0]] + uv2[v[0]]) if uv2 else uv[v[0]] if uv else (0.0, 0.0)) for v in t]))
    return outliers(out)


def outliers(tris):
    ""

    if len(tris) < 50:
        return tris
    cen = [[sum(p[0][k] for p in t[1]) / 3 for k in range(3)] for t in tris]
    box = []
    for k in range(3):
        v = sorted(c[k] for c in cen); lo = v[len(v) // 50]; hi = v[-1 - len(v) // 50]; pad = (hi - lo) * 0.5 + 1e-6
        box.append((lo - pad, hi + pad))
    return [t for t, c in zip(tris, cen) if all(box[k][0] <= c[k] <= box[k][1] for k in range(3))]


def soft_alpha(px, share=0.10):
    ""



    n = len(px) // 4
    if not n:
        return False
    mid = sum(1 for i in range(3, len(px), 4) if 26 <= px[i] < 230)
    return mid >= share * n


def extract(folder, ident_, out, log=print):
    import capmodel, discmodel, gxtex
    ident_, paint = split_paint(ident_)
    hit = next(((rel, mem, nm) for i, rel, mem, nm in models(folder) if i == ident_), None)
    if not hit:
        raise ValueError(f'no EAGL model {ident_}')
    rel, member, name = hit
    if name.startswith('#'):
        d = carp_data(folder, rel, member); rows = eaglcarp.rows_of(d)
        e = Elf(eaglcarp.elf(d, rows)); fr = eaglcarp.FRACS
        rd = lambda e_, a_: read_model(e_, a_, fr)
        if name == LEVEL:
            groups = eaglcarp.level_groups(e, d, rd, rows=rows)
            inst_of = [[eaglcarp.up_matrix(f) for f in Ms] for _pt, Ms in groups]
            tris = [(k, c, gi) for gi, (pt, _Ms) in enumerate(groups) for k, c in pt]
        else:
            arts = eaglcarp.articles(d, rows)
            inst = arts.get(name[len(PIECE):]) if name.startswith(PIECE) else next(iter(arts.values()), [])
            tris = eaglcarp.piece_tris(e, dict(e.model_syms()), inst or [], rd)
    elif member == ROUTE:
        comps = next(r[2] for r in routes(folder) if r[0] == rel and r[1] == name)
        tris = []
        for c in comps:
            prel = f'{rel}/comp{c:02d}.viv'
            V = big(open(os.path.join(folder, prel), 'rb').read())
            off = piece_offset(V)
            e = Elf(V['trackg.o'])
            for nm, a in e.model_syms():
                for tkey, corner in read_model(e, a, fracs_for('trackg.o')):
                    tname, see, sh = (tuple(tkey) + (None, None))[:3] if isinstance(tkey, tuple) else (tkey, None, None)
                    tris.append(((prel, tname, see, sh), [((p[0] + off[0], p[1] + off[1], p[2] + off[2]), uv) for p, uv in corner]))
    else:
        raw = open(os.path.join(folder, rel), 'rb').read()
        e = Elf(big(raw)[member] if member else raw)
        m = next(a for n, a in e.model_syms() if n == name)
        fr = fracs_for(member or rel)
        tris = read_model(e, m, fr, car=(member or rel).lower().rsplit('/', 1)[-1].startswith('car'))
    if not tris:
        raise ValueError(f'{rel} {member} {name}: no triangles read')
    srcs = {}; shapes = {}
    os.makedirs(out, exist_ok=True)
    tex_id, keys, surfaces, cur, soft, by_hash = {}, {}, [], {}, set(), {}
    def tex_of(src_rel, mem_, tname):
        tkey_ = (src_rel, tname)
        if tkey_ not in tex_id:
            tex_id[tkey_] = None
            if tname:
                if src_rel not in srcs:
                    srcs[src_rel] = texture_sources(folder, src_rel, mem_, f'skin{paint or "00"}.gsh')
                x = stub = None
                for s in srcs[src_rel]:
                    if id(s) not in shapes:
                        shapes[id(s)] = shpg(s)
                    x = shapes[id(s)].get(tname)
                    if x and x[1] * x[2] <= 4:
                        stub = stub or x; x = None
                        continue
                    if x:
                        break
                x = x or stub
                if x:
                    fmt, w, h, tex, pal, tf = x
                    hk = (gxtex.xxh64(tex), fmt, w, h)
                    if hk in by_hash:
                        tex_id[tkey_] = by_hash[hk]
                        x = None
                if x:
                    tid = f'{len(keys) + 1:08x}'
                    try:
                        px = gxtex.decode_rgba(tex, w, h, fmt, pal, tf)
                        discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), w, h, px)
                        if soft_alpha(px):
                            soft.add(tid)
                        keys[tid] = {'w': w, 'h': h, 'fmt': fmt, 'tex': f'{gxtex.xxh64(tex):016x}',
                                     'tlut': f'{gxtex.tlut_hash(tex, fmt, pal):016x}' if fmt in (8, 9, 10) else '0' * 16}
                        tex_id[tkey_] = by_hash[hk] = tid
                    except (ValueError, KeyError, IndexError):
                        pass
        return tex_id[tkey_]
    inst_of = locals().get('inst_of')
    for item in tris:
        tkey, corner, gi = item if len(item) == 3 else (item[0], item[1], None)
        src_rel, mem_ = (tkey[0], 'trackg.o') if member == ROUTE else (rel, member)
        if member == ROUTE:
            tname, see, sh = tkey[1], tkey[2], tkey[3]
        else:
            tname, see, sh = (tuple(tkey) + (None, None))[:3] if isinstance(tkey, tuple) else (tkey, None, None)
        tid = tex_of(src_rel, mem_, tname)
        stid = tex_of(src_rel, mem_, sh) if sh else None
        sf = cur.get((tid, see, stid, gi))
        if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
            sf = cur[(tid, see, stid, gi)] = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}; surfaces.append(sf)
            if gi is not None:
                sf['_g'] = gi
            if stid:
                sf['uvs2'] = []
                sf['layers'] = [{'t': tid, 'op': 5, 'b': 1, 'r': [1, 1]}, {'t': stid, 'op': 1, 'b': 1, 'r': [1, 1], 'u': 2}]
            if see:
                sf['see'] = see
            elif tid in soft and not stid:
                sf['see'] = 'xlu'
        p = [c[0] for c in corner]
        u = [p[1][i] - p[0][i] for i in range(3)]; w_ = [p[2][i] - p[0][i] for i in range(3)]
        nv = [u[1] * w_[2] - u[2] * w_[1], u[2] * w_[0] - u[0] * w_[2], u[0] * w_[1] - u[1] * w_[0]]
        ln = math.sqrt(sum(a * a for a in nv)) or 1
        for pos, uv in corner:
            sf['indices'].append(len(sf['positions']) // 3)
            sf['positions'] += [float(v) for v in pos]; sf['uvs'] += [round(float(uv[0]), 5), round(float(uv[1]), 5)]
            if 'uvs2' in sf:
                sf['uvs2'] += [round(float(uv[2]), 5), round(float(uv[3]), 5)] if len(uv) > 3 else [0.0, 0.0]
            sf['normals'] += [round(a / ln, 4) for a in nv]
    if inst_of:
        corners = []
        for s in surfaces:
            P = s['positions']; L = [min(P[i::3]) for i in range(3)]; H = [max(P[i::3]) for i in range(3)]
            for M in inst_of[s['_g']]:
                for x in (L[0], H[0]):
                    for y in (L[1], H[1]):
                        for z in (L[2], H[2]):
                            corners.append((x * M[0] + z * M[8] + M[12], y + M[13], x * M[2] + z * M[10] + M[14]))
        lo = [min(p[i] for p in corners) for i in range(3)]; hi = [max(p[i] for p in corners) for i in range(3)]
    else:
        allp = [v for s in surfaces for v in s['positions']]
        lo = [min(allp[i::3]) for i in range(3)]; hi = [max(allp[i::3]) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    for s in surfaces:
        P = s['positions']
        if '_g' in s:
            s['positions'] = [round(P[i] / sc, 5) for i in range(len(P))]
            s['inst'] = [[round(M[0], 5), 0, round(M[2], 5), 0, 1, 0, round(M[8], 5), 0, round(M[10], 5),
                          round((M[12] - c[0]) / sc, 5), round((M[13] - c[1]) / sc, 5), round((M[14] - c[2]) / sc, 5)]
                         for M in inst_of[s.pop('_g')]]
        else:
            s['positions'] = [round((P[i] - c[i % 3]) / sc, 5) for i in range(len(P))]
    res = {'name': title(rel, member, name, folder), 'id': ident_, 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV,
           'from': "the player's own disc (tools/eaglmodel.py, EA's EAGL object files)"}
    if member == ROUTE:
        try:
            R = ai_roads(open(os.path.join(folder, rel, name, 'aipaths.dat'), 'rb').read())
        except OSError:
            R = []
        if R:
            res['roads'] = [[[round((p[k] - c[k]) / sc, 6) for k in range(3)] for p in r] for r in R]
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'eaglmodel: {res["name"]}: {len(tris)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, rel, mem, nm in models(a[1]):
            if g in f'{rel} {mem} {nm}'.lower():
                print(f'  {i}  {rel:34} {mem:12} {nm}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
