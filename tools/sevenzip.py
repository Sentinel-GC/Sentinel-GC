#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --selftest env: -"""









import lzma
import os
import re
import struct
import sys
import zlib

SIG = b"7z\xbc\xaf\x27\x1c"


class Unsupported(Exception):
    ""


class Volumes:
    ""
    def __init__(self, path):
        m = re.match(r'^(.*)\.0*1$', path)
        if m:
            base, parts, i = m.group(1), [], 1
            while True:
                cand = [f'{base}.{i:03d}', f'{base}.{i}']
                p = next((c for c in cand if os.path.exists(c)), None)
                if not p:
                    break
                parts.append(p); i += 1
        else:
            parts = [path]
        self.parts = parts
        self.sizes = [os.path.getsize(p) for p in parts]
        self.size = sum(self.sizes)
        self.files = [None] * len(parts)

    def read(self, off, n):
        out, i, start = [], 0, 0
        while i < len(self.parts) and n > 0:
            end = start + self.sizes[i]
            if off < end:
                if not self.files[i]:
                    self.files[i] = open(self.parts[i], 'rb')
                f = self.files[i]
                f.seek(off - start)
                k = min(n, end - off)
                b = f.read(k)
                out.append(b); off += len(b); n -= len(b)
                if len(b) < k:
                    break
            start = end; i += 1
        return b''.join(out)

    def close(self):
        for f in self.files:
            if f:
                f.close()


class Buf:
    def __init__(self, b):
        self.b, self.p = b, 0

    def byte(self):
        v = self.b[self.p]; self.p += 1; return v

    def num(self):
        first = self.byte(); mask, val = 0x80, 0
        for i in range(8):
            if not first & mask:
                hi = first & (mask - 1)
                return val | (hi << (8 * i))
            val |= self.byte() << (8 * i)
            mask >>= 1
        return val

    def u32(self):
        v = struct.unpack_from('<I', self.b, self.p)[0]; self.p += 4; return v

    def u64(self):
        v = struct.unpack_from('<Q', self.b, self.p)[0]; self.p += 8; return v

    def take(self, n):
        v = self.b[self.p:self.p + n]; self.p += n; return v


def bits(buf, n):
    out, mask, cur = [], 0, 0
    for _ in range(n):
        if mask == 0:
            cur, mask = buf.byte(), 0x80
        out.append(bool(cur & mask)); mask >>= 1
    return out


def defined_bits(buf, n):
    return [True] * n if buf.byte() else bits(buf, n)


def read_digests(buf, n):
    d = defined_bits(buf, n)
    return [buf.u32() if x else None for x in d]


def read_pack_info(buf):
    pos, n = buf.num(), buf.num()
    sizes = []
    while True:
        t = buf.byte()
        if t == 0x00:
            break
        if t == 0x09:
            sizes = [buf.num() for _ in range(n)]
        elif t == 0x0A:
            read_digests(buf, n)
        else:
            raise Unsupported(f'pack info property {t}')
    return pos, sizes


def read_folder(buf):
    coders, n_in, n_out = [], 0, 0
    for _ in range(buf.num()):
        f = buf.byte()
        if f & 0x80:
            raise Unsupported('alternative coder methods')
        cid = buf.take(f & 0x0F)
        ci, co = (buf.num(), buf.num()) if f & 0x10 else (1, 1)
        props = buf.take(buf.num()) if f & 0x20 else b''
        coders.append({'id': cid, 'in': ci, 'out': co, 'props': props})
        n_in += ci; n_out += co
    binds = [(buf.num(), buf.num()) for _ in range(n_out - 1)]
    n_packed = n_in - len(binds)
    packed = [buf.num() for _ in range(n_packed)] if n_packed > 1 else [next((i for i in range(n_in) if i not in [b[0] for b in binds]), 0)]
    return {'coders': coders, 'binds': binds, 'packed': packed, 'n_out': n_out}


