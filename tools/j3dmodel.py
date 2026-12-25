#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --grep --selftest env: -"""
















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))

def group(arc, name):
    ""

    a, n = arc.lower(), name.lower()
    if 'driver/' in n:
        return 'Drivers'
    if 'kart/' in n:
        return 'Karts'
    if a.startswith('course/'):
        return 'Course objects' if 'objects/' in n else ('Battle courses' if 'mini' in a else 'Courses')
    if 'res/stage/' in a:
        return 'Rooms and areas'
    if 'res/object/' in a:
        return 'Characters and objects'
    if 'layout' in a or 'menu' in a or '2d' in n:
        return 'Menus'
    return 'Other models'

if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, json, math, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ARC_EXT = ('.arc', '.szs', '.rarc', '.carc')
MODEL_EXT = ('.bmd', '.bdl')



def yaz0(b):
    ""
    if b[:4] != b'Yaz0':
        return b
    n = int.from_bytes(b[4:8], 'big')
    out = bytearray(); i = 16; L = len(b)
    while len(out) < n and i < L:
        code = b[i]; i += 1
        for k in range(8):
            if len(out) >= n or i >= L:
                break
            if code & (0x80 >> k):
                out.append(b[i]); i += 1
            else:
                b1, b2 = b[i], b[i + 1]; i += 2
                dist = ((b1 & 15) << 8 | b2) + 1
                cnt = b1 >> 4
                if cnt == 0:
                    cnt = b[i] + 0x12; i += 1
                else:
                    cnt += 2
                s = len(out) - dist
                if dist >= cnt:
                    out += out[s:s + cnt]
                else:
                    for j in range(cnt):
                        out.append(out[s + j])
    return bytes(out)


def rarc_files(b, data=True):
    ""
    if b[:4] != b'RARC':
        return {}
    be = lambda o, n=4: int.from_bytes(b[o:o + n], 'big')
    want = data
    info = 0x20
    nnodes, node_off, _ne, ent_off, _ss, str_off = (be(info + 4 * k) for k in range(6))
    data = 0x20 + be(0x0C)
    node_off += info; ent_off += info; str_off += info

    def name(o):
        e = b.index(b'\0', str_off + o)
        return b[str_off + o:e].decode('latin-1')
    out = {}

    def walk(ni, path, seen):
        if ni in seen or ni >= nnodes:
            return
        seen.add(ni)
        no = node_off + 0x10 * ni
        cnt, first = be(no + 0x0A, 2), be(no + 0x0C)
        for k in range(cnt):
            eo = ent_off + 0x14 * (first + k)
            flags, noff = b[eo + 4], be(eo + 6, 2)
            nm = name(noff)
            if nm in ('.', '..'):
                continue
            if flags & 0x02:
                walk(be(eo + 8), path + nm + '/', seen)
            else:
                off, size = be(eo + 8), be(eo + 12)
                out[path + nm] = b[data + off:data + off + size] if want else None
    walk(0, '', set())
    return out



def models(folder, karts=True):
    ""

    import discovery
    out = []
    for dp, _dn, fn in os.walk(folder):
        for f in sorted(fn):
            p = os.path.join(dp, f); rel = os.path.relpath(p, folder).replace(os.sep, '/')
            e = os.path.splitext(f)[1].lower()
            if e in MODEL_EXT:
                out.append((mid(rel, ''), '', rel))
            elif e in ARC_EXT:
                for path in arc_paths(p):
                    if path.lower().endswith(MODEL_EXT):
                        out.append((mid(rel, path), rel, path))
    if karts:
        out += kart_models(folder, {n for _i, _a, n in out})
    return out


def arc_paths(path):
    ""
    import discovery
    try:
        with open(path, 'rb') as fh:
            raw = fh.read(1 << 20)
    except OSError:
        return []
    h = discovery.yaz0_head(raw, 0x40)
    if h[:4] != b'RARC' or len(h) < 0x38:
        return []
    end = 0x20 + int.from_bytes(h[0x34:0x38], 'big') + int.from_bytes(h[0x30:0x34], 'big')
    try:
        return list(rarc_files(discovery.yaz0_head(raw, end), data=False))
    except (ValueError, IndexError):
        return []


def mid(arc, name):
    return 'j3d_' + hashlib.sha1(f'{arc}|{name}'.encode()).hexdigest()[:12]


def title(arc, name):
    ""
    if name.endswith('_kart') and name.startswith('kart/'):
        k = name.split('/')[1][:-4]
        return f'Kart - {dict(KARTS).get(k, k)}'
    parts = [x for x in (name or arc).split('/') if x]
    base = os.path.splitext(parts[-1])[0]
    if len(parts) > 1 and base.lower() in ('driver', 'driver_200', 'model', 'body', 'main', parts[-2].lower()):
        base = f'{parts[-2]} {base}'
    where = os.path.splitext(os.path.basename(arc))[0] if arc else ''
    return f'{base} ({where})' if where and where.lower() not in base.lower() and where.lower() not in ('mram', 'common') else base


