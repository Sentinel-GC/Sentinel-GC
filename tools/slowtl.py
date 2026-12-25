#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --frames --mark env: -"""












import re
import sys

COLS = ['frame', 'gx_prims', 'gx_present', 'gx_copies', 'game_waited_gx', 'asleep_pictures', 'host_stall',
        'drv_submits', 'drv_presents', 'gx_waited_drv', 'gpu', 'prims', 'draws', 'uploads', 'copies', 'underruns', 'idle', 'all']
NAMES = {'gx_prims': 'GX thread: primitives', 'gx_present': 'GX thread: present', 'gx_copies': 'GX thread: screen copies',
         'game_waited_gx': 'game thread: waited for the GX thread', 'asleep_pictures': 'game thread: asleep for finished pictures',
         'host_stall': 'game thread: stalled (not by the GX thread)', 'drv_submits': 'Vulkan driver: submits', 'drv_presents': 'Vulkan driver: presents',
         'gx_waited_drv': 'GX thread: waited for the driver thread', 'gpu': 'GPU', 'game_work': 'game thread: its own work (game code, sound)',
         'game_idle': 'game thread: idle (the game waits by itself)'}
HEAD = re.compile(r'^\[slowtl\] (\d+): (.*?) \| the last (\d+) frames at VI field (\d+), renderer (\w+)(, GX thread on)?')
ROW = re.compile(r'^\[slowtl\] (\d+) (-?\d+): (.*)$')


def parse(text):
    ""
    out = {}
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            out[int(m.group(1))] = {'why': m.group(2), 'field': int(m.group(4)), 'renderer': m.group(5),
                                    'gxthread': bool(m.group(6)), 'frames': []}
            continue
        m = ROW.match(line)
        if m and int(m.group(1)) in out:
            v = re.findall(r'-?\d+(?:\.\d+)?', m.group(3))
            if len(v) != len(COLS):
                continue
            f = dict(zip(COLS, map(float, v))); f['k'] = int(m.group(2))

            idle = f['frame'] * f['idle'] / f['all'] if f['all'] else 0.0



            waits = f['game_waited_gx'] + f['asleep_pictures']
            f['host_stall'] = max(0.0, f['host_stall'] - waits)
            blocked = waits + f['host_stall']
            idle = min(idle, max(0.0, f['frame'] - blocked))
            f['game_idle'] = idle
            f['game_work'] = max(0.0, f['frame'] - blocked - idle)
            out[int(m.group(1))]['frames'].append(f)
    return {k: v for k, v in out.items() if v['frames']}


def _avg(fr, key):
    return sum(f[key] for f in fr) / len(fr) if fr else 0.0


