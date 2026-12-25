#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --keep --levels env: -"""





















import json
import os
import re
import subprocess
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
RECIPES = os.path.join(ROOT, 'config', 'leveltour.json')
PERF = re.compile(r'\[perf\] (\d+) s: ([\d.]+) fps.*?rest \(game/audio/idle\) ([\d.]+) ms \(idle ([\d.]+) ms\) \| '
                  r'(\d+) prims, (\d+) draws')
BAD = re.compile(r'^\[(crash|game panic|game gave up)\]|^\[hang\]|^\[recomp\] (fault|unknown call)', re.M)


def recipe(game):
    try:
        return json.load(open(RECIPES, encoding='utf-8'))['games'][game]
    except (OSError, ValueError, KeyError):
        return None


def pad_for(r, i):
    ""
    steps, t = [r['base']], r['first']
    anchor = '@' in r['base']
    hold = r.get('hold', 6)
    pages, rest = (divmod(i, r['per_page']) if r.get('page_next') else (0, i))
    for btn, n in ((r.get('page_next'), pages), (r['next'], rest)):
        for _ in range(n):
            steps.append(f'{t}:{btn},{t + hold}:'); t += r.get('gap', 20)
    t += r.get('settle', 30)
    start = t
    for _ in range(r.get('confirm_times', 1)):
        steps.append(f'{t}:{r["confirm"]},{t + hold}:'); t += r.get('confirm_gap', 60)
    for s in (r.get('play') or '').split(','):
        if s.strip():
            f, b = s.split(':', 1)
            steps.append(f'{t + int(f)}:{b}')
    return ','.join(x.strip(',') for x in steps if x), start, anchor


def parse(log, start_field, play_secs=None):
    ""
    out = {'problems': [], 'perf': []}
    for m in BAD.finditer(log):
        line = log[m.start():log.find('\n', m.start())]
        out['problems'].append(line[:200])
    t0 = start_field / 60.0 + 5
    for k, m in enumerate(PERF.finditer(log)):
        dt, fps, rest, idle, prims, draws = (float(x) for x in m.groups())
        s = dt * (k + 1)
        if s - dt >= t0 and (play_secs is None or s <= t0 + play_secs + dt):
            out['perf'].append({'s': s, 'busy_ms': round(rest - idle, 2), 'draws': draws, 'prims': prims, 'fps': fps})
    return out


def drew(png):
    ""
    try:
        from PIL import Image, ImageStat
        st = ImageStat.Stat(Image.open(png).convert('L').resize((80, 56)))
        return st.stddev[0] > 8
    except Exception:
        return True