def read_unpack_info(buf):
    if buf.byte() != 0x0B:
        raise Unsupported('unpack info without folders')
    nf = buf.num()
    if buf.byte():
        raise Unsupported('external folder data')
    folders = [read_folder(buf) for _ in range(nf)]
    if buf.byte() != 0x0C:
        raise Unsupported('unpack sizes missing')
    for f in folders:
        f['sizes'] = [buf.num() for _ in range(f['n_out'])]
    while True:
        t = buf.byte()
        if t == 0x00:
            break
        if t == 0x0A:
            for f, c in zip(folders, read_digests(buf, nf)):
                f['crc'] = c
        else:
            raise Unsupported(f'unpack info property {t}')
    return folders


def folder_size(f):
    ""
    used = {b[1] for b in f['binds']}
    for i in range(f['n_out']):
        if i not in used:
            return f['sizes'][i]
    return f['sizes'][-1]


def read_substreams(buf, folders):
    nums = [1] * len(folders)
    t = buf.byte()
    if t == 0x0D:
        nums = [buf.num() for _ in folders]; t = buf.byte()
    sizes = []
    if t == 0x09:
        for f, k in zip(folders, nums):
            if k == 0:
                continue
            s = [buf.num() for _ in range(k - 1)]
            sizes.append(s + [folder_size(f) - sum(s)])
        t = buf.byte()
    else:
        sizes = [[folder_size(f)] for f, k in zip(folders, nums) if k == 1] if all(k <= 1 for k in nums) else None
        if sizes is None:
            raise Unsupported('substream sizes missing')
    while t != 0x00:
        if t == 0x0A:
            nd = sum(k for f, k in zip(folders, nums) if not (k == 1 and f.get('crc') is not None))
            read_digests(buf, nd)
        else:
            raise Unsupported(f'substream property {t}')
        t = buf.byte()
    return nums, sizes


def read_streams_info(buf):
    info = {'pack_pos': 0, 'pack_sizes': [], 'folders': [], 'nums': None, 'sizes': None}
    while True:
        t = buf.byte()
        if t == 0x00:
            break
        if t == 0x06:
            info['pack_pos'], info['pack_sizes'] = read_pack_info(buf)
        elif t == 0x07:
            info['folders'] = read_unpack_info(buf)
        elif t == 0x08:
            info['nums'], info['sizes'] = read_substreams(buf, info['folders'])
        else:
            raise Unsupported(f'streams info property {t}')
    if info['nums'] is None:
        info['nums'] = [1] * len(info['folders'])
        info['sizes'] = [[folder_size(f)] for f in info['folders']]
    return info


def read_files_info(buf):
    n = buf.num()
    files = [{'name': '', 'empty': False, 'is_dir': False} for _ in range(n)]
    empty, empty_file = [False] * n, None
    while True:
        t = buf.byte()
        if t == 0x00:
            break
        size = buf.num()
        end = buf.p + size
        if t == 0x0E:
            empty = bits(buf, n)
        elif t == 0x0F:
            empty_file = bits(buf, sum(empty))
        elif t == 0x11:
            if buf.byte():
                raise Unsupported('external names')
            raw = buf.b[buf.p:end].decode('utf-16-le')
            for f, nm in zip(files, raw.split('\x00')):
                f['name'] = nm.replace('\\', '/')
        buf.p = end
    k = 0
    for i, f in enumerate(files):
        f['empty'] = empty[i]
        if empty[i]:
            f['is_dir'] = not (empty_file[k] if empty_file else False); k += 1
    return files


