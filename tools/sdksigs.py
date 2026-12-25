#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --depth --dir --filter --melee --sparse --tp env: -"""




















import json
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'config', 'sdksigs.json')
SDK_PREFIX = re.compile(r'^(GX|__GX|OS|__OS|DVD|__DVD|AI|__AI|AX|__AX|AR|ARQ|__AR|CARD|__CARD|PAD|__PAD|SI|__SI|VI|__VI|'
                        r'EXI|__EXI|DSP|__DSP|DB|LC|PPC|__PPC|THP|MTX|PSMTX|PSVEC|PSQUAT|C_MTX|C_VEC|VEC|C_QUAT|GBA|KB|'
                        r'Mtx|mem|str|__str|sprintf|vsprintf|printf|vprintf|__pformatter|__fwrite|fwrite|fread|fopen|'
                        r'fclose|abs|labs|atoi|atof|strtol|strtoul|sqrt|sin|cos|tan|atan|atan2|acos|asin|exp|log|pow|'
                        r'floor|ceil|fmod|frexp|ldexp|modf|__kernel|__ieee|qsort|rand|srand|malloc|free|__save|__rest|'
                        r'_save|_rest|__div2|__mod2|__shr2|__shl2|__cvt|__construct|__destroy|__ptmf|__dl__|__nw__|'
                        r'J[A-Z0-9]|JKR|JUT|J2D|J3D|JPA|JAS|JAI|JMath|TRK|__TRK|EXIInit|ISFIRSTREAD|Hu|__va_arg)')


def from_symbols(path):
    out = []
    for m in re.finditer(r'^(\S+) = \.(?:text|init):0x([0-9A-Fa-f]+); // type:function size:0x([0-9A-Fa-f]+)',
                         open(path, errors='replace').read(), re.M):
        out.append((int(m.group(2), 16), m.group(1), int(m.group(3), 16)))
    return out


def words_of(img):
    w = {}
    for s in img.exec_sections():
        for i in range(0, len(s.data) - 3, 4):
            w[s.addr + i] = struct.unpack('>I', s.data[i:i + 4])[0]
    return w


def sig(words, a, size):
    import sdknames
    ws = [words.get(a + 4 * k) for k in range(size // 4)]
    if None in ws or not ws:
        return None
    cs = 0
    for cs in sdknames.checksum(ws):
        pass
    return cs


def game_exe(game):
    L = json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))
    return L['args'][0]


def table_starts(game):
    t = open(os.path.join(ROOT, 'games', game, 'src', 'table.c'), errors='replace').read()
    return set(int(x, 16) for x in re.findall(r'\{0x([0-9a-f]+)u, f\w*_[0-9a-f]+\}', t))


