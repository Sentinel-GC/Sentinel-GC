#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""
















import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
NAME = 'boot stub (the entry point writes this instruction before __start)'
MAX_STEPS = 200


def _s16(v):
    return v - 0x10000 if v & 0x8000 else v


def entry_patches(img, max_steps=MAX_STEPS):
    ""
    def word(a):
        s = img.section_at(a)
        if not s or not s.exec or not s.data or a - s.addr + 4 > len(s.data):
            return None
        return struct.unpack('>I', s.data[a - s.addr:a - s.addr + 4])[0]

    def in_code(a, n):
        s = img.section_at(a)
        return bool(s and s.exec and s.data and a + n <= s.addr + len(s.data))

    r = [None] * 32
    out, pc = [], img.entry
    for _ in range(max_steps):
        w = word(pc)
        if w is None:
            break
        op, rt, ra, rb = w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
        imm = w & 0xFFFF
        ra_v = 0 if ra == 0 else r[ra]
        if op == 15:
            r[rt] = None if ra and r[ra] is None else ((ra_v or 0) + (_s16(imm) << 16)) & 0xFFFFFFFF
        elif op == 14:
            r[rt] = None if ra and r[ra] is None else ((ra_v or 0) + _s16(imm)) & 0xFFFFFFFF
        elif op == 24:
            r[ra] = None if r[rt] is None else r[rt] | imm
        elif op == 25:
            r[ra] = None if r[rt] is None else r[rt] | (imm << 16)
        elif op == 21:
            sh, mb, me = (w >> 11) & 31, (w >> 6) & 31, (w >> 1) & 31
            if r[rt] is None:
                r[ra] = None
            else:
                v = ((r[rt] << sh) | (r[rt] >> (32 - sh))) & 0xFFFFFFFF if sh else r[rt]
                m = 0
                for i in range(32):
                    inside = (mb <= i <= me) if mb <= me else (i >= mb or i <= me)
                    if inside:
                        m |= 1 << (31 - i)
                r[ra] = v & m
        elif op == 31:
            xo = (w >> 1) & 0x3FF
            if xo == 266:
                r[rt] = None if r[ra] is None or r[rb] is None else (r[ra] + r[rb]) & 0xFFFFFFFF
            elif xo == 40:
                r[rt] = None if r[ra] is None or r[rb] is None else (r[rb] - r[ra]) & 0xFFFFFFFF
            elif xo == 444:
                r[ra] = None if r[rt] is None or r[rb] is None else r[rt] | r[rb]
            elif xo == 339:
                r[rt] = None
            elif xo in (467, 144, 146, 598, 854, 982, 86, 54):
                pass
            else:
                r[rt] = None; r[ra] = None
        elif op in (36, 37, 38, 44, 45):
            size = {36: 4, 37: 4, 38: 1, 44: 2, 45: 2}[op]
            base = r[ra] if ra else 0
            if ra and base is None:
                pass
            else:
                ea = ((base or 0) + _s16(imm)) & 0xFFFFFFFF
                if 0xC0000000 <= ea < 0xC1800000:
                    ea -= 0x40000000
                if r[rt] is not None and in_code(ea, size):
                    v = r[rt] & ((1 << (8 * size)) - 1)
                    out.append({'addr': f'0x{ea:08x}', 'size': size, 'value': f'0x{v:x}', 'name': NAME})
                if op in (37, 45) and ra:
                    r[ra] = ea
        elif op in (32, 34, 40, 42):
            r[rt] = None
        elif op in (18, 16, 19):
            break
        elif op in (10, 11, 28, 29):
            if op in (28, 29):
                r[ra] = None
        else:
            break
        pc += 4
    return out


def main(a):
    if not a:
        print(__doc__); return 0
    from elfimg import Image
    print(json.dumps(entry_patches(Image(a[0])), indent=1))
    return 0


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
