#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --id --image --selftest --sys --title env: -"""















import os
import struct
import sys

GAME_ID = b'GO7E69'
TITLE = b'James Bond 007: NightFire'


def collect(root, pending):
    ""
    tree = {}

    def put(rel, size, host):
        parts = rel.split('/')
        d = tree
        for p in parts[:-1]:
            d = d.setdefault(p, {})
        d[parts[-1]] = (size, host)

    for dp, dn, fn in os.walk(root):
        for f in fn:
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, root).replace(os.sep, '/')
            put(rel, os.path.getsize(full), rel)



    def same(d, name):
        if name in d or name.isascii():
            return name
        want = fst_name_bytes(name)
        for k in d:
            if not k.isascii() and fst_name_bytes(k) == want:
                return k
        return name
    for line in open(pending, 'rb').read().split(b'\n'):
        line = line.strip(b' \t\r\n')
        if not line:
            continue
        rel, size = line.rsplit(b' ', 1)
        parts = [disc_name_host(p) for p in rel.split(b'/')]
        d = tree
        here = []
        for p in parts[:-1]:
            p = same(d, p); here.append(p)
            d = d.setdefault(p, {})
        last = same(d, parts[-1])
        if last not in d:
            d[last] = (int(size), '?' + '/'.join(here + [last]))
    return tree


def fst_name_bytes(n):
    ""




    out = bytearray()
    for ch in n:
        c = ord(ch)
        if c < 256:
            out.append(c)
        elif 0xDC80 <= c <= 0xDCFF:
            out.append(c - 0xDC00)
        else:
            try:
                out += ch.encode('cp1252')
            except UnicodeEncodeError:
                raise ValueError(f'the disc file name {n!r} holds U+{c:04X}, which no disc name byte can become - the name '
                                 'was read as text somewhere and its real byte is lost (read file lists as bytes)') from None
    return bytes(out)


def disc_name_host(b, ansi=None):
    ""



    codec = ansi or ('mbcs' if os.name == 'nt' else None)
    try:
        s = b.decode(codec) if codec else os.fsdecode(b)
        if fst_name_bytes(s) == b:
            return s
    except (UnicodeDecodeError, ValueError):
        pass
    return b.decode('latin-1')


def host_path_bytes(s, ansi=None):
    ""





    codec = ansi or ('mbcs' if os.name == 'nt' else None)
    if codec:
        try:
            return s.encode(codec)
        except UnicodeEncodeError:
            pass
        out = bytearray()
        for ch in s:
            try:
                out += ch.encode(codec)
            except UnicodeEncodeError:
                if ord(ch) > 255:
                    return s.encode('utf-8', 'surrogateescape')
                out.append(ord(ch))
        return bytes(out)
    return os.fsencode(s)


def host_path_text(b, ansi=None):
    ""

    try:
        return b.decode('utf-8')
    except UnicodeDecodeError:
        codec = ansi or ('mbcs' if os.name == 'nt' else None)
        return b.decode(codec, 'replace') if codec else b.decode('utf-8', 'surrogateescape')


def read_path_file(path):
    ""
    return host_path_text(open(path, 'rb').read()).strip()


def write_path_file(path, value):
    open(path, 'wb').write(host_path_bytes(value) + b'\n')


def image_files(image):
    ""


    out = {}
    with open(image, 'rb') as f:
        hdr = f.read(0x440)
        if len(hdr) < 0x440 or struct.unpack_from('>I', hdr, 0x1C)[0] != 0xC2339F3D:
            raise ValueError('not a plain GameCube disc image (no disc mark at 0x1C)')
        fst_off, fst_size = struct.unpack_from('>II', hdr, 0x424)
        f.seek(fst_off); fst = f.read(fst_size)
    if len(fst) < 12 or len(fst) != fst_size:
        raise ValueError('the image ends before its file table')
    n = struct.unpack_from('>I', fst, 8)[0]
    if n < 1 or 12 * n > len(fst):
        raise ValueError('bad file table')
    names = fst[12 * n:]

    def name(i):
        o = struct.unpack_from('>I', fst, 12 * i)[0] & 0xFFFFFF
        return names[o:names.index(b'\0', o)]

    def walk(i, end, prefix):
        while i < end:
            flag = fst[12 * i]
            a, b = struct.unpack_from('>II', fst, 12 * i + 4)
            if flag:
                if not i < b <= n:
                    raise ValueError('bad folder entry in the file table')
                walk(i + 1, b, prefix + name(i) + b'/')
                i = b
            else:
                out[prefix + name(i)] = (a, b)
                i += 1
    walk(1, n, b'')
    return out


