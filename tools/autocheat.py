#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --engine --every --no-live --others --out --rec --top env: -"""

































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
BASE = 0x80000000
RAM_WORDS = 0x01800000 // 4
SNAP_BYTES = 0x01800000
MAXSTEP = 100000



class Stats:
    ""

    def __init__(self, first, field):
        import numpy as np
        self.np = np
        n = first.size
        self.fields = [field]
        self.first = first.copy()
        self.prev = first.copy()
        self.nchg = np.zeros(n, np.uint16)
        self.ndown = np.zeros(n, np.uint16)
        self.nup = np.zeros(n, np.uint16)
        self.nbig = np.zeros(n, np.uint16)
        self.isf = np.ones(n, bool)
        self.isi = np.ones(n, bool)
        self.lo = first.copy(); self.hi = first.copy()
        self.flo = first.view(np.float32).copy(); self.fhi = self.flo.copy()
        self.sig = np.zeros(n, np.uint64)
        self.firstdown = np.full(n, -1, np.int32)
        self.natfirst = np.zeros(n, np.uint16)
        self.downs = None
        self._mark(first)

    def _mark(self, w):
        np = self.np
        f = w.view(np.float32)
        with np.errstate(invalid='ignore', over='ignore'):
            okf = np.isfinite(f) & (np.abs(f) <= 1e7) & ((np.abs(f) >= 1e-3) | (w == 0))
        self.isf &= okf
        self.isi &= w <= MAXSTEP * 10

    def add(self, cur, field):
        np = self.np
        i = len(self.fields) - 1
        self.fields.append(field)
        prev = self.prev
        ch = cur != prev
        idx = np.nonzero(ch)[0]
        if idx.size:
            c, p = cur[idx].astype(np.int64), prev[idx].astype(np.int64)
            d = c - p
            with np.errstate(invalid='ignore', over='ignore'):
                fc, fp = cur[idx].view(np.float32).astype(np.float64), prev[idx].view(np.float32).astype(np.float64)
                fd = fc - fp
            asint = self.isi[idx] & (cur[idx] <= MAXSTEP * 10)
            down = np.where(asint, (d < 0) & (d > -MAXSTEP), np.isfinite(fd) & (fd < 0) & (fd > -MAXSTEP))
            up = np.where(asint, (d > 0) & (d < MAXSTEP), np.isfinite(fd) & (fd > 0) & (fd < MAXSTEP))
            self.nchg[idx] += 1
            self.ndown[idx] += down
            self.nup[idx] += up
            self.nbig[idx] += ~(down | up)
            fd_ = self.firstdown[idx]
            self.firstdown[idx] = np.where((fd_ < 0) & down, i, fd_)
            h = np.uint64(1469598103934665603)
            code = np.where(down, np.uint64(2 * i + 1), np.uint64(2 * i + 2))
            self.sig[idx] = (self.sig[idx] ^ code) * np.uint64(1099511628211)
            del h
            self.lo[idx] = np.minimum(self.lo[idx], cur[idx]); self.hi[idx] = np.maximum(self.hi[idx], cur[idx])
            fv = cur[idx].view(np.float32)
            self.flo[idx] = np.minimum(self.flo[idx], fv); self.fhi[idx] = np.maximum(self.fhi[idx], fv)
            self._mark_idx(cur, idx)
            if self.downs is not None:
                for k in np.nonzero(down)[0]:
                    a = int(idx[k])
                    if a in self.downs:
                        self.downs[a].append(i)
        self.natfirst += (cur == self.first) & (self.nchg > 0)
        self.prev = cur

    def _mark_idx(self, w, idx):
        np = self.np
        f = w[idx].view(np.float32)
        with np.errstate(invalid='ignore', over='ignore'):
            okf = np.isfinite(f) & (np.abs(f) <= 1e7) & ((np.abs(f) >= 1e-3) | (w[idx] == 0))
        self.isf[idx] &= okf
        self.isi[idx] &= w[idx] <= MAXSTEP * 10


