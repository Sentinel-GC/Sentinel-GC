#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --anchor --env --player --shift --stick --until env: -"""


















import sys

BUTTONS = [(0x1000, 'START'), (0x100, 'A'), (0x200, 'B'), (0x400, 'X'), (0x800, 'Y'), (0x10, 'Z'), (0x20, 'R'),
           (0x40, 'L'), (0x8, 'DU'), (0x4, 'DD'), (0x1, 'DL'), (0x2, 'DR')]


def records(data):
    ""
    if data.startswith(b'NFREC3\n'):
        i = data.index(b'\n', 7) + 1
    elif data.startswith(b'NFREC2\n'):
        i = 7
    else:
        raise ValueError('not an NFREC2/3 recording')
    n = len(data)

    def var():
        nonlocal i
        v, sh = 0, 0
        while True:
            b = data[i]; i += 1
            v |= (b & 0x7F) << sh; sh += 7
            if not b & 0x80:
                return v
    while i < n:
        k = chr(data[i]); i += 1
        nv = 1 if k in 'IPES' else 2 if k in 'TCQXGZ' else 3 if k == 'Y' else None
        if nv is None:
            raise ValueError(f'unknown record kind {k!r} at byte {i - 1}')
        vals = [var() for _ in range(nv)]
        raw = None
        if k in 'PCQS':
            raw = int.from_bytes(data[i:i + 8], 'little'); i += 8
        yield k, vals, raw


def buttons(hi, stick):
    b = hi >> 16
    out = [name for bit, name in BUTTONS if b & bit]
    x, y = (hi >> 8) & 0xFF, hi & 0xFF
    if y >= 0x80 + stick: out.append('SU')
    if y <= 0x80 - stick: out.append('SD')
    if x <= 0x80 - stick: out.append('SL')
    if x >= 0x80 + stick: out.append('SR')
    return '+'.join(out)


def script(data, shift=0, until=None, stick=40, player=1):
    field, steps, last = 0, [], None
    for k, vals, raw in records(data):
        if k == 'C':
            field = vals[0]
        elif (k == 'P' and player == 1) or (k == 'Q' and vals[0] == player - 1):
            if k == 'Q' and (raw >> 32) & 0x80000000:
                raw = 0x0080808080800000
            b = buttons(raw >> 32, stick)
            if b != last:
                f = max(0, field + shift)
                if until is not None and f > until:
                    break
                if steps and steps[-1][0] == f:
                    steps[-1] = (f, b)
                else:
                    steps.append((f, b))
                last = b
    return ','.join(f'{f}:{b}' for f, b in steps)


def anchored(s, anchors):
    ""
    anchors = sorted(anchors, key=lambda x: x[1])
    out, cur = [], None
    for tok in s.split(','):
        f, _, b = tok.partition(':')
        try:
            f = int(f)
        except ValueError:
            out.append(tok); continue
        an = None
        for name, at in anchors:
            if f >= at:
                an = (name, at)
        if an and an != cur:
            out.append('@' + an[0]); cur = an
        out.append(f'{f - an[1] if an else f}:{b}')
    return ','.join(out)


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    opt = lambda k, d: int(a[a.index(k) + 1]) if k in a else d
    s = script(open(a[0], 'rb').read(), opt('--shift', 0), opt('--until', None), opt('--stick', 40), opt('--player', 1))
    if not s:
        print('rec2pad: no controller input in this recording'); return 1
    anc = [(a[i + 1].rsplit(':', 1)[0], int(a[i + 1].rsplit(':', 1)[1])) for i, x in enumerate(a) if x == '--anchor' and i + 1 < len(a)]
    if anc:
        s = anchored(s, anc)
    print(s)
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _os
    sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    import clierr
    clierr.run(main)
