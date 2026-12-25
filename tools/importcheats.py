#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dolphin-user --json env: -"""













import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json
import os
import re
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
UNSUPPORTED_GECKO = {0xC0, 0xC2, 0xC4, 0xC6, 0xD0, 0xD2, 0xD4, 0xD6, 0xF2, 0xF4, 0xF6}


def dol_ranges(dol):
    ""
    try:
        h = open(dol, 'rb').read(0x100)
    except OSError:
        return []
    out = []
    for k in range(7):
        off, addr, size = (struct.unpack('>I', h[o + 4 * k:o + 4 * k + 4])[0] for o in (0x00, 0x48, 0x90))
        if addr and size:
            out.append((addr, addr + size))
    return out


def targets(kind, lines):
    ""
    out, bad = [], set()
    for l in lines:
        m = re.match(r'([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]{8})', l)
        if not m:
            continue
        x = int(m.group(1), 16)
        t = x >> 24
        if kind == 'gecko':
            if (t & 0xFE) in UNSUPPORTED_GECKO:
                bad.add(t & 0xFE)
            elif (t & 0xEE) in (0x00, 0x02, 0x04, 0x06) and not (t & 0x10):
                out.append((x & 0x01FFFFFF) | 0x80000000)
        else:
            if (t & 0xC0) == 0 or (t & 0xF8) in (0x00, 0x02, 0x04):
                out.append((x & 0x01FFFFFF) | 0x80000000)
    return out, bad


def user_dolphin_dirs():
    out = []
    home = os.path.expanduser('~')
    for base in (os.path.join(home, 'Documents', 'Dolphin Emulator'), os.path.join(os.environ.get('APPDATA', ''), 'Dolphin Emulator'),
                 os.path.join(home, '.local', 'share', 'dolphin-emu'), os.path.join(home, '.dolphin-emu')):
        d = os.path.join(base, 'GameSettings')
        if os.path.isdir(d):
            out.append(d)
    return out


def collect(gid, rev, user_dirs):
    import dolphinini
    found = []
    sources = [('Dolphin', dolphinini.GS)] + [('your Dolphin', d) for d in user_dirs]
    real = dolphinini.GS
    try:
        for label, d in sources:
            dolphinini.GS = d
            info = dolphinini.parse(gid, rev)
            for kind in ('ar', 'gecko'):
                for c in info[kind]:
                    found.append((label, kind, c))
    finally:
        dolphinini.GS = real
    return found


def run(game, user_dirs=None, gd=None, dol=None):
    import sentinel_cli
    gd = gd or sentinel_cli.GD(game)
    g = json.load(open(os.path.join(gd, 'game.json')))
    gid, rev = g['id'], int(g.get('version') or 0)
    if dol is None:
        try:
            dol = json.load(open(os.path.join(gd, 'launch.json')))['args'][0]
        except (OSError, ValueError, KeyError, IndexError):
            dol = ''
    rng = dol_ranges(dol)
    found = collect(gid, rev, user_dirs if user_dirs is not None else user_dolphin_dirs())
    codes_txt = os.path.join(gd, 'codes.txt')
    have = set()
    if os.path.exists(codes_txt):
        have = {l[1:].strip().split(' {')[0] for l in open(codes_txt, encoding='utf-8', errors='replace') if l.startswith('$')}
    res = {'game': game, 'id': gid, 'ready': [], 'needs_update': [], 'unsupported': [], 'already': 0, 'sources': sorted({s for s, _, _ in found})}
    add = []
    seen = set()
    for src, kind, c in found:
        name = f'{c["name"]} (Dolphin)' if src == 'Dolphin' else f'{c["name"]} (your Dolphin)'
        if name in seen:
            continue
        seen.add(name)
        if name in have:
            res['already'] += 1
            continue
        tg, bad = targets(kind, c['lines'])
        if bad:
            res['unsupported'].append(c['name']); continue
        incode = any(lo <= a < hi for a in tg for lo, hi in rng)
        tag = ' {needs a game update}' if incode else ''
        (res['needs_update'] if incode else res['ready']).append(c['name'])
        word = 'GECKO' if kind == 'gecko' else 'AR'
        body = []
        for l in c['lines']:
            m = re.match(r'([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]{8})', l)
            if m:
                body.append(f'{word} {m.group(1).upper()} {m.group(2).upper()}')
        if body:
            add.append(f'${name}{tag}\n' + '\n'.join(body) + '\n')
    if add:
        with open(codes_txt, 'a', encoding='utf-8') as f:
            f.write(''.join(add))
    return res


def main(a):
    if not a:
        print(__doc__); return 2
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    ud = [opt('--dolphin-user')] if opt('--dolphin-user') else None
    try:
        r = run(a[0], ud)
    except (OSError, ValueError, KeyError) as e:
        print(f'importcheats: cannot import for {a[0]}: {e}'); return 2
    if '--json' in a:
        print(json.dumps(r)); return 0
    print(f'Import cheats ({r["id"]}): {len(r["ready"])} ready to switch on, {len(r["needs_update"])} after the next game update, '
          f'{len(r["unsupported"])} not supported yet (they run their own PowerPC code), {r["already"]} already in your list')
    for k, lab in (('ready', 'ready'), ('needs_update', 'after an update')):
        if r[k]:
            print(f'  {lab}: ' + '; '.join(r[k][:20]) + (' ...' if len(r[k]) > 20 else ''))
    if not (r['ready'] or r['needs_update']):
        print('  nothing new for this disc')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
