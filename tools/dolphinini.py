#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --export --id --json --out --preflight --rev --use-patch env: -"""


















import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS = os.path.join(ROOT, 'config', 'dolphin', 'GameSettings')


HINTS = {
    ('Core', 'MMU', 'True'): ('the game uses virtual memory (the MMU)', 'WARN', 'not emulated: the runtime reports '
                              '"[unimpl] virtual memory (MMU)" when it happens'),
    ('Core', 'DSPHLE', 'False'): ('needs low-level DSP emulation (a sound program other than the standard AX one)', 'WARN',
                                  'Sentinel emulates the AX sound program; others are reported at boot ([ax] ucode hash)'),
    ('Core', 'FPRF', 'True'): ('needs exact floating-point result flags (FPRF)', 'CHECK', 'the translator emits FPRF code '
                               'where flags are read (fprftest)'),
    ('Core', 'CPUThread', 'False'): ('timing-sensitive: Dolphin keeps CPU and GPU in lockstep', 'CHECK', 'if pictures '
                                     'glitch, try GX_THREAD=0 (GPU work on the game thread)'),
    ('Core', 'SyncOnSkipIdle', 'False'): ('sensitive to CPU/GPU sync while idle', 'INFO', ''),
    ('Core', 'DisableICache', 'True'): ('modifies its own code at run time (instruction cache)', 'WARN', 'code changed at '
                                        'run time is not re-translated (only whole programs: modules)'),
    ('Core', 'OverclockEnable', 'True'): ('runs better with a faster CPU than the console\'s', 'INFO', 'recompiled code is '
                                          'much faster than the console anyway'),
    ('Video_Hacks', 'EFBAccessEnable', 'True'): ('the CPU reads or writes the screen directly (EFB peek/poke)', 'WARN',
                                                 'not emulated: reported as "[unimpl] EFB access by the CPU"'),
    ('Video_Hacks', 'EFBToTextureEnable', 'False'): ('reads screen copies back from RAM', 'OK', 'Sentinel writes copies '
                                                     'to RAM when the game reads them'),
    ('Video_Hacks', 'XFBToTextureEnable', 'False'): ('reads the frame buffer (XFB) back from RAM', 'CHECK', ''),
    ('Video_Hacks', 'ImmediateXFBEnable', 'False'): ('shows frames only when the game presents them (no immediate XFB)',
                                                     'OK', 'Sentinel presents at the game\'s XFB copy'),
    ('Video_Hacks', 'EFBEmulateFormatChanges', 'True'): ('switches the screen pixel format mid-frame', 'CHECK',
                                                         'reduced-colour formats are drawn at full colour ([hwnote])'),
    ('Video_Hacks', 'DeferEFBCopies', 'False'): ('reads screen copies right after making them', 'OK', 'queued copies '
                                                 'land before any read (v1.46)'),
    ('Video_Settings', 'SafeTextureCacheColorSamples', '0'): ('textures change in ways a sampled hash misses (needs full '
                                                              'texture hashing)', 'OK', 'Sentinel hashes the whole texture'),
    ('Video_Hacks', 'BBoxEnable', 'True'): ('uses the GPU bounding box', 'WARN', 'not emulated: "[unimpl] bounding box"'),
    ('Video_Settings', 'VertexRounding', 'True'): ('needs 2D vertices snapped to pixels', 'CHECK', ''),
    ('Video_Settings', 'SuggestedAspectRatio', '2'): ('supports 16:9 itself', 'INFO', 'Sentinel\'s widescreen setting'),
    ('Video_Hacks', 'VISkip', 'False'): ('frame pacing must not skip VI fields', 'INFO', ''),
}


def files_for(gid, rev=0):
    out = []
    for n in (gid[:3], gid, f'{gid}r{rev}'):
        p = os.path.join(GS, n + '.ini')
        if os.path.exists(p) and p not in out:
            out.append(p)
    return out


