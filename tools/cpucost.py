#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --compare --default --env --runs --save --tool env: -"""











import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OURS = re.compile(r'(^|/)runtime/((gx|render|hwcov)\.c|render_gl\.inc)$')


def build_g():
    ""
    mk = open(os.path.join(ROOT, 'Makefile')).read()
    m = re.search(r'^build/gxreplay:.*\n(?:\t.*\n)*?\t\$\(CC\) (.*)$', mk, re.M)
    cmd = m.group(1).replace('$@', 'build/gxreplay_g').replace('-O2', '-O2 -g')
    r = subprocess.run('cc ' + cmd, shell=True, cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        sys.exit('cpucost: build failed\n' + r.stderr[-2000:])
    return os.path.join(ROOT, 'build', 'gxreplay_g')


def measure(cap, env_extra, runs, exe):
    out = tempfile.mktemp(suffix='.cg')
    env = dict(os.environ, GPU='1', GPU_NODRAW='1', REPLAY_REPEAT=str(runs))
    env.update(env_extra)
    subprocess.run(['valgrind', '--tool=callgrind', f'--callgrind-out-file={out}', exe, cap, tempfile.mktemp(suffix='.png')],
                   env=env, capture_output=True, timeout=3600)
    ann = subprocess.run(['callgrind_annotate', out], capture_output=True, text=True).stdout
    os.unlink(out)
    fns, total = {}, 0
    for line in ann.splitlines():
        m = re.match(r'\s*([\d,]+) \([^)]*\)\s+(\S+?):(\S+)', line)
        if not m:
            continue
        n = int(m.group(1).replace(',', ''))
        if m.group(2) == 'PROGRAM':
            continue
        if OURS.search(m.group(2)):
            fn = re.sub(r"'\d+$", '', m.group(3))
            fns[fn] = fns.get(fn, 0) + n
        total += n
    return {k: v / runs for k, v in fns.items()}, total / runs


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); sys.exit(2)
    opts = {'--env', '--save', '--compare', '--runs'}
    caps = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in opts)]
    caps = caps or [os.path.join(ROOT, 'refs', 'frames', 'mkdd_race.gxc.gz')]
    env = dict(a[i + 1].split('=', 1) for i, x in enumerate(a) if x == '--env')
    runs = int(a[a.index('--runs') + 1]) if '--runs' in a else 3
    res = {}
    exe = build_g()
    for cap in caps:

        f1, t1 = measure(cap, env, 1, exe)
        fn_, tn = measure(cap, env, 1 + runs, exe)
        fns = {k: (fn_.get(k, 0) * (1 + runs) - f1.get(k, 0)) / runs for k in set(f1) | set(fn_)}
        fns = {k: v for k, v in fns.items() if v > 0}
        total = (tn * (1 + runs) - t1) / runs
        ours = sum(fns.values())
        name = os.path.basename(cap).split('.')[0]
        res[name] = {'ours': ours, 'fns': fns}
        print(f'== {name}: {ours / 1e6:.2f} M instructions per frame in our renderer code '
              f'(steady-state frame; whole process incl. driver/llvmpipe: {total / 1e6:.0f} M)')
        for fn, n in sorted(fns.items(), key=lambda x: -x[1])[:12]:
            print(f'   {n / 1e6:8.2f} M  {fn}')
    d = os.path.join(ROOT, 'support', 'cpucost')
    if '--compare' in a:
        old = json.load(open(os.path.join(d, a[a.index('--compare') + 1] + '.json')))
        for name, r in res.items():
            if name in old:
                o = old[name]['ours']
                print(f'-- {name}: {o / 1e6:.2f} M -> {r["ours"] / 1e6:.2f} M ({100 * (r["ours"] - o) / o:+.1f} %)')
                for fn in sorted(set(r['fns']) | set(old[name]['fns']), key=lambda f: -abs(r['fns'].get(f, 0) - old[name]['fns'].get(f, 0)))[:6]:
                    print(f'     {fn}: {old[name]["fns"].get(fn, 0) / 1e6:.2f} -> {r["fns"].get(fn, 0) / 1e6:.2f} M')
    if '--save' in a:
        os.makedirs(d, exist_ok=True)
        json.dump(res, open(os.path.join(d, a[a.index('--save') + 1] + '.json'), 'w'), indent=1)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    _av = sys.argv[1:]
    clierr.need(*[x for i, x in enumerate(_av) if not x.startswith('-') and (i == 0 or _av[i - 1] not in
                  ('--env', '--save', '--compare', '--runs'))])
    main()