def build_fst(tree, data_start):
    entries = []
    names = bytearray(b'\0')
    files = []
    pos = [data_start]

    def name_off(n):
        o = len(names)
        names.extend(fst_name_bytes(n) + b'\0')
        return o

    def walk(d, parent_idx):
        for name in sorted(d, key=lambda s: s.upper()):
            v = d[name]
            if isinstance(v, dict):
                idx = len(entries)
                entries.append([1, name_off(name), parent_idx, 0])
                walk(v, idx)
                entries[idx][3] = len(entries)
            else:
                size, host = v



                off = (pos[0] + 0x7FFF) & ~0x7FFF
                pos[0] = off + size
                entries.append([0, name_off(name), off, size])
                files.append((off, size, host))

    entries.append([1, 0, 0, 0])
    walk(tree, 0)
    entries[0][3] = len(entries)
    out = bytearray()
    for is_dir, no, a, b in entries:
        out += struct.pack('>III', (is_dir << 24) | no, a, b)
    out += names
    return bytes(out), files, pos[0]


def selftest():
    ""

    import subprocess
    import tempfile
    t = tempfile.mkdtemp(prefix='mkdisc_')
    os.makedirs(os.path.join(t, 'root', 'mkbe.rel_mini_billiards'), exist_ok=True)
    open(os.path.join(t, 'root', 'mkbe.rel_mini_billiards', 'a.bin'), 'wb').write(b'x' * 40)
    open(os.path.join(t, 'root', 'mkbe.rel_mini_billiards', 'b.adp'), 'wb').write(b'y' * 40)
    open(os.path.join(t, 'apl'), 'wb').write(b'A' * 0x100)
    open(os.path.join(t, 'dol'), 'wb').write(b'D' * 0x200)
    open(os.path.join(t, 'pend'), 'w').close()
    os.makedirs(os.path.join(t, 'sys'))
    boot = bytearray(b'\xEE' * 0x440); boot[0:6] = b'TSTE01'
    bi2 = bytearray(0x2000); struct.pack_into('>II', bi2, 0x20, 0x55, 0xA1B2C3D4)
    open(os.path.join(t, 'sys', 'boot.bin'), 'wb').write(boot)
    open(os.path.join(t, 'sys', 'bi2.bin'), 'wb').write(bi2)
    bad = []
    for withsys in (1, 0):
        out = os.path.join(t, f'out{withsys}')
        cmd = [sys.executable, os.path.abspath(__file__)] + (['--sys', os.path.join(t, 'sys')] if withsys else []) + \
              [os.path.join(t, x) for x in ('root', 'apl', 'dol', 'pend')] + [out]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            bad.append(f'mkdisc failed: {r.stderr[-300:]}'); continue
        img = open(os.path.join(out, 'system.bin'), 'rb').read()
        idx = open(os.path.join(out, 'disc.idx')).read().split('\n')[1:]
        bad_al = [l for l in idx if l.strip() and int(l.split()[0]) & 0x7FFF]
        if bad_al:
            bad.append(f'file not 32 KB aligned: {bad_al[0]}')
        dol_off, fst_off = struct.unpack_from('>II', img, 0x420)
        if img[dol_off:dol_off + 4] != b'DDDD':
            bad.append(f'sys={withsys}: DOL offset {dol_off:#x} wrong')
        flag = struct.unpack_from('>I', img, 0x440 + 0x20)[0]
        if withsys:
            if img[0:6] != b'TSTE01' or img[0x100] != 0xEE:
                bad.append('--sys: boot.bin not copied')
            if flag != 0x55 or struct.unpack_from('>I', img, 0x440 + 0x24)[0] != 0xA1B2C3D4:
                bad.append(f'--sys: bi2.bin not copied (0x20 = {flag:#x})')
        elif flag != 1:
            bad.append(f'synthesized BI2: long-file-name flag {flag} (must be 1)')
    print('mkdisc selftest: ' + ('PASS (real boot.bin/bi2.bin copied, offsets rewritten; synthesized BI2 allows long '
                                 'names; files 32 KB aligned)' if not bad else 'FAIL: ' + '; '.join(bad)))
    sys.exit(1 if bad else 0)