def code_mask(dol, n=RAM_WORDS):
    ""
    import numpy as np
    m = np.zeros(n, bool)
    try:
        h = open(dol, 'rb').read(0x100)
    except OSError:
        return m
    for k in range(7):
        off, addr, size = (struct.unpack('>I', h[o + 4 * k:o + 4 * k + 4])[0] for o in (0x00, 0x48, 0x90))
        if addr and size and BASE <= addr < BASE + 0x01800000:
            a = (addr - BASE) // 4
            m[a:a + (size + 3) // 4] = True
    return m


def candidates(S, nint, exclude=None, top=60):
    ""
    np = S.np
    if nint < 3:
        return []
    ok = S.nbig == 0
    if exclude is not None:
        ok &= ~exclude
    ints = S.isi & ok
    flts = S.isf & ok & ~S.isi
    rare = S.nchg <= max(2, int(0.35 * nint))



    with np.errstate(invalid='ignore', over='ignore'):
        fh = S.fhi.astype(np.float64)
        whole = (fh >= 1) & (np.abs(fh - np.round(fh)) < 1e-4)
    res = (S.ndown >= 2) & rare & np.where(S.isi, S.nup <= S.ndown, S.nup * 3 <= S.ndown) & ((ints & (S.first >= 1)) | (flts & (S.flo >= 0) & whole))
    tim = (S.ndown >= max(3, int(0.7 * nint))) & (S.nup <= 1) & (ints | (flts & (S.flo >= 0)))





    with np.errstate(invalid='ignore', over='ignore'):
        atop = np.where(S.isi, S.first == S.hi, S.first.view(np.float32) == S.fhi)
    rch = ~res & ~tim & (S.ndown >= 2) & (S.nup >= 2) & (S.natfirst >= 2) & atop & \
        ((ints & (S.first >= 1)) | (flts & (S.flo >= 0) & whole))
    liv = S.isi & ok & (S.first >= 1) & (S.first <= 9) & (S.ndown == 1) & (S.nup == 0) & (S.nchg == 1) & (S.lo + 1 == S.first)
    out = []
    for kind, mask in (('resource', res), ('timer', tim), ('recharge', rch), ('lives', liv)):
        idx = np.nonzero(mask)[0]
        groups = {}
        for a in idx:
            groups.setdefault((int(S.sig[a]), int(S.ndown[a]), int(S.nup[a])), []).append(int(a))
        for (sig, nd, nu), mem in groups.items():
            a = mem[0]
            isint = bool(S.isi[a])
            v0 = int(S.first[a]) if isint else float(S.first[a:a + 1].view(np.float32)[0])
            lo = int(S.lo[a]) if isint else float(S.flo[a])
            hi = int(S.hi[a]) if isint else float(S.fhi[a])
            score = nd * 2 - nu * 2 + (3 if v0 == hi else 0) + (2 if len(mem) <= 4 else 0) + (6 if isint else 0)
            out.append({'kind': kind, 'addr': f'{BASE + 4 * a:08x}', 'type': 'int' if isint else 'float',
                        'start': v0, 'min': lo, 'max': hi, 'downs': nd, 'ups': nu, 'changes': int(S.nchg[a]),
                        'first_down_interval': int(S.firstdown[a]), 'copies': [f'{BASE + 4 * m:08x}' for m in mem[1:8]],
                        'ncopies': len(mem) - 1, 'score': score})
    order = {'resource': 0, 'recharge': 1, 'lives': 2, 'timer': 3}
    out.sort(key=lambda c: (order[c['kind']], -c['score'], c['addr']))
    keep = {'resource': top, 'timer': top, 'recharge': 20, 'lives': 20}
    seen = {}
    res_ = []
    for c in out:
        seen[c['kind']] = seen.get(c['kind'], 0) + 1
        if seen[c['kind']] <= keep[c['kind']]:
            res_.append(c)
    return res_


def held_value(c):
    ""
    if c['type'] == 'int':
        return int(c['max'] if c['kind'] != 'timer' else c['start']) & 0xFFFFFFFF
    v = c['max'] if c['kind'] != 'timer' else c['start']
    return struct.unpack('>I', struct.pack('>f', float(v)))[0]


def num(v):
    return str(int(v)) if float(v) == int(v) else f'{v:.1f}'


def label(c):
    ""
    btn = c.get('buttons')
    hint = f', goes down when you press {btn}' if btn else ''
    if c['kind'] == 'timer':
        return f'Stop the clock (counted down in your recording{hint})'
    if c['kind'] == 'recharge':
        return f'Keep at {num(c["max"])} (knocked down to {num(c["min"])} and recharged in your recording{hint})'
    if c['kind'] == 'lives':
        return f'Keep at {num(c["max"])} (lost one in your recording)'
    return f'Keep at {num(c["max"])} (fell to {num(c["min"])} in your recording{hint})'



def pad_steps(rec):
    ""
    import rec2pad
    s = rec2pad.script(open(rec, 'rb').read())
    out = []
    for tok in s.split(','):
        f, _, b = tok.partition(':')
        if f.isdigit():
            out.append((int(f), b))
    return out


def presses_in(steps, f0, f1):
    ""
    got, held = set(), set()
    for f, b in steps:
        now = set(x for x in b.split('+') if x)
        if f0 < f <= f1:
            got |= now - held
        held = now
        if f > f1:
            break
    return got


def button_hint(steps, fields, downs):
    ""

    if not steps or len(downs) < 2:
        return None
    count, allc = {}, {}
    for i in range(len(fields) - 1):
        for b in presses_in(steps, fields[i], fields[i + 1]):
            allc[b] = allc.get(b, 0) + 1
            if i in downs:
                count[b] = count.get(b, 0) + 1
    best = [(n, b) for b, n in count.items() if n >= 0.8 * len(downs) and allc[b] <= 3 * n and not b.startswith('S')]
    return max(best)[1] if best else None


def launch(game):
    return json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))