class Folder7z:
    ""
    def __init__(self, vol, start, size, f):
        self.vol, self.pos, self.end = vol, start, start + size
        cs = f['coders']
        if any(c['in'] != 1 or c['out'] != 1 for c in cs) or len(f['packed']) != 1:
            raise Unsupported('a coder with several streams (BCJ2)')
        order, filters = [], []
        i = 0
        seen = set()
        while True:
            order.append(i); seen.add(i)
            nxt = next((b[1] for b in f['binds'] if b[0] == i), None)
            if nxt is None or nxt in seen:
                break
            i = nxt
        for ci in reversed(order):
            c = cs[ci]; cid, p = c['id'], c['props']
            if cid == b'\x21':
                d = p[0]
                dict_size = 0xFFFFFFFF if d >= 40 else (2 | (d & 1)) << (d // 2 + 11)
                filters.append({'id': lzma.FILTER_LZMA2, 'dict_size': dict_size})
            elif cid == b'\x03\x01\x01':
                b0 = p[0]
                filters.append({'id': lzma.FILTER_LZMA1, 'lc': b0 % 9, 'lp': (b0 // 9) % 5, 'pb': b0 // 45,
                                'dict_size': struct.unpack('<I', p[1:5])[0]})
            elif cid == b'\x03\x03\x01\x03':
                filters.append({'id': lzma.FILTER_X86})
            elif cid == b'\x03':
                filters.append({'id': lzma.FILTER_DELTA, 'dist': (p[0] + 1) if p else 1})
            elif cid == b'\x00':
                pass
            else:
                raise Unsupported(f'compression method {cid.hex()} (PPMd / BZip2 / Deflate / AES ...)')
        filters.reverse()
        if filters and filters[-1]['id'] not in (lzma.FILTER_LZMA1, lzma.FILTER_LZMA2):
            raise Unsupported('a filter without LZMA')
        self.dec = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=filters) if filters else None
        self.pending = b''

    def read(self, n):
        out = []
        while n > 0:
            if self.dec is None:
                b = self.vol.read(self.pos, min(n, self.end - self.pos)); self.pos += len(b)
                if not b:
                    break
                out.append(b); n -= len(b); continue
            if self.dec.needs_input:
                chunk = self.vol.read(self.pos, min(1 << 20, self.end - self.pos)); self.pos += len(chunk)
            else:
                chunk = b''
            if not chunk and self.dec.needs_input:
                break
            b = self.dec.decompress(chunk, max_length=n)
            if not b and not chunk:
                break
            out.append(b); n -= len(b)
        return b''.join(out)


class Archive:
    def __init__(self, path, base=0):
        self.vol = path if isinstance(path, Volumes) else Volumes(path)
        self.base = base
        h = self.vol.read(base, 32)
        if h[:6] != SIG:
            raise ValueError(f'{os.path.basename(self.vol.parts[0])} is not a 7z archive')
        nh_off, nh_size, nh_crc = struct.unpack('<QQI', h[12:32])
        self.end = base + 32 + nh_off + nh_size
        raw = self.vol.read(base + 32 + nh_off, nh_size)
        if len(raw) != nh_size:
            raise ValueError('the archive is cut short (a volume missing?)')
        if zlib.crc32(raw) & 0xFFFFFFFF != nh_crc:
            raise ValueError('the archive header is damaged (CRC)')
        buf = Buf(raw)
        t = buf.byte()
        while t == 0x17:
            si = read_streams_info(buf)
            data = self.unpack_folder(si, 0, folder_size(si['folders'][0]))
            buf = Buf(data); t = buf.byte()
        if t != 0x01:
            raise Unsupported(f'header type {t}')
        self.si, self.files = {'folders': [], 'nums': [], 'sizes': [], 'pack_pos': 0, 'pack_sizes': []}, []
        while True:
            t = buf.byte()
            if t == 0x00:
                break
            if t == 0x02 or t == 0x03:
                raise Unsupported('archive properties / additional streams')
            if t == 0x04:
                self.si = read_streams_info(buf)
            elif t == 0x05:
                self.files = read_files_info(buf)
            else:
                raise Unsupported(f'header property {t}')

    def folder_start(self, si, fi):
        pos = self.base + 32 + si['pack_pos']
        k = 0
        for j in range(fi):
            k += len(si['folders'][j]['packed'])
        return pos + sum(si['pack_sizes'][:k]), si['pack_sizes'][k]

    def unpack_folder(self, si, fi, size):
        start, psize = self.folder_start(si, fi)
        return Folder7z(self.vol, start, psize, si['folders'][fi]).read(size)

    def entries(self):
        ""
        out, sizes = [], [s for ss in self.si['sizes'] for s in ss]
        k = 0
        for f in self.files:
            if f['empty']:
                out.append((f['name'], 0, f['is_dir']))
            else:
                out.append((f['name'], sizes[k] if k < len(sizes) else 0, False)); k += 1
        return out

    def extract(self, dest, progress=None):
        dest = os.path.abspath(dest)
        streams = iter([f for f in self.files if not f['empty']])
        n_done = 0
        for fi, (k, ss) in enumerate(zip(self.si['nums'], self.si['sizes'])):
            if k == 0:
                continue
            start, psize = self.folder_start(self.si, fi)
            dec = Folder7z(self.vol, start, psize, self.si['folders'][fi])
            for size in ss:
                f = next(streams)
                p = os.path.abspath(os.path.join(dest, f['name']))
                if not p.startswith(dest + os.sep):
                    raise ValueError(f'unsafe name in the archive: {f["name"]}')
                os.makedirs(os.path.dirname(p), exist_ok=True)
                left = size
                with open(p, 'wb') as o:
                    while left > 0:
                        b = dec.read(min(left, 1 << 22))
                        if not b:
                            raise ValueError(f'{f["name"]}: data ends early (damaged archive or a volume missing)')
                        o.write(b); left -= len(b)
                n_done += 1
                if progress:
                    progress(n_done)
        for f in self.files:
            if f['empty']:
                p = os.path.join(dest, f['name'])
                if f['is_dir']:
                    os.makedirs(p, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').close()
        return n_done


def archives(path):
    ""

    vol = Volumes(path)
    base, out = 0, []
    while base + 32 <= vol.size and vol.read(base, 6) == SIG:
        a = Archive(vol, base)
        out.append(a)
        if a.end <= base:
            break
        base = a.end
    return out


def extract_all(path, dest, progress=None):
    ""
    arcs = archives(path)
    if not arcs:
        raise ValueError(f'{os.path.basename(path)} is not a 7z archive')
    try:
        return sum(a.extract(dest, progress) for a in arcs)
    finally:
        arcs[0].vol.close()




def _num(v):
    for n in range(9):
        if v < (1 << (7 * (n + 1))) or n == 8:
            break
    if n == 0:
        return bytes([v])
    if n == 8:
        return b'\xff' + struct.pack('<Q', v)
    first = (0xFF << (8 - n)) & 0xFF | (v >> (8 * n))
    return bytes([first]) + (v & ((1 << (8 * n)) - 1)).to_bytes(n, 'little')


def _bits(flags):
    out, cur, k = bytearray(), 0, 0
    for f in flags:
        cur = cur << 1 | int(f); k += 1
        if k == 8:
            out.append(cur); cur, k = 0, 0
    if k:
        out.append(cur << (8 - k))
    return bytes(out)


def write_test_archive(path, files, method='lzma2', volume=None):
    ""
    data = b''.join(b for _, b in files if b is not None)
    if method == 'lzma2':
        packed = lzma.compress(data, format=lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA2, 'preset': 1}])
        coders = b'\x01' + b'\x21\x21' + _num(1) + b'\x10'
        nout, sizes = 1, [len(data)]
    elif method == 'lzma_bcj':
        filt = [{'id': lzma.FILTER_X86}, {'id': lzma.FILTER_LZMA1, 'preset': 1, 'dict_size': 1 << 20, 'lc': 3, 'lp': 0, 'pb': 2}]
        packed = lzma.compress(data, format=lzma.FORMAT_RAW, filters=filt)
        props = bytes([(2 * 5 + 0) * 9 + 3]) + struct.pack('<I', 1 << 20)
        coders = (b'\x02' + b'\x04\x03\x03\x01\x03'
                  + b'\x23\x03\x01\x01' + _num(5) + props)
        nout, sizes = 2, [len(data), len(data)]
    else:
        packed, coders, nout, sizes = data, b'\x01\x01\x00', 1, [len(data)]
    folder = coders + (b''.join(_num(x) for x in (0, 1)) if nout == 2 else b'')
    streams = (b'\x06' + _num(0) + _num(1) + b'\x09' + _num(len(packed)) + b'\x00'
               + b'\x07\x0b' + _num(1) + b'\x00' + folder + b'\x0c' + b''.join(_num(s) for s in sizes) + b'\x00'
               + b'\x08\x0d' + _num(sum(1 for _, b in files if b is not None)) + b'\x09'
               + b''.join(_num(len(b)) for _, b in [f for f in files if f[1] is not None][:-1]) + b'\x00')
    names = b''.join(n.encode('utf-16-le') + b'\x00\x00' for n, _ in files)
    finfo = _num(len(files))
    if any(b is None for _, b in files):
        e = _bits([b is None for _, b in files])
        finfo += b'\x0e' + _num(len(e)) + e
    finfo += b'\x11' + _num(len(names) + 1) + b'\x00' + names + b'\x00'
    header = b'\x01' + b'\x04' + streams + b'\x00' + b'\x05' + finfo + b'\x00'
    hp = lzma.compress(header, format=lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'preset': 1, 'dict_size': 1 << 16}])
    hprops = bytes([(2 * 5 + 0) * 9 + 3]) + struct.pack('<I', 1 << 16)
    enc = (b'\x17' + b'\x06' + _num(len(packed)) + _num(1) + b'\x09' + _num(len(hp)) + b'\x00'
           + b'\x07\x0b' + _num(1) + b'\x00' + b'\x01\x23\x03\x01\x01' + _num(5) + hprops + b'\x0c' + _num(len(header)) + b'\x00\x00')
    body = packed + hp
    nh = enc
    start = struct.pack('<QQI', len(body), len(nh), zlib.crc32(nh) & 0xFFFFFFFF)
    blob = SIG + b'\x00\x04' + struct.pack('<I', zlib.crc32(start) & 0xFFFFFFFF) + start + body + nh
    if volume:
        for i in range(0, len(blob), volume):
            open(f'{path}.{i // volume + 1:03d}', 'wb').write(blob[i:i + volume])
        return f'{path}.001'
    open(path, 'wb').write(blob)
    return path


