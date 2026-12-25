#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --kind --top env: -"""














import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import collections, glob, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = [('frame rate / timing', r'frame ?rate|fps\b|deltaTime|delta_time|[Ii]nterp|framerate|DeltaTime|getFrameDelta'),
         ('widescreen / aspect', r'aspect|[Ww]idescreen|16_9|16:9|AspectRatio|getAspect'),
         ('input / controls', r'PAD|mDoCPd|[Gg]amepad|[Ii]nput|[Mm]ouse|keyboard|[Gg]yro'),
         ('camera', r'[Cc]amera|dCam'),
         ('graphics', r'\bGX|J3D|[Tt]exture|[Ss]hader|EFB|efb|[Bb]loom|[Rr]ender'),
         ('sound', r'\bZ2|[Aa]udio|[Ss]ound|JAI|JAS'),
         ('saves / files', r'[Ss]ave|[Mm]em[Cc]ard|\bCARD|DVD|fopen'),
         ('byte order / 64-bit', r'bswap|[Bb]yteswap|[Ee]ndian|uintptr|intptr|sizeof\(void'),
         ('menus / settings / mods', r'[Cc]onfig|[Ss]etting|[Oo]ption|\b[Mm]od\b|[Mm]ods|ImGui|imgui|dusk::')]
FN = re.compile(r'^(?:[\w:<>,\*&~ ]+?\s+)?((?:\w+::)*~?\w+)\s*\([^;{}]*\)\s*(?:const)?\s*(?:\{|$)')
MARK = re.compile(r'\s*#\s*if(def)?\s+!?TARGET_PC\b')


def demangle(m):
    ""
    x = re.match(r'^(.+?)__(\d+)([A-Za-z_]\w*)', m)
    if x:
        cls = x.group(3)[:int(x.group(2))]
        name = {'__ct': cls, '__dt': '~' + cls}.get(x.group(1), x.group(1))
        return cls, name
    x = re.match(r'^(.+?)__F', m)
    return (None, x.group(1)) if x else (None, m)


def symbols(cfg):
    ""
    out = collections.defaultdict(list)
    files = [(os.path.join(cfg, 'symbols.txt'), 'main.dol')] + \
            [(p, os.path.basename(os.path.dirname(p)) + '.rel') for p in sorted(glob.glob(os.path.join(cfg, 'rels', '*', 'symbols.txt')))]
    for p, mod in files:
        for ln in open(p, errors='replace'):
            m = re.match(r'(\S+) = \.\w+:0x([0-9A-Fa-f]+); // type:function size:0x([0-9A-Fa-f]+)', ln)
            if m:
                out[demangle(m.group(1))].append((mod, int(m.group(2), 16), int(m.group(3), 16)))
    return out


def kind_of(text):
    for k, rx in KINDS:
        if re.search(rx, text):
            return k
    return 'other'


def blocks(src):
    ""
    out = []
    for root, _d, files in os.walk(src):
        for f in sorted(files):
            if not f.endswith(('.cpp', '.c', '.inc')):
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, src).replace(os.sep, '/')
            lines = open(p, errors='replace').read().split('\n')
            cur, depth, i = None, 0, 0
            while i < len(lines):
                ln = lines[i]
                if depth == 0:
                    m = FN.match(ln)
                    if m and not ln.lstrip().startswith(('#', '//', 'return', 'if', 'for', 'while', 'switch', 'else')):
                        cur = m.group(1)
                if MARK.match(ln):
                    d, j, body = 1, i + 1, []
                    while j < len(lines) and d and j < i + 400:
                        if re.match(r'\s*#\s*if', lines[j]):
                            d += 1
                        elif re.match(r'\s*#\s*endif', lines[j]):
                            d -= 1
                        body.append(lines[j]); j += 1
                    out.append((rel, i + 1, cur if depth > 0 else None, kind_of('\n'.join(body[:60]))))
                s = re.sub(r'"([^"\\]|\\.)*"|\'([^\'\\]|\\.)*\'|//.*$', '', ln)
                depth = max(0, depth + s.count('{') - s.count('}'))
                if depth == 0 and '}' in s:
                    cur = None
                i += 1
    return out


def build(game, src, cfg, port='the PC port'):
    syms = symbols(cfg)
    bl = blocks(src)
    funcs = {}
    unmapped = 0
    for rel, _line, fn, kind in bl:
        if not fn:
            continue
        parts = fn.split('::')
        key = (parts[-2] if len(parts) > 1 else None, parts[-1])
        hits = syms.get(key)
        if not hits:
            unmapped += 1
            continue
        e = funcs.setdefault(fn, {'name': fn, 'file': rel, 'blocks': 0, 'kinds': {},
                                  'where': sorted({(m, a) for m, a, _s in hits})[:4]})
        e['blocks'] += 1
        e['kinds'][kind] = e['kinds'].get(kind, 0) + 1
    rows = []
    for e in sorted(funcs.values(), key=lambda e: (-e['blocks'], e['name'])):
        rows.append({'name': e['name'], 'file': e['file'], 'blocks': e['blocks'],
                     'kinds': dict(sorted(e['kinds'].items(), key=lambda kv: -kv[1])),
                     'where': [f'{m}:{a:08x}' for m, a in e['where']], 'ambiguous': len(e['where']) > 1})
    doc = {'game': game, 'port': port, 'when': time.strftime('%Y-%m-%d %H:%M'),
           '_why': 'routines of the disc a PC port changed ("#if TARGET_PC" blocks of its source), named + placed by the '
                   'decompilation\'s symbols - names / addresses / counts only (reference, rule 14); kinds by keywords '
                   '(approximate); tools/oppcport.py, 02 #558',
           'blocks': len(bl), 'in_a_function': sum(1 for b in bl if b[2]), 'placed': sum(r['blocks'] for r in rows),
           'not_placed': unmapped, 'by_kind': dict(collections.Counter(b[3] for b in bl).most_common()),
           'routines': rows}
    json.dump(doc, open(os.path.join(ROOT, 'config', f'{game}.pcport.json'), 'w', encoding='utf-8'), indent=1)
    return doc


def load(game):
    try:
        return json.load(open(os.path.join(ROOT, 'config', f'{game}.pcport.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'build' and len(a) >= 4:
        d = build(a[1], a[2], a[3], a[4] if len(a) > 4 else 'the PC port')
        print(f'oppcport: {a[1]}: {d["blocks"]} PC blocks, {d["placed"]} placed in {len(d["routines"])} routines of the disc '
              f'({d["not_placed"]} not found in the symbols); kinds {d["by_kind"]}')
        return 0
    if a[0] == 'show' and len(a) >= 2:
        d = load(a[1])
        if not d:
            print(f'oppcport: {a[1]}: no config/{a[1]}.pcport.json'); return 1
        kind = a[a.index('--kind') + 1] if '--kind' in a else None
        top = int(a[a.index('--top') + 1]) if '--top' in a else 30
        rows = [r for r in d['routines'] if not kind or kind in r['kinds']]
        for r in rows[:top]:
            print(f'  {r["blocks"]:3}  {r["name"][:46]:46} {", ".join(r["where"][:2]):34} {", ".join(r["kinds"])[:60]}')
        print(f'oppcport: {len(rows)} routine(s){" of kind " + kind if kind else ""} ({d["port"]}, {d["when"]})')
        return 0
    sys.stderr.write('oppcport: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
