#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dol --keep --only --secs --state env: -"""
































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import bisect, collections, json, os, struct, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
RESULT = 'widescreen.json'

ASPECTS = {4 / 3: '4:3', 608 / 448: '608 x 448', 640 / 448: '640 x 448', 640 / 456: '640 x 456', 640 / 464: '640 x 464',
           640 / 450: '640 x 450'}
TOL = 2e-4


def gdir(game):
    import libpaths
    return libpaths.game_dir(game, os.path.join(ROOT, 'games'))


def aspect_name(v):
    for a, n in ASPECTS.items():
        if abs(v - a) < TOL:
            return n
    return None


def reader(path):
    ""
    d = open(path, 'rb').read()
    secs = []
    if d[:4] == b'\x7fELF':
        from elfimg import Image
        secs = [(s.addr, s.data) for s in Image(path).sections if not s.nobits and s.data]
    else:
        off, ad, sz = (struct.unpack('>18I', d[i:i + 72]) for i in (0, 72, 144))
        secs = [(a, d[o:o + s]) for o, a, s in zip(off, ad, sz) if s]

    def rd(x):
        for a, b in secs:
            if a <= x <= a + len(b) - 4:
                return struct.unpack('>I', b[x - a:x - a + 4])[0]
        return None
    return rd


def sda_bases(words, entry=None, inits=()):
    ""

    pairs = collections.defaultdict(list)
    pcs = sorted(words)
    for i, pc in enumerate(pcs):
        w = words[pc]
        if w >> 26 != 15 or (w >> 16) & 31:
            continue
        r = (w >> 21) & 31
        if r not in (2, 13):
            continue
        for q in pcs[i + 1:i + 4]:
            w2 = words[q]
            if w2 >> 26 in (14, 24) and (w2 >> 21) & 31 == r and (w2 >> 16) & 31 == r:
                lo = w2 & 0xFFFF
                v = ((w & 0xFFFF) << 16) + (((lo ^ 0x8000) - 0x8000) if w2 >> 26 == 14 else lo)
                pairs[r].append((pc, v & 0xFFFFFFFF))
                break
    out = {}
    for r, ps in pairs.items():
        near = [p for p in ps if any(0 <= p[0] - s < 0x100 for s in inits)]
        if near:
            out[r] = near[0][1]; continue
        if entry is not None:
            ps2 = sorted(ps, key=lambda p: abs(p[0] - entry))
            if abs(ps2[0][0] - entry) < 0x4000:
                out[r] = ps2[0][1]; continue
        out[r] = collections.Counter(v for _p, v in ps).most_common(1)[0][0]
    return out


def scan(dol, log=lambda *a: None):
    from elfimg import Image
    from funcs import Analysis
    a = Analysis(Image(dol), log=lambda *x: None)
    funcs = sorted(a.find_functions())
    starts = [s for s, _e in funcs]
    from funcs import branch_target
    labels = set(a.jt_targets)
    for pc, w in a.words.items():
        t, k = branch_target(w, pc)
        if t is not None and k in ('b', 'bc'):
            labels.add(t)
    rd = reader(dol)
    img = a.img
    entry = getattr(img, 'entry', None)
    inits = set()
    if entry is not None:
        for q in range(entry, entry + 0x200, 4):
            t, k = branch_target(a.words.get(q, 0), q)
            if k == 'bl':
                inits.add(t)
    sda = sda_bases(a.words, entry, inits)
    lis = {}
    consts = collections.defaultdict(list)
    for pc in sorted(a.words):
        w = a.words[pc]; op = w >> 26
        if op == 15:
            lis[(w >> 21) & 31] = (pc, (w & 0xFFFF) << 16)
            continue
        if op not in (48, 50):
            continue
        ra = (w >> 16) & 31; d = ((w & 0xFFFF) ^ 0x8000) - 0x8000
        if ra in sda:
            base = sda[ra]
        elif ra in lis and 0 < pc - lis[ra][0] <= 64:
            base = lis[ra][1]
        else:
            continue
        x = (base + d) & 0xFFFFFFFF
        v0 = rd(x)
        if v0 is None:
            continue
        if op == 48:
            v = struct.unpack('>f', struct.pack('>I', v0))[0]
        else:
            v1 = rd(x + 4)
            if v1 is None:
                continue
            v = struct.unpack('>d', struct.pack('>II', v0, v1))[0]
        n = aspect_name(v)
        if not n:
            continue
        i = bisect.bisect_right(starts, pc) - 1
        fn = funcs[i][0] if i >= 0 and funcs[i][0] <= pc < funcs[i][1] else None
        consts[(x, 'double' if op == 50 else 'float', n, round(v, 6))].append(
            {'pc': f'{pc:08x}', 'fpr': (w >> 21) & 31, 'routine': f'{fn:08x}' if fn is not None else None,
             'hook_at': f'{pc + 4:08x}', 'hook_ok': (pc + 4) not in labels})
    out = [{'addr': f'{x:08x}', 'type': t, 'aspect': n, 'value': v, 'sites': s, 'routines': len({q['routine'] for q in s})}
           for (x, t, n, v), s in consts.items()]
    out.sort(key=lambda c: (-len(c['sites']), c['addr']))
    return {'program': os.path.basename(dol), 'sda': {str(k): f'{v:08x}' for k, v in sda.items()}, 'constants': out}


