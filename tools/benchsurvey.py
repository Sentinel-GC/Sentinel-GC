#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""










import os
import re
import sys

ROW = re.compile(r'^(.{28}) +([\d.]+) +([\d.]+) +(\d+) +(\d+) +(\d+)(?: +([\d.]+) +([\d.]+) +([\d.]+))?(?: +([\d.]+))?  (.*)$')


def parse(text):
    games, cur = {}, None
    none, notes = [], []
    for l in text.splitlines():
        m = re.match(r'=== Speed test: (\S+), ', l)
        if m:
            cur = games.setdefault(m.group(1), {'rows': {}})
            continue
        m = re.match(r'--- (\S+): no recording made with this engine yet', l)
        if m:
            none.append(m.group(1)); cur = None; continue
        if cur is None:
            continue
        m = ROW.match(l)
        if m and not l.startswith('setting'):
            name = m.group(1).strip()
            cur['rows'][name] = dict(time=float(m.group(2)), fps=float(m.group(3)), stalls=int(m.group(4)), worst=int(m.group(5)),
                                     p99=float(m.group(7) or 0), jitter=float(m.group(8) or 0), gpu=float(m.group(9) or 0),
                                     play=float(m.group(10) or 0), runs=m.group(11))
    return games, none


def survey(text):
    games, none = parse(text)
    out = []
    slow, rend, stut, gpub, broken = [], [], [], [], []
    for g, d in games.items():
        rows = {k: v for k, v in d['rows'].items() if 'END' in v['runs']}
        if not rows:
            broken.append(g); continue
        best = max(rows.items(), key=lambda kv: kv[1]['play'] or kv[1]['fps'])
        pf = best[1]['play'] or best[1]['fps']
        if pf < 55:
            slow.append((pf, g, best[0]))
        gl, vk = rows.get('OpenGL'), rows.get('Vulkan')
        if gl and vk:
            a, b = gl['play'] or gl['fps'], vk['play'] or vk['fps']
            rend.append((g, a, b, gl['p99'], vk['p99'], gl['jitter'], vk['jitter']))
        mine = rows.get('your settings') or best[1]
        if mine['p99'] or mine['jitter']:
            stut.append((mine['p99'], mine['jitter'], g))
        if mine['gpu'] and (mine['play'] or mine['fps']) and mine['gpu'] >= 0.8 * 1000 / (mine['play'] or mine['fps']):
            gpub.append((mine['gpu'], g))
    out.append(f'benchsurvey: {len(games)} game(s) tested, {len(none)} without a recording of this engine, '
               f'{len(broken)} without a clean run')
    out.append('below full speed in play (best setting):')
    out += [f'  {pf:5.1f} fps  {g}  (best: {s})' for pf, g, s in sorted(slow)] or ['  none - every tested game reached ~60 fps']
    if rend:
        out.append('OpenGL vs Vulkan (play fps; 99 % frame ms; jitter ms):')
        for g, a, b, pa, pb, ja, jb in sorted(rend):
            win = 'Vulkan' if b > a * 1.03 else 'OpenGL' if a > b * 1.03 else 'same'
            steady = 'Vulkan' if pb and pa and pb < pa * 0.9 else 'OpenGL' if pa and pb and pa < pb * 0.9 else 'same'
            out.append(f'  {g:20s} OpenGL {a:5.1f} / Vulkan {b:5.1f}  -> faster: {win}; steadier: {steady} '
                       f'(99 % {pa:.1f} / {pb:.1f} ms, jitter {ja:.2f} / {jb:.2f})')
        vw = sum(1 for g, a, b, *_ in rend if b > a * 1.03); ow = sum(1 for g, a, b, *_ in rend if a > b * 1.03)
        out.append(f'  -> Vulkan faster in {vw}, OpenGL faster in {ow}, the same in {len(rend) - vw - ow} of {len(rend)} games')
    if stut:
        out.append('most stutter (your settings; 99 % frame ms, jitter ms):')
        out += [f'  {p:6.1f} ms  jitter {j:5.2f}  {g}' for p, j, g in sorted(stut, reverse=True)[:8]]
    if gpub:
        out.append('graphics-card-bound (GPU ms per frame >= 80 % of the frame):')
        out += [f'  {ms:6.2f} ms  {g}' for ms, g in sorted(gpub, reverse=True)]
    if none:
        out.append('not tested - no session with this engine yet (play once): ' + ', '.join(none))
    if broken:
        out.append('no clean run (replay did not reach END - the developer: replay.py on that recording): ' + ', '.join(broken))
    out.append('next: notes 14 J-SPEED for the slowest games (intake analyse -> hotcode / gxinspect fill -> speedab)')
    return '\n'.join(out)


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    print(survey(open(a[0], encoding='utf-8', errors='replace').read()))
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
