#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --env --from --history --keep --new --old --record --runs --to --top env: -"""














import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
GAMES = os.path.join(ROOT, 'games') if os.path.isdir(os.path.join(ROOT, 'games')) else '/home/user/nfrecomp/games'
RECORDS = os.path.join(ROOT, 'config', 'speedrecords.json')


def parse_prof(prof, binary, frm, to, top):
    cmd = [sys.executable, os.path.join(TOOLS, 'profreport.py'), prof, '--bin', binary, '--top', str(top)]
    if frm:
        cmd += ['--from', str(frm)]
    if to:
        cmd += ['--to', str(to)]
    t = subprocess.run(cmd, capture_output=True, text=True).stdout
    m = re.search(r'(\d+) samples \(([\d.]+) ms', t)
    n, ms = (int(m.group(1)), float(m.group(2))) if m else (0, 0.0)
    phases = {name.strip(): float(p) * n * ms / 100 / 1000 for p, name in re.findall(r'^\s+([\d.]+)%\s+([a-zA-Z][^\n(]*?)\s*(?:\(|$)', t.split('by code area')[0], re.M)}
    funcs = {name: float(p) * n * ms / 100 / 1000 for p, name in re.findall(r'^\s+([\d.]+)%\s+(\S+)$', t.split('top ')[-1], re.M)}
    return {'cpu_s': n * ms / 1000, 'phases': phases, 'funcs': funcs}


def one(L, rec, env, tag, frm, to, top):
    import replay
    out = tempfile.mkdtemp(prefix=f'speedab_{tag}_')
    prof = os.path.join(out, 'p.prof')
    t0 = time.time()
    rc, text = replay.run_once(L, rec, out, dict(env, PROFILE=prof))
    wall = time.time() - t0
    res = 'END' if '[replay] END of recording' in text else 'DIVERGED' if 'DIVERGED' in text else 'FAILED'
    r = parse_prof(prof, L['exe'], frm, to, top) if os.path.exists(prof) else {'cpu_s': 0, 'phases': {}, 'funcs': {}}
    r.update(result=res, wall=wall)
    shutil.rmtree(out, ignore_errors=True)
    return r


def compare(runs_a, runs_b, top):
    lines = []
    def stat(vals):
        return (statistics.mean(vals), statistics.pstdev(vals) if len(vals) > 1 else 0.0) if vals else (0.0, 0.0)
    def row(label, a, b):
        (ma, sa), (mb, sb) = stat(a), stat(b)
        if ma <= 0:
            return None
        d = (mb - ma) / ma * 100
        noise = 2 * max(sa, sb) / ma * 100 if ma else 0
        verdict = 'within noise' if abs(d) <= max(noise, 1.0) else ('FASTER' if d < 0 else 'SLOWER')
        return f'  {label[:46]:46s} {ma:8.2f} s -> {mb:8.2f} s  {d:+6.1f} %  (spread {noise:.1f} %) {verdict}'
    for lab, key in (('wall time of the replay', 'wall'), ('game thread CPU (the part measured)', 'cpu_s')):
        r = row(lab, [x[key] for x in runs_a], [x[key] for x in runs_b])
        if r:
            lines.append(r)
    ph = sorted({k for x in runs_a for k in x['phases']}, key=lambda k: -statistics.mean([x['phases'].get(k, 0) for x in runs_a]))
    lines.append(' by phase:')
    for k in ph[:6]:
        r = row(k, [x['phases'].get(k, 0) for x in runs_a], [x['phases'].get(k, 0) for x in runs_b])
        if r:
            lines.append(r)
    fs = sorted({k for x in runs_a for k in x['funcs']}, key=lambda k: -statistics.mean([x['funcs'].get(k, 0) for x in runs_a]))
    lines.append(' by function (old top):')
    for k in fs[:top]:
        r = row(k, [x['funcs'].get(k, 0) for x in runs_a], [x['funcs'].get(k, 0) for x in runs_b])
        if r:
            lines.append(r)
    return lines


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    game = a[0]
    if '--history' in a:
        d = json.load(open(RECORDS)) if os.path.exists(RECORDS) else {}
        for k, v in d.get(game, {}).items():
            print(f'{game} {k}: {json.dumps(v)}')
        return 0
    if len(a) < 2 or '--old' not in a:
        print(__doc__); return 2
    rec = a[1]
    old = a[a.index('--old') + 1]
    new = a[a.index('--new') + 1] if '--new' in a else 'current'
    runs = int(a[a.index('--runs') + 1]) if '--runs' in a else 3
    frm = a[a.index('--from') + 1] if '--from' in a else None
    to = a[a.index('--to') + 1] if '--to' in a else None
    top = int(a[a.index('--top') + 1]) if '--top' in a else 12
    env = dict(x.split('=', 1) for x in [a[i + 1] for i, v in enumerate(a) if v == '--env'])
    import replay
    L = json.load(open(os.path.join(GAMES, game, 'launch.json')))
    print(f'speedab: building {game} on engine {old} (once; a few minutes) ...', flush=True)
    LA = replay.engine_launch(game, L, old)
    LB = L if new == 'current' else replay.engine_launch(game, L, new)
    A, B = [], []
    for i in range(runs):
        for tag, LL, acc in (('old', LA, A), ('new', LB, B)):
            r = one(LL, rec, env, tag, frm, to, top)
            acc.append(r)
            print(f'  {tag} run {i + 1}: {r["result"]}, {r["wall"]:.1f} s wall, {r["cpu_s"]:.1f} s game-thread CPU', flush=True)
    bad = [r['result'] for r in A + B if r['result'] != 'END']
    print(f'speedab: {game} {os.path.basename(rec)} - old {old} vs new {new}, {runs} run(s) each'
          + (f', game seconds {frm or 0}-{to or "end"}' if frm or to else ''))
    if bad:
        print(f'  WARNING: {len(bad)} run(s) did not reach the recording\'s END ({", ".join(sorted(set(bad)))}): the work differs')
    for l in compare(A, B, top):
        print(l)
    if '--record' in a:
        d = json.load(open(RECORDS)) if os.path.exists(RECORDS) else {}
        d.setdefault(game, {})[os.path.basename(rec)] = {
            'when': time.strftime('%Y-%m-%d %H:%M'), 'old': old, 'new': new, 'runs': runs,
            'cpu_s_old': round(statistics.mean([x['cpu_s'] for x in A]), 2), 'cpu_s_new': round(statistics.mean([x['cpu_s'] for x in B]), 2)}
        json.dump(d, open(RECORDS, 'w'), indent=1)
    if '--keep' not in a:
        base = os.path.join('/home/user/engines', old)
        subprocess.run(['git', '-C', ROOT, 'worktree', 'remove', '--force', base], capture_output=True)
        shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