def build(a):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sdknames
    from elfimg import Image
    sigs = {}

    def add(size, cs, name, src):
        if cs is None or size < sdknames.MINLEN or size > sdknames.MAXLEN:
            return
        sigs.setdefault((size, cs), {}).setdefault(name, src)
    if os.path.exists(sdknames.DSY):
        d = open(sdknames.DSY, 'rb').read()
        n, = struct.unpack('<I', d[:4])
        for i in range(n):
            e = d[4 + 136 * i: 4 + 136 * (i + 1)]
            cs, size = struct.unpack('<II', e[:8])
            name = re.sub(r' \(entry of .*\)$', '', e[8:].split(b'\0')[0].decode('latin1').partition('\t')[0].strip())
            add(size, cs, name, 'dolphin')
    report = []
    for key, game, default in (('--melee', 'melee', '/home/user/ext/melee/config/GALE01/symbols.txt'),
                               ('--tp', 'legendofzeldatwi', '/home/user/ext/tp/config/GZ2E01/symbols.txt')):
        path = a[a.index(key) + 1] if key in a else default
        if not os.path.exists(path) or not os.path.exists(os.path.join(ROOT, 'games', game, 'launch.json')):
            report.append(f'{game}: skipped (no symbols file or game)'); continue
        fs = from_symbols(path)
        starts = table_starts(game)
        hit = sum(1 for x, _, _ in fs if x in starts)
        if hit < 0.99 * len(fs):
            report.append(f'{game}: symbols are for another version ({hit} of {len(fs)} addresses are function starts) - skipped')
            continue
        words = words_of(Image(game_exe(game)))
        nsig = 0
        for x, name, size in fs:
            if SDK_PREFIX.match(name):
                add(size, sig(words, x, size), name, game); nsig += 1
        with open(os.path.join(ROOT, 'config', f'{game}.decomp.names'), 'w') as f:
            f.write(f'# every function of the decompilation project ({os.path.basename(os.path.dirname(path))}, '
                    f'tools/sdksigs.py; {hit} of {len(fs)} match this build)\n')
            for x, name, size in sorted(fs):
                f.write(f'{x:08x} {name}\n')
        report.append(f'{game}: {len(fs)} functions named (decomp.names), {nsig} SDK / library signatures')
    mk = os.path.join(ROOT, 'config', 'mariokartdoubled.names')
    if os.path.exists(mk) and os.path.exists(os.path.join(ROOT, 'games', 'mariokartdoubled', 'launch.json')):
        rows = []
        for line in open(mk):
            m = re.match(r'([0-9a-f]{8}) (\S+)\s+#\s+(\S+)', line)
            if m:
                rows.append((int(m.group(1), 16), m.group(2), m.group(3)))
        rows.sort()
        words = words_of(Image(game_exe('mariokartdoubled')))
        nsig = 0
        for i, (x, name, lib) in enumerate(rows[:-1]):
            size = rows[i + 1][0] - x
            if lib in ('Dolphin.a', 'JSystemV.a') and 0 < size <= sdknames.MAXLEN:
                add(size, sig(words, x, size), name, 'mkdd'); nsig += 1
        report.append(f'mkdd: {nsig} SDK / JSystem signatures from its link map')
    hand = os.path.join(ROOT, 'config', 'sdksigs_hand.txt')
    if os.path.exists(hand):
        nh = 0
        for line in open(hand):
            m = re.match(r'(\S+) (\S+) ([0-9a-fA-F]{8}) (\S+)', line)
            if not m or line.startswith('#'):
                continue
            game, mod, x, name = m.group(1), m.group(2), int(m.group(3), 16), m.group(4)
            for mname, path, starts, end in sdknames.modules(game):
                if mname != mod or x not in starts:
                    continue
                words = words_of(Image(path))
                nxt = min([s for s in starts if s > x] + [end])
                last = max((y for y in range(x, nxt, 4) if words.get(y) == 0x4E800020), default=None)
                if last:
                    add(last + 4 - x, sig(words, x, last + 4 - x), name, 'hand'); nh += 1
        report.append(f'hand: {nh} routines identified in sessions (config/sdksigs_hand.txt)')
    out = [[size, cs, sorted(names), sorted(set(names.values()))] for (size, cs), names in sorted(sigs.items())]
    json.dump({'_doc': 'SDK / library routine signatures (size, Dolphin opcode checksum, names, sources) - tools/sdksigs.py '
                       'builds, tools/sdknames.py matches', 'sigs': out}, open(OUT, 'w'), separators=(',', ':'))
    for r in report:
        print('sdksigs: ' + r)
    print(f'sdksigs: wrote {OUT} ({len(out)} signatures)')
    return 0


def table_of(path):
    t = open(path, errors='replace').read()
    return set(int(x, 16) for x in re.findall(r'\{0x([0-9a-f]+)u, f\w*_[0-9a-f]+\}', t))


