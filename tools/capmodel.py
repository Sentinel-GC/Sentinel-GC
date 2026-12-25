#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --keep-sky --name env: -"""





































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, math, os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import discmodel

GAMES = os.environ.get('SENTINEL_GAMES') or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'games')
MAX_IDX = 65535
SKY_FAR = 12
LAST_VIEW = [None]
LAST_GX = [None]

MAT_FIELDS = [('nst', 1, 'i'), ('s0', 64, 'i'), ('s1', 64, 'i'), ('kon', 64, 'i'), ('creg', 16, 'i'), ('at', 4, 'i'), ('f0', 4, 'i'),
              ('f1', 2, 'f'), ('fc', 4, 'i'), ('zt', 4, 'i'), ('ind', 4, 'i'), ('iref', 16, 'i'), ('imtx', 24, 'i'), ('isz', 16, 'i'),
              ('tsz', 16, 'i'), ('tscl', 32, 'f'), ('fr', 4, 'f'), ('fk', 11, 'f'), ('dal', 1, 'i'), ('cull', 1, 'i'), ('zen', 1, 'i'),
              ('zfunc', 1, 'i'), ('zwrite', 1, 'i'), ('blend', 1, 'i'), ('bsub', 1, 'i'), ('sf', 1, 'i'), ('df', 1, 'i'), ('cupd', 1, 'i'),
              ('aupd', 1, 'i'), ('lop', 1, 'i'), ('vp', 4, 'f'), ('zr', 2, 'f'), ('pz', 2, 'f'), ('maps', 8, 'i'), ('mode0', 8, 'I'), ('mode1', 8, 'I')]
MAT_WORDS = sum(n for _k, n, _t in MAT_FIELDS)
VF3 = 39


def mat_decode(words):
    ""
    b = struct.pack(f'<{len(words)}I', *words); o, m = 0, {}
    for k, n, t in MAT_FIELDS:
        v = list(struct.unpack(f'<{n}{"f" if t == "f" else "i" if t == "i" else "I"}', b[o:o + 4 * n])); o += 4 * n
        m[k] = v[0] if n == 1 else v
    return m


def read(path):
    b = open(path, 'rb').read()
    if b[:4] != b'SMDL':
        raise ValueError(f'{path}: not a Sentinel model snapshot')
    ver, ntex, ntri = struct.unpack('<III', b[4:16])
    if ver not in (1, 2, 3):
        raise ValueError(f'{path}: version {ver}')
    o, tex = 16, []
    view = None
    if ver >= 2:
        d3, d2, npj = struct.unpack('<III', b[o:o + 12]); o += 12
        cams = []
        for _ in range(npj):
            p0, p1, p2, p3, nd = struct.unpack('<ffffI', b[o:o + 20]); o += 20
            cams.append({'p': [p0, p1, p2, p3], 'draws': nd})
        nd = struct.unpack('<I', b[o:o + 4])[0]; o += 4
        dproj = list(struct.unpack(f'<{nd}I', b[o:o + 4 * nd])); o += 4 * nd
        view = {'draws_3d': d3, 'draws_2d': d2, 'proj': cams, 'draw_proj': dproj}
    LAST_VIEW[0] = view
    gx = None
    if ver >= 3:
        nm, nw = struct.unpack('<II', b[o:o + 8]); o += 8
        if nw != MAT_WORDS:
            raise ValueError(f'{path}: materials of {nw} words (this reader knows {MAT_WORDS})')
        mats = [mat_decode(struct.unpack(f'<{nw}I', b[o + 4 * nw * i:o + 4 * nw * (i + 1)])) for i in range(nm)]; o += 4 * nw * nm
        nr = struct.unpack('<I', b[o:o + 4])[0]; o += 4
        rec = [struct.unpack('<IIII', b[o + 16 * i:o + 16 * i + 16]) for i in range(nr)]; o += 16 * nr
        n2 = struct.unpack('<I', b[o:o + 4])[0]; o += 4
        d2l = list(struct.unpack(f'<{n2}I', b[o:o + 4 * n2])); o += 4 * n2
        ncp = struct.unpack('<I', b[o:o + 4])[0]; o += 4
        cpy = list(b[o:o + ncp]); o += ncp
        gx = {'mats': mats, 'rec': rec, 'd2': d2l, 'copies': cpy, 'corners': [], 'cid': {}}
    LAST_GX[0] = gx
    for _ in range(ntex):
        w, h, fmt, wrap, kt, kl = struct.unpack('<IIIIQQ', b[o:o + 32]); o += 32
        tex.append({'w': w, 'h': h, 'fmt': fmt, 'wrap': wrap, 'tex': f'{kt:016x}', 'tlut': f'{kl:016x}', 'rgba': b[o:o + w * h * 4]})
        o += w * h * 4
    tris = []
    if gx is not None:
        sz = 8 + 4 * 3 * VF3
        for i in range(ntri):
            t, d = struct.unpack('<iI', b[o:o + 8])
            c = struct.unpack(f'<{3 * VF3}f', b[o + 8:o + sz]); o += sz
            cd = gx['rec'][d][1] if d < len(gx['rec']) else 0
            v = []
            for k in range(3):
                q = c[VF3 * k + 15 + 3 * cd + 2] or 1.0
                v += [c[VF3 * k], c[VF3 * k + 1], c[VF3 * k + 2], c[VF3 * k + 15 + 3 * cd] / q, c[VF3 * k + 15 + 3 * cd + 1] / q]
            v = tuple(v); tris.append((t, d, v))
            gx['corners'].append(c); gx['cid'][id(v)] = i
        return tex, tris
    for _ in range(ntri):
        t, d = struct.unpack('<iI', b[o:o + 8])
        v = struct.unpack('<15f', b[o + 8:o + 68]); o += 68
        tris.append((t, d, v))
    return tex, tris


