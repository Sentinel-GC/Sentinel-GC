#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --append-preflight --json --write env: -"""




















import json
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSY = os.path.join(ROOT, 'config', 'dolphin', 'totaldb.dsy')
MAXLEN = 0x1000
MINLEN = 32


FEATURES = {
    'FIFO breakpoint pacing (GP stops at a frame end; 02 #170, #240)': ['GXEnableBreakPt', 'GXSetBreakPtCallback'],
    'write-gather pipe redirected into RAM (02 #102, #167)': ['GXRedirectWriteGatherPipe', 'GXRestoreWriteGatherPipe'],
    'multi-buffer GPU FIFO (CPU and GPU FIFOs differ; 02 v1.43)': ['GXSetGPFifo', 'GXSetCPUFifo'],
    'display lists recorded at run time': ['GXBeginDisplayList', 'GXEndDisplayList'],
    'CPU reads/writes the screen (EFB peek/poke)': ['GXPeekARGB', 'GXPokeARGB', 'GXPeekZ', 'GXPokeZ'],
    'GPU bounding box read back': ['GXReadBoundingBox'],
    'draw sync tokens / callbacks': ['GXSetDrawSyncCallback', 'GXReadDrawSync', 'GXSetDrawSync'],
    'GPU hang recovery (GXAbortFrame; 02 #232)': ['GXAbortFrame'],
    'disc audio streaming (DTK)': ['AISetStreamPlayState', 'DVDPrepareStreamAsync', 'DVDPrepareStream'],
    'ARAM queue / DMA': ['ARQPostRequest', 'ARStartDMA'],
    'locked cache DMA': ['LCEnable', 'LCLoadBlocks', 'LCStoreBlocks'],
    'memory card': ['CARDMount', 'CARDMountAsync', 'CARDOpen'],
    'rumble / controller motor': ['PADControlMotor'],
    'keyboard / GBA link (SI devices besides pads)': ['GBAInit', 'GBAJoyBoot', 'SIProbe', 'KBInit'],
    'memory protection / MMU': ['OSProtectRange', '__OSDBATInit', 'OSInitAlloc'],
    'video modes (progressive / PAL60)': ['VIConfigure', 'VISetBlack'],
    'GXSetCopyFilter (anti-flicker filter)': ['GXSetCopyFilter'],
    'texture copies from the screen (EFB copy)': ['GXCopyTex'],
    'indirect textures': ['GXSetTevIndirect', 'GXSetIndTexOrder'],
    'z textures': ['GXSetZTexture'],
    'fog range adjustment': ['GXSetFogRangeAdj'],
    'AX audio (DSP)': ['AXInit'],
    'MusyX audio': ['sndInit', 'synthInit'],
    'threads': ['OSCreateThread'],
}


def checksum(words):
    ""

    s = 0
    for op_ in words:
        op = op_ & 0xFC000000
        aux = op >> 26
        op2 = op3 = 0
        if aux == 4:
            op2 = op_ & 0x3F
            if op2 in (0, 8, 16, 21, 22):
                op3 = op_ & 0x7C0
        elif aux in (7, 8, 10, 11, 12, 13, 14, 15):
            op2 = op_ & 0x03FF0000
        elif aux in (19, 31, 63):
            op2 = op_ & 0x7FF
        elif aux == 59:
            op2 = op_ & 0x3F
            if op2 < 16:
                op3 = op_ & 0x7C0
        elif 32 <= aux < 56:
            op2 = op_ & 0x03FF0000
        s = ((s << 17) & 0xFFFE0000) | ((s >> 15) & 0x0001FFFF)
        s ^= op | op2 | op3
        yield s


SIGS = os.path.join(ROOT, 'config', 'sdksigs.json')


def load_db(path=None):
    ""

    db, sizes = {}, set()
    if os.path.exists(SIGS):
        for size, cs, names, srcs in json.load(open(SIGS))['sigs']:
            for n in names:
                db.setdefault((size, cs), set()).add((n, '/'.join(srcs)))
            sizes.add(size)
        return db, sizes
    d = open(path or DSY, 'rb').read()
    n, = struct.unpack('<I', d[:4])
    for i in range(n):
        e = d[4 + 136 * i: 4 + 136 * (i + 1)]
        cs, size = struct.unpack('<II', e[:8])
        if size < MINLEN or size > MAXLEN:
            continue
        raw = e[8:].split(b'\0')[0].decode('latin1')
        name, _, obj = raw.partition('\t')
        name = re.sub(r' \(entry of .*\)$', '', name.strip())
        db.setdefault((size, cs), set()).add((name, obj.strip()))
        sizes.add(size)
    return db, sizes


