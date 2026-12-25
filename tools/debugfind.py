#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json --parse env: -"""














import json
import os
import re
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))

MENU = re.compile(r'(?i)(debug ?menu|debug ?mode|stage ?select|level ?select|map ?select|scene ?select|course ?select|'
                  r'sound ?test|test ?mode|test ?menu|develop)')
PRINT = re.compile(r'%[-0-9.]*[sdxfuc]')


def sda_bases(dol):
    ""
    out = {}
    h = dol[:0x100]
    for i in range(7):
        off, sz = (struct.unpack('>I', h[k:k + 4])[0] for k in (i * 4, 0x90 + i * 4))
        if not sz:
            continue
        words = struct.unpack(f'>{sz // 4}I', dol[off:off + sz - sz % 4])
        for j in range(len(words) - 1):
            w = words[j]
            for reg in (13, 2):
                if f'r{reg}' in out:
                    continue
                if w >> 16 == (15 << 10) | (reg << 5):
                    hi = (w & 0xFFFF) << 16
                    for x in words[j + 1:j + 4]:
                        op, rd, ra, lo = x >> 26, (x >> 21) & 31, (x >> 16) & 31, x & 0xFFFF
                        if op == 24 and rd == reg and ra == reg:
                            out[f'r{reg}'] = hi | lo; break
                        if op == 14 and rd == reg and ra == reg:
                            out[f'r{reg}'] = (hi + (lo - 0x10000 if lo & 0x8000 else lo)) & 0xFFFFFFFF; break
    return out


def resolve(ops, bases):
    ""
    m = re.search(r'(-?0x[0-9a-fA-F]+|-?\d+)\((r13|r2)\)', ops)
    if not m or m.group(2) not in bases:
        return None
    return (bases[m.group(2)] + int(m.group(1), 0)) & 0xFFFFFFFF


def parse(text, bases=None):
    ""
    bases = bases or {}
    fn, calls = {}, {}
    for l in text.splitlines():
        p = l.split()
        try:
            if l.startswith('D ') and ' | ' in l:
                head, s = l.split(' | ', 1)
                h = head.split()
                strs = [x.strip() for x in s.split(' || ') if x.strip()]
                fn[int(h[1], 16)] = {'addr': int(h[1], 16), 'size': int(h[2]), 'strings': strs, 'callers': []}
            elif l.startswith('C ') and len(p) == 4:
                c = {'caller': int(p[2], 16), 'at': int(p[3], 16), 'flags': []}
                calls[int(p[3], 16)] = c
                if int(p[1], 16) in fn:
                    fn[int(p[1], 16)]['callers'].append(c)
            elif l.startswith('G ') and len(p) == 5 and int(p[1], 16) in calls:
                ops = p[4].replace('_', ' ')
                a = resolve(ops, bases)
                if a is None:
                    m = re.search(r'(0x[0-9a-fA-F]{8})', ops)
                    a = int(m.group(1), 16) if m else None
                calls[int(p[1], 16)]['flags'].append({'load': int(p[2], 16), 'op': p[3] + ' ' + ops, 'addr': a})
        except (IndexError, ValueError):
            continue
    for f in fn.values():
        menu = sum(1 for s in f['strings'] if MENU.search(s) and not PRINT.search(s))
        f['score'] = menu * 3 + len(f['strings']) + (2 if any(c['flags'] for c in f['callers']) else 0)
    return sorted(fn.values(), key=lambda f: -f['score'])


def menus(funcs):
    ""
    return [f for f in funcs if any(MENU.search(s) and not PRINT.search(s) for s in f['strings'])]


def main(a):
    if a[:1] == ['--parse'] and len(a) in (2, 3):
        bases = sda_bases(open(a[2], 'rb').read()) if len(a) == 3 else {}
        for f in menus(parse(open(a[1], encoding='utf-8', errors='replace').read(), bases)):
            fl = sorted({x['addr'] for c in f['callers'] for x in c['flags'] if x['addr']})
            print(f'{f["addr"]:08x} score {f["score"]} flags {" ".join(f"{x:08x}" for x in fl) or "-"} "{f["strings"][0][:70]}"')
        return 0
    if not a or a[0].startswith('-'):
        print(__doc__); return 2
    import ghidra_decomp as gd
    dol = gd.find_dol(a[0])
    if not dol:
        sys.stderr.write(f'debugfind.py: error: no main.dol in {a[0]}\n'); return 2
    ok, text = gd.decompile(dol, [], script='DebugFind.java')
    if not ok:
        sys.stderr.write('debugfind.py: error: ' + text.strip().split('\n')[0][:300] + '\n'); return 2
    raw = open(dol, 'rb').read()
    bases = sda_bases(raw)
    funcs = parse(text, bases)
    m = menus(funcs)
    print(f'debugfind {os.path.basename(os.path.abspath(a[0]))}: {len(funcs)} functions use debug-like text, '
          f'{len(m)} look like a menu (r13 {bases.get("r13", 0):08x}, r2 {bases.get("r2", 0):08x})')
    out = []
    for f in m[:15]:
        fl = sorted({x['addr'] for c in f['callers'] for x in c['flags'] if x['addr']})
        print(f'  {f["addr"]:08x} ({f["size"]} bytes, {len(f["callers"])} callers, score {f["score"]}) '
              f'"{" | ".join(f["strings"])[:110]}"')
        if fl:
            print(f'      switch candidates: {" ".join(f"{x:08x}" for x in fl[:8])}')
        out.append({'addr': f'0x{f["addr"]:08x}', 'strings': f['strings'][:8], 'score': f['score'],
                    'callers': [f'0x{c["caller"]:08x}' for c in f['callers']],
                    'switch_candidates': [f'0x{x:08x}' for x in fl]})
    if '--json' in a:
        json.dump({'menus': out, 'functions_with_debug_text': len(funcs), 'sda': {k: f'0x{v:08x}' for k, v in bases.items()}},
                  open(a[a.index('--json') + 1], 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
