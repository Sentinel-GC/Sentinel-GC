#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --log env: -"""






















import json
import os
import re
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
STORE = os.path.join(ROOT, 'config', 'enginepaths.json')


LINES = [
    (r'^\[gx\] multi-buffer FIFO mode', 'fifo-multibuffer', 'the graphics chip runs command buffers the game hands over'),
    (r'took the short route', 'fifo-short-route', 'unlinked multi-buffer FIFO writes take the short route (v1.99f)'),
    (r'^\[gx\] FIFO breakpoint', 'fifo-breakpoint', 'the game stops the graphics chip at a FIFO breakpoint'),
    (r'^\[gx\] draw-done/token events held', 'pe-events-held', 'draw-done / token events held until the game acknowledges'),
    (r'^\[gx\] game waited for its pictures', 'picture-wait', 'the game waited for a finished picture (v1.99e/g)'),
    (r'^\[render\] split pictures', 'xfb-split', 'each picture is copied to the screen buffer in parts'),
    (r'^\[render\] layered pictures: the game copies', 'xfb-layered', 'each picture is built in several copies (02 #350)'),
    (r'^\[render\] the game writes its pictures into the XFB itself', 'xfb-cpu-drawn', 'the CPU draws the screen buffer (videos)'),
    (r'^\[render\] pictures shown from RAM', 'xfb-from-ram', 'pictures shown from RAM'),
    (r'^\[render\] the game reads the depth buffer directly', 'efb-depth-read', 'the game reads the depth buffer'),
    (r'^\[render\] textures preloaded into TMEM', 'tmem-preload', 'textures preloaded into texture memory'),
    (r'^\[render\] non-blocking screen reads', 'efb-readback', 'screen copies read back into RAM'),
    (r'^\[render\] GPU copy at \w+ .* is the top-left of a', 'efb-copy-container', 'a screen copy read as the larger texture it sits in (02 #363)'),
    (r'^\[render\] EFB peeks: \d+, [1-9]\d* answered from an earlier read', 'efb-peek-late', 'screen reads answered late (the game\'s recommended setting, 02 #364)'),
    (r'^\[stats\] game coroutines', 'coroutines', 'the game switches its own coroutines'),
    (r'^\[stats\] guest longjmps', 'longjmp', 'the game jumps out of functions (longjmp)'),
    (r'^\[stats\] guest stack fibers', 'stack-fibers', 'the game switches stacks itself'),
    (r'^\[stats\] virtual memory', 'virtual-memory', 'the game maps virtual memory'),
    (r'^\[stats\] music streamed from the disc', 'dvd-audio-stream', 'music streamed from the disc'),
    (r'^\[exi\] the game loads the console.s text font', 'ipl-font', 'the console text font'),
    (r'^\[dsp\] reset', 'dsp-reset', 'the game resets the sound chip'),
]
POLL = {'cc00100c': 'token', 'cc0050': 'dsp', 'cc0064': 'controller', 'cc0030': 'interrupts', 'cc0060': 'disc',
        'cc0068': 'exi', 'cc0020': 'video', 'cc0000': 'command-processor', 'cc006c': 'audio', 'cc0040': 'memory'}
POLL_MIN = 100000
THREADS_K_S = 5.0


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def paths(text):
    ""
    out = set()
    lines = text.splitlines()
    for pat, name, _ in LINES:
        rx = re.compile(pat)
        if any(rx.search(l) for l in lines):
            out.add(name)
    secs = None
    for l in lines:
        m = re.search(r'vi_fields=(\d+)', l)
        if m:
            secs = int(m.group(1)) / 60.0
        m = re.match(r'\[stats\] interpreter: (\d+) calls', l)
        if m and int(m.group(1)):
            out.add('interpreter')
        m = re.search(r'\[render\] frames=\d+ .*efb_copies=(\d+)', l)
        if m and int(m.group(1)):
            out.add('efb-copy')
        m = re.match(r'\[stats\] sound DMA rate: (\d+) of \d+ buffers at 48 kHz', l)
        if m and int(m.group(1)):
            out.add('audio-48k')
        m = re.match(r'\[stats\] ARAM DMAs: (\d+)', l)
        if m and int(m.group(1)):
            out.add('aram-dma')
        m = re.match(r'\[stats\] memory card: (\d+) bytes read', l)
        if m and int(m.group(1)):
            out.add('memcard')
        if l.startswith('[stats] graphics features used:'):
            body = re.sub(r'\s*\((emulated|Sentinel|full detail)[^)]*\)', '', l.split(':', 1)[1])
            out |= {'gfx-' + slug(x) for x in body.split(';') if slug(x)}
        if l.startswith('[stats] hardware polls'):
            for reg, n in re.findall(r'(cc[0-9a-f]{6})=(\d+)', l):
                if int(n) >= POLL_MIN:
                    fam = next((v for k, v in POLL.items() if reg.startswith(k)), reg)
                    out.add('poll-' + fam)
    for l in lines:
        m = re.match(r'\[stats\] context loads=(\d+)', l)
        if m and secs and int(m.group(1)) / secs / 1000 >= THREADS_K_S:
            out.add('threads-heavy')
    return out


