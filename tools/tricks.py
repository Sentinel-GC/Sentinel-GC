#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json --pclogs --write env: -"""




















import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
INSN = re.compile(rb'/\* ([0-9a-f]{8}) ([0-9a-f]{8}) \*/')


CODE = {
    'insns': 'translated instructions',
    'ps_math': 'paired-single math (two floats per instruction)',
    'psq_ls': 'quantised paired-single loads / stores (psq_l / psq_st, GQR scaling)',
    'dcbz_l': 'locked-cache line clears (dcbz_l)',
    'dma_spr': 'locked-cache DMA register writes (mtspr DMA_U / DMA_L)',
    'lc_addr': 'locked-cache addresses built (lis 0xE000)',
    'wgpipe': 'write-gather pipe addresses built in game code (lis 0xCC01 = GX FIFO 0xCC008000)',
    'cache_ops': 'data cache flush / invalidate / store (dcbf / dcbi / dcbst)',
    'mftb': 'time-base reads (mftb: timing, wait loops)',
    'fp': 'floating-point instructions (single + double)',
}


SDK = {
    'display_lists': ['GXCallDisplayList', 'GXBeginDisplayList', 'GXEndDisplayList'],
    'efb_copy': ['GXCopyTex'],
    'efb_peek': ['GXPeekARGB', 'GXPokeARGB', 'GXPeekZ', 'GXPokeZ'],
    'indirect': ['GXSetTevIndirect', 'GXSetIndTexOrder', 'GXSetIndTexMtx', 'GXSetNumIndStages'],
    'bbox': ['GXReadBoundingBox'],
    'fifo_breakpoint': ['GXEnableBreakPt', 'GXSetBreakPtCallback'],
    'wg_redirect': ['GXRedirectWriteGatherPipe', 'GXRestoreWriteGatherPipe'],
    'aram_dma': ['ARQPostRequest', 'ARStartDMA'],
    'locked_cache': ['LCEnable', 'LCLoadBlocks', 'LCStoreBlocks', 'LCQueueWait'],
    'z_texture': ['GXSetZTexture'],
    'tev': ['GXSetNumTevStages', 'GXSetTevOrder', 'GXSetTevColorIn'],
    'draw_sync': ['GXSetDrawSync', 'GXSetDrawSyncCallback', 'GXReadDrawSync'],
}

BASE = {'dcbz_l': 1, 'dma_spr': 4, 'mftb': 8}
REGS = [(0xCC000000, 0xCC000080, 'CP (GPU FIFO status)'), (0xCC001000, 0xCC001100, 'PE (GPU finish / tokens)'),
        (0xCC002000, 0xCC002100, 'VI (video)'), (0xCC003000, 0xCC003100, 'PI (interrupt cause)'),
        (0xCC004000, 0xCC004080, 'MI (memory)'), (0xCC005000, 0xCC005200, 'DSP mailbox / ARAM'),
        (0xCC006000, 0xCC006400, 'DI (disc)'), (0xCC006400, 0xCC006800, 'SI (controllers)'),
        (0xCC006800, 0xCC006C00, 'EXI (memory card / clock)'), (0xCC006C00, 0xCC006D00, 'AI (audio)')]


def regname(a):
    v = int(a, 16)
    return next((f'({n})' for lo, hi, n in REGS if lo <= v < hi), '')


MATH = re.compile(r'^(PSMTX|PSVEC|PSQUAT|C_MTX|C_VEC|C_QUAT|MTX|VEC|QUAT)\w*$')


RUNFEAT = {
    'screen copies to textures (EFB copy)': 'efb_copy',
    'the CPU reads the screen / depth (EFB peek)': 'efb_peek',
    'indirect textures': 'indirect',
    'z textures': 'z_texture',
    'GX FIFO breakpoint': 'fifo_breakpoint',
    'pictures the CPU writes into the XFB (videos)': 'xfb_write',
    'z-freeze (co-planar decals/shadows)': 'zfreeze',
    'texture post-transform': 'post_transform',
}


TRICKS = [
    ('paired_singles', 'paired singles (2 floats / instruction)'),
    ('quantised', 'quantised loads / stores (GQR)'),
    ('psmtx', 'SDK vector / matrix math (PSMTX/PSVEC)'),
    ('locked_cache', 'locked cache + DMA (scratchpad)'),
    ('wgpipe', 'direct GX FIFO writes in game code'),
    ('display_lists', 'display lists'),
    ('efb_copy', 'screen copies to textures (EFB copy)'),
    ('efb_peek', 'CPU reads the screen (EFB peek)'),
    ('indirect', 'indirect textures'),
    ('z_texture', 'z textures'),
    ('bbox', 'GPU bounding box read back'),
    ('fifo_breakpoint', 'FIFO breakpoints'),
    ('aram_dma', 'ARAM DMA (audio RAM as storage)'),
    ('xfb_write', 'CPU writes the video picture (movies)'),
    ('polls', 'waits by polling hardware'),
    ('gx_load', 'many draws / GL calls per frame'),
    ('timebase', 'time-base reads (timing loops)'),
]


