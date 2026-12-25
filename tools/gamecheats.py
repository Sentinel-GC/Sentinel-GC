#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""










import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def player_block(pl, i, sc, seq):
    L = [f'GECKO 48000000 {int(pl["list"], 16):08X}', 'GECKO DE000000 80008180',
         f'GECKO 58010000 {int(pl["first"], 16) + pl["stride"] * i:08X}', 'GECKO DE000000 80008180']
    buf = int(sc['buffer'], 16)
    L += [f'GECKO {0x14000000 | (buf + 4 * k):08X} {v:08X}' for k, v in enumerate(seq)]
    L += [f'GECKO {0x14000000 | int(sc["count"], 16):08X} {len(seq):08X}', 'MSNOW 1',
          f'GECKO 94210001 {int(sc["time"], 16):08X}', 'GECKO E2000002 00000000']
    return L


def lines_for(pl):
    sc = pl.get('seq_cheats')
    if not sc:
        return []
    out = []
    for ch in sc['cheats']:
        for who in list(range(pl['count'])) + ['all']:
            out.append(f'${ch["name"]} - {"Everyone" if who == "all" else "Player " + str(who + 1)} {{game cheat}}')
            for i in (range(pl['count']) if who == 'all' else [who]):
                out += player_block(pl, i, sc, ch['seq'])
            out.append('GECKO E0000000 80008000')
    return out


def main(a):
    if not a:
        print(__doc__); return 2
    game = a[0]
    pl = json.load(open(os.path.join(ROOT, 'config', 'players.json'))).get(game) or {}
    L = lines_for(pl)
    if not L:
        print(f'gamecheats: no own cheats described for {game}'); return 1
    os.makedirs(os.path.join(ROOT, 'config', 'gamecheats'), exist_ok=True)
    dst = os.path.join(ROOT, 'config', 'gamecheats', game + '.txt')
    open(dst, 'w').write(f"# the game's own cheats as switches (tools/gamecheats.py from config/players.json)\n" + '\n'.join(L) + '\n')
    print(f'gamecheats: {sum(1 for l in L if l.startswith("$"))} switch(es) -> {dst}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
