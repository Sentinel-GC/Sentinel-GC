#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all --bad --build --card --card-from --channel --context --every --fields --game --games --json --n --no-anchor --no-random --only --out --pad --rec --seed --start --why env: -"""
























































































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import bisect, collections, difflib, json, os, re, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = ['dvd', 'mail>', 'mail<', 'dsp?', 'axlist', 'aram', 'ai', 'aiblk', 'voice', 'pad', 'int', 'card', 'xfb', 'gfx', 'padlate']
DOLPHIN_GFX = '/home/user/dolphin-emu/dolphin/build/Binaries/dolphin-emu-nogui'
KNOWN = os.path.join(ROOT, 'config', 'blackbox_known.json')
VERDICTS = os.path.join(ROOT, 'config', 'blackbox_verdicts.json')
REORDER_WINDOW = 8
HANG_SECS = 120
GC_EPOCH = 946684800


def key(kind, v):
    ""



    if kind == 'ai':
        return v[1:2]
    if kind == 'aram':
        return (v[0], v[2], v[3])
    if kind == 'aiblk':
        return (1 if len(v) > 1 and v[1] > 4 else 0,)
    if kind == 'axlist':
        return v[:1]
    if kind == 'xfb':
        return v[1:3]
    if kind == 'dsp?':
        return (v[0], v[1] & (0x02A8 if v[0] == 0x500A else 0xFFFF))
    if kind == 'voice':
        return v[:2]
    return v


def load(path, known=None, side=None):
    ""
    out, field = {k: [] for k in KINDS}, 0
    drops = [r for r in (known or []) if r.get('side') in (None, side)]
    used, untils, skipped = collections.Counter(), {}, collections.Counter()
    for line in open(path, errors='replace'):
        p = line.split()
        if not p or p[0].startswith('#'):
            continue
        if p[0] == 'vi':
            field = int(p[1], 16); continue
        if p[0] not in out:
            continue
        who = next((int(x[1:], 16) for x in p[1:] if x.startswith('@')), None)
        try:
            v = tuple(int(x, 16) for x in p[1:] if not x.startswith('@'))
        except ValueError:
            continue
        txt = ' '.join(f'{x:x}' for x in v)
        if any(r['kind'] == p[0] and r.get('until') and not untils.get(i) for i, r in enumerate(drops)):
            hold = False
            for i, r in enumerate(drops):
                if r['kind'] == p[0] and r.get('until') and not untils.get(i):
                    if txt.startswith(r['until']) or len(out[p[0]]) + skipped[p[0]] > r.get('within', 400):
                        untils[i] = True
                    else:
                        hold = True
            if hold:
                skipped[p[0]] += 1
                continue
        hit = None
        for i, r in enumerate(drops):
            if r['kind'] == p[0] and r.get('value') is not None and txt.startswith(r['value']) and (not r.get('first_only') or not used[i]) \
                    and len(out[p[0]]) <= r.get('within', 1 << 30):
                hit = i; break
        if hit is not None:
            used[hit] += 1
            continue
        out[p[0]].append((field, key(p[0], v), v, who))
    return out


def walk(va, vb, window=REORDER_WINDOW):
    ""



    i = j = 0
    reorders, extras, agree = [], [], None
    while i < len(va) and j < len(vb):
        if va[i] == vb[j]:
            i += 1; j += 1; continue
        if agree is None:
            agree = i
        for k in range(2, window + 1):
            if i + k <= len(va) and j + k <= len(vb) and collections.Counter(va[i:i + k]) == collections.Counter(vb[j:j + k]):
                reorders.append((i, j, k)); i += k; j += k; break
        else:
            ea = next((d for d in range(1, window + 1) if i + d < len(va) and va[i + d] == vb[j]), None)
            eb = next((d for d in range(1, window + 1) if j + d < len(vb) and va[i] == vb[j + d]), None)
            if ea is not None and (eb is None or ea <= eb):
                extras.append(('sentinel', i, ea)); i += ea
            elif eb is not None:
                extras.append(('dolphin', j, eb)); j += eb
            else:
                return (agree if agree is not None else i), reorders, extras, (i, j)
    return (agree if agree is not None else min(len(va), len(vb))), reorders, extras, None


def stream_diff(a, b, context=3, names=None, label=None):
    ""

    va, vb = [x[1] for x in a], [x[1] for x in b]
    n = min(len(va), len(vb))
    agree, reorders, extras, real = walk(va, vb)
    sm = difflib.SequenceMatcher(None, va, vb, autojunk=False) if max(len(va), len(vb)) < 15000 else None
    same = sum(m.size for m in sm.get_matching_blocks()) if sm else None
    r = {'sentinel': len(va), 'dolphin': len(vb), 'agree_from_start': agree, 'reorders': len(reorders), 'extras': len(extras),
         'matching': same, 'match_share': round(same / max(1, n), 4) if same is not None else None}
    if real is not None:
        ia, ib = real
        lo_a, lo_b = max(0, ia - context), max(0, ib - context)
        fmt = lambda e: ' '.join(f'{x:x}' for x in e[2]) + (f'  @{e[3]:x}' + (f' {names(e[3])}' if names and names(e[3]) else '')
                                                          if e[3] is not None else '') + (f'  [{label(e[2])}]' if label and label(e[2]) else '')
        r['first'] = {'index': ia, 'dolphin_index': ib, 'sentinel_field': a[ia][0] if ia < len(a) else None,
                      'dolphin_field': b[ib][0] if ib < len(b) else None,
                      'sentinel': [fmt(e) for e in a[lo_a:ia + context + 1]], 'dolphin': [fmt(e) for e in b[lo_b:ib + context + 1]],
                      'from': lo_a, 'dolphin_from': lo_b}



    fa, fb = firsts(va), firsts(vb)
    m = min(len(fa), len(fb))
    fd = next((i for i in range(m) if fa[i][1] != fb[i][1]), None)
    if real is None:
        r['verdict'] = ('same' if len(va) == len(vb) else 'timing') if not extras and not reorders else \
                       ('reordered' if not extras and len(va) == len(vb) else 'timing')
    elif fd is None:
        r['verdict'] = 'timing'
    else:
        r['verdict'] = 'differ'
    r['new_values'] = {'sentinel': len(fa), 'dolphin': len(fb), 'agree': fd if fd is not None else m}
    if fd is not None or len(fa) != len(fb):
        i = fd if fd is not None else m
        show_v = lambda L, k: ' '.join(f'{x:x}' for x in L[k][1]) if k < len(L) else '-'
        lab = lambda L, k: f'  [{label(L[k][1])}]' if label and k < len(L) and label(L[k][1]) else ''
        r['first_new_value_difference'] = {'n': i, 'sentinel': show_v(fa, i) + lab(fa, i), 'dolphin': show_v(fb, i) + lab(fb, i),
                                           'sentinel_field': a[fa[i][0]][0] if i < len(fa) else None,
                                           'dolphin_field': b[fb[i][0]][0] if i < len(fb) else None}
    if reorders:
        r['first_reorder'] = {'index': reorders[0][0], 'size': reorders[0][2], 'field': a[reorders[0][0]][0]}
    return r


def disc_moved(a, b, n=60):
    ""

    pairs = list(zip(a[:n], b[:n]))
    if len(pairs) < 5:
        return False
    moved = sum(1 for x, y in pairs if x[2][1:3] == y[2][1:3] and x[2][0] != y[2][0])
    return moved >= 0.6 * len(pairs)


def disc_areas(a, b):
    ""

    def cover(ev):
        out = set()
        for e in ev:
            off, n = e[2][0], e[2][1]
            out.update(range(off >> 10, (off + max(1, n) + 1023) >> 10))
        return out
    ca, cb = cover(a), cover(b)
    ha = {(e[2][0], e[2][1]): e[2][2] for e in a}
    mism = [f'{o:x}+{n:x}' for e in b for (o, n) in [(e[2][0], e[2][1])] if (o, n) in ha and ha[(o, n)] != e[2][2]]
    return {'only_sentinel_kb': len(ca - cb), 'only_dolphin_kb': len(cb - ca), 'both_kb': len(ca & cb),
            'data_mismatch': len(mism), 'data_mismatch_at': mism[:5]}


def firsts(vals):
    ""
    seen, out = set(), []
    for i, v in enumerate(vals):
        if v not in seen:
            seen.add(v); out.append((i, v))
    return out


def namer(game):
    ""

    pts = {}
    for suf in ('sdk.names', 'decomp.names'):
        p = os.path.join(ROOT, 'config', f'{game}.{suf}') if game else ''
        if game and os.path.exists(p):
            for line in open(p, errors='replace'):
                s = line.split('#')[0].split()
                if len(s) >= 2:
                    try:
                        pts[int(s[0], 16)] = s[1]
                    except ValueError:
                        pass
    ks = sorted(pts)

    def name(a):
        i = bisect.bisect_right(ks, a) - 1
        return f'{pts[ks[i]]}+{a - ks[i]:x}' if i >= 0 and a - ks[i] < 0x1000 else None
    return name


def disc_dir(game):
    ""


    L = _launch(game)
    v = L['args'][1] if len(L['args']) > 1 else ''
    return v if v and os.path.exists(os.path.join(v, 'fst.bin')) else os.path.dirname(os.path.dirname(L['args'][0]))


def disc_labeler(game):
    ""
    try:
        imp = disc_dir(game)
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    fs = sorted((o, o + n, p) for p, o, n in fst_ranges(imp))
    if not fs:
        return None
    starts = [x[0] for x in fs]

    def label(v):
        i = bisect.bisect_right(starts, v[0]) - 1
        return fs[i][2] if i >= 0 and v[0] < fs[i][1] else None
    return label


def known_rules(game):
    k = json.load(open(KNOWN)) if os.path.exists(KNOWN) else {}
    return [r for r in k.get('rules', []) if r.get('game') in (None, '*', game)]


def compare(sp, dp, only=None, context=3, game=None, sides=('sentinel', 'dolphin')):
    rules = known_rules(game)
    A, B = load(sp, rules, sides[0]), load(dp, rules, sides[1])
    nm = namer(game)
    dl = disc_labeler(game)
    moved = disc_moved(A['dvd'], B['dvd'])
    if moved:
        for X in (A, B):
            X['dvd'] = [(e[0], e[2][1:3], e[2], e[3]) for e in X['dvd']]
    out = {k: stream_diff(A[k], B[k], context, nm, dl if k == 'dvd' and not moved else None)
           for k in KINDS if (not only or k in only) and (A[k] or B[k])}
    if moved and 'dvd' in out:
        out['dvd']['disc_layout_differs'] = True
    if 'dvd' in out and not moved:
        out['dvd'].update(disc_areas(A['dvd'], B['dvd']))
        v = out['dvd']
        if v['data_mismatch']:
            v['verdict'] = 'differ'
        elif v['verdict'] == 'differ' and not (v['only_sentinel_kb'] and v['only_dolphin_kb']):
            v['verdict'] = 'reordered' if not v['only_sentinel_kb'] and not v['only_dolphin_kb'] else 'timing'


    for k in ('axlist', 'aiblk'):
        if k in out:
            col = 1 if k == 'axlist' else 0
            out[k]['contents_same'] = sum(1 for x, y in zip(A[k], B[k]) if len(x[2]) > col and x[2][col:col + 1] == y[2][col:col + 1])
    out['_who'] = who_summary(A, B, nm)
    return out


def who_summary(A, B, nm):
    ""
    r = {}
    for k in ('mail>', 'aram'):
        ca = collections.Counter(e[3] for e in A[k] if e[3] is not None)
        cb = collections.Counter(e[3] for e in B[k] if e[3] is not None)
        if not ca and not cb:
            continue
        only_s = [f'{a:x} {nm(a) or ""}'.strip() for a in ca if a not in cb][:8]
        only_d = [f'{a:x} {nm(a) or ""}'.strip() for a in cb if a not in ca][:8]
        r[k] = {'callers_sentinel': len(ca), 'callers_dolphin': len(cb), 'only_sentinel': only_s, 'only_dolphin': only_d}
    return r


def last_field(path):
    ""
    f = 0
    try:
        with open(path, 'rb') as fh:
            fh.seek(max(0, os.path.getsize(path) - 65536))
            for line in fh.read().decode('latin-1').splitlines():
                if line.startswith('vi '):
                    try:
                        f = int(line[3:], 16)
                    except ValueError:
                        pass
    except OSError:
        pass
    return f



BUTTONS = {'A': 0x100, 'B': 0x200, 'X': 0x400, 'Y': 0x800, 'START': 0x1000, 'Z': 0x10, 'L': 0x40, 'R': 0x20,
           'DU': 0x8, 'DD': 0x4, 'DL': 0x1, 'DR': 0x2}


