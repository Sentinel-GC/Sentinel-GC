#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all --game --reg --unit env: -"""





















import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACCESSORS = {
    'bp': [r'\bg_bp\[', r'\bbp_reg\['],
    'cp': [r'\bg_cp\[', r'\bcp_reg\['],
    'xf': [r'\bg_xf\[', r'\bxf_mem\['],
    'mmio': [r'\bHWREG\(', r'\bREG\(', r'\bregs\['],
}
ALL = 0xFFFFFFFF
NAMES = {('mmio', 0x3010): 'PI FIFO end', ('mmio', 0x300c): 'PI FIFO base', ('mmio', 0x3014): 'PI FIFO write ptr',
         ('bp', 0x4b): 'EFB copy dest', ('bp', 0x4d): 'EFB copy stride', ('bp', 0x52): 'EFB copy execute',
         ('bp', 0x53): 'copy filter 0', ('bp', 0x54): 'copy filter 1', ('bp', 0x4e): 'copy Y scale',
         ('bp', 0x60): 'texture preload address', ('bp', 0x61): 'texture preload TMEM even', ('bp', 0x62): 'texture preload TMEM odd',
         ('bp', 0x63): 'texture preload count (starts the load)'}


def strip_debug(src):
    ""
    src = re.sub(r'/\*.*?\*/', lambda m: ' ' * len(m.group(0)), src, flags=re.S)
    src = re.sub(r'//[^\n]*', '', src)
    out, i = [], 0
    for m in re.finditer(r'\bf?printf\s*\(', src):
        if m.start() < i:
            continue
        out.append(src[i:m.start()])
        j, depth = m.end(), 1
        while j < len(src) and depth:
            depth += {'(': 1, ')': -1}.get(src[j], 0)
            j += 1
        out.append(' ' * (j - m.start()))
        i = j
    out.append(src[i:])
    return ''.join(out)


def close_index(s, start, opener):
    ""
    closer = ']' if opener == '[' else ')'
    depth, j = 1, start
    while j < len(s) and depth:
        if s[j] in '[(':
            depth += 1
        elif s[j] in '])':
            depth -= 1
        j += 1
    return s[start:j - 1], j


def eval_index(expr, unit):
    ""
    e = expr.strip()
    if unit == 'mmio':
        e = re.sub(r'\s*>>\s*2\s*$', '', e)
    m = re.fullmatch(r'\(?\s*(0x[0-9a-fA-F]+|\d+)\s*\)?', e)
    if m:
        return [int(m.group(1), 0)]
    m = re.match(r'\(?\s*(0x[0-9a-fA-F]+)\s*\+', e)
    if m:
        b = int(m.group(1), 16)
        span = 16 if unit != 'mmio' else 0x40
        return list(range(b, b + span))
    return []


def bits_after(s, j, opened_paren):
    ""
    rest = s[j:j + 60]
    if opened_paren:
        m = re.match(r'\s*>>\s*(\d+)\s*\)\s*&\s*(0x[0-9a-fA-F]+|\d+)', rest)
        if m:
            return (int(m.group(2), 0) << int(m.group(1))) & ALL
    m = re.match(r'\s*&\s*~', rest)
    if m:
        return ALL
    m = re.match(r'\s*&\s*\(?\s*(0x[0-9a-fA-F]+|\d+)u?', rest)
    if m:
        return int(m.group(1), 0) & ALL
    m = re.match(r'\s*>>\s*(\d+)\s*\)?\s*&\s*(0x[0-9a-fA-F]+|\d+)', rest)
    if m:
        return (int(m.group(2), 0) << int(m.group(1))) & ALL
    m = re.match(r'\s*>>\s*(\d+)', rest)
    if m:
        return (ALL << int(m.group(1))) & ALL
    return ALL


def scan():
    ""
    cons = {u: {} for u in ACCESSORS}
    files = glob.glob(os.path.join(ROOT, 'runtime', '*.c')) + glob.glob(os.path.join(ROOT, 'runtime', '*.inc'))
    skip = {'hwcov.c', 'watch.c', 'replay.c', 'capture.c'}
    for f in files:
        if os.path.basename(f) in skip:
            continue
        s = strip_debug(open(f, errors='replace').read())
        for unit, pats in ACCESSORS.items():
            for pat in pats:
                for m in re.finditer(pat, s):
                    if unit == 'mmio' and pat == r'\bregs\[' and os.path.basename(f) != 'hw.c':
                        continue
                    opener = s[m.end() - 1]
                    expr, j = close_index(s, m.end(), opener)

                    if re.match(r'\s*=[^=]', s[j:j + 3]):
                        continue
                    regs = eval_index(expr, unit)
                    if not regs:
                        continue
                    before = s[max(0, m.start() - 2):m.start()]
                    b = bits_after(s, j, before.rstrip().endswith('('))
                    for r in regs:
                        cons[unit][r] = cons[unit].get(r, 0) | b

        for m in re.finditer(r'\b(reg|off)\s*==\s*(0x[0-9a-fA-F]+)', s):
            unit = 'bp' if m.group(1) == 'reg' else 'mmio'
            cons[unit][int(m.group(2), 16)] = ALL
        for m in re.finditer(r'\breg\s*<\s*(0x[0-9a-fA-F]+)\s*\|\|\s*reg\s*>\s*(0x[0-9a-fA-F]+)', s):
            for r in range(int(m.group(1), 16), int(m.group(2), 16) + 1):
                cons['bp'][r] = ALL
        for m in re.finditer(r'\breg\s*>=\s*(0x[0-9a-fA-F]+)\s*&&\s*reg\s*<=?\s*(0x[0-9a-fA-F]+)', s):
            for r in range(int(m.group(1), 16), int(m.group(2), 16) + 1):
                cons['bp'][r] = ALL
        for m in re.finditer(r'\boff\s*>=\s*(0x[0-9a-fA-F]+)\s*&&\s*off\s*<=?\s*(0x[0-9a-fA-F]+)', s):
            if 'FIFOREG_LOG' in s[m.end():m.end() + 600]:
                continue
            for r in range(int(m.group(1), 16), int(m.group(2), 16) + 1, 4):
                cons['mmio'][r] = ALL
        if os.path.basename(f) == 'gx.c':
            sw = s[s.find('static void bp_write'):]
            sw = sw[:sw.find('\n}\n')]
            for m in re.finditer(r'case\s+(0x[0-9a-fA-F]+)\s*:', sw):
                cons['bp'][int(m.group(1), 16)] = ALL
    for r in range(0, 0x1000):
        cons['xf'][r] = ALL
    return cons


