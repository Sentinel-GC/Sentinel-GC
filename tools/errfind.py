#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json --parse env: -"""













import json
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))


def parse(text):
    ""
    out = []
    for l in text.splitlines():
        if not l.startswith('F ') or ' | ' not in l:
            continue
        head, s = l.split(' | ', 1)
        p = head.split()
        try:
            out.append({'addr': int(p[1], 16), 'size': int(p[2]), 'blr': p[3] == '1', 'loops': p[4] == '1',
                        'calls': int(p[5]), 'strings': [x.strip() for x in s.split(' || ') if x.strip()]})
        except (IndexError, ValueError):
            continue
    return out


def candidates(funcs):
    return [f for f in funcs if not f['blr'] and f['loops']]


def dol_word(dol, addr):
    ""
    h = dol[:0x100]
    for i in range(18):
        off, ad, sz = (struct.unpack('>I', h[k:k + 4])[0] for k in (i * 4, 0x48 + i * 4, 0x90 + i * 4))
        if sz and ad <= addr < ad + sz and off + (addr - ad) + 4 <= len(dol):
            return struct.unpack('>I', dol[off + addr - ad: off + addr - ad + 4])[0]
    return None


def main(a):
    if a[:1] == ['--parse'] and len(a) == 2:
        c = candidates(parse(open(a[1], encoding='utf-8', errors='replace').read()))
        for f in c:
            print(f'{f["addr"]:08x} {f["strings"][0][:80]}')
        return 0
    if not a or a[0].startswith('-'):
        print(__doc__); return 2
    import ghidra_decomp as gd
    dol = gd.find_dol(a[0])
    if not dol:
        sys.stderr.write(f'errfind.py: error: no main.dol in {a[0]}\n'); return 2
    ok, text = gd.decompile(dol, [], script='ErrFind.java')
    if not ok:
        sys.stderr.write('errfind.py: error: ' + text.strip().split('\n')[0][:300] + '\n'); return 2
    funcs = parse(text)
    c = candidates(funcs)
    raw = open(dol, 'rb').read()
    print(f'errfind {os.path.basename(os.path.abspath(a[0]))}: {len(funcs)} functions use error-like text, '
          f'{len(c)} give-up candidate(s) (no return + waits forever)')
    hooks = {}
    for f in c:
        w = dol_word(raw, f['addr'])
        print(f'  {f["addr"]:08x} ({f["size"]} bytes, {f["calls"]} calls) "{f["strings"][0][:90]}"')
        hooks[f'0x{f["addr"]:08x}'] = {'kind': 'gaveup', **({'expect': f'0x{w:08x}'} if w is not None else {}),
                                        'text': f['strings'][0][:120]}
    if '--json' in a:
        json.dump({'candidates': hooks, 'functions_with_error_text': len(funcs)}, open(a[a.index('--json') + 1], 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
