#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""




















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import os, re, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
OWN = ('.names', '.decomp.names', '.sdk.names')
NAME_MIN = 12
SKIP = re.compile(r'^(fn_|func_|lbl_|sub_|FUN_|zz_|\$|@|\?)')


def own_names(game):
    ""
    import addrnames
    out = {}
    for g in addrnames.aliases(game):
        for suf in OWN:
            p = os.path.join(ROOT, 'config', g + suf)
            if not os.path.exists(p):
                continue
            for line in open(p, errors='replace'):
                if line.lstrip().startswith('#'):
                    continue
                m = re.match(r'\s*([0-9a-fA-F]{8})\s+(\S+)', line)
                if m and int(m.group(1), 16) not in out:
                    out[int(m.group(1), 16)] = m.group(2)
    return out


def _base(n):
    return n.split('+')[0]


def by_signature(games, exclude=None):
    ""
    import opsig
    out = {}
    for g in games:
        if g == exclude:
            continue
        own = own_names(g)
        for a, (h, n) in opsig.build(g)['sigs'].items():
            nm = own.get(a)
            if nm and n >= opsig.MIN_WORDS and not SKIP.match(nm):
                out.setdefault(h, {}).setdefault(_base(nm), set()).add(g)
    return out


def names_for(game, sig_names):
    ""
    import opsig
    out = {}
    S = opsig.build(game)['sigs']
    mult = {}
    for h, _n in S.values():
        mult[h] = mult.get(h, 0) + 1
    for a, (h, n) in S.items():
        d = sig_names.get(h)

        if not d or n < NAME_MIN or len(d) != 1 or mult[h] > 1:
            continue
        nm, gs = next(iter(d.items()))
        out[a] = (nm, sorted(gs))
    return out


def build(games=None, log=print):
    import opsig
    games = games or opsig.games_here()
    sig = by_signature(opsig.games_here())
    total = 0
    for g in games:
        own = own_names(g)
        got = names_for(g, sig)
        new = {a: v for a, v in got.items() if a not in own}
        p = os.path.join(opsig._gd(g), 'twin.names')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(f'# {g}: names given by CODE TWINS in other games (tools/opnames.py, O5) - names / addresses only;\n'
                    '# sources credited in config/decomp_names_CREDITS.txt. address name  # the games the name comes from\n')
            for a in sorted(new):
                nm, gs = new[a]
                f.write(f'{a:08x} {nm}  # {",".join(gs[:4])}\n')
        total += len(new)
        log(f'opnames: {g}: {len(new)} new name(s) from twins ({len(got)} routines named by twins, {len(own)} of its own)')
    return total


def grade(game, log=print):
    ""
    import opsig
    own = own_names(game)
    sig = by_signature(opsig.games_here(), exclude=game)
    got = names_for(game, sig)
    sigs = opsig.build(game)['sigs']
    judged = {a: _base(n) for a, n in own.items() if a in sigs and sigs[a][1] >= opsig.MIN_WORDS and not SKIP.match(n)}
    right = sum(1 for a, n in judged.items() if a in got and got[a][0] == n)
    wrong = [(a, n, got[a][0]) for a, n in judged.items() if a in got and got[a][0] != n]
    miss = sum(1 for a in judged if a not in got)
    log(f'opnames: {game} held out: {right} right, {len(wrong)} wrong, {miss} not named, of {len(judged)} named routines '
        f'(precision {right / max(1, right + len(wrong)):.3f})')
    for a, n, g in wrong[:12]:
        log(f'   wrong {a:08x}: its own {n}, twins said {g}')
    return right, len(wrong), miss, len(judged), wrong


def main(a):
    if not a:
        print(__doc__); return 2
    if a[0] == 'build':
        build(a[1:] or None); return 0
    if a[0] == 'grade' and len(a) == 2:
        grade(a[1]); return 0
    if a[0] == 'stats':
        import opsig
        for g in opsig.games_here():
            p = os.path.join(opsig._gd(g), 'twin.names')
            n = sum(1 for l in open(p) if not l.startswith('#')) if os.path.exists(p) else 0
            print(f'{g:20s} {n:6d} names from twins')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
