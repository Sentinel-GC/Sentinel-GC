#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --at --codes --every --name --no-prove --on --out --press --runs --until env: -"""





























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
BASE = 0x80000000
RAM = 0x01800000


def players(game):
    try:
        return json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game)
    except (OSError, ValueError):
        return None


def pl_known(game):
    return bool((players(game) or {}).get('player_list'))


def data_ranges(dol):
    ""
    try:
        h = open(dol, 'rb').read(0x100)
    except OSError:
        return []
    out = []
    for k in range(7, 18):
        addr, size = struct.unpack('>I', h[0x48 + 4 * k:0x4C + 4 * k])[0], struct.unpack('>I', h[0x90 + 4 * k:0x94 + 4 * k])[0]
        if addr and size:
            out.append((addr, addr + size))
    bss, bsz = struct.unpack('>II', h[0xD8:0xE0])
    if bss and bsz:
        out.append((bss, bss + bsz))
    return out


def dol_end(dol):
    from autocheat import dol_end as de
    return de(dol)



def run_game(game, rec, fields, out, press=None, on=None, codes=None, extra=None, limit=600):
    ""
    L = json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))
    out = os.path.abspath(out)
    d = os.path.join(out, 'snaps'); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    env = {k: v for k, v in os.environ.items() if k not in ('REPLAY', 'REC', 'CHEATS_ON', 'CODES_FILE', 'PAD_SCRIPT', 'RAMDUMP')}
    env.update(NOTRACE='1', NODVDTRACE='1', RAMDUMP=f'{d}:@{",".join(map(str, fields))}', RAMDUMP_MAX='100')
    if rec:
        env.update(REPLAY=rec, REPLAY_CONTINUE='1', RR_IGNORE_GX='1')
        if os.path.exists(rec + '.cardA'):
            env['MEMCARD_A'] = rec + '.cardA'
    if press:
        env['PAD_SCRIPT'] = press
    env['CHEATS_ON'] = on or os.devnull
    if codes:
        env['CODES_FILE'] = codes
    env.update(extra or {})
    last = os.path.join(d, f'ram_{max(fields):06d}.bin')
    log = open(os.path.join(out, 'game_log.txt'), 'w')
    p = subprocess.Popen([L.get('exe') or os.path.join(ROOT, 'games', game, game)] + L['args'], cwd=L.get('cwd'), env=env,
                         stdout=subprocess.DEVNULL, stderr=log)
    t0 = time.time()
    while p.poll() is None and not os.path.exists(last) and time.time() - t0 < limit:
        time.sleep(1)
    time.sleep(1.5)
    if p.poll() is None:
        p.kill(); p.wait()
    log.close()
    return {f: os.path.join(d, f'ram_{f:06d}.bin') for f in fields if os.path.exists(os.path.join(d, f'ram_{f:06d}.bin'))}



