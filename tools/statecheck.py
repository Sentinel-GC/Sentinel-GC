#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --keep --old env: -"""
















import json
import os
import re
import shutil
import time
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'build', 'statesref')


def promote():
    n = 0
    for g in sorted(os.listdir(REF)) if os.path.isdir(REF) else []:
        new = os.path.join(REF, g, 'new.state')
        if os.path.exists(new):
            shutil.copy2(new, os.path.join(REF, g, 'ref.state')); n += 1
    return n


def check(game, keep=None, old=False):
    cfgp = os.path.join(ROOT, 'config', f'{game}.smoke.json')
    lj = os.path.join(ROOT, 'games', game, 'launch.json')
    if not os.path.exists(cfgp) or not os.path.exists(lj):
        return None, 'no smoke config or not ported here'
    cfg, L = json.load(open(cfgp)), json.load(open(lj))
    if not all(os.path.exists(x) for x in [L['exe']] + L['args'][:1]):
        return None, 'executable or imported disc missing'
    save, load, end = cfg.get('state', [15, 20, 35])
    ref = os.path.join(REF, game, 'ref.state')
    if old:
        if not os.path.exists(ref):
            return None, 'no state from the last delivered build here yet (kept from the next delivery on)'
        load, end = 3, 25
    d = keep or tempfile.mkdtemp(prefix='statecheck_')
    os.makedirs(d, exist_ok=True)
    env = dict(os.environ, NOMEMCARD='1', NOTRACE='1', NODVDTRACE='1', SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    env.update(cfg.get('env', {}))
    if cfg.get('card'):
        env.pop('NOMEMCARD', None)
        env['MEMCARD_A'] = os.path.join(d, 'cardA.raw')
    if old:
        shutil.copy2(ref, os.path.join(d, 'slot01.state'))
        env['STATE_LOAD'] = os.path.join(d, 'slot01.state') + f':{load}'
    else:
        env['STATE_TEST'] = f'{save}:{load}:{os.path.join(d, "slot01.state")}'
    env['SAVESTATE_DIR'] = d
    try:
        p = subprocess.run(['timeout', '-s', 'TERM', str(end)] + [L['exe']] + L['args'], cwd=L.get('cwd'), env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors='replace', timeout=end + 90)
        err = p.stderr
    except subprocess.TimeoutExpired as e:
        err = (e.stderr or b'').decode(errors='replace') if isinstance(e.stderr, bytes) else (e.stderr or '')
    finally:
        st = os.path.join(d, 'slot01.state')
        if not old and os.path.exists(st):
            os.makedirs(os.path.join(REF, game), exist_ok=True)
            shutil.copy2(st, os.path.join(REF, game, 'new.state'))
        if not keep:
            shutil.rmtree(d, ignore_errors=True)
    lines = err.splitlines()
    saved = next((l for l in lines if re.match(r'\[state\] .*saved$', l)), None)
    loaded_i = next((i for i, l in enumerate(lines) if re.match(r'\[state\] .*loaded', l)), None)
    rebuilt = next((l for l in lines if re.match(r'\[state\] \d+ threads rebuilt', l)), None)
    bad = [l for l in lines if re.match(r'\[state\] (could not load|cannot save|cannot load|resume: )', l)]
    crash = [l for l in lines if l.startswith('[crash]') or 'Segmentation' in l]
    after = lines[loaded_i:] if loaded_i is not None else []
    stats = any(l.startswith('[stats]') for l in after)
    acc = re.search(r'\[stats\] bad memory accesses=(\d+)', err)
    if not saved and not old:
        return False, 'no state was saved' + (f' ({bad[0][8:]})' if bad else ' (the game never reached a safe moment)')
    if bad:
        return False, bad[0][8:]
    if loaded_i is None or not rebuilt:
        return False, 'the state was saved but never loaded'
    if crash:


        kd = os.path.join(ROOT, 'build', 'statecheck_fail'); os.makedirs(kd, exist_ok=True)
        kp = os.path.join(kd, f'{game}{"_old" if old else ""}_{time.strftime("%Y%m%d_%H%M%S")}.txt')
        open(kp, 'w').write(err)
        return False, f'the game crashed after the load: {crash[0][:120]} (log: {os.path.relpath(kp, ROOT)})'
    if not stats:
        return False, 'the game did not reach the end of the run after the load (no [stats] at exit)'
    n = int(rebuilt.split()[1])
    if old:
        older = next((l for l in lines if 'made by another Sentinel version' in l), None)
        return True, (f'the last release\'s state loaded in this build ({n} thread{"s" * (n != 1)} rebuilt), ran on to {end} s'
                      + ('' if older else ' (same engine as that release)'))
    return True, (f'saved at {save} s, loaded at {load} s ({n} thread{"s" * (n != 1)} rebuilt), ran on to {end} s'
                  + (f'; {acc.group(1)} bad memory accesses in the run' if acc and acc.group(1) != '0' else ''))


def main(argv):
    if len(argv) < 2 or argv[1] in ('-h', '--help') or '--help' in argv:
        print(__doc__); return 0 if '--help' in argv or '-h' in argv else 2
    if argv[1] == 'promote':
        print(f'statecheck: {promote()} state(s) kept as the next release\'s "old state" (build/statesref/<game>/ref.state)')
        return 0
    keep = argv[argv.index('--keep') + 1] if '--keep' in argv[:-1] else None
    old = '--old' in argv
    ok, msg = check(argv[1], keep, old)
    print(f'statecheck {argv[1]}{" --old" if old else ""}: {"SKIP" if ok is None else "PASS" if ok else "FAIL"} ({msg})')
    return 2 if ok is None else 0 if ok else 1


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv))