def modules(game):
    ""
    gdir = os.path.join(ROOT, 'games', game)
    L = json.load(open(os.path.join(gdir, 'launch.json')))
    files = [a for a in L['args'] if os.path.isdir(a) and not a.endswith('vdisc')]
    exe = L['args'][0]
    out = []
    src = os.path.join(gdir, 'src')
    tables = [os.path.join(src, 'table.c')] + sorted(os.path.join(src, d, 'table.c') for d in os.listdir(src)
                                                     if os.path.exists(os.path.join(src, d, 'table.c')))
    for t in tables:
        txt = open(t, errors='replace').read()
        m = re.search(r'static GuestModule mod = \{"([^"]+)", "([^"]+)", \w+, (\d+), 0x([0-9a-f]+)u, 0x([0-9a-f]+)u, 0x([0-9a-f]+)u', txt)
        if not m:
            continue
        name, fname, end = m.group(1), m.group(2), int(m.group(6), 16)
        path = exe if name == 'main' else None
        if path is None:
            for f in files:
                for r, _, fs in os.walk(f):
                    if fname in fs:
                        path = os.path.join(r, fname); break
                if path:
                    break
        if not path or not os.path.exists(path) or fname.lower().endswith('.rel'):
            continue
        starts = sorted(int(x, 16) for x in re.findall(r'\{0x([0-9a-f]+)u, f\w*_[0-9a-f]+\}', txt))
        out.append((name, path, starts, end))
    return out


def name_starts(words, starts, db, sizes):
    ""

    names = {}
    for a in starts:
        if a not in words:
            continue
        ws = []
        for k in range(MAXLEN // 4):
            w = words.get(a + 4 * k)
            if w is None:
                break
            ws.append(w)
        best = None
        for k, cs in enumerate(checksum(ws)):
            size = 4 * (k + 1)
            if size in sizes and (size, cs) in db:
                best = db[(size, cs)]
        if best and len({n for n, _ in best}) == 1:
            n, o = sorted(best)[0]
            names[a] = (n, o)
    cnt = {}
    for n, _ in names.values():
        cnt[n] = cnt.get(n, 0) + 1
    return {k: v for k, v in names.items() if cnt[v[0]] == 1}


def scan(game, db=None):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from elfimg import Image
    db, sizes = db or load_db()
    res = {}
    for mod, path, starts, end in modules(game):
        img = Image(path)
        words = {}
        for s in img.exec_sections():
            for i in range(0, len(s.data) - 3, 4):
                words[s.addr + i] = struct.unpack('>I', s.data[i:i + 4])[0]
        names = name_starts(words, starts, db, sizes)
        res[mod] = {'file': os.path.basename(path), 'functions': len(starts), 'names': names}
    return res


def features(res):
    have = {n for m in res.values() for n, _ in m['names'].values()}
    return {f: sorted(set(rs) & have) for f, rs in FEATURES.items() if set(rs) & have}


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    import addrnames
    game = addrnames.game_folder(a[0]) or a[0]
    if not os.path.exists(os.path.join(ROOT, 'games', game, 'launch.json')):
        sys.exit(f'sdknames: no ported game {game!r} (games/{game}/launch.json)')
    if not os.path.exists(SIGS) and not os.path.exists(DSY):
        sys.exit(f'sdknames: no signature database ({SIGS} or {DSY})')
    res = scan(game)
    feats = features(res)
    if '--json' in a:
        print(json.dumps({'modules': {m: {'file': v['file'], 'functions': v['functions'], 'named': len(v['names']),
                                          'names': {f'{k:08x}': n for k, (n, _) in sorted(v['names'].items())}}
                                      for m, v in res.items()}, 'features': feats}, indent=1))
    else:
        for m, v in res.items():
            print(f'sdknames: {game} {m} ({v["file"]}): {len(v["names"])} of {v["functions"]} functions named')
        for f, rs in feats.items():
            print(f'  links: {f} ({", ".join(rs)})')
    if '--append-preflight' in a:
        pf = os.path.join(ROOT, 'games', game, 'preflight.txt')
        if os.path.exists(pf):
            with open(pf, 'a') as f:
                for ft, rs in feats.items():
                    f.write(f'[INFO] sdk      links {ft} ({", ".join(rs)}) - a hardware path worth testing\n')
    if '--write' in a:
        p = os.path.join(ROOT, 'config', f'{game}.sdk.names')
        multi = len(res) > 1
        with open(p, 'w') as f:
            f.write(f'# SDK / library routine names found by tools/sdknames.py (Dolphin signature database); '
                    f'module-qualified when the game loads several programs\n')
            for m, v in res.items():
                for k, (n, o) in sorted(v['names'].items()):
                    pre = f'{m}:' if multi and m != 'main' else ''
                    f.write(f'{pre}{k:08x} {n}' + (f'  # {o}' if o else '') + '\n')
        print(f'sdknames: wrote {p}')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