def parse_script(s):
    ""

    steps, anchors, cur = [], [], -1

    def step(tok):
        f, _, btn = tok.partition(':')
        try:
            field = int(f, 0)
        except ValueError:
            field = 0
        b, sx, sy, trig = 0, 0x80, 0x80, 0
        for x in (btn.split('+') if btn else []):
            if x in BUTTONS:
                b |= BUTTONS[x]
            elif x == 'SU':
                sy = 0xFF
            elif x == 'SD':
                sy = 0
            elif x == 'SL':
                sx = 0
            elif x == 'SR':
                sx = 0xFF
            elif x == 'LA':
                trig |= 0xFF << 8; b |= BUTTONS['L']
            elif x == 'RA':
                trig |= 0xFF; b |= BUTTONS['R']
        if len(steps) < 4096:
            steps.append((field, cur, (b | 0x80) << 16 | sx << 8 | sy, 0x80800000 | trig))
    for tok in [t for t in (s or '').split(',') if t]:
        if tok.startswith('@'):
            if len(anchors) < 16:
                anchors.append(tok[1:]); cur = len(anchors) - 1
            continue
        import re
        m = re.fullmatch(r'(\d+)-(\d+)/(\d+)\+(\d+):(\S+)', tok)
        if m and int(m[3]) > 0 and int(m[4]) < int(m[3]):
            for f in range(int(m[1]), int(m[2]), int(m[3])):
                step(f'{f}:{m[5]}'); step(f'{f + int(m[4])}:')
            continue
        step(tok)
    return steps, anchors


def fst_ranges(imp):
    ""
    p = os.path.join(imp, 'sys', 'fst.bin')
    if not os.path.exists(p):
        p = os.path.join(imp, 'fst.bin')
    if not os.path.exists(p):
        return []
    b = open(p, 'rb').read()
    n = int.from_bytes(b[8:12], 'big')
    out, stack = [], [(n, '')]
    for i in range(1, n):
        while stack and i >= stack[-1][0]:
            stack.pop()
        w0, w1, w2 = (int.from_bytes(b[i * 12 + k:i * 12 + k + 4], 'big') for k in (0, 4, 8))
        end = b.index(b'\0', n * 12 + (w0 & 0xFFFFFF))
        name = b[n * 12 + (w0 & 0xFFFFFF):end].decode('latin-1')
        path = (stack[-1][1] + '/' if stack and stack[-1][1] else '') + name
        if w0 >> 24:
            stack.append((w2, path))
        else:
            out.append((path, w1, w2))
    return out


def padfile(script, imp, out):
    ""


    steps, anchors = parse_script(script)
    files = fst_ranges(imp) if anchors else []
    missing = []
    with open(out, 'w') as f:
        for i, a in enumerate(anchors):
            hit = [(o, o + max(1, s)) for p, o, s in files if a in p]
            missing += [] if hit else [a]
            for lo, hi in hit:
                f.write(f'A {i} {lo:x} {hi:x}\n')
        for fld, a, hi, lo in steps:
            f.write(f'S {fld} {a} {hi:x} {lo:x}\n')
    return len(steps), len(anchors), missing


def _launch(game):
    return json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))