def parse(gid, rev=0):
    ""

    settings, codes = {}, {'OnFrame': {}, 'ActionReplay': {}, 'Gecko': {}}
    enabled = {'OnFrame': set(), 'ActionReplay': set(), 'Gecko': set()}
    files = files_for(gid, rev)
    for p in files:
        sec, cur = None, None
        for raw in open(p, errors='replace'):
            line = raw.rstrip('\r\n')
            m = re.match(r'^\[(.+)\]\s*$', line)
            if m:
                sec, cur = m.group(1), None
                continue
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            base = sec.replace('_Enabled', '') if sec else None
            if sec and sec.endswith('_Enabled') and base in enabled and line.startswith('$'):
                enabled[base].add(line[1:].strip())
                continue
            if sec in codes:
                if line.startswith('$'):
                    cur = {'name': line[1:].strip(), 'lines': [], 'notes': []}
                    codes[sec][cur['name']] = cur
                elif cur is not None:
                    if line.startswith('*'):
                        cur['notes'].append(line[1:].strip())
                    else:
                        cur['lines'].append(line.strip())
                continue
            m = re.match(r'^\s*(\w+)\s*=\s*(.*?)\s*$', line)
            if m and sec:
                settings[(sec, m.group(1))] = m.group(2)
    out = {'files': [os.path.basename(f) for f in files], 'settings': settings}
    for k, key in (('OnFrame', 'patches'), ('ActionReplay', 'ar'), ('Gecko', 'gecko')):
        out[key] = [dict(c, enabled=c['name'] in enabled[k]) for c in codes[k].values() if c['lines']]
    return out


def hints(info):
    out = []
    for (sec, key), val in sorted(info['settings'].items()):
        h = HINTS.get((sec, key, val))
        if h:
            out.append({'setting': f'{sec}.{key} = {val}', 'says': h[0], 'status': h[1], 'sentinel': h[2]})
    return out


def patch_lines(c):
    ""
    out = []
    for l in c['lines']:
        m = re.match(r'0x([0-9a-fA-F]+):(byte|word|dword):0x([0-9a-fA-F]+)', l)
        if m:
            out.append((int(m.group(1), 16), m.group(2), int(m.group(3), 16)))
    return out


def code_ranges(game):
    ""
    rng = []
    for t in [os.path.join(ROOT, 'games', game, 'src', 'table.c')] + \
            [os.path.join(dp, 'table.c') for dp, _, fs in os.walk(os.path.join(ROOT, 'games', game, 'src')) if 'table.c' in fs]:
        if os.path.exists(t):
            m = re.search(r'static GuestModule mod = \{"[^"]+", "[^"]+", \w+, \d+, 0x[0-9a-f]+u, 0x([0-9a-f]+)u, 0x([0-9a-f]+)u',
                          open(t, errors='replace').read())
            if m:
                rng.append((int(m.group(1), 16), int(m.group(2), 16)))
    return rng


def game_id(game):
    g = json.load(open(os.path.join(ROOT, 'games', game, 'game.json')))
    return g['id'], int(g.get('version') or 0)


def export(info, wanted, out):
    sel, n = [], 0
    for key, kind in (('ar', 'AR'), ('gecko', 'GECKO'), ('patches', 'PATCH')):
        for c in info[key]:
            if any(w.strip() and w.strip().lower() in c['name'].lower() for w in wanted):
                sel.append((kind, c))
    with open(out, 'w') as f:
        f.write('# cheat / patch codes for CODES_FILE (runtime/cheats.c), from Dolphin\'s settings files (tools/dolphinini.py)\n')
        for kind, c in sel:
            f.write(f'${c["name"]}\n')
            if kind == 'PATCH':
                for a, sz, v in patch_lines(c):
                    f.write(f'PATCH 0x{a:08x} {sz} 0x{v:x}\n'); n += 1
            else:
                for l in c['lines']:
                    m = re.match(r'([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]{8})', l)
                    if m:
                        f.write(f'{kind} {m.group(1).upper()} {m.group(2).upper()}\n'); n += 1
    return sel, n