def run_level(game, r, i, out_dir):
    pad, start, anchor = pad_for(r, i)
    d = os.path.join(out_dir, f'level_{i:03d}')
    os.makedirs(d, exist_ok=True)
    codes = os.path.join(out_dir, f'codes_{i:03d}.txt')
    open(codes, 'w').write('\n'.join(r.get('codes', [])) + '\n')
    shot = int(start + 60 * (r['play_secs'] - 3)) if not anchor else 600
    cmd = [sys.executable, os.path.join(TOOLS, 'run.py'), game, '--pad', pad, '--secs', str(r['secs']), '--out', d,
           '--env', f'CODES_FILE={codes}', '--dump-from', str(shot), '--dump-every', '300' if anchor else '600']
    if r.get('card_file'):
        import gzip, shutil
        card = os.path.join(out_dir, f'card_{i:03d}.raw')
        shutil.copyfileobj(gzip.open(os.path.join(ROOT, r['card_file'])), open(card, 'wb'))
        cmd += ['--env', f'MEMCARD_A={card}']
    elif r.get('card'):
        cmd += ['--env', f'MEMCARD_A={os.path.join(out_dir, f"card_{i:03d}.raw")}']
    t = time.time()
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=r['secs'] + 300)
    log = open(os.path.join(d, 'log.txt'), encoding='utf-8', errors='replace').read() if os.path.exists(
        os.path.join(d, 'log.txt')) else ''
    if anchor:
        m = re.search(r'anchor @\S+ fired at VI field (\d+)', log)
        start = start + int(m.group(1)) if m else start
    res = parse(log, start, r['play_secs'])
    busy = [p['busy_ms'] for p in res['perf']]
    draws = [p['draws'] for p in res['perf']]
    want = start + 60 * (r['play_secs'] * 2 // 3)
    pngs = sorted((f for f in os.listdir(d) if f.endswith('.png')), key=lambda f: abs(int(re.sub(r'\D', '', f) or 0) - want))[:1]
    res.update({'level': i, 'name': (r.get('names') or {}).get(str(i), f'#{i}'), 'wall_s': round(time.time() - t),
                'busy_ms_avg': round(sum(busy) / len(busy), 2) if busy else None, 'busy_ms_max': max(busy) if busy else None,
                'draws_avg': round(sum(draws) / len(draws)) if draws else 0, 'shot': os.path.join(d, pngs[0]) if pngs else None})
    if not res['perf']:
        res['problems'].append('no [perf] line after the level started (the run ended / hung before it)')
    elif not res['shot'] or not drew(res['shot']):
        res['problems'].append('the last screenshot shows no picture (black / one colour)')
    return res


def sheet(results, path):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return
    shots = [(r, Image.open(r['shot']).convert('RGB').resize((320, 224))) for r in results if r.get('shot')]
    if not shots:
        return
    cols = 6
    im = Image.new('RGB', (cols * 320, ((len(shots) + cols - 1) // cols) * 224), (40, 40, 40))
    for k, (r, s) in enumerate(shots):
        x, y = (k % cols) * 320, (k // cols) * 224
        im.paste(s, (x, y))
        ImageDraw.Draw(im).text((x + 4, y + 4), f'{r["name"]} {r["busy_ms_avg"]} ms' + (' !' if r['problems'] else ''),
                                fill=(255, 255, 0))
    im.save(path)


def levels_arg(a, count):
    if '--levels' not in a:
        return list(range(count))
    v = a[a.index('--levels') + 1]
    out = []
    for p in v.split(','):
        lo, _, hi = p.partition('-')
        out += list(range(int(lo), int(hi) + 1)) if hi else [int(lo)]
    return [x for x in out if 0 <= x < count]


def main(a):
    if len(a) < 2 or a[0] not in ('run', 'show'):
        print(__doc__); return 2
    game = a[1]
    out_dir = os.path.join(ROOT, 'build', 'leveltour', game)
    rep = os.path.join(out_dir, 'report.json')
    if a[0] == 'show':
        try:
            print(open(os.path.join(out_dir, 'report.txt'), encoding='utf-8').read()); return 0
        except OSError:
            sys.stderr.write(f'leveltour.py: error: no tour of {game} yet (leveltour.py run {game})\n'); return 2
    r = recipe(game)
    if not r:
        sys.stderr.write(f'leveltour.py: error: no recipe for {game} in config/leveltour.json\n'); return 2
    if not os.path.exists(os.path.join(ROOT, 'games', game, 'launch.json')):
        sys.stderr.write(f'leveltour.py: error: {game} is not ported in this workspace\n'); return 2
    results = []
    try:
        todo = set(levels_arg(a, r['count']))
        results = [x for x in json.load(open(rep, encoding='utf-8'))['levels'] if x['level'] not in todo]
    except (OSError, ValueError, KeyError):
        results = []
    for i in levels_arg(a, r['count']):
        res = run_level(game, r, i, out_dir)
        results = sorted([x for x in results if x['level'] != i] + [res], key=lambda x: x['level'])
        print(f'  {res["name"]:24s} busy {res["busy_ms_avg"]} ms (max {res["busy_ms_max"]})'
              + (f'  PROBLEM: {res["problems"][0]}' if res['problems'] else ''), flush=True)
        json.dump({'game': game, 'time': time.strftime('%Y-%m-%d %H:%M'), 'levels': results}, open(rep, 'w'), indent=1)
    ok = [x for x in results if x['busy_ms_avg'] is not None]
    lines = [f'level tour {game} {time.strftime("%Y-%m-%d %H:%M")}: {len(results)} level(s), '
             f'{sum(1 for x in results if x["problems"])} with problems. Game-thread busy ms per frame, slowest first '
             '(the cloud has no GPU: compare levels with each other, not with the PC):']
    for x in sorted(ok, key=lambda x: -x['busy_ms_avg']):
        lines.append(f'  {x["name"]:24s} {x["busy_ms_avg"]:7.2f} ms avg {x["busy_ms_max"]:7.2f} max')
    for x in results:
        for p in x['problems']:
            lines.append(f'  PROBLEM {x["name"]}: {p}')
    open(os.path.join(out_dir, 'report.txt'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    sheet(results, os.path.join(out_dir, 'sheet.png'))
    print('\n'.join(lines))
    return 1 if any(x['problems'] for x in results) else 0


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