def selftest():
    import tempfile
    import shutil
    d = tempfile.mkdtemp(prefix='sevenzip_')
    bad = 0
    files = [('GO7E69', None), ('GO7E69/tex1_64x64_0123456789abcdef_6.png', os.urandom(3000)),
             ('GO7E69/sub/tex1_32x32_fedcba9876543210_5.dds', b'DDS ' + bytes(range(256)) * 40), ('readme.txt', b'hello')]
    for m, vol in (('lzma2', None), ('lzma_bcj', None), ('copy', None), ('lzma2', 4000)):
        p = write_test_archive(os.path.join(d, f't_{m}_{vol}.7z'), files, m, vol)
        out = os.path.join(d, f'o_{m}_{vol}')
        try:
            n = extract_all(p, out)
            ok = n == 3 and all(open(os.path.join(out, nm), 'rb').read() == b for nm, b in files if b is not None) \
                and os.path.isdir(os.path.join(out, 'GO7E69'))
        except Exception as e:
            print(f'  {m} {vol}: {e}'); ok = False
        bad += not ok
        print(f'  {m}{" split " + str(vol) if vol else ""}: {"ok" if ok else "WRONG"}')

    p1 = write_test_archive(os.path.join(d, 'main.7z'), files[:2], 'copy')
    p2 = write_test_archive(os.path.join(d, 'addon.7z'), [('GO7E69/tex1_8x8_00000000000000aa_6.png', b'addon')], 'lzma2')
    blob = open(p1, 'rb').read()
    for i in range(0, len(blob), 1000):
        open(os.path.join(d, f'set.7z.{i // 1000 + 1:03d}'), 'wb').write(blob[i:i + 1000])
    import shutil as _sh
    _sh.copy(p2, os.path.join(d, f'set.7z.{(len(blob) + 999) // 1000 + 1:03d}'))
    out = os.path.join(d, 'o_set')
    try:
        ok = extract_all(os.path.join(d, 'set.7z.001'), out) == 2 and open(os.path.join(out, 'GO7E69/tex1_8x8_00000000000000aa_6.png'), 'rb').read() == b'addon'
    except Exception as e:
        print(f'  add-on volume: {e}'); ok = False
    bad += not ok
    print(f'  add-on archive as the last volume: {"ok" if ok else "WRONG"}')
    shutil.rmtree(d, ignore_errors=True)
    print(f'sevenzip selftest: {"FAIL" if bad else "PASS"} ({bad} wrong of 5)')
    return 1 if bad else 0


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == '--selftest':
        return selftest()
    if a[0] == 'list' and len(a) > 1:
        for arc in archives(a[1]):
            for n, s, isdir in arc.entries():
                print(f'{"<dir>" if isdir else s:>10} {n}')
        return 0
    if a[0] == 'x' and len(a) > 2:
        print(f'{extract_all(a[1], a[2])} files')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
