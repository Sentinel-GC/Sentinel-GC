#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""













import datetime
import os
import struct
import sys

BLOCK = 0x2000
EPOCH = datetime.datetime(2000, 1, 1)


def csum(b):
    s = i = 0
    for k in range(0, len(b), 2):
        w = b[k] << 8 | b[k + 1]
        s = (s + w) & 0xFFFF
        i = (i + (~w & 0xFFFF)) & 0xFFFF
    return (0 if s == 0xFFFF else s), (0 if i == 0xFFFF else i)


def blank(m):
    return all(x == 0xFF for x in m[:5 * BLOCK])


def live(m, first):
    ""
    def ok_cnt(b):
        blk = m[b * BLOCK:(b + 1) * BLOCK]
        if first == 1:
            return csum(blk[:0x1FFC]) == struct.unpack('>HH', blk[0x1FFC:0x2000]), struct.unpack('>H', blk[0x1FFA:0x1FFC])[0]
        return csum(blk[4:]) == struct.unpack('>HH', blk[0:4]), struct.unpack('>H', blk[4:6])[0]
    (oa, ca), (ob, cb) = ok_cnt(first), ok_cnt(first + 1)
    if oa and ob:
        return first if (ca - cb) & 0xFFFF < 0x8000 else first + 1
    return first if oa else first + 1 if ob else None


def check_format(m, empty=False):
    ""

    bad = []
    if len(m) != 2 << 20:
        return [f'size {len(m)} (a 251-block card is 2097152 bytes)']
    if blank(m):
        return ['never formatted (all FF): most games call this "damaged"']
    h = m[:BLOCK]
    if csum(h[:0x1FC]) != struct.unpack('>HH', h[0x1FC:0x200]):
        bad.append('header checksum')
    if struct.unpack('>H', h[0x20:0x22])[0] != 0 or struct.unpack('>H', h[0x22:0x24])[0] != 16:
        bad.append('device id / size')
    if struct.unpack('>H', h[0x24:0x26])[0] != 0:
        bad.append('encoding not ANSI (a Japanese-format card)')
    r = struct.unpack('>Q', h[0x0C:0x14])[0]
    for k in range(12):
        r = ((r * 1103515245 + 12345) >> 16) & 0xFFFFFFFFFFFFFFFF
        if h[k] != (0 + r) & 0xFF:
            bad.append(f'serial byte {k} does not match SRAM flash ID 0 (formatted on another console/emulator?)')
            break
        r = (((r * 1103515245 + 12345) >> 16) & 0xFFFFFFFFFFFFFFFF) & 0x7FFF
    d, a = live(m, 1), live(m, 3)
    if d is None:
        bad.append('both directory copies have bad checksums')
    if a is None:
        bad.append('both block maps have bad checksums')
    if empty and not bad:
        dd, aa = m[d * BLOCK:(d + 1) * BLOCK], m[a * BLOCK:(a + 1) * BLOCK]
        if any(x != 0xFF for x in dd[:127 * 64]):
            bad.append('directory not empty')
        if struct.unpack('>H', aa[6:8])[0] != 251 or any(aa[10:]):
            bad.append('block map not all free')
    return bad


def entries(m):
    d = live(m, 1)
    if d is None:
        return []
    out = []
    for i in range(127):
        e = m[d * BLOCK + i * 64:d * BLOCK + i * 64 + 64]
        if e[:4] == b'\xff' * 4:
            continue
        mod = struct.unpack('>I', e[0x28:0x2C])[0]
        out.append({'n': i, 'game': e[0:4].decode('latin-1'), 'maker': e[4:6].decode('latin-1'),
                    'name': e[8:40].split(b'\0')[0].decode('latin-1'), 'first': struct.unpack('>H', e[0x36:0x38])[0],
                    'blocks': struct.unpack('>H', e[0x38:0x3A])[0], 'raw': e,
                    'date': (EPOCH + datetime.timedelta(seconds=mod)).strftime('%Y-%m-%d %H:%M') if mod else '-'})
    return out


def free_blocks(m):
    a = live(m, 3)
    return struct.unpack('>H', m[a * BLOCK + 6:a * BLOCK + 8])[0] if a is not None else None


