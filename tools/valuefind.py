#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --aram --at --depth --engine --event --every --out --ram --steps --top --up env: -"""

























import json
import os
import re
import shutil
import struct
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
BASE = 0x80000000
STATIC_END = 0x80500000


def snaps(d, kind='ram'):
    fs = sorted(f for f in os.listdir(d) if re.match(kind + r'_(\d+)\.bin$', f))
    return [(int(re.search(r'(\d+)', f).group(1)), os.path.join(d, f)) for f in fs]


def load(d, kind='ram'):
    import numpy as np
    s = snaps(d, kind)
    if len(s) < 2:
        raise SystemExit(f'valuefind.py: error: fewer than 2 {kind}_<field>.bin snapshots in {d}')
    return [f for f, _ in s], np.stack([np.fromfile(p, dtype='>u4') for _, p in s])


def label(before, after):
    ""
    vals = [before, after]
    if all(BASE <= v < BASE + 0x01800000 for v in vals if v):
        return 'pointer'
    if all(v < 0x10000 for v in vals):
        return 'flag' if all(v in (0, 1) for v in vals) else 'count'
    f = [struct.unpack('>f', struct.pack('>I', v))[0] for v in vals]
    if all(v == 0 or 1e-6 < abs(x) < 1e7 for v, x in zip(vals, f)):
        return 'float'
    return 'value'


def show(v, kind):
    if kind == 'float':
        return f'{struct.unpack(">f", struct.pack(">I", v))[0]:.4g}'
    return f'{v}' if kind in ('flag', 'count') else f'{v:08x}'


def find(d, events, top=40, kind='ram'):
    import numpy as np
    fields, M = load(d, kind)
    ch = M[1:] != M[:-1]
    n = ch.sum(0)
    iv = []
    for e in events:
        k = next((i for i in range(len(fields) - 1) if fields[i] < e <= fields[i + 1]), None)
        if k is None:
            raise SystemExit(f'valuefind.py: error: event {e} is outside the snapshots ({fields[0]}..{fields[-1]})')
        iv.append(k)
    want = np.zeros(len(fields) - 1, bool); want[iv] = True
    hit = np.where(ch[iv].all(0) & (n == len(set(iv))))[0]
    rows = []
    hs = np.sort(hit)
    for w in hit:
        b, a = int(M[iv[0], w]), int(M[iv[0] + 1, w])
        k = label(b, a)


        crowd = int(np.searchsorted(hs, w + 16) - np.searchsorted(hs, w - 16)) - 1
        rows.append((0 if k in ('flag', 'count') else 1 if k == 'float' else 2, min(crowd, 8), BASE + 4 * int(w), b, a, k,
                     [show(int(M[i, w]), k) for i in range(len(fields))]))
    rows.sort()
    rows = [(r[0],) + r[2:] for r in rows]
    print(f'valuefind {d}: {len(fields)} snapshots ({fields[0]}..{fields[-1]}), event interval(s) '
          f'{", ".join(f"{fields[k]}-{fields[k + 1]}" for k in iv)}: {len(rows)} word(s) changed there and nowhere else')
    for _, addr, b, a, k, hist in rows[:top]:
        where = 'fixed' if addr < STATIC_END else 'heap'
        print(f'  {addr:08x} {where:5s} {k:7s} {show(b, k)} -> {show(a, k)}')
    return rows


def path(d, addr, depth=2, kind='ram'):
    ""
    import numpy as np
    fields, M = load(d, kind)
    last = M[-1]
    out = []
    targets = [(addr, [])]
    for step in range(depth):
        nxt = []
        for t, chain in targets:
            near = np.where((last <= t) & (last > t - 0x400) & (last >= BASE))[0]
            for w in near[:200]:
                at = BASE + 4 * int(w)
                ofs = t - int(last[w])
                stable = bool((M[:, w] == M[-1, w]).all())
                link = chain + [(at, ofs, stable)]
                if at < STATIC_END:
                    out.append(link)
                else:
                    nxt.append((at, link))
        targets = nxt[:50]
    print(f'valuefind path {addr:08x}: {len(out)} fixed starting point(s)')
    for link in out[:20]:
        s = ' -> '.join(f'[{a:08x}]+{o:#x}{"" if st else " (moves)"}' for a, o, st in reversed(link))
        print(f'  {s}')
    return out


def odd(d, at=None, kind='ram'):
    import numpy as np
    fields, M = load(d, kind)
    k = len(fields) - 1 if at is None else max(1, min(len(fields) - 1, next((i for i, f in enumerate(fields) if f >= at), len(fields) - 1)))
    cur, prev = M[k], M[k - 1]
    exp = (cur >> 23) & 0xFF
    bad_now = (exp == 0xFF) | ((exp == 0) & ((cur & 0x7FFFFF) != 0))
    pe = (prev >> 23) & 0xFF
    ok_before = (pe > 0) & (pe < 0xFF) & (prev != cur)
    w = np.where(bad_now & ok_before)[0]
    print(f'valuefind odd: snapshot {fields[k]} vs {fields[k - 1]}: {len(w)} word(s) became NaN / infinity / denormal')
    for i in w[:40]:
        b = struct.unpack('>f', struct.pack('>I', int(prev[i])))[0]
        a = struct.unpack('>f', struct.pack('>I', int(cur[i])))[0]
        print(f'  {BASE + 4 * int(i):08x}  {b:.4g} -> {a!r} ({int(cur[i]):08x})')
    return w


