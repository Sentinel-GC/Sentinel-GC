#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --ghidra-list --json env: -"""








import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))


def compare(ours, ghidra, exec_ranges):
    ""
    import bisect
    ours = sorted(ours); starts = [s for s, _ in ours]
    def inside(a):
        i = bisect.bisect_right(starts, a) - 1
        return i >= 0 and ours[i][0] <= a < ours[i][1]
    ostart = set(starts)
    gonly_out, gonly_in = [], []
    for a, sz in ghidra:
        if a in ostart or not any(lo <= a < hi for lo, hi in exec_ranges):
            continue
        (gonly_in if inside(a) else gonly_out).append((a, sz))
    gset = {a for a, _ in ghidra}
    return {'ghidra_only_outside': gonly_out, 'ghidra_only_inside': gonly_in,
            'finder_only': [s for s in starts if s not in gset], 'ours': len(ours), 'ghidra': len(ghidra)}


def read_list(path):
    out = []
    for l in open(path):
        p = l.split()
        if len(p) >= 2:
            try:
                out.append((int(p[0], 16), int(p[1])))
            except ValueError:
                pass
    return out


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 2
    gl = a[a.index('--ghidra-list') + 1] if '--ghidra-list' in a else None
    js = a[a.index('--json') + 1] if '--json' in a else None
    rest = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in ('--ghidra-list', '--json'))]
    import clierr
    import ghidra_decomp
    clierr.need(rest[0])
    dol = ghidra_decomp.find_dol(rest[0])
    if not dol:
        print(f'ghidracheck: error: no main.dol at {rest[0]}', file=sys.stderr); return 1
    if not gl:
        ok, text = ghidra_decomp.decompile(dol, [], script='FuncList.java')
        if not ok:
            print(text); return 1
        ghidra = [(int(l.split()[0], 16), int(l.split()[1])) for l in text.splitlines() if len(l.split()) >= 2 and
                  all(c in '0123456789abcdef' for c in l.split()[0])]
    else:
        ghidra = read_list(gl)
    from elfimg import Image
    from funcs import Analysis
    img = Image(dol)
    ours = Analysis(img, log=lambda *x: None).find_functions()
    ex = [(s.addr, s.addr + len(s.data)) for s in img.exec_sections()]
    r = compare(ours, ghidra, ex)
    print(f'ghidracheck {os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(dol))))}: finder {r["ours"]} '
          f'functions, Ghidra {r["ghidra"]}')
    print(f'  Ghidra-only OUTSIDE our code: {len(r["ghidra_only_outside"])}' + ('  <- code the build may lack: ' +
          ', '.join(f'{x:08x} ({n} B)' for x, n in r['ghidra_only_outside'][:12]) if r['ghidra_only_outside'] else ''))
    print(f'  Ghidra-only starts inside one of ours (joined routines): {len(r["ghidra_only_inside"])}')
    print(f'  finder-only (Ghidra missed: paired-single code, data it skipped): {len(r["finder_only"])}')
    if js:
        json.dump({k: ([f'{x:08x}' for x, _ in v] if k.startswith('ghidra_only') else
                       [f'{x:08x}' for x in v] if k == 'finder_only' else v) for k, v in r.items()}, open(js, 'w'), indent=1)
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
