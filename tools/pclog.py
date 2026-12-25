#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all --game --stage env: -"""














import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

PERF = re.compile(r'\[perf\] ([\d.]+) s: ([\d.]+) fps, ([\d.]+) VI/s \| per frame: primitives ([\d.]+) ms, present ([\d.]+) ms, '
                  r'rest \(game/audio/idle\) ([\d.-]+) ms(?: \(idle ([\d.]+) ms\))? \| ([\d.]+) prims, ([\d.]+) draws, '
                  r'([\d.]+) texture uploads')
GPUMS = re.compile(r'\| GPU ([\d.]+) ms per frame')
UNDER = re.compile(r'\| audio underruns (\d+)')
COPIES = re.compile(r'EFB copies ([\d.]+) per frame')
DVD = re.compile(r'\[dvd\] read (\S+) \+[0-9a-f]+ len ([0-9a-f]+)')


GXWAIT = re.compile(r'\| GX thread: game waited ([\d.]+) ms per frame')
SMOOTH = re.compile(r'\| smoothness: frame ([\d.]+) ms median, ([\d.]+) ms 99%, 1% low (\d+) fps, jitter ([\d.]+) ms, uneven ([\d.]+) %')


def parse_perf(line):
    m = PERF.search(line)
    if not m:
        return None
    g = m.groups()
    gm = GPUMS.search(line)
    gw = GXWAIT.search(line)
    return dict(secs=float(g[0]), fps=float(g[1]), vi=float(g[2]), prim=float(g[3]), pres=float(g[4]), rest=float(g[5]),
                idle=float(g[6]) if g[6] else None, prims=float(g[7]), draws=float(g[8]), tex=float(g[9]),
                gpu=float(gm.group(1)) if gm and float(gm.group(1)) > 0 else None,
                under=int(UNDER.search(line).group(1)) if UNDER.search(line) else 0,
                copies=float(COPIES.search(line).group(1)) if COPIES.search(line) else 0.0,
                gxwait=float(gw.group(1)) if gw else None,
                smooth=tuple(float(x) for x in SMOOTH.search(line).groups()) if SMOOTH.search(line) else None)