def read_bck(b):
    ""



    o = 0x20
    if b[o:o + 4] != b'ANK1':
        raise ValueError('not a J3D joint animation')
    amul, length = b[o + 9], struct.unpack('>H', b[o + 10:o + 12])[0]
    nj, ns, nr, nt = struct.unpack('>4H', b[o + 12:o + 20])
    ja, so, ro, to = (o + x for x in struct.unpack('>4I', b[o + 20:o + 36]))
    S = struct.unpack(f'>{ns}f', b[so:so + 4 * ns]); R = struct.unpack(f'>{nr}h', b[ro:ro + 2 * nr])
    T = struct.unpack(f'>{nt}f', b[to:to + 4 * nt])

    def track(tab, cnt, idx, tt, k=1.0):
        if cnt <= 1:
            return [(0.0, tab[idx] * k)] if idx < len(tab) else [(0.0, 0.0)]
        w = 3 if tt == 0 else 4
        return [(float(tab[idx + w * i]), tab[idx + w * i + 1] * k) for i in range(cnt)]
    out = []
    for j in range(nj):
        e = struct.unpack('>27H', b[ja + 54 * j:ja + 54 * (j + 1)])
        out.append([(track(S, *e[9 * a:9 * a + 3]), track(R, *e[9 * a + 3:9 * a + 6], k=1 << amul), track(T, *e[9 * a + 6:9 * a + 9]))
                    for a in range(3)])
    return length, out


def read_bca(b):
    ""

    o = 0x20
    if b[o:o + 4] != b'ANF1':
        raise ValueError('not a J3D full-frame animation')
    length, nj, ns, nr, nt = struct.unpack('>5H', b[o + 10:o + 20])
    ja, so, ro, to = (o + x for x in struct.unpack('>4I', b[o + 20:o + 36]))
    S = struct.unpack(f'>{ns}f', b[so:so + 4 * ns]); R = struct.unpack(f'>{nr}h', b[ro:ro + 2 * nr])
    T = struct.unpack(f'>{nt}f', b[to:to + 4 * nt])

    def track(tab, cnt, idx):
        if idx >= len(tab):
            return [(0.0, 0.0)]
        return [(float(f), tab[min(len(tab) - 1, idx + f)]) for f in range(max(1, cnt))]
    out = []
    for j in range(nj):
        e = struct.unpack('>18H', b[ja + 36 * j:ja + 36 * (j + 1)])
        out.append([(track(S, *e[6 * a:6 * a + 2]), track(R, *e[6 * a + 2:6 * a + 4]), track(T, *e[6 * a + 4:6 * a + 6])) for a in range(3)])
    return length, out


def anim_frames(anim):
    ""
    return max((k[-1][0] for j in anim for ax in j for k in ax), default=0.0)


def bck_pose(anim, frame=0.0):
    ""
    def at(keys):
        if len(keys) == 1 or frame <= keys[0][0]:
            return keys[0][1]
        for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
            if frame <= t1:
                return v0 + (v1 - v0) * (frame - t0) / max(1e-9, t1 - t0)
        return keys[-1][1]
    return [srt([at(ax[0]) for ax in j], [at(ax[1]) for ax in j], [at(ax[2]) for ax in j]) for j in anim]


def stacked_parts(joints, parents):
    ""

    seen = {}
    for j, m in enumerate(joints):
        if parents.get(j) is None:
            continue
        k = (parents.get(j), tuple(round(v, 4) for r in m for v in r))
        seen[k] = seen.get(k, 0) + 1
    return any(n >= 2 for n in seen.values())


def collapsed(joints):
    ""
    return any(abs(m[0][c]) + abs(m[1][c]) + abs(m[2][c]) < 1e-6 for m in joints for c in range(3))


def placing_anim(folder, ident, nj, grow=False):
    ""


    for i, arc, nm in models(folder, karts=False):
        if i != ident or not arc:
            continue
        files = rarc_files(yaz0(open(os.path.join(folder, arc), 'rb').read()))
        stem = os.path.splitext(os.path.basename(nm))[0].lower()
        base = stem.rsplit('_', 1)[0]
        best = None
        for fn in sorted(files):
            low = os.path.basename(fn).lower()
            if not low.endswith(('.bck', '.bca')) or not (low.startswith(base) or low.startswith(stem)):
                continue
            try:
                _n, an = (read_bck if low.endswith('.bck') else read_bca)(yaz0(files[fn]))
            except (ValueError, struct.error, IndexError):
                continue
            if len(an) != nj:
                continue
            if grow:
                end = anim_frames(an); pose = bck_pose(an, end)
                if not collapsed(pose) and (best is None or 'app' in low):
                    best = (1, an, end)
                continue
            moving = sum(1 for j in an if any(len(k) > 1 or (k and k[0][1]) for ax in j for k in (ax[2],)))
            if best is None or moving > best[0]:
                best = (moving, an, 0.0)
        return bck_pose(best[1], best[2]) if best and best[0] else None
    return None


def read_model(folder, ident):
    for i, arc, nm in models(folder, karts=False):
        if i == ident:
            if not arc:
                return nm, yaz0(open(os.path.join(folder, nm), 'rb').read())
            files = rarc_files(yaz0(open(os.path.join(folder, arc), 'rb').read()))
            if nm in files:
                return title(arc, nm), yaz0(files[nm])
            raise ValueError(f'{nm} not found inside {arc}')
    raise ValueError(f'no J3D model {ident}')



