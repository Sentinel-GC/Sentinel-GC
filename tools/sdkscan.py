#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --merge --write env: -"""







import json
import os
import sys

from elfimg import Image
from funcs import Analysis

RFI = 0x4C000064
BLR = 0x4E800020


def words_of(ana, start, end):
    return [ana.words[a] for a in range(start, end, 4) if a in ana.words]


def has(ws, w, mask=0xFFFFFFFF):
    return any((x & mask) == w for x in ws)



SIGS = {

    'OSSaveContext': (lambda ws: ws[:1] == [0xBDA30034] and has(ws, 0x90030198) and has(ws, 0x38600000),
                      'savecontext'),

    'OSLoadContext': (lambda ws: has(ws, 0xB9A30034) and has(ws, RFI) and has(ws, 0x80830198), 'hle'),

    'RealMode': (lambda ws: ws[:2] == [0x546300BE, 0x7C7A03A6] and has(ws, RFI) and len(ws) <= 8, 'nop'),



    'Setjmp': (lambda ws: ws[:5] == [0x7CA802A6, 0x7CC00026, 0x90A30000, 0x90C30004, 0x90230008] and has(ws, 0xBDA30014),
               'setjmp'),
    'Longjmp': (lambda ws: ws[:5] == [0x80A30000, 0x80C30004, 0x7CA803A6, 0x7CCFF120, 0x80230008] and has(ws, 0xB9A30014),
                'hle'),




    'OSRebootRun': (lambda ws: ws == [0x7C0004AC, 0x4C00012C, 0x7C6803A6, BLR] or
                    (len(ws) <= 20 and ws[:1] == [0x7C0802A6] and 0x7C7F1B78 in ws and
                     any(ws[i:i + 4] == [0x7C0004AC, 0x4C00012C, 0x7FE803A6, BLR] for i in range(len(ws) - 3))), 'hle'),

    'OSGetCurrentContext': (lambda ws: ws[:3] == [0x3C608000, 0x806300D4, BLR], 'info'),
}


SHAPES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'knownshapes.json')


def shape_patches(words, funcs, shapes=None):
    ""

    import sdknames
    shapes = shapes if shapes is not None else json.load(open(SHAPES)).get('shapes', [])
    hits = {}
    for sh in shapes:
        size, cs, first = int(sh['size']), int(str(sh['checksum']), 16), sh.get('first')
        for s, e in funcs:
            if e - s != size or any(a not in words for a in range(s, e, 4)):
                continue
            if first is not None and words[s] != int(str(first), 16):
                continue
            if list(sdknames.checksum([words[a] for a in range(s, e, 4)]))[-1] == cs:
                hits.setdefault(sh['name'], []).append(s)
    patches = []
    for sh in shapes:
        at = hits.get(sh['name'], [])
        if len(at) != 1:
            continue
        for off, val in sh.get('patch', []):
            a = at[0] + int(off)
            patches.append({'addr': f'0x{a:08x}', 'size': 4, 'value': str(val), 'expect': f'0x{words[a]:08x}',
                            'name': f'{sh["name"]} (known bug shape)'})
    return patches, hits


REPORTS = {'OSReport': 'report', 'OSPanic': 'panic'}
LINKS = ('OSLink', 'OSLinkFixed')


def scan(path, log=print):
    img = Image(path)
    ana = Analysis(img, log=lambda *a: None)
    funcs = ana.find_functions()
    found = {}
    for start, end in funcs:
        ws = words_of(ana, start, end)
        for name, (pred, kind) in SIGS.items():
            try:
                ok = pred(ws)
            except IndexError:
                ok = False
            if ok:
                found.setdefault(name, []).append(start)

    try:
        import sdknames
        db, sizes = sdknames.load_db()
        for a, (n, _) in sdknames.name_starts(ana.words, [st for st, _ in funcs], db, sizes).items():
            if n in REPORTS or n in LINKS:
                found.setdefault(n, []).append(a)
    except Exception as x:
        log(f'  report routines not looked up: {type(x).__name__}: {x}')

    try:
        shp = shape_patches(ana.words, funcs)
    except Exception as x:
        shp = ([], {}); log(f'  known bug shapes not looked up: {type(x).__name__}: {x}')

    rfis = [a for a, w in ana.words.items() if w == RFI]
    info = {'entry': f'{img.entry:08x}', 'functions': len(funcs), 'rfi_sites': len(rfis),
            'compiler': 'SN ProDG (blrl)' if sum(1 for w in ana.words.values() if w == 0x4E800021) >
                        sum(1 for w in ana.words.values() if w == 0x4E800421) else 'CodeWarrior? (bctrl)'}
    info['shape_patches'], info['shapes'] = shp
    for name, at in shp[1].items():
        log(f'  known bug shape: {name} at {" ".join(f"{x:08x}" for x in at)}' + ('   <-- AMBIGUOUS (not patched)' if len(at) > 1 else ''))
    for name, addrs in found.items():
        log(f'  {name:22s} {" ".join(f"{a:08x}" for a in addrs)}{"   <-- AMBIGUOUS" if len(addrs) > 1 else ""}')
    missing = [n for n, (_, k) in SIGS.items() if k not in ('info', 'setjmp') and n not in ('Longjmp', 'OSRebootRun') and n not in found]
    if missing:
        log(f'  NOT FOUND: {", ".join(missing)}  (check by hand; see notes 02/04)')
    return found, info


def make_config(found, info):
    cfg = {'hle': {}, 'generated_by': 'sdkscan.py', 'info': info}
    for name, addrs in found.items():
        if name == 'OSRebootRun' and len(addrs) > 1:



            for x in addrs:
                cfg['hle'][f'{x:08x}'] = name
            continue
        if len(addrs) != 1:
            continue
        a = f'{addrs[0]:08x}'
        if name in REPORTS:
            cfg.setdefault('report_hooks', {})[a] = REPORTS[name]
            continue
        if name in LINKS:
            cfg.setdefault('ctx_hooks', []).append({'addr': a, 'fn': 'rt_rel_capture'})
            continue
        kind = SIGS[name][1]
        if kind == 'hle':
            cfg['hle'][a] = name
        elif kind == 'nop':
            cfg['hle'][a] = 'Nop'
        elif kind == 'savecontext':
            cfg['hle'][a] = name
            cfg['savecontext'] = a
        elif kind == 'setjmp':
            cfg['setjmp'] = a
    if info.get('shape_patches'):
        cfg['shape_fixes'] = info['shape_patches']
    return cfg


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    path = sys.argv[1]
    print(f'{path}:')
    found, info = scan(path)
    cfg = make_config(found, info)
    if '--merge' in sys.argv:
        old = json.load(open(sys.argv[sys.argv.index('--merge') + 1]))
        old.setdefault('hle', {}).update(cfg['hle'])
        for k in ('savecontext', 'setjmp', 'info', 'generated_by'):
            if k in cfg:
                old[k] = cfg[k]
        cfg = old
    if '--write' in sys.argv:
        out = sys.argv[sys.argv.index('--write') + 1]
        json.dump(cfg, open(out, 'w'), indent=2)
        print(f'  wrote {out}')
    else:
        print(json.dumps(cfg, indent=2))


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    clierr.run(main)