FASTPATHS = [
    ('idle-loop skip (PERF-1)', ['polls', 'timebase'], 'skip ahead when the game only waits'),
    ('native vector/matrix math (PERF-4)', ['psmtx', 'paired_singles'], 'PSMTX/PSVEC + paired singles as host SIMD'),
    ('fastmem (PERF-3)', ['quantised', 'locked_cache'], 'host memory mapping: loads/stores incl. quantised + locked cache'),
    ('locked cache in host memory (PERF-3)', ['locked_cache'], 'the 16 KB scratchpad as plain host memory, DMA as memcpy'),
    ('display lists as cached GL buffers (PERF-5)', ['display_lists'], 'decode a display list once, draw it many times'),
    ('fewer GL calls / state cache (PERF-5)', ['gx_load', 'wgpipe'], 'batch same-state draws (every game; heavy GX users first)'),
    ('EFB copies kept on the GPU (PERF-5)', ['efb_copy'], 'screen-to-texture copies without a CPU round trip'),
    ('EFB peek cache (PERF-5)', ['efb_peek', 'bbox'], 'answer CPU reads of the screen from one read-back per frame'),
    ('indirect-texture shaders (PERF-5)', ['indirect'], 'specialised shaders for warp / heat-haze effects'),
]


def games_json():
    return json.load(open(os.path.join(ROOT, 'config', 'games.json')))['games']


def code_counts(game):
    ""
    src = os.path.join(ROOT, 'games', game, 'src')
    c = {k: 0 for k in CODE}
    seen = set()
    for r, _, fs in os.walk(src):
        mod = os.path.relpath(r, src)
        for f in sorted(fs):
            if not f.endswith('.c'):
                continue
            data = open(os.path.join(r, f), 'rb').read()
            for m in INSN.finditer(data):
                k = (mod, m.group(1))
                if k in seen:
                    continue
                seen.add(k)
                classify(int(m.group(2), 16), c)
    return c


def classify(w, c):
    ""
    c['insns'] += 1
    op = w >> 26
    if op == 4:
        xo10 = (w >> 1) & 0x3FF
        if xo10 == 1014:
            c['dcbz_l'] += 1
        elif xo10 in (6, 7, 38, 39):
            c['psq_ls'] += 1
        else:
            c['ps_math'] += 1
    elif op in (56, 57, 60, 61):
        c['psq_ls'] += 1
    elif op == 15 and (w >> 16) & 0x1F == 0:
        imm = w & 0xFFFF
        if imm == 0xCC01:
            c['wgpipe'] += 1
        elif imm == 0xE000:
            c['lc_addr'] += 1
    elif op == 31:
        xo = (w >> 1) & 0x3FF
        if xo == 467:
            spr = ((w >> 16) & 0x1F) | ((w >> 11) & 0x1F) << 5
            if spr in (922, 923):
                c['dma_spr'] += 1
        elif xo in (86, 470, 54):
            c['cache_ops'] += 1
        elif xo == 371:
            c['mftb'] += 1
    if op in (48, 49, 50, 51, 52, 53, 54, 55, 59, 63):
        c['fp'] += 1


def sdk_counts(game):
    p = os.path.join(ROOT, 'config', game + '.sdk.names')
    names = set()
    if os.path.exists(p):
        for line in open(p, errors='replace'):
            parts = line.split('#')[0].split()
            if len(parts) >= 2:
                names.add(parts[1])
    out = {k: sorted(set(v) & names) for k, v in SDK.items()}
    out['math'] = sorted(n for n in names if MATH.match(n))
    out['_found'] = bool(names)
    return out


PERF = re.compile(r'\[perf\].*?([\d.]+) fps.*?\| (\d+) prims, (\d+) draws.*?EFB copies ([\d.]+) per frame'
                  r'(?:.*?GL calls (\d+) per frame)?')


