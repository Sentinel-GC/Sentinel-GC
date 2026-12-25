#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --bin --env --from --game --script --timeline --to --top --worst env: -"""
















import bisect
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

AREAS = [
    ('guest code (recompiled game)', r'^f\w*_[0-9a-f]{8}$'),
    ('memory helpers (rd/wr)', r'^(rd|wr)(8|16|32|64)|host_ptr|mem_'),
    ('renderer (render.c / GL backend)', r'^(render_|tri_|tev_|write_pixel|clip_|to_clip|lit_|light_|xform_|gpu_|tex|decode_|samp)'),
    ('GX command parsing (gx.c)', r'^(gx_|run_dl|bp_|cp_|xf_|pipe_|load_)'),
    ('audio (ax.c / audio.c)', r'^(ax_|acc_|process_|mix_|resample|get_input|read_pb|write_pb|audio_)'),
    ('threads / interrupts / OS HLE', r'^(ppc_|hle_|ctx_|deliver|call_indirect|lookup_function|dec_|vi_|aid_|di_|si_|irq)'),
]


PHASES = ['game code (recompiled game + OS)', 'GX command parsing', 'vertices / primitives (CPU)',
          'texture decode + cache check', 'GL draw + state (driver)', 'GL texture upload (driver)',
          'EFB readback (waits for the GPU)', 'EFB copy encode (CPU)', 'present (swap)', 'audio (DSP / sound program)',
          'idle (waiting for the next frame)', 'waiting for the GX thread']
SHORT = ['game', 'gx', 'vtx', 'texdec', 'gldraw', 'gltex', 'readback', 'copy', 'present', 'audio', 'idle', 'gxwait']