def load_known(game):
    p = os.path.join(ROOT, 'config', f'{game}.hw_known.json')
    return json.load(open(p)) if os.path.exists(p) else []


def mmio_reg(r):
    return r & ~3


def gaps(path, game, cons=None):
    ""

    cov = json.load(open(path))
    cons = cons or scan()
    known = load_known(game)
    out = []
    for unit in ('bp', 'cp', 'xf', 'mmio'):
        for k, (n, bits) in cov.get(unit, {}).items():
            r = int(k, 16)
            c = cons[unit].get(r)
            if c is None and unit == 'mmio':
                c = cons[unit].get(mmio_reg(r))
            ign = bits if c is None else bits & ~c & ALL
            if not ign or not bits:
                continue
            cover = 0
            for e in known:
                if e.get('unit') == unit and int(str(e.get('reg')), 0) == r:
                    cover |= int(str(e['bits']), 0) if e.get('bits') else ALL
            if ign & ~cover == 0:
                continue
            kind = 'UNREAD' if c is None else 'BITS IGNORED'
            out.append({'unit': unit, 'reg': r, 'kind': kind, 'bits': bits, 'ignored': ign & ~cover, 'writes': n,
                        'line': f'{kind} {unit} {r:#06x} {NAMES.get((unit, r), "")}'.rstrip() +
                                f' (game sets {bits:#x}, ignored {ign & ~cover:#x})'})
    return out


def report(path, game, show_all):
    cov = json.load(open(path))
    cons = scan()
    known = load_known(game)
    new, old = [], []
    for unit in ('bp', 'cp', 'xf', 'mmio'):
        for k, (n, bits) in cov.get(unit, {}).items():
            r = int(k, 16)
            c = cons[unit].get(r)
            if c is None and unit == 'mmio':
                c = cons[unit].get(mmio_reg(r))
            name = NAMES.get((unit, r), '')
            if c is None:
                kind, ign = 'UNREAD', bits
            else:
                ign = bits & ~c & ALL
                kind = 'BITS IGNORED' if ign else None
            if not kind or not bits:
                continue
            cand = [e for e in known if e.get('unit') == unit and int(str(e.get('reg')), 0) == r]
            cover = 0
            for e in cand:
                cover |= int(str(e['bits']), 0) if e.get('bits') else ALL
            kn = cand[0] if cand and (ign & ~cover) == 0 else None
            todo = [e for e in cand if e.get('status') == 'todo' and (not e.get('bits') or ign & int(str(e['bits']), 0))]
            if kn and todo:
                kn = todo[0]
            line = (f'{kind:12s} {unit:4s} {r:#06x} {name:18s} written {n:>9} times, bits used by the game {bits:#010x}'
                    + (f', code keeps {c:#010x} -> ignored {ign:#010x}' if kind == 'BITS IGNORED' else ''))
            (old if kn else new).append((line, kn))
    for line, _ in new:
        print('NEW   ' + line)
    todos = [(l, k) for l, k in old if k.get('status') == 'todo']
    for line, kn in todos:
        print('TODO  ' + line + f'  -- {kn.get("note", "")}')
    if show_all:
        for line, kn in old:
            if kn.get('status') != 'todo':
                print('known ' + line + f'  -- {kn.get("note", "")}')
    print(f'hwcov: {len(new)} new gap(s), {len(todos)} known to-do, {len(old) - len(todos)} accepted '
          f'(config/{game}.hw_known.json)' + ('' if show_all or not old else '; --all lists the accepted ones'))
    return 1 if new else 0


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(2)
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import gameprofile
    game = gameprofile.load(a[a.index('--game') + 1] if '--game' in a else None)['game']
    if a[0] == 'report' and len(a) > 1:
        sys.exit(report(a[1], game, '--all' in a))
    elif a[0] == 'consumed':
        cons = scan()
        units = [a[a.index('--unit') + 1]] if '--unit' in a else list(cons)
        for u in units:
            for r, b in sorted(cons[u].items()):
                if '--reg' in a and r != int(a[a.index('--reg') + 1], 0):
                    continue
                if u == 'xf' and r < 0x1000 and '--reg' not in a:
                    continue
                print(f'{u:4s} {r:#06x} keeps {b:#010x}')
    elif a[0] == 'known':
        for e in load_known(game):
            print(f'{e.get("unit")} {e.get("reg")} {e.get("bits", "")}: {e.get("note", "")}')
    else:
        print(__doc__); sys.exit(2)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr
    clierr.run(main)