def log_counts(text):
    ""
    rows = [m.groups() for m in PERF.finditer(text)]
    feats = set()
    for m in re.finditer(r'\[stats\] graphics features used: (.*)', text):
        for part in m.group(1).split(';'):
            feats.add(re.sub(r'\s*\([^)]*\)\s*$', '', part.strip()))
    out = {'features': sorted(feats), 'perf_lines': len(rows)}
    if rows:
        def col(i):
            return [float(r[i]) for r in rows if r[i] is not None]
        for i, k in ((1, 'prims'), (2, 'draws'), (3, 'efb_copies'), (4, 'gl_calls')):
            v = col(i)
            if v:
                out[k + '_avg'] = round(sum(v) / len(v), 1)
                out[k + '_max'] = max(v)
    return out


def run_counts(game, pclogs=None, pc=None):
    gd = os.path.join(ROOT, 'games', game)
    out = {'features': [], 'polls': {}, 'cloud': {}, 'pc': {}}
    sr = os.path.join(gd, 'scanrun.json')
    if os.path.exists(sr):
        j = json.load(open(sr))
        out['features'] = [re.sub(r'\s*\([^)]*\)\s*$', '', f) for f in j.get('gx') or []]
        out['polls'] = {a: n for a, n in (j.get('spin') or {}).items()}
    lg = os.path.join(gd, 'scanrun_log.txt')
    if os.path.exists(lg):
        out['cloud'] = log_counts(open(lg, errors='replace').read())
    if pclogs and pc:
        p = os.path.join(pclogs, pc, pc + '_log.txt')
        if os.path.exists(p):
            out['pc'] = log_counts(open(p, errors='replace').read())
    return out


def level(n, some, heavy):
    return 'heavy' if n >= heavy else 'some' if n >= some else ''


def judge(code, sdk, run):
    ""
    feats = set(run['features']) | set(run['cloud'].get('features', [])) | set(run['pc'].get('features', []))
    seen = {RUNFEAT[f] for f in feats if f in RUNFEAT}
    n = max(code['insns'], 1)
    t = {}
    ps = code['ps_math']
    t['paired_singles'] = (level(ps / n * 1000, 1, 8), f'code: {ps} paired-single math ({ps / n * 1000:.1f} per 1000)')
    q = code['psq_ls']
    t['quantised'] = (level(q / n * 1000, 1, 8), f'code: {q} psq loads/stores ({q / n * 1000:.1f} per 1000)')
    m = sdk['math']
    t['psmtx'] = (level(len(m), 1, 15), f'sdk: {len(m)} math routines' + (f' ({", ".join(m[:4])}...)' if m else ''))

    lc = max(code['dcbz_l'] - BASE['dcbz_l'], 0) + max(code['dma_spr'] - BASE['dma_spr'], 0)
    lcl = 'heavy' if lc >= 10 else 'some' if lc >= 3 or code['lc_addr'] >= 20 else ''
    t['locked_cache'] = (lcl, f'code: {code["dcbz_l"]} dcbz_l, {code["dma_spr"]} DMA register writes, {code["lc_addr"]} 0xE000 '
                              f'addresses; sdk: {", ".join(sdk["locked_cache"]) or "-"}')
    wg = code['wgpipe']
    t['wgpipe'] = (level(wg, 250, 500), f'code: {wg} places build the GX FIFO address' +
                   (f'; sdk redirect: {", ".join(sdk["wg_redirect"])}' if sdk['wg_redirect'] else ''))

    def sdkrun(key, label_run=None):
        s, r = sdk.get(key) or [], key in seen
        lv = 'heavy' if s and r else 'some' if s or r else ''
        return lv, f'sdk: {", ".join(s) or "-"}; run: {"seen" if r else "not seen"}'
    for k in ('display_lists', 'efb_copy', 'efb_peek', 'indirect', 'z_texture', 'bbox', 'fifo_breakpoint', 'aram_dma'):
        t[k] = sdkrun(k)
    pc, cl = run['pc'], run['cloud']
    ec = max(pc.get('efb_copies_avg', 0), cl.get('efb_copies_avg', 0))
    if ec:
        lv, ev = t['efb_copy']
        t['efb_copy'] = ('heavy' if ec >= 1 else lv or 'some', ev + f'; {ec} copies per frame (avg)')
    t['xfb_write'] = ('some' if 'xfb_write' in seen else '', f'run: {"seen" if "xfb_write" in seen else "not seen"}')
    pol = sorted(run['polls'].items(), key=lambda x: -x[1])
    top = pol[0][1] if pol else 0
    t['polls'] = (level(top, 100000, 1000000), 'run: ' + (', '.join(f'{a} {regname(a)} x{v}' for a, v in pol[:3]) or 'no hot polling'))
    tb = max(code['mftb'] - BASE['mftb'], 0)
    t['timebase'] = (level(tb, 8, 30), f'code: {code["mftb"]} mftb ({tb} beyond the SDK\'s own)')
    gl, dr = max(pc.get('gl_calls_avg', 0), cl.get('gl_calls_avg', 0)), max(pc.get('draws_avg', 0), cl.get('draws_avg', 0))
    t['gx_load'] = ('heavy' if gl >= 3500 or dr >= 300 else 'some' if gl or dr else '',
                    f'PC log: {dr} draws, {gl} GL calls per frame (avg)' if gl or dr else 'no [perf] draw counts')
    return t