def rel_names(game, cfg_dir):
    ""

    rows, rep = [], []
    rels = os.path.join(cfg_dir, 'rels')
    if not os.path.isdir(rels):
        return rows, rep
    for name in sorted(os.listdir(rels)):
        sym = os.path.join(rels, name, 'symbols.txt')
        tab = os.path.join(ROOT, 'games', game, 'src', 'r' + name.lower(), 'table.c')
        if not os.path.exists(sym) or not os.path.exists(tab):
            continue
        fs = [(x, n) for x, n, _ in from_symbols(sym)]
        st = table_of(tab)
        if not fs or not st:
            continue
        base = min(st)
        hit = sum(1 for x, _ in fs if base + x in st)
        if hit < 0.95 * len(fs):
            rep.append(f'{name} ({hit}/{len(fs)} - another version)'); continue
        rows += [(name.lower(), base + x, n) for x, n in fs]
    return rows, rep


def names(a):
    cfg = json.load(open(os.path.join(ROOT, 'config', 'decomps.json')))['games']
    dirs = {}
    for i, x in enumerate(a):
        if x == '--dir' and i + 1 < len(a) and '=' in a[i + 1]:
            g, d = a[i + 1].split('=', 1); dirs[g] = d
    want = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] != '--dir')] or list(cfg)
    bad = 0
    for game in want:
        if game not in cfg:
            print(f'sdksigs names: {game}: not in config/decomps.json ({", ".join(cfg)})'); bad = 1; continue
        c = cfg[game]; root = dirs.get(game, c['dir'])
        if not os.path.exists(os.path.join(ROOT, 'games', game, 'src', 'table.c')):
            print(f'sdksigs names: {game}: skipped (not ported in this workspace)'); continue
        starts = table_starts(game)
        best = None
        for v in c['versions']:
            sym = os.path.join(root, 'config', v, 'symbols.txt')
            if not os.path.exists(sym):
                continue
            fs = from_symbols(sym)
            hit = sum(1 for x, _, _ in fs if x in starts)
            if fs and hit >= 0.99 * len(fs) and (not best or hit / len(fs) > best[1] / len(best[2])):
                best = (v, hit, fs)
        if not best:
            print(f'sdksigs names: {game}: skipped (no symbols.txt of a matching version under {root}/config; '
                  f'fetch {c["repo"]} - config/decomps.json)'); continue
        v, hit, fs = best
        rows = [('', x, n) for x, n, _ in fs]
        rr = []
        for vv in [v] + [x for x in c['versions'] if x != v]:
            got, rep = rel_names(game, os.path.join(root, 'config', vv))
            have = set(m for m, _, _ in rr)
            rr += [r for r in got if r[0] not in have]
        mods = sorted(set(m for m, _, _ in rr))
        out = os.path.join(ROOT, 'config', f'{game}.decomp.names')
        with open(out, 'w') as f:
            f.write(f'# every function of the decompilation project ({c["repo"].rsplit("/", 2)[-2]}/{c["repo"].rsplit("/", 1)[-1]} '
                    f'config/{v}, tools/sdksigs.py names; {hit} of {len(fs)} match this build'
                    + (f'; {len(rr)} more in {len(mods)} REL modules' if rr else '') + ')\n')
            for _, x, n in sorted(rows):
                f.write(f'{x:08x} {n}\n')
            for m, x, n in sorted(rr):
                f.write(f'{m}:{x:08x} {n}\n')
        print(f'sdksigs names: {game}: {len(fs)} functions ({v}, {hit} match)' +
              (f' + {len(rr)} in {len(mods)} REL modules' if rr else '') + f' -> {os.path.relpath(out, ROOT)}')
    return bad


def stats():
    d = json.load(open(OUT))
    by = {}
    for _, _, names, srcs in d['sigs']:
        for s in srcs:
            by[s] = by.get(s, 0) + 1
    print(f'sdksigs: {len(d["sigs"])} signatures; by source: ' + ', '.join(f'{k} {v}' for k, v in sorted(by.items())))
    return 0


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a[0] == 'build':
        return build(a[1:])
    if a[0] == 'stats':
        return stats()
    if a[0] == 'names':
        return names(a[1:])
    sys.exit(f'sdksigs: unknown command {a[0]!r} (build | stats | names)')


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