def trend(d, down=True, steps=2, top=40, kind='ram', floats=True):
    ""

    import numpy as np
    fields, M = load(d, kind)
    res = []
    for as_float in ((False, True) if floats else (False,)):
        V = M.view('>f4').astype(np.float64) if as_float else M.astype(np.int64)
        dv = V[1:] - V[:-1]
        moved = (dv != 0).sum(0)
        one_way = (dv <= 0).all(0) if down else (dv >= 0).all(0)
        ok = one_way & (moved >= steps)
        if as_float:
            last = V[-1]; first = V[0]
            ok &= np.isfinite(first) & np.isfinite(last) & (np.abs(first) < 1e6) & (np.abs(first) > 1e-3) & (np.abs(last) < 1e6)
        else:
            ok &= (M[0] < 0x10000) & (M[-1] < 0x10000)
        for w in np.where(ok)[0]:
            hist = [float(V[i, w]) for i in range(len(fields))]
            res.append((int(moved[w]), as_float, BASE + 4 * int(w), hist))
    res.sort(key=lambda r: (-r[0], r[2]))
    print(f'valuefind trend {"down" if down else "up"}: {len(res)} value(s) moved one way in >= {steps} intervals')
    for moved, fl, addr, hist in res[:top]:
        h = ' '.join((f'{x:.4g}' if fl else str(int(x))) for x in hist)
        print(f'  {addr:08x} {"heap " if addr >= STATIC_END else "fixed"} {"float" if fl else "int  "} x{moved}: {h}')
    return res


def watch(d, addrs, kind='ram'):
    fields, M = load(d, kind)
    for a in addrs:
        w = (a - BASE) // 4
        print(f'  {a:08x}: ' + ' '.join(f'{fields[i]}:{int(M[i, w]):x}' for i in range(len(fields))))


def inject(engine_dir):
    ""
    shutil.copy(os.path.join(ROOT, 'runtime', 'ramdump.c'), os.path.join(engine_dir, 'runtime', 'ramdump.c'))
    hw = os.path.join(engine_dir, 'runtime', 'hw.c')
    s = open(hw, encoding='utf-8').read()
    if 'ramdump_field(g_vi_fields)' not in s:
        a = '    { void cheats_field(void); cheats_field(); }'
        if a not in s:
            raise SystemExit(f'valuefind.py: error: {hw} has no cheats_field hook to put the snapshot call after')
        s = s.replace(a, '    { void ramdump_field(unsigned); ramdump_field(g_vi_fields); }   /* valuefind inject */\n' + a, 1)
        open(hw, 'w', encoding='utf-8').write(s)


def capture(game, rec, every=120, at=None, aram=False, out=None):
    out = out or os.path.join('/tmp', f'valuefind_{game}_{os.path.splitext(os.path.basename(rec))[0]}')
    shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    hdr = open(rec, 'rb').read(4096).decode('latin1', 'replace')
    m = re.search(r'engine ([0-9a-f]{7})', hdr)
    if m and os.path.isdir(os.path.join('/home/user/engines', m.group(1))):
        inject(os.path.join('/home/user/engines', m.group(1)))
    start = 0
    st = rec + '.state'
    if os.path.exists(st):
        log = subprocess.run([sys.executable, os.path.join(TOOLS, 'replay.py'), game, rec, '--engine', 'auto', '--out', out + '_probe'],
                             capture_output=True, text=True).stdout
        mm = re.search(r'from the save state \(VI field (\d+)', log)
        start = int(mm.group(1)) if mm else 0
    spec = f'{out}:@{",".join(str(x) for x in at)}' if at else f'{out}:{start + 5}:{every}'
    cmd = [sys.executable, os.path.join(TOOLS, 'replay.py'), game, rec, '--engine', 'auto', '--env', f'RAMDUMP={spec}',
           '--out', out + '_replay'] + (['--env', 'RAMDUMP_ARAM=1'] if aram else [])
    p = subprocess.run(cmd, capture_output=True, text=True)
    end = re.search(r'END of recording[^\n]*', p.stdout) or re.search(r'\] DIVERGED[^\n]*', p.stdout)
    print(f'valuefind capture: {len(snaps(out))} snapshot(s) in {out}; replay: {end.group(0) if end else p.stdout[-300:]}')
    return out


def main(a):
    if not a or a[0] not in ('capture', 'find', 'path', 'odd', 'watch', 'trend'):
        print(__doc__); return 2
    try:
        import numpy
    except ImportError:
        sys.stderr.write('valuefind.py: error: numpy is not installed\n'); return 2
    kind = 'aram' if '--aram' in a and a[0] != 'capture' else 'ram'
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    if a[0] == 'capture':
        at = [int(x) for x in opt('--at').split(',')] if opt('--at') else None
        capture(a[1], a[2], int(opt('--every', 120)), at, '--aram' in a, opt('--out'))
    elif a[0] == 'find':
        ev = [int(a[i + 1]) for i, x in enumerate(a) if x == '--event']
        if not ev:
            sys.stderr.write('valuefind.py: error: find needs --event F\n'); return 2
        find(a[1], ev, int(opt('--top', 40)), kind)
    elif a[0] == 'path':
        path(a[1], int(a[2], 16), int(opt('--depth', 2)), kind)
    elif a[0] == 'odd':
        odd(a[1], int(opt('--at')) if opt('--at') else None, kind)
    elif a[0] == 'trend':
        trend(a[1], '--up' not in a, int(opt('--steps', 2)), int(opt('--top', 40)), kind)
    elif a[0] == 'watch':
        watch(a[1], [int(x, 16) for x in a[2:] if not x.startswith('--')], kind)
    return 0


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