def search(snaps, fields, at, every, top=12):
    ""
    import numpy as np
    fl = [f for f in fields if f in snaps]
    i0 = max([k for k, f in enumerate(fl) if f < at] or [0])
    found = []


    for (dt, name, step), sign in [(t, sg) for sg in (1, -1) for t in (('>u4', 'u32', every), ('>u2', 'u16', every), ('>f4', 'f32', every / 60), ('>f4', 'f32/30', every / 30))]:
        with np.errstate(all='ignore'):
            A = [np.nan_to_num(np.fromfile(snaps[f], dtype=dt).astype(np.float64), nan=-1e30, posinf=-1e30, neginf=-1e30) for f in fl]
        w = np.dtype(dt).itemsize
        with np.errstate(all='ignore'):
            best = np.zeros(len(A[0]), dtype=np.int32); run = np.zeros(len(A[0]), dtype=np.int32); start = np.full(len(A[0]), -1)
            for k in range(i0, len(A) - 1):
                gap = (fl[k + 1] - fl[k]) / (fl[1] - fl[0]) if len(fl) > 1 else 1
                d = (A[k] - A[k + 1]) * sign
                tol = max(2.0, 0.06 * step * gap) if name in ('u32', 'u16') else 0.15 * step * gap
                ok = (d >= step * gap - tol) & (d <= step * gap + tol) & np.isfinite(d)
                start = np.where(ok & (run == 0), k, start)
                run = np.where(ok, run + 1, 0)
                best = np.maximum(best, run)
            pre = np.ones(len(A[0]), bool)
            for k in range(0, i0):
                pre &= A[k] == A[k + 1]
            if i0 + 1 < len(A) and sign > 0:
                pre &= A[i0 + 1] > A[i0] - 0.5 * step



            if sign > 0:
                rest = (A[i0] == 0) | (A[i0] == A[-1])
            else:
                rest = np.zeros(len(A[0]), bool)
                for j in range(i0, min(i0 + 3, len(A) - 1)):
                    rest |= (A[j + 1] >= 0) & (A[j + 1] <= 2.2 * step) & (A[j + 1] < A[j])
            hit = np.nonzero((best >= 3) & pre & rest)[0]
        for i in hit[:400]:
            series = [float(a[i]) for a in A]
            if sign < 0:
                j = next(j for j in range(i0, min(i0 + 3, len(series) - 1)) if 0 <= series[j + 1] <= 2.2 * step and series[j + 1] < series[j])
                full = series[j + 1]
                pk = max(range(j + 1, len(series)), key=lambda k: series[k])
                ended = pk < len(series) - 1 and series[pk + 1] < series[pk] - step
            else:
                full = max(series[i0:]); ended = True
            if sign < 0 and full < 1:
                full = 1.0
            if not 1 <= full <= 1e6 or (name.startswith('f32') and full > 10000) or full in (0xFFFF, 0xFFFFFFFF, 0x7FFF, 0x7FFFFFFF):
                continue
            found.append({'addr': f'{BASE + int(i) * w:08X}', 'type': name.split('/')[0], 'size': w, 'full': full,
                          'series': series, 'run': int(best[i]), 'dir': 'down' if sign > 0 else 'up', 'ended': bool(ended)})

    out, seen = [], set()

    for c in sorted(found, key=lambda c: (not c.get('ended', True), -c['run'], c['series'][max(0, len(c['series']) - 1)] != 0, c['type'] != 'u32', c['addr'])):
        key = tuple(round(x, 3) for x in c['series'])
        a = int(c['addr'], 16)
        if key in seen or any(o['size'] == 4 and int(o['addr'], 16) <= a < int(o['addr'], 16) + 4 for o in out):
            for o in out:
                if tuple(round(x, 3) for x in o['series']) == key:
                    o.setdefault('copies', []).append(c['addr'])
            continue
        seen.add(key); out.append(c)
    return out[:top]



