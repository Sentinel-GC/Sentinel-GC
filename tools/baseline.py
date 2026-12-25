#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --env --game --secs env: -"""










import argparse
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gameprofile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bootreport

ROOT = bootreport.ROOT


def measure(game, elf, disc, secs):
    binary = os.path.join(ROOT, 'build', game, game)
    status, code, err = bootreport.run_with_stats(binary, elf, disc, secs)
    m = {'secs': secs, 'still_running': 'still running' in status, 'fatal': None, 'irq_per_s': {},
         'files': [], 'prims_per_s': 0.0, 'verts_per_s': 0.0, 'bad_mem': 0, 'new_threads': 0, 'ctx_loads_per_s': 0.0,
         'missing_files': 0, 'audio_frames_per_s': 0.0, 'audio_voice_ms_per_s': 0.0, 'audio_peak': 0}
    for l in err.split('\n'):
        if l.startswith('[recomp]') and m['fatal'] is None:
            m['fatal'] = l
        if l.startswith('[stats] interrupts:'):
            for k, v in re.findall(r'(\w+)=(\d+)', l):
                m['irq_per_s'][k] = int(v) / secs
        if l.startswith('[stats] context loads='):
            a = re.findall(r'(\d+)', l)
            m['ctx_loads_per_s'], m['new_threads'] = int(a[0]) / secs, int(a[1])
        if l.startswith('[stats] bad memory accesses='):
            m['bad_mem'] = int(re.findall(r'=(\d+)', l)[0])
        if l.startswith('[stats] files read'):
            m['files'] = re.findall(r' ([^\s(]+)\(\d+\)', l)
        if l.startswith('[gx]'):
            a = re.findall(r'(\d+) (?:bytes|primitives|vertices)', l)
            if len(a) == 3:
                m['prims_per_s'], m['verts_per_s'] = int(a[1]) / secs, int(a[2]) / secs
        if 'not copied yet' in l:
            m['missing_files'] += 1
        if l.startswith('[stats] audio:'):
            a = re.findall(r'(\d+)', l)
            m['audio_voice_ms_per_s'], m['audio_peak'], m['audio_frames_per_s'] = int(a[0]) / secs, int(a[1]), int(a[2]) / secs
    return m


