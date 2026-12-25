#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""

















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import math, struct, sys

KC = [(255, 255, 255, 255), (223, 223, 223, 223), (191, 191, 191, 191), (159, 159, 159, 159), (128, 128, 128, 128), (96, 96, 96, 96),
      (64, 64, 64, 64), (32, 32, 32, 32)]
MINF = {0: 0, 1: 4, 2: 1, 3: 5, 4: 2, 5: 6}
CULL = {0: 0, 1: 2, 2: 1, 3: 3}
LIGHT = (0.3, 0.8, 0.5)


def _u16s(b, o, n):
    return struct.unpack(f'>{n}H', b[o:o + 2 * n])


def konst(sel, K, alpha=False):
    ""
    if sel < 8:
        return KC[sel]
    if not alpha and 0x0C <= sel <= 0x0F:
        return tuple(K[sel - 0x0C])
    if 0x10 <= sel <= 0x1F:
        c = K[(sel - 0x10) & 3][(sel - 0x10) >> 2]
        return (c, c, c, c)
    return (255, 255, 255, 255)


def materials(b, o, tex1):
    ""
    n = struct.unpack('>H', b[o + 8:o + 10])[0]
    T = struct.unpack('>30I', b[o + 0x0C:o + 0x0C + 120])
    eo, ro = o + T[0], o + T[1]
    remap = _u16s(b, ro, n)
    at = lambda k, i, sz: b[o + T[k] + sz * i:o + T[k] + sz * i + sz] if T[k] and i != 0xFFFF and o + T[k] + sz * i + sz <= len(b) else None
    out = []
    for i in range(n):
        e = eo + 0x14C * remap[i]
        flag, cull_i, nchan_i, ngen_i, nst_i, _zcl, zm_i = b[e:e + 7]
        g = lambda off, cnt: _u16s(b, e + off, cnt)
        matc, chans, ambc = g(0x08, 2), g(0x0C, 4), g(0x14, 2)
        gens, texi, kci, kcs, kas = g(0x28, 8), g(0x84, 8), g(0x94, 4), b[e + 0x9C:e + 0xAC], b[e + 0xAC:e + 0xBC]
        ordi, tci, sti, swi, swt = g(0xBC, 16), g(0xDC, 4), g(0xE4, 16), g(0x104, 16), g(0x124, 4)
        aci, bli = struct.unpack('>HH', b[e + 0x146:e + 0x14A])
        cl = at(4, cull_i, 4); cull = CULL.get(struct.unpack('>I', cl)[0], 0) if cl else 0
        nc = at(19, nst_i, 1); nst = max(1, min(16, nc[0] if nc else 1))
        K = [tuple(at(18, k, 4) or (255, 255, 255, 255)) for k in kci]
        C = [struct.unpack('>4h', at(17, k, 8)) if at(17, k, 8) else (0, 0, 0, 0) for k in tci]
        tables = [tuple(at(22, k, 4) or (0, 1, 2, 3)) for k in swt]
        s0, s1, kon = [], [], []
        for st in range(nst):
            od = at(16, ordi[st], 4) or b'\xff\xff\xff\x00'
            coord, tmap, chan = od[0], od[1], od[2]
            sg = at(20, sti[st], 20) or bytes([0, 15, 15, 15, 8, 0, 0, 0, 1, 0, 7, 7, 7, 4, 0, 0, 0, 1, 0, 0])
            sw = at(21, swi[st], 4) or b'\x00\x00\x00\x00'
            ras_sw, tex_sw = tables[sw[0] & 3], tables[sw[1] & 3]
            ten = tmap != 0xFF
            ren = chan in (0, 1, 2, 3, 4, 5, 6)
            ch = 1 if chan in (1, 3, 5) else 0
            m_ = (tmap & 7) if ten else 0
            s0 += [sg[1] | sg[2] << 4 | sg[3] << 8 | sg[4] << 12,
                   (sg[10] & 7) | (sg[11] & 7) << 3 | (sg[12] & 7) << 6 | (sg[13] & 7) << 9,
                   m_ | ((coord & 7) if coord != 0xFF else 0) << 3 | int(ten) << 6 | int(ren) << 7 | ch << 8,
                   ras_sw[0] | ras_sw[1] << 2 | ras_sw[2] << 4 | ras_sw[3] << 6 | (tex_sw[0] | tex_sw[1] << 2 | tex_sw[2] << 4 | tex_sw[3] << 6) << 8]
            def op(o_, bias, scale, clamp, reg):
                if o_ >= 8:
                    return 3 | (o_ & 1) << 2 | int(bool(clamp)) << 3 | ((o_ - 8) >> 1 & 3) << 4 | (reg & 3) << 6
                return (bias & 3) | (o_ & 1) << 2 | int(bool(clamp)) << 3 | (scale & 3) << 4 | (reg & 3) << 6
            s1 += [op(sg[5], sg[6], sg[7], sg[8], sg[9]), op(sg[14], sg[15], sg[16], sg[17], sg[18]), 0,
                   5 if chan == 7 else 6 if chan == 8 else 0]
            kc, ka = konst(kcs[st], K), konst(kas[st], K, alpha=True)
            kon += [kc[0], kc[1], kc[2], ka[3]]
        creg = list(C[3]) + list(C[0]) + list(C[1]) + list(C[2])
        ac = at(24, aci, 8)
        atest = [ac[1], ac[4], (ac[0] & 7) | (ac[3] & 7) << 3, ac[2] & 3] if ac else [0, 0, 7 | 7 << 3, 0]
        bl = at(25, bli, 4) or b'\x00\x01\x00\x03'
        zm = at(26, zm_i, 4) or b'\x01\x03\x01\x00'
        maps, mode0 = [], []
        trm = T[15]
        for k in range(8):
            t = None
            if texi[k] != 0xFFFF and trm:
                t = struct.unpack('>H', b[o + trm + 2 * texi[k]:o + trm + 2 * texi[k] + 2])[0]
            if t is not None and t < len(tex1):
                x = tex1[t]
                maps.append(t); mode0.append((x['wrap'][0] & 3) | (x['wrap'][1] & 3) << 2 | (x.get('mag', 1) & 1) << 4 | MINF.get(x.get('min', 1), 4) << 5)
            else:
                maps.append(-1); mode0.append(0x14)
        cc = at(6, nchan_i, 1)
        chan = {'n': cc[0] if cc else 1, 'mat': [tuple(at(5, k, 4) or (255, 255, 255, 255)) for k in matc],
                'amb': [tuple(at(8, k, 4) or (50, 50, 50, 50)) for k in ambc], 'ctl': [tuple(at(7, k, 8) or bytes(8)) for k in chans]}
        ng = at(10, ngen_i, 1)
        gl = []
        for k in range(ng[0] if ng else 0):
            gg = at(11, gens[k], 4)
            if not gg:
                break
            tm = None
            if 30 <= gg[2] < 60 and (gg[2] - 30) % 3 == 0 and T[13]:
                ti = _u16s(b, e + 0x48 + 2 * ((gg[2] - 30) // 3), 1)[0]
                tm = tex_matrix(b, o + T[13] + 0x64 * ti) if ti != 0xFFFF else None
            gl.append({'type': gg[0], 'src': gg[1], 'tm': tm})
        out.append({'nst': nst, 's0': s0, 's1': s1, 'kon': kon, 'creg': creg, 'at': atest, 'f0': [0, 0, 0, 0], 'f1': [0.0, 0.0], 'fc': [0, 0, 0, 0],
                    'zt': [0, 0, 0, 0], 'ind': [0, 0, 0, 0], 'iref': [0] * 16, 'imtx': [0] * 24, 'isz': [0] * 16, 'tsz': [0] * 16,
                    'tscl': [1.0] * (2 * nst), 'fr': [0.0] * 4, 'fk': [0.0] * 11, 'dal': -1, 'cull': cull,
                    'zen': zm[0] & 1, 'zfunc': zm[1] & 7, 'zwrite': zm[2] & 1, 'blend': int(bl[0] in (1, 3)), 'bsub': int(bl[0] == 3),
                    'sf': bl[1] & 7, 'df': bl[2] & 7, 'cupd': 1, 'aupd': 1, 'lop': bl[3] if bl[0] == 2 else 3,
                    'vp': [0.0] * 4, 'zr': [0.0, 0.0], 'pz': [0.0, 0.0], 'maps': maps, 'mode0': mode0, 'mode1': [0] * 8,
                    'chan': chan, 'gens': gl, 'flag': flag})
    return out


def tex_matrix(b, t):
    ""
    if t + 0x24 > len(b) or b[t + 1] & 0x3F:
        return None
    cx, cy = struct.unpack('>2f', b[t + 4:t + 12]); sx, sy = struct.unpack('>2f', b[t + 16:t + 24])
    rot = struct.unpack('>h', b[t + 24:t + 26])[0]; tx, ty = struct.unpack('>2f', b[t + 28:t + 36])
    if not all(math.isfinite(v) and abs(v) < 1e4 for v in (cx, cy, sx, sy, tx, ty)) or (sx, sy, rot, tx, ty) == (1, 1, 0, 0, 0):
        return None
    return (sx, sy, rot * math.pi / 32768, tx, ty, cx, cy)


def corner_colours(m, v):
    ""
    ch = m['chan']; nrm = v.get('nrm') or (0.0, 1.0, 0.0)
    ln = math.sqrt(sum(a * a for a in nrm)) or 1.0
    lam = max(0.0, sum(a / ln * c for a, c in zip(nrm, LIGHT)) / math.sqrt(sum(c * c for c in LIGHT)))
    res = []
    for i in range(2):
        if i >= max(1, ch['n']):
            res.append((0, 0, 0, 0)); continue
        vc = v.get('c0' if i == 0 else 'c1') or (255, 255, 255, 255)
        out = []
        for part, comps in ((ch['ctl'][2 * i], (0, 1, 2)), (ch['ctl'][2 * i + 1], (3,))):
            lit, msrc, _mask, _dif, _att, asrc = part[:6]
            for c in comps:
                mat = vc[c] if msrc else ch['mat'][i][c]
                if lit:
                    amb = (vc[c] if asrc else ch['amb'][i][c]) / 255.0
                    mat = mat * min(1.0, amb + lam * 0.8)
                out.append(max(0.0, min(255.0, float(mat))))
        res.append((out[0], out[1], out[2], out[3]))
    return res


def corner_coords(m, v, nc):
    ""
    import j3dmodel
    out = []
    for k in range(nc):
        if k >= len(m['gens']):
            out.append((0.0, 0.0, 1.0)); continue
        g = m['gens'][k]; src = g['src']
        if 4 <= src <= 11:
            uv = (v.get('tex') or [None] * 8)[src - 4] or (0.0, 0.0)
        elif src == 1:
            nn = v.get('nrm') or (0.0, 0.0, 1.0); uv = (nn[0] * 0.5 + 0.5, nn[1] * 0.5 + 0.5)
        elif src == 0:
            p = v.get('pos') or (0.0, 0.0, 0.0); uv = (p[0], p[2])
        else:
            uv = (0.0, 0.0)
        if g.get('tm'):
            uv = j3dmodel.tex_mtx(uv, g['tm'])
        out.append((float(uv[0]), float(uv[1]), 1.0))
    return out


def main(a):
    if len(a) == 2 and a[0] == 'show':
        import j3dmodel, matcheck
        b = open(a[1], 'rb').read()
        if b[:4] == b'Yaz0':
            b = j3dmodel.yaz0(b)
        S = j3dmodel.sections(b)
        tex = j3dmodel.read_tex1(b, S['TEX1']) if 'TEX1' in S else []
        for i, m in enumerate(materials(b, S['MAT3'], tex)):
            print(f'{i:3} {"see-through" if m["flag"] == 4 else "solid"}: {matcheck.summary(m)}; maps {[x for x in m["maps"] if x >= 0]}')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
