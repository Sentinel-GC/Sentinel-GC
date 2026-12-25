"""Part of Sentinel GC (see README.md). usage: options:  env: -"""
import struct


class Section:
    def __init__(self, name, addr, data, size, exec_, nobits=False):
        self.name, self.addr, self.data, self.size = name, addr, data, size
        self.exec = exec_
        self.nobits = nobits

    @property
    def end(self):
        return self.addr + self.size


class Image:
    def __init__(self, path, embedded_dol=None):
        ""


        self.path = path
        self.sections = []
        raw = open(path, 'rb').read()
        if raw[:4] == b'\x7fELF':
            self._load_elf(raw)
        else:
            self._load_dol(raw)
        self.remapped = []
        for idx in (embedded_dol or []):
            name = ('text%d' % int(idx)) if int(idx) < 7 else ('data%d' % (int(idx) - 7))
            for sec in [x for x in self.sections if x.name == name]:
                self.sections.remove(sec)
                self._load_dol(sec.data, prefix=f'{name}.', embedded=sec)
        self.sections.sort(key=lambda s: s.addr)

    def _load_elf(self, d):
        self.entry, = struct.unpack('>I', d[0x18:0x1c])
        shoff, = struct.unpack('>I', d[0x20:0x24])
        shnum, shstrndx = struct.unpack('>HH', d[0x30:0x34])
        secs = [struct.unpack('>10I', d[shoff + i * 40: shoff + i * 40 + 40]) for i in range(shnum)]
        st = secs[shstrndx]
        names = d[st[4]: st[4] + st[5]]
        for s in secs:
            name = names[s[0]: names.index(b'\0', s[0])].decode()
            typ, flags, addr, off, size = s[1], s[2], s[3], s[4], s[5]
            if not (flags & 2) or size == 0:
                continue
            if typ == 8:
                self.sections.append(Section(name, addr, b'', size, False, nobits=True))
            else:
                self.sections.append(Section(name, addr, d[off: off + size], size, bool(flags & 4)))

    def _load_dol(self, d, prefix='', embedded=None):
        h = struct.unpack('>18I18I18I', d[:0xD8])
        for i in range(18):
            off, addr, sz = h[i], h[18 + i], h[36 + i]
            if sz:
                sec = Section(prefix + (('text%d' % i) if i < 7 else ('data%d' % (i - 7))), addr, d[off: off + sz], sz, i < 7)
                if embedded is not None:
                    sec.load_addr = embedded.addr + off
                    if i < 7:
                        self.remapped.append(sec)
                self.sections.append(sec)
        bss_addr, bss_size, entry = struct.unpack('>III', d[0xD8:0xE4])
        self.sections.append(Section(prefix + 'bss', bss_addr, b'', bss_size, False, nobits=True))
        if embedded is None:
            self.entry = entry

    def section_at(self, addr):
        for s in self.sections:
            if s.addr <= addr < s.end:
                return s
        return None

    def is_exec(self, addr):
        s = self.section_at(addr)
        return s is not None and s.exec

    def read32(self, addr):
        s = self.section_at(addr)
        if s is None or s.nobits or addr + 4 > s.end:
            return None
        o = addr - s.addr
        return struct.unpack('>I', s.data[o:o + 4])[0]

    def exec_sections(self):
        return [s for s in self.sections if s.exec]

    def data_sections(self):
        return [s for s in self.sections if not s.exec and not s.nobits]


if __name__ == '__main__':
    import sys as _sys
    print(__doc__ + '\n(library - not run by hand; see 16_TOOL_REFERENCE.md)')
    _sys.exit(0)
