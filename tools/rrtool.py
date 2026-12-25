#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --check --field --max --pad --time env: -"""












import sys


BUTTONS = [(0x0001 << 16, 'DL'), (0x0002 << 16, 'DR'), (0x0004 << 16, 'DD'), (0x0008 << 16, 'DU'), (0x0010 << 16, 'Z'),
           (0x0020 << 16, 'R'), (0x0040 << 16, 'L'), (0x0100 << 16, 'A'), (0x0200 << 16, 'B'), (0x0400 << 16, 'X'),
           (0x0800 << 16, 'Y'), (0x1000 << 16, 'START')]


def records(data):
    ""
    assert data[:7] in (b'NFREC1\n', b'NFREC2\n', b'NFREC3\n'), 'not an NFREC recording'
    v2 = data[:7] in (b'NFREC2\n', b'NFREC3\n')
    i, n = 7, len(data)
    if data[:7] == b'NFREC3\n':
        i = data.index(b'\n', 7) + 1

    def var(i):
        v = s = 0
        while True:
            b = data[i]; i += 1
            v |= (b & 0x7F) << s; s += 7
            if not b & 0x80:
                return v, i
    while i < n:
        off, k = i, chr(data[i]); i += 1
        try:
            if k == 'T' and v2:
                a, i = var(i); b, i = var(i); yield off, k, (a, b)
            elif k in 'TIJE':
                a, i = var(i); yield off, k, (a,)
            elif k == 'P':
                a, i = var(i); v = int.from_bytes(data[i:i + 8], 'little'); i += 8; yield off, k, (a, v)
            elif k == 'C':
                a, i = var(i); b, i = var(i); v = int.from_bytes(data[i:i + 8], 'little'); i += 8; yield off, k, (a, b, v)
            elif k in ('S', 's'):
                a, i = var(i); v = int.from_bytes(data[i:i + 8], 'little'); i += 8; yield off, k, (a, v)
            elif k == 'Y':
                a, i = var(i); b, i = var(i); c, i = var(i); yield off, k, (a, b, c)
            elif k == 'G':
                a, i = var(i); b, i = var(i); yield off, k, (a, b)
            elif k == 'Z':
                a, i = var(i); b, i = var(i); yield off, k, (a, b)
            elif k == 'X':
                a, i = var(i); b, i = var(i); yield off, k, (a, b)
            elif k == 'Q':
                a, i = var(i); b, i = var(i); v = int.from_bytes(data[i:i + 8], 'little'); i += 8; yield off, k, (a, b, v)
            else:
                yield off, '?', (); return
        except IndexError:
            yield off, 'truncated', (); return


def describe(hi, lo):
    names = [n for bit, n in BUTTONS if hi & bit]
    sx, sy, cx, cy = (hi >> 8) & 0xFF, hi & 0xFF, (lo >> 24) & 0xFF, (lo >> 16) & 0xFF
    def axis(v, neg, pos):
        return pos if v > 0xA0 else neg if v < 0x60 else ''
    st = ' '.join(x for x in (axis(sy, 'back', 'forward'), axis(sx, 'left', 'right')) if x)
    cs = ' '.join(x for x in (axis(cy, 'look down', 'look up'), axis(cx, 'turn left', 'turn right')) if x)
    parts = names + ([f'stick {st}'] if st else []) + ([f'c-stick {cs}'] if cs else [])
    return ' + '.join(parts) or '(nothing)'


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(2)
    cmd, path = a[0], a[1]
    data = open(path, 'rb').read()
    if cmd == 'info':
        if data[:7] == b'NFREC3\n':
            print(data[7:data.index(b'\n', 7)].decode(errors='replace'))
        else:
            print('build: (not recorded - NFREC2 or older)')
        cnt, last_field, end = {}, 0, ''
        for off, k, v in records(data):
            cnt[k] = cnt.get(k, 0) + 1
            if k == 'C':
                last_field = v[0]
            if k in ('?', 'truncated'):
                end = f' (ends with a {k} record at byte {off})'
        mins = last_field / 60 / 60
        print(f'{path}: {len(data) / 2**20:.1f} MB, {last_field} VI fields = {mins:.1f} min of game time{end}')
        print('  records: ' + ', '.join(f'{k}={n}' for k, n in sorted(cnt.items())))
        if mins:
            print(f'  {len(data) / 2**20 / mins:.1f} MB per minute of game time')
    elif cmd == 'pads':
        mx = int(a[a.index('--max') + 1]) if '--max' in a else 200
        field, shown = 0, 0
        for off, k, v in records(data):
            if k == 'C':
                field = v[0]
            if k == 'P':
                hi, lo = v[1] >> 32, v[1] & 0xFFFFFFFF
                t = field / 60
                print(f'  field {field:6d} ({int(t // 60)}:{t % 60:04.1f})  {describe(hi, lo)}')
                shown += 1
                if shown >= mx:
                    print(f'  ... (--max {mx})'); break
    elif cmd == 'corrupt' and '--check' in a:
        out, want = a[2], int(a[a.index('--check') + 1])
        cs = [(off, v) for off, k, v in records(data) if k == 'C']
        off, v = cs[min(want, len(cs) - 1)]
        p = off + 1
        for x in v[:2]:
            p += 1
            while x >= 0x80:
                x >>= 7; p += 1
        d = bytearray(data); d[p] ^= 1
        open(out, 'wb').write(d)
        print(f'checkpoint #{want} (VI field {v[0]}) at byte {off}: GX checksum bit flipped -> {out}')
    elif cmd == 'corrupt' and '--time' in a:
        out, arg = a[2], a[a.index('--time') + 1]
        ts = [(off, v) for off, k, v in records(data) if k == 'T']
        want = len(ts) * int(arg[:-1]) // 100 if arg.endswith('%') else int(arg)
        want = min(want, len(ts) - 1)
        off, v = ts[want]
        def enc(x):
            b = bytearray()
            while True:
                c = x & 0x7F; x >>= 7
                b.append(c | (0x80 if x else 0))
                if not x:
                    return bytes(b)
        p = off + 1 + sum(len(enc(x)) for x in v[:-1])
        d = data[:p] + enc(v[-1] + 40500) + data[p + len(enc(v[-1])):]
        open(out, 'wb').write(d)
        print(f'time value #{want} at byte {off}: +1 ms -> {out}')
    elif cmd == 'corrupt':
        out = a[2]
        want = int(a[a.index('--pad') + 1]) if '--pad' in a else None
        pads = [(off, v) for off, k, v in records(data) if k == 'P']
        if not pads:
            sys.exit('no pad records')
        off, v = pads[want if want is not None else len(pads) // 2]
        d = bytearray(data)

        vlen = 1
        x = v[0]
        while x >= 0x80:
            x >>= 7; vlen += 1
        p = off + 1 + vlen
        val = int.from_bytes(d[p:p + 8], 'little') ^ ((0x0100 << 16) << 32)
        d[p:p + 8] = val.to_bytes(8, 'little')
        open(out, 'wb').write(d)
        print(f'flipped button A in pad change #{pads.index((off, v))} at byte {off} -> {out}')
    elif cmd == 'cut':
        out, n = a[2], int(a[a.index('--field') + 1])
        end = len(data)
        for off, k, v in records(data):
            if k == 'C' and v[0] > n:
                end = off; break
        open(out, 'wb').write(data[:end])
        print(f'{out}: first {n} fields ({end / 2**20:.1f} MB)')
    else:
        print(__doc__); sys.exit(2)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _os
    sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    import clierr
    clierr.run(main)