def parse_census(text):
    ""
    import re
    lines = [l for l in text.splitlines() if l.startswith('[ws] 3D views:')]
    if not lines:
        return []
    return [(float(a), float(f), int(n)) for a, f, n in
            re.findall(r'aspect ([\d.]+) \([0-9a-f]{8}\) ([\d.]+) deg x(\d+);', lines[-1])]


def census(game, text, gd=None):
    ""
    r = load(game, gd) or {'game': game, 'constants': [], 'proven': {}}
    views = parse_census(text)
    if not views:
        return r, []
    r['measured'] = [{'aspect': a, 'fov': f, 'draws': n} for a, f, n in views]
    main = [a for a, _f, _n in views if aspect_name(a)]
    for c in r.get('constants', []):
        c['camera'] = any(abs(c['value'] - a) < TOL for a in main)
    json.dump(r, open(os.path.join(gd or gdir(game), RESULT), 'w', encoding='utf-8'), indent=1)
    return r, views


def parse_try(text):
    ""
    import re
    lines = [l for l in text.splitlines() if l.startswith('[ws] try places:')]
    return {a: int(n) for a, n in re.findall(r' ([0-9a-f]{8}) x(\d+)', lines[-1])} if lines else {}


def verdict(c, base_views, views, calls, frames, rc):
    ""
    places = [q['hook_at'] for q in c['sites'] if q.get('hook_ok')]
    n = sum(calls.get(p, 0) for p in places)
    if not frames:
        return 'breaks', f'the run drew nothing (exit {rc})'
    if not n:
        return 'not reached', 'its places never ran in this run'
    want = c['value'] * 4 / 3
    top = [a for a, _f, k in views if k > 0]
    if any(abs(a - want) < 2e-3 for a in top[:3]) and not any(abs(a - want) < 2e-3 for a, _f, _k in base_views):
        return 'helps', f'the game\'s own 3D view became {want:.4f} ({n} call(s) of its places)'
    return 'no effect', f'{n} call(s) of its places, the 3D view stayed ' + (', '.join(f'{a:.4f}' for a in top[:3]) or 'none')


def import_root(game):
    ""
    L = json.load(open(os.path.join(gdir(game), 'launch.json'), encoding='utf-8'))
    p = L['args'][0].replace('\\', '/')
    for k in ('/sys/', '/files/'):
        if k in p:
            return p[:p.index(k)]
    return os.path.dirname(os.path.dirname(p))


def reconvert(game, tries, log=print):
    import subprocess
    env = dict(os.environ)
    if tries:
        env['SENTINEL_WS_TRY'] = '1'
    else:
        env.pop('SENTINEL_WS_TRY', None)
    r = subprocess.run([sys.executable, os.path.join(TOOLS, 'gcport.py'), 'port', import_root(game), '--target', 'linux', '--name', game],
                       env=env, capture_output=True, text=True, errors='replace')
    tl = [l for l in r.stdout.splitlines() if 'try place' in l]
    log(f'opwide: {game}: converted {"with try hooks" if tries else "back (no try hooks)"} (exit {r.returncode}){" - " + tl[0].strip() if tl else ""}')
    return r.returncode == 0


def play(game, secs, state=None, ws_try='', log=print):
    ""
    import re, shutil, subprocess, tempfile
    gd = gdir(game)
    L = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
    d = tempfile.mkdtemp(prefix='opwide_')
    try:
        for f in os.listdir(L['cwd']):
            if f not in ('movies', 'clips', 'streams.txt', 'obj', 'src', 'recordings', 'states', 'movieplayers.txt', 'discovery.json'):
                os.symlink(os.path.join(L['cwd'], f), os.path.join(d, f))
        env = {k: v for k, v in os.environ.items() if k not in ('REC', 'REPLAY', 'PAD_SCRIPT', 'CODES_FILE', 'SHOTS_DIR', 'SOUND_TEST', 'WS_ASPECT', 'STATE_LOAD')}
        env.update(NOTRACE='1', NODVDTRACE='1', SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', HOSTAUDIO_SIM=os.devnull, GPU='1',
                   WIDESCREEN='1', WS_TRY=ws_try, REWIND='0', LEARN='0', AUTOSAVE='0', AUTO_RECORD='0', MOVIE_CAPTURE='0',
                   HIDDENWINDOW='1', VOLUME='0', RUN_SECONDS=str(secs), MEMCARD_A=os.path.join(d, 'card.raw'))
        if state:
            env['STATE_LOAD'] = os.path.abspath(state)
        else:
            try:
                dc = json.load(open(os.path.join(ROOT, 'config', f'{game}.deep.json'), encoding='utf-8'))
            except (OSError, ValueError):
                dc = {}
            env.update(dc.get('env', {}))
            if dc.get('card_file'):
                import deeprun
                deeprun.card_copy(os.path.join(ROOT, dc['card_file']), env['MEMCARD_A'])
        p = subprocess.run([L['exe']] + L['args'], cwd=d, env=env, capture_output=True, text=True, errors='replace', timeout=secs + 300)
        t = p.stderr
        m = re.search(r'^\[render\] frames=(\d+) triangles=(\d+)', t, re.M)
        return parse_census(t), parse_try(t), (int(m.group(2)) if m else 0), p.returncode, t
    finally:
        shutil.rmtree(d, ignore_errors=True)


