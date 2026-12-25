#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json env: -"""












import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json
import os
import re
import sys

NAME_BYTES = 95


def code_name(line):
    ""
    raw = line.strip()[1:].encode('utf-8')[:NAME_BYTES].decode('utf-8', 'ignore')
    tag = ''
    b = raw.find('{')
    e = raw.find('}', b + 1) if b >= 0 else -1
    if b >= 0 and e >= 0:
        tag = raw[b + 1:e]
        raw = raw[:b].rstrip(' ')
    return raw, tag


def source_of(name):
    ""
    m = re.match(r'^(.*?)\s*\((Dolphin|your Dolphin)\)$', name)
    if not m:
        return None
    a = re.search(r'\[([^\]]+)\]\s*$', m.group(1))
    return {'author': a.group(1).strip() if a else '', 'from': "Dolphin's list" if m.group(2) == 'Dolphin' else 'your own Dolphin codes'}


def entries(game, path=None):
    ""
    if path is None:
        import sentinel_cli
        path = sentinel_cli.cheat_codes_file(game)
    out, cur = [], None
    if not path or not os.path.exists(path):
        return out
    for l in open(path, encoding='utf-8', errors='replace'):
        s = l.strip()
        if s.startswith('$'):
            n, t = code_name(s)
            cur = {'name': n, 'tag': t, 'group': '', 'imported': source_of(n)}
            if not any(x['name'] == n for x in out):
                out.append(cur)
        elif cur is not None and s.startswith('GROUP '):
            cur['group'] = s[6:].strip()
    return out


def on_file(gd):
    return os.path.join(gd, 'cheats_on.txt')


def on_names(gd):
    try:
        return [l.rstrip('\r\n') for l in open(on_file(gd), encoding='utf-8', errors='replace') if l.strip()]
    except OSError:
        return []


def save_on(gd, on, shown):
    ""
    shown, on = set(shown), [n for n in dict.fromkeys(on) if n in set(shown)]
    keep = [n for n in on_names(gd) if n not in shown]
    lines = keep + on
    p = on_file(gd)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(''.join(n + '\n' for n in lines))
    os.replace(tmp, p)
    return lines


def main(a):
    if not a:
        print(__doc__); return 2
    import sentinel_cli
    gd = sentinel_cli.GD(a[0])
    if not os.path.isdir(gd):
        print(f'  no game {a[0]}'); return 2
    es, on = entries(a[0]), set(on_names(gd))
    if '--json' in a:
        print(json.dumps({'cheats': es, 'on': sorted(on)}, indent=1)); return 0
    for e in es:
        print(f'  [{"x" if e["name"] in on else " "}] {e["name"]}' + (f'  {{{e["tag"]}}}' if e['tag'] else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
