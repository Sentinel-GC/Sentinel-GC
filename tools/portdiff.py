#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --boot --env --shots env: -"""













import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resolve(x):
    ""
    if x.startswith('ref:'):
        g = x[4:]
        prof = json.load(open(os.path.join(ROOT, 'config', f'{g}.game.json')))
        return {'label': x, 'src': os.path.join(ROOT, 'out', g), 'exe': os.path.join(ROOT, 'build', g, g),
                'args': [os.path.join(ROOT, 'input', prof['main_exe']), os.path.join(ROOT, 'vdisc')], 'cwd': ROOT,
                'config': os.path.join(ROOT, 'config', f'{g}.json')}
    gd = os.path.join(ROOT, 'games', x)
    if os.path.isdir(gd):
        L = json.load(open(os.path.join(gd, 'launch.json')))
        return {'label': x, 'src': os.path.join(gd, 'src'), 'exe': L['exe'], 'args': L['args'], 'cwd': L['cwd'],
                'config': os.path.join(gd, 'src', 'config.merged.json'), 'game': json.load(open(os.path.join(gd, 'game.json')))}
    return {'label': x, 'src': x, 'exe': None, 'args': [], 'cwd': ROOT, 'config': None}


def modules(src):
    ""
    out = {}
    dirs = [('', src)] + [(d, os.path.join(src, d)) for d in sorted(os.listdir(src))
                          if os.path.isfile(os.path.join(src, d, 'table.c'))]
    for tag, d in dirs:
        t = open(os.path.join(d, 'table.c')).read()
        m = re.search(r'static GuestModule mod = \{\s*(?:\.name = )?"([^"]*)",\s*(?:\.file = )?"([^"]*)"', t)
        fname = m.group(2) if m else '?'
        bodies = {}
        for f in sorted(os.listdir(d)):
            if not re.match(r'code_\d+\.c$', f):
                continue
            text = open(os.path.join(d, f)).read()
            for fm in re.finditer(r'^void f\w*?_([0-9a-f]{8})\(Ctx \*c\) \{(.*?)^\}', text, re.S | re.M):
                body = re.sub(r'\bf\w*?_([0-9a-f]{8})\b', r'f_\1', fm.group(2))
                body = re.sub(r'#line \d+ "guest"\n', '', body)
                bodies[int(fm.group(1), 16)] = hashlib.md5(body.encode()).hexdigest()
            for fm in re.finditer(r'^void f\w*?_([0-9a-f]{8})\(Ctx \*c\) \{ (hle_\w+)\(c\); \}', text, re.M):
                bodies[int(fm.group(1), 16)] = 'HLE:' + fm.group(2)
        out[tag] = (fname, bodies)
    return out


def hle_of(cfg):
    try:
        return {int(k, 16): v for k, v in json.load(open(cfg)).get('hle', {}).items()}
    except (OSError, ValueError, TypeError):
        return {}


def boot(r, secs, extra=None, shots=None):
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', NOTRACE='1', NODVDTRACE='1', RUN_SECONDS=str(secs),
               NOMEMCARD='1')
    env.update(extra or {})
    if shots:
        os.makedirs(shots, exist_ok=True)
        env.update(DUMP_FRAMES=shots, DUMP_EVERY=env.get('DUMP_EVERY', '300'))
    try:
        p = subprocess.run([r['exe']] + r['args'], cwd=r['cwd'], env=env, capture_output=True, text=True, errors='replace',
                           timeout=secs + 120)
        log, rc = p.stderr + p.stdout, p.returncode
    except subprocess.TimeoutExpired as e:
        log, rc = (e.stderr or b'').decode(errors='replace') if isinstance(e.stderr, bytes) else (e.stderr or ''), 'timeout'
    g = lambda rx, d='-': (re.search(rx, log).group(1) if re.search(rx, log) else d)
    files = re.search(r'\[stats\] files read \((\d+)\)', log)
    errs = [l for l in log.splitlines() if re.search(r'\[crash\]|abort|unknown address|untranslated|fell through|DESYNC|unimpl', l)]
    return {'exit': rc, 'frames': g(r'frames=(\d+)'), 'primitives': g(r'\[gx\] \d+ bytes, (\d+) primitives'),
            'files read': files.group(1) if files else '-', 'bad accesses': g(r'bad memory accesses=(\d+)', '0'),
            'vi fields': g(r'vi_fields=(\d+)'), 'resident': ', '.join(sorted(set(re.findall(r'\[modules\] (\S+) \([^)]*\) resident', log)))) or '-',
            'errors': errs[:4]}