def start_field(game, rec, out):
    ""
    if not os.path.exists(rec + '.state'):
        return 0
    log = subprocess.run([sys.executable, os.path.join(TOOLS, 'replay.py'), game, rec, '--engine', 'auto', '--out', out + '_probe',
                          '--env', 'RUN_SECONDS=3'], capture_output=True, text=True).stdout
    m = re.search(r'from the save state \(VI field (\d+)', log)
    return int(m.group(1)) if m else 0


def replay(game, rec, out, env):
    ""
    cmd = [sys.executable, os.path.join(TOOLS, 'replay.py'), game, rec, '--engine', 'auto', '--out', out]
    for k, v in env.items():
        cmd += ['--env', f'{k}={v}']
    p = subprocess.run(cmd, capture_output=True, text=True)
    st = os.path.join(out, 'replay_stream.txt')
    return p.stdout + p.stderr + (open(st, errors='replace').read() if os.path.exists(st) else '')


def end_of(text):
    if re.search(r'END of recording', text):
        return 'END', None
    m = re.search(r'\[replay\] DIVERGED[^\n]*', text)
    if m:
        f = re.findall(r'(?:VI )?field (\d+)', m.group(0))
        return 'DIVERGED', int(f[-1]) if f else None
    m = re.search(r'TIMEOUT[^\n]*VI field (\d+)', text)
    return ('TIMEOUT', int(m.group(1))) if m else ('?', None)



def find(game, rec, every=30, out=None):
    import numpy as np
    out = out or f'/tmp/autocheat_{game}_{os.path.splitext(os.path.basename(rec))[0]}'
    snapd = out + '/snaps'
    shutil.rmtree(snapd, ignore_errors=True); os.makedirs(snapd)
    import valuefind
    hdr = open(rec, 'rb').read(4096).decode('latin1', 'replace')
    m = re.search(r'engine ([0-9a-f]{7})', hdr)
    if m and os.path.isdir(os.path.join('/home/user/engines', m.group(1))):
        valuefind.inject(os.path.join('/home/user/engines', m.group(1)))
    f0 = start_field(game, rec, out)
    cmd = [sys.executable, os.path.join(TOOLS, 'replay.py'), game, rec, '--engine', 'auto', '--out', out + '/replay',
           '--env', f'RAMDUMP={snapd}:{f0 + 5}:{every}', '--env', 'RAMDUMP_MAX=100000']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    S, done = None, 0
    t0 = time.time()

    def ready(final):
        fs = sorted((int(re.search(r'(\d+)', f).group(1)), f) for f in os.listdir(snapd) if re.match(r'ram_\d+\.bin$', f))
        return fs if final else fs[:-1]
    while True:
        alive = p.poll() is None
        for fld, f in ready(not alive):
            path = os.path.join(snapd, f)
            if os.path.getsize(path) != SNAP_BYTES:
                if alive:
                    break
                os.remove(path); continue
            w = np.fromfile(path, dtype='>u4').astype(np.uint32)
            os.remove(path)
            if S is None:
                S = Stats(w, fld)
            else:
                S.add(w, fld)
            done += 1
        if not alive:
            break
        time.sleep(0.5)
    log = p.stdout.read()
    end = end_of(log)
    if S is None or len(S.fields) < 4:
        print(f'autocheat find: {done} snapshot(s) - too few (replay: {end})'); return None
    L = launch(game)
    excl = code_mask(L['args'][0])
    nint = len(S.fields) - 1
    cs = candidates(S, nint, excl)


    steps = pad_steps(rec)
    for c in cs:
        c['first_down_field'] = S.fields[c['first_down_interval']] if c['first_down_interval'] >= 0 else None
        c['hold_from'] = S.fields[max(0, c['first_down_interval'])]
    res = {'game': game, 'recording': os.path.basename(rec), 'every': every, 'snapshots': done, 'fields': [S.fields[0], S.fields[-1]],
           'replay': end[0], 'candidates': cs, 'took_s': round(time.time() - t0)}
    if steps and cs:
        hint_pass(game, rec, out, every, f0, cs, steps)
    json.dump(res, open(os.path.join(out, 'candidates.json'), 'w'), indent=1)
    print(f'autocheat find: {done} snapshots (fields {S.fields[0]}-{S.fields[-1]}), replay {end[0]}; {len(cs)} candidate(s) -> {out}/candidates.json')
    for c in cs[:20]:
        print(f'  {c["kind"]:8} {c["addr"]} {c["type"]:5} {c["start"]} -> min {c["min"]} max {c["max"]}  downs {c["downs"]} ups {c["ups"]}'
              f'  copies {c["ncopies"]}{"  press " + c["buttons"] if c.get("buttons") else ""}')
    return res