def prove(game, secs=120, state=None, only=None, keep=False, log=print):
    r = load(game)
    if not r:
        prog = program(game)
        r = save(game, scan(prog))
    cands = [c for c in r['constants'] if c['type'] == 'float' and any(q.get('hook_ok') for q in c['sites'])
             and (not only or c['addr'] in only)]
    if not cands:
        log(f'opwide: {game}: no candidate to prove'); return r
    if not reconvert(game, True, log):
        return r
    try:
        bv, bc, bf, brc, bt = play(game, secs, state, '', log)
        census(game, bt)
        log(f'opwide: {game}: without try hooks on: 3D views ' + (', '.join(f'{a:.4f}' for a, _f, _n in bv) or 'none')
            + f'; {sum(1 for v in bc.values() if v)} of {len(bc)} place(s) ran')
        r = load(game)
        for c in cands:
            places = [q['hook_at'] for q in c['sites'] if q.get('hook_ok')]
            v, cl, fr, rc, _t = play(game, secs, state, ','.join(places), log)
            vd, why = verdict(c, bv, v, cl, fr, rc)
            log(f'  {c["addr"]} {c["aspect"]:12} {vd:11} {why}')
            if vd != 'not reached':
                r.setdefault('proven', {})[c['addr']] = {'verdict': vd, 'why': why, 'places': places,
                                                         'when': time.strftime('%Y-%m-%d %H:%M'), 'scene': 'state ' + os.path.basename(state) if state else 'deep run'}
        json.dump(r, open(os.path.join(gdir(game), RESULT), 'w', encoding='utf-8'), indent=1)
    finally:
        if not keep:
            reconvert(game, False, log)
    return r


def program(game):
    import ghidraswitch
    return ghidraswitch.program(game)


def load(game, gd=None):
    try:
        return json.load(open(os.path.join(gd or gdir(game), RESULT), encoding='utf-8'))
    except (OSError, ValueError):
        return None


def save(game, res, gd=None):
    old = load(game, gd) or {}
    proven = old.get('proven', {})
    res.update({'game': game, 'when': time.strftime('%Y-%m-%d %H:%M'), 'proven': proven})
    json.dump(res, open(os.path.join(gd or gdir(game), RESULT), 'w', encoding='utf-8'), indent=1)
    return res


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'scan' and len(a) >= 2:
        dol = a[a.index('--dol') + 1] if '--dol' in a else program(a[1])
        if not dol or not os.path.exists(dol):
            print(f'opwide: {a[1]}: no program found'); return 1
        r = save(a[1], scan(dol))
        n = sum(len(c['sites']) for c in r['constants'])
        print(f'opwide: {a[1]}: {len(r["constants"])} screen-shape constant(s) loaded in {n} place(s) '
              f'(small-data bases {r["sda"] or "not found"})')
        for c in r['constants'][:12]:
            print(f'  {c["addr"]} {c["aspect"]:16} {c["type"]:6} {len(c["sites"])} load(s) in {c["routines"]} routine(s)')
        return 0
    if a[0] == 'prove' and len(a) >= 2:
        opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
        prove(a[1], int(opt('--secs', 120)), opt('--state'), (opt('--only') or '').split(',') if opt('--only') else None, '--keep' in a)
        return 0
    if a[0] == 'census' and len(a) == 3:
        r, views = census(a[1], open(a[2], encoding='utf-8', errors='replace').read())
        if not views:
            print(f'opwide: {a[1]}: no "[ws] 3D views" line in {a[2]} (a run of this Sentinel that drew 3D)'); return 1
        print(f'opwide: {a[1]}: 3D views ' + ', '.join(f'{x:.4f} at {f:.0f} deg ({n} draws)' for x, f, n in views))
        cam = [c['addr'] for c in r.get('constants', []) if c.get('camera')]
        print(f'  candidates with the camera\'s shape: {", ".join(cam) if cam else "none - the shape is worked out while running (look for it in the camera set-up)"}')
        return 0
    if a[0] == 'show' and len(a) == 2:
        r = load(a[1])
        if not r:
            print(f'opwide: {a[1]}: not scanned yet'); return 1
        for c in r['constants']:
            pv = r.get('proven', {}).get(c['addr'])
            print(f'  {c["addr"]} {c["aspect"]:16} {len(c["sites"])} load(s)' + ('  camera shape' if c.get('camera') else '')
                  + (f'  -> {pv.get("verdict")}' if pv else ''))
        return 0
    sys.stderr.write('opwide: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