def on_screen_area(poly):
    ""
    for ax, lim in ((0, -1), (0, 1), (1, -1), (1, 1)):
        inside = (lambda p: p[ax] >= lim) if lim < 0 else (lambda p: p[ax] <= lim)
        out = []
        for i, a in enumerate(poly):
            b = poly[(i + 1) % len(poly)]
            if inside(a):
                out.append(a)
            if inside(a) != inside(b):
                t = (lim - a[ax]) / (b[ax] - a[ax])
                out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        poly = out
        if not poly:
            return 0.0
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))) / 2


def screen_camera(tris, view):
    ""







    if not view or not view.get('proj') or not tris:
        return tris, []
    P, dp = view['proj'], view['draw_proj']
    cam = lambda d: dp[d] if d < len(dp) and dp[d] < len(P) else -1
    asp = lambda c: (P[c]['p'][2] / P[c]['p'][0]) if c >= 0 and P[c]['p'][0] else 0
    count = {}
    for _t, d, _v in tris:
        count[cam(d)] = count.get(cam(d), 0) + 1
    if len([c for c in count if c >= 0]) < 2:
        return tris, []
    square = lambda a: abs(a - 1.0) <= 0.05
    def keep_like(c0):
        a0 = asp(c0)
        return {c for c in count if c >= 0 and a0 and abs(asp(c) - a0) <= 0.02 * a0}
    last = max(d for _t, d, _v in tris if cam(d) >= 0)
    keep = keep_like(cam(last))
    if sum(count[c] for c in keep) < len(tris) / 4:
        keep = keep_like(max((c for c in count if c >= 0), key=lambda c: count[c]))




    keep |= {c for c in count if c >= 0 and not square(asp(c))}
    if not keep:
        return tris, []
    out = [x for x in tris if cam(x[1]) in keep or cam(x[1]) < 0]
    passes = [{'aspect': round(asp(c), 4), 'fov_deg': round(math.degrees(2 * math.atan(1 / P[c]['p'][2])), 1) if P[c]['p'][2] > 0 else 0,
               'triangles': count[c]} for c in sorted(count) if c >= 0 and c not in keep]
    return out, passes


def off_screen_passes(tris, gx):
    ""



    if not gx or not gx.get('copies') or not tris:
        return tris, 0
    cp = gx['copies']; gone_from = [False] * (len(cp) + 1)
    later = False
    for k in range(len(cp) - 1, -1, -1):
        later = later or bool(cp[k]); gone_from[k] = later
    rec = gx['rec']
    keep = [x for x in tris if not (x[1] < len(rec) and gone_from[min(rec[x[1]][3], len(cp))])]
    if len(keep) < len(tris) / 4:
        return tris, 0
    return keep, len(tris) - len(keep)


def coords_used(m):
    ""
    u = {(m['s0'][4 * st + 2] >> 3) & 7 for st in range(min(16, m['nst']))}
    if m['ind'][0]:
        u |= {m['iref'][4 * i + 1] & 7 for i in range(min(4, m['ind'][1]))} | set(range(min(8, m['ind'][2])))
    return u


