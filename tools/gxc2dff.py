#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import gzip, struct, sys

FILE_ID, VERSION, MIN_LOADER = 0x0D01F1F0, 5, 1
HEADER = 128
TMEM = 1 << 20


def read_gxc(path):
    b = gzip.open(path).read() if path.endswith('.gz') else open(path, 'rb').read()
    magic, ssize, msize, ncmd = struct.unpack('<4I', b[:16])
    if magic != 0x47584331:
        raise ValueError(f'{path}: not a Sentinel frame capture (GXC1)')
    o = 16
    cp = b[o:o + 1024]; o += 1024
    bp = b[o:o + 1024]; o += 1024
    xf = b[o:o + 0x1100 * 4]; o += 0x1100 * 4
    o += ssize
    ram = b[o:o + msize]; o += msize
    cmds = b[o:o + ncmd]
    if len(cmds) != ncmd or len(ram) != msize:
        raise ValueError(f'{path}: cut short')








    pos0 = cmds.find(bytes([0x61, 0x52]))
    if 0 <= pos0 < 16 and cmds[pos0 + 3] & 0x40:
        dst = bp[0x4B * 4:0x4B * 4 + 3][::-1]
        cmds = (cmds[:pos0] + bytes([0x61, 0x4B, 0, 0, 0]) + cmds[pos0:pos0 + 3] + bytes([cmds[pos0 + 3] & ~0x40 & 0xFF])
                + cmds[pos0 + 4:pos0 + 5] + bytes([0x61, 0x4B]) + dst + cmds[pos0 + 5:])
    bp52 = struct.unpack('<I', bp[0x52 * 4:0x52 * 4 + 4])[0]
    if bp52 & 0x4000:
        cmds += bytes([0x61, 0x52]) + (bp52 & 0xFFFFFF).to_bytes(3, 'big')
    return {'cp': cp, 'bp': bp, 'xf': xf[:0x1000 * 4], 'xfregs': xf[0x1000 * 4:(0x1000 + 0x58) * 4], 'ram': ram, 'cmds': cmds}


def xfb_ranges(g):
    ""

    c, out, reg = g['cmds'], [], {0x4b: 0, 0x4d: 0, 0x4a: 0}
    for k in (0x4a, 0x4b, 0x4d):
        reg[k] = struct.unpack('<I', g['bp'][4 * k:4 * k + 4])[0] & 0xFFFFFF
    i = 0
    while True:
        i = c.find(b'\x61', i)
        if i < 0 or i + 5 > len(c):
            break
        r, v = c[i + 1], int.from_bytes(c[i + 2:i + 5], 'big')
        if r in reg:
            reg[r] = v
        elif r == 0x52 and v & 0x4000:
            dst, stride, h = (reg[0x4b] & 0xFFFFFF) << 5, (reg[0x4d] & 0x3FF) << 5, ((reg[0x4a] >> 10) & 0x3FF) + 1
            out.append((dst & ~0xFFF, (dst + stride * (h + 2) + 0xFFF) & ~0xFFF))
        i += 1
    return out


def write_dff(g, out):
    ""
    parts, at = [], 512

    def put(data):
        nonlocal at
        o = at; parts.append((o, data)); at += (len(data) + 31) & ~31
        return o
    bp_o, cp_o = put(g['bp']), put(g['cp'])
    xf_o, xr_o = put(g['xf']), put(g['xfregs'])
    tm_o = put(bytes(TMEM))
    fifo_o = put(g['cmds'])



    n = len(g['ram']); fsz = (2 * len(g['cmds']) + 0x10000 + 0xFFF) & ~0xFFF
    f_hi = n - 0x1000; f_lo = f_hi - fsz


    holes = sorted(x for x in xfb_ranges(g) if x[1] > 0) + [(f_lo, n)]
    upd, at_ = [], 0
    for lo, hi in holes:
        lo = max(lo, at_)
        if lo > at_:
            upd.append(struct.pack('<IIQIB3x', 0, at_, put(g['ram'][at_:lo]), lo - at_, 0x04))
        at_ = max(at_, hi)
    upd_o = put(b''.join(upd))
    frame_o = put(struct.pack('<QIIIQI32x', fifo_o, len(g['cmds']), f_lo, f_hi - 32, upd_o, len(upd)))
    hdr = struct.pack('<III QI QI QI QI QI I QI II', FILE_ID, VERSION, MIN_LOADER,
                      bp_o, 256, cp_o, 256, xf_o, 0x1000, xr_o, 0x58, frame_o, 1, 0, tm_o, TMEM, len(g['ram']), 0)
    hdr = hdr + bytes(HEADER - len(hdr))
    with open(out, 'wb') as f:
        f.write(hdr + bytes(512 - len(hdr)))
        for o, data in parts:
            f.seek(o); f.write(data)
        f.truncate(at)
    return out


def main(a):
    if len(a) != 2:
        print(__doc__); return 2
    write_dff(read_gxc(a[0]), a[1])
    print(f'gxc2dff: {a[1]} ({os.path.getsize(a[1]) // 1024} KB)')
    return 0


import os
if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