def verdict(rows):
    fps = sum(r['fps'] for r in rows) / len(rows)
    idles = [r['idle'] for r in rows if r['idle'] is not None]
    idle = sum(idles) / len(idles) if idles else None
    prim = sum(r['prim'] for r in rows) / len(rows)
    rest = sum(r['rest'] for r in rows) / len(rows)
    if sum(r['vi'] for r in rows) / len(rows) > 65:
        return 'fast-forward (TURBO / benchmark phase 0) - timing not meaningful'
    if len(rows) >= 3 and len({r['prims'] for r in rows}) == 1 and rows[0]['prims'] > 0:
        return 'static screen (pause menu / loading?) - ignore for speed'
    if fps >= 58:
        return 'full speed'
    if idle is not None and fps > 0 and 1000 / fps - idle <= 1000 / fps - 1000 / 60:
        return f'game-paced (idle {idle:.1f} ms/frame): the game waits, a frame cap - not slowness'
    gpus = [r['gpu'] for r in rows if r.get('gpu')]
    if gpus and fps > 0 and sum(gpus) / len(gpus) >= 0.8 * 1000 / fps:



        cp = sum(r.get('copies', 0) for r in rows) / len(rows)
        if cp >= 1:
            return (f'unclear: GPU timeline {sum(gpus) / len(gpus):.1f} ms/frame includes gaps from {cp:.0f} EFB readbacks per '
                    f'frame - read the .prof (profreport --worst) to see if the CPU or the GPU is the limit')
        return f'GPU-bound: the graphics card needs {sum(gpus) / len(gpus):.1f} ms per frame ({1000 / fps:.1f} ms available at this fps)'
    waits = [r['gxwait'] for r in rows if r.get('gxwait') is not None]
    if waits and fps > 0:


        w = sum(waits) / len(waits)
        if w >= 0.25 * 1000 / fps:
            return (f'CPU-bound: GX thread (rendering) - the game waits {w:.1f} ms of each {1000 / fps:.1f} ms frame for it; '
                    f'primitives {prim:.1f} ms/frame on that thread')
        return f'CPU-bound: game code / emulation (game thread; it waits only {w:.1f} ms/frame for the GX thread)'
    if idle is None:
        return ('slow; old exe without idle measurement - renderer CPU work is the largest part' if prim > rest - 8
                else 'slow; old exe without idle measurement - unclear if game code or idle')
    return 'CPU-bound: renderer (primitives)' if prim >= rest - idle else 'CPU-bound: game code / emulation (rest)'


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(2)
    game = a[a.index('--game') + 1] if '--game' in a else None
    if '--stage' in a:
        import gameprofile
        prof = gameprofile.load(game)
        pc = prof['pc_port_dir'].rstrip('\\')
        print('stage_files paths:')
        for n in (f'{prof["game"]}_log.txt', 'bench\\results.txt'):
            print(f'  {pc}\\{n}')
        print(f'then: pclog.py "<stagedPath printed by stage_files>"  (under work/<connected folder>/...)')
        return
    path = a[0]
    lines = open(path, errors='replace').read().splitlines()

    print('== build / hardware')
    keys = ('[sys]', '[sdl] window', '[gl]', '[sdl] audio', '[ax] ucode', '[zelda] ucode', '[modules]')
    seen = set()
    for l in lines:
        for k in keys:
            if l.startswith(k) and l not in seen:
                seen.add(l); print('  ' + l[:170])
    if not any(l.startswith('[sys]') for l in lines):
        print('  (no [sys] line: exe older than v1.11)')
    if not any(l.startswith('[sys] engine:') for l in lines):
        print('  (no "[sys] engine:" line: built by an engine older than v1.32 - check it was rebuilt after the update)')

    print('== input')
    inp = [l for l in lines if l.startswith('[input]') and ('controller:' in l or 'first' in l or 'disconnected' in l
                                                             or 'connected' in l or 'no controller' in l or 'guid' in l)]
    for l in inp[:12]:
        print('  ' + l[:150])
    if not inp:
        print('  (no [input] lines)')

    print('== timeline (segments split at loads > 1 MB)')
    for l in lines:
        if l.startswith('[smooth] session'):
            print('  ' + l[:200])
    gp = [l for l in lines if l.startswith('[gpuprof] session') or l.startswith('[gpuprof]   ')]
    if gp:
        print('  graphics card time (GPUPROF, measured frames):')
        for l in gp[:14]:
            print('    ' + l[len('[gpuprof] '):].strip()[:220])
    try:
        import slowtl
        sl = slowtl.summary('\n'.join(lines))
    except Exception:
        sl = []
    if sl:
        print(f'  slow moments with a frame timeline: {len(sl)} (slowtl.py <log> for the numbers)')
        for n, why, v in sl[:10]:
            print('    %d: %s -> %s' % (n, why.split(' | ')[0][:60], v[:170]))
    segs, cur, load_bytes, biggest = [], {'label': 'boot', 'rows': [], 'desync': 0}, 0, ('', 0)
    for l in lines:
        m = DVD.search(l)
        if m:
            n = int(m.group(2), 16)
            load_bytes += n
            if n > biggest[1]:
                biggest = (m.group(1), n)
            continue
        if 'DESYNC' in l:
            cur['desync'] += 1
        p = parse_perf(l)
        if p:
            if load_bytes > 1 << 20 and cur['rows']:
                segs.append(cur)
                cur = {'label': f'after loading {biggest[0]} ({load_bytes >> 20} MB)', 'rows': [], 'desync': 0}
            load_bytes, biggest = 0, ('', 0)
            cur['rows'].append(p)
            if '--all' in a:
                print(f'    [{len(segs)}] ' + l[:150])
    segs.append(cur)
    for i, s in enumerate(segs):
        r = s['rows']
        if not r:
            continue
        av = lambda k: sum(x[k] for x in r) / len(r)
        idles = [x['idle'] for x in r if x['idle'] is not None]
        print(f'  [{i}] {s["label"]}: {sum(x["secs"] for x in r) / 60:.1f} min | fps {av("fps"):.1f} (min {min(x["fps"] for x in r):.1f}),'
              f' VI {av("vi"):.1f}/s | ms/frame prim {av("prim"):.2f}, present {av("pres"):.2f}, rest {av("rest"):.2f}'
              + (f', idle {sum(idles) / len(idles):.2f}' if idles else '') +
              f' | {av("prims"):.0f} prims, {av("draws"):.0f} draws, {av("tex"):.2f} tex/f'
              + (f' | GPU {sum(x["gpu"] for x in r if x.get("gpu")) / max(1, sum(1 for x in r if x.get("gpu"))):.1f} ms/f'
                 if any(x.get('gpu') for x in r) else '')
              + (f' | {sum(x.get("under", 0) for x in r)} audio underruns (clicks)' if any(x.get('under') for x in r) else '')
              + (f' | {s["desync"]} DESYNC' if s['desync'] else ''))
        sm = [x['smooth'] for x in r if x.get('smooth')]
        if sm:
            print(f'      smoothness: 1% low {min(q[2] for q in sm):.0f} fps (worst 10 s), 99% frame up to {max(q[1] for q in sm):.1f} ms, '
                  f'jitter {sum(q[3] for q in sm) / len(sm):.2f} ms, uneven frames {sum(q[4] for q in sm) / len(sm):.1f} %'
                  + ('  <- UNEVEN PACING (feels rough even at this fps)' if sum(q[3] for q in sm) / len(sm) > 0.25 * 1000 / max(1, av('fps')) else ''))

        static, run = 0, 1
        for j in range(1, len(r) + 1):
            if j < len(r) and r[j]['prims'] == r[j - 1]['prims'] and r[j]['prims'] > 0:
                run += 1
            else:
                if run >= 3:
                    static += sum(x['secs'] for x in r[j - run:j])
                run = 1
        if static and static < sum(x['secs'] for x in r):
            print(f'      ({static / 60:.1f} min of it a static screen, e.g. paused)')
        print(f'      -> {verdict(r)}')

    bench = [l for l in lines if l.startswith('[bench]')]
    if bench:
        print('== benchmark ([bench] lines; table: tools/benchreport.py)')
        for l in bench:
            print('  ' + l[:200])



    kinds = {}
    for l in lines:
        k = re.sub(r'[0-9a-f]{6,}|\d+', '#', l[:80])
        kinds[k] = kinds.get(k, 0) + 1
    flood = sorted(((n, k) for k, n in kinds.items() if n >= 2000 and not k.startswith('[dvd]')), reverse=True)
    if flood:
        print('== LOG FLOOD (each line costs time on Windows; rate-limit the message)')
        for n, k in flood[:5]:
            print(f'  {n:7d} x  {k}')


    ext = [l for l in lines if l.startswith(('[card]', '[stats] memory card', '[gx] GX thread:', '[gx] multi-buffer',
                                             '[modules] REL', '[stats] interrupt state'))]
    if ext:
        print('== saving / GX thread / modules')
        rel = [l for l in ext if l.startswith('[modules] REL')]
        for l in [l for l in ext if not l.startswith('[modules] REL')][:12]:
            print('  ' + l[:170])
        for l in rel[:8]:
            print('  ' + l[:170])
        if len(rel) > 8:
            print(f'  ... {len(rel) - 8} more REL loads')


    hw = [l for l in lines if l.startswith(('[unimpl]', '[hwnote]'))]
    if hw:
        print('== hardware features this game uses that Sentinel does not emulate yet')
        for l in hw[:12]:
            print('  ' + l[:220])
    gave = [l for l in lines if l.startswith(('[game gave up]', '[game panic]'))]
    if gave:
        print('== THE GAME GAVE UP (its own error routine / OSPanic - the message says why)')
        for l in gave[:6]:
            print('  ' + l[:300])
    said = [l for l in lines if l.startswith('[game] ')]
    if said:
        print(f'== the game\'s own messages (OSReport): {len(said)}, the last ones')
        for l in said[-8:]:
            print('  ' + l[:220])
    print('== problems')
    probs = [l for l in lines if re.search(r'DESYNC|FAULT|fault|not copied yet|abort|unknown address|ERROR|failed|DROPPED|'
                                          r'OSPanic|PPCHalt|\[unimpl\]|card not inserted|cannot create|^\[hang\]|GARBAGE vertex data|'
                                          r'Too many open files|cannot open|COULD NOT|Permission denied|No such file|^\[game gave up\]', l)
             or (re.search(r'(\d+) missed wake-ups', l) and not re.search(r'\b0 missed wake-ups', l))]

    shown = {}
    for l in probs:
        k = l[:60]
        shown[k] = shown.get(k, 0) + 1
        if shown[k] == 1:
            print('  ' + l[:170])
    for k, n in shown.items():
        if n > 1:
            print(f'  (x{n}) {k}...')
    if not probs:
        print('  none')

    print('== end of log')
    for l in lines[-3:]:
        print('  ' + l[:170])
    if lines and lines[-1].strip() in ('^C', ''):
        print('  (closed by the player: console Ctrl+C / window closed)')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    clierr.run(main)
