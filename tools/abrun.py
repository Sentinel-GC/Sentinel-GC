#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --gpu --json --runs --secs --var env: -"""


















import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import gamelist
GAMES = [g['cloud'] for g in gamelist.games()]
METRICS = [
    ('buffers', r'audio dma buffers=(\d+)', 'last'),
    ('fields', r'audio dma buffers=\d+ ax command lists=\d+ vi_fields=(\d+)', 'last'),
    ('frames', r'\[render\] frames=(\d+)', 'last'),
    ('held', r'held for the game: (\d+) \(answer\)', 'last'),
    ('addrwait', r'\+ (\d+) \(next address\)', 'last'),
    ('repeats', r'same sound twice in a row \(repeats = crackle\): (\d+)', 'last'),
    ('underruns', r'audio underruns \(clicks\): (\d+)', 'last'),
    ('gap_ms', r'silent gaps (\d+) ms', 'last'),
    ('stall_s', r'host stalls \(game thread blocked[^:]*: \d+, ([\d.]+) s', 'last'),
    ('gxwait_ms', r'GX thread: game waited ([\d.]+) ms per frame', 'mean'),
    ('audio_s', r'output peak \d+, (\d+) sample frames played', 'last'),
    ('pad_reads', r'controller reads=(\d+)', 'last'),
    ('pad_last', r'controller reads=\d+, last at VI field (\d+)', 'last'),
    ('aram_mode', r'size probe chose AR_SIZE mode (\d+)', 'last'),
]


def parse(text):
    out = {}
    for key, rx, how in METRICS:
        v = [float(x) for x in re.findall(rx, text)]
        if v:
            out[key] = v[-1] if how == 'last' else sum(v) / len(v)
    if 'audio_s' in out:
        out['audio_s'] /= 32000.0
    return out


def run(game, env_extra, secs, gpu):
    L = json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))
    env = {k: v for k, v in os.environ.items() if k not in ('GPU', 'REC', 'REPLAY', 'SHOTS_DIR', 'DUMP_FRAMES', 'STALL')}
    env.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', NOTRACE='1', NODVDTRACE='1', RUN_SECONDS=str(secs))
    if gpu:
        env['GPU'] = '1'
    env.update(env_extra)
    try:
        r = subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, capture_output=True, text=True,
                           errors='replace', timeout=secs * 6 + 120)
        return r.returncode, parse(r.stderr)
    except subprocess.TimeoutExpired:
        return -1, {}


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    games = GAMES if a[0] == 'all' else a[0].split(',')
    opt = lambda k, d: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d
    secs, runs, gpu = int(opt('--secs', '25')), int(opt('--runs', '3')), '--gpu' in a
    variants = []
    for i, x in enumerate(a):
        if x == '--var' and i + 1 < len(a):
            name, _, kv = a[i + 1].partition(':')
            env = dict(p.split('=', 1) for p in kv.split(',') if '=' in p)
            variants.append((name or f'v{len(variants)}', env))
    variants = variants or [('base', {})]
    missing = [g for g in games if not os.path.exists(os.path.join(ROOT, 'games', g, 'launch.json'))]
    if missing:
        print(f'abrun: not ported here: {", ".join(missing)}'); return 1
    results, crashed = {}, False
    t0 = time.time()
    for g in games:
        for r_i in range(runs):
            for name, env in variants:
                rc, m = run(g, env, secs, gpu)
                if rc != 0:
                    crashed = True
                    m['exit'] = rc
                results.setdefault(g, {}).setdefault(name, []).append(m)
    cols = [k for k, _, _ in METRICS]
    for g in games:
        print(f'== {g} ({runs} x {secs} s{", GPU" if gpu else ""})')
        print('   ' + f'{"variant":14s}' + ''.join(f'{c:>16s}' for c in cols))
        for name, _ in variants:
            ms = results[g][name]
            cells = []
            for c in cols:
                v = [m[c] for m in ms if c in m]
                if not v:
                    cells.append(f'{"-":>16s}'); continue
                mean = sum(v) / len(v)
                fmt = (lambda x: f'{x:.1f}') if c.endswith(('_s', '_ms')) else (lambda x: f'{x:.0f}')
                cells.append(f'{fmt(mean) + " (" + fmt(min(v)) + ".." + fmt(max(v)) + ")":>16s}')
            bad = [m.get('exit') for m in ms if 'exit' in m]
            print('   ' + f'{name:14s}' + ''.join(cells) + (f'   CRASHED/TIMEOUT x{len(bad)} (exit {bad})' if bad else ''))
    path = opt('--json', f'/tmp/abrun_{time.strftime("%Y%m%d_%H%M%S")}.json')
    json.dump({'games': games, 'secs': secs, 'runs': runs, 'gpu': gpu, 'variants': variants, 'results': results},
              open(path, 'w'), indent=1)
    print(f'abrun: {len(games) * runs * len(variants)} runs in {time.time() - t0:.0f} s; raw numbers: {path}')
    return 1 if crashed else 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