def _cmds(game, fields, out, pad=None, card=False, rec=None, pins=()):
    ""

    L = _launch(game)
    if os.environ.get('BLACKBOX_DISC'):
        dd = os.environ['BLACKBOX_DISC']
        L = dict(L, args=[os.path.join(dd, 'sys', 'main.dol'), L['args'][1], os.path.join(dd, 'files')] + list(L['args'][3:]))
    sp, dp = os.path.join(out, f'{game}.sentinel.bb'), os.path.join(out, f'{game}.dolphin.bb')
    dol = L['args'][0]
    pf = os.path.join(out, 'padscript.txt')
    u = tempfile.mkdtemp(prefix='blackbox_dolphin_')
    senv = dict(os.environ, BLACKBOX=sp, BLACKBOX_FIELDS=str(fields), BLACKBOX_EXIT='1', NOTRACE='1', NODVDTRACE='1',
                SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    for k in ('PAD_SCRIPT', 'REPLAY', 'REC', 'BLACKBOX_PINS'):
        senv.pop(k, None)
    if pad:
        senv['PAD_SCRIPT'] = pad
    if pins:
        senv['BLACKBOX_PINS'] = ','.join(f'{a:x}' for a in pins)
    dargs = ['-C', 'Dolphin.Interface.UsePanicHandlers=False', '-C', 'Dolphin.Core.WiimoteContinuousScanning=False',
             '-C', 'Dolphin.Core.EnableCustomRTC=True', '-C', f'Dolphin.Core.CustomRTCValue={GC_EPOCH}',
             '-C', 'Dolphin.Core.FastDiscSpeed=True']
    if card or rec:
        dbase = os.path.join(out, 'dolphin_cardA.raw')
        dcard = dolphin_card_file(dbase, disc_region(dol))
        for x in (dbase, dcard):
            if os.path.exists(x):
                os.remove(x)
        senv['MEMCARD_A'] = os.path.join(out, 'sentinel_cardA.raw')
        if os.path.exists(senv['MEMCARD_A']):
            os.remove(senv['MEMCARD_A'])
        if rec and os.path.exists(rec + '.cardA'):
            shutil.copyfile(rec + '.cardA', dcard); shutil.copyfile(rec + '.cardA', senv['MEMCARD_A'])
        dargs += ['-C', 'Dolphin.Core.SlotA=1', '-C', f'Dolphin.Core.MemcardAPath={dbase}',
                  '-C', 'Dolphin.Core.MemoryCardSize=2']
    else:
        senv['NOMEMCARD'] = '1'
        dargs += ['-C', 'Dolphin.Core.SlotA=255']
    scmd = [L['exe']] + L['args']
    dcmd = [DOLPHIN_GFX, '-u', u, '-p', 'headless', '-v', 'Null'] + dolphin_game_args(game) + dargs + ['-e', dol]
    denv = dict(os.environ, DOLPHIN_BLACKBOX=dp, BLACKBOX_FIELDS=str(fields), BLACKBOX_EXIT='1', DOLPHIN_PADSCRIPT=pf)
    return L, sp, dp, scmd, senv, dcmd, denv, u


def dolphin_game_args(game):
    ""




    try:
        import dolphinini
        gid, rev = dolphinini.game_id(game)
        st = dolphinini.parse(gid, rev)['settings']
    except Exception:
        return []
    out = []
    for (sec, key), val in sorted(st.items()):
        if sec == 'Core' and re.fullmatch(r'\w+', key) and re.fullmatch(r'[\w.\-]+', val):
            out += ['-C', f'Dolphin.Core.{key}={val}']
    return out


def dolphin_inputs(game, sp, out, pad, rec, anchored=True):
    ""

    imp = disc_dir(game)
    pf = os.path.join(out, 'padscript.txt')
    how = 'no buttons'
    if (pad or rec) and anchored:
        n = auto_anchor(sp, imp, pf, game)
        how = f'buttons tied to {n[1]} moments of the game ({n[0]} changes)'
    else:
        padfile(pad or '', imp, pf)
        how = 'buttons by field' if pad else how
    pins = pins_file(sp, os.path.join(out, 'pins.txt'))
    return pf, pins, how


def disc_region(dol):
    ""
    try:
        c = open(os.path.join(os.path.dirname(dol), 'boot.bin'), 'rb').read(4)[3:4]
    except OSError:
        return 'USA'
    return {b'P': 'EUR', b'J': 'JAP', b'D': 'EUR', b'F': 'EUR', b'S': 'EUR', b'I': 'EUR'}.get(c, 'USA')


def dolphin_card_file(base, region):
    ""



    d, n = os.path.split(base)
    stem, ext = os.path.splitext(n)
    return os.path.join(d, f'{stem}.{region}.251{ext}')


def record_both(game, fields=900, out=None, pad=None, card=False, rec=None, anchored=True, same_random=True,
                long=False, extra_senv=None, extra_denv=None, start=None, card_from=None, log=print):
    ""




    out = out or os.path.join(ROOT, 'games', game, 'blackbox')
    os.makedirs(out, exist_ok=True)
    codes = []
    if start:
        sr = start_recipe(game, start)
        pad = pad or sr.get('pad') or None
        codes = sr.get('codes', [])
        card_from = card_from or sr.get('card')
    if rec and not pad:
        import rec2pad
        pad = rec2pad.script(open(rec, 'rb').read()) or None
    seeds = (find_seeds(game) + extra_pins(game)) if same_random else []
    L, sp, dp, scmd, senv, dcmd, denv, u = _cmds(game, fields, out, pad, card or card_from, rec, seeds)
    if card_from:
        shutil.copyfile(card_from, senv['MEMCARD_A'])
        shutil.copyfile(card_from, dolphin_card_file(os.path.join(out, 'dolphin_cardA.raw'), disc_region(L['args'][0])))
    codefile = None
    if codes:
        codefile = codes_pinset(codes, fields, os.path.join(out, 'codes.txt'))
        senv['BLACKBOX_PINSET'] = codefile
    senv['BLACKBOX_AUDIO'] = os.path.join(out, f'{game}.sentinel.pcm')
    denv['DOLPHIN_BLACKBOX_AUDIO'] = os.path.join(out, f'{game}.dolphin.pcm')
    senv.update(extra_senv or {}); denv.update(extra_denv or {})
    meta = {'game': game, 'fields': fields, 'pad': pad or '', 'rec': rec or '', 'card': bool(card or rec or card_from),
            'sentinel': sp, 'dolphin': dp, 'started': time.strftime('%Y-%m-%d %H:%M'), 'long': long,
            'seeds': [f'{a:x}' for a in seeds], 'anchored': anchored, 'start': start or '', 'card_from': card_from or '',
            'codes': [f'{a:x}={v:x}/{z}' for a, v, z in codes]}
    json.dump(meta, open(os.path.join(out, 'run.json'), 'w'), indent=1)
    t0 = time.time()

    def go(cmd, env, cwd, secs, which, rec_path, logf):
        with open(logf, 'wb') as lf:
            p = subprocess.Popen(['nice', '-n', '10', 'timeout', '-s', 'KILL', str(secs)] + cmd, cwd=cwd, env=env,
                                 stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
            last, since, how = -1, time.time(), None
            while p.poll() is None:
                time.sleep(5 if not long else 15)
                f = last_field(rec_path)
                json.dump({'side': which, 'field': f, 'of': fields, 'seconds': int(time.time() - t0)},
                          open(os.path.join(out, 'progress.json'), 'w'))
                if long:
                    log(f'blackbox {game}: {which} field {f} of {fields}')
                if f != last:
                    last, since = f, time.time()
                elif time.time() - since > HANG_SECS and p.poll() is None:
                    how = f'no new field for {HANG_SECS} s (a hang)'
                if (f >= fields or how) and p.poll() is None:
                    time.sleep(2)
                    if p.poll() is None:
                        try:
                            os.killpg(p.pid, 9)
                        except OSError:
                            pass
            f = last_field(rec_path)
            if f < fields and not how:
                rc = p.returncode
                how = ('the run took longer than its time limit' if rc in (-9, 137) else f'the program ended (exit code {rc})')
            return {'field': f, 'how': how} if f < fields else None
    meta['sentinel_stop'] = go(scmd, senv, L.get('cwd'), max(120, fields // 4), 'Sentinel', sp, os.path.join(out, 'sentinel.log'))
    pf, pins, how = dolphin_inputs(game, sp, out, pad, rec, anchored)
    if codefile:
        pins2 = os.path.join(out, 'pins_all.txt')
        with open(pins2, 'w') as fo:
            fo.write(open(codefile).read() + (open(pins).read() if pins else ''))
        pins = pins2
    if pins:
        denv['DOLPHIN_PINS'] = pins
    meta['inputs'] = how + (f'; random state pinned at {len(seeds)} place(s)' if seeds and pins else '') + \
        (f'; start {start}' if start else '') + ('; card image ' + os.path.basename(card_from) if card_from else '')
    json.dump(meta, open(os.path.join(out, 'run.json'), 'w'), indent=1)
    meta['dolphin_stop'] = go(dcmd, denv, None, max(300, fields // 2) if long else max(150, fields // 5), 'Dolphin', dp,
                              os.path.join(out, 'dolphin.log'))
    json.dump(meta, open(os.path.join(out, 'run.json'), 'w'), indent=1)
    shutil.rmtree(u, ignore_errors=True)
    return meta


def run(game, fields=900, out=None, pad=None, card=False, rec=None, log=print, **kw):
    ""

    m = record_both(game, fields, out or tempfile.mkdtemp(prefix='blackbox_'), pad, card, rec, log=log, **kw)
    return m['sentinel'], m['dolphin']


def long_run(game, fields=36000, pad=None, card=False, rec=None, log=print, **kw):
    ""

    record_both(game, fields, None, pad, card, rec, long=True, log=log, **kw)
    return status(game, log=log)


ENGINES = [('MusyX', ('sal', 'snd', 'synth', 'hwInit')), ('JAudio', ('JAS', 'JAI', 'Jaudio', 'DSPSendCommands')),
           ('AX', ('AX', '__AX'))]


def sound_engine(A, nm=None):
    ""

    m = A.get('mail>') or []
    proto = 'BABE command lists' if any((e[2][0] >> 16) == 0xBABE for e in m) else ('another DSP protocol' if m else '')
    if not m:
        return 'no sound chip mail'
    lib = collections.Counter()
    for e in m:
        n = nm(e[3]) if nm and e[3] is not None else None
        for eng, pre in ENGINES:
            if n and n.startswith(pre):
                lib[eng] += 1
    return (f'{lib.most_common(1)[0][0]} ({proto})' if lib else proto)


def status(game, log=print):
    ""
    out = os.path.join(ROOT, 'games', game, 'blackbox')
    meta = json.load(open(os.path.join(out, 'run.json')))
    sp, dp = meta['sentinel'], meta['dolphin']
    upto = min(last_field(sp), last_field(dp))
    r = compare_upto(sp, dp, upto, game)
    rules = known_rules(game)
    A = load(sp, rules, 'sentinel')
    summ = {'game': game, 'when': time.strftime('%Y-%m-%d %H:%M'), 'fields_compared': upto, 'pad': meta.get('pad', ''),
            'card': meta.get('card', False), 'sound_engine': sound_engine(A, namer(game)),
            'streams': {k: {x: v[x] for x in ('verdict', 'sentinel', 'dolphin', 'agree_from_start', 'reorders', 'extras', 'match_share',
                                             'new_values', 'first_new_value_difference', 'contents_same', 'both_kb',
                                             'only_sentinel_kb', 'only_dolphin_kb', 'data_mismatch')
                            if x in v} | ({'first': {y: v['first'][y] for y in ('index', 'sentinel_field', 'dolphin_field')}}
                                          if v.get('first') else {})
                        for k, v in r.items() if not k.startswith('_')},
            'who': r.get('_who', {})}
    pl = summ['streams'].pop('padlate', None)
    summ['padlate'] = pl['dolphin'] if pl else 0
    summ['inputs'] = meta.get('inputs', '')
    summ['same'] = sorted(k for k, v in summ['streams'].items() if v.get('verdict') in ('same', 'reordered'))
    summ['timing'] = sorted(k for k, v in summ['streams'].items() if v.get('verdict') == 'timing')
    summ['differ'] = sorted(k for k, v in summ['streams'].items() if v.get('verdict') == 'differ')
    summ['framerate'] = framerate(sp, dp)
    stp = stop_lead(meta, sp, dp)
    if stp:
        summ['stop'] = stp
    summ['slow_side'] = [x for x in ('sentinel_stop', 'dolphin_stop') if 'time limit' in ((meta.get(x) or {}).get('how') or '')]
    dv = summ['streams'].get('dvd') or {}
    if dv.get('sentinel', 0) > 20 and dv.get('dolphin', 0) == 0:
        summ['invalid'] = 'Dolphin read nothing from the disc - its side did not really run the game; nothing compared'
        summ['same'], summ['timing'], summ['differ'] = [], [], []
    json.dump(summ, open(os.path.join(ROOT, 'games', game, 'blackbox.json'), 'w'), indent=1)
    try:
        learn(game)
    except (OSError, ValueError, KeyError):
        pass
    if summ.get('invalid'):
        log(f"blackbox {game}: NOT COMPARED - {summ['invalid']}")
    if summ.get('stop'):
        log(f"blackbox {game}: {summ['stop']['side']} STOPPED at field {summ['stop']['field']} - {summ['stop']['how']}")
    log(f'blackbox {game}: {upto} fields compared; the same: {", ".join(summ["same"]) or "-"}; timing only: {", ".join(summ["timing"]) or "-"}; '
        f'differ: {", ".join(summ["differ"]) or "-"}')
    return summ


def compare_upto(sp, dp, upto, game, only=None):
    ""
    d = tempfile.mkdtemp(prefix='blackbox_cut_')
    try:
        cut = []
        for p in (sp, dp):
            q = os.path.join(d, os.path.basename(p))
            with open(p, errors='replace') as fi, open(q, 'w') as fo:
                for line in fi:
                    if line.startswith('vi ') and int(line[3:].strip() or '0', 16) > upto:
                        break
                    fo.write(line)
            cut.append(q)
        return compare(cut[0], cut[1], only=only, game=game)
    finally:
        shutil.rmtree(d, ignore_errors=True)



def first_reads(path, label):
    ""
    seen, out, field = set(), [], 0
    for line in open(path, errors='replace'):
        if line.startswith('vi '):
            field = int(line[3:], 16)
        elif line.startswith('dvd '):
            p = line.split()
            f = label((int(p[1], 16),))
            if f and f not in seen:
                seen.add(f); out.append((field, f))
    return out


SOUND_GAP = 120
SOUND_RARE = 3


def sound_moments(path, taken=()):
    ""







    starts, field = [], 0
    for line in open(path, errors='replace'):
        if line.startswith('vi '):
            field = int(line[3:], 16)
        elif line.startswith('voice '):
            p = line.split()
            if len(p) >= 3:
                starts.append((field, int(p[2], 16)))
    total = {}
    for _, a in starts:
        total[a] = total.get(a, 0) + 1
    seen, out = {}, []
    taken = sorted(taken)
    last = -SOUND_GAP
    for f, a in starts:
        seen[a] = seen.get(a, 0) + 1
        k = bisect.bisect_right(taken, f) - 1
        prev = max(last, taken[k] if k >= 0 else -SOUND_GAP)
        if total[a] <= SOUND_RARE and f - prev >= SOUND_GAP:
            out.append((f, ('voice', a, seen[a])))
            last = f
    return out


def pad_changes(path):
    ""
    out, field = [], 0
    for line in open(path, errors='replace'):
        if line.startswith('vi '):
            field = int(line[3:], 16)
        elif line.startswith('pad '):
            p = line.split()
            if len(p) >= 4:
                out.append((field, int(p[2], 16), int(p[3], 16)))
    return out


def auto_anchor(sp, imp, out, game=None):
    ""




    files = {p: (o, o + max(1, n)) for p, o, n in fst_ranges(imp)}
    starts = sorted((o, o + max(1, n), p) for p, o, n in fst_ranges(imp))
    so = [x[0] for x in starts]

    def label(v):
        i = bisect.bisect_right(so, v[0]) - 1
        return starts[i][2] if i >= 0 and v[0] < starts[i][1] else None
    moments = first_reads(sp, label) if starts else []
    moments = sorted(moments + sound_moments(sp, [m[0] for m in moments]), key=lambda m: m[0])
    mf = [m[0] for m in moments]
    used, lines, prev_f = {}, [], 0
    steps = pad_changes(sp)
    for f, hi, lo in steps:
        k = bisect.bisect_right(mf, f) - 1
        if k < 0:
            lines.append(f'S {f} -1 {hi:x} {lo:x}'); continue
        mfield, path = moments[k]
        if path not in used:
            used[path] = len(used)
            if isinstance(path, tuple):
                lines.append(f'V {used[path]} {path[1]:x} {path[2]}')
            else:
                a, b = files[path]
                lines.append(f'A {used[path]} {a:x} {b:x}')
            lines.append(f'W {used[path]} {mfield - prev_f}')
            prev_f = mfield
        lines.append(f'S {f - mfield} {used[path]} {hi:x} {lo:x}')
    with open(out, 'w') as fo:
        fo.write('\n'.join(lines) + '\n')
    return len(steps), len(used)



LCG = {0x41C64E6D: 'C library rand (1103515245)', 0x343FD: 'MS rand (214013)', 0x10DCD: '69069', 0x19660D: '1664525',
       0x5D588B65: '1566083941 (Mersenne seed)', 0x6C078965: '1812433253 (Mersenne seed)'}


def dol_text(path):
    ""
    import struct
    d = open(path, 'rb').read()
    if d[:4] == b'\x7fELF':
        return {}, None
    off, ad, sz = (struct.unpack('>18I', d[i:i + 72]) for i in (0, 72, 144))
    words = {}
    for k in range(7):
        if sz[k]:
            for i in range(0, sz[k] - 3, 4):
                words[ad[k] + i] = int.from_bytes(d[off[k] + i:off[k] + i + 4], 'big')
    return words, struct.unpack('>I', d[0xE0:0xE4])[0]


def extra_pins(game):
    ""

    try:
        e = json.load(open(os.path.join(ROOT, 'config', 'blackbox_pins.json'))).get(game) or {}
        return [int(a, 16) for a in e.get('pins', [])]
    except (OSError, ValueError, AttributeError):
        return []


def find_seeds(game, detail=False):
    ""


    try:
        words, entry = dol_text(_launch(game)['args'][0])
    except (OSError, KeyError, IndexError, ValueError):
        return []
    if not words:
        return []
    import opwide
    sda = opwide.sda_bases(words, entry)
    pcs = sorted(words)
    idx = {pc: i for i, pc in enumerate(pcs)}
    out = {}
    for pc in pcs:
        w = words[pc]
        if w >> 26 != 15 or (w >> 16) & 31:
            continue
        r = (w >> 21) & 31
        for q in pcs[idx[pc] + 1:idx[pc] + 4]:
            w2 = words[q]
            if w2 >> 26 in (24, 14) and (w2 >> 16) & 31 == r:
                lo = w2 & 0xFFFF
                v = (((w & 0xFFFF) << 16) + (lo if w2 >> 26 == 24 else ((lo ^ 0x8000) - 0x8000))) & 0xFFFFFFFF
                if v in LCG:
                    loads, stores, hi16 = set(), set(), {}
                    for z in pcs[max(0, idx[pc] - 16):idx[pc] + 20]:
                        x = words[z]
                        op, rd, ra, d16 = x >> 26, (x >> 21) & 31, (x >> 16) & 31, ((x & 0xFFFF) ^ 0x8000) - 0x8000
                        if op == 15 and ra == 0:
                            hi16[rd] = (x & 0xFFFF) << 16
                        if op in (32, 36):
                            base = sda.get(ra) if ra in (2, 13) else hi16.get(ra)
                            if base is not None:
                                (loads if op == 32 else stores).add((base + d16) & 0xFFFFFFFF)
                    for a in sorted(loads & stores):
                        if 0x80000000 <= a < 0x81800000:
                            out.setdefault(a, (a, LCG[v], pc))
                break
    for a, v in (((json.load(open(FACTS)) if os.path.exists(FACTS) else {}).get(game) or {}).get('random_state') or {}).items():
        if v.get('proven') and int(a, 16) not in out:
            out[int(a, 16)] = (int(a, 16), 'known (proven earlier)', 0)
    found = sorted(out.values())[:8]
    return found if detail else [x[0] for x in found]


def pins_file(sp, out):
    ""
    lines, field = [], 0
    for line in open(sp, errors='replace'):
        if line.startswith('vi '):
            field = int(line[3:], 16)
        elif line.startswith('pin '):
            p = line.split()
            if len(p) >= 3:
                lines.append(f'{field:x} {p[1]} {p[2]}')
    if not lines:
        return None
    open(out, 'w').write('\n'.join(lines) + '\n')
    return out



WHY_ORDER = ['dvd', 'axlist', 'mail>', 'dsp?', 'aram', 'voice', 'card', 'gfx', 'ai', 'mail<', 'xfb']


def dol_static(path):
    ""

    import struct
    d = open(path, 'rb').read()
    if d[:4] == b'\x7fELF':
        return []
    off, ad, sz = (struct.unpack('>18I', d[i:i + 72]) for i in (0, 72, 144))
    out = [(ad[k], ad[k] + sz[k], 'data') for k in range(7, 18) if sz[k]]
    b, bs = struct.unpack('>II', d[0xD8:0xE0])
    if bs:
        out.append((b, b + bs, 'bss'))
    return out


def static_diff(A, B, secs, nm=lambda a: None):
    ""

    diffs, n = [], min(len(A), len(B))
    for lo, hi, kind2 in secs:
        x, end = lo - 0x80000000, min(hi - 0x80000000, n)
        while x + 4 <= end:
            if A[x:x + 4] != B[x:x + 4]:
                y = x
                while y + 4 <= end and A[y:y + 4] != B[y:y + 4]:
                    y += 4
                va, vb = int.from_bytes(A[x:x + 4], 'big'), int.from_bytes(B[x:x + 4], 'big')
                ptr = 0x80000000 <= va < 0x81800000 and 0x80000000 <= vb < 0x81800000
                diffs.append({'addr': f'{x + 0x80000000:x}', 'bytes': y - x, 'section': kind2, 'sentinel': f'{va:08x}',
                              'dolphin': f'{vb:08x}', 'pointer': ptr, 'name': nm(x + 0x80000000) or ''})
                x = y
            x += 4
    return diffs


def writers(game, addr):
    ""
    try:
        words, entry = dol_text(_launch(game)['args'][0])
    except (OSError, KeyError, IndexError, ValueError):
        return []
    import opwide
    sda = opwide.sda_bases(words, entry)
    nm = namer(game)
    hi16, out = {}, []
    for pc in sorted(words):
        x = words[pc]
        op, rd, ra, d16 = x >> 26, (x >> 21) & 31, (x >> 16) & 31, ((x & 0xFFFF) ^ 0x8000) - 0x8000
        if op == 15 and ra == 0:
            hi16[rd] = ((x & 0xFFFF) << 16, pc)
        if op in (36, 37, 38, 39, 44, 45, 52, 53, 54, 55):
            base = sda.get(ra) if ra in (2, 13) else (hi16[ra][0] if ra in hi16 and pc - hi16[ra][1] < 64 else None)
            if base is not None and ((base + d16) & 0xFFFFFFFF) == addr:
                out.append(f'{pc:x} {nm(pc) or ""}'.strip())
    return out[:6]


def why(game, log=print, channel=None):
    ""


    out = os.path.join(ROOT, 'games', game, 'blackbox')
    meta = json.load(open(os.path.join(out, 'run.json')))
    r = compare_upto(meta['sentinel'], meta['dolphin'], min(last_field(meta['sentinel']), last_field(meta['dolphin'])), game)
    cand = [(v['first']['sentinel_field'], v['first']['dolphin_field'], k) for k in WHY_ORDER if k in r and (not channel or k == channel)
            for v in [r[k]] if v.get('verdict') == 'differ' and v.get('first') and v['first'].get('sentinel_field') is not None
            and v['first'].get('dolphin_field') is not None]
    if not cand:
        log(f'blackbox why {game}: no real difference in the last run'); return None
    fs, fd, kind = min(cand)
    fs, fd = max(1, fs - 1), max(1, fd - 1)
    w = os.path.join(out, 'why'); shutil.rmtree(w, ignore_errors=True); os.makedirs(os.path.join(w, 's')); os.makedirs(os.path.join(w, 'd'))
    log(f'blackbox why {game}: first real difference in {kind}; main RAM at Sentinel field {fs}, Dolphin field {fd}')
    record_both(game, max(fs, fd) + 2, w, meta.get('pad') or None, meta.get('card'), meta.get('rec') or None,
                anchored=meta.get('anchored', True), same_random=bool(meta.get('seeds')),
                extra_senv={'RAMDUMP': f"{os.path.join(w, 's')}:@{fs}"},
                extra_denv={'DOLPHIN_RAMDUMP': f"{os.path.join(w, 'd')}:@{fd}"}, log=log)
    a, b = os.path.join(w, 's', f'ram_{fs:06d}.bin'), os.path.join(w, 'd', f'ram_{fd}.bin')
    if not (os.path.exists(a) and os.path.exists(b)):
        log('blackbox why: a RAM snapshot is missing'); return None
    diffs = static_diff(open(a, 'rb').read(), open(b, 'rb').read(), dol_static(_launch(game)['args'][0]), namer(game))
    plain = [d for d in diffs if not d['pointer']]
    for d in plain[:12]:
        d['written_by'] = writers(game, int(d['addr'], 16))
    res = {'game': game, 'first_difference': kind, 'sentinel_field': fs, 'dolphin_field': fd, 'variables_differ': len(diffs),
           'pointers': len(diffs) - len(plain), 'top': plain[:40], 'when': time.strftime('%Y-%m-%d %H:%M')}
    json.dump(res, open(os.path.join(out, 'why.json'), 'w'), indent=1)
    log(f'blackbox why {game}: {len(diffs)} variable ranges differ ({len(diffs) - len(plain)} hold heap addresses)')
    for d in plain[:12]:
        log(f"  {d['addr']} {d['name']:28} Sentinel {d['sentinel']}  Dolphin {d['dolphin']}  written by: {', '.join(d.get('written_by') or []) or '-'}")
    return res



def _sentinel_only(game, fields, out, pad=None, exe=None, pinset=None):
    os.makedirs(out, exist_ok=True)
    L, sp, dp, scmd, senv, dcmd, denv, u = _cmds(game, fields, out, pad, False, None, find_seeds(game))
    shutil.rmtree(u, ignore_errors=True)
    if pinset:
        senv['BLACKBOX_PINSET'] = pinset
    if exe:
        scmd = [exe] + scmd[1:]
    subprocess.run(['timeout', '-s', 'KILL', str(max(120, fields // 4))] + scmd, cwd=L.get('cwd'), env=senv,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    return sp


def _head():
    return subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()


BASE = os.path.join(ROOT, 'build', 'blackbox_baseline')


def baseline(game, fields=1800, pad=None, log=print):
    ""
    d = os.path.join(BASE, game)
    sp = _sentinel_only(game, fields, d, pad)
    json.dump({'game': game, 'fields': fields, 'pad': pad or '', 'commit': _head(), 'record': sp,
               'when': time.strftime('%Y-%m-%d %H:%M')}, open(os.path.join(d, 'baseline.json'), 'w'), indent=1)
    log(f'blackbox baseline {game}: {last_field(sp)} fields at {_head()}')
    return sp


def regress(game, log=print, exe=None):
    ""



    d = os.path.join(BASE, game)
    b = json.load(open(os.path.join(d, 'baseline.json')))
    ps = pins_file(b['record'], os.path.join(d, 'pins.txt'))
    new = _sentinel_only(game, b['fields'], os.path.join(d, 'now'), b['pad'] or None, exe, ps)
    r = compare(b['record'], new, game=game, sides=('sentinel', 'sentinel'))
    v = {k: x.get('verdict') for k, x in r.items() if not k.startswith('_')}
    bad = sorted(k for k, x in v.items() if x == 'differ' and k not in ('int', 'gfx', 'xfb'))
    unsteady = []
    if bad:
        again = _sentinel_only(game, b['fields'], os.path.join(d, 'again'), b['pad'] or None, exe, ps)
        r2 = compare(new, again, game=game, sides=('sentinel', 'sentinel'), only=bad)
        unsteady = sorted(k for k in bad if (r2.get(k) or {}).get('verdict') == 'differ')
        bad = [k for k in bad if k not in unsteady]
    log(f"blackbox regress {game} (baseline {b['commit']}): " + ('the same' if not bad else 'DIFFERS in ' + ', '.join(bad))
        + (f" (unsteady, not counted: {', '.join(unsteady)})" if unsteady else ''))
    return {'game': game, 'baseline': b['commit'], 'verdicts': v, 'differ': bad, 'unsteady': unsteady,
            'first': {k: r[k].get('first_new_value_difference') for k in bad}}


def needed():
    ""

    games = [g for g in (os.listdir(BASE) if os.path.isdir(BASE) else []) if os.path.exists(os.path.join(BASE, g, 'baseline.json'))]
    if not games:
        return False, 'no Black Box baselines yet (blackbox.py baseline <game>)'
    rep = os.path.join(ROOT, 'build', 'blackbox_regress.json')
    if not os.path.isfile(rep):
        return True, f'{len(games)} game(s) with a baseline, never compared'
    t = subprocess.run(['git', 'log', '-1', '--format=%ct', '--', 'runtime'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if t and int(t) > os.path.getmtime(rep):
        return True, 'the engine changed since the last Black Box comparison with the baselines'
    return False, 'no engine change since the last Black Box comparison'


def regress_all(log=print):
    games = sorted(g for g in os.listdir(BASE) if os.path.exists(os.path.join(BASE, g, 'baseline.json'))) if os.path.isdir(BASE) else []
    res = [regress(g, log) for g in games]
    json.dump({'when': time.strftime('%Y-%m-%d %H:%M'), 'commit': _head(), 'games': res},
              open(os.path.join(ROOT, 'build', 'blackbox_regress.json'), 'w'), indent=1)
    return res


def bisect_change(game, good, bad='HEAD', log=print):
    ""

    revs = subprocess.run(['git', 'rev-list', '--reverse', f'{good}..{bad}'], cwd=ROOT, capture_output=True, text=True).stdout.split()
    if not revs:
        return None
    L = _launch(game)
    lo, hi, tried = 0, len(revs) - 1, {}

    def test(i):
        if i in tried:
            return tried[i]
        wt = tempfile.mkdtemp(prefix='bbbisect_')
        subprocess.run(['git', 'worktree', 'add', '-f', wt, revs[i]], cwd=ROOT, capture_output=True)
        exe = os.path.join(wt, 'game_exe')
        b = subprocess.run([sys.executable, os.path.join(wt, 'tools', 'build.py'), '--game', game, '--target', 'linux',
                            '--src', os.path.join(ROOT, 'games', game, 'src'), '--obj', os.path.join(wt, 'obj'), '--exe', exe],
                           cwd=wt, capture_output=True, text=True)
        res = None if b.returncode else bool(regress(game, log, exe)['differ'])
        subprocess.run(['git', 'worktree', 'remove', '--force', wt], cwd=ROOT, capture_output=True)
        shutil.rmtree(wt, ignore_errors=True)
        log(f'blackbox bisect {game}: {revs[i][:8]} -> ' + ('does not build' if res is None else 'changed' if res else 'as before'))
        tried[i] = res
        return res
    while lo < hi:
        mid = (lo + hi) // 2
        t = test(mid)
        if t is None:
            t2 = next(((j, test(j)) for j in range(mid + 1, hi + 1) if test(j) is not None), None)
            if not t2:
                break
            mid, t = t2
        if t:
            hi = mid
        else:
            lo = mid + 1
    return revs[lo]



def frame(game, log=print):
    ""

    out = os.path.join(ROOT, 'games', game, 'blackbox')
    meta = json.load(open(os.path.join(out, 'run.json')))
    r = compare_upto(meta['sentinel'], meta['dolphin'], min(last_field(meta['sentinel']), last_field(meta['dolphin'])), game, only=['gfx'])
    g = r.get('gfx') or {}
    f = (g.get('first') or {}).get('sentinel_field') or (g.get('first_new_value_difference') or {}).get('sentinel_field')
    if not f:
        log(f'blackbox frame {game}: every frame drawn alike'); return None
    cap = os.path.join(out, f'frame_{f}.gxc')
    L, sp, dp, scmd, senv, dcmd, denv, u = _cmds(game, f + 30, os.path.join(out, 'framecap'), meta.get('pad') or None, meta.get('card'),
                                                 meta.get('rec') or None, [int(x, 16) for x in meta.get('seeds', [])])
    shutil.rmtree(u, ignore_errors=True)
    os.makedirs(os.path.join(out, 'framecap'), exist_ok=True)
    senv.update({'CAPTURE_FIELD': str(f), 'CAPTURE_FILE': cap, 'CAPTURE_EXIT': '1'})
    senv.pop('SDL_VIDEODRIVER', None)
    subprocess.run(['timeout', '-s', 'KILL', str(max(120, f // 4))] + scmd, cwd=L.get('cwd'), env=senv,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    if not os.path.exists(cap):
        log(f'blackbox frame {game}: no capture at field {f}'); return None
    import dolphinframe
    pre = os.path.join(out, f'frame_{f}')
    try:
        dolphinframe.dolphin_draw(cap, pre + '.dolphin.png')
        dolphinframe.sentinel_draw(cap, pre + '.sentinel.png')
        c = dolphinframe.compare(pre + '.sentinel.png', pre + '.dolphin.png', pre + '.marked.png',
                                 lines=dolphinframe.picture_lines(cap))
    except Exception as e:
        log(f'blackbox frame {game}: drawing failed: {e}'); return None
    res = {'field': f, 'capture': cap, 'pictures': pre, 'compare': c, 'draws': g.get('first_new_value_difference')}
    json.dump(res, open(os.path.join(out, 'frame.json'), 'w'), indent=1)
    log(f'blackbox frame {game}: field {f} drawn by both - {c}')
    return res



HISTORY = os.path.join(ROOT, 'config', 'blackbox_history.json')


def build_game(game):
    ""
    L = _launch(game)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'build.py'), '--game', game, '--target', 'linux',
                        '--src', os.path.join(ROOT, 'games', game, 'src'), '--obj', os.path.join(ROOT, 'games', game, 'obj'),
                        '--exe', L['exe']], cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.returncode == 0


def library(fields=1800, games=None, rebuild=False, log=print, start=None):
    ""


    G = json.load(open(os.path.join(ROOT, 'config', 'games.json')))['games']
    names = games or [g['cloud'] for g in G if os.path.exists(os.path.join(ROOT, 'games', g['cloud'], 'launch.json'))]
    hist = json.load(open(HISTORY)) if os.path.exists(HISTORY) else {}
    for g in names:
        if rebuild and not build_game(g):
            log(f'blackbox library {g}: does not build'); continue
        try:
            st = start if start and (start != 'deep' or os.path.exists(os.path.join(ROOT, 'config', f'{g}.deep.json'))) else None
            long_run(g, fields, log=lambda *a: None, start=st)
            try:
                sound(g, log=lambda *a: None)
            except Exception as e:
                log(f'blackbox library {g}: sound: {e}')
            s = json.load(open(os.path.join(ROOT, 'games', g, 'blackbox.json')))
        except Exception as e:
            log(f'blackbox library {g}: {e}'); continue
        h = hist.setdefault(g, [])
        before = set(h[-1]['differ']) if h else set()
        new = sorted(set(s['differ']) - before) if h else []
        h.append({'when': s['when'], 'commit': _head(), 'fields': s['fields_compared'], 'same': s['same'],
                  'timing': s['timing'], 'differ': s['differ'], 'new': new} | ({'invalid': s['invalid']} if s.get('invalid') else {}))
        del h[:-20]
        json.dump(hist, open(HISTORY, 'w'), indent=1)
        log(f"blackbox library {g}: {s['fields_compared']} fields; differ: {', '.join(s['differ']) or '-'}" + (f"; NEW: {', '.join(new)}" if new else '')
            + (f"; STOPPED: {s['stop']['side']} at {s['stop']['field']}" if s.get('stop') else ''))
    leads(log=log)
    return hist



def parse_ar(code):
    ""

    p = code.split()
    if len(p) != 3 or p[0] != 'AR':
        return None
    a, v = int(p[1], 16), int(p[2], 16)
    t, addr = a >> 24, 0x80000000 | (a & 0x01FFFFFF)
    if t == 0x00:
        return [(addr + i, v & 0xFF, 1) for i in range((v >> 8) + 1)][:256]
    if t == 0x02:
        return [(addr + 2 * i, v & 0xFFFF, 2) for i in range((v >> 16) + 1)][:256]
    if t == 0x04:
        return [(addr, v, 4)]
    return None


def start_recipe(game, name):
    ""


    if name.startswith('card:'):
        return {'card': name[5:]}
    if name == 'deep':
        p = os.path.join(ROOT, 'config', f'{game}.deep.json')
        return {'pad': (json.load(open(p)).get('env') or {}).get('PAD_SCRIPT') if os.path.exists(p) else None}
    if name == 'debug':
        d = (json.load(open(os.path.join(ROOT, 'config', 'debugmenus.json'))).get('games') or {}).get(game) or {}
        codes, skipped, skip_next = [], [], False
        for c in [c for c in d.get('codes', []) if c.startswith('AR')]:
            w = None if skip_next else parse_ar(c)
            if w is None:
                skipped.append(c); skip_next = not skip_next and parse_ar(c) is None; continue
            codes.extend(w)
        rs = d.get('race_script')
        import re
        ok = isinstance(rs, str) and re.fullmatch(r'[0-9@][^ ]*:[^ ]*', rs)
        return {'codes': codes, 'skipped': skipped, 'pad': rs if ok else None}
    raise ValueError(f'unknown start {name} (deep, debug, card:<file>)')


def codes_pinset(codes, fields, out):
    ""
    with open(out, 'w') as f:
        for fl in range(1, fields + 2):
            for a, v, z in codes:
                f.write(f'{fl:x} {a:x} {v:x} {z}\n')
    return out



def framerate(sp, dp, window=60):
    ""


    def per(path):
        c, field = collections.Counter(), 0
        for line in open(path, errors='replace'):
            if line.startswith('vi '):
                field = int(line[3:], 16)
            elif line.startswith('xfb '):
                c[field // window] += 1
        return c, field // window
    a, na = per(sp)
    b, nb = per(dp)
    n = min(na, nb)
    rows = [(w * window, a[w] * 60.0 / window, b[w] * 60.0 / window) for w in range(1, n)]
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0
    slower = [(f, round(x, 1), round(y, 1)) for f, x, y in rows if x < 0.75 * min(y, 60.0) and y >= 10]
    return {'sentinel': round(med([r[1] for r in rows]), 1), 'dolphin': round(med([r[2] for r in rows]), 1),
            'slower': slower[:20], 'slower_windows': len(slower), 'windows': len(rows),
            'idealised': med([r[2] for r in rows]) > 61}



def stop_lead(meta, sp, dp):
    ""

    for side, mine, other, key, logf in (('Sentinel', sp, dp, 'sentinel_stop', 'sentinel.log'), ('Dolphin', dp, sp, 'dolphin_stop', 'dolphin.log')):
        st = meta.get(key)
        if not st or 'time limit' in (st.get('how') or ''):
            continue
        if last_field(other) <= st['field']:
            continue
        tail = lambda path, k: [l.rstrip() for l in open(path, errors='replace').readlines()[-k:]] if os.path.exists(path) else []
        lf = os.path.join(os.path.dirname(mine), logf)
        hang = [l for l in tail(lf, 400) if '[hang]' in l or 'crash' in l.lower() or 'signal' in l.lower()][-12:]
        return {'side': side, 'field': st['field'], 'how': st['how'], 'last_events': tail(mine, 25),
                'log_tail': hang or tail(lf, 15), 'other_reached': last_field(other)}
    return None



def _pcm(path):
    import numpy as np
    raw = open(path, 'rb').read() if os.path.exists(path) else b''
    a = np.frombuffer(raw[:len(raw) // 4 * 4], dtype='>i2').astype(np.float32).reshape(-1, 2)
    return a


def _wav(path, a, rate):
    import wave, numpy as np
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(np.clip(a, -32768, 32767).astype('<i2').tobytes())


def sound_measures(a, rate, frame_ms=10):
    ""

    import numpy as np
    n = max(1, int(rate * frame_ms / 1000))
    m = a.mean(axis=1) if len(a) else np.zeros(1)
    k = len(m) // n
    fr = m[:k * n].reshape(k, n) if k else np.zeros((0, n))
    rms = np.sqrt((fr ** 2).mean(axis=1) + 1e-9) if k else np.zeros(0)
    db = 20 * np.log10(rms / 32768 + 1e-9)
    d = np.abs(np.diff(a, axis=0)).max(axis=1) if len(a) > 1 else np.zeros(0)
    lvl = np.repeat(rms, n)[:len(d)] if k else np.zeros(len(d))
    clicks = int(((d > 6000) & (d > 10 * (lvl[:len(d)] + 1))).sum()) if len(lvl) >= len(d) else 0
    w = int(rate * 0.08)
    cents = []
    for i in range(0, len(m) - w, w):
        s = np.abs(np.fft.rfft(m[i:i + w]))
        if s.sum() > 1e3 * w / 100:
            f = np.fft.rfftfreq(w, 1.0 / rate)
            cents.append(float((s * f).sum() / s.sum()))
    return db, clicks, cents


def sound_compare(a, b, rate):
    ""
    import numpy as np
    da, ca, xa = sound_measures(a, rate)
    db_, cb, xb = sound_measures(b, rate)
    ea, eb = np.clip(da, -60, 0), np.clip(db_, -60, 0)
    best, lag = -2.0, 0
    for L in range(-500, 501, 2):
        x, y = (ea[L:], eb) if L >= 0 else (ea, eb[-L:])
        k = min(len(x), len(y))
        if k > max(200, 0.6 * min(len(ea), len(eb))) and x[:k].std() > 0.5 and y[:k].std() > 0.5:
            c = float(np.corrcoef(x[:k], y[:k])[0, 1])
            if c > best:
                best, lag = c, L
    x, y = (da[lag:], db_) if lag >= 0 else (da, db_[-lag:])
    k = min(len(x), len(y))
    gaps, run, kind = [], 0, None
    for i in range(k):
        g = 'Sentinel silent' if x[i] < -55 and y[i] > -30 else 'Dolphin silent' if y[i] < -55 and x[i] > -30 else None
        if g == kind and g:
            run += 1
        else:
            if kind and run >= 20:
                gaps.append({'what': kind, 'at_s': round((i - run) / 100, 2), 'secs': round(run / 100, 2)})
            run, kind = (1, g) if g else (0, None)
    secs_a, secs_b = len(a) / rate, len(b) / rate
    res = {'rate': rate, 'seconds': [round(secs_a, 1), round(secs_b, 1)], 'lined_up_by_ms': lag * 10,
           'loudness_alike': round(best, 3), 'gaps': gaps[:20], 'gap_seconds': round(sum(g['secs'] for g in gaps), 2),
           'clicks_per_min': [round(ca / max(secs_a / 60, 1e-6), 1), round(cb / max(secs_b / 60, 1e-6), 1)],
           'brightness_ratio': round((sorted(xa)[len(xa) // 2] / max(1.0, sorted(xb)[len(xb) // 2])) if xa and xb else 0, 3),
           'loudness_db': [round(float(np.median(da)), 1), round(float(np.median(db_)), 1)]}
    res['stretches'] = sound_stretches(a, b, rate, lag)
    return res


def _pitch(seg, rate):
    ""
    import numpy as np
    m = seg.mean(axis=1) if seg.ndim > 1 else seg
    if len(m) < 256 or np.sqrt((m ** 2).mean()) < 100:
        return 0.0
    s = np.abs(np.fft.rfft(m * np.hanning(len(m))))
    f = np.fft.rfftfreq(len(m), 1.0 / rate)
    s[f < 50] = 0
    return float(f[int(s.argmax())])


def sound_stretches(a, b, rate, lag, step=1.0, db_far=6.0, pitch_far=0.06):
    ""



    import numpy as np
    off = int(round(lag * rate / 100))
    x, y = (a[off:], b) if off >= 0 else (a, b[-off:])
    n, k = int(rate * step), min(len(x), len(y))
    rows = []
    for i in range(0, k - n + 1, n):
        sa, sb = x[i:i + n], y[i:i + n]
        la = 20 * np.log10(np.sqrt((sa.astype(float) ** 2).mean() + 1e-9) / 32768 + 1e-9)
        lb = 20 * np.log10(np.sqrt((sb.astype(float) ** 2).mean() + 1e-9) / 32768 + 1e-9)
        pa, pb = _pitch(sa.astype(float), rate), _pitch(sb.astype(float), rate)
        what = None
        if max(la, lb) > -50 and abs(la - lb) > db_far:
            what = 'Sentinel louder' if la > lb else 'Sentinel quieter'
        elif pa and pb and abs(pa / pb - 1) > pitch_far:
            what = 'Sentinel higher' if pa > pb else 'Sentinel lower'
        rows.append((what, (round(float(la), 1), round(pa)), (round(float(lb), 1), round(pb))))
    out, i = [], 0
    while i < len(rows):
        if rows[i][0]:
            j = i
            while j + 1 < len(rows) and rows[j + 1][0] == rows[i][0]:
                j += 1
            out.append({'what': rows[i][0], 'at_s': round((i * n + max(off, 0)) / rate, 1), 'secs': round((j - i + 1) * step, 1),
                        'sentinel': {'db': rows[i][1][0], 'hz': rows[i][1][1]}, 'dolphin': {'db': rows[i][2][0], 'hz': rows[i][2][1]}})
            i = j + 1
        else:
            i += 1
    return out[:30]


def sound_cases(game, res, keep=None):
    ""

    import time
    import chaincheck
    cases = [{'kind': 'sound', 'step': 'sound', 'frame': 'sound', 'what': f"{g['what']} for {g['secs']} s", 'where': {'at_s': g['at_s']},
              'evidence': 'one side silent, the other loud'} for g in res.get('gaps') or []]
    cases += [{'kind': 'sound', 'step': 'sound', 'frame': 'sound', 'what': f"{s['what']} for {s['secs']} s", 'where': {'at_s': s['at_s']},
               'evidence': f"Sentinel {s['sentinel']['db']} dB {s['sentinel']['hz']} Hz, Dolphin {s['dolphin']['db']} dB {s['dolphin']['hz']} Hz"}
              for s in res.get('stretches') or []]
    r = {'frame': 'sound', 'at': time.strftime('%Y-%m-%d %H:%M'), 'steps': {'sound': {'ok': True, 'cases': len(cases)}}, 'cases': cases}
    (keep or chaincheck.keep)(game, r)
    return cases


def sound(game, log=print):
    ""



    import numpy as np
    out = os.path.join(ROOT, 'games', game, 'blackbox')
    meta = json.load(open(os.path.join(out, 'run.json')))
    rate = 32000
    for line in open(meta['sentinel'], errors='replace'):
        if line.startswith('ai '):
            rate = int(line.split()[3], 16) or 32000; break
    a, b = _pcm(os.path.join(out, f'{game}.sentinel.pcm')), _pcm(os.path.join(out, f'{game}.dolphin.pcm'))
    if len(a) < rate or len(b) < rate:
        log(f'blackbox sound {game}: too little sound recorded (Sentinel {len(a) / rate:.1f} s, Dolphin {len(b) / rate:.1f} s)')
        return None
    _wav(os.path.join(out, f'{game}.sentinel.wav'), a, rate); _wav(os.path.join(out, f'{game}.dolphin.wav'), b, rate)
    res = sound_compare(a, b, rate)
    res['wavs'] = [os.path.join(out, f'{game}.sentinel.wav'), os.path.join(out, f'{game}.dolphin.wav')]
    json.dump(res, open(os.path.join(out, 'sound.json'), 'w'), indent=1)
    try:
        res['cases'] = len(sound_cases(game, res))
    except Exception as e:
        log(f'blackbox sound {game}: the cases not kept ({type(e).__name__}: {e})')
    log(f"blackbox sound {game}: {len(res.get('stretches') or [])} louder / quieter / pitch stretch(es); loudness alike {res['loudness_alike']}, {len(res['gaps'])} silent / loud stretches "
        f"({res['gap_seconds']} s), clicks a minute Sentinel {res['clicks_per_min'][0]} / Dolphin {res['clicks_per_min'][1]}, "
        f"brightness Sentinel / Dolphin {res['brightness_ratio']}")
    return res



FUZZ_BTN = ['A', 'A', 'A', 'B', 'B', 'X', 'Y', 'Z', 'L', 'R', 'DU', 'DD', 'DL', 'DR', 'SU', 'SD', 'SL', 'SR', 'START',
            'A+SU', 'A+SL', 'A+SR', 'B+SD', 'SU+SL', 'SU+SR', 'LA', 'RA', 'B+X']


def fuzz_script(seed, fields, start=200):
    ""

    import random
    r, f, steps = random.Random(seed), start, ['0:']
    while f < fields:
        b = r.choice(FUZZ_BTN)
        if r.random() < 0.15:
            b2 = r.choice(FUZZ_BTN)
            if not ({'B', 'X', 'START'} <= set((b + '+' + b2).split('+'))) and b2 != b:
                b = b + '+' + b2
        steps.append(f'{f}:{b}'); steps.append(f'{f + r.randint(4, 15)}:')
        f += r.randint(20, 70)
    return ','.join(steps)


def fuzz(game, seed=1, fields=3600, log=print):
    ""

    out = os.path.join(ROOT, 'games', game, 'blackbox')
    record_both(game, fields, None, fuzz_script(seed, fields), log=lambda *a: None)
    m = json.load(open(os.path.join(out, 'run.json'))); m['fuzz_seed'] = seed
    json.dump(m, open(os.path.join(out, 'run.json'), 'w'), indent=1)
    return status(game, log=log)



def chain_picture(game, cap, pre, run=None):
    ""


    try:
        import chaincheck
        r = (run or chaincheck.run)(cap, game, pre + '.chain', render=False, save=True, log=lambda *a: None)
        return {'cases': len(r['cases']), 'what': [c['what'] for c in r['cases'][:3]]}
    except Exception as e:
        return {'error': f'{type(e).__name__}: {str(e)[:120]}'}


def pictures(game, every=300, log=print):
    ""


    out = os.path.join(ROOT, 'games', game, 'blackbox')
    meta = json.load(open(os.path.join(out, 'run.json')))
    fl = list(range(every, meta['fields'] - 10, every))[:12]
    pd = os.path.join(out, 'pictures'); shutil.rmtree(pd, ignore_errors=True); os.makedirs(pd)
    L, sp, dp, scmd, senv, dcmd, denv, u = _cmds(game, fl[-1] + 30, pd, meta.get('pad') or None, meta.get('card'),
                                                 None, [int(x, 16) for x in meta.get('seeds', [])])
    shutil.rmtree(u, ignore_errors=True)
    senv.update({'CAPTURE_FIELDS': ','.join(map(str, fl)), 'CAPTURE_FILE': os.path.join(pd, 'pic')})
    senv.pop('SDL_VIDEODRIVER', None)
    subprocess.run(['timeout', '-s', 'KILL', str(max(180, fl[-1] // 3))] + scmd, cwd=L.get('cwd'), env=senv,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    import dolphinframe
    res = []
    for f in fl:
        cap = os.path.join(pd, f'pic_{f}.gxc')
        if not os.path.exists(cap):
            res.append({'field': f, 'error': 'no capture'}); continue
        pre = os.path.join(pd, f'f{f}')
        try:
            dolphinframe.dolphin_draw(cap, pre + '.dolphin.png')
            dolphinframe.sentinel_draw(cap, pre + '.sentinel.png')
            c = dolphinframe.compare(pre + '.sentinel.png', pre + '.dolphin.png', pre + '.marked.png', lines=dolphinframe.picture_lines(cap))
            res.append({'field': f, 'differ': round(c['differ'], 4), 'pictures': pre, 'chain': chain_picture(game, cap, pre)})
        except Exception as e:
            res.append({'field': f, 'error': str(e)[:200]})
        os.remove(cap) if os.path.exists(cap) else None
    leads = [r for r in res if r.get('differ', 0) > 0.02]
    json.dump({'every': every, 'frames': res, 'leads': leads}, open(os.path.join(out, 'pictures.json'), 'w'), indent=1)
    log(f"blackbox pictures {game}: {len([r for r in res if 'differ' in r])} frames drawn by both; over 2 % different: "
        + (', '.join(f"field {r['field']} {r['differ']:.1%}" for r in leads) or 'none')
        + f"; the chain (readers vs the game's drawing): {sum((r.get('chain') or {}).get('cases', 0) for r in res)} case(s)")
    return res



def leads(run_why=False, log=print):
    ""



    ver = json.load(open(VERDICTS)) if os.path.exists(VERDICTS) else {}
    hist = json.load(open(HISTORY)) if os.path.exists(HISTORY) else {}
    pats = learn_patterns() if os.path.exists(VERDICTS) else {}
    tr = track_record()
    rows = []
    for g in sorted(os.listdir(os.path.join(ROOT, 'games'))):
        gd = os.path.join(ROOT, 'games', g)
        s = json.load(open(os.path.join(gd, 'blackbox.json'))) if os.path.exists(os.path.join(gd, 'blackbox.json')) else None
        if not s:
            continue
        if s.get('invalid'):
            rows.append({'game': g, 'kind': 'not compared', 'what': s['invalid'], 'rank': 9}); continue
        new = set(((hist.get(g) or [{}])[-1]).get('new') or [])
        for k in s.get('differ', []):
            st = s['streams'].get(k, {})
            vv, vwhy = auto_verdict(g, k, st, ver, pats)
            if k == 'int' or vv == 'harmless':
                continue
            f = st.get('first_new_value_difference') or {}
            rows.append({'game': g, 'kind': k, 'rank': (1 if k in ('dvd', 'mail>', 'dsp?', 'axlist', 'voice', 'card') else 2) + (3 if vv == 'probably harmless' else 0),
                         'new': k in new, 'verdict': vv, 'why_note': vwhy, 'share': (tr.get(k) or {}).get('share'),
                         'what': f"Sentinel {f.get('sentinel', '?')} (field {f.get('sentinel_field')}) / Dolphin {f.get('dolphin', '?')} (field {f.get('dolphin_field')})"})
        if s.get('stop'):
            x = s['stop']
            rows.append({'game': g, 'kind': 'stopped', 'rank': 0, 'what': f"{x['side']} stopped at field {x['field']}: {x['how']} "
                         f"(the other reached {x['other_reached']})", 'detail': x.get('log_tail', [])[-6:]})
        fr = s.get('framerate') or {}
        if fr.get('slower_windows', 0) >= 2:
            rows.append({'game': g, 'kind': 'frame rate', 'rank': 1, 'what': f"Sentinel {fr['sentinel']} pictures a second, Dolphin "
                         f"{fr['dolphin']}; slower in {fr['slower_windows']} of {fr['windows']} stretches" + (' (Dolphin over 60: its GPU takes no time)' if fr.get('idealised') else '')})
        snd = json.load(open(os.path.join(gd, 'blackbox', 'sound.json'))) if os.path.exists(os.path.join(gd, 'blackbox', 'sound.json')) else None
        if snd and (snd['gap_seconds'] > 1 or snd['clicks_per_min'][0] > 3 * snd['clicks_per_min'][1] + 5):
            rows.append({'game': g, 'kind': 'sound', 'rank': 1, 'what': f"{snd['gap_seconds']} s where one is silent and the other loud; clicks a "
                         f"minute Sentinel {snd['clicks_per_min'][0]} / Dolphin {snd['clicks_per_min'][1]}; loudness alike {snd['loudness_alike']}"})
        rt = json.load(open(os.path.join(gd, 'blackbox', 'routines.json'))) if os.path.exists(os.path.join(gd, 'blackbox', 'routines.json')) else None
        for x in (rt or {}).get('routines', []):
            if x['verdict'] == 'DIFFERENT':
                rows.append({'game': g, 'kind': 'routine', 'rank': 0, 'new': True, 'what': f"{x['routine']} {x['name']}: Sentinel and Dolphin "
                             f"compute it differently from the same memory ({x['different']} words) - picked because it {x['picked']}",
                             'detail': x.get('detail', [])[:6]})
            elif x.get('chip'):
                rows.append({'game': g, 'kind': 'routine', 'rank': 1 if not x['chip']['same'] else 3,
                             'what': f"{x['routine']} {x['name']} reads the sound chip: its answers before the difference were "
                                     f"{x['chip']['summary']}"})
            elif x['verdict'] == 'match':
                rows.append({'game': g, 'kind': 'routine', 'rank': 3, 'what': f"{x['routine']} {x['name']}: computed alike from the same "
                             f"memory - the difference starts before it (it {x['picked']})"})
        pic = json.load(open(os.path.join(gd, 'blackbox', 'pictures.json'))) if os.path.exists(os.path.join(gd, 'blackbox', 'pictures.json')) else None
        for p in (pic or {}).get('leads', []):
            rows.append({'game': g, 'kind': 'picture', 'rank': 1, 'what': f"field {p['field']}: {p['differ']:.1%} of the picture differs"})
        if run_why and any(r['game'] == g and r['rank'] <= 2 and r['kind'] not in ('frame rate', 'sound', 'picture') for r in rows):
            w = os.path.join(gd, 'blackbox', 'why.json')
            if not os.path.exists(w) or os.path.getmtime(w) < os.path.getmtime(os.path.join(gd, 'blackbox.json')):
                try:
                    why(g, log=lambda *a: None)
                except Exception as e:
                    log(f'blackbox leads: why {g} failed: {e}')
        w = os.path.join(gd, 'blackbox', 'why.json')
        if os.path.exists(w):
            wj = json.load(open(w))
            for r in rows:
                if r['game'] == g and r['kind'] == wj.get('first_difference'):
                    r['why'] = [f"{t['addr']} {t.get('name') or ''} S {t['sentinel']} D {t['dolphin']}" + (f" (written by {', '.join(t.get('written_by') or [])})" if t.get('written_by') else '')
                                for t in wj.get('top', [])[:5]]
    rows.sort(key=lambda r: (r['rank'], -(r.get('share') or 0), not r.get('new'), r['game']))
    json.dump({'when': time.strftime('%Y-%m-%d %H:%M'), 'leads': rows}, open(os.path.join(ROOT, 'build', 'blackbox_leads.json'), 'w'), indent=1)
    leads_html(rows, os.path.join(ROOT, 'build', 'blackbox_leads.html'))
    log(f"blackbox leads: {len([r for r in rows if r['rank'] < 9])} leads in {len({r['game'] for r in rows})} games -> build/blackbox_leads.html")
    return rows


def leads_html(rows, path):
    import html
    kinds = {'stopped': 'Stopped', 'dvd': 'Disc', 'mail>': 'Sound chip', 'axlist': 'Sound list', 'voice': 'Sound voice',
             'card': 'Memory card', 'aram': 'ARAM', 'gfx': 'Drawing', 'frame rate': 'Frame rate', 'sound': 'Sound',
             'picture': 'Picture', 'not compared': 'Not compared', 'routine': 'Routine (two-way)', 'xfb': 'Picture copies', 'ai': 'Audio', 'mail<': 'Sound chip'}
    tr = []
    for r in rows:
        extra = ''.join(f'<div class="why">{html.escape(x)}</div>' for x in (r.get('why') or []) + (r.get('detail') or []))
        tr.append(f"<tr class='r{r['rank']}'><td>{html.escape(r['game'])}</td><td>{html.escape(kinds.get(r['kind'], r['kind']))}"
                  f"{' <b class=new>new</b>' if r.get('new') else ''}</td><td>{html.escape(r['what'])}{extra}</td>"
                  f"<td>{html.escape(r.get('verdict', ''))}</td></tr>")
    open(path, 'w').write(f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Black Box leads</title><style>
:root{{--bg:#f6f7f9;--fg:#1d2330;--mut:#5b6475;--line:#d9dde5;--hot:#b3261e;--warm:#9a6700}}
@media (prefers-color-scheme:dark){{:root{{--bg:#14171c;--fg:#e6e9ef;--mut:#9aa3b2;--line:#2c323c;--hot:#ff8a80;--warm:#e3b341}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif;margin:0;padding:20px 16px}}
h1{{font-size:22px;margin:0 0 4px}} p{{color:var(--mut);margin:0 0 16px}}
table{{border-collapse:collapse;width:100%}} td,th{{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid var(--line)}}
th{{color:var(--mut);font-weight:600;font-size:13px}} .r0 td:first-child,.r1 td:first-child{{border-left:3px solid var(--hot)}}
.r2 td:first-child{{border-left:3px solid var(--warm)}} .why{{color:var(--mut);font-size:13px;font-family:ui-monospace,monospace}}
.new{{color:var(--hot);font-size:12px}} @media (max-width:640px){{td:nth-child(4),th:nth-child(4){{display:none}}}}
</style></head><body><h1>Black Box leads</h1><p>{time.strftime('%Y-%m-%d %H:%M')} - what Sentinel does differently from Dolphin, most likely bugs first.</p>
<table><tr><th>Game</th><th>Where</th><th>What differs</th><th>Verdict</th></tr>{''.join(tr)}</table></body></html>""")



def func_starts(game):
    ""
    import glob, re
    out = set()
    for f in glob.glob(os.path.join(ROOT, 'games', game, 'src', '*.c')):
        out.update(int(m, 16) for m in re.findall(r'^(?:static )?(?:void|u32) f_(8[0-9a-f]{7})\(', open(f, errors='replace').read(), re.M))
    return sorted(out)


def routine_of(starts, pc):
    i = bisect.bisect_right(starts, pc) - 1
    return starts[i] if i >= 0 else None


def touches_hardware(words, lo, hi, starts=None, depth=3):
    ""


    seen = set()

    def walk(a, b, d):
        if a in seen or len(seen) > 200:
            return False
        seen.add(a)
        for pc in range(a, b, 4):
            w = words.get(pc, 0)
            if w >> 26 == 15 and (w >> 16) & 31 == 0 and (w & 0xFFFF) in (0xCC00, 0xCC01, 0xCD00, 0xCD80):
                return True
            if d and starts and w >> 26 == 18 and w & 3 == 1:
                t = (pc + (((w & 0x03FFFFFC) ^ 0x02000000) - 0x02000000)) & 0xFFFFFFFF
                k = bisect.bisect_right(starts, t)
                if k and starts[k - 1] == t and walk(t, starts[k] if k < len(starts) else t + 0x400, d - 1):
                    return True
        return False
    return walk(lo, hi, depth)


def chip_answers(game, fs, fd, window=120):
    ""


    if fs is None or fd is None:
        return None
    meta = json.load(open(os.path.join(ROOT, 'games', game, 'blackbox', 'run.json')))
    def cut(path, lo, hi):
        out, f = [], 0
        for line in open(path, errors='replace'):
            if line.startswith('vi '):
                f = int(line[3:], 16)
            elif line.startswith('dsp? ') and lo <= f <= hi:
                p = [x for x in line.split()[1:] if not x.startswith('@')]
                v = tuple(int(x, 16) for x in p)
                out.append((f, key('dsp?', v), v, None))
        return out
    a, b = cut(meta['sentinel'], max(0, fs - window), fs + 2), cut(meta['dolphin'], max(0, fd - window), fd + 2)
    if not a and not b:
        return {'same': True, 'summary': 'no chip register read in that stretch', 'first': None}
    r = stream_diff(a, b, 3)
    same = r.get('verdict') in ('same', 'reordered', 'timing') and not r.get('first_new_value_difference')
    f = r.get('first_new_value_difference')
    summ = (f"the same ({len(a)} / {len(b)} answers)" if same else
            f"DIFFERENT - {len(a)} / {len(b)} answers; first new answer that differs: Sentinel {f['sentinel'] if f else '?'} "
            f"(field {f['sentinel_field'] if f else '?'}), Dolphin {f['dolphin'] if f else '?'} (field {f['dolphin_field'] if f else '?'})")
    return {'same': same, 'summary': summ, 'first': f}


def routine_verdict(c, hw):
    ""
    return 'match' if not c.get('different') else ('cannot decide (reads hardware)' if hw else 'DIFFERENT')


def routine_candidates(game, n=4):
    ""


    gd = os.path.join(ROOT, 'games', game, 'blackbox')
    starts = func_starts(game)
    out, seen = [], set()

    known = ((json.load(open(FACTS)) if os.path.exists(FACTS) else {}).get(game) or {}).get('routines', {})

    def add(pc, why_):
        f = routine_of(starts, pc)
        if f is not None and f'f_{f:08x}' in known and known[f'f_{f:08x}']['verdict'] == 'cannot decide (reads hardware)':
            return
        if f is not None and f not in seen and len(out) < n:
            seen.add(f); out.append((f'f_{f:08x}', why_))
    w = json.load(open(os.path.join(gd, 'why.json'))) if os.path.exists(os.path.join(gd, 'why.json')) else {}
    for t in w.get('top', []):
        for wb in t.get('written_by') or []:
            add(int(wb.split()[0], 16), f"stores to {t['addr']} {t.get('name') or ''}".strip() + f" (Sentinel {t['sentinel']}, Dolphin {t['dolphin']})")
    s = json.load(open(os.path.join(ROOT, 'games', game, 'blackbox.json'))) if os.path.exists(os.path.join(ROOT, 'games', game, 'blackbox.json')) else {}
    for k in WHY_ORDER:
        st = (s.get('streams') or {}).get(k) or {}
        if st.get('verdict') == 'differ' and k in ('mail>', 'aram'):
            meta = json.load(open(os.path.join(gd, 'run.json')))
            r = compare_upto(meta['sentinel'], meta['dolphin'], s.get('fields_compared', 0), game, only=[k]).get(k) or {}
            for line in (r.get('first') or {}).get('sentinel', [])[-4:]:
                if '@' in line:
                    add(int(line.split('@')[1].split()[0], 16), f'sent the first differing {k} event')
    return out, w


def routines(game, n=4, log=print):
    ""






    gd = os.path.join(ROOT, 'games', game, 'blackbox')
    meta = json.load(open(os.path.join(gd, 'run.json')))
    cands, w = routine_candidates(game, n)
    if not cands:
        log(f'blackbox routines {game}: no routine to check (run `why` first, or no first difference)'); return None
    vi = max(1, int(w.get('sentinel_field') or 1) - 30)
    words, _e = dol_text(_launch(game)['args'][0])
    starts = func_starts(game)
    res = []
    for fn, why_ in cands:
        a = int(fn[2:], 16)
        nxt = starts[bisect.bisect_right(starts, a)] if bisect.bisect_right(starts, a) < len(starts) else a + 0x400
        hw = touches_hardware(words, a, nxt, starts)
        out = os.path.join(gd, f'routine_{fn}')
        shutil.rmtree(out, ignore_errors=True)
        args = [sys.executable, os.path.join(ROOT, 'tools', 'dolphindiff.py'), 'all', game, '--func', fn, '--vi', str(vi),
                '--out', out, '--no-ghidra', '--env', 'NOMEMCARD=1' if not meta.get('card') else 'X_CARD=1']
        if meta.get('pad'):
            args += ['--env', f"PAD_SCRIPT={meta['pad']}"]
        r = subprocess.run(args, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=2400)
        cj = os.path.join(out, 'compare.json')
        if not os.path.exists(cj):
            res.append({'routine': fn, 'name': namer(game)(a) or '', 'picked': why_, 'verdict': 'not reached',
                        'detail': (r.stdout + r.stderr).strip().splitlines()[-1:] if (r.stdout + r.stderr).strip() else []})
            continue
        c = json.load(open(cj))
        verdict = routine_verdict(c, hw)
        chip = chip_answers(game, w.get('sentinel_field'), w.get('dolphin_field')) if hw else None
        detail = [l for l in r.stdout.splitlines() if l.startswith('  8') or 'wrote' in l][:12]
        res.append({'routine': fn, 'name': namer(game)(a) or '', 'picked': why_, 'verdict': verdict, 'hardware': hw,
                    'written': [c['sentinel'], c['dolphin']], 'different': c['different'], 'detail': detail, 'vi': vi,
                    'chip': chip})
    json.dump({'game': game, 'when': time.strftime('%Y-%m-%d %H:%M'), 'routines': res}, open(os.path.join(gd, 'routines.json'), 'w'), indent=1)
    for x in res:
        log(f"blackbox routines {game}: {x['routine']} {x['name']}: {x['verdict']}" + (f" ({x['different']} words differ)" if x.get('different') else '')
            + f" - picked because it {x['picked']}")
        if x.get('chip'):
            log(f"    the sound chip's answers around it: {x['chip']['summary']}")
    return res



FACTS = os.path.join(ROOT, 'config', 'blackbox_facts.json')
PATTERNS = os.path.join(ROOT, 'config', 'blackbox_patterns.json')
GENERIC = ('dvd:different-files', 'dvd:other', 'mail>:value')


def _bracket(t):
    return t.split('[', 1)[1].split(']', 1)[0] if '[' in (t or '') else ''


def difference_signature(kind, st):
    ""



    f = (st or {}).get('first_new_value_difference') or {}
    s, d = f.get('sentinel') or '', f.get('dolphin') or ''
    sw, dw = s.split(), d.split()
    if kind == 'dvd':
        ls, ld = _bracket(s), _bracket(d)
        if ls and ld:
            return 'dvd:same-folder' if os.path.dirname(ls) == os.path.dirname(ld) and os.path.dirname(ls) else 'dvd:different-files'
        return 'dvd:other'
    if kind == 'card' and len(sw) >= 2 and len(dw) >= 2:
        if sw[0] == dw[0] and int(sw[1], 16) < 0xA000 and int(dw[1], 16) < 0xA000:
            return 'card:system-blocks'
        return 'card:other'
    if kind == 'aram' and len(sw) >= 3 and len(dw) >= 3:
        if sw[0] == dw[0] and sw[1] == dw[1]:
            return 'aram:piece-size'
        return 'aram:order' if sw[0] == dw[0] else 'aram:direction'
    if kind == 'gfx' and len(sw) >= 2 and len(dw) >= 2:
        return 'gfx:same-vertices' if sw[1] == dw[1] else 'gfx:other'
    if kind == 'voice':
        return 'voice:other-sample'
    if kind == 'dsp?' and sw:
        return 'dsp?:control-bits' if sw[0] == '500a' else 'dsp?:mailbox'
    if kind == 'mail>':
        return 'mail>:value'
    return f'{kind}:other'


def learn_patterns():
    ""

    ver = json.load(open(VERDICTS)) if os.path.exists(VERDICTS) else {}
    pats = {}
    for g, chans in ver.items():
        if g.startswith('_') or not isinstance(chans, dict):
            continue
        p = os.path.join(ROOT, 'games', g, 'blackbox.json')
        s = json.load(open(p)) if os.path.exists(p) else {}
        for k, v in chans.items():
            sig = v.get('signature') or difference_signature(k, (s.get('streams') or {}).get(k))
            if sig.endswith(':other') or sig in GENERIC or v.get('verdict') != 'harmless':
                continue
            x = pats.setdefault(sig, {'verdict': 'harmless', 'games': [], 'why': v.get('why', '')[:240]})
            if g not in x['games']:
                x['games'].append(g)
    json.dump(pats, open(PATTERNS, 'w'), indent=1)
    return pats


def auto_verdict(game, kind, st, ver=None, pats=None):
    ""

    ver = ver if ver is not None else (json.load(open(VERDICTS)) if os.path.exists(VERDICTS) else {})
    v = (ver.get(game) or {}).get(kind)
    if v:
        return v.get('verdict', 'open'), v.get('why', '')
    pats = pats if pats is not None else (json.load(open(PATTERNS)) if os.path.exists(PATTERNS) else {})
    sig = difference_signature(kind, st)
    p = pats.get(sig)
    if p and game not in p['games']:
        return 'probably harmless', f"the same kind of difference ({sig}) as in {', '.join(p['games'])}: {p['why']}"
    return 'open', ''


def learn(game):
    ""


    gd = os.path.join(ROOT, 'games', game, 'blackbox')
    facts = json.load(open(FACTS)) if os.path.exists(FACTS) else {}
    f = facts.get(game) or {}
    meta = json.load(open(os.path.join(gd, 'run.json'))) if os.path.exists(os.path.join(gd, 'run.json')) else {}
    if meta.get('seeds') and os.path.exists(meta.get('sentinel', '')):
        vals = collections.defaultdict(set)
        for line in open(meta['sentinel'], errors='replace'):
            if line.startswith('pin '):
                p = line.split()
                if len(p) >= 3:
                    vals[p[1]].add(p[2])
        f['random_state'] = {a: {'values_seen': len(vals.get(a, ())), 'proven': len(vals.get(a, ())) > 2} for a in meta['seeds']}
    rt = json.load(open(os.path.join(gd, 'routines.json'))) if os.path.exists(os.path.join(gd, 'routines.json')) else None
    if rt:
        r0 = f.setdefault('routines', {})
        for x in rt.get('routines', []):
            r0[x['routine']] = {'verdict': x['verdict'], 'name': x.get('name', ''), 'hardware': x.get('hardware', False)}
    w = json.load(open(os.path.join(gd, 'why.json'))) if os.path.exists(os.path.join(gd, 'why.json')) else None
    if w:
        f['state_variables'] = [{'addr': t['addr'], 'name': t.get('name', ''), 'written_by': t.get('written_by', [])} for t in w.get('top', [])[:8]]
    s = json.load(open(os.path.join(ROOT, 'games', game, 'blackbox.json'))) if os.path.exists(os.path.join(ROOT, 'games', game, 'blackbox.json')) else {}
    if (s.get('streams') or {}).get('dvd', {}).get('disc_layout_differs'):
        f['disc_moved'] = True
    if meta.get('start'):
        f.setdefault('starts_run', [])
        if meta['start'] not in f['starts_run']:
            f['starts_run'].append(meta['start'])
    f['when'] = time.strftime('%Y-%m-%d %H:%M')
    facts[game] = f
    json.dump(facts, open(FACTS, 'w'), indent=1)
    return f


def track_record():
    ""


    import glob
    rec = collections.defaultdict(lambda: {'real': 0, 'harmless': 0})
    for p in glob.glob(os.path.join(ROOT, 'config', '*.bugs.json')):
        try:
            d = json.load(open(p))
        except (OSError, ValueError):
            continue
        for b in (d.get('bugs') if isinstance(d, dict) else d) or []:
            if isinstance(b, dict) and isinstance(b.get('blackbox'), dict) and b['blackbox'].get('channel'):
                rec[b['blackbox']['channel']]['real'] += 1
    ver = json.load(open(VERDICTS)) if os.path.exists(VERDICTS) else {}
    for g, chans in ver.items():
        if isinstance(chans, dict) and not g.startswith('_'):
            for k, v in chans.items():
                if v.get('verdict') == 'harmless':
                    rec[k]['harmless'] += 1
    return {k: dict(v, share=round(v['real'] / (v['real'] + v['harmless']), 2) if v['real'] + v['harmless'] else None) for k, v in rec.items()}


def plan(games=None):
    ""



    hist = json.load(open(HISTORY)) if os.path.exists(HISTORY) else {}
    facts = json.load(open(FACTS)) if os.path.exists(FACTS) else {}
    tr = track_record()
    G = [g['cloud'] for g in json.load(open(os.path.join(ROOT, 'config', 'games.json')))['games']]
    out = []
    for g in games or G:
        if not os.path.exists(os.path.join(ROOT, 'games', g, 'launch.json')):
            continue
        h = (hist.get(g) or [{}])[-1]
        if h.get('invalid'):
            continue
        if not h:
            out.append((3.0, g, 'long', 'never compared with Dolphin')); continue
        if h.get('commit') and subprocess.run(['git', 'diff', '--quiet', h['commit'], 'HEAD', '--', 'runtime'], cwd=ROOT).returncode:
            out.append((2.0, g, 'long', f"the engine changed since its last run ({h['commit']})"))
        if os.path.exists(os.path.join(ROOT, 'config', f'{g}.deep.json')) and 'deep' not in (facts.get(g) or {}).get('starts_run', []):
            out = [x for x in out if not (x[1] == g and x[2] == 'long')]
            out.append((2.2, g, 'long --start deep', 'never run past its menus'))
        s = json.load(open(os.path.join(ROOT, 'games', g, 'blackbox.json'))) if os.path.exists(os.path.join(ROOT, 'games', g, 'blackbox.json')) else {}
        open_ = [k for k in s.get('differ', []) if k != 'int' and auto_verdict(g, k, s['streams'].get(k))[0] == 'open']
        w = os.path.join(ROOT, 'games', g, 'blackbox', 'why.json')
        if open_ and (not os.path.exists(w) or os.path.getmtime(w) < os.path.getmtime(os.path.join(ROOT, 'games', g, 'blackbox.json'))):
            best = max((tr.get(k, {}).get('share') or 0.3) for k in open_)
            out.append((1.5 + best, g, 'why', f"open differences: {', '.join(open_)}"))
        elif os.path.exists(w) and not os.path.exists(os.path.join(ROOT, 'games', g, 'blackbox', 'routines.json')):
            out.append((1.5, g, 'routines', 'a why without its routines checked'))
    return sorted(out, key=lambda x: (-x[0], x[1]))


def autopilot(n=3, log=print):
    ""
    done = []
    for score, g, action, why_ in plan()[:n]:
        log(f'blackbox autopilot: {g}: {action} ({why_})')
        try:
            if action.startswith('long'):
                long_run(g, 1800, start='deep' if 'deep' in action else None, log=lambda *a: None)
                sound(g, log=lambda *a: None)
            elif action == 'why':
                why(g, log=lambda *a: None)
            elif action == 'routines':
                routines(g, log=lambda *a: None)
        except Exception as e:
            log(f'blackbox autopilot: {g}: {action} failed: {e}')
            continue
        learn(g)
        done.append((g, action))
    learn_patterns()
    leads(log=log)
    return done


def show(r):
    for k, x in r.items():
        if k.startswith('_'):
            continue
        print(f"  {k:6} {x.get('verdict', ''):10} Sentinel {x['sentinel']:6}  Dolphin {x['dolphin']:6}  agree from the start: {x['agree_from_start']:6}"
              + (f"  match {x['match_share']:.1%}" if x.get('match_share') is not None else '')
              + (f"  reorders {x['reorders']}" if x.get('reorders') else '') + (f"  extra events {x['extras']}" if x.get('extras') else '')
              + (f"  contents the same {x['contents_same']}" if 'contents_same' in x else '')
              + ('  (the two discs keep the files at other places: compared by data)' if x.get('disc_layout_differs') else '')
              + (f"  disc KB both {x['both_kb']}, only Sentinel {x['only_sentinel_kb']}, only Dolphin {x['only_dolphin_kb']}, "
                 f"same place different data {x['data_mismatch']}" if 'both_kb' in x else ''))
        if x.get('first_new_value_difference'):
            f = x['first_new_value_difference']
            print(f"         first new value that differs: the {f['n']}th: Sentinel {f['sentinel']} (field {f['sentinel_field']}), "
                  f"Dolphin {f['dolphin']} (field {f['dolphin_field']})")
        if x.get('first'):
            f = x['first']
            print(f"         first real difference: event {f['index']} (Sentinel field {f['sentinel_field']}, Dolphin field {f['dolphin_field']})")
            for i, (s, d) in enumerate(zip(f['sentinel'] + [''] * 9, f['dolphin'] + [''] * 9)):
                if not s and not d:
                    break
                mark = '  ' if s == d else '!='
                print(f"           {f['from'] + i:6} {s:44} {mark} {d}")
    for k, w in (r.get('_who') or {}).items():
        if w['only_sentinel'] or w['only_dolphin']:
            print(f"  who asked ({k}): only Sentinel: {', '.join(w['only_sentinel']) or '-'}; only Dolphin: {', '.join(w['only_dolphin']) or '-'}")


def _opt(a, k, d=None):
    return a[a.index(k) + 1] if k in a else d


def main(a):
    if len(a) >= 3 and a[0] == 'compare':
        only = _opt(a, '--only').split(',') if '--only' in a else None
        r = compare(a[1], a[2], only, int(_opt(a, '--context', 3)), _opt(a, '--game'))
        show(r)
        if '--json' in a:
            json.dump(r, open(_opt(a, '--json'), 'w'), indent=1)
        return 0
    if len(a) >= 2 and a[0] in ('run', 'long'):
        pad = _opt(a, '--pad')
        if pad and os.path.exists(pad):
            pad = open(pad).read().strip()
        kw = {'anchored': '--no-anchor' not in a, 'same_random': '--no-random' not in a, 'start': _opt(a, '--start'),
              'card_from': _opt(a, '--card-from')}
        rec = _opt(a, '--rec')
        if a[0] == 'long':
            long_run(a[1], int(_opt(a, '--fields', 36000)), pad, '--card' in a, rec, **kw)
            return 0
        out = _opt(a, '--out') or os.path.join(ROOT, 'games', a[1], 'blackbox')
        sp, dp = run(a[1], int(_opt(a, '--fields', 900)), out, pad, '--card' in a, rec, **kw)
        print(f'blackbox: {sp}\n          {dp}')
        show(compare(sp, dp, game=a[1]))
        if out == os.path.join(ROOT, 'games', a[1], 'blackbox'):
            status(a[1])
            import oplearn; print(oplearn.after_quiet('blackbox ' + a[1], [a[1]]), flush=True)
        return 0
    if len(a) >= 2 and a[0] == 'status':
        status(a[1]); return 0
    if len(a) >= 2 and a[0] == 'seeds':
        for ad, what, pc in find_seeds(a[1], detail=True):
            print(f'  {ad:08x}  {what}  (code at {pc:08x} {namer(a[1])(pc) or ""})')
        return 0
    if len(a) >= 2 and a[0] == 'why':
        return 0 if why(a[1], channel=_opt(a, '--channel')) else 1
    if len(a) >= 2 and a[0] == 'frame':
        return 0 if frame(a[1]) else 1
    if len(a) >= 2 and a[0] == 'baseline':
        pad = _opt(a, '--pad')
        for g in (a[1:2] if a[1] != '--all' else sorted(os.listdir(BASE))):
            baseline(g, int(_opt(a, '--fields', 1800)), pad)
        return 0
    if len(a) >= 2 and a[0] == 'regress':
        res = regress_all() if a[1] == '--all' else [regress(a[1])]
        return 1 if any(r['differ'] for r in res) else 0
    if len(a) >= 3 and a[0] == 'bisect':
        print('blackbox bisect: the change is', bisect_change(a[1], a[2], _opt(a, '--bad', 'HEAD'))); return 0
    if len(a) >= 2 and a[0] == 'sound':
        return 0 if sound(a[1]) else 1
    if len(a) >= 2 and a[0] == 'fuzz':
        fuzz(a[1], int(_opt(a, '--seed', 1)), int(_opt(a, '--fields', 3600))); return 0
    if len(a) >= 2 and a[0] == 'pictures':
        pictures(a[1], int(_opt(a, '--every', 300))); return 0
    if len(a) >= 2 and a[0] == 'routines':
        return 0 if routines(a[1], int(_opt(a, '--n', 4))) else 1
    if a and a[0] == 'plan':
        for sc, g, act, why_ in plan():
            print(f'  {sc:4.1f}  {g:18} {act:18} {why_}')
        return 0
    if a and a[0] == 'autopilot':
        autopilot(int(_opt(a, '--n', 3))); return 0
    if len(a) >= 2 and a[0] == 'learn':
        print(json.dumps(learn(a[1]), indent=1)); learn_patterns(); return 0
    if a and a[0] == 'leads':
        leads('--why' in a); return 0
    if a and a[0] == 'library':
        library(int(_opt(a, '--fields', 1800)), _opt(a, '--games').split(',') if '--games' in a else None, '--build' in a,
                start=_opt(a, '--start')); return 0
    if len(a) >= 4 and a[0] == 'padfile':
        imp = os.path.dirname(os.path.dirname(_launch(a[1])['args'][0]))
        s = open(a[2]).read().strip() if os.path.exists(a[2]) else a[2]
        print(padfile(s, imp, a[3])); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
