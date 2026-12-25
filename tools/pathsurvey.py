#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --games --json env: -"""














import glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


PATHS = {
    'gpu':      ('graphics card drawing (GPU ms per frame)', 'per-game render scale (v1.99g), K1 static geometry on the GPU'),
    'gxwait':   ('game waiting for the GX thread (command parsing / vertices)', 'K2 spare cores, GX parse'),
    'game':     ('game code itself (CPU)', 'K3 profile-guided compile; interpreter check if the interpreter is busy'),
    'present':  ('driver present / swap', 'Vsync mode, driver stalls (02 #351)'),
    'picwait':  ('game asleep until its picture was finished', 'adaptive Vsync wait counting (02 #351), token-poll wait (v1.99g)'),
    'readback': ('screen reads waiting for the GPU (EFB copies to RAM)', 'D3 async EFB copies / draw-done wait'),
    'stalls':   ('game thread blocked on the GX thread (host stalls)', 'K2 spare cores, GX parse'),
    'interp':   ('interpreter (code with no translation)', 'TP interpreter check (itinerary)'),
    'switch':   ('thread switches (context loads)', 'I: Metroid stalls (thread switches)'),
    'polls':    ('hardware polling (same register read again)', 'polling overhead (06 SPEED QUEUE 2)'),
    'fifo':     ('FIFO writes on the slow route', 'game-thread feed (v1.99f)'),
}


REG = {'cc00100c': 'graphics token - the game waiting for its picture (token-poll wait, v1.99g)',
       'cc005004': 'sound DSP registers', 'cc005008': 'sound DSP registers', 'cc005030': 'audio DMA registers',
       'cc003000': 'interrupt cause', 'cc006438': 'controller (SI) status'}


def _last(t, rx, cast=float):
    x = re.findall(rx, t)
    return cast(x[-1]) if x else None


def survey(t):
    ""
    d = {}
    vi = _last(t, r'vi_fields=(\d+)', int) or _last(t, r'\bVI=(\d+)', int)
    sec = vi / 60.0 if vi else None
    d['seconds'] = round(sec) if sec else None

    perf = []
    for l in re.findall(r'^\[perf\] .*$', t, re.M):
        g = lambda rx: (lambda m: float(m.group(1)) if m else 0.0)(re.search(rx, l))
        fps = g(r'([\d.]+) fps')
        if fps <= 0:
            continue
        rest, idle = g(r'rest \(game/audio/idle\) ([\d.]+) ms'), g(r'\(idle ([\d.]+) ms\)')
        gxw, pw = g(r'game waited ([\d.]+) ms per frame'), g(r'asleep for finished pictures ([\d.]+) ms')
        parts = {'gpu': g(r'GPU ([\d.]+) ms per frame'), 'gxwait': gxw, 'present': g(r'present ([\d.]+) ms'),
                 'picwait': pw, 'game': max(0.0, rest - idle - gxw - pw)}
        perf.append((fps, parts))
    d['perf_stretches'] = len(perf)
    ir = re.findall(r'internal resolution (\d+)x(\d+)', t)
    if ir:
        d['render_scale'] = max(1, round(int(ir[-1][0]) / 640))
    d['render_auto'] = '[autoscale]' in t
    slow = [p for p in perf if p[0] < 55] or perf
    if slow:
        d['fps_min'] = min(p[0] for p in perf)
        d['fps_mean'] = round(sum(p[0] for p in perf) / len(perf), 1)
        bound = {}
        for fps, parts in slow:
            k = max(parts, key=parts.get)
            bound[k] = bound.get(k, 0) + 1
        d['bound'] = bound
        d['per_frame_ms'] = {k: round(sum(p[1][k] for p in slow) / len(slow), 2) for k in slow[0][1]}

    if sec:
        hs = re.findall(r'host stalls \(game thread blocked[^:]*: (\d+), ([\d.]+) s in total', t)
        if hs:
            d['stalls_pct'] = round(100 * float(hs[-1][1]) / sec, 1)
        rb = _last(t, r'non-blocking screen reads: .*?([\d.]+) ms waiting')
        if rb is not None:
            d['readback_pct'] = round(100 * rb / 1000 / sec, 1)
        it = _last(t, r'interpreter: \d+ calls into code with no translation, (\d+) instructions interpreted', int)
        if it is not None:
            d['interp_M_s'] = round(it / sec / 1e6, 2)
        cl = _last(t, r'context loads=(\d+)', int)
        if cl is not None:
            d['switch_k_s'] = round(cl / sec / 1e3, 1)
        pl = re.findall(r'hardware polls \(same register read again, same value\): (.*)', t)
        if pl:
            regs = sorted(((int(n), a) for a, n in re.findall(r'(\w+)=(\d+)', pl[-1])), reverse=True)
            d['polls_k_s'] = round(sum(n for n, _ in regs) / sec / 1e3, 1)
            d['polls_top'] = regs[0][1] if regs else None
        fb = _last(t, r'FIFO writes: (\d+) bytes from the game', int)
        if fb:
            d['fifo_MB_s'] = round(fb / sec / 1e6, 2)
            cw = _last(t, r'(\d+) writes through the cached entry', int) or 0
            rw = _last(t, r'FIFO recording \(unlinked, multi-buffer\): (\d+) writes', int) or 0

            d['fifo_short_pct'] = round(min(100.0, 100 * 4 * (cw + rw) / fb))
        pw = re.findall(r'game waited for its pictures \(GX thread behind\): ([\d.]+) s in total, ([\d.]+) s of it spinning', t)
        if pw:
            d['picwait_pct'] = round(100 * float(pw[-1][0]) / sec, 1)
            d['picwait_spin_pct'] = round(100 * float(pw[-1][1]) / sec, 1)
        d['multibuffer'] = 'multi-buffer FIFO mode' in t
        sk = _last(t, r'elastic clock: .*?([\d.]+) s skipped')
        if sk is not None:
            d['clock_skipped_s'] = sk
    return d