def report_lines(info, game=None):
    L = [f'Dolphin settings files: {", ".join(info["files"]) or "none for this disc"}']
    for h in hints(info):
        L.append(f'[{h["status"]}] dolphin  {h["says"]} ({h["setting"]})' + (f' - Sentinel: {h["sentinel"]}' if h['sentinel'] else ''))
    rng = code_ranges(game) if game else []
    for c in info['patches']:
        pl = patch_lines(c)
        incode = any(lo <= a < hi for a, _, _ in pl for lo, hi in rng)
        L.append(f'[INFO] dolphin  patch "{c["name"]}"' + (' (Dolphin applies it by default)' if c['enabled'] else '') +
                 (' - patches the game\'s code: needs a build with it' if incode else ' - memory patch: CODES_FILE') +
                 f' ({len(pl)} writes)')
    nar, nge = len(info['ar']), len(info['gecko'])
    if nar or nge:
        L.append(f'[INFO] dolphin  {nar} Action Replay + {nge} Gecko codes (dolphinini.py <game> --export "name" -> CODES_FILE)')
    return L


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    game = None
    if a[0] == '--id':
        if len(a) < 2:
            sys.exit('dolphinini: --id needs a disc ID')
        gid, rev = a[1], int(a[a.index('--rev') + 1]) if '--rev' in a else 0
    else:
        game = a[1] if a[0] == '--preflight' and len(a) > 1 else a[0]
        import addrnames
        game = addrnames.game_folder(game) or game
        if not os.path.exists(os.path.join(ROOT, 'games', game, 'game.json')):
            sys.exit(f'dolphinini: no ported game {game!r} (games/{game}/game.json)')
        gid, rev = game_id(game)
    info = parse(gid, rev)
    if '--use-patch' in a:
        i = a.index('--use-patch')
        if i + 1 >= len(a):
            sys.exit('dolphinini: --use-patch needs a patch name (or none)')
        cp = os.path.join(ROOT, 'games', game, 'code_patches.json')
        if a[i + 1].lower() == 'none':
            if os.path.exists(cp):
                os.remove(cp)
            print(f'dolphinini: {game}: no code patches (rebuild the game)'); return 0
        sel = [c for c in info['patches'] if a[i + 1].lower() in c['name'].lower()]
        if not sel:
            sys.exit(f'dolphinini: no patch matches {a[i + 1]!r} (patches: ' + '; '.join(c['name'] for c in info['patches']) + ')')
        pts = [{'addr': f'0x{ad:08x}', 'size': {'byte': 1, 'word': 2, 'dword': 4}[sz], 'value': f'0x{v:x}', 'name': c['name']}
               for c in sel for ad, sz, v in patch_lines(c)]
        json.dump({'_doc': 'code patches applied when the game is translated (tools/dolphinini.py --use-patch; gcport)',
                   'patches': pts}, open(cp, 'w'), indent=1)
        print(f'dolphinini: {game}: {len(pts)} code patch write(s) from ' + '; '.join(c['name'] for c in sel) + f' -> {cp} (rebuild the game)')
        return 0
    if '--export' in a:
        i = a.index('--export')
        if i + 1 >= len(a):
            sys.exit('dolphinini: --export needs code names')
        out = a[a.index('--out') + 1] if '--out' in a else os.path.join(ROOT, 'games', game or gid, 'codes.txt')
        sel, n = export(info, a[i + 1].split(';'), out)
        if not sel:
            sys.exit(f'dolphinini: no code matches {a[i + 1]!r} (names: ' + '; '.join(c['name'] for k in ('ar', 'gecko', 'patches')
                                                                                for c in info[k])[:400] + ')')
        print(f'dolphinini: {len(sel)} code(s), {n} lines -> {out}: ' + '; '.join(c['name'] for _, c in sel))
        return 0
    if '--json' in a:
        print(json.dumps({'id': gid, 'rev': rev, 'files': info['files'], 'hints': hints(info),
                          'patches': [{'name': c['name'], 'enabled': c['enabled'], 'writes': len(patch_lines(c))} for c in info['patches']],
                          'ar': [c['name'] for c in info['ar']], 'gecko': [c['name'] for c in info['gecko']]}, indent=1))
        return 0
    L = report_lines(info, game)
    if a[0] == '--preflight':
        p = os.path.join(ROOT, 'games', game, 'preflight.txt')
        if os.path.exists(p):
            with open(p, 'a') as f:
                f.write('\n'.join(L) + '\n')
    print(f'dolphinini: {gid} rev {rev}')
    print('\n'.join(L))
    if '--json' not in a and info['ar'] + info['gecko']:
        print('codes: ' + '; '.join(c['name'] for c in info['ar'] + info['gecko'])[:2000])
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
