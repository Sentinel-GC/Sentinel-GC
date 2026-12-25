#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""















import glob
import os
import struct
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
SRC = os.path.join(TOOLS, 'sparring')
OUT = os.path.join(ROOT, 'build', 'sparring')
CFLAGS = ['-target', 'powerpc-unknown-eabi', '-mcpu=750', '-O2', '-ffreestanding', '-fno-builtin', '-nostdlib',
          '-fno-exceptions', '-fno-asynchronous-unwind-tables', '-Wall', '-Wno-unused-function']


def tests():
    return sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(SRC, 'sp[0-9][0-9]_*.c')))


def elf_sections(path):
    ""
    b = open(path, 'rb').read()
    if b[:4] != b'\x7fELF' or b[4] != 1 or b[5] != 2:
        raise ValueError(f'{path}: not a 32-bit big-endian ELF')
    entry = struct.unpack_from('>I', b, 24)[0]
    shoff, = struct.unpack_from('>I', b, 32)
    shentsize, shnum, shstrndx = struct.unpack_from('>HHH', b, 46)
    hdrs = [struct.unpack_from('>IIIIIIIIII', b, shoff + i * shentsize) for i in range(shnum)]
    strtab = hdrs[shstrndx]
    name = lambda off: b[strtab[4] + off:b.index(b'\0', strtab[4] + off)].decode()
    out = []
    for h in hdrs:
        nm, typ, flags, addr, off, size = name(h[0]), h[1], h[2], h[3], h[4], h[5]
        if not (flags & 2) or size == 0:
            continue
        out.append((nm, addr, None if typ == 8 else b[off:off + size], size, flags))
    return entry, out


def make_dol(elf, dol):
    ""
    entry, secs = elf_sections(elf)
    text = [(a, d) for n, a, d, s, f in secs if d is not None and f & 4]
    data = [(a, d) for n, a, d, s, f in secs if d is not None and not f & 4]
    bss = [(a, s) for n, a, d, s, f in secs if d is None]
    if len(text) > 7 or len(data) > 11:
        raise ValueError('too many sections for a DOL')
    h = bytearray(0x100)
    pos, body = 0x100, bytearray()
    for i, (a, d) in enumerate(text):
        d = d + b'\0' * (-len(d) % 32)
        struct.pack_into('>I', h, 0x00 + 4 * i, pos); struct.pack_into('>I', h, 0x48 + 4 * i, a)
        struct.pack_into('>I', h, 0x90 + 4 * i, len(d)); body += d; pos += len(d)
    for i, (a, d) in enumerate(data):
        d = d + b'\0' * (-len(d) % 32)
        struct.pack_into('>I', h, 0x1C + 4 * i, pos); struct.pack_into('>I', h, 0x64 + 4 * i, a)
        struct.pack_into('>I', h, 0xAC + 4 * i, len(d)); body += d; pos += len(d)
    if bss:
        lo = min(a for a, s in bss); hi = max(a + s for a, s in bss)
        struct.pack_into('>II', h, 0xD8, lo, hi - lo)
    struct.pack_into('>I', h, 0xE0, entry)
    open(dol, 'wb').write(bytes(h) + bytes(body))
    return entry, len(h) + len(body)


def make_disc(test, dol, out):
    ""
    sysd, files = os.path.join(out, 'sys'), os.path.join(out, 'files')
    os.makedirs(sysd, exist_ok=True); os.makedirs(files, exist_ok=True)
    num = int(test[2:4])
    gid = f'SP{num:02d}01'.encode()[:6]
    title = f'Sentinel Sparring Partner {test}'.encode()[:0x3E0]
    boot = bytearray(0x440)
    boot[0:6] = gid
    struct.pack_into('>I', boot, 0x1C, 0xC2339F3D)
    boot[0x20:0x20 + len(title)] = title
    open(os.path.join(sysd, 'boot.bin'), 'wb').write(bytes(boot))
    bi2 = bytearray(0x2000)
    struct.pack_into('>I', bi2, 0x04, 24 << 20)
    struct.pack_into('>I', bi2, 0x18, 0)
    open(os.path.join(sysd, 'bi2.bin'), 'wb').write(bytes(bi2))
    app = bytearray(0x20)
    app[0:10] = b'2026/12/20'
    struct.pack_into('>III', app, 0x10, 0x81200000, 0, 0)
    open(os.path.join(sysd, 'apploader.img'), 'wb').write(bytes(app))
    data = open(dol, 'rb').read()
    open(os.path.join(sysd, 'main.dol'), 'wb').write(data)
    open(os.path.join(files, 'sparring.txt'), 'w').write(f'Sentinel Sparring Partner test {test} - our own test program (rule 14).\n')
    fst = bytearray(12 * 2)
    strings = b'sparring.txt\0'
    struct.pack_into('>III', fst, 0, 0x01000000, 0, 2)
    struct.pack_into('>III', fst, 12, 0x00000000, 0, len(open(os.path.join(files, 'sparring.txt'), 'rb').read()))
    open(os.path.join(sysd, 'fst.bin'), 'wb').write(bytes(fst) + strings)
    return gid.decode()


def build(test):
    src = os.path.join(SRC, test + '.c')
    if not os.path.exists(src):
        print(f'sparringbuild: no test {test} (tools/sparring/{test}.c)'); return 1
    od = os.path.join(OUT, test); os.makedirs(od, exist_ok=True)
    objs = []
    for s in ('crt0.S', test + '.c'):
        o = os.path.join(od, os.path.splitext(s)[0] + '.o')
        r = subprocess.run(['clang'] + CFLAGS + ['-I', SRC, '-c', os.path.join(SRC, s), '-o', o], capture_output=True, text=True)
        if r.returncode:
            print(f'sparringbuild: {s} did not compile:\n{r.stderr[-1500:]}'); return 1
        if r.stderr.strip():
            print(r.stderr.strip()[-800:])
        objs.append(o)
    elf = os.path.join(od, test + '.elf')
    r = subprocess.run(['ld.lld', '-T', os.path.join(SRC, 'link.ld'), '--no-dynamic-linker', '-o', elf] + objs, capture_output=True, text=True)
    if r.returncode:
        print(f'sparringbuild: {test} did not link:\n{r.stderr[-1500:]}'); return 1
    dol = os.path.join(od, test + '.dol')
    entry, n = make_dol(elf, dol)
    gid = make_disc(test, dol, os.path.join(od, 'disc'))
    print(f'sparringbuild: {test}: {dol} ({n} bytes, entry {entry:08X}), disc {gid} -> {os.path.join(od, "disc")}')
    return 0


def main(a):
    if a[:1] == ['list']:
        print('\n'.join(tests())); return 0
    if a[:1] == ['build'] and len(a) == 2:
        ts = tests() if a[1] == 'all' else [a[1]]
        return max([build(t) for t in ts] or [0])
    if a[:1] == ['dol'] and len(a) == 3:
        e, n = make_dol(a[1], a[2]); print(f'{a[2]}: {n} bytes, entry {e:08X}'); return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
