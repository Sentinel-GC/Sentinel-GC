#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --max-mb env: -"""







import os
import struct
import sys

EXTS = ('.rel', '.elf', '.dol')


def dol_size(f, off):
    f.seek(off)
    h = f.read(0x100)
    if len(h) < 0x100:
        raise ValueError('DOL header cut short')
    offs = struct.unpack('>18I', h[:72])
    sizes = struct.unpack('>18I', h[0x90:0x90 + 72])
    return max([o + s for o, s in zip(offs, sizes) if s] + [0x100])


def fst_files(f, fst_off, fst_size):
    ""
    f.seek(fst_off)
    b = f.read(fst_size)
    if len(b) < 12:
        raise ValueError('file table cut short')
    n = struct.unpack('>I', b[8:12])[0]
    if n * 12 > len(b):
        raise ValueError('file table entry count is wrong')
    names = b[n * 12:]

    def name(o):
        e = names.find(b'\0', o)
        return names[o:e if e >= 0 else len(names)].decode('latin1')
    out, stack = [], [(n, '')]
    for i in range(1, n):
        while stack and i >= stack[-1][0]:
            stack.pop()
        w0, w1, w2 = struct.unpack('>III', b[i * 12:i * 12 + 12])
        nm = name(w0 & 0xFFFFFF)
        base = stack[-1][1] if stack else ''
        if w0 >> 24:
            stack.append((w2, base + nm + '/'))
        else:
            out.append((base + nm, w1, w2))
    return out


def copy_range(f, off, size, dst):
    f.seek(off)
    with open(dst, 'wb') as o:
        left = size
        while left:
            b = f.read(min(left, 1 << 20))
            if not b:
                raise ValueError(f'disc ends inside {os.path.basename(dst)}')
            o.write(b); left -= len(b)


def one(path, out, max_mb):
    with open(path, 'rb') as f:
        h = f.read(0x440)
        if len(h) < 0x440 or struct.unpack('>I', h[0x1C:0x20])[0] != 0xC2339F3D:
            return None, 'not a GameCube disc'
        gid = h[:6].decode('latin1')
        title = h[0x20:0x60].split(b'\0')[0].decode('latin1', 'replace')
        dol_off, fst_off, fst_size = struct.unpack('>III', h[0x420:0x42C])
        ds = dol_size(f, dol_off)
        gdir = os.path.join(out, gid + ('' if h[6] == 0 else f'_disc{h[6] + 1}'))
        info = os.path.join(gdir, 'info.txt')
        if os.path.exists(info) and os.path.exists(os.path.join(gdir, 'main.dol')) and \
                os.path.getsize(os.path.join(gdir, 'main.dol')) == ds:
            return gid, 'already copied'
        os.makedirs(gdir, exist_ok=True)
        copy_range(f, dol_off, ds, os.path.join(gdir, 'main.dol'))
        lines, n, skipped = [f'{gid} {title}', f'main.dol {ds}'], 1, 0
        for p, o, s in fst_files(f, fst_off, fst_size):
            if not p.lower().endswith(EXTS):
                continue
            if s > max_mb << 20:
                skipped += 1; lines.append(f'skipped (over {max_mb} MB): {p} {s}'); continue
            dst = os.path.join(gdir, 'files', *p.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            copy_range(f, o, s, dst)
            lines.append(f'files/{p} {s}'); n += 1
        with open(info, 'w') as o:
            o.write('\n'.join(lines) + '\n')
        return gid, f'{title}: {n} program file(s)' + (f', {skipped} too big' if skipped else '')


def main():
    a = sys.argv[1:]
    max_mb = int(a[a.index('--max-mb') + 1]) if '--max-mb' in a else 64
    rest = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] != '--max-mb')]
    if len(rest) < 2:
        print(__doc__); return 2
    src, out = rest[0], rest[1]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr
    clierr.need(src)
    done = fail = 0
    for dp, dirs, fs in os.walk(src):
        dirs.sort()
        for fn in sorted(fs):
            if not fn.lower().endswith(('.iso', '.gcm')):
                continue
            try:
                gid, msg = one(os.path.join(dp, fn), out, max_mb)
            except (OSError, ValueError, struct.error) as x:
                gid, msg = None, f'FAILED: {x}'
            print(f'{gid or "------"} {fn}: {msg}', flush=True)
            if gid:
                done += 1
            else:
                fail += 1
    print(f'surveycode: {done} disc(s) in {out}' + (f', {fail} not read' if fail else ''))
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
