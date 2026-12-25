#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""






import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import collections, glob, re, sys


def parse(text):
    ""
    out = []
    for l in text.splitlines():
        m = re.match(r'^(\S+) \[(\w*)\] (textures|soundtrack|movies) (\w+): (.*)$', l)
        if not m:
            continue
        fm = {}
        if '| seen:' in m.group(5):
            for n, e, mb in re.findall(r'(\d+) (\.\w+|\(none\)) \(([\d.]+) MB\)', m.group(5).split('| seen:')[1]):
                fm[e] = (int(n), float(mb))
        out.append((m.group(1), m.group(3), m.group(4), fm, l))
    return out


def worklist(rows):
    lines = []
    for kind in ('movies', 'soundtrack', 'textures', 'models'):
        miss = [r for r in rows if r[1] == kind and r[2] != 'found']
        if not miss:
            continue
        lines.append(f'== {kind}: {len(miss)} game(s) not (fully) found')
        by = collections.defaultdict(list)
        for g, k, s, fm, l in miss:
            for e in fm:
                by[e].append(g)
            if not fm:
                by['(no format seen)'].append(g)
        for e, gs in sorted(by.items(), key=lambda x: (-len(x[1]), x[0])):
            lines.append(f'  {e}: {len(gs)} game(s) - {", ".join(sorted(gs))}')
    return lines or ['everything found - nothing to work on']


def main(a):
    p = a[0] if a else next(iter(glob.glob('work/**/support/discovery.txt', recursive=True)), '')
    if not p or not _o_.path.exists(p):
        print('discoverylist: no discovery.txt (stage Project Sentinel\\support\\discovery.txt from the PC)'); return 1
    print('\n'.join(worklist(parse(open(p, encoding='utf-8', errors='replace').read()))))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
