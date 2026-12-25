#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --compare env: -"""

























import glob
import os
import re
import sys

ROW = re.compile(r'\[bench\] RESULT (\S+): ([\d.]+) fps avg \| frame ms median ([\d.]+), 99% ([\d.]+), worst ([\d.]+) \| '
                 r'VI ([\d.]+)/s \| per frame: primitives ([\d.]+) ms, present ([\d.]+) ms, rest ([\d.-]+) ms(?: \(idle ([\d.]+) ms\))? \| '
                 r'([\d.]+) prims \(([\d.]+) GX\), ([\d.]+) draws, ([\d.]+) tex uploads(?: \| stutters (\d+))?')


def resolve(path):
    ""
    if os.path.isdir(path):
        runs = sorted(glob.glob(os.path.join(path, 'run*')), key=lambda p: int(re.sub(r'\D', '', os.path.basename(p)) or 0))
        runs = [r for r in runs if os.path.isdir(r)]
        if runs and not glob.glob(os.path.join(path, '*_log.txt')):
            path = runs[-1]
        files = sorted(glob.glob(os.path.join(path, '*_log.txt'))) or [os.path.join(path, 'results.txt')]
        summ = os.path.join(path, 'summary.txt')
        return path, [f for f in files if os.path.exists(f)], summ if os.path.exists(summ) else None
    return os.path.dirname(path), [path], None


def load(path):
    where, files, summ = resolve(path)
    lines = []
    for f in files:
        lines += open(f, errors='replace').read().splitlines()
    rows, failed = {}, []
    for l in lines:
        m = ROW.search(l)
        if m:
            g = m.groups()
            rows[g[0]] = dict(fps=float(g[1]), med=float(g[2]), p99=float(g[3]), worst=float(g[4]), vi=float(g[5]),
                              prim=float(g[6]), pres=float(g[7]), rest=float(g[8]),
                              idle=float(g[9]) if g[9] else None, prims=float(g[10]), gx=float(g[11]),
                              draws=float(g[12]), tex=float(g[13]), stut=int(g[14]) if g[14] else None)
        elif '[bench] FAILED' in l:
            failed.append(l[l.index('[bench]'):])
    sysl = next((l[l.index('[sys]'):] for l in lines if '[sys]' in l), '[sys] (no hardware line)')
    return dict(where=where, rows=rows, failed=failed, sys=sysl, summary=open(summ).read() if summ else None)


def short_title():
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import gameprofile
        return gameprofile.load(None)['short_title']
    except Exception:
        return '<game>'


def noise_of(rows):
    ""
    for name, r in rows.items():
        twin = rows.get(name + '_again')
        if twin:
            return abs(r['fps'] - twin['fps']), name
    return None, None


VI_MS = 1000 / 60


def busy_ms(r):
    ""
    return 1000 / r['fps'] - (r['idle'] or 0) if r['fps'] > 0 else 0


def paced(r):
    ""


    return r['idle'] is not None and r['fps'] < 58 and busy_ms(r) <= 1000 / r['fps'] - VI_MS


def targets(r):
    ""
    b = busy_ms(r)
    out = []
    for fps, dl in ((30, 2 * VI_MS), (60, VI_MS)):
        if b > dl:
            out.append(f'{b - dl:.1f} ms less work per frame -> {fps} fps')
    return '; '.join(out)


def where_time_goes(r):
    if r['fps'] >= 58:
        return 'full speed'
    if paced(r):
        return f"game-paced: its {busy_ms(r):.1f} ms of work would fit an earlier field, so it is capping itself (not slow)"
    parts = {'renderer CPU work (primitives)': r['prim'], 'GPU/driver (present)': r['pres'],
             'game code + emulation + audio': r['rest'] - (r['idle'] or 0)}
    big = max(parts, key=parts.get)
    t = targets(r) if r['idle'] is not None else ''
    return (f'busy {busy_ms(r):.1f} ms per frame, largest share: {big} = {parts[big]:.1f} ms'
            + (f' | needs {t}' if t else ''))


def suspicious(name, delta, tol):
    ""

    return (f'{name} differs from the baseline by {delta:+.1f} fps in the UNEXPECTED direction (noise limit {tol:.1f}) -> '
            f'something else changed during that run (background program? different scene? check its screenshots/log); '
            f'rerun the benchmark before concluding anything from it.')