def inventory(games, pclogs=None):
    gj = {g['cloud']: g for g in games_json()}
    inv = {}
    for g in games:
        info = gj.get(g, {})
        code, sdk = code_counts(g), sdk_counts(g)
        run = run_counts(g, pclogs, info.get('pc'))
        inv[g] = {'title': info.get('title', g), 'code': code, 'sdk': sdk, 'run': run, 'tricks': judge(code, sdk, run)}
    return inv


def fastpaths(inv):
    ""
    out = []
    for name, keys, why in FASTPATHS:
        users = []
        for g, v in inv.items():
            lv = [v['tricks'][k][0] for k in keys]
            if 'heavy' in lv:
                users.append((g, 'heavy'))
            elif 'some' in lv:
                users.append((g, 'some'))
        users.sort(key=lambda x: (x[1] != 'heavy', x[0]))
        out.append((name, why, users))
    out.sort(key=lambda x: (-sum(2 if l == 'heavy' else 1 for _, l in x[2]), x[0]))
    return out


def report(inv):
    lines = []
    short = {'heavy': 'H', 'some': 's', '': '.'}
    gs = list(inv)
    lines.append('TRICK INVENTORY (H = heavy, s = some, . = not seen)')
    lines.append(f'{"":44s} ' + ' '.join(f'{g[:6]:>6s}' for g in gs))
    for k, label in TRICKS:
        lines.append(f'{label[:44]:44s} ' + ' '.join(f'{short[inv[g]["tricks"][k][0]]:>6s}' for g in gs))
    lines.append('')
    lines.append('FAST PATHS (most games helped first; heavy users named first)')
    for name, why, users in fastpaths(inv):
        h = [g for g, l in users if l == 'heavy']
        s = [g for g, l in users if l == 'some']
        lines.append(f'  {name}: {len(users)} games ({len(h)} heavy) - {why}')
        lines.append(f'      heavy: {", ".join(h) or "-"}' + (f'; some: {", ".join(s)}' if s else ''))
    for g in gs:
        v = inv[g]
        lines.append('')
        lines.append(f'{g} ({v["title"]}): {v["code"]["insns"]} instructions' +
                     ('' if v['sdk']['_found'] else ' - no config/' + g + '.sdk.names (sdk rows empty)'))
        for k, label in TRICKS:
            lv, ev = v['tricks'][k]
            if lv:
                lines.append(f'  [{lv:5s}] {label}: {ev}')
        pc = v['run']['pc']
        if pc.get('perf_lines'):
            lines.append(f'  PC log: draws {pc.get("draws_avg", "?")} avg / {pc.get("draws_max", "?")} max per frame, GL calls '
                         f'{pc.get("gl_calls_avg", "?")} avg, EFB copies {pc.get("efb_copies_avg", "?")} avg')
    return '\n'.join(lines)


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 0
    pclogs = None
    if '--pclogs' in a:
        i = a.index('--pclogs'); pclogs = a[i + 1]; del a[i:i + 2]
        if not os.path.isdir(pclogs):
            raise FileNotFoundError(2, 'No such file or directory', pclogs)
    js, wr = '--json' in a, '--write' in a
    names = [x for x in a if not x.startswith('--')]
    known = [g['cloud'] for g in games_json()]
    games = known if names == ['all'] else names
    for g in games:
        if not os.path.isdir(os.path.join(ROOT, 'games', g, 'src')):
            sys.stderr.write(f'tricks.py: error: no converted game "{g}" (games/{g}/src)\n'); return 2
    inv = inventory(games, pclogs)
    if wr:
        os.makedirs(os.path.join(ROOT, 'build'), exist_ok=True)
        json.dump({'games': inv, 'fastpaths': fastpaths(inv)}, open(os.path.join(ROOT, 'build', 'tricks.json'), 'w'), indent=1)
    print(json.dumps({'games': inv, 'fastpaths': fastpaths(inv)}, indent=1) if js else report(inv))
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
