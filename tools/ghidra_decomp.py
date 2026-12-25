#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --fresh env: -"""















import os
import shutil
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GHIDRA = os.environ.get('GHIDRA_HOME', '/home/user/ghidra_dl/ghidra_12.2_PUBLIC')
OUR_JAVA = '/home/user/ghidra_dl/jdk/jdk-25.0.5+8'
JAVA_MIN = 25


def java_major(home):
    ""
    try:
        for line in open(os.path.join(home, 'release'), encoding='utf-8', errors='replace'):
            if line.startswith('JAVA_VERSION='):
                v = line.split('=', 1)[1].strip().strip('"')
                return int(v.split('.')[0]) if v.split('.')[0].isdigit() else 0
    except OSError:
        pass
    return 0


def pick_java(env):
    ""

    if env.get('GHIDRA_JAVA_HOME'):
        return env['GHIDRA_JAVA_HOME']
    j = env.get('JAVA_HOME')
    if j and java_major(j) >= JAVA_MIN:
        return j
    return OUR_JAVA


JAVA = pick_java(os.environ)
SCRIPT_DIR = os.path.join(ROOT, 'tools', 'ghidra')


def gekko_lite(w):
    ""



    op = w >> 26
    if op in (56, 57, 60, 61):
        d = w & 0xFFF
        d = (d - 0x1000) & 0xFFFF if d & 0x800 else d
        return ({56: 48, 57: 49, 60: 52, 61: 53}[op] << 26) | (w & 0x03FF0000) | d
    if op != 4:
        return w
    rd, ra, rb, rc = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, (w >> 6) & 31
    xo5, xo6, xo10 = (w >> 1) & 31, (w >> 1) & 63, (w >> 1) & 0x3FF
    rcbit = w & 1
    amap = {18: (59, 18), 20: (59, 20), 21: (59, 21), 24: (59, 24), 25: (59, 25), 28: (59, 28), 29: (59, 29),
            30: (59, 30), 31: (59, 31), 23: (63, 23), 26: (63, 26), 10: (59, 21), 11: (59, 21), 12: (59, 25),
            13: (59, 25), 14: (59, 29), 15: (59, 29)}
    if xo6 in (6, 7, 38, 39):
        x = {6: 535, 38: 567, 7: 663, 39: 695}[xo6]
        return (31 << 26) | (rd << 21) | (ra << 16) | (rb << 11) | (x << 1)
    if xo5 in amap:
        o, x = amap[xo5]
        return (o << 26) | (rd << 21) | (ra << 16) | (rb << 11) | (rc << 6) | (x << 1) | rcbit
    xmap = {0: 0, 64: 0, 32: 32, 96: 32, 40: 40, 72: 72, 136: 136, 264: 264, 528: 72, 560: 72, 592: 72, 624: 72}
    if xo10 in xmap:
        return (63 << 26) | (rd << 21) | (ra << 16) | (rb << 11) | (xmap[xo10] << 1) | rcbit
    if xo10 == 1014:
        return (31 << 26) | (ra << 16) | (rb << 11) | (1014 << 1)
    return w


def gekko_lite_bytes(b):
    n = len(b) // 4
    return struct.pack(f'>{n}I', *(gekko_lite(x) for x in struct.unpack(f'>{n}I', b[:n * 4]))) + b[n * 4:]


def dol2elf(dol):
    ""
    if len(dol) < 0x100:
        raise ValueError(f'not a DOL ({len(dol)} bytes - the header alone is 256)')
    offs = struct.unpack('>18I', dol[0:72]); addrs = struct.unpack('>18I', dol[72:144]); sizes = struct.unpack('>18I', dol[144:216])
    bss_a, bss_s, entry = struct.unpack('>3I', dol[216:228])
    secs = [(i, offs[i], addrs[i], sizes[i]) for i in range(18) if sizes[i]]
    if not secs or any(o + s > len(dol) or not 0x80000000 <= a < 0x81800000 for _, o, a, s in secs):
        raise ValueError('not a GameCube DOL (sections outside the file or outside 0x80000000-0x817fffff)')
    ph, data = [], b''
    cur = 52 + 32 * (len(secs) + 1)
    for i, o, a, s in secs:
        ph.append((1, cur, a, a, s, s, 5 if i < 7 else 6, 32)); data += gekko_lite_bytes(dol[o:o + s]) if i < 7 else dol[o:o + s]; cur += s
    ph.append((1, cur, bss_a, bss_a, 0, bss_s, 6, 32))
    hdr = b'\x7fELF\x01\x02\x01' + b'\0' * 9 + struct.pack('>HHIIIIIHHHHHH', 2, 20, 1, entry, 52, 0, 0, 52, 32, len(ph), 0, 0, 0)
    return hdr + b''.join(struct.pack('>8I', *p) for p in ph) + data