def listing(path):
    ""
    m = open(path, 'rb').read()
    bad = check_format(m)
    if bad:
        return [f'{path}: NOT USABLE - ' + '; '.join(bad)]
    es = entries(m)
    lines = [f'{os.path.basename(path)}: formatted, valid, {free_blocks(m)} of 251 blocks free, {len(es)} save file(s)']
    for e in es:
        lines.append(f'  [{e["n"]:3d}] {e["game"]}{e["maker"]}  {e["name"][:32]:32s} {e["blocks"]:3d} blocks  saved {e["date"]}')
    return lines


def export(path, n, out):
    m = open(path, 'rb').read()
    e = next((x for x in entries(m) if x['n'] == n), None)
    if not e:
        sys.exit(f'cardtool: no save number {n} (see: cardtool.py list)')
    data = file_data(m, e)
    open(out, 'wb').write(e['raw'] + data)
    print(f'cardtool: {e["game"]}{e["maker"]} {e["name"]} -> {out} ({len(data) // BLOCK} blocks)')






def comment(m, e):
    ""
    off = struct.unpack('>I', e['raw'][0x3C:0x40])[0]
    data = file_data(m, e)
    if off == 0xFFFFFFFF or off + 64 > len(data):
        return '', ''
    t = lambda b: b.split(b'\0')[0].decode('latin-1', 'replace').strip()
    return t(data[off:off + 32]), t(data[off + 32:off + 64])


def file_data(m, e):
    a = live(m, 3)
    fat = m[a * BLOCK:(a + 1) * BLOCK]
    data, b = b'', e['first']
    for _ in range(e['blocks']):
        if not 5 <= b < 4096:
            break
        data += m[b * BLOCK:(b + 1) * BLOCK]
        b = struct.unpack('>H', fat[0x0A + 2 * (b - 5):0x0C + 2 * (b - 5)])[0]
    return data


def _commit(m, dirblk, fat):
    ""
    d, a = live(m, 1), live(m, 3)
    nd, na = (2 if d == 1 else 1), (4 if a == 3 else 3)
    dc = (struct.unpack('>H', m[d * BLOCK + 0x1FFA:d * BLOCK + 0x1FFC])[0] + 1) & 0xFFFF
    db = bytearray(dirblk[:0x1FFA]) + struct.pack('>H', dc)
    db += struct.pack('>HH', *csum(bytes(db)))
    ac = (struct.unpack('>H', m[a * BLOCK + 4:a * BLOCK + 6])[0] + 1) & 0xFFFF
    fb = bytearray(fat); fb[4:6] = struct.pack('>H', ac)
    fb[0:4] = struct.pack('>HH', *csum(bytes(fb[4:])))
    m[nd * BLOCK:(nd + 1) * BLOCK] = db
    m[na * BLOCK:(na + 1) * BLOCK] = fb


def delete(m, n):
    ""
    e = next((x for x in entries(m) if x['n'] == n), None)
    if not e:
        raise ValueError(f'no save number {n}')
    d, a = live(m, 1), live(m, 3)
    dirblk = bytearray(m[d * BLOCK:(d + 1) * BLOCK])
    fat = bytearray(m[a * BLOCK:(a + 1) * BLOCK])
    b, freed = e['first'], 0
    for _ in range(e['blocks']):
        if not 5 <= b < 4096:
            break
        i = 0x0A + 2 * (b - 5)
        nxt = struct.unpack('>H', fat[i:i + 2])[0]
        fat[i:i + 2] = b'\0\0'; freed += 1
        b = nxt
    fat[6:8] = struct.pack('>H', struct.unpack('>H', fat[6:8])[0] + freed)
    dirblk[n * 64:(n + 1) * 64] = b'\xff' * 64
    _commit(m, dirblk, fat)
    return e


