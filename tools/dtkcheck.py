#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json env: -"""













import glob
import json
import os
import re
import shutil
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
DTK = os.environ.get('DTK', '/home/user/dtk/dtk')
INSN = re.compile(r'/\* ([0-9a-f]{8}) [0-9a-f]{8} \*/')
FN_DOL = re.compile(r'^\.fn (\S+?),.*\n/\* ([0-9A-F]{8}) ', re.M)
THUNK = re.compile(r'^\.fn \S+?,.*\n/\* ([0-9A-F]{8}) [0-9A-F]{8}  [0-9A-F ]{11} \*/\tb [^\n]*\n\.endfn', re.M)
FN_REL = re.compile(r'^\.fn fn_\d+_([0-9A-F]+),', re.M)


def import_dir(game):
    import gamelist
    for g in gamelist.games():
        if g['cloud'] == game:
            imp = g.get('cloud_import') or g.get('import')
            if imp:
                return imp if os.path.isabs(imp) else os.path.join('/home/user/import', imp)
    return None


def covered(files):
    out = set()
    for f in files:
        out |= {int(x, 16) for x in INSN.findall(open(f, encoding='utf-8', errors='replace').read())}
    return out


def run_dtk(imp, work, with_rels=True):
    ""
    dol = os.path.join(imp, 'sys', 'main.dol')
    rels = sorted(glob.glob(os.path.join(imp, 'files', '**', '*.rel'), recursive=True)) if with_rels else []
    stamp = os.path.join(work, 'inputs.json')
    key = [dol] + rels + [os.path.getsize(p) for p in [dol] + rels]
    try:
        if json.load(open(stamp)) == key and os.path.isdir(os.path.join(work, 'out', 'asm')):
            return True, ''
    except (OSError, ValueError):
        pass
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    for cmd in ([DTK, 'dol', 'config', '-o', 'cfg.yml', dol] + rels, [DTK, 'dol', 'split', 'cfg.yml', 'out']):
        p = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=1800)
        if p.returncode:
            return False, (p.stdout + p.stderr)[-400:]
    json.dump(key, open(stamp, 'w'))
    return True, ''


def compare(game, work):
    src = os.path.join(ROOT, 'games', game, 'src')
    out = os.path.join(work, 'out')
    res = {'game': game, 'modules': {}}
    c = covered(glob.glob(os.path.join(src, 'code_*.c')))
    starts, thunks = {}, set()
    for f in glob.glob(os.path.join(out, 'asm', '*.s')):
        t = open(f, encoding='utf-8', errors='replace').read()
        for name, a in FN_DOL.findall(t):
            starts[int(a, 16)] = name
        for a in THUNK.findall(t):
            thunks.add(int(a, 16))
    miss = sorted(a for a in starts if a not in c and a not in thunks)
    res['main'] = {'dtk': len(starts), 'thunks': len([a for a in starts if a in thunks and a not in c]),
                   'outside': [f'{a:08x} {starts[a]}' for a in miss]}
    for mod in sorted(os.listdir(src)):
        md = os.path.join(src, mod)
        if not (mod.startswith('r') and os.path.isdir(md)):
            continue
        mc = covered(glob.glob(os.path.join(md, 'code_*.c')))
        cand = [d for d in os.listdir(out) if os.path.isdir(os.path.join(out, d, 'asm')) and re.sub('[^a-z0-9]', '', d.lower()) == mod[1:]]
        if not mc or not cand:
            continue
        base = min(mc) & ~0xFFFF
        offs = set()
        for f in glob.glob(os.path.join(out, cand[0], 'asm', '*text*.s')):
            offs |= {int(o, 16) for o in FN_REL.findall(open(f, encoding='utf-8', errors='replace').read())}
        m = sorted(o for o in offs if base + o not in mc)
        res['modules'][mod] = {'dtk': len(offs), 'outside': [f'{base + o:08x}' for o in m]}
    return res


def main(a):
    if not a or a[0].startswith('-'):
        print(__doc__); return 2
    game = a[0]
    if not os.access(DTK, os.X_OK):
        sys.stderr.write(f'dtkcheck.py: error: no dtk at {DTK} (tools/cloudtools.py restore)\n'); return 2
    imp = import_dir(game)
    if not imp or not os.path.isfile(os.path.join(imp, 'sys', 'main.dol')):
        sys.stderr.write(f'dtkcheck.py: error: no import with sys/main.dol for {game} ({imp})\n'); return 2
    if not glob.glob(os.path.join(ROOT, 'games', game, 'src', 'code_*.c')):
        sys.stderr.write(f'dtkcheck.py: error: games/{game}/src has no translated code (gcport.py port first)\n'); return 2
    ok, err = run_dtk(imp, os.path.join(ROOT, 'build', 'dtk', game))
    mode = 'main.dol + RELs'
    if not ok:
        ok, err2 = run_dtk(imp, os.path.join(ROOT, 'build', 'dtk', game), with_rels=False)
        why = [l.strip() for l in re.sub(r'\x1b\[[0-9;]*m', '', err).split('\n') if l.strip().startswith(('Failed', 'Duplicate', 'Overlapping'))]
        mode = 'main.dol only (dtk gave up with the RELs: ' + (why[-1] if why else 'see build/dtk')[:90] + ')'
        err = err2 if not ok else err
    if not ok:
        why = [l.strip() for l in re.sub(r'\x1b\[[0-9;]*m', '', err).split('\n')
               if l.strip() and not re.match(r'\d+: <unknown>|Stack backtrace', l.strip())]
        sys.stderr.write(f'dtkcheck.py: error: dtk failed: {(why[-1] if why else "see build/dtk")[:200]}\n'); return 2
    r = compare(game, os.path.join(ROOT, 'build', 'dtk', game))
    print(f'dtkcheck {game} [{mode}]: main.dol dtk {r["main"]["dtk"]} functions, {len(r["main"]["outside"])} not translated'
          + (f' + {r["main"]["thunks"]} one-branch thunks' if r['main']['thunks'] else '')
          + (f' ({", ".join(r["main"]["outside"][:6])})' if r['main']['outside'] else ''))
    for m, v in r['modules'].items():
        print(f'  REL {m:14s} dtk {v["dtk"]:5d}, {len(v["outside"])} not translated' + (f' (first {", ".join(v["outside"][:4])})' if v['outside'] else ''))
    if '--json' in a:
        json.dump(r, open(a[a.index('--json') + 1], 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