def analyse(d):
    ""
    fr = [f for f in d['frames'] if f['frame'] > 0]
    m = re.search(r'usual (\d+)', d['why'])
    ft = sorted(f['frame'] for f in fr)
    base = 1000.0 / int(m.group(1)) if m and int(m.group(1)) > 0 else ft[len(ft) // 4]
    slow = [f for f in fr if f['frame'] > base * 1.25]
    norm = [f for f in fr if f['frame'] <= base * 1.25]
    r = {'base_ms': base, 'n': len(fr), 'n_slow': len(slow), 'slow': slow, 'normal': norm, 'rows': [], 'counts': []}
    if not slow:
        r['verdict'] = ('no slow frame in the timeline (frames at the usual %.1f ms): the sound crackled or the second was '
                        'short of frames without any long one - look at the underruns column and the [perf] lines' % base)
        return r
    r['slow_ms'] = _avg(slow, 'frame'); r['norm_ms'] = _avg(norm, 'frame') if norm else base
    r['worst_ms'] = max(f['frame'] for f in slow)
    for key in ('gx_prims', 'gx_present', 'gx_copies', 'gx_waited_drv', 'game_work', 'game_idle', 'game_waited_gx', 'asleep_pictures',
                'host_stall', 'drv_submits', 'drv_presents', 'gpu'):
        s, n = _avg(slow, key), _avg(norm, key) if norm else 0.0
        r['rows'].append((key, s, n, s - n))
    for key in ('prims', 'draws', 'uploads', 'copies', 'underruns'):
        r['counts'].append((key, _avg(slow, key), _avg(norm, key) if norm else 0.0))
    v = {k: s for k, s, _, _ in r['rows']}
    sm = r['slow_ms']
    gx_busy = v['gx_prims'] + v['gx_present'] + v['gx_copies']
    r['gx_busy'] = gx_busy
    over = sm - base
    if v['host_stall'] >= 0.5 * over and v['host_stall'] > v['game_waited_gx']:
        r['verdict'] = 'a STALL of the game thread: %.1f ms of each slow frame (%.1f ms) it could not run' % (v['host_stall'], sm)
    elif v['gpu'] >= 0.8 * sm and v['gpu'] >= gx_busy * 0.9:
        r['verdict'] = 'GPU-BOUND: the graphics card worked %.1f ms of each %.1f ms slow frame' % (v['gpu'], sm)
    elif d['gxthread'] and gx_busy >= 0.75 * sm:
        parts = sorted((('primitives', v['gx_prims']), ('present', v['gx_present']), ('screen copies', v['gx_copies'])), key=lambda x: -x[1])
        drv = v['drv_submits'] + v['drv_presents']
        r['verdict'] = ('GX-THREAD-BOUND: the GX thread was busy %.1f ms of each %.1f ms slow frame (%s); the game thread waited %.1f ms for it'
                        % (gx_busy, sm, ', '.join('%s %.1f' % p for p in parts), v['game_waited_gx'] + v['asleep_pictures']))
        if drv >= 0.4 * gx_busy:
            r['verdict'] += '; %.1f ms of that is the graphics DRIVER (submits %.1f, presents %.1f)' % (drv, v['drv_submits'], v['drv_presents'])
    elif v['game_work'] >= 0.75 * sm:
        r['verdict'] = ('GAME-THREAD (CPU)-BOUND: the game thread worked %.1f ms of each %.1f ms slow frame; the GX thread only %.1f ms, the GPU %.1f ms'
                        % (v['game_work'], sm, gx_busy, v['gpu']))
    elif not d['gxthread'] and gx_busy + v['game_work'] >= 0.75 * sm:
        r['verdict'] = ('ONE THREAD does everything (no GX thread): drawing %.1f ms + game %.1f ms of each %.1f ms slow frame'
                        % (gx_busy, max(0.0, v['game_work'] - gx_busy), sm))
    elif v['game_idle'] >= 0.4 * sm:
        r['verdict'] = 'the game PACED itself: idle %.1f ms of each %.1f ms frame (not a slowdown of ours)' % (v['game_idle'], sm)
    else:
        top = sorted(r['rows'], key=lambda x: -x[3])[:3]
        r['verdict'] = 'NOT CLEAR from the timeline; the largest increases: ' + ', '.join('%s +%.1f ms' % (NAMES[k], d_) for k, _, _, d_ in top)
    return r


def report(d, n, frames=False):
    r = analyse(d)
    out = ['SLOW MOMENT %d (VI field %d = game minute %d:%02d, %s%s): %s' % (
        n, d['field'], d['field'] // 3600, d['field'] // 60 % 60, d['renderer'], ', GX thread' if d['gxthread'] else '', d['why'])]
    if not r['n_slow']:
        out.append('  ' + r['verdict']); return '\n'.join(out)
    out.append('  %d of %d frames slow: %.1f ms on average, worst %.1f ms (usual %.1f ms; the normal frames before: %.1f ms)'
               % (r['n_slow'], r['n'], r['slow_ms'], r['worst_ms'], r['base_ms'], r['norm_ms']))
    out.append('  VERDICT: ' + r['verdict'])
    out.append('  per slow frame (normal frame, change), ms:')
    for k, s, nn, dd in r['rows']:
        if s >= 0.05 or nn >= 0.05:
            out.append('    %-46s %6.2f  (%6.2f, %+6.2f)' % (NAMES[k], s, nn, dd))
    ch = ['%s %.0f (normal %.0f)' % (k, s, nn) for k, s, nn in r['counts'] if k != 'underruns' and (s or nn)]
    out.append('  the scene per slow frame: ' + (', '.join(ch) or '-'))
    un = sum(f['underruns'] for f in d['frames'])
    if un:
        out.append('  audio underruns in these frames: %d' % un)
    if frames:
        for f in r['slow']:
            out.append('    frame %4d: %6.1f ms | GX %5.1f + %5.1f + %5.1f | game waited %5.1f, work %5.1f | GPU %5.1f | %d prims %d draws'
                       % (f['k'], f['frame'], f['gx_prims'], f['gx_present'], f['gx_copies'], f['game_waited_gx'] + f['asleep_pictures'],
                          f['game_work'], f['gpu'], f['prims'], f['draws']))
    return '\n'.join(out)


def summary(text):
    ""
    return [(n, d['why'], analyse(d)['verdict']) for n, d in parse(text).items()]


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(a) != 1 and not (len(a) == 2 and '--mark' in sys.argv):
        print(__doc__); return 2
    only = None
    if '--mark' in sys.argv:
        only = int(sys.argv[sys.argv.index('--mark') + 1]); a = [x for x in a if x != str(only)] or a
    try:
        text = open(a[0], encoding='utf-8', errors='replace').read()
    except OSError as e:
        print(f'slowtl: cannot read {a[0]}: {e}'); return 2
    tl = parse(text)
    if not tl:
        print('slowtl: no slow-moment timeline in this log (no slow second / sound crackle in the run, an engine before '
              'v2.00l, or SLOW_TIMELINE=0)'); return 1
    verdicts = {}
    for n, d in tl.items():
        if only is None or n == only:
            print(report(d, n, '--frames' in sys.argv)); print()
        verdicts.setdefault(analyse(d)['verdict'].split(':')[0].split(' of ')[0], []).append(n)
    if only is None and len(tl) > 1:
        print('ALL %d SLOW MOMENTS BY CAUSE: ' % len(tl) + '; '.join('%s x%d' % (k, len(v)) for k, v in sorted(verdicts.items(), key=lambda x: -len(x[1]))))
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