def main():
    global GAME_ID, TITLE
    argv = sys.argv[1:]
    if not argv:
        print(__doc__); sys.exit(2)
    if argv[0] == '--selftest':
        selftest()
    if '--id' in argv:
        i = argv.index('--id'); GAME_ID = argv[i + 1].encode()[:6]; del argv[i:i + 2]
    if '--title' in argv:
        i = argv.index('--title'); TITLE = argv[i + 1].encode()[:0x3E0]; del argv[i:i + 2]



    sysdir = None
    if '--sys' in argv:
        i = argv.index('--sys'); sysdir = argv[i + 1]; del argv[i:i + 2]
    image = None
    if '--image' in argv:
        i = argv.index('--image'); image = os.path.abspath(argv[i + 1]); del argv[i:i + 2]
    root, apl, dol, pending, outdir = argv[0:5]
    try:
        in_image = image_files(image) if image else {}
    except (OSError, ValueError) as e:
        sys.stderr.write(f'mkdisc.py: error: --image {image}: {e}\n'); sys.exit(1)
    os.makedirs(outdir, exist_ok=True)
    tree = collect(root, pending)
    apl_data = open(apl, 'rb').read()
    dol_data = open(dol, 'rb').read()
    apl_off = 0x2440
    dol_off = (apl_off + len(apl_data) + 0x1F) & ~0x1F
    fst_off = (dol_off + len(dol_data) + 0x1F) & ~0x1F

    fst_tmp, _, _ = build_fst(tree, 0)
    data_start = (fst_off + len(fst_tmp) + 0x7FFF) & ~0x7FFF
    fst, files, end = build_fst(tree, data_start)
    assert len(fst) == len(fst_tmp)

    real_boot = os.path.join(sysdir, 'boot.bin') if sysdir else None
    real_bi2 = os.path.join(sysdir, 'bi2.bin') if sysdir else None
    if real_boot and os.path.exists(real_boot) and os.path.getsize(real_boot) >= 0x440:
        hdr = bytearray(open(real_boot, 'rb').read()[:0x440])
    else:
        hdr = bytearray(0x440)
        hdr[0:6] = GAME_ID
        struct.pack_into('>I', hdr, 0x1C, 0xC2339F3D)
        hdr[0x20:0x20 + len(TITLE)] = TITLE
    struct.pack_into('>IIII', hdr, 0x420, dol_off, fst_off, len(fst), len(fst))
    if real_bi2 and os.path.exists(real_bi2) and os.path.getsize(real_bi2) >= 0x2000:
        bi2 = bytearray(open(real_bi2, 'rb').read()[:0x2000])
    else:
        bi2 = bytearray(0x2000)
        struct.pack_into('>I', bi2, 0x04, 0x01800000)
        struct.pack_into('>I', bi2, 0x18, 1)
        struct.pack_into('>I', bi2, 0x20, 1)
    sysimg = bytearray(fst_off + len(fst))
    sysimg[0:0x440] = hdr
    sysimg[0x440:0x2440] = bi2
    sysimg[apl_off:apl_off + len(apl_data)] = apl_data
    sysimg[dol_off:dol_off + len(dol_data)] = dol_data
    sysimg[fst_off:] = fst
    open(os.path.join(outdir, 'system.bin'), 'wb').write(sysimg)
    open(os.path.join(outdir, 'fst.bin'), 'wb').write(fst)

    open(os.path.join(outdir, 'root.txt'), 'wb').write(host_path_bytes(os.path.abspath(root)) + b'\n')
    ipath = os.path.join(outdir, 'image.txt')
    if image:
        open(ipath, 'wb').write(host_path_bytes(image) + b'\n')
    elif os.path.exists(ipath):
        os.remove(ipath)
    missing = from_image = 0
    with open(os.path.join(outdir, 'disc.idx'), 'wb') as f:
        f.write(f'{len(files)} {fst_off} {len(fst)}\n'.encode('ascii'))
        for off, size, host in files:
            if host.startswith('?') and image:
                at = in_image.get(b'/'.join(fst_name_bytes(p) for p in host[1:].split('/')))
                if at and at[1] == size:
                    host = f'@{at[0]}|{host[1:]}'
                    from_image += 1
            f.write(f'{off} {size} '.encode('ascii') + host_path_bytes(host) + b'\n')
            missing += host.startswith('?')
    print(f'{len(files)} files ({missing} not copied yet' + (f', {from_image} read from the disc image' if image else '') +
          f'), FST {len(fst)} bytes at 0x{fst_off:x}, data 0x{data_start:x}..0x{end:x} ({end / 2**20:.0f} MB)')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    _pos = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith('-') and sys.argv[i - 1] not in ('--id', '--title', '--sys', '--image')]
    if len(_pos) >= 4:
        import os as _o
        for _p in _pos[:4]:
            if not _o.path.exists(_p):
                sys.stderr.write(f'mkdisc.py: error: No such file or directory: {_p}\n'); sys.exit(1)
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    main()