def write_gx(out, gx, tex, tris, c, sc, written, log=print):
    ""

    import array
    by = {}
    for t, d, v in tris:
        i = gx['cid'].get(id(v))
        if i is not None:
            by.setdefault(d, []).append(i)
    if not by:
        return None
    used = sorted({gx['rec'][d][0] for d in by if d < len(gx['rec'])})
    nc = max([max(coords_used(gx['mats'][m]) | {0}) for m in used] + [0]) + 1
    stride = 3 + 4 + 4 + 4 + 3 * nc
    vb, ib, draws = array.array('f'), array.array('I'), []
    nvert = 0
    for d in sorted(by):
        if d >= len(gx['rec']):
            continue
        mi, _cd, dl, _cp = gx['rec'][d]
        first, seen = len(ib), {}
        for ci in by[d]:
            cr = gx['corners'][ci]
            for k in range(3):
                o = VF3 * k
                key = cr[o:o + VF3]
                j = seen.get(key)
                if j is None:
                    j = seen[key] = nvert; nvert += 1
                    vb.extend([(cr[o + i] - c[i]) / sc for i in range(3)]); vb.extend(cr[o + 3:o + 15])
                    for t_ in range(nc):
                        s_, tt, q = cr[o + 15 + 3 * t_:o + 18 + 3 * t_]
                        if t_ >= 4 and q not in (0.0, 1.0):
                            s_, tt, q = s_ / q, tt / q, 1.0
                        vb.extend((s_, tt, q))
                ib.append(j)
        draws.append([mi, first, len(ib) - first, dl])
    maps_tid = {}
    mats = []
    for m in gx['mats']:
        mm = dict(m); n4 = 4 * max(1, min(16, m['nst']))
        for k in ('s0', 's1', 'kon'):
            mm[k] = m[k][:n4]
        mm['tscl'] = [round(x, 6) for x in m['tscl'][:2 * max(1, min(16, m['nst']))]]
        mm['maps'] = []
        for t in m['maps']:
            if t < 0 or t >= len(tex):
                mm['maps'].append(None); continue
            tid = f'{t:08x}'
            if tid not in written:
                x = tex[t]; discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), x['w'], x['h'], x['rgba']); written.add(tid)
            mm['maps'].append(tid); maps_tid[tid] = 1
        mats.append(mm)
    with open(os.path.join(out, 'gx.bin'), 'wb') as f:
        f.write(vb.tobytes()); f.write(ib.tobytes())
    log(f'capmodel: exact materials: {len(draws)} draw(s), {len(used)} material(s), {nvert} corner(s), {len(ib) // 3} triangle(s), '
        f'{nc} texture coordinate(s) -> gx.bin ({(len(vb) * 4 + len(ib) * 4) // 1024} KB)')
    return {'v': 1, 'stride': stride, 'nc': nc, 'nvert': nvert, 'nidx': len(ib), 'mats': mats, 'draws': draws,
            'norm': {'c': [round(x, 6) for x in c], 'sc': sc}, 'efb': [640, 528], 'd2': gx['d2'][:4096]}