def find_dol(path):
    for p in (path, os.path.join(path, 'sys', 'main.dol'), os.path.join(path, 'main.dol')):
        if os.path.isfile(p):
            return p
    return None


def decompile(dol_path, addrs, fresh=False, run=subprocess.run, script='Decomp.java'):
    ""

    head = os.path.join(GHIDRA, 'support', 'analyzeHeadless')
    if not os.path.exists(head) or not os.path.isdir(JAVA):
        return False, (f'Ghidra not found ({head}) or JDK 25 not found ({JAVA}) - it cannot be downloaded from the workspace; '
                       'the player fetches it (notes 16 ghidra_decomp.py), or set GHIDRA_HOME / JAVA_HOME')
    name = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(dol_path)))) or 'game'
    proj = os.path.join(ROOT, 'build', 'ghidra', name)
    if fresh and os.path.isdir(proj):
        shutil.rmtree(proj)
    os.makedirs(proj, exist_ok=True)
    elf = os.path.join(proj, 'main.elf')
    if not os.path.exists(elf):
        open(elf, 'wb').write(dol2elf(open(dol_path, 'rb').read()))
    env = dict(os.environ, JAVA_HOME=JAVA, PATH=os.path.join(JAVA, 'bin') + os.pathsep + os.environ.get('PATH', ''))
    have = os.path.exists(os.path.join(proj, 'p.gpr'))
    outf = os.path.join(proj, 'decomp.txt')
    if os.path.exists(outf):
        os.remove(outf)
    cmd = [head, proj, 'p'] + (['-process', 'main.elf', '-noanalysis'] if have else
                               ['-import', elf, '-processor', 'PowerPC:BE:32:default']) + \
          ['-scriptPath', SCRIPT_DIR, '-postScript', script, outf] + (list(addrs) if script in ('Decomp.java', 'XRefs.java') else [])
    r = run(cmd, capture_output=True, text=True, env=env, timeout=3600)
    if os.path.exists(outf):
        return r.returncode == 0, open(outf, encoding='utf-8', errors='replace').read()
    return False, 'Ghidra wrote no result - its last lines:\n' + (r.stdout + r.stderr)[-3000:]


def main():
    a = [x for x in sys.argv[1:]]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if a[0] == 'elf':
        if len(a) != 3:
            print('usage: ghidra_decomp.py elf <main.dol> <out.elf>', file=sys.stderr); return 2
        try:
            e = dol2elf(open(a[1], 'rb').read())
        except (OSError, ValueError) as err:
            print(f'ghidra_decomp.py: error: {err}', file=sys.stderr); return 1
        open(a[2], 'wb').write(e); print(f'{a[2]}: {len(e)} bytes'); return 0
    if a[0] == 'funcs':
        if len(a) != 3:
            print('usage: ghidra_decomp.py funcs <main.dol or imported disc folder> <out.txt>', file=sys.stderr); return 2
        dol = find_dol(a[1])
        if not dol:
            print(f'ghidra_decomp.py: error: no main.dol at {a[1]}', file=sys.stderr); return 1
        ok, text = decompile(dol, [], script='FuncList.java')
        if ok:
            open(a[2], 'w').write(text)
        print(f'{a[2]}: {len(text.splitlines())} functions' if ok else text); return 0 if ok else 1
    if a[0] == 'switches':
        if len(a) != 3:
            print('usage: ghidra_decomp.py switches <main.dol or imported disc folder> <out.txt>', file=sys.stderr); return 2
        dol = find_dol(a[1])
        if not dol:
            print(f'ghidra_decomp.py: error: no main.dol at {a[1]}', file=sys.stderr); return 1
        ok, text = decompile(dol, [], script='SwitchList.java')
        if ok:
            open(a[2], 'w').write(text)
        print(f'{a[2]}: {len(text.splitlines())} computed jumps' if ok else text); return 0 if ok else 1
    fresh = '--fresh' in a
    a = [x for x in a if x != '--fresh']
    if len(a) < 2:
        print('usage: ghidra_decomp.py <main.dol or imported disc folder> <addr> [<addr> ...]', file=sys.stderr); return 2
    dol = find_dol(a[0])
    if not dol:
        print(f'ghidra_decomp.py: error: no main.dol at {a[0]} (give the file or the imported disc folder)', file=sys.stderr); return 1
    bad = [x for x in a[1:] if not all(ch in '0123456789abcdefABCDEFx' for ch in x)]
    if bad:
        print(f'ghidra_decomp.py: error: not an address: {bad[0]}', file=sys.stderr); return 2
    ok, text = decompile(dol, a[1:], fresh)
    print(text)
    return 0 if ok else 1


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