def compare(base, cur):
    ""
    out = []
    def add(level, msg): out.append((level, msg))
    if base.get('secs') != cur.get('secs') or base.get('env', {}) != cur.get('env', {}):
        add('WARN', f'run differs from the baseline (secs {cur.get("secs")} vs {base.get("secs")}, env '
                    f'{cur.get("env", {})} vs {base.get("env", {})}): rates are not comparable')
    if base['still_running'] and not cur['still_running']:
        add('FAIL', f'game no longer survives {cur["secs"]}s (fatal: {cur["fatal"]})')
    elif cur['fatal']:
        add('FAIL', f'fatal error: {cur["fatal"]}')
    else:
        add('PASS', 'game loop still running')
    lost = [f for f in base['files'] if f not in cur['files']]
    new = [f for f in cur['files'] if f not in base['files']]
    if lost:
        add('FAIL', f'files no longer read: {", ".join(lost)}  (boot stops earlier than before)')
    else:
        add('PASS', f'all {len(base["files"])} baseline files read')
    if new:
        add('PASS', f'NEW files read (progress!): {", ".join(new)}')
    for k, v in base['irq_per_s'].items():
        c = cur['irq_per_s'].get(k, 0.0)
        if v >= 1.0 and c < 0.5 * v:
            add('FAIL', f'{k} interrupts dropped {v:.1f}/s -> {c:.1f}/s')
        elif v >= 1.0 and c > 2.0 * v:
            add('WARN', f'{k} interrupts rose {v:.1f}/s -> {c:.1f}/s')
    for k in cur['irq_per_s']:
        if k not in base['irq_per_s'] and cur['irq_per_s'][k] > 0:
            add('WARN', f'new interrupt source {k} ({cur["irq_per_s"][k]:.1f}/s)')
    if base['prims_per_s'] > 0 and cur['prims_per_s'] < 0.3 * base['prims_per_s']:
        add('FAIL', f'GPU primitives/s dropped {base["prims_per_s"]:.0f} -> {cur["prims_per_s"]:.0f}')
    else:
        add('PASS', f'GPU primitives/s {cur["prims_per_s"]:.0f} (baseline {base["prims_per_s"]:.0f})')
    if cur['bad_mem'] > base['bad_mem']:
        add('WARN', f'bad memory accesses {base["bad_mem"]} -> {cur["bad_mem"]}')
    if cur['new_threads'] < base['new_threads']:
        add('FAIL', f'threads started {base["new_threads"]} -> {cur["new_threads"]}')
    if base.get('audio_peak', 0) > 0:
        if cur.get('audio_peak', 0) == 0 or cur.get('audio_voice_ms_per_s', 0) < 0.3 * base['audio_voice_ms_per_s']:
            add('FAIL', f'audio went silent or lost voices (peak {cur.get("audio_peak")}, voice-ms/s '
                        f'{cur.get("audio_voice_ms_per_s", 0):.0f} vs {base["audio_voice_ms_per_s"]:.0f})')
        else:
            add('PASS', f'audio: {cur["audio_voice_ms_per_s"]:.0f} voice-ms/s, peak {cur["audio_peak"]}')
    if base.get('audio_frames_per_s', 0) > 0 and abs(cur.get('audio_frames_per_s', 0) - base['audio_frames_per_s']) > 0.1 * base['audio_frames_per_s']:
        add('FAIL', f'audio clock changed: {cur.get("audio_frames_per_s", 0):.0f} sample frames/s vs {base["audio_frames_per_s"]:.0f}')
    if cur['missing_files'] > base['missing_files']:
        add('WARN', f'more requests for files not copied yet ({base["missing_files"]} -> {cur["missing_files"]})')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['save', 'check'])
    ap.add_argument('--game', default=None)
    ap.add_argument('--secs', type=int, default=None, help='default: the saved baseline\'s secs, else 20')
    ap.add_argument('--env', action='append', default=None, metavar='KEY=VAL',
                    help='runtime env for the run (e.g. PAD_SCRIPT=...); saved in the baseline and reused by check')
    ap.add_argument('--elf', default=None)
    ap.add_argument('--disc', default='vdisc')
    a = ap.parse_args()
    _prof = gameprofile.load(a.game)
    a.game = _prof['game']
    a.elf = a.elf or _prof['main_exe_path']
    path = os.path.join(ROOT, 'config', f'{a.game}.baseline.json')
    saved = json.load(open(path)) if os.path.exists(path) else {}
    env = dict(e.split('=', 1) for e in a.env) if a.env is not None else saved.get('env', {})
    secs = a.secs or (saved.get('secs', 20) if a.mode == 'check' else 20)
    os.environ.update(env)
    if env:
        print('run env:', ' '.join(f'{k}={v}' for k, v in env.items()))
    cur = measure(a.game, a.elf, a.disc, secs)
    cur['env'] = env
    if a.mode == 'save':
        json.dump(cur, open(path, 'w'), indent=2)
        print(f'baseline saved to {path}:')
        print(json.dumps(cur, indent=2))
        return
    if not os.path.exists(path):
        print(f'no baseline at {path}; run "baseline.py save" on a known-good build first'); sys.exit(1)
    res = compare(json.load(open(path)), cur)
    for level, msg in res:
        print(f'  [{level}] {msg}')
    worst = 'FAIL' if any(l == 'FAIL' for l, _ in res) else 'WARN' if any(l == 'WARN' for l, _ in res) else 'PASS'
    print(f'baseline check: {worst}')
    sys.exit(1 if worst == 'FAIL' else 0)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
