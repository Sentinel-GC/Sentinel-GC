#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --out --ttf env: -"""













import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TTF = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
OUT = os.path.join(ROOT, 'runtime', 'iplfont_data.h')
FIRST, LAST, CELL, COLS, ROWS = 0x20, 0xFF, 24, 12, 12
SHEET_W, SHEET_H = COLS * CELL, ROWS * CELL
NCHAR = LAST - FIRST + 1
NSHEET = (NCHAR + COLS * ROWS - 1) // (COLS * ROWS)
SHEET_SIZE = SHEET_W * SHEET_H // 2
ROM_SIZE = 0x3000
HDR = 48
WIDTH_TABLE = HDR
SHEET_IMAGE = (HDR + NCHAR + 31) // 32 * 32
ASCENT, DESCENT = 19, 5


def render(ttf):
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(ttf, 18)
    cells, widths = [], []
    for code in range(FIRST, LAST + 1):
        ch = bytes([code]).decode('latin-1')
        im = Image.new('L', (CELL, CELL), 0)
        d = ImageDraw.Draw(im)
        if code < 0x7F or code >= 0xA0:
            adv = int(round(f.getlength(ch)))
            d.text((max(0, (CELL - adv) // 2) if adv > CELL else 0, ASCENT), ch, font=f, fill=255, anchor='ls')
            w = min(CELL, max(1, adv))
        else:
            w = 0
        if code == 0x20:
            w = 6
        cells.append(im); widths.append(w)
    return cells, widths


def sheets_2bpp(cells):
    ""
    px = [[0] * SHEET_W for _ in range(SHEET_H * NSHEET)]
    for i, im in enumerate(cells):
        s, r = divmod(i, COLS * ROWS)
        cx, cy = (r % COLS) * CELL, s * SHEET_H + (r // COLS) * CELL
        data = im.load()
        for y in range(CELL):
            for x in range(CELL):
                v = data[x, y]
                px[cy + y][cx + x] = 0 if v < 48 else 1 if v < 128 else 2 if v < 208 else 3
    out = bytearray()
    for s in range(NSHEET):
        nib = []
        for ty in range(0, SHEET_H, 8):
            for tx in range(0, SHEET_W, 8):
                for y in range(8):
                    for x in range(8):
                        nib.append(px[s * SHEET_H + ty + y][tx + x])
        for k in range(0, len(nib), 4):
            out.append(nib[k] << 6 | nib[k + 1] << 4 | nib[k + 2] << 2 | nib[k + 3])
    return bytes(out)


def header(widths):
    h = struct.pack('>10H', 0, FIRST, LAST, FIRST, ASCENT, DESCENT, CELL, CELL, CELL, CELL)
    h += struct.pack('>I', SHEET_SIZE)
    h += struct.pack('>5H', 0, COLS, ROWS, SHEET_W, SHEET_H)
    h += struct.pack('>H', WIDTH_TABLE)
    h += struct.pack('>II', SHEET_IMAGE, SHEET_SIZE * NSHEET)
    h += bytes([0x00, 0x55, 0xAA, 0xFF])
    assert len(h) == HDR
    return h + bytes(widths) + bytes(SHEET_IMAGE - HDR - NCHAR)


def yay0(data):
    ""
    n = len(data)
    masks, links, chunks = [], bytearray(), bytearray()
    bits, nbits = 0, 0
    def bit(b):
        nonlocal bits, nbits
        bits = bits << 1 | b; nbits += 1
        if nbits == 32:
            masks.append(bits); bits, nbits = 0, 0
    heads = {}
    i = 0
    while i < n:
        best_len, best_d = 0, 0
        key = data[i:i + 3]
        if len(key) == 3:
            for p in reversed(heads.get(key, [])[-64:]):
                if i - p > 4096:
                    break
                l = 3
                while l < 273 and i + l < n and data[p + l] == data[i + l]:
                    l += 1
                if l > best_len:
                    best_len, best_d = l, i - p
                    if l == 273:
                        break
        if best_len >= 3:
            bit(0)
            d = best_d - 1
            if best_len <= 17:
                links += struct.pack('>H', (best_len - 2) << 12 | d)
            else:
                links += struct.pack('>H', d); chunks.append(best_len - 0x12)
            for k in range(best_len):
                heads.setdefault(data[i + k:i + k + 3], []).append(i + k)
            i += best_len
        else:
            bit(1); chunks.append(data[i])
            heads.setdefault(key, []).append(i)
            i += 1
    if nbits:
        masks.append(bits << (32 - nbits))
    mask_b = b''.join(struct.pack('>I', m) for m in masks)
    link_off = 16 + len(mask_b)
    chunk_off = link_off + len(links)
    return b'Yay0' + struct.pack('>III', n, link_off, chunk_off) + mask_b + bytes(links) + bytes(chunks)


def unyay0(s):
    ""
    size, j, k = struct.unpack('>III', s[4:16])
    d, p, cnt, m = bytearray(), 16, 0, 0
    while len(d) < size:
        if cnt == 0:
            m = struct.unpack('>I', s[p:p + 4])[0]; p += 4; cnt = 32
        if m & 0x80000000:
            d.append(s[k]); k += 1
        else:
            v = struct.unpack('>H', s[j:j + 2])[0]; j += 2
            q = len(d) - ((v & 0xFFF) + 1)
            c = v >> 12
            if c == 0:
                c = s[k] + 0x12; k += 1
            else:
                c += 2
            for _ in range(c):
                d.append(d[q]); q += 1
        m = (m << 1) & 0xFFFFFFFF; cnt -= 1
    return bytes(d)


def build(ttf, out):
    cells, widths = render(ttf)
    raw = header(widths) + sheets_2bpp(cells)
    blob = yay0(raw)
    if len(blob) > ROM_SIZE:
        raise SystemExit(f'iplfont: compressed font is {len(blob)} bytes, more than the ROM area ({ROM_SIZE})')
    assert unyay0(blob) == raw
    blob = blob + bytes(ROM_SIZE - len(blob))
    lines = ['/* generated by tools/iplfont.py from DejaVu Sans Bold (Bitstream Vera licence) - do not edit.',
             f' * A replacement for the IPL ROM\'s ANSI font (02 #273): {len(raw)} bytes decoded, Yay0. */',
             f'static const unsigned char iplfont_ansi[{ROM_SIZE}] = {{']
    for k in range(0, ROM_SIZE, 24):
        lines.append('    ' + ''.join(f'0x{b:02x},' for b in blob[k:k + 24]))
    lines.append('};')
    open(out, 'w').write('\n'.join(lines) + '\n')
    print(f'iplfont: {out}: {len(raw)} bytes -> {len([1 for _ in blob])} ({len(yay0(raw))} compressed), {NSHEET} sheets')


def load(h):
    t = open(h).read()
    body = t[t.index('{') + 1:t.rindex('}')]
    return bytes(int(x, 16) for x in body.replace('\n', '').split(',') if x.strip())


def check(h):
    bad = []
    blob = load(h)
    if len(blob) != ROM_SIZE or blob[:4] != b'Yay0':
        bad.append(f'blob {len(blob)} bytes, magic {blob[:4]!r}')
    raw = unyay0(blob)
    f = struct.unpack('>10HI5HHII4B', raw[:HDR])
    typ, first, last, inval, asc, desc, width, lead, cw, chh, ssize, fmt, cols, rows, sw, sh, wt, simg, sfull = f[:19]
    if (typ, first, last, cw, chh, fmt) != (0, FIRST, LAST, CELL, CELL, 0):
        bad.append(f'header type/first/last/cell/format {typ} {first:x} {last:x} {cw}x{chh} {fmt}')
    if ssize != sw * sh // 2 or sfull != ssize * NSHEET or simg + sfull > 288 + 131072:
        bad.append(f'sheet sizes {ssize} {sfull} at {simg} (must fit OS_FONT_SIZE_ANSI = 288 + 131072 after expanding)')
    if len(raw) != simg + sfull // 2:
        bad.append(f'decoded size {len(raw)} != sheet image {simg} + {sfull // 2} (2 bits per texel)')
    widths = raw[wt:wt + NCHAR]
    for c in 'AMWgy09':
        if not 4 <= widths[ord(c) - FIRST] <= CELL:
            bad.append(f'width of {c!r} = {widths[ord(c) - FIRST]}')
    ink = sum(1 for b in raw[simg:] if b)
    if ink < 2000:
        bad.append(f'only {ink} sheet bytes with ink')
    print('iplfont check: ' + ('FAIL ' + '; '.join(bad) if bad else f'OK ({len(raw)} bytes decoded, widths A {widths[0x21]} W {widths[ord("W") - FIRST]}, {ink} sheet bytes with ink)'))
    return 1 if bad else 0


def png(out):
    from PIL import Image
    raw = unyay0(load(OUT))
    simg = struct.unpack('>I', raw[36:40])[0]
    src = raw[simg:]
    im = Image.new('L', (SHEET_W, SHEET_H * NSHEET))
    pxs = im.load()
    i = 0
    for s in range(NSHEET):
        for ty in range(0, SHEET_H, 8):
            for tx in range(0, SHEET_W, 8):
                for y in range(8):
                    for x in range(8):
                        v = (src[i // 4] >> (6 - 2 * (i % 4))) & 3
                        pxs[tx + x, s * SHEET_H + ty + y] = v * 85
                        i += 1
    im.save(out)


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a[0] == 'build':
        ttf = a[a.index('--ttf') + 1] if '--ttf' in a else TTF
        if not os.path.isfile(ttf):
            sys.stderr.write(f'iplfont.py: error: font file not found: {ttf}\n'); return 1
        build(a[a.index('--ttf') + 1] if '--ttf' in a else TTF, a[a.index('--out') + 1] if '--out' in a else OUT); return 0
    if a[0] == 'check':
        return check(a[1] if len(a) > 1 else OUT)
    if a[0] == 'png':
        if len(a) < 2:
            sys.stderr.write('iplfont.py: error: png needs an output file (iplfont.py png <out.png>)\n'); return 2
        png(a[1]); return 0
    sys.stderr.write(f'iplfont.py: error: unknown command {a[0]!r} (see iplfont.py --help)\n'); return 2


if __name__ == '__main__':
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