def hint_pass(game, rec, out, every, f0, cs, steps):
    ""
    import numpy as np
    snapd = out + '/snaps2'
    shutil.rmtree(snapd, ignore_errors=True); os.makedirs(snapd)
    addrs = [(int(c['addr'], 16) - BASE) // 4 for c in cs]
    cmd = [sys.executable, os.path.join(TOOLS, 'replay.py'), game, rec, '--engine', 'auto', '--out', out + '/replay2',
           '--env', f'RAMDUMP={snapd}:{f0 + 5}:{every}', '--env', 'RAMDUMP_MAX=100000']
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    series, fields = [], []
    while True:
        alive = p.poll() is None
        fs = sorted((int(re.search(r'(\d+)', f).group(1)), f) for f in os.listdir(snapd) if re.match(r'ram_\d+\.bin$', f))
        for fld, f in (fs if not alive else fs[:-1]):
            path = os.path.join(snapd, f)
            if os.path.getsize(path) != SNAP_BYTES:
                if alive:
                    break
                os.remove(path); continue
            w = np.fromfile(path, dtype='>u4')
            series.append([int(w[a]) for a in addrs]); fields.append(fld)
            os.remove(path)
        if not alive:
            break
        time.sleep(0.5)
    for j, c in enumerate(cs):
        downs = set()
        for i in range(len(series) - 1):
            a, b = series[i][j], series[i + 1][j]
            if c['type'] == 'float':
                a, b = struct.unpack('>f', struct.pack('>I', a))[0], struct.unpack('>f', struct.pack('>I', b))[0]
            if b < a:
                downs.add(i)
        c['buttons'] = button_hint(steps, fields, downs)



def prove(game, rec, top=12, out=None, others=()):
    out = out or f'/tmp/autocheat_{game}_{os.path.splitext(os.path.basename(rec))[0]}'
    cj = json.load(open(os.path.join(out, 'candidates.json')))
    if cj['replay'] != 'END':
        print(f'autocheat prove: the plain replay did not reach its end ({cj["replay"]}) - nothing can be proven'); return None
    proven, tried, never = [], [], 0
    for c in cj['candidates'][:top]:
        if c['first_down_field'] is None:
            continue
        d = os.path.join(out, f'prove_{c["addr"]}')
        os.makedirs(d, exist_ok=True)
        cf = os.path.join(d, 'codes.txt')
        open(cf, 'w').write(f'$hold {c["addr"]}\nGECKO {int(c["addr"], 16) & 0x01FFFFFF | 0x04000000:08X} {held_value(c):08X}\n')
        on = os.path.join(d, 'on.txt')
        open(on, 'w').write('')
        env = {'CODES_FILE': cf, 'CHEATS_ON': on, 'CHEAT_TEST_SWITCH': f'{c["hold_from"]}:0:1',
               'CHEAT_TEST_IN_REPLAY': '1'}


        txt = replay(game, rec, os.path.join(d, 'replay'), env)
        e, at = end_of(txt)
        sw = re.search(r'\[codes\] hold [0-9a-f]+: (?:switched on at|active from) VI field (\d+)', txt)
        ok = e == 'DIVERGED' and at is not None and bool(sw)
        c['proof'] = {'replay': e, 'diverged_at': at, 'held': f'{held_value(c):08x}', 'held_from': int(sw.group(1)) if sw else None}
        tried.append(c)
        if not sw:
            never += 1
        print(f'  {c["addr"]} {c["kind"]}: held {held_value(c):08x} from field {c["hold_from"]} -> {e}{" at " + str(at) if at else ""}'
              f'{"  PROVEN" if ok else ""}')
        if ok:
            c['label'] = label(c)
            proven.append(c)
    if tried and never == len(tried):


        print(f'autocheat prove: FAIL - none of the {len(tried)} held codes switched on in the replay (no "[codes] hold ...: '
              'switched on" line): nothing was tested'); return None
    heap = [c for c in proven if int(c['addr'], 16) >= dol_end(launch(game)['args'][0])]
    if heap:
        pointers(game, rec, out, cj, heap, others)
    json.dump({'game': game, 'recording': cj['recording'], 'proven': proven, 'tried': tried}, open(os.path.join(out, 'proven.json'), 'w'), indent=1)
    print(f'autocheat prove: {len(proven)} of {len(tried)} proven -> {out}/proven.json')
    return proven


def dol_end(dol):
    ""

    try:
        h = open(dol, 'rb').read(0x100)
    except OSError:
        return 0x80500000
    end = 0
    for k in range(18):
        addr, size = struct.unpack('>I', h[0x48 + 4 * k:0x4C + 4 * k])[0], struct.unpack('>I', h[0x90 + 4 * k:0x94 + 4 * k])[0]
        if addr and size:
            end = max(end, addr + size)
    bss, bsz = struct.unpack('>II', h[0xD8:0xE0])
    return max(end, bss + bsz) or 0x80500000


def chains(w, a, static_end, limit=400):
    ""

    import numpy as np
    ns = (static_end - BASE) // 4
    near = (w <= a) & (w > a - 0x1000) & (w >= BASE)
    out = [[BASE + 4 * int(i), int(a - w[i])] for i in np.nonzero(near[:ns])[0][:limit]]
    for q in np.nonzero(near)[0][:limit]:
        qa = BASE + 4 * int(q)
        s1 = np.nonzero((w[:ns] <= qa) & (w[:ns] > qa - 0x200) & (w[:ns] >= BASE))[0][:8]
        out += [[BASE + 4 * int(i), int(qa - w[i]), int(a - w[q])] for i in s1]
    return sorted(out, key=lambda c: (len(c), c[-1], c[1] if len(c) > 2 else 0))


def follow(w, ch):
    ""
    p = int(w[(ch[0] - BASE) // 4])
    for o in ch[1:-1]:
        q = p + o
        if not BASE <= q < BASE + 0x01800000:
            return None
        p = int(w[(q - BASE) // 4])
    return p + ch[-1] if BASE <= p < BASE + 0x01800000 else None


def player_offset(ws, ow, chain, a, pl):
    ""



    pc = [int(pl['list'], 16), int(pl['first'], 16), 0]
    p1 = follow(ws[0], pc)
    if not p1 or not 0 <= a - p1 < int(pl.get('max_offset', '8000'), 16):
        return None, []
    offs = set()
    for w in list(ws) + list(ow):
        t, q = (follow(w, chain) if chain else None), follow(w, pc)
        offs.add((t - q) if t and q else None)
    seen = sorted(o for o in offs if o is not None)
    return (a - p1 if ow and offs == {a - p1} else None), seen


def pointers(game, rec, out, cj, heap, others=()):
    ""



    import numpy as np
    d = os.path.join(out, 'ptr'); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    f1, f2 = cj['fields']
    at = sorted({f1 + (f2 - f1) * k // 5 for k in range(6)})
    replay(game, rec, os.path.join(out, 'ptr_replay'), {'RAMDUMP': f'{d}:@{",".join(map(str, at))}'})
    ps = sorted(f for f in os.listdir(d) if f.startswith('ram_'))
    if len(ps) < 2:
        print('autocheat prove: no snapshots for the pointer search'); return
    ws = [np.fromfile(os.path.join(d, f), dtype='>u4').astype(np.uint32) for f in ps]
    ow = [np.fromfile(f, dtype='>u4').astype(np.uint32) for f in others]
    end = dol_end(launch(game)['args'][0])
    pl = players(game)
    for c in heap:
        a = int(c['addr'], 16)
        good = [ch for ch in chains(ws[0], a, end) if all(follow(w, ch) == a for w in ws[1:])
                and all((t := follow(w, ch)) and int(w[(t - BASE) // 4]) for w in ow)]
        c['pointer'] = good[0] if good else None
        if pl:
            off, offs = player_offset(ws, ow, good[0] if good else None, a, pl)
            if off is not None:
                c['player_offset'] = off
            elif offs:
                print(f'  {c["addr"]}: offset from player 1 not the same everywhere ({offs[:4]}'
                      f'{"" if ow else ", no other recording to check"}) - no per-player cheat')
        print(f'  {c["addr"]}: pointer {" -> ".join(f"{x:08x}" if i == 0 else f"+{x:x}" for i, x in enumerate(good[0])) if good else "none found (not offered)"}')
    shutil.rmtree(d, ignore_errors=True)


def event_rate_ok(ran, held):
    ""
    return ran > 0 and 0 < held <= ran / 20


def live_check(game, rec, codes_file, secs=40):
    ""
    L = launch(game)
    if not os.path.exists(L['exe']):
        print(f'  live check: {game} is not built here - nothing kept'); return set()
    import rec2pad
    env = dict(os.environ, CODES_FILE=codes_file, RUN_SECONDS=str(secs), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy',
               NOTRACE='1', NODVDTRACE='1', PAD_SCRIPT=rec2pad.script(open(rec, 'rb').read()),
               MEMCARD_A=os.path.join('/tmp', f'autocheat_live_{game}.raw'))
    for k in ('REPLAY', 'REC', 'CHEATS_ON'):
        env.pop(k, None)
    if os.path.exists(rec + '.state'):
        env['STATE_LOAD'] = rec + '.state:1'
    if os.path.exists(rec + '.cardA'):
        shutil.copyfile(rec + '.cardA', env['MEMCARD_A'])
    try:
        r = subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, capture_output=True, text=True, errors='replace',
                           timeout=secs * 8 + 300)
        log = r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        print('  live check: the game did not finish - nothing kept'); return set()
    keep = set()



    for name, ran, held in re.findall(r'\[stats\] code (.+?): ran (\d+) field\(s\), the game changed its value (\d+) time', log):
        ok = event_rate_ok(int(ran), int(held))
        print(f'  live check: {name}: ran {ran} fields, the game changed it {held} time(s)'
              f'{"" if ok else " - NOT kept (" + ("never changed" if not int(held) else "changes continuously, not at events") + ")"}')
        if ok:
            keep.add(name)
    return keep


def players(game):
    ""
    try:
        return json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game)
    except (OSError, ValueError):
        return None


def codes(game, out=None, rec=None, live=True):
    out = out or sorted(d for d in os.listdir('/tmp') if d.startswith(f'autocheat_{game}_'))
    out = out if isinstance(out, str) else os.path.join('/tmp', out[-1])
    pj = json.load(open(os.path.join(out, 'proven.json')))
    lines = []
    try:
        end = dol_end(launch(game)['args'][0])
    except (OSError, ValueError, KeyError):
        end = 0x80500000
    pl = players(game)
    for c in pj['proven']:
        a = int(c['addr'], 16)
        ch = c.get('pointer')
        if a >= end and not ch:
            continue
        nm = (pl or {}).get('names', {}).get(c['addr'].lower())
        if nm:
            c['label'] = nm
        lines.append(f'${c["label"]} {{found by Sentinel}}')
        if not ch:
            lines.append(f'GECKO {a & 0x01FFFFFF | 0x04000000:08X} {held_value(c):08X}')
        else:
            lines += [f'GECKO 48000000 {ch[0]:08X}', 'GECKO DE000000 80008180']
            for o in ch[1:-1]:
                lines += [f'GECKO 58010000 {o:08X}', 'GECKO DE000000 80008180']
            lines += [f'GECKO {0x14000000 | ch[-1]:08X} {held_value(c):08X}', 'GECKO E0000000 80008000']
    os.makedirs(os.path.join(ROOT, 'config', 'autocheats'), exist_ok=True)
    dst = os.path.join(ROOT, 'config', 'autocheats', game + '.txt')
    head = f'# found by tools/autocheat.py from {pj["recording"]} (each proven: held, the replay diverged = the game used it)\n'
    open(dst, 'w').write(head + '\n'.join(lines) + '\n' if lines else '')
    if live and rec and lines:
        keep = live_check(game, rec, dst)
        blocks, cur = [], None
        for l in lines:
            if l.startswith('$'):
                cur = [l]; blocks.append(cur)
            else:
                cur.append(l)
        kept = [b for b in blocks if b[0][1:].rsplit(' {', 1)[0] in keep]
        for b in blocks:
            if b not in kept:
                print(f'  live check: dropped {b[0][1:]}')
        lines = [l for b in kept for l in b]
        open(dst, 'w').write(head + '\n'.join(lines) + '\n' if lines else '')



    perp = []
    kept_names = {l[1:].rsplit(' {', 1)[0] for l in lines if l.startswith('$')}
    if pl:
        for c in pj['proven']:
            po = c.get('player_offset')
            if po is None or c['label'] not in kept_names:
                continue
            for who in list(range(pl['count'])) + ['all']:
                perp.append(f'${c["label"]} - {"Everyone" if who == "all" else "Player " + str(who + 1)} {{found by Sentinel}}')
                for i in (range(pl['count']) if who == 'all' else [who]):
                    perp += [f'GECKO 48000000 {int(pl["list"], 16):08X}', 'GECKO DE000000 80008180',
                              f'GECKO 58010000 {int(pl["first"], 16) + pl["stride"] * i:08X}', 'GECKO DE000000 80008180',
                              f'GECKO {0x14000000 | po:08X} {held_value(c):08X}', 'GECKO E2000002 00000000']
                perp.append('GECKO E0000000 80008000')
    if perp:


        per = {l[1:].rsplit(' - ', 1)[0] for l in perp if l.startswith('$')}
        blocks, cur = [], None
        for l in lines:
            if l.startswith('$'):
                cur = [l]; blocks.append(cur)
            elif cur is not None:
                cur.append(l)
        lines = [l for b in blocks if b[0][1:].rsplit(' {', 1)[0] not in per for l in b]
        lines += perp
        open(dst, 'w').write(head + '\n'.join(lines) + '\n')
    if not lines and os.path.exists(dst):
        os.remove(dst)
    print(f'autocheat codes: {sum(1 for l in lines if l.startswith("$"))} cheat(s) from {len(pj["proven"])} proven value(s) -> {dst}')
    return dst



def selftest():
    import numpy as np
    rng = np.random.default_rng(1)
    n = 4096
    base = rng.integers(0, 2**32, n, dtype=np.uint64).astype(np.uint32)
    base[:] = (0x12345678 ^ (np.arange(n, dtype=np.uint64) * 2654435761 % (2**32))).astype(np.uint32)
    snaps = []
    H, AM, TM, POS, CNT, CP, PTR, CODE, FH, EASE = 10, 20, 30, 40, 50, 60, 70, 5, 80, 90
    hp, ammo, tm, pos, cnt, ptr = 100, 50, 3600, 10.0, 5, 0x80401000
    fh, ease = 100.0, 1.6083
    SH, LV, CYC, THR = 210, 220, 230, 240
    sh, lv, thr = 92.0, 3, 50.0
    for i in range(40):
        w = base.copy()
        if i in (5, 9, 14, 30):
            hp -= 10
        if i == 20:
            hp = 100
        if i % 6 == 3:
            ammo -= 1
        tm -= 30
        pos += float(np.sin(i)) * 3
        if i % 5 == 2:
            cnt += 7
        if i % 4 == 0:
            ptr += 0x40
        w[H], w[AM], w[TM], w[CNT], w[CP], w[PTR] = hp, ammo, tm, cnt, hp, ptr
        if i in (7, 21, 33):
            fh -= 12.5
        if i in (3, 8, 12, 17, 25, 31):
            ease -= 0.05
        w[POS] = np.array([pos], np.float32).view(np.uint32)[0]
        w[FH] = np.array([fh], np.float32).view(np.uint32)[0]
        w[EASE] = np.array([ease], np.float32).view(np.uint32)[0]
        if i in (6, 18, 27):
            sh -= 30.0
        elif sh < 92.0:
            sh = min(92.0, sh + 10.0)
        if i == 24:
            lv -= 1
        w[SH] = np.array([sh], np.float32).view(np.uint32)[0]
        w[LV] = lv
        thr += -2.5 if i % 3 == 1 else 1.0 if i % 3 == 2 else 0.0
        w[THR] = np.array([thr], np.float32).view(np.uint32)[0]
        w[CYC] = i % 7
        w[CODE] = 60 - i // 6
        w[100:200] = rng.integers(0, 2**32, 100, dtype=np.uint64).astype(np.uint32)
        snaps.append(w)
    S = Stats(snaps[0], 0)
    for i, w in enumerate(snaps[1:], 1):
        S.add(w, i * 30)
    excl = np.zeros(n, bool); excl[CODE] = True
    cs = candidates(S, len(snaps) - 1, excl)
    got = {(c['kind'], int(c['addr'], 16)) for c in cs}
    want = {('resource', BASE + 4 * H), ('resource', BASE + 4 * AM), ('timer', BASE + 4 * TM), ('resource', BASE + 4 * FH),
            ('recharge', BASE + 4 * SH), ('lives', BASE + 4 * LV)}
    bad = []
    for k in want:
        if k not in got:
            bad.append(f'missed {k[0]} at {k[1]:08x}')
    shc = next((c for c in cs if c['addr'] == f'{BASE + 4 * SH:08x}'), None)
    if shc and (held_value(shc) != 0x42B80000 or 'recharged' not in label(shc)):
        bad.append(f'shield entry: held {held_value(shc):08x}, label {label(shc)}')
    lvc = next((c for c in cs if c['addr'] == f'{BASE + 4 * LV:08x}'), None)
    if lvc and held_value(lvc) != 3:
        bad.append(f'lives entry: held {held_value(lvc)}')
    for a, what in ((POS, 'position'), (CYC, 'cycling counter'), (THR, 'value that never returns to its start (no recharge)'), (CNT, 'counter'), (EASE, 'easing float (no whole-number top)'), (PTR, 'pointer'), (CODE, 'code word'), (CP, 'copy (must be one entry with the health)')):
        if any(int(c['addr'], 16) == BASE + 4 * a for c in cs):
            bad.append(f'{what} at {BASE + 4 * a:08x} listed')
    hpc = next((c for c in cs if c['addr'] == f'{BASE + 4 * H:08x}'), None)
    if hpc and (hpc['ncopies'] != 1 or hpc['max'] != 100 or held_value(hpc) != 100):
        bad.append(f'health entry: {hpc}')
    if any(BASE + 400 <= int(c['addr'], 16) < BASE + 800 for c in cs):
        bad.append('noise words listed')


    steps = []
    for i in range(10):
        steps += [(30 * i + 5, 'Z'), (30 * i + 8, '')]
        if i in (1, 4, 7):
            steps += [(30 * i + 15, 'B'), (30 * i + 18, '')]
    fields = [i * 30 for i in range(11)]
    hint = button_hint(steps, fields, {1, 4, 7})
    if hint != 'B':
        bad.append(f'button hint {hint} (want B)')
    if button_hint(steps, fields, {2, 5}) is not None:
        bad.append('button hint given where no button lines up')
    c = {'kind': 'resource', 'type': 'float', 'start': 75.0, 'max': 100.0, 'addr': '80001000'}
    if held_value(c) != 0x42C80000:
        bad.append(f'float held value {held_value(c):08x}')

    if not event_rate_ok(2385, 19) or event_rate_ok(2372, 659) or event_rate_ok(2385, 0):
        bad.append('live check rate rule')

    e = end_of('[replay] field 42600 matches the recording\n[replay] DIVERGED: checkpoint field 42651/42651, polls 1/1, GX output DIFFERENT at VI field 42651 (record 71176)\n')
    if e != ('DIVERGED', 42651):
        bad.append(f'divergence line read as {e}')
    if end_of('[replay] END of recording (record 9)') != ('END', None):
        bad.append('END line not read')

    w = np.zeros(RAM_WORDS, np.uint32)
    w[(0x80400100 - BASE) // 4] = 0x80900000; w[(0x80900040 - BASE) // 4] = 0x80A00000
    w[(0x80400200 - BASE) // 4] = 0x80A00100
    chs = chains(w, 0x80A00188, 0x80500000)
    if [0x80400200, 0x88] not in chs or [0x80400100, 0x40, 0x188] not in chs or chs[0] != [0x80400200, 0x88]:
        bad.append(f'pointer chains {[[hex(x) for x in c] for c in chs[:4]]}')
    w2 = w.copy(); w2[(0x80400200 - BASE) // 4] = 0x80B00000
    if follow(w2, [0x80400200, 0x88]) == 0x80A00188 or follow(w2, [0x80400100, 0x40, 0x188]) != 0x80A00188:
        bad.append('follow: a chain that moved still counts / a good one does not')

    def mem(pairs):
        w = np.zeros(0x200000 // 4, dtype=np.uint32)
        for a, v in pairs:
            w[(a - BASE) // 4] = v
        return w
    pl = {'list': '80001000', 'first': '18', 'max_offset': '8000'}
    s1 = mem([(0x80001000, 0x80100000), (0x80100018, 0x80120000), (0x80002000, 0x80125000), (0x80125000 + 0x140, 0x80125000)])
    s2 = mem([(0x80001000, 0x80100000), (0x80100018, 0x80120000), (0x80002000, 0x80125000), (0x80125000 + 0x140, 0x80125000)])
    other_same = mem([(0x80001000, 0x80100400), (0x80100418, 0x80140000), (0x80002000, 0x80145000), (0x80145000 + 0x140, 0x80145000)])
    other_diff = mem([(0x80001000, 0x80100400), (0x80100418, 0x80140000), (0x80002000, 0x80170000), (0x80170000 + 0x140, 0x80170000)])
    ch = [0x80002000, 0x140, 0x30]
    a = 0x80125030
    if player_offset([s1, s2], [other_same], ch, a, pl)[0] != 0x5030:
        bad.append('per-player offset: the same offset in another session not accepted')
    if player_offset([s1, s2], [other_diff], ch, a, pl)[0] is not None:
        bad.append('per-player offset: a different offset in another session accepted (02 #374)')
    if player_offset([s1, s2], [], ch, a, pl)[0] is not None:
        bad.append('per-player offset: accepted with no other session to check')
    print('autocheat selftest: ' + ('FAIL ' + '; '.join(bad) if bad else
          f'PASS (health / ammo / timer / float health / recharging shield / lives found; position, counter, easing float, pointer, code word, noise not listed; the copy is one entry; button hint B; divergence line; pointer chains; live check keeps event changes only; '
          f'{len(cs)} candidate(s))'))
    return 1 if bad else 0


def main(a):
    if not a or a[0] not in ('find', 'prove', 'codes', 'selftest'):
        print(__doc__); return 2
    try:
        import numpy
    except ImportError:
        sys.stderr.write('autocheat.py: error: numpy is not installed\n'); return 2
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    if a[0] == 'selftest':
        return selftest()
    if a[0] == 'find':
        r = find(a[1], a[2], int(opt('--every', 30)), opt('--out'))
        return 0 if r and r['candidates'] else 1
    if a[0] == 'prove':
        r = prove(a[1], a[2], int(opt('--top', 12)), opt('--out'), [x for x in (opt('--others') or '').split(',') if x])
        return 0 if r else 1
    codes(a[1], opt('--out'), opt('--rec'), '--no-live' not in a)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