def convert(path, out, name=None, log=print, keep_sky=False):
    tex, tris = read(path)
    os.makedirs(out, exist_ok=True)
    tris = [x for x in tris if all(math.isfinite(a) for a in x[2])]
    tris, passes = screen_camera(tris, LAST_VIEW[0])
    tris, hidden = off_screen_passes(tris, LAST_GX[0])


    box = {}
    for _t, d, v in tris:
        b = box.setdefault(d, [[1e30] * 3, [-1e30] * 3])
        for k in range(3):
            for i in range(3):
                b[0][i] = min(b[0][i], v[5 * k + i]); b[1][i] = max(b[1][i], v[5 * k + i])
    dist = sorted(math.sqrt(sum(((b[0][i] + b[1][i]) / 2) ** 2 for i in range(3))) for b in box.values())
    med = dist[len(dist) // 2] if dist else 0
    ctr = {d: math.sqrt(sum(((b[0][i] + b[1][i]) / 2) ** 2 for i in range(3))) for d, b in box.items()}
    sky = {d for d, b in box.items() if (all(b[0][i] < 0 < b[1][i] for i in range(3)) and min(b[1][i] - b[0][i] for i in range(3)) > 4 * med > 0)
           or ctr[d] > SKY_FAR * med > 0}
    if sky and len(sky) < len(box) and not keep_sky:
        tris = [x for x in tris if x[1] not in sky]
    by = {}
    for t, d, v in tris:
        by.setdefault(t, []).append(v)
    surfaces, keys, done = [], {}, set()
    for t in sorted(by):
        tid = f'{t:08x}' if t >= 0 else None
        if tid and tid not in done:
            done.add(tid)
            x = tex[t]
            discmodel.write_png(os.path.join(out, f'tex_{tid}.png'), x['w'], x['h'], x['rgba'])
            if int(x['tex'], 16):
                keys[tid] = {k: x[k] for k in ('w', 'h', 'fmt', 'tex', 'tlut')}
        sf, seen = None, {}
        for v in by[t]:
            if sf is None or len(sf['positions']) // 3 + 3 > MAX_IDX:
                sf = {'texture': tid, 'positions': [], 'uvs': [], 'normals': [], 'indices': []}; surfaces.append(sf); seen = {}
            p = [v[0:3], v[5:8], v[10:13]]
            u = [a - b for a, b in zip(p[1], p[0])]; w_ = [a - b for a, b in zip(p[2], p[0])]
            nv = [u[1] * w_[2] - u[2] * w_[1], u[2] * w_[0] - u[0] * w_[2], u[0] * w_[1] - u[1] * w_[0]]
            ln = math.sqrt(sum(a * a for a in nv)) or 1
            nv = [round(a / ln, 4) for a in nv]
            for k in range(3):
                key = (tuple(round(a, 4) for a in v[5 * k:5 * k + 5]), tuple(nv))
                i = seen.get(key)
                if i is None:
                    i = seen[key] = len(sf['positions']) // 3
                    sf['positions'] += v[5 * k:5 * k + 3]; sf['uvs'] += v[5 * k + 3:5 * k + 5]; sf['normals'] += nv
                sf['indices'].append(i)
    if not surfaces:
        raise ValueError(f'{path}: no 3D triangles in that frame')
    lo, hi = [], []
    for i in range(3):
        a = sorted(v for s in surfaces for v in s['positions'][i::3])
        lo.append(a[len(a) * 2 // 100]); hi.append(a[min(len(a) - 1, len(a) * 98 // 100)])
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]; sc = max(hi[i] - lo[i] for i in range(3)) or 1
    norm_c, norm_sc = c, sc
    for s in surfaces:
        s['positions'] = [round((v - c[i % 3]) / sc, 5) for i, v in enumerate(s['positions'])]
        s['uvs'] = [round(v, 5) for v in s['uvs']]
    view, cover = LAST_VIEW[0], {}
    if view:
        P = view['proj']
        for t, d, v in tris:
            if t < 0 or d >= len(view['draw_proj']) or view['draw_proj'][d] >= len(P):
                continue
            p0, p1, p2, p3 = P[view['draw_proj'][d]]['p']
            sc_ = []
            for k in range(3):
                x, y, z = v[5 * k:5 * k + 3]
                if z >= -1e-6:
                    break
                sc_.append(((p0 * x + p1 * z) / -z, (p2 * y + p3 * z) / -z))
            if len(sc_) == 3:
                cover[t] = cover.get(t, 0.0) + on_screen_area(sc_) / 4
        for t, c in cover.items():
            if f'{t:08x}' in keys:
                keys[f'{t:08x}']['cover'] = round(c, 4)
    res = {'name': name or os.path.splitext(os.path.basename(path))[0], 'id': 'frame', 'surfaces': surfaces,
           'levelled_deg': 0, 'tex_keys': keys, 'from': 'a frame of the game as it drew it (tools/capmodel.py)',
           'draws': len({d for _t, d, _v in tris}), 'sky_draws': len(sky) if sky and len(sky) < len(box) else 0,
           'passes_left_out': passes, 'texture_pass_triangles_left_out': hidden}
    gx = LAST_GX[0]
    if gx:
        res['gx'] = write_gx(out, gx, tex, tris, norm_c, norm_sc, done, log)
    if view:
        res['view'] = {'draws_3d': view['draws_3d'], 'draws_2d': view['draws_2d'],
                       'cameras': sorted(({'aspect': round(c['p'][2] / c['p'][0], 4) if c['p'][0] else 0,
                                           'fov_deg': round(math.degrees(2 * math.atan(1 / c['p'][2])), 1) if c['p'][2] > 0 else 0,
                                           'draws': c['draws']} for c in view['proj']), key=lambda c: -c['draws'])}
    open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
    log(f'capmodel: {res["name"]}: {sum(len(s["indices"]) // 3 for s in surfaces)} triangle(s) from {res["draws"]} draw(s), '
        f'{len(keys)} texture(s) -> {out}')
    return res


def snap_dir(game, clip, sec):
    import libpaths
    return os.path.join(libpaths.game_dir(game, GAMES), 'models', f'frame_{re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(clip)[0])}_{int(round(sec))}s')


def snap(game, clip, sec, log=print, timeout=900):
    ""
    import libpaths, clips, subprocess, tempfile, time
    gd = libpaths.game_dir(game, GAMES)
    src = clips.meta(gd)['src'].get(clip)
    if not src:
        raise ValueError('Sentinel does not know where this replay came from (no recording) - pick another replay')
    if not os.path.exists(src['rec']):
        raise ValueError("this replay's session recording is gone")
    fld = max(1, clips.vid_field(src, float(sec)))
    L = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
    d = tempfile.mkdtemp(prefix='sentinel_snap_')
    smdl = os.path.join(d, 'frame.smdl')
    env = dict(os.environ, **clips.session_settings(src['rec']))
    for k in ('REC', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'AUDIO_DUMP', 'CLIP_AUTO', 'HDLEARN', 'DASHCAM'):
        env.pop(k, None)
    env.update(REPLAY=clips.part_for(src['rec'], fld), REPLAY_CHAIN='1', MODELDUMP_FIELD=str(fld), MODELDUMP_FILE=smdl,
               MODELDUMP_EXIT='1', HIDDENWINDOW='1', VOLUME='0', VSYNC='0', NOTRACE='1', LEARN='0', AUTOSAVE='0', AUTO_RECORD='0',
               MOVIE_CAPTURE='0', MEMCARD_A=os.path.join(d, 'card.raw'))
    if sys.platform != 'win32':
        env.setdefault('SDL_VIDEODRIVER', 'dummy'); env.setdefault('SDL_AUDIODRIVER', 'dummy'); env.setdefault('HOSTAUDIO_SIM', os.devnull)
    logp = os.path.join(d, 'log.txt')
    try:
        t0 = time.time()
        with open(logp, 'w', encoding='utf-8', errors='replace') as lf:
            pr = subprocess.Popen([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=lf, stderr=subprocess.STDOUT,
                                  creationflags=(0x08000000 if sys.platform == 'win32' else 0))
            try:
                pr.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                pr.kill(); pr.wait()
        if not os.path.exists(smdl):
            tail = open(logp, encoding='utf-8', errors='replace').read()[-600:]
            raise ValueError(f'the game did not reach that moment in {int(time.time() - t0)} s (its log ends: {tail.strip()[-200:]})')
        out = snap_dir(game, clip, sec)
        res = convert(smdl, out, name=f'{os.path.splitext(clip)[0]} at {int(sec) // 60}:{int(sec) % 60:02d}', log=log)
        res['clip'], res['sec'], res['field'] = clip, sec, fld
        open(os.path.join(out, 'model.json'), 'w').write(json.dumps(res, separators=(',', ':')))
        teach(game, res, log)
        return out
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)


def census_line(view):
    ""
    return '[ws] 3D views: ' + ' '.join(f'aspect {c["aspect"]:.4f} ({struct.unpack("<I", struct.pack("<f", c["aspect"]))[0]:08x}) '
                                         f'{c["fov_deg"]:.1f} deg x{c["draws"]};' for c in view.get('cameras', []))


def teach(game, res, log=print, gd=None):
    ""


    v = res.get('view')
    if not v or not v.get('cameras'):
        return
    try:
        import opwide, sentinel_operator
        _r, views = opwide.census(game, census_line(v), gd)
        sentinel_operator.collect(game, gd=gd)
        log(f'capmodel: the Operator learned this game\'s 3D view: ' + ', '.join(f'aspect {a:.3f}, {f:.0f} deg x{n}' for a, f, n in views))
    except Exception as ex:
        log(f'capmodel: the Operator could not take this frame\'s view ({ex})')


def frames(game):
    import libpaths
    d = os.path.join(libpaths.game_dir(game, GAMES), 'models')
    try:
        return sorted(f for f in os.listdir(d) if f.startswith('frame_') and os.path.exists(os.path.join(d, f, 'model.json')))
    except OSError:
        return []


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'convert' and len(a) >= 3:
        convert(a[1], a[2], a[a.index('--name') + 1] if '--name' in a else None, keep_sky='--keep-sky' in a); return 0
    if a[0] == 'snap' and len(a) == 4:
        print(snap(a[1], a[2], float(a[3]))); return 0
    if a[0] == 'list' and len(a) == 2:
        print('\n'.join(frames(a[1]))); return 0
    if a[0] == 'show' and len(a) == 2:
        tex, tris = read(a[1])
        print(f'{len(tris)} triangle(s), {len({d for _t, d, _v in tris})} draw(s), {len(tex)} texture(s)')
        for i, t in enumerate(tex):
            print(f'  {i:3} {t["w"]}x{t["h"]} fmt {t["fmt"]} key {t["tex"]}')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
