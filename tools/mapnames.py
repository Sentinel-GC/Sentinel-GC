#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --game --out --src env: -"""












import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^\s+([0-9a-fA-F]{8})\s+([0-9a-fA-F]{6,8})\s+([0-9a-fA-F]{8})\s+(\d+)\s+(\S+)\s*(.*)$')


def parse(path):
    ""
    out, sec = {}, None
    for l in open(path, encoding='latin-1'):
        if l.endswith('section layout\n'):
            sec = l.split()[0]
            continue
        if sec not in ('.init', '.text'):
            continue
        m = LINE.match(l)
        if not m:
            continue
        size, addr, align, name, obj = int(m.group(2), 16), int(m.group(3), 16), int(m.group(4)), m.group(5), m.group(6)
        if align == 1 or name.startswith('.') or not size or not (0x80000000 <= addr < 0x81800000):
            continue
        out.setdefault(addr, (name, size, obj.strip()))
    return out


def exe_functions(src):
    ""
    t = os.path.join(src, 'table.c')
    return sorted({int(x, 16) for x in re.findall(r'f_(8[0-9a-f]{7})', open(t).read())}) if os.path.exists(t) else []


def align(syms, funcs):
    ""
    import difflib
    ma = sorted(syms)
    msz = [syms[x][1] for x in ma]
    fsz = [funcs[i + 1] - funcs[i] for i in range(len(funcs) - 1)]
    out = {}
    for b in difflib.SequenceMatcher(None, msz, fsz, autojunk=False).get_matching_blocks():
        if b.size >= 3 and sum(msz[b.a:b.a + b.size]) >= 64:
            for k in range(b.size):
                out[funcs[b.b + k]] = syms[ma[b.a + k]]
    return out


def main():
    a = sys.argv[1:]
    if not a or a[0].startswith('-'):
        print(__doc__); sys.exit(2)
    game = a[a.index('--game') + 1] if '--game' in a else None
    outp = a[a.index('--out') + 1] if '--out' in a else (os.path.join(ROOT, 'config', f'{game}.names') if game else None)
    syms = parse(a[0])
    if not syms:
        sys.exit(f'mapnames: no functions found in {a[0]} (not a CodeWarrior link map?)')
    src = a[a.index('--src') + 1] if '--src' in a else (os.path.join(ROOT, 'games', game, 'src') if game else None)
    funcs = exe_functions(src) if src else []
    note = ''
    if funcs:
        direct = len(set(syms) & set(funcs)) / len(syms)
        if direct < 0.5:
            syms = align(syms, funcs)
            note = f' - from a different build: {len(syms)} of {len(funcs)} functions named by size-sequence alignment'
            print(f'mapnames: only {direct:.1%} of the map addresses are function starts here (other build) -> aligned')
    lines = [f'{addr:08x} {name}  # {obj}' for addr, (name, size, obj) in sorted(syms.items())]
    if outp:
        os.makedirs(os.path.dirname(outp) or '.', exist_ok=True)
        open(outp, 'w').write(f'# function names from {os.path.basename(a[0])} (tools/mapnames.py){note}\n' + '\n'.join(lines) + '\n')
        print(f'mapnames: {len(lines)} functions -> {outp}')
    else:
        print('\n'.join(lines))


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
