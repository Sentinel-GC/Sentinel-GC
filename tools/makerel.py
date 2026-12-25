#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dol --id --other --version env: -"""









import struct
import sys

R_PPC = {1: 'ADDR32', 2: 'ADDR24', 3: 'ADDR16', 4: 'ADDR16_LO', 5: 'ADDR16_HI', 6: 'ADDR16_HA', 10: 'REL24', 11: 'REL14'}


class Elf:
    def __init__(self, path):
        d = open(path, 'rb').read()
        if d[:4] != b'\x7fELF' or d[4] != 1 or d[5] != 2:
            raise SystemExit(f'{path}: not a 32-bit big-endian ELF')
        if struct.unpack_from('>H', d, 0x10)[0] != 1:
            raise SystemExit(f'{path}: not a relocatable object (link with ld -r, not a final link)')
        shoff, = struct.unpack_from('>I', d, 0x20)
        shnum, shstrndx = struct.unpack_from('>HH', d, 0x30)
        self.sh = [struct.unpack_from('>10I', d, shoff + 40 * i) for i in range(shnum)]
        names = self.sh[shstrndx]
        def nm(o, tab):
            return d[tab[4] + o: d.index(b'\0', tab[4] + o)].decode()
        self.names = [nm(s[0], names) for s in self.sh]
        self.data = d
        self.syms = []
        for i, s in enumerate(self.sh):
            if s[1] == 2:
                strtab = self.sh[s[6]]
                for k in range(s[5] // 16):
                    n, val, size, info, other, shndx = struct.unpack_from('>IIIBBH', d, s[4] + 16 * k)
                    self.syms.append((nm(n, strtab) if n else '', val, size, info, shndx))
        self.relas = []
        for i, s in enumerate(self.sh):
            if s[1] == 4:
                for k in range(s[5] // 12):
                    off, info, add = struct.unpack_from('>IIi', d, s[4] + 12 * k)
                    self.relas.append((s[7], off, info & 0xFF, info >> 8, add))
            elif s[1] == 9:
                raise SystemExit('REL (not RELA) relocation sections are not supported')

    def alloc(self, i):
        return bool(self.sh[i][2] & 2) and self.sh[i][5] > 0

    def defined(self):
        ""
        return {n: (shndx, v) for n, v, size, info, shndx in self.syms
                if n and shndx not in (0, 0xFFF1, 0xFFF2) and (info >> 4) in (1, 2)}


def apply(buf, off, typ, value, pc):
    sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
    from rel import apply as rel_apply
    buf[off:off + 4] = rel_apply(buf[off:off + 4], typ, value, pc)


def main():
    a = sys.argv[1:]
    if len(a) < 2 or '--id' not in a:
        print(__doc__)
        sys.exit(2)
    src, out = a[0], a[1]
    mid = int(a[a.index('--id') + 1], 0)
    version = int(a[a.index('--version') + 1]) if '--version' in a else 3
    dol = {}
    if '--dol' in a:
        for line in open(a[a.index('--dol') + 1]):
            p = line.split()
            if len(p) >= 2 and not line.startswith('#'):
                dol[p[0]] = int(p[1], 16)
    others = {}
    for i, x in enumerate(a):
        if x == '--other':
            path, oid = a[i + 1].rsplit(':', 1)
            for n, (sec, v) in Elf(path).defined().items():
                others[n] = (int(oid, 0), sec, v)
    e = Elf(src)
    nsec = len(e.sh)
    secs = []
    for i, s in enumerate(e.sh):
        if not e.alloc(i):
            secs.append(None)
            continue
        typ, flags, size, align = s[1], s[2], s[5], max(4, s[8])
        if typ == 8:
            secs.append({'bss': True, 'size': size, 'align': align, 'exec': False})
        else:
            secs.append({'bss': False, 'size': size, 'align': align, 'exec': bool(flags & 4),
                         'data': bytearray(e.data[s[4]: s[4] + size])})
    hdr = 0x4C if version >= 3 else 0x48 if version == 2 else 0x40
    secoff = hdr
    pos = secoff + 8 * nsec
    for s in secs:
        if s and not s['bss']:
            pos = (pos + s['align'] - 1) & ~(s['align'] - 1)
            s['off'] = pos
            pos += s['size']
    own = e.defined()
    lists = {}
    for tsec_rela, off, typ, si, add in e.relas:
        if not e.alloc(tsec_rela) or typ == 0:
            continue
        if typ not in R_PPC:
            raise SystemExit(f'unsupported relocation type {typ} at section {e.names[tsec_rela]}+{off:#x} '
                             f'(compile with -fno-pic, no small data)')
        name, val, size, info, shndx = e.syms[si]
        if shndx not in (0, 0xFFF1, 0xFFF2):
            target = (mid, shndx, (val + add) & 0xFFFFFFFF)
        elif name in dol:
            target = (0, 0, (dol[name] + add) & 0xFFFFFFFF)
        elif name in others:
            o = others[name]
            target = (o[0], o[1], (o[2] + add) & 0xFFFFFFFF)
        else:
            raise SystemExit(f'undefined symbol {name!r} (not in --dol or any --other module)')
        if typ == 10 and target[0] == mid and target[1] == tsec_rela:
            apply(secs[tsec_rela]['data'], off, 10, target[2], off)
            continue
        lists.setdefault(target[0], []).append((tsec_rela, off, typ, target[1], target[2]))

    order = sorted(m for m in lists if m not in (0, mid)) + [m for m in (mid, 0) if m in lists]
    impoff = (pos + 3) & ~3
    reloff = impoff + 8 * len(order)
    rel = bytearray()
    imps = []
    for m in order:
        imps.append((m, reloff + len(rel)))
        cur, at = None, 0
        for sec, off, typ, tsec, add in sorted(lists[m]):
            if sec != cur:
                rel += struct.pack('>HBBI', 0, 202, sec, 0)
                cur, at = sec, 0
            delta = off - at
            while delta > 0xFFFF:
                rel += struct.pack('>HBBI', 0xFFFF, 201, 0, 0)
                delta -= 0xFFFF
            rel += struct.pack('>HBBI', delta, typ, tsec, add)
            at = off
        rel += struct.pack('>HBBI', 0, 203, 0, 0)
    img = bytearray(reloff + len(rel))
    for s in secs:
        if s and not s['bss']:
            img[s['off']: s['off'] + s['size']] = s['data']
    for i, s in enumerate(secs):
        if s:
            struct.pack_into('>II', img, secoff + 8 * i, (0 if s['bss'] else s['off'] | (1 if s['exec'] else 0)), s['size'])
    for k, (m, o) in enumerate(imps):
        struct.pack_into('>II', img, impoff + 8 * k, m, o)
    img[reloff:] = rel
    def ep(name):
        return own.get(name, (0, 0))
    bss_total = sum(s['size'] for s in secs if s and s['bss'])
    struct.pack_into('>8I', img, 0, mid, 0, 0, nsec, secoff, 0, 0, version)
    struct.pack_into('>4I', img, 0x20, bss_total, reloff, impoff, 8 * len(order))
    pro, epi, unr = ep('_prolog'), ep('_epilog'), ep('_unresolved')
    struct.pack_into('>4B3I', img, 0x30, pro[0], epi[0], unr[0], 0, pro[1], epi[1], unr[1])
    if version >= 2:
        struct.pack_into('>2I', img, 0x40, max([s['align'] for s in secs if s and not s['bss']] or [4]),
                         max([s['align'] for s in secs if s and s['bss']] or [4]))
    if version >= 3:
        struct.pack_into('>I', img, 0x48, impoff)
    open(out, 'wb').write(img)
    n = sum(len(v) for v in lists.values())
    print(f'makerel: {out}: id {mid}, {nsec} sections, {n} relocations (imports {order}), {len(img)} bytes')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