def ranked(d):
    ""
    out = []
    pm, bound = d.get('per_frame_ms') or {}, d.get('bound') or {}
    nslow = sum(bound.values())
    for k in ('gpu', 'gxwait', 'game', 'present', 'picwait'):
        if bound.get(k):
            out.append((k, round(100 * bound[k] / nslow), f'filled {bound[k]} of {nslow} slow 10 s stretches '
                        f'({pm.get(k, 0):.1f} ms per frame)'))
    if d.get('picwait_pct') and not bound.get('picwait'):
        out.append(('picwait', min(100, round(d['picwait_pct'])), f'{d["picwait_pct"]}% of the session ({d.get("picwait_spin_pct", 0)}% '
                    'spinning on the token register)'))
    for k, key, why in (('stalls', 'stalls_pct', '% of the session the game thread was blocked'),
                        ('readback', 'readback_pct', '% of the session spent waiting for screen reads')):
        if d.get(key):
            out.append((k, min(100, round(d[key])), f'{d[key]}{why}'))
    if d.get('interp_M_s'):
        out.append(('interp', min(100, round(d['interp_M_s'] * 10)), f'{d["interp_M_s"]} M instructions/s interpreted'))
    if d.get('switch_k_s') is not None and d['switch_k_s'] > 5:
        out.append(('switch', min(100, round(d['switch_k_s'])), f'{d["switch_k_s"]}k thread switches/s'))
    if d.get('polls_k_s') is not None and d['polls_k_s'] > 50:
        top = d.get('polls_top') or ''
        out.append(('polls', min(100, round(d['polls_k_s'] / 10)), f'{d["polls_k_s"]}k repeated hardware reads/s, most at {top}'
                    + (REG.get(top, '') and f' ({REG[top]})')))
    if d.get('fifo_short_pct') is not None and d.get('fifo_MB_s', 0) > 5 and d['fifo_short_pct'] < 50:
        out.append(('fifo', 100 - d['fifo_short_pct'], f'{d["fifo_MB_s"]} MB/s of FIFO writes, only ~{d["fifo_short_pct"]}% '
                    'on the short route'))
    return sorted(out, key=lambda x: -x[1])


def report(d, name=''):
    L = [f'engine paths{" - " + name if name else ""} ({d.get("seconds") or "?"} s'
         + (f', fps min {d["fps_min"]:.0f} / mean {d["fps_mean"]:.0f}' if d.get('fps_min') is not None else ', no slow stretches logged')
         + ')']
    r = ranked(d)
    sc = d.get('render_scale')
    if r and r[0][0] == 'gpu' and sc and sc > 1:
        L.append(f'  RESOLUTION: the graphics card filled the slow stretches at {sc}x - try {sc - 1}x for this game, or "automatic"'
                 + (' (already automatic: it steps down by itself)' if d.get('render_auto') else ' (learns the right step game by game, v1.83)'))
    if not r:
        L.append('  nothing stands out (no slow stretch, no heavy path logged)')
    for i, (k, s, why) in enumerate(r[:5]):
        L.append(f'  {"HOTTEST" if i == 0 else "then   "} {PATHS[k][0]}: {why} -> {PATHS[k][1]}')
    return '\n'.join(L)


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == '--json':
        print(json.dumps(survey(open(a[1], errors='replace').read()), indent=1)); return 0
    if a[0] == '--games':
        tops = {}
        for f in sorted(glob.glob(os.path.join(ROOT, 'games', '*', 'scanrun_log.txt'))):
            g = os.path.basename(os.path.dirname(f))
            r = ranked(survey(open(f, errors='replace').read()))
            print(f'{g:20s} ' + ('; '.join(f'{k} {s}' for k, s, _ in r[:3]) or '-'))
            if r:
                tops[r[0][0]] = tops.get(r[0][0], []) + [g]
        print('\nhottest path per game:')
        for k, gs in sorted(tops.items(), key=lambda x: -len(x[1])):
            print(f'  {PATHS[k][0]} ({len(gs)}): {", ".join(gs)} -> {PATHS[k][1]}')
        return 0
    for f in a:
        if not os.path.exists(f):
            print(f'pathsurvey: no such log: {f}'); return 2
        print(report(survey(open(f, errors='replace').read()), os.path.basename(os.path.dirname(os.path.dirname(f))) + '/' + os.path.basename(f)))
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