def follow(w, ch):
    p = int(w[(ch[0] - BASE) // 4])
    for o in ch[1:-1]:
        q = p + o
        if not BASE <= q < BASE + RAM:
            return None
        p = int(w[(q - BASE) // 4])
    return p + ch[-1] if BASE <= p < BASE + RAM else None


def chains(w, a, static_end, depth=3, limit=120):
    ""

    import numpy as np


    rng = [(BASE, static_end)] if isinstance(static_end, int) else static_end
    def is_static(x):
        return any(lo <= x < hi for lo, hi in rng)
    res = []
    level = [(a, [])]
    for d in range(depth):
        nxt = []
        lim = 0x1000
        for t, tail in level:
            near = np.nonzero((w <= t) & (w > t - lim) & (w >= BASE))[0]
            near = near[np.argsort(t - w[near].astype(np.int64), kind='stable')]
            for q in near[:limit]:
                off = int(t - w[q]); qa = BASE + 4 * int(q)
                if is_static(qa):
                    res.append([qa, off] + tail)
                elif d + 1 < depth:
                    nxt.append((qa, [off] + tail))
        level = nxt[:limit * 4]

    out = []
    for ch in res:
        out.append([ch[0]] + ch[1:])
    return sorted(out, key=lambda c: (len(c), sum(c[1:]), c[0]))


def slots(ws, ch, kind):
    ""

    best = None
    for s in range(1, len(ch) - 1):
        o = ch[s]
        def ok(oo):
            c2 = ch[:s] + [oo] + ch[s + 1:]
            return all(follow(w, c2) is not None for w in ws)
        lo = o
        while lo - 4 >= 0 and ok(lo - 4) and o - lo < 4 * 16:
            lo -= 4
        hi = o
        while ok(hi + 4) and hi - lo < 4 * 16:
            hi += 4
        n = (hi - lo) // 4 + 1
        if n >= 2 and (best is None or n > best[2]):
            best = (s, lo, n, (o - lo) // 4)
    return best



def lines_for(ch, c, everyone=False, slot=None):
    full = int(round(c['full']))
    if c['type'] == 'f32':
        val = struct.unpack('>I', struct.pack('>f', c['full']))[0]
    else:
        val = full
    def block(chain):
        L = [f'GECKO 48000000 {chain[0]:08X}', 'GECKO DE000000 80008180']
        for o in chain[1:-1]:
            L += [f'GECKO 58010000 {o:08X}', 'GECKO DE000000 80008180']
        off = chain[-1]
        up = c.get('dir') == 'up'
        if c['size'] == 2:
            L += [f'GECKO {(0x3C000000 if up else 0x3A000000) | off:08X} {(val & 0xFFFF) if up else 0:08X}', f'GECKO {0x12000000 | off:08X} {val & 0xFFFF:08X}']
        else:
            L += [f'GECKO {(0x34000000 if up else 0x32000000) | off:08X} {val if up else 0:08X}', f'GECKO {0x14000000 | off:08X} {val:08X}']
        return L + ['GECKO E0000000 80008000']
    if slot is None:
        return block(ch)
    s, lo, n, _ = slot
    ks = range(n) if everyone else [0]
    return [l for k in ks for l in block(ch[:s] + [lo + 4 * k] + ch[s + 1:])]



def held(snaps, a, size, typ, chain=None):
    ""

    import numpy as np
    out = {}
    for f, p in snaps.items():
        at = a
        if chain:
            at = follow(np.fromfile(p, dtype='>u4').astype(np.uint32), chain)
            if at is None:
                continue
        b = open(p, 'rb'); b.seek(at - BASE); x = b.read(size); b.close()
        out[f] = struct.unpack('>f' if typ == 'f32' else '>H' if size == 2 else '>I', x)[0]
    return out



def agree(cs, cs2, snaps2):
    ""



    import numpy as np
    fl = sorted(snaps2)
    if not fl:
        return []
    ws2 = [np.fromfile(snaps2[f], dtype='>u4').astype(np.uint32) for f in (fl[0], fl[len(fl) // 2], fl[-1])]
    def same(c, d):
        return d['size'] == c['size'] and d['dir'] == c['dir'] and abs(d['full'] - c['full']) <= 0.1 * max(c['full'], 1)
    at2 = {}
    for d in cs2:
        for x in [d['addr']] + d.get('copies', []):
            at2.setdefault(int(x, 16), []).append(d)
    keep = []
    for c in cs:
        if c.get('static'):
            ok = any(same(c, d) for x in [c['addr']] + c.get('copies', []) for d in at2.get(int(x, 16), []))
        elif c.get('chain'):
            ways = [c['chain']]
            if c.get('slot'):
                s, lo, n, _ = c['slot']
                ways = [c['chain'][:s] + [lo + 4 * k] + c['chain'][s + 1:] for k in range(n)]
            ok = any(same(c, d) for ch in ways for w in ws2 for d in at2.get(follow(w, ch) or 0, []))
        else:
            ok = False
        c['agreed'] = ok
        if ok:
            keep.append(c)
    return keep


def test_chain(c):
    ""
    return c['chain']


def find(game, rec, at, until=None, every=40, press=None, on=None, codes=None, name='Timer', out=None, prove=True, runs=2):
    import numpy as np
    until = until or at + 1200
    out = out or tempfile.mkdtemp(prefix=f'timerfind_{game}_')
    os.makedirs(out, exist_ok=True)
    fields = sorted({at - every} | set(range(at, until + 1, every)) | {until})
    print(f'timerfind: run 1 - snapshots at {len(fields)} fields {fields[0]}..{fields[-1]}')
    snaps = run_game(game, rec, fields, out, press, on, codes)
    if len(snaps) < 5:
        print(f'timerfind: only {len(snaps)} snapshot(s) - the run ended early (see {out}/game_log.txt)'); return 2
    cs = search(snaps, fields, at, every)
    if not cs:
        print('timerfind: no countdown starts at that field (try --at a little earlier, or the event did not happen in this run)'); return 1
    L = json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))
    end = dol_end(L['args'][0]); dranges = data_ranges(L['args'][0]) or end
    fl = sorted(snaps)
    ws = [np.fromfile(snaps[f], dtype='>u4').astype(np.uint32) for f in (fl[0], fl[len(fl) // 2], fl[-1])]
    for c in cs:
        a = int(c['addr'], 16)
        if a < end:
            c['chain'] = None; c['static'] = True
            continue
        good = [ch for ch in chains(ws[1], a, dranges) if all(follow(w, ch) == a for w in ws)][:600]



        pl = (players(game) or {}).get('player_list')
        def score(ch):
            if pl and ch[0] == int(pl[0], 16) and len(ch) > 2 and 0 <= ch[1] - int(pl[1], 16) < 4 * 8 and (ch[1] - int(pl[1], 16)) % 4 == 0:
                lo = int(pl[1], 16); n = 1
                while n < 8 and all(follow(w, [ch[0], lo + 4 * n] + ch[2:]) is not None for w in ws):
                    n += 1
                return (False, False, len(ch), sum(ch[1:])), (1, lo, n, (ch[1] - lo) // 4)
            sl = slots(ws, ch, c['type'])
            return (True, not (sl and sl[2] in (2, 4, 8)), len(ch), sum(ch[1:])), sl
        ranked = sorted(((score(ch), ch) for ch in good), key=lambda x: x[0][0])
        c['chain'] = ranked[0][1] if ranked else None
        c['slot'] = ranked[0][0][1] if ranked else None
        c['via_players'] = bool(ranked) and not ranked[0][0][0][0]
        c['other_ways'] = [ch for _, ch in ranked[1:4]]
        print(f'  {c["addr"]} {c["type"]} full {c["full"]:g}, ran {c["run"]} snapshots{" (+%d copies)" % len(c.get("copies", [])) if c.get("copies") else ""}: '
              + (' -> '.join(f'{x:08X}' if i == 0 else f'+{x:X}' for i, x in enumerate(c['chain'])) if c['chain'] else
                 'in the program\'s own memory' if c.get('static') else 'no fixed pointer (moves next session: not offered)')
              + (f'; a list of {c["slot"][2]} at step {c["slot"][0]}, this is number {c["slot"][3] + 1}' if c.get('slot') else ''))
    usable = [c for c in cs if c.get('chain') or c.get('static')]
    if runs >= 2 and usable:
        print('timerfind: run 2 - the same run again (a live run is not repeatable: keep what both runs found)')
        if not os.environ.get('TIMERFIND_KEEP'):
            shutil.rmtree(os.path.join(out, 'snaps'), ignore_errors=True)
        s2 = run_game(game, rec, fields, os.path.join(out, 'run2'), press, on, codes)
        cs2 = search(s2, fields, at, every, top=40) if len(s2) >= 5 else []
        both = agree(usable, cs2, s2)
        for c in usable:
            if not c['agreed']:
                print(f'  {c["addr"]}: run 2 did not find it - left out (one run only: some other clock?)')
        print(f'timerfind: {len(both)} of {len(usable)} found in both runs')
        if not both:
            print('timerfind: nothing both runs agree on (did the event happen in run 2 at the same field? see '
                  f'{out}/run2/game_log.txt; --runs 1 takes run 1 alone)')
            json.dump({'game': game, 'recording': rec, 'at': at, 'every': every, 'candidates': cs}, open(os.path.join(out, 'timers.json'), 'w'), indent=1)
            if not os.environ.get('TIMERFIND_KEEP'):
                shutil.rmtree(os.path.join(out, 'snaps'), ignore_errors=True); shutil.rmtree(os.path.join(out, 'run2', 'snaps'), ignore_errors=True)
            return 1
        usable = both
    rows = []
    for c in usable:
        if c.get('static'):
            a = int(c['addr'], 16) & 0x01FFFFFF
            v = struct.unpack('>I', struct.pack('>f', c['full']))[0] if c['type'] == 'f32' else int(round(c['full']))
            c['lines'] = ([f'GECKO {0x2A000000 | a:08X} 00000000', f'GECKO {0x02000000 | a:08X} {v & 0xFFFF:08X}'] if c['size'] == 2 else
                          [f'GECKO {0x22000000 | a:08X} 00000000', f'GECKO {0x04000000 | a:08X} {v:08X}']) + ['GECKO E2000001 00000000']
        else:
            c['lines'] = lines_for(c['chain'], c, everyone=False, slot=c.get('slot'))
            if c.get('slot'):
                c['lines_everyone'] = lines_for(c['chain'], c, everyone=True, slot=c['slot'])
    if prove and usable:
        c = usable[0]
        cf = os.path.join(out, 'prove_codes.txt'); onf = os.path.join(out, 'prove_on.txt')
        base = open(codes).read() if codes else ''
        test = lines_for(c['chain'], c) if c.get('chain') else c['lines']
        open(cf, 'w').write(base + f'\n${name} (timerfind test) {{at once}}\n' + '\n'.join(test) + '\n')
        open(onf, 'w').write((open(on).read() if on else '') + f'\n{name} (timerfind test)\n')
        if not codes:
            print('timerfind: (no --codes: the proof runs with the test cheat only)')
        print('timerfind: run 2 - the same run with the cheat on')
        s2 = run_game(game, rec, fields, os.path.join(out, 'prove'), press, onf, cf)
        a = int(c['addr'], 16)
        h1 = dict(zip(fl, c['series'])); h2 = held(s2, a, c['size'], c['type'], None if c.get('static') else test_chain(c))
        if c.get('dir') == 'up':
            top = max(h1.values()); gone = [f for f in fl if f > at and h1.get(f, 0) >= 0.5 * top]
            check = [f for f in gone if f in h2]
            ok = bool(check) and top > 4 * c['full'] and all(h2[f] <= c['full'] + 2.5 * every for f in check[-2:])
        else:
            gone = [f for f in fl if f > at and h1.get(f, 1) <= 0.05 * c['full']]
            check = [f for f in gone if f in h2]
            ok = bool(check) and all(h2[f] >= 0.9 * c['full'] for f in check[-2:])
        c['proof'] = {'plain': h1, 'cheat': h2, 'checked_at': check[-2:], 'proven': ok}
        print(f'timerfind: {"PROVEN" if ok else "NOT proven"} - {c["addr"]}: plain run {[int(h1[f]) for f in check[-2:]]}, '
              f'with the cheat {[int(h2[f]) for f in check[-2:]]} at fields {check[-2:]}'
              + ('' if check else ' (the plain run never ran out inside the snapshots: use a later --until)'))
        if c.get('slot') and c['slot'][3] != 0:
            print(f'timerfind: note - the countdown in this run was number {c["slot"][3] + 1} of the list; the "Player 1" cheat '
                  'writes number 1 (the game\'s first slot: usually player 1)')
    with open(os.path.join(out, 'cheats.txt'), 'w') as f:
        for c in usable[:1]:
            if c.get('slot') and not c.get('via_players') and pl_known(game):


                f.write(f'${name} never runs out (every one in the race) {{at once}}\n' + '\n'.join(c['lines_everyone']) + '\n')
            elif c.get('slot'):
                for k in range(c['slot'][2]):
                    one = lines_for(c['chain'], c, slot=(c['slot'][0], c['slot'][1] + 4 * k, 1, 0))
                    if k < 4:
                        f.write(f'${name} never runs out - Player {k + 1} {{at once}}\n' + '\n'.join(one) + '\n')
                f.write(f'${name} never runs out - Everyone {{at once}}\n' + '\n'.join(c['lines_everyone']) + '\n')
            else:
                f.write(f'${name} never runs out {{at once}}\n' + '\n'.join(c['lines']) + '\n')
    json.dump({'game': game, 'recording': rec, 'at': at, 'every': every, 'candidates': cs}, open(os.path.join(out, 'timers.json'), 'w'), indent=1)
    print(f'timerfind: {out}/cheats.txt, {out}/timers.json')
    if not os.environ.get('TIMERFIND_KEEP'):
        for sub in ('snaps', 'prove/snaps', 'run2/snaps'):
            shutil.rmtree(os.path.join(out, sub), ignore_errors=True)
    return 0 if usable and (not prove or usable[0].get('proof', {}).get('proven')) else 1



def selftest():
    import numpy as np
    d = tempfile.mkdtemp(prefix='timerfind_selftest_')
    n = RAM // 4
    fields = [960, 1000, 1040, 1080, 1120, 1160, 1200]
    static_mgr = 0x803CC588
    mgr, kart0, star0 = 0x81487010, 0x81300000, 0x814886F4
    snaps = {}
    for i, f in enumerate(fields):
        w = np.zeros(n, dtype='>u4')
        def put(a, v): w[(a - BASE) // 4] = v
        put(static_mgr, mgr)
        for k in range(8):
            kb = kart0 + 0x1000 * k
            put(mgr + 0xA0 + 4 * k, kb)
            put(kb + 0xD4, star0 + 0x40 * k)
        t = 0 if f < 1000 else max(0, 450 - (f - 1000) - 5)
        a = star0 + 0x40 * 2 + 4
        w[(a - BASE) // 4] = t & 0xFFFF
        put(0x81100000, 1234 + 7 * i)
        put(0x81100010, 0x3F800000)
        put(0x81100020, max(0, 1900 - f))
        put(0x81100030, 500 if f < 1000 else 3 if f == 1200 else 5 + (f - 1000))
        put(0x81100040, f - 900)
        p = os.path.join(d, f'ram_{f:06d}.bin'); w.tofile(p); snaps[f] = p
    bad = []
    cs = search(snaps, fields, 1000, 40)
    hit = [c for c in cs if c['addr'] in (f'{star0 + 0x86:08X}', f'{star0 + 0x84:08X}')]
    if not hit:
        bad.append(f'search: the star countdown was not found ({[c["addr"] for c in cs]})')
    if any(c['addr'] == '81100020' for c in cs):
        bad.append('search: a countdown that ran before the event was taken')
    if any(c['addr'] in ('81100000', '81100040') for c in cs):
        bad.append('search: a counter going up all the time (a clock) was taken')
    up = [c for c in cs if c['addr'] == '81100030']
    if not up or up[0].get('dir') != 'up' or up[0]['full'] != 5:
        bad.append(f'search: the up counter the event resets (the Chain Chomp kind) was not found as "up, hold at 5" ({up})')
    else:
        lu = lines_for([0x803CC588, 0x30, 0x30], up[0])
        if not any(l.startswith('GECKO 34') for l in lu):
            bad.append(f'cheat: an up counter is not held by an "if over its start" line ({lu})')
    if hit:
        c = hit[0]; a = int(c['addr'], 16)
        ws = [np.fromfile(snaps[f], dtype='>u4').astype(np.uint32) for f in (fields[0], fields[3], fields[-1])]
        good = [ch for ch in chains(ws[1], a, 0x80500000) if all(follow(w, ch) == a for w in ws)]
        if not good or good[0][0] != static_mgr or good[0][1:-1] != [0xA8, 0xD4]:
            bad.append(f'pointer: expected 803CC588 -> +A8 -> +D4 (kart 3), got {good[:2]}')
        else:
            sl = slots(ws, good[0], c['type'])
            if not sl or sl[1] != 0xA0 or sl[2] != 8 or sl[3] != 2:
                bad.append(f'list: expected 8 slots from +A0, this one number 3 - got {sl}')
            ln = lines_for(good[0], c, everyone=True, slot=sl)
            if sum(l.startswith('GECKO 58010000 000000') for l in ln) != 16 or 'GECKO E0000000 80008000' not in ln:
                bad.append('cheat: "everyone" is not 8 closed blocks')
            for sz, ty, cond in ((2, 'u16', 'GECKO 3A'), (4, 'u32', 'GECKO 32')):
                ln2 = lines_for(good[0], dict(c, size=sz, type=ty))
                if not any(l.startswith(cond) for l in ln2):
                    bad.append(f'cheat: a {ty} countdown is held always, not only while it runs ({ln2})')
            one = lines_for(good[0], c, slot=sl)
            if not any(l == 'GECKO 58010000 000000A0' for l in one) or not any(l.startswith(('GECKO 3A', 'GECKO 32')) for l in one):
                bad.append(f'cheat: player 1 does not use slot +A0 or has no "while it runs" line ({one})')

    if hit:
        d2 = os.path.join(d, 'run2'); os.makedirs(d2); snaps2 = {}
        for i, f in enumerate(fields):
            w = np.zeros(n, dtype='>u4')
            def put2(a, v): w[(a - BASE) // 4] = v
            put2(static_mgr, mgr)
            for k in range(8):
                put2(mgr + 0xA0 + 4 * k, kart0 + 0x1000 * k); put2(kart0 + 0x1000 * k + 0xD4, star0 + 0x40 * k)
            w[(star0 + 0x40 * 5 + 4 - BASE) // 4] = (0 if f < 1000 else max(0, 450 - (f - 1000) - 5)) & 0xFFFF
            p = os.path.join(d2, f'ram_{f:06d}.bin'); w.tofile(p); snaps2[f] = p
        c = dict(hit[0]); c['chain'] = [static_mgr, 0xA8, 0xD4, int(c['addr'], 16) - (star0 + 0x80)]; c['slot'] = (1, 0xA0, 8, 2)
        u = dict(up[0]) if up else None
        if u:
            u['static'] = True
        keep = agree([c] + ([u] if u else []), search(snaps2, fields, 1000, 40, top=40), snaps2)
        if not c.get('agreed'):
            bad.append('twice: the star (in kart 5 in run 2, kart 3 in run 1) was not kept')
        if u and u.get('agreed'):
            bad.append('twice: a counter only run 1 saw was kept')
    shutil.rmtree(d, ignore_errors=True)
    print('timerfind selftest: ' + ('FAIL ' + '; '.join(bad) if bad else
          'PASS (a countdown started by the event found, one running before it / a counter going up not; the pointer '
          '[[[S] + A8] + D4] walked back; the list of 8 found, this one number 3; player-1 and everyone cheats hold it only while it runs; run twice: the star kept from another kart, a run-1-only counter left out)'))
    return 1 if bad else 0


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a[0] == 'selftest':
        return selftest()
    if a[0] == 'find' and len(a) >= 3:
        def opt(k, d=None, t=str):
            return t(a[a.index(k) + 1]) if k in a else d
        if '--at' not in a:
            print('timerfind find: --at FIELD is needed (the field where the thing starts)'); return 2
        return find(a[1], os.path.abspath(a[2]), opt('--at', t=int), opt('--until', t=int), opt('--every', 40, int), opt('--press'),
                    opt('--on'), opt('--codes'), opt('--name', 'Timer'), opt('--out'), '--no-prove' not in a, opt('--runs', 2, int))
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