def main():
    a = sys.argv[1:]
    pos = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in ('--boot', '--env', '--shots'))]
    extra = dict(a[i + 1].split('=', 1) for i, x in enumerate(a) if x == '--env')
    shots = a[a.index('--shots') + 1] if '--shots' in a else None
    if len(pos) != 2:
        print(__doc__); sys.exit(2)
    A, B = resolve(pos[0]), resolve(pos[1])
    print(f'== portdiff  A = {A["label"]}   B = {B["label"]}')
    ga, gb = A.get('game', {}), B.get('game', {})
    print('-- 1 plan')
    print(f'  start executable : A {ga.get("main_exe", "(Makefile: config/*.game.json)") if ga else os.path.basename(A["args"][0]) if A["args"] else "?"}'
          f'   B {gb.get("main_exe", "?") if gb else os.path.basename(B["args"][0]) if B["args"] else "?"}')
    ma, mb = modules(A['src']), modules(B['src'])
    fa = {v[0]: (k, v[1]) for k, v in ma.items()}
    fb = {v[0]: (k, v[1]) for k, v in mb.items()}
    print(f'  modules (by file): A {sorted(fa)}   B {sorted(fb)}')
    for f in sorted(set(fa) ^ set(fb)):
        print(f'    only in {"A" if f in fa else "B"}: {f}')
    ha, hb = hle_of(A['config']), hle_of(B['config'])
    print(f'  HLE (main):        A {len(ha)}   B {len(hb)}')
    for k in sorted(set(ha) | set(hb)):
        if ha.get(k) != hb.get(k):
            print(f'    {k:08x}: A {ha.get(k, "-"):18s} B {hb.get(k, "-")}')
    print('-- 2/3 functions per module (same executable file)')
    for f in sorted(set(fa) & set(fb)):
        (ta, ba), (tb, bb) = fa[f], fb[f]
        oa, ob = sorted(set(ba) - set(bb)), sorted(set(bb) - set(ba))
        both = set(ba) & set(bb)
        diff = sorted(x for x in both if ba[x] != bb[x])
        print(f'  {f}: A {len(ba)} functions, B {len(bb)}; only A {len(oa)}, only B {len(ob)}; same address but different code {len(diff)}')
        for lab, lst in (('only A', oa), ('only B', ob), ('different', diff)):
            if lst:
                print(f'    {lab}: ' + ' '.join(f'{x:08x}' + (f'({ba.get(x, bb.get(x))[4:]})' if str(ba.get(x, bb.get(x, ''))).startswith('HLE:') else '')
                                           for x in lst[:12]) + (' ...' if len(lst) > 12 else ''))
    if '--boot' in a:
        secs = int(a[a.index('--boot') + 1])
        print(f'-- 4 boot ({secs} s headless, same environment)')
        ra = boot(A, secs, extra, shots and os.path.join(shots, 'A')) if A['exe'] else {}
        rb = boot(B, secs, extra, shots and os.path.join(shots, 'B')) if B['exe'] else {}
        for k in ('exit', 'vi fields', 'frames', 'primitives', 'files read', 'bad accesses', 'resident'):
            va, vb = ra.get(k, '-'), rb.get(k, '-')
            print(f'  {k:13s} A {str(va):14s} B {vb}' + ('' if str(va) == str(vb) else '   <-'))
        for lab, r in (('A', ra), ('B', rb)):
            for e in r.get('errors', []):
                print(f'  {lab} error: {e[:160]}')
        if shots:
            print(f'  screenshots: {shots}/A, {shots}/B (frame_NNNNN.png every DUMP_EVERY frames)')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
