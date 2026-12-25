#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --annotate --out --stats env: -"""











import bisect
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def aliases(game):
    names = [game]
    try:
        for g in json.load(open(os.path.join(ROOT, 'config', 'games.json')))['games']:
            if game in (g.get('pc'), g.get('cloud'), g.get('import')):
                names += [g.get('pc'), g.get('cloud'), g.get('import')]
    except (OSError, ValueError, KeyError):
        pass
    out = []
    for n in names:
        if n and n not in out:
            out.append(n)
    return out


def game_folder(game):
    ""

    for n in aliases(game):
        if os.path.isdir(os.path.join(ROOT, 'games', n)):
            return n
    return None


class Names:
    def __init__(self):
        self.tab = {}
        self.src = {}
        self._sorted = {}

    def add(self, mod, addr, name, src):
        t = self.tab.setdefault(mod, {})
        if addr not in t:
            t[addr] = name
            self.src[src] = self.src.get(src, 0) + 1
            self._sorted.pop(mod, None)

    def name(self, addr, module=None, maxoff=0x800):
        mods = [module] if module and self.tab.get(module) else ['']
        for mod in mods:
            t = self.tab.get(mod)
            if not t:
                continue
            if mod not in self._sorted:
                self._sorted[mod] = sorted(t)
            ks = self._sorted[mod]
            i = bisect.bisect_right(ks, addr) - 1
            if i >= 0 and addr - ks[i] < maxoff:
                off = addr - ks[i]
                return t[ks[i]] + (f'+0x{off:x}' if off else '')
        return None


def load(game):
    n = Names()
    for g in aliases(game):
        for suffix in ('.names', '.decomp.names', '.sdk.names'):
            p = os.path.join(ROOT, 'config', g + suffix)
            if not os.path.exists(p):
                continue
            for line in open(p, errors='replace'):
                m = re.match(r'\s*(?:(\w+):)?([0-9a-fA-F]{8})\s+(\S+)', line)
                if m and not line.lstrip().startswith('#'):
                    n.add(m.group(1) or '', int(m.group(2), 16), m.group(3), os.path.basename(p))
    try:
        import libpaths
        p = os.path.join(libpaths.game_dir(game, os.path.join(ROOT, 'games')), 'twin.names')
        if os.path.exists(p):
            for line in open(p, errors='replace'):
                m = re.match(r'\s*([0-9a-fA-F]{8})\s+(\S+)', line)
                if m and not line.lstrip().startswith('#'):
                    n.add('', int(m.group(1), 16), m.group(2), 'twin.names')
    except Exception:
        pass
    return n


ADDR = re.compile(r'(?<![0-9a-fA-Fx])(?:(f_|lr |at |pc |to |srr0 |address )(?:0x)?)(8[0-1][0-9a-fA-F]{6})(?![0-9a-fA-F])')


def annotate(text, names):
    def rep(m):
        nm = names.name(int(m.group(2), 16))
        return m.group(0) + (f' [{nm}]' if nm else '')
    return ADDR.sub(rep, text)


def main():
    a = sys.argv[1:]
    if a[:1] in (['-h'], ['--help']):
        print(__doc__); return 0
    if len(a) < 2:
        sys.stderr.write('addrnames: error: give a game and an address (see --help)\n'); return 2
    if not game_folder(a[0]):
        sys.stderr.write(f'addrnames: error: no ported game {a[0]!r} (games/ and config/games.json)\n'); return 1
    names = load(a[0])
    if a[1] == '--stats':
        print(f'addrnames: {a[0]}: ' + (', '.join(f'{k} {v}' for k, v in names.src.items()) or 'no names files'))
        return 0
    if a[1] == '--annotate':
        if len(a) < 3:
            sys.exit('addrnames: --annotate needs a log file')
        out = annotate(open(a[2], errors='replace').read(), names)
        if '--out' in a:
            open(a[a.index('--out') + 1], 'w').write(out)
        else:
            sys.stdout.write(out)
        return 0
    for x in a[1:]:
        mod, _, ad = x.rpartition(':')
        try:
            v = int(ad, 16)
        except ValueError:
            sys.exit(f'addrnames: not an address: {x!r}')
        print(f'{x} {names.name(v, mod or None) or "?"}')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