def load_syms(binary):
    ""
    text = None
    for p in (binary if binary.endswith('.syms') else binary + '.syms',):
        if os.path.exists(p):
            text = open(p, errors='replace').read()
    if text is None:
        text = subprocess.run(['nm', '-n', '--defined-only', binary], capture_output=True, text=True).stdout
    syms = []
    for line in text.splitlines():
        p = line.split()
        if len(p) == 3 and p[1] in 'tTwW':
            syms.append((int(p[0], 16), p[2]))
    syms.sort()
    return syms


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(2)
    prof = a[0]
    top = int(a[a.index('--top') + 1]) if '--top' in a else 25
    game = a[a.index('--game') + 1] if '--game' in a else 'nightfire'
    binary = a[a.index('--bin') + 1] if '--bin' in a else os.path.join(ROOT, 'build', game, game)
    if '--bin' not in a:
        near = os.path.join(os.path.dirname(os.path.abspath(prof)), 'launch.json')
        lj = near if '--game' not in a and os.path.exists(near) else os.path.join(ROOT, 'games', game, 'launch.json')
        if os.path.exists(lj):
            binary = json.load(open(lj))['exe']
            game = os.path.basename(os.path.dirname(lj)) if lj == near else game
            if not os.path.exists(binary):
                cand = os.path.join(os.path.dirname(lj), re.split(r'[\\/]', binary)[-1] + '.syms')
                if os.path.exists(cand):
                    binary = cand

    hexe = next((l[6:].strip() for l in open(prof) if l.startswith('# exe ')), None)
    if hexe and '--bin' not in a:
        base_name = re.split(r'[\\/]', hexe)[-1]
        cands = [hexe, hexe + '.syms', os.path.join(os.path.dirname(os.path.abspath(prof)), base_name + '.syms'),
                 os.path.join(os.path.dirname(os.path.abspath(prof)), base_name),
                 os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(prof))), base_name + '.syms')]

        hit = next((c for c in cands if os.path.exists(c)), None)
        if hit:
            binary = hit
        elif re.split(r'[\\/]', binary)[-1].split('.')[0] != base_name.split('.')[0]:
            print(f'WARNING: this profile was written by {hexe}, but its symbols are not here; mapping with {binary} '
                  f'would name the WRONG functions - pass --bin (or copy {base_name}.syms next to the profile)')
    lo = int(a[a.index('--from') + 1]) if '--from' in a else -1
    hi = int(a[a.index('--to') + 1]) if '--to' in a else 1 << 30
    base, imagebase, clock, samples, fps = 0, 0, 'cpu', [], {}
    anchor, elapsed, ticks, cpu_ms = None, None, None, None
    for line in open(prof):
        if line.startswith('#'):
            m = re.search(r'base ([0-9a-f]+)', line)
            if m:
                base = int(m.group(1), 16)
                mi = re.search(r'imagebase ([0-9a-f]+)', line)
                imagebase = int(mi.group(1), 16) if mi else 0
                mc = re.search(r'clock (\w+)', line)
                clock = mc.group(1) if mc else 'cpu'
            ma = re.match(r'# anchor (\w+) ([0-9a-f]+)', line)
            if ma:
                anchor = (ma.group(1), int(ma.group(2), 16))
            me = re.match(r'# elapsed_ms ([\d.]+)', line)
            if me:
                elapsed = float(me.group(1))
            mt = re.match(r'# ticks (\d+)', line)
            if mt:
                ticks = int(mt.group(1))
            mc2 = re.match(r'# cpu_ms ([\d.]+)', line)
            if mc2:
                cpu_ms = float(mc2.group(1))
            mf = re.match(r'# fps (\d+) (\d+)', line)
            if mf:
                fps[int(mf.group(1))] = int(mf.group(2))
            continue
        p = line.split()
        if len(p) == 2:
            samples.append((int(p[0], 16), 0, 0, int(p[1])))
        elif len(p) == 4:
            samples.append((int(p[0], 16), int(p[1]), int(p[2]), int(p[3])))
    if '--phase' in a:
        ph = int(a[a.index('--phase') + 1])
        samples = [s_ for s_ in samples if s_[1] == ph]
        print(f'(--phase {ph}: only the samples of that phase)')
    syms = load_syms(binary)
    addrs = [s_[0] for s_ in syms]


    byname = {n_: a_ for a_, n_ in syms}
    if anchor and anchor[0] in byname:
        base, imagebase = anchor[1], byname[anchor[0]]
    elif clock == 'wall' and imagebase == base and addrs and addrs[-1] >= 0x140000000:
        imagebase = 0x140000000
    total_all = sum(x[3] for x in samples)
    if elapsed and ticks:
        ms_per = elapsed / ticks
    elif cpu_ms and total_all:
        ms_per = cpu_ms / total_all
    elif elapsed and total_all:
        ms_per = elapsed / total_all
    elif clock == 'wall' and fps and total_all:
        ms_per = (max(fps) - min(fps) + 1) * 1000.0 / total_all
    else:
        ms_per = 1.0
    names = {}
    npath = os.path.join(ROOT, 'config', f'{game}.names')
    if os.path.exists(npath):
        for l in open(npath):
            l = l.split('#')[0].split()
            if len(l) >= 2:
                names[int(l[0], 16)] = l[1]

    def fn_of(pc):
        rel = pc - base + imagebase
        i = bisect.bisect_right(addrs, rel) - 1
        return syms[i][1] if i >= 0 and rel - addrs[i] < 0x100000 else '(outside the exe: driver / system libraries)'

    if '--timeline' in a or '--worst' in a:
        per = {}
        for pc, ph, sec, n in samples:
            if (ph >= 128 and (ph & 63) == 10) or (64 <= ph < 128):
                continue
            per.setdefault(sec, [0] * len(PHASES))[min(ph & 63, len(PHASES) - 1)] += n
        secs = sorted(per)
        if '--worst' in a:
            k = int(a[a.index('--worst') + 1])
            busy = [x for x in secs if sum(per[x]) - per[x][10] > 0.5 * sum(per[x])]
            secs = sorted(sorted(busy, key=lambda x: fps.get(x, 0))[:k])
            print(f'the {k} slowest game seconds (fewest frames presented):')
        print(f'{"sec":>5} {"frames":>6}  ' + ' '.join(f'{x:>8}' for x in SHORT) + '   (ms of each second)')
        for x in secs:
            if lo <= x <= hi:
                print(f'{x:5d} {fps.get(x, 0):6d}  ' + ' '.join(f'{round(v * ms_per):8d}' for v in per[x]))
        print('(a game second = 60 VI fields; "frames" = frames presented in it. Windows profiles: wall-clock ms.)')
        return
    per_fn, per_ph, total = {}, [0] * len(PHASES), 0
    per_ph_gx, total_gx, total_other = [0] * len(PHASES), 0, 0
    for pc, ph, sec, n in samples:
        if not lo <= sec <= hi:
            continue
        if 64 <= ph < 128:
            total_other += n
            continue
        if ph >= 128:
            per_ph_gx[min(ph & 63, len(PHASES) - 1)] += n
            total_gx += n
            if (ph & 63) == 10:
                continue
        else:
            per_ph[min(ph, len(PHASES) - 1)] += n
            total += n
        fn = fn_of(pc)
        per_fn[fn] = per_fn.get(fn, 0) + n
    if not total and not total_gx:
        sys.exit('no samples (in that range)')
    nf = sum(v for k_, v in fps.items() if lo <= k_ <= hi)
    rng = f' in game seconds {max(lo, 0)}-{min(hi, max(fps or [0]))}' if lo >= 0 or hi < 1 << 30 else ''
    print(f'{total} samples ({ms_per:.2f} ms of {"wall-clock" if clock == "wall" else "CPU"} time each){rng}'
          + (f', {nf} frames presented -> {total * ms_per / nf:.1f} ms per frame' if nf else ''))
    if any(per_ph[1:]):
        print('by phase (what the engine was doing)' + (' - GAME THREAD:' if total_gx else ':'))
        for i, n in sorted(enumerate(per_ph), key=lambda x: -x[1]):
            if n:
                print(f'  {100 * n / total:5.1f}%  {PHASES[i]}' + (f'   ({n * ms_per / nf:.1f} ms per frame)' if nf else ''))
    if total_gx and clock != 'wall':
        print('  NOTE: CPU-time profile (Linux) - a thread blocked in a wait uses no CPU, so "waiting for the GX thread" and the GX\n'
              '  thread\'s idle are NOT sampled here. The [perf] line "GX thread: game waited N ms per frame" (wall clock) is\n'
              '  the real wait. Windows profiles are wall-clock and show it. (v1.41: 0.07 here vs 5.35 ms in [perf])')
    if total_gx:
        print('GX THREAD (GX_THREAD: command parsing + rendering in parallel with the game):')
        for i, n in sorted(enumerate(per_ph_gx), key=lambda x: -x[1]):
            if n:
                lab = 'idle (waiting for commands)' if i == 10 else PHASES[i]
                print(f'  {100 * n / total_gx:5.1f}%  {lab}' + (f'   ({n * ms_per / nf:.1f} ms per frame)' if nf else ''))
    if total_other:
        print(f'other threads (GL driver workers): {total_other * ms_per / max(nf, 1):.1f} ms of CPU per frame (not ours; on a real GPU ~0)')
    if elapsed and fps:
        fr_all = sum(fps.values())
        print(f'wall clock: {elapsed / 1000:.1f} s for {fr_all} frames = {elapsed / max(fr_all, 1):.1f} ms per frame overall '
              f'(includes boot; flat-out replays: this is the speed)')
    areas = {}
    for fn, n in per_fn.items():
        lab = next((l for l, rx in AREAS if re.search(rx, fn)), 'other (libc/GL/driver/main/...)')
        areas[lab] = areas.get(lab, 0) + n
    print('by code area' + (' (both engine threads, busy samples):' if total_gx else ':'))
    allfn = sum(per_fn.values()) or 1
    for lab, n in sorted(areas.items(), key=lambda x: -x[1]):
        print(f'  {100 * n / allfn:5.1f}%  {lab}')
    out = per_fn.get('(outside the exe: driver / system libraries)', 0)
    mapped = allfn - out
    if mapped < 0.02 * allfn:
        print(f'WARNING: no sample mapped to a function in {binary} - wrong executable/.syms for this profile? '
              f'(pass --bin; a Sentinel game: games/<g>/<g>, a Windows profile: <exe>.syms next to it)')
    print(f'\ntop {top} functions:')
    for fn, n in sorted(per_fn.items(), key=lambda x: -x[1])[:top]:
        g = re.match(r'^f\w*_([0-9a-f]{8})$', fn)
        label = f'  [{names[int(g.group(1), 16)]}]' if g and int(g.group(1), 16) in names else ''
        print(f'  {100 * n / allfn:5.1f}%  {fn}{label}')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    import clierr; clierr.run(main)
