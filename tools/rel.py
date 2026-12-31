#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --relocs env: -"""


















import os
import struct
import sys

R_NAMES = {0: 'NONE', 1: 'ADDR32', 2: 'ADDR24', 3: 'ADDR16', 4: 'ADDR16_LO', 5: 'ADDR16_HI', 6: 'ADDR16_HA',
           7: 'ADDR14', 8: 'ADDR14_BRTAKEN', 9: 'ADDR14_BRNTAKEN', 10: 'REL24', 11: 'REL14', 12: 'REL14_BRTAKEN',
           13: 'REL14_BRNTAKEN', 201: 'DOLPHIN_NOP', 202: 'DOLPHIN_SECTION', 203: 'DOLPHIN_END', 204: 'DOLPHIN_MRKREF'}
OS_MODULE_LIST = 0x800030C8


class RelError(Exception):
    pass


class Section:
    def __init__(self, idx, offset, size, exec_, data, bss=False):
        self.idx, self.offset, self.size, self.exec, self.data, self.bss = idx, offset, size, exec_, data, bss


class Rel:
    ""


    def __init__(self, data, name=''):
        self.raw = bytes(data)
        self.name = name
        d = self.raw
        if len(d) < 0x40:
            raise RelError('file too small for a REL header')
        (self.id, _nx, _pv, self.nsec, self.secoff, self.nameoff, self.namesize, self.version) = struct.unpack_from('>8I', d, 0)
        (self.bss_size, self.reloff, self.impoff, self.impsize) = struct.unpack_from('>4I', d, 0x20)
        (self.prolog_sec, self.epilog_sec, self.unres_sec, self.bss_sec) = struct.unpack_from('>4B', d, 0x30)
        (self.prolog, self.epilog, self.unresolved) = struct.unpack_from('>3I', d, 0x34)
        if self.version not in (1, 2, 3):
            raise RelError(f'unknown REL version {self.version}')
        if not (0 < self.nsec < 256) or self.secoff + 8 * self.nsec > len(d):
            raise RelError(f'bad section table ({self.nsec} sections at {self.secoff:#x})')
        self.align = self.bss_align = 0
        self.fix_size = 0
        if self.version >= 2:
            self.align, self.bss_align = struct.unpack_from('>2I', d, 0x40)
        if self.version >= 3:
            self.fix_size, = struct.unpack_from('>I', d, 0x48)
        self.sections = []
        for i in range(self.nsec):
            off, size = struct.unpack_from('>2I', d, self.secoff + 8 * i)
            ex = bool(off & 1)
            off &= ~1
            if off == 0 and size:
                self.sections.append(Section(i, 0, size, False, b'', bss=True))
            else:
                if off + size > len(d):
                    raise RelError(f'section {i} ({off:#x}+{size:#x}) outside the file')
                self.sections.append(Section(i, off, size, ex, d[off:off + size] if off else b''))
        self.imports = []
        if self.impoff + self.impsize > len(d):
            raise RelError('import table outside the file')
        for k in range(self.impsize // 8):
            mid, off = struct.unpack_from('>2I', d, self.impoff + 8 * k)
            self.imports.append((mid, off))
        self.relocs = []
        for mid, off in self.imports:
            sec, pos, p = None, 0, off
            while p + 8 <= len(d):
                delta, typ, s, add = struct.unpack_from('>HBBI', d, p)
                p += 8
                if typ == 203:
                    break
                if typ == 202:
                    sec, pos = s, 0
                    continue
                pos += delta
                if typ in (201, 204, 0):
                    continue
                if sec is None:
                    raise RelError(f'relocation before any SECTION entry (module {mid})')
                self.relocs.append((mid, sec, pos, typ, s, add))
            else:
                raise RelError(f'relocation list for module {mid} has no END')

    def exec_sections(self):
        return [s for s in self.sections if s.exec and s.size]

    def module_name(self):
        ""
        return self.name

    def summary(self):
        kinds = {}
        for r in self.relocs:
            kinds[(r[0] == 0 and 'DOL') or (r[0] == self.id and 'self') or 'other', R_NAMES.get(r[3], r[3])] = \
                kinds.get(((r[0] == 0 and 'DOL') or (r[0] == self.id and 'self') or 'other', R_NAMES.get(r[3], r[3])), 0) + 1
        return kinds



def apply(word_bytes, typ, value, pc):
    ""

    b = bytearray(word_bytes)
    def w32():
        return struct.unpack('>I', bytes(b[:4]))[0]
    if typ == 1:
        b[:4] = struct.pack('>I', value & 0xFFFFFFFF)
    elif typ == 2:
        b[:4] = struct.pack('>I', (w32() & 0xFC000003) | (value & 0x03FFFFFC))
    elif typ == 3 or typ == 4:
        b[:2] = struct.pack('>H', value & 0xFFFF)
    elif typ == 5:
        b[:2] = struct.pack('>H', (value >> 16) & 0xFFFF)
    elif typ == 6:
        b[:2] = struct.pack('>H', ((value + 0x8000) >> 16) & 0xFFFF)
    elif typ in (7, 8, 9):
        b[:4] = struct.pack('>I', (w32() & 0xFFFF0003) | (value & 0xFFFC))
    elif typ == 10:
        b[:4] = struct.pack('>I', (w32() & 0xFC000003) | ((value - pc) & 0x03FFFFFC))
    elif typ in (11, 12, 13):
        b[:4] = struct.pack('>I', (w32() & 0xFFFF0003) | ((value - pc) & 0xFFFC))
    else:
        raise RelError(f'relocation type {typ} not supported')
    return bytes(b)


def link(rel, base, bss, others=(), patch_code=True):
    ""


    img = bytearray(rel.raw)
    addr = {}
    for s in rel.sections:
        if s.bss:
            addr[s.idx] = bss
        elif s.offset:
            addr[s.idx] = base + s.offset
    known = {0: None, rel.id: addr}
    known.update(others)
    for mid, sec, pos, typ, tsec, add in rel.relocs:
        if mid not in known:
            continue
        s = rel.sections[sec]
        if s.bss or not s.offset:
            continue
        value = add if mid == 0 else known[mid][tsec] + add
        o = s.offset + pos
        img[o:o + 4] = apply(img[o:o + 4], typ, value, base + o)

    struct.pack_into('>I', img, 0x10, rel.secoff + base)
    for s in rel.sections:
        o = rel.secoff + 8 * s.idx
        if s.idx in addr:
            struct.pack_into('>I', img, o, addr[s.idx] | (1 if s.exec else 0))
    for k, (mid, off) in enumerate(rel.imports):
        struct.pack_into('>I', img, rel.impoff + 8 * k + 4, off + base)
    struct.pack_into('>I', img, 0x24, rel.reloff + base)
    struct.pack_into('>I', img, 0x28, rel.impoff + base)
    if rel.prolog_sec in addr:
        struct.pack_into('>I', img, 0x34, addr[rel.prolog_sec] + rel.prolog)
    if rel.epilog_sec in addr:
        struct.pack_into('>I', img, 0x38, addr[rel.epilog_sec] + rel.epilog)
    if rel.unres_sec in addr:
        struct.pack_into('>I', img, 0x3C, addr[rel.unres_sec] + rel.unresolved)
    return bytes(img), addr


def dol_code_targets(rel, in_code):
    ""



    out = set()
    for mid, _sec, _pos, typ, _ts, add in rel.relocs:
        if mid == 0 and typ in (1, 4, 5, 6, 10) and not add & 3 and in_code(add):
            out.add(add)
    return out


def module_code_targets(rels):
    ""



    by_id = {r.id: r for r in rels}
    out = {}
    for r in rels:
        for mid, _sec, _pos, typ, ts, add in r.relocs:
            if mid in (0, r.id) or mid not in by_id or typ not in (1, 4, 5, 6, 10) or add & 3:
                continue
            t = by_id[mid]
            if ts < len(t.sections) and t.sections[ts].exec and add < t.sections[ts].size:
                out.setdefault(mid, set()).add((ts, add))
    return out


def yaz0(d):
    ""
    if d[:4] != b'Yaz0':
        return d
    size = struct.unpack_from('>I', d, 4)[0]
    out = bytearray()
    p = 16
    while len(out) < size:
        code = d[p]; p += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if code & (0x80 >> bit):
                out.append(d[p]); p += 1
            else:
                b1, b2 = d[p], d[p + 1]; p += 2
                dist = ((b1 & 15) << 8 | b2) + 1
                n = b1 >> 4
                if n == 0:
                    n = d[p] + 0x12; p += 1
                else:
                    n += 2
                for _ in range(n):
                    out.append(out[-dist])
    return bytes(out)


ARC_SEP = ':'


def read_bytes(imp, path):
    ""
    if ARC_SEP in path and not os.path.exists(os.path.join(imp, path)):
        arc, member = path.split(ARC_SEP, 1)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import rarc
        for p, b in rarc.members(open(os.path.join(imp, arc), 'rb').read()):
            if p == member:
                return b
        raise RelError(f'{member} not found in {arc}')
    return yaz0(open(os.path.join(imp, path), 'rb').read())


CAPTURED = 'captured_rels'


def captured(gdir, have_ids=()):
    ""


    import hashlib
    out, d = [], os.path.join(gdir, CAPTURED)
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return out
    seen = set(have_ids)
    for n in names:
        if not (n.startswith('rel_') and n.endswith('.rel')):
            continue
        p = os.path.join(d, n)
        try:
            data = open(p, 'rb').read()
            r = Rel(data, n)
        except (RelError, OSError, IndexError, struct.error):
            continue
        if r.id in seen or not r.exec_sections():
            continue
        seen.add(r.id)
        out.append({'tag': f'rgame{r.id}', 'path': os.path.abspath(p), 'id': r.id, 'code': sum(x.size for x in r.exec_sections()),
                    'captured': hashlib.sha1(data).hexdigest()})
    return sorted(out, key=lambda x: x['id'])


def load(path):
    ""
    return Rel(yaz0(open(path, 'rb').read()), os.path.basename(path))


def canon_layout(rel, base):
    ""
    canon, a = {}, base
    for s in rel.sections:
        if s.size:
            a = (a + 31) & ~31
            canon[s.idx] = a
            a += s.size
    return canon, a


def canonical_image(rel, base):
    ""




    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import elfimg
    canon, end = canon_layout(rel, base)
    data = {s.idx: bytearray(s.data) for s in rel.sections if s.size and not s.bss}
    relocs = {}
    data_hi = set()
    for mid, sec, pos, typ, tsec, add in rel.relocs:
        s = rel.sections[sec]
        if sec not in data:
            continue
        buf, pc = data[sec], canon[sec] + pos
        own = mid == rel.id
        if typ in (10, 11, 12, 13):
            if own and rel.sections[tsec].exec:
                buf[pos:pos + 4] = apply(buf[pos:pos + 4], typ, canon[tsec] + add, pc)
            elif typ == 10:
                w = struct.unpack('>I', bytes(buf[pos:pos + 4]))[0]
                buf[pos:pos + 4] = struct.pack('>I', 0x60000000 if w & 1 else 0x4E800020)
        elif mid == 0:
            buf[pos:pos + 4] = apply(buf[pos:pos + 4], typ, add, pc)
        elif own:
            buf[pos:pos + 4] = apply(buf[pos:pos + 4], typ, canon.get(tsec, 0) + add, pc)
        if s.exec:
            relocs[pc & ~3] = (mid, typ, tsec, add)
            if own and typ in (4, 5, 6) and tsec < len(rel.sections) and not rel.sections[tsec].exec:
                data_hi.add(pc & ~3)
    img = elfimg.Image.__new__(elfimg.Image)
    img.path = rel.name
    img.sections = []
    for s in rel.sections:
        if s.size:
            img.sections.append(elfimg.Section(f'rel{s.idx}', canon[s.idx], bytes(data.get(s.idx, b'')), s.size,
                                               s.exec, nobits=s.bss))
    img.sections.sort(key=lambda x: x.addr)
    eps = [canon[sec] + off for sec, off in ((rel.prolog_sec, rel.prolog), (rel.epilog_sec, rel.epilog),
                                              (rel.unres_sec, rel.unresolved)) if sec in canon and rel.sections[sec].exec]
    img.entry = eps[0] if eps else min(canon[x.idx] for x in rel.exec_sections())
    img.extra_starts = set(eps)
    img.data_addr_insns = data_hi
    return img, relocs, canon


def scan(folder):
    out = []
    for root, _, files in os.walk(folder):
        for f in sorted(files):
            if f.lower().endswith('.rel'):
                p = os.path.join(root, f)
                try:
                    out.append((p, load(p), None))
                except RelError as e:
                    out.append((p, None, str(e)))
    return out


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ('info', 'scan'):
        print(__doc__)
        sys.exit(2)
    if a[0] == 'info':
        r = load(a[1])
        print(f'{a[1]}: REL v{r.version} id {r.id}, {r.nsec} sections, bss {r.bss_size:#x}, '
              f'prolog {r.prolog_sec}:{r.prolog:#x} epilog {r.epilog_sec}:{r.epilog:#x} unresolved {r.unres_sec}:{r.unresolved:#x}')
        for s in r.sections:
            if s.size:
                print(f'  section {s.idx:2}: {"bss " if s.bss else "code" if s.exec else "data"} offset {s.offset:#8x} size {s.size:#8x}')
        print(f'  imports: {", ".join(str(m) for m, _ in r.imports)}; {len(r.relocs)} relocations')
        for (who, t), n in sorted(r.summary().items()):
            print(f'    {who:5} {t:12} {n}')
        if '--relocs' in a:
            for x in r.relocs:
                print(f'    module {x[0]} sec {x[1]} +{x[2]:#x} {R_NAMES.get(x[3], x[3])} -> sec {x[4]} + {x[5]:#x}')
    else:
        for p, r, err in scan(a[1]):
            rp = os.path.relpath(p, a[1])
            if err:
                print(f'{rp}: NOT A REL ({err})')
            else:
                code = sum(s.size for s in r.exec_sections())
                print(f'{rp}: id {r.id} v{r.version} code {code:#x} bss {r.bss_size:#x} imports {[m for m, _ in r.imports]} '
                      f'{len(r.relocs)} relocations')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