def import_gci(m, gci):
    ""

    if len(gci) < 64 + BLOCK or (len(gci) - 64) % BLOCK:
        raise ValueError('not a .gci file (64-byte header + whole 8 KB blocks)')
    hdr, data = bytearray(gci[:64]), gci[64:]
    n_blocks = len(data) // BLOCK
    if struct.unpack('>H', hdr[0x38:0x3A])[0] not in (n_blocks, 0):
        raise ValueError('the .gci header and its size disagree')
    name = hdr[8:40].split(b'\0')[0]
    for e in entries(m):
        if e['raw'][0:6] == hdr[0:6] and e['raw'][8:40].split(b'\0')[0] == name:
            raise ValueError(f'this card already has that save ({e["game"]}{e["maker"]} {e["name"]}) - delete it first')
    d, a = live(m, 1), live(m, 3)
    dirblk = bytearray(m[d * BLOCK:(d + 1) * BLOCK])
    fat = bytearray(m[a * BLOCK:(a + 1) * BLOCK])
    slot = next((i for i in range(127) if dirblk[i * 64:i * 64 + 4] == b'\xff' * 4), None)
    if slot is None:
        raise ValueError('the card has no free file slot (127 saves)')
    nblk = 2048 // 8 - 5
    free = [b for b in range(5, 5 + nblk) if fat[0x0A + 2 * (b - 5):0x0C + 2 * (b - 5)] == b'\0\0']
    if len(free) < n_blocks:
        raise ValueError(f'not enough room: the save needs {n_blocks} blocks, {len(free)} are free')
    use = free[:n_blocks]
    for k, b in enumerate(use):
        m[b * BLOCK:(b + 1) * BLOCK] = data[k * BLOCK:(k + 1) * BLOCK]
        fat[0x0A + 2 * (b - 5):0x0C + 2 * (b - 5)] = struct.pack('>H', use[k + 1] if k + 1 < len(use) else 0xFFFF)
    fat[6:8] = struct.pack('>H', struct.unpack('>H', fat[6:8])[0] - n_blocks)
    fat[8:10] = struct.pack('>H', use[-1])
    hdr[0x36:0x38] = struct.pack('>H', use[0]); hdr[0x38:0x3A] = struct.pack('>H', n_blocks)
    dirblk[slot * 64:(slot + 1) * 64] = hdr
    _commit(m, dirblk, fat)
    return slot


def formatted(when=0x0123456789):
    ""

    m = bytearray(b'\xff' * (2 << 20))
    m[0x0C:0x14] = struct.pack('>Q', when)
    r = when
    for i in range(12):
        r = ((r * 0x41C64E6D + 0x3039) & 0xFFFFFFFFFFFFFFFF) >> 16
        m[i] = r & 0xFF
        r = (((r * 0x41C64E6D + 0x3039) & 0xFFFFFFFFFFFFFFFF) >> 16) & 0x7FFF
    m[0x14:0x24] = b'\0' * 16
    m[0x22:0x26] = b'\x00\x10\x00\x00'
    m[0x1FC:0x200] = struct.pack('>HH', *csum(bytes(m[:0x1FC])))
    for b in (1, 2):
        d = b * BLOCK
        m[d + 0x1FFA:d + 0x1FFC] = struct.pack('>H', b - 1)
        m[d + 0x1FFC:d + 0x2000] = struct.pack('>HH', *csum(bytes(m[d:d + 0x1FFC])))
    for b in (3, 4):
        a = b * BLOCK
        m[a:a + BLOCK] = b'\0' * BLOCK
        m[a + 4:a + 10] = struct.pack('>HHH', b - 3, 251, 4)
        m[a:a + 4] = struct.pack('>HH', *csum(bytes(m[a + 4:a + BLOCK])))
    return bytes(m)


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ('list', 'check', 'export', 'delete', 'import') or \
            (a[0] in ('export',) and len(a) < 4) or (a[0] in ('delete', 'import') and len(a) < 3):
        print(__doc__); sys.exit(2)
    if a[0] == 'list':
        print('\n'.join(listing(a[1])))
    elif a[0] == 'check':
        bad = check_format(open(a[1], 'rb').read())
        print(f'cardtool check: {"PASS" if not bad else "FAIL: " + "; ".join(bad)}')
        sys.exit(1 if bad else 0)
    elif a[0] == 'export':
        export(a[1], int(a[2]), a[3])
    else:
        m = bytearray(open(a[1], 'rb').read())
        if check_format(bytes(m)):
            sys.exit('cardtool: the card is not valid - nothing changed (cardtool.py check)')
        try:
            what = (f'deleted {delete(m, int(a[2]))["name"]}' if a[0] == 'delete'
                    else f'imported into slot {import_gci(m, open(a[2], "rb").read())}')
        except ValueError as e:
            sys.exit(f'cardtool: {e}')
        bad = check_format(bytes(m))
        if bad:
            sys.exit('cardtool: the result would not be valid (' + '; '.join(bad) + ') - nothing written')
        open(a[1] + '.new', 'wb').write(bytes(m)); os.replace(a[1] + '.new', a[1])
        print(f'cardtool: {what}; {free_blocks(m)} blocks free')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