def sections(b):
    if b[:4] != b'J3D2' or b[4:7] not in (b'bmd', b'bdl') or not b[7:8].isdigit():
        raise ValueError('not a J3D model')
    n = struct.unpack('>I', b[0x0C:0x10])[0]
    o, out = 0x20, {}
    for _ in range(n):
        tag, size = b[o:o + 4].decode('latin-1'), struct.unpack('>I', b[o + 4:o + 8])[0]
        out[tag] = o
        o += size
        if size == 0:
            break
    return out


COMP_SIZE = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4}
FMT = {0: '>{}B', 1: '>{}b', 2: '>{}H', 3: '>{}h', 4: '>{}f'}


def read_vtx1(b, o):
    fmt_off = o + struct.unpack('>I', b[o + 8:o + 12])[0]
    offs = list(struct.unpack('>13I', b[o + 12:o + 64]))
    size = struct.unpack('>I', b[o + 4:o + 8])[0]
    arrays = {}
    k = fmt_off
    fmts = []
    while True:
        attr, cc, dt, frac = struct.unpack('>IIIB', b[k:k + 13]); k += 16
        if attr == 0xFF:
            break
        fmts.append((attr, cc, dt, frac))
    slot = {9: 0, 10: 1, 11: 3, 12: 4, 13: 5, 14: 6, 15: 7, 16: 8, 17: 9, 18: 10, 19: 11, 20: 12}
    for attr, cc, dt, frac in fmts:
        si = slot.get(attr)
        if si is None or not offs[si]:
            continue
        start = o + offs[si]
        nxt = [x for x in offs if x > offs[si]]
        end = o + (min(nxt) if nxt else size)
        ncomp = {9: 3 if cc == 1 else 2, 10: 3, 13: 2 if cc == 1 else 1}.get(attr, 2 if attr >= 13 else 4 if attr in (11, 12) else 3)
        if attr in (11, 12):
            csz = {0: 2, 1: 3, 2: 4, 3: 2, 4: 3, 5: 4}.get(dt, 4)
            cols = []
            for q in range(start, end - csz + 1, csz):
                c = b[q:q + csz]
                if dt == 0:
                    x = c[0] << 8 | c[1]; cols.append(((x >> 11) * 255 // 31, (x >> 5 & 63) * 255 // 63, (x & 31) * 255 // 31, 255))
                elif dt == 1:
                    cols.append((c[0], c[1], c[2], 255))
                elif dt == 2:
                    cols.append((c[0], c[1], c[2], 255))
                elif dt == 3:
                    x = c[0] << 8 | c[1]; cols.append(tuple((x >> sh & 15) * 17 for sh in (12, 8, 4, 0)))
                elif dt == 4:
                    x = c[0] << 16 | c[1] << 8 | c[2]; cols.append(tuple((x >> sh & 63) * 255 // 63 for sh in (18, 12, 6, 0)))
                else:
                    cols.append((c[0], c[1], c[2], c[3] if cc == 1 else 255))
            arrays[attr] = cols
            continue
        es = COMP_SIZE.get(dt, 4)
        cnt = (end - start) // es
        vals = struct.unpack(FMT.get(dt, '>{}f').format(cnt), b[start:start + cnt * es])
        sc = 1.0 if dt == 4 else 1.0 / (1 << frac)
        arrays[attr] = [vals[i:i + ncomp] if dt == 4 else tuple(v * sc for v in vals[i:i + ncomp]) for i in range(0, cnt - ncomp + 1, ncomp)]
    return arrays


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def srt(s, r, t):
    rx, ry, rz = (v * math.pi / 32768 for v in r)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    R = [[cy * cz, sx * sy * cz - cx * sz, cx * sy * cz + sx * sz],
         [cy * sz, sx * sy * sz + cx * cz, cx * sy * sz - sx * cz],
         [-sy, sx * cy, cx * cy]]
    return [[R[i][0] * s[0], R[i][1] * s[1], R[i][2] * s[2], t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def read_jnt1(b, o):
    n = struct.unpack('>H', b[o + 8:o + 10])[0]
    eo, ro = (o + struct.unpack('>I', b[o + 12 + 4 * k:o + 16 + 4 * k])[0] for k in range(2))
    remap = struct.unpack(f'>{n}H', b[ro:ro + 2 * n])
    out = []
    for i in range(n):
        e = eo + 0x40 * remap[i]
        s = struct.unpack('>3f', b[e + 4:e + 16]); r = struct.unpack('>3h', b[e + 16:e + 22]); t = struct.unpack('>3f', b[e + 24:e + 36])
        out.append(srt(s, r, t))
    return out


def read_inf1(b, o):
    ""
    ho = o + struct.unpack('>I', b[o + 0x14:o + 0x18])[0]
    parents, pairs, stack, last_joint, mat = {}, [], [None], None, None
    jstack = []
    k = ho
    while True:
        typ, idx = struct.unpack('>HH', b[k:k + 4]); k += 4
        if typ == 0:
            break
        if typ == 1:
            jstack.append(last_joint)
        elif typ == 2:
            last_joint = jstack.pop() if jstack else None
        elif typ == 0x10:
            parents[idx] = jstack[-1] if jstack else None; last_joint = idx
        elif typ == 0x11:
            mat = idx
        elif typ == 0x12:
            pairs.append((mat, idx))
    return parents, pairs


def read_drw1(b, o):
    n = struct.unpack('>H', b[o + 8:o + 10])[0]
    wo, do = (o + struct.unpack('>I', b[o + 12 + 4 * k:o + 16 + 4 * k])[0] for k in range(2))
    return [(b[wo + i], struct.unpack('>H', b[do + 2 * i:do + 2 * i + 2])[0]) for i in range(n)]


def read_tex1(b, o):
    n = struct.unpack('>H', b[o + 8:o + 10])[0]
    ho = o + struct.unpack('>I', b[o + 12:o + 16])[0]
    out = []
    for i in range(n):
        h = ho + 0x20 * i
        fmt, _a, w, hh, ws, wt = struct.unpack('>BBHHBB', b[h:h + 8])
        pfmt, pcnt, poff = b[h + 9], struct.unpack('>H', b[h + 0xA:h + 0xC])[0], struct.unpack('>I', b[h + 0xC:h + 0x10])[0]
        doff = struct.unpack('>I', b[h + 0x1C:h + 0x20])[0]
        out.append({'fmt': fmt, 'w': w, 'h': hh, 'wrap': (ws, wt), 'pfmt': pfmt, 'min': b[h + 0x14], 'mag': b[h + 0x15],
                    'pal': b[h + poff:h + poff + 2 * pcnt] if pcnt else b'', 'data': b[h + doff:]})
    return out


def read_mat3(b, o):
    ""
    n = struct.unpack('>H', b[o + 8:o + 10])[0]
    offs = struct.unpack('>30I', b[o + 0x0C:o + 0x0C + 120])
    eo, ro, to = o + offs[0], o + offs[1], o + offs[15]
    remap = struct.unpack(f'>{n}H', b[ro:ro + 2 * n])
    out = []
    for i in range(n):
        e = eo + 0x14C * remap[i]
        ti = struct.unpack('>H', b[e + 0x84:e + 0x86])[0]
        out.append(None if ti == 0xFFFF else struct.unpack('>H', b[to + 2 * ti:to + 2 * ti + 2])[0])
    return out


def read_mat3_look(b, o):
    ""






    n = struct.unpack('>H', b[o + 8:o + 10])[0]
    offs = struct.unpack('>30I', b[o + 0x0C:o + 0x0C + 120])
    eo, ro = o + offs[0], o + offs[1]
    remap = struct.unpack(f'>{n}H', b[ro:ro + 2 * n])
    out = []
    for i in range(n):
        e = eo + 0x14C * remap[i]
        mc, bi = struct.unpack('>H', b[e + 0x08:e + 0x0A])[0], struct.unpack('>H', b[e + 0x148:e + 0x14A])[0]
        col = list(b[o + offs[5] + 4 * mc:o + offs[5] + 4 * mc + 4]) if mc != 0xFFFF and offs[5] else None
        bl = tuple(b[o + offs[25] + 4 * bi:o + offs[25] + 4 * bi + 4]) if bi != 0xFFFF and offs[25] else (0, 1, 0, 3)
        see = None
        if bl[0] == 1 and bl[1] == 4:
            see = 'xlu' if bl[2] == 5 else 'add' if bl[2] == 1 else None
        tm = None
        tg = struct.unpack('>H', b[e + 0x28:e + 0x2A])[0]
        if tg != 0xFFFF and offs[11] and offs[13]:
            g = b[o + offs[11] + 4 * tg:o + offs[11] + 4 * tg + 4]
            if len(g) == 4 and g[0] == 1 and 4 <= g[1] <= 11 and 30 <= g[2] < 60 and (g[2] - 30) % 3 == 0:
                ti = struct.unpack('>H', b[e + 0x48 + 2 * ((g[2] - 30) // 3):e + 0x4A + 2 * ((g[2] - 30) // 3)])[0]
                t = o + offs[13] + 0x64 * ti
                if ti != 0xFFFF and t + 0x24 <= len(b) and b[t + 1] & 0x3F == 0:
                    cx, cy = struct.unpack('>2f', b[t + 4:t + 12]); sx, sy = struct.unpack('>2f', b[t + 16:t + 24])
                    rot = struct.unpack('>h', b[t + 24:t + 26])[0]; tx, ty = struct.unpack('>2f', b[t + 28:t + 36])
                    if all(math.isfinite(v) and abs(v) < 1e4 for v in (cx, cy, sx, sy, tx, ty)) and (sx, sy, rot, tx, ty) != (1, 1, 0, 0, 0):
                        tm = (sx, sy, rot * math.pi / 32768, tx, ty, cx, cy)
        uvgen = None
        if tg != 0xFFFF and offs[11]:
            g = b[o + offs[11] + 4 * tg:o + offs[11] + 4 * tg + 4]
            if len(g) == 4 and g[1] < 4:
                uvgen = {0: 'position', 1: 'normal'}.get(g[1], 'other')
        out.append({'col': col if col and len(col) == 4 else None, 'see': see, 'tm': tm, 'uvgen': uvgen})
    return out


def tex_mtx(uv, tm):
    ""
    su, sv, a, tu, tv, cu, cv = tm
    u, v = (uv[0] - cu) * su, (uv[1] - cv) * sv
    if a:
        u, v = u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a)
    return (u + cu + tu, v + cv + tv)


def read_shp1(b, o, arrays, mats_of_shape, drw, jworld, evp_inv=None, full=None):
    ""

    n = struct.unpack('>H', b[o + 8:o + 10])[0]
    offs = struct.unpack('>8I', b[o + 0x0C:o + 0x2C])
    so, ro, _no, ao, mto, pdo, mdo, plo = (o + x for x in offs)
    remap = struct.unpack(f'>{n}H', b[ro:ro + 2 * n])
    shapes = []
    for i in range(n):
        e = so + 0x28 * remap[i]
        _mt, pcount, aoff, fmd, fpk = b[e], *struct.unpack('>HHHH', b[e + 2:e + 10])
        attrs = []
        k = ao + aoff
        while True:
            a, t = struct.unpack('>II', b[k:k + 8]); k += 8
            if a == 0xFF:
                break
            attrs.append((a, t))
        tris, mats = [], [None] * 10
        ftris = [] if full is not None else None
        for p in range(pcount):
            size, poff = struct.unpack('>II', b[plo + 8 * (fpk + p):plo + 8 * (fpk + p) + 8])
            _u, mcount, mfirst = struct.unpack('>HHI', b[mdo + 8 * (fmd + p):mdo + 8 * (fmd + p) + 8])
            for m in range(mcount):
                v = struct.unpack('>H', b[mto + 2 * (mfirst + m):mto + 2 * (mfirst + m) + 2])[0]
                if v != 0xFFFF:
                    mats[m] = v
            q, end = pdo + poff, pdo + poff + size
            while q < end:
                op = b[q]
                if op not in (0x80, 0x90, 0x98, 0xA0, 0xA8, 0xB0, 0xB8):
                    break
                cnt = struct.unpack('>H', b[q + 1:q + 3])[0]; q += 3
                verts = []
                for _ in range(cnt):
                    v = {}
                    for a, t in attrs:
                        if t == 1:
                            val = b[q]; q += 1
                        elif t == 2:
                            val = b[q]; q += 1
                        else:
                            val = struct.unpack('>H', b[q:q + 2])[0]; q += 2
                        v[a] = val
                    verts.append(v)
                idx = []
                if op == 0x90:
                    idx = [(j, j + 1, j + 2) for j in range(0, cnt - 2, 3)]
                elif op == 0x98:
                    idx = [(j, j + 1, j + 2) if j % 2 == 0 else (j + 1, j, j + 2) for j in range(cnt - 2)]
                elif op == 0xA0:
                    idx = [(0, j, j + 1) for j in range(1, cnt - 1)]
                elif op in (0x80, 0x88):
                    idx = [t for j in range(0, cnt - 3, 4) for t in ((j, j + 1, j + 2), (j, j + 2, j + 3))]
                for tri in idx:
                    corner = []
                    fc = [] if ftris is not None else None
                    for j in tri:
                        v = verts[j]
                        pi = v.get(9); pos = arrays.get(9, [])[pi] if pi is not None and pi < len(arrays.get(9, [])) else (0, 0, 0)
                        ui = v.get(13); uv = arrays.get(13, [])[ui] if ui is not None and ui < len(arrays.get(13, [])) else (0, 0)
                        slot = v.get(0, 0) // 3
                        mi = mats[slot] if slot < len(mats) and mats[slot] is not None else None
                        if mi is not None and mi < len(drw) and not drw[mi][0] and drw[mi][1] < len(jworld):
                            M = jworld[drw[mi][1]]
                            pos = tuple(M[r][0] * pos[0] + M[r][1] * pos[1] + M[r][2] * pos[2] + M[r][3] for r in range(3))
                        else:
                            M = None
                        corner.append((pos, uv))
                        if fc is not None:
                            ni = v.get(10); nrm = arrays.get(10, [])[ni] if ni is not None and ni < len(arrays.get(10, [])) else None
                            if nrm is not None and M is not None:
                                nrm = tuple(M[r][0] * nrm[0] + M[r][1] * nrm[1] + M[r][2] * nrm[2] for r in range(3))
                            col = [arrays.get(a_, [])[v[a_]] if v.get(a_) is not None and v[a_] < len(arrays.get(a_, [])) else None for a_ in (11, 12)]
                            tx = [arrays.get(13 + k, [])[v[13 + k]] if v.get(13 + k) is not None and v[13 + k] < len(arrays.get(13 + k, [])) else None for k in range(8)]
                            fc.append({'pos': pos, 'nrm': nrm, 'c0': col[0], 'c1': col[1], 'tex': tx})
                    tris.append(corner)
                    if fc is not None:
                        ftris.append(fc)
        shapes.append(tris)
        if full is not None:
            full.append(ftris)
    return shapes











KARTS = (('mario', 'Red Fire'), ('dk', 'DK Jumbo'), ('yoshi', 'Turbo Yoshi'), ('noko', 'Koopa Dasher'), ('peach', 'Heart Coach'),
         ('baby', 'Goo-Goo Buggy'), ('wario', 'Wario Car'), ('koopa', 'Koopa King'), ('luigi', 'Green Fire'), ('diddy', 'Barrel Train'),
         ('cathy', 'Turbo Birdo'), ('pata', 'Para-Wing'), ('daisy', 'Bloom Coach'), ('bblui', 'Rattle Buggy'), ('walui', 'Waluigi Racer'),
         ('jr', 'Bullet Blaster'), ('kpio', 'Toad Kart'), ('kpico', 'Toadette Kart'), ('teres', 'Boo Pipes'), ('pakku', 'Piranha Pipes'),
         ('extra', 'Parade Kart'))




LEVELS_WHOLE = True
RV = 6

KART_BODY_Y = 57.3
KART_TABLE = {}
KART_TIRE = 0xd0


def dol_path(folder):
    return os.path.join(os.path.dirname(os.path.normpath(folder)), 'sys', 'main.dol')


def dol_sections(d):
    offs, addrs, sizes = (struct.unpack('>18I', d[k:k + 72]) for k in (0, 72, 144))
    return [(o, a, s) for o, a, s in zip(offs, addrs, sizes) if s]


def kart_tires(folder):
    ""
    try:
        d = open(dol_path(folder), 'rb').read()
    except OSError:
        return {}
    secs = dol_sections(d)
    def rd(a, n):
        for o, ad, s in secs:
            if ad <= a and a + n <= ad + s:
                return d[o + a - ad:o + a - ad + n]
        return None
    for o, a, s in secs[7:]:
        W = struct.unpack(f'>{s // 4}I', d[o:o + s - s % 4])
        for i in range(len(W) - 21):
            w = W[i:i + 21]
            if not all(a <= x < a + s for x in w):
                continue
            u = sorted(set(w))
            if len(u) < 10 or any((y - u[0]) % KART_TIRE for y in u) or w[0] != w[8]:
                continue
            out = {}
            for k, (n, _t) in enumerate(KARTS):
                b = rd(w[k], KART_TIRE)
                f = struct.unpack('>52f', b)
                out[n] = [(f[13 * j + 2], f[13 * j + 4], f[13 * j + 5], f[13 * j + 6]) for j in range(4)]
            if all(0 < r < 100 and 0 < sc < 4 for v in out.values() for r, _x, _z, sc in v):
                KART_TABLE[folder] = a + 4 * i
                return out
    return {}


def kart_models(folder, have):
    ""
    T = kart_tires(folder) if any(n.startswith('kart/') for n in have) else {}
    return [(f'j3d_kart_{k}', 'MRAM.arc', f'kart/{k}_all/{k}_kart') for k, _t in KARTS
            if k in T and all(f'kart/{k}_all/{k}_k_{p}.bmd' in have for p in ('body', 'tire_l', 'tire_r'))]


def extract_kart(folder, ident, out, log=print):
    ""
    import shutil, tempfile, discmodel
    k = ident[len('j3d_kart_'):]
    T = kart_tires(folder).get(k)
    ids = {nm: i for i, _a, nm in models(folder, karts=False)}
    if not T:
        raise ValueError(f'no wheel table for kart {k}')
    os.makedirs(out, exist_ok=True)
    surfaces, keys = [], {}
    tmp = tempfile.mkdtemp(prefix='kart_')
    try:
        for pi, part in enumerate(('body', 'tire_l', 'tire_r')):
            d = os.path.join(tmp, part)
            ss, kk, joints = extract(folder, ids[f'kart/{k}_all/{k}_k_{part}.bmd'], d, log=lambda *a: None, raw=True)
            def tid(t, pi=pi):
                return f'{pi:x}{t[1:]}' if t else t
            for t, v in kk.items():
                keys[tid(t)] = v
                shutil.copy(os.path.join(d, f'tex_{t}.png'), os.path.join(out, f'tex_{tid(t)}.png'))
            if part == 'body':
                lift = KART_BODY_Y - (joints[0][1][3] if joints else 0)
                places = [(1, 0, lift, 0)]
            else:
                places = [((1, sc, sc) if j >= 2 else (1, 1, 1), x, r, z) for j, (r, x, z, sc) in enumerate(T) if (x < 0) == (part == 'tire_l')]
            for sc, x, y, z in places:
                if not isinstance(sc, tuple):
                    sc = (sc, sc, sc)
                for s in ss:
                    P = s['positions']
                    surfaces.append(dict(s, texture=tid(s['texture']),
                                         positions=[P[i] * sc[i % 3] + (x, y, z)[i % 3] for i in range(len(P))]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    name = dict(KARTS)[k]
    res = _normalise_write(surfaces, keys, out, name, ident)
    log(f'j3dmodel: kart {name}: {len(surfaces)} surface(s) -> {out}')
    return res


def has_btk(folder, ident):
    ""

    for i, arc, nm in models(folder, karts=False):
        if i == ident:
            if not arc:
                return os.path.isfile(os.path.join(folder, nm[:-4] + '.btk'))
            try:
                return nm[:-4] + '.btk' in rarc_files(yaz0(open(os.path.join(folder, arc), 'rb').read()), data=False)
            except (OSError, ValueError, struct.error):
                return False
    return False


def _norm(surfaces):
    lo = [min(v for s in surfaces for v in s['positions'][i::3]) for i in range(3)]
    hi = [max(v for s in surfaces for v in s['positions'][i::3]) for i in range(3)]
    return [(lo[i] + hi[i]) / 2 for i in range(3)], max(hi[i] - lo[i] for i in range(3)) or 1


def write_gx(out, b, S, tex, pairs, full, c, sc, keys, log=print):
    ""

    import array, j3dmat, discmodel, gxtex
    mats = j3dmat.materials(b, S['MAT3'], tex)
    order = [(m, sh) for m, sh in pairs if m is not None and m < len(mats) and sh is not None and sh < len(full) and full[sh]]
    order = [x for x in order if mats[x[0]]['flag'] != 4] + [x for x in order if mats[x[0]]['flag'] == 4]
    if not order:
        return None
    used = sorted({m for m, _sh in order})
    nc = max([len(mats[m]['gens']) for m in used] + [1])
    stride = 15 + 3 * nc
    vb, ib, draws, nvert = array.array('f'), array.array('I'), [], 0
    remap = {m: k for k, m in enumerate(used)}
    for m, sh in order:
        M, first, seen = mats[m], len(ib), {}
        for tri in full[sh]:
            for v in tri:
                c0, c1 = j3dmat.corner_colours(M, v)
                tc = j3dmat.corner_coords(M, v, nc)
                rec = tuple((v['pos'][i] - c[i]) / sc for i in range(3)) + (0.0, 0.0, 0.0, 0.0) + tuple(c0) + tuple(c1) + tuple(x for t in tc for x in t)
                j = seen.get(rec)
                if j is None:
                    j = seen[rec] = nvert; nvert += 1; vb.extend(rec)
                ib.append(j)
        draws.append([remap[m], first, len(ib) - first, sh])
    out_mats = []
    for m in used:
        M = dict(mats[m]); M['maps'] = []
        for t in mats[m]['maps']:
            if t < 0:
                M['maps'].append(None); continue
            tid = f'{t:08x}'
            if not os.path.exists(os.path.join(out, f'tex_{tid}.png')):
                x = tex[t]
                try:
                    discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), x['w'], x['h'], gxtex.decode_rgba(x['data'], x['w'], x['h'], x['fmt'], x['pal'], x['pfmt']))
                except (ValueError, KeyError, IndexError):
                    M['maps'].append(None); continue
            M['maps'].append(tid)
        for k in ('chan', 'gens', 'flag'):
            M.pop(k, None)
        out_mats.append(M)
    with open(os.path.join(out, 'gx.bin'), 'wb') as f:
        f.write(vb.tobytes()); f.write(ib.tobytes())
    log(f'j3dmodel: exact materials: {len(draws)} draw(s), {len(used)} material(s), {nvert} corner(s) -> gx.bin')
    return {'v': 1, 'stride': stride, 'nc': nc, 'nvert': nvert, 'nidx': len(ib), 'mats': out_mats, 'draws': draws,
            'norm': {'c': [round(x, 6) for x in c], 'sc': sc}, 'efb': [640, 528], 'd2': [], 'disc': True}


def _normalise_write(surfaces, keys, out, name, ident, tex_anim=False, extra=None):
    c, sc = _norm(surfaces)
    for s in surfaces:
        s['positions'] = [round((v - c[i % 3]) / sc, 5) for i, v in enumerate(s['positions'])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
    res = {'name': name, 'id': ident, 'surfaces': surfaces, 'levelled_deg': 0, 'tex_keys': keys, 'rv': RV,
           'from': "the player's own disc (tools/j3dmodel.py, Nintendo J3D)"}
    if tex_anim:
        res['tex_anim'] = 'btk'
    if extra:
        res.update(extra)
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    return res


def extract(folder, ident, out, log=print, raw=False):
    ""
    if ident.startswith('j3d_kart_'):
        return extract_kart(folder, ident, out, log)
    import capmodel, discmodel, gxtex
    name, b = read_model(folder, ident)
    S = sections(b)
    arrays = read_vtx1(b, S['VTX1'])
    joints = read_jnt1(b, S['JNT1']) if 'JNT1' in S else []
    parents, pairs = read_inf1(b, S['INF1'])
    rigid = 'DRW1' not in S or not any(w for w, _i in read_drw1(b, S['DRW1']))
    if joints and rigid and collapsed(joints):


        posed = placing_anim(folder, ident, len(joints), grow=True)
        joints = posed or [[[(v if abs(m[0][c]) + abs(m[1][c]) + abs(m[2][c]) >= 1e-6 or c == 3 else (1.0 if r == c else 0.0))
                             for c, v in enumerate(row)] for r, row in enumerate(m[:3])] + [m[3]] for m in joints]
    if joints and rigid and stacked_parts(joints, parents):


        posed = placing_anim(folder, ident, len(joints))
        if posed:
            joints = posed
    world = {}

    def wm(j):
        if j not in world:
            p = parents.get(j)
            world[j] = joints[j] if p is None or p == j else mat_mul(wm(p), joints[j])
        return world[j]
    jworld = [wm(j) for j in range(len(joints))]
    drw = read_drw1(b, S['DRW1']) if 'DRW1' in S else []
    mat_tex = read_mat3(b, S['MAT3']) if 'MAT3' in S else []
    mat_look = read_mat3_look(b, S['MAT3']) if 'MAT3' in S else []
    tex = read_tex1(b, S['TEX1']) if 'TEX1' in S else []
    full = [] if not raw and 'MAT3' in S else None
    shapes = read_shp1(b, S['SHP1'], arrays, None, drw, jworld, full=full)
    shape_tex = {}
    shape_look = {}
    for m, sh in pairs:
        shape_tex[sh] = mat_tex[m] if m is not None and m < len(mat_tex) else None
        shape_look[sh] = mat_look[m] if m is not None and m < len(mat_look) else {}
    os.makedirs(out, exist_ok=True)
    surfaces, keys, done = [], {}, set()
    for si, tris in enumerate(shapes):
        if not tris:
            continue
        t = shape_tex.get(si)
        tid = f'{t:08x}' if t is not None and t < len(tex) else None
        if tid and tid not in done:
            done.add(tid)
            x = tex[t]
            try:
                px = gxtex.decode_rgba(x['data'], x['w'], x['h'], x['fmt'], x['pal'], x['pfmt'])
                discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), x['w'], x['h'], px)
                tb = x['data'][:gxtex.tex_bytes(x['w'], x['h'], x['fmt'])]
                keys[tid] = {'w': x['w'], 'h': x['h'], 'fmt': x['fmt'], 'tex': f'{gxtex.xxh64(tb):016x}',
                             'tlut': f'{gxtex.tlut_hash(tb, x["fmt"], x["pal"]):016x}' if x['fmt'] in (8, 9, 10) else '0' * 16}
            except (ValueError, KeyError, IndexError):
                tid = None
        sf = None
        for corner in tris:
            if sf is None or len(sf['positions']) // 3 + 3 > capmodel.MAX_IDX:
                sf = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}; surfaces.append(sf)
                if tid and tex[t]['wrap'] != (1, 1):
                    sf['wrap'] = [min(2, x) for x in tex[t]['wrap']]
                lk = shape_look.get(si) or {}
                if lk.get('see'):
                    sf['see'] = lk['see']
                if lk.get('uvgen'):
                    sf['uvgen'] = lk['uvgen']
                if not tid and lk.get('col'):
                    sf['dif'] = [round(x / 255, 3) for x in lk['col']]; sf['layers'] = []
            p = [c[0] for c in corner]
            u = [p[1][i] - p[0][i] for i in range(3)]; w = [p[2][i] - p[0][i] for i in range(3)]
            nv = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
            ln = math.sqrt(sum(a * a for a in nv)) or 1
            tm = (shape_look.get(si) or {}).get('tm')
            for pos, uv in corner:
                sf['indices'].append(len(sf['positions']) // 3)
                if tm:
                    uv = tex_mtx(uv, tm)
                sf['positions'] += [float(v) for v in pos]; sf['uvs'] += [float(uv[0]), float(uv[1])]; sf['normals'] += [round(a / ln, 4) for a in nv]
    if not surfaces:
        raise ValueError(f'{name}: no triangles read')
    if raw:
        return surfaces, keys, [[r[:] for r in m] for m in jworld]
    extra = None
    if full is not None:
        try:
            c_, sc_ = _norm(surfaces)
            g = write_gx(out, b, S, tex, pairs, full, c_, sc_, keys, log)
            if g:
                extra = {'gx': g}
        except (ValueError, KeyError, IndexError, struct.error) as ex:
            log(f'j3dmodel: {name}: no exact materials ({ex})')
    res = _normalise_write(surfaces, keys, out, name, ident, tex_anim=has_btk(folder, ident), extra=extra)
    log(f'j3dmodel: {name}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s), {len(keys)} texture(s) -> {out}')
    return res


def selftest():
    data = b'RARC' + bytes(0x1C)
    lit = bytearray(b'Yaz0' + len(data).to_bytes(4, 'big') + bytes(8))
    for i in range(0, len(data), 8):
        lit.append(0xFF); lit += data[i:i + 8]
    ok = yaz0(bytes(lit)) == data
    back = bytearray(b'Yaz0' + (12).to_bytes(4, 'big') + bytes(8)) + bytes([0b11100000]) + b'abc' + bytes([0x70, 0x02])
    ok &= yaz0(bytes(back)) == b'abcabcabcabc'
    print('j3dmodel selftest: ' + ('PASS' if ok else 'FAIL')); return 0 if ok else 1


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == '--selftest':
        return selftest()
    if a[0] == 'list' and len(a) >= 2:
        g = a[a.index('--grep') + 1].lower() if '--grep' in a else ''
        for i, arc, nm in models(a[1]):
            if g in (arc + nm).lower():
                print(f'  {i}  {arc:30} {nm}')
        return 0
    if a[0] == 'extract' and len(a) == 4:
        extract(a[1], a[2], a[3]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