def recommendations(rows, noise):
    tol = max(1.0, 2 * (noise or 0))
    base_name = next(iter(rows))
    b = rows[base_name]
    rec = []
    s2 = rows.get('scale2')
    if s2 and s2['fps'] - b['fps'] >= tol:
        rec.append(suspicious('scale2', s2['fps'] - b['fps'], tol))
    elif s2:
        cost = b['fps'] - s2['fps']
        if s2['fps'] >= 58 or cost < tol:
            rec.append(f'GPU_SCALE=2 (sharper picture): costs {max(cost, 0):.1f} fps, within noise or still full speed'
                       f' -> RECOMMEND turning it on (add  set "GPU_SCALE=2"  to Play {short_title()}.bat).')
        else:
            rec.append(f'GPU_SCALE=2 costs {cost:.1f} fps ({s2["fps"]:.1f} fps) -> keep the normal resolution on this PC.')
    ns = rows.get('no_sound')
    if ns:
        gain = ns['fps'] - b['fps']
        rec.append(f'sound emulation costs {gain:.1f} fps -> worth optimising (audio mixing).' if gain >= tol else
                   suspicious('no_sound', gain, tol) if gain <= -tol else
                   f'sound emulation is cheap here ({gain:+.1f} fps, within noise) -> leave it on.')
    old = rows.get('old_renderer')
    if old:
        gain = b['fps'] - old['fps']
        rec.append(f'the speed fixes (draw batching + texture cache) give +{gain:.1f} fps on this PC.' if gain >= tol else
                   f'REGRESSION? the old renderer was {-gain:.1f} fps FASTER than the current one -> investigate.' if gain <= -tol else
                   f'the speed fixes make no measurable difference here ({gain:+.1f} fps): the bottleneck is elsewhere.')
    mp = rows.get('multiplayer')
    if mp:
        rec.append(f'multiplayer: {mp["fps"]:.1f} fps, {where_time_goes(mp)}.')
    for name, r in rows.items():
        if r.get('stut') is not None and r['stut'] > 3:
            rec.append(f'{name}: {r["stut"]} hitches (frames > 2x median) -> look for loading/texture-upload spikes in its log.')
    rec.append(f'baseline ({base_name}): {b["fps"]:.1f} fps, {where_time_goes(b)}.')
    return rec


def table(rows):
    print(f'\n{"run":14s} {"fps":>6s} {"med":>5s} {"99%":>6s} {"worst":>6s} {"VI/s":>5s} | {"prim":>6s} {"pres":>6s} {"rest":>6s} '
          f'{"idle":>6s} {"stut":>4s} | {"prims":>6s} {"draws":>5s}')
    for name, r in rows.items():
        fmt = lambda v, w, p=2: (f'{v:{w}.{p}f}' if v is not None else ' ' * (w - 1) + '-')
        print(f'{name:14s} {r["fps"]:6.1f} {r["med"]:5.1f} {r["p99"]:6.1f} {r["worst"]:6.1f} {r["vi"]:5.1f} | {r["prim"]:6.2f} '
              f'{r["pres"]:6.2f} {r["rest"]:6.2f} {fmt(r["idle"], 6)} {(str(r["stut"]) if r["stut"] is not None else "-"):>4s} | '
              f'{r["prims"]:6.0f} {r["draws"]:5.0f}')


def compare(a, b):
    A, B = load(a), load(b)
    na, _ = noise_of(A['rows'])
    nb, _ = noise_of(B['rows'])
    tol = max(1.0, 2 * max(na or 0, nb or 0))
    print(f'compare: {A["where"]}  ->  {B["where"]}   (differences under {tol:.1f} fps count as noise)')
    for name in A['rows']:
        if name not in B['rows']:
            continue
        ra, rb = A['rows'][name], B['rows'][name]
        d = rb['fps'] - ra['fps']
        verdict = 'no real change' if abs(d) < tol else ('FASTER' if d > 0 else 'SLOWER')
        print(f'  {name:14s} {ra["fps"]:6.1f} -> {rb["fps"]:6.1f} fps ({d:+.1f}) {verdict}; frame median '
              f'{ra["med"]:.1f} -> {rb["med"]:.1f} ms, stutters {ra.get("stut")} -> {rb.get("stut")}')


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(2)
    if a[0] == '--compare':
        if len(a) < 3:
            sys.exit('usage: benchreport.py --compare <before> <after>')
        compare(a[1], a[2])
        return
    R = load(a[0])
    for extra in a[1:]:
        more = load(extra)
        R['rows'].update(more['rows']); R['failed'] += more['failed']
    print(R['sys'])
    if R['summary']:
        print('\nsummary.txt (what the player saw):\n' + R['summary'].rstrip())
    for f in R['failed']:
        print('!!', f)
    rows = R['rows']
    if not rows:
        sys.exit('no [bench] RESULT lines found')
    table(rows)
    noise, nname = noise_of(rows)
    if noise is not None:
        print(f'\nnoise: {nname} vs {nname}_again differ by {noise:.1f} fps -> smaller differences below are not real')
    print('\nrecommendations / diagnosis:')
    for r in recommendations(rows, noise):
        print('  - ' + r)
    b = next(iter(rows.values()))
    if b['idle'] is not None:
        msg = ('headroom: the PC could do more per frame' if b['fps'] >= 58 else
               "NOT CPU-bound: the game caps its own frame rate") if (b['fps'] >= 58 or paced(b)) \
            else f'CPU-bound: the idle is only the wait for the next video field after a missed deadline ({targets(b)})'
        print(f'  - idle {b["idle"]:.1f} ms per frame -> {msg}')
    if b['fps'] >= 58:
        print('-> full speed on this PC.')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    clierr.run(main)