def describe(name):
    for _, n, d in LINES:
        if n == name:
            return d
    return {'interpreter': 'code run by the interpreter (no translation)', 'efb-copy': 'screen copies to textures',
            'audio-48k': 'sound at 48 kHz', 'aram-dma': 'sound memory (ARAM) transfers', 'memcard': 'memory card read',
            'threads-heavy': f'many thread switches (>= {THREADS_K_S:g}k per second)'}.get(
        name, 'graphics feature ' + name[4:] if name.startswith('gfx-') else
        'the game waits on the ' + name[5:] + ' registers' if name.startswith('poll-') else name)


def load():
    try:
        return json.load(open(STORE, encoding='utf-8'))
    except (OSError, ValueError):
        return {'_doc': 'tools/enginepaths.py record: the engine paths each game took in its newest cloud test run '
                        '(gateselect.py groups "path:<name>")', 'games': {}}


def game_paths(game):
    return set(load().get('games', {}).get(game, {}).get('paths', []))


RUNS = os.path.join(ROOT, 'build', 'enginepaths')


def save_run(game, kind, text):
    ""
    os.makedirs(RUNS, exist_ok=True)
    f = os.path.join(RUNS, f'{game}.{kind}.json')
    json.dump({'paths': sorted(paths(text)), 'time': time.strftime('%Y-%m-%d %H:%M')}, open(f + '.tmp', 'w'), indent=1)
    os.replace(f + '.tmp', f)


def runs_of(game):
    ""
    out = {}
    for k in ('smoke', 'deep'):
        try:
            out[k] = json.load(open(os.path.join(RUNS, f'{game}.{k}.json'), encoding='utf-8'))
        except (OSError, ValueError):
            pass
    return out


def record(games, log=None):
    d = load()
    d.setdefault('games', {})
    missing = []
    for g in games:
        if log:
            if not os.path.exists(log):
                missing.append(g)
                continue
            prev = d['games'].get(g, {})
            logs = sorted(set(prev.get('from_logs', [])) | paths(open(log, encoding='utf-8', errors='replace').read()))
            got = runs_of(g)
        else:
            prev = d['games'].get(g, {})
            logs, got = prev.get('from_logs', []), runs_of(g)
            if not got:
                missing.append(g)
                continue
        p = sorted(set(logs).union(*(set(v['paths']) for v in got.values())))
        old = set(prev.get('paths', []))
        pc = prev.get('from_pc', [])
        p = sorted(set(p) | set(pc))
        d['games'][g] = {'paths': p, 'from': {k: v['time'] for k, v in got.items()}}
        if pc:
            d['games'][g]['from_pc'] = list(pc)
            d['games'][g]['from']['pc'] = prev.get('from', {}).get('pc', '')
            if 'pc_sessions' in prev:
                d['games'][g]['pc_sessions'] = prev['pc_sessions']
        if logs:
            d['games'][g]['from_logs'] = list(logs)
        new, gone = set(p) - old, old - set(p)
        print(f'  {g:20s} {len(p)} paths' + (f' (+{", ".join(sorted(new))})' if old and new else '') +
              (f' (-{", ".join(sorted(gone))})' if gone else ''))
    d['games'] = dict(sorted(d['games'].items()))
    tmp = STORE + '.tmp'
    json.dump(d, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, STORE)
    if missing:
        print(f'enginepaths: no test run kept for {", ".join(missing)} (tools/audit/smoketest.py --game <g> [--deep] keeps one)')
    return 1 if missing else 0


def table():
    out = {}
    for g, v in load().get('games', {}).items():
        for p in v.get('paths', []):
            out.setdefault(p, []).append(g)
    return out


def main(a):
    if a[:1] == ['record']:
        rest = a[1:]
        log = None
        if '--log' in rest:
            i = rest.index('--log')
            log = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
            if len(rest) != 1:
                sys.stderr.write('enginepaths.py: error: record --log <file> takes exactly one game\n')
                return 2
        if not rest:
            import gamelist
            rest = [x['cloud'] for x in gamelist.games()]
        return record(rest, log)
    if a[:1] == ['show']:
        for p, gs in sorted(table().items()):
            print(f'  {p:34s} {", ".join(gs)}')
        return 0
    if len(a) == 1 and os.path.exists(a[0]):
        for p in sorted(paths(open(a[0], encoding='utf-8', errors='replace').read())):
            print(f'  {p:34s} {describe(p)}')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
