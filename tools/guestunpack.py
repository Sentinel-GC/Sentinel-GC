#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --limit --unpack env: -"""























import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
sys.path.insert(0, TOOLS)
DESC = os.path.join(ROOT, 'config', 'unpack')
SRC_AT, DST_AT, STRUCT_AT, STACK_AT = 0x80400000, 0x80C00000, 0x803F0000, 0x803EF000
MAX_SRC, MAX_DST = DST_AT - SRC_AT, 0x82000000 - DST_AT


def say(m):
    print(f'[guestunpack] {m}', flush=True)


def game_dir(game):
    ""
    import addrnames
    for n in addrnames.aliases(game):
        d = libpaths.game_dir(n or '', os.path.join(ROOT, 'games'))
        if n and os.path.exists(os.path.join(d, 'src', 'funcs.h')) and os.path.exists(os.path.join(d, 'game.json')):
            return d
    return None


def descriptions(gid):
    p = os.path.join(DESC, f'{gid}.json')
    if not os.path.exists(p):
        return []
    d = json.load(open(p, encoding='utf-8'))
    return d if isinstance(d, list) else [d]


def functions(srcdir):
    ""
    out = {}
    for f in sorted(glob.glob(os.path.join(srcdir, 'code_*.c'))):
        text = open(f, errors='replace').read()
        for m in re.finditer(r'^void f_([0-9a-f]{8})\(Ctx \*c\) \{\n.*?^\}\n', text, re.M | re.S):
            out[m.group(1)] = m.group(0)
    return out


def closure(funcs, entry):
    ""
    todo, seen = [entry], []
    while todo:
        a = todo.pop()
        if a in seen:
            continue
        if a not in funcs:
            raise ValueError(f'routine {a} is not in the generated code')
        seen.append(a)
        body = funcs[a]
        if 'call_indirect' in body or 'lookup_function' in body:
            raise ValueError(f'routine {a} calls through a pointer - not usable outside the game')
        todo += [x for x in re.findall(r'\bf_([0-9a-f]{8})\(c\)', body) if x not in seen]
    return seen


HARNESS = r'''
#include "funcs.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
extern u8 *g_mem;   /* runtime.c */
int main(int argc, char **argv) {     /* harness <memory image> <packed file> <out file> <unpacked size> */
    if (argc < 5) return 2;
    g_mem = calloc(1, 0x02000000);
    FILE *f = fopen(argv[1], "rb"); if (!f) return 3;
    size_t got = fread(g_mem, 1, 0x02000000, f); fclose(f); (void)got;
    f = fopen(argv[2], "rb"); if (!f) return 3;
    size_t n = fread(g_mem + (SRC_AT & 0x01FFFFFF), 1, MAX_SRC, f); fclose(f);
    if (!n || n >= MAX_SRC) return 4;
    unsigned long size = strtoul(argv[4], 0, 0);
    if (!size || size > MAX_DST) return 5;
    static Ctx ctx; Ctx *c = &ctx;
    for (int i = 0; i < NWORDS; i++) wr32(STRUCT_AT + WORDS[i][0], WORDS[i][1]);
    wr32(STRUCT_AT + DST_OFF, DST_AT); wr32(STRUCT_AT + SRC_OFF, SRC_AT);
    R(1) = STACK_AT; R(3) = STRUCT_AT; c->lr = 0;
    ENTRY(c);
    f = fopen(argv[3], "wb"); if (!f) return 3;
    fwrite(g_mem + (DST_AT & 0x01FFFFFF), 1, size, f); fclose(f);
    return 0;
}
'''


def build(game, desc, work):
    ""
    gd = game_dir(game)
    funcs = functions(os.path.join(gd, 'src'))
    names = closure(funcs, desc['entry'])
    body = '#include "funcs.h"\n' + ''.join(funcs[a] for a in names)
    st = desc.get('struct') or {}
    words = sorted((int(k), int(v)) for k, v in (st.get('words') or {}).items())
    defs = (f'#define SRC_AT 0x{SRC_AT:08x}u\n#define DST_AT 0x{DST_AT:08x}u\n#define STRUCT_AT 0x{STRUCT_AT:08x}u\n'
            f'#define STACK_AT 0x{STACK_AT:08x}u\n#define MAX_SRC 0x{MAX_SRC:x}u\n#define MAX_DST 0x{MAX_DST:x}ul\n'
            f'#define DST_OFF {int(st.get("dst", 0))}\n#define SRC_OFF {int(st.get("src", 4))}\n#define ENTRY f_{desc["entry"]}\n'
            f'#define NWORDS {len(words)}\nstatic const unsigned WORDS[{max(1, len(words))}][2] = {{'
            + (', '.join(f'{{{a}, {v}u}}' for a, v in words) or '{0, 0}') + '};\n')
    key = hashlib.sha1((body + defs + HARNESS).encode()).hexdigest()[:12]
    os.makedirs(work, exist_ok=True)
    import hdtex
    exe = os.path.join(work, f'unpack_{desc["entry"]}_{key}' + ('.exe' if hdtex.IS_WIN else ''))
    if os.path.exists(exe):
        return exe
    open(os.path.join(work, 'routines.c'), 'w').write(body)
    open(os.path.join(work, 'harness.c'), 'w').write(defs + HARNESS)
    rt = os.path.join(ROOT, 'runtime')
    srcs = [os.path.join(work, 'harness.c'), os.path.join(work, 'routines.c'), os.path.join(rt, 'runtime.c'),
            os.path.join(rt, 'fma.c'), os.path.join(TOOLS, 'audit', 'stubs.c')]
    inc = ['-I' + os.path.join(gd, 'src'), '-I' + rt]
    if hdtex.IS_WIN:
        import build as _b
        lm = _b.find_toolchain('llvm-mingw')
        cc = os.path.join(lm, 'bin', 'x86_64-w64-mingw32-gcc.exe') if lm else None
        if not cc or not os.path.exists(cc):
            raise RuntimeError('no compiler (toolchain\\llvm-mingw)')
        cmd = [cc, '-O2', '-w'] + inc + ['-o', exe] + srcs + ['-static', '-lpthread']
    else:
        cmd = [shutil.which('cc') or 'gcc', '-O2', '-w'] + inc + ['-o', exe] + srcs + ['-lm', '-lpthread']
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or not os.path.exists(exe):
        raise RuntimeError('could not build the unpacker: ' + (r.stdout + r.stderr)[-600:])
    return exe


def memory_image(game, work):
    ""
    gd = game_dir(game)
    gj = json.load(open(os.path.join(gd, 'game.json'), encoding='utf-8'))
    exe = os.path.join(gj['import_dir'], gj['main_exe'])
    out = os.path.join(work, 'memory.bin')
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(exe):
        return out
    from elfimg import Image
    img = Image(exe)
    mem = bytearray(0x02000000)
    for s in img.sections:
        if s.nobits or not s.data:
            continue
        o = s.addr & 0x01FFFFFF
        mem[o:o + len(s.data)] = s.data
    open(out, 'wb').write(bytes(mem))
    return out


def packed_files(files, magic):
    m = magic.encode('latin-1')
    for dp, dn, fn in os.walk(files):
        for f in sorted(fn):
            p = os.path.join(dp, f)
            try:
                with open(p, 'rb') as h:
                    if h.read(len(m)) == m:
                        yield p
            except OSError:
                pass


def run(game, files, out, limit=0):
    gd = game_dir(game)
    if not gd:
        raise SystemExit(f'guestunpack: error: no ported game {game!r}')
    gid = json.load(open(os.path.join(gd, 'game.json'), encoding='utf-8')).get('id', '')
    descs = descriptions(gid)
    if not descs:
        say(f'{game} ({gid}): no packed formats described (config/unpack/{gid}.json) - nothing to do')
        return 0
    work = os.path.join(gd, 'guestunpack')
    os.makedirs(work, exist_ok=True); os.makedirs(out, exist_ok=True)
    mem = memory_image(game, work)
    total = done = 0
    for d in descs:
        exe = build(game, d, work)
        sz = d.get('size') or {'at': 8, 'bits': 32}
        for p in packed_files(files, d['magic']):
            if limit and total >= limit:
                break
            total += 1
            rel = os.path.relpath(p, files).replace('\\', '/')
            dst = os.path.join(out, safe_name(rel.replace('/', '#')) + '.u')
            if os.path.exists(dst) and os.path.getsize(dst) > 0:
                done += 1; continue
            hdr = open(p, 'rb').read(64)
            at, nb = int(sz['at']), int(sz.get('bits', 32)) // 8
            size = int.from_bytes(hdr[at:at + nb], 'big')
            r = subprocess.run([exe, mem, p, dst, str(size)], capture_output=True, text=True, timeout=300)
            if r.returncode or not os.path.exists(dst):
                say(f'{rel}: the game\'s unpacker failed (exit {r.returncode})')
                if os.path.exists(dst):
                    os.remove(dst)
                continue
            done += 1
        say(f'{game}: {d["magic"]} files unpacked with the game\'s own routine {d["entry"]}: {done} of {total}')
    return 0 if done == total else 1




def unrefpack(d):
    ""
    if len(d) < 5 or d[1] != 0xFB:
        return None
    flags, i = d[0], 2
    if flags & 1:
        i += 4 if flags & 0x80 else 3
    nb = 4 if flags & 0x80 else 3
    size = int.from_bytes(d[i:i + nb], 'big'); i += nb
    if size <= 0 or size > 256 << 20:
        return None
    out = bytearray()
    n = len(d)
    try:
        while i < n:
            b0 = d[i]; i += 1
            if b0 < 0x80:
                b1 = d[i]; i += 1; lit = b0 & 3; off = ((b0 & 0x60) << 3) + b1 + 1; ln = ((b0 & 0x1C) >> 2) + 3
            elif b0 < 0xC0:
                b1, b2 = d[i], d[i + 1]; i += 2; lit = b1 >> 6; off = ((b1 & 0x3F) << 8) + b2 + 1; ln = (b0 & 0x3F) + 4
            elif b0 < 0xE0:
                b1, b2, b3 = d[i], d[i + 1], d[i + 2]; i += 3; lit = b0 & 3
                off = ((b0 & 0x10) << 12) + (b1 << 8) + b2 + 1; ln = ((b0 & 0x0C) << 6) + b3 + 5
            elif b0 < 0xFC:
                lit = ((b0 & 0x1F) << 2) + 4; out += d[i:i + lit]; i += lit; continue
            else:
                out += d[i:i + (b0 & 3)]; break
            out += d[i:i + lit]; i += lit
            if off > len(out):
                return None
            if off >= ln:
                s0 = len(out) - off; out += out[s0:s0 + ln]
            else:
                for _ in range(ln):
                    out.append(out[-off])
    except IndexError:
        return None
    return bytes(out[:size])


def bigf_entries(d):
    ""






    if d[:4] not in (b'BIGF', b'BIG4') or len(d) < 16:
        return []
    n = int.from_bytes(d[8:12], 'big'); p, out = 16, []
    if n <= 0 or n > 100000 or 16 + n * 9 > len(d):
        return []
    for _ in range(n):
        if p + 8 > len(d):
            return []
        off, sz = struct.unpack('>II', d[p:p + 8]); p += 8
        e = d.find(b'\0', p, p + 260)
        if e <= p or off + sz > len(d) or off < 16 or any(c < 32 or c > 126 for c in d[p:e]):
            return []
        out.append((d[p:e].decode('latin-1'), off, sz)); p = e + 1
    return out


def safe_name(s):
    ""

    t = ''.join('_' if (ord(ch) < 32 or ch in '<>:"|?*') else ch for ch in s)
    return t.rstrip(' .') or '_'


EA_GROW = 8
EA_FLOOR = 64 << 20


def unpack_ea(files, out):
    ""
    os.makedirs(out, exist_ok=True)
    n = 0
    for dp, dn, fn in os.walk(files):
        for f in sorted(fn):
            p = os.path.join(dp, f)
            try:
                with open(p, 'rb') as h:
                    if h.read(4) not in (b'BIGF', b'BIG4'):
                        continue
                d = open(p, 'rb').read()
            except OSError:
                continue
            rel = safe_name(os.path.relpath(p, files).replace('\\', '/').replace('/', '#'))
            wrote, mine, cap = 0, [], max(EA_FLOOR, EA_GROW * len(d))
            for name, off, sz in bigf_entries(d):
                if wrote > cap:
                    for m in mine:
                        try:
                            os.remove(m)
                        except OSError:
                            pass
                    n -= len(mine)
                    say(f'{os.path.relpath(p, files)}: unpacks to more than {EA_GROW} times its size - not unpacked')
                    break
                dst = os.path.join(out, rel + '#' + safe_name(name.replace('/', '#').replace('\\', '#')) + '.u')
                if os.path.exists(dst):
                    n += 1; continue
                raw = d[off:off + sz]
                data = unrefpack(raw) if len(raw) > 1 and raw[1] == 0xFB else raw
                if data:
                    try:
                        open(dst, 'wb').write(data); n += 1; wrote += len(data); mine.append(dst)
                    except OSError as e:
                        say(f'EA archive member skipped ({e})')
    return n


def game_of_files(files):
    ""
    want = os.path.normcase(os.path.abspath(files))
    for gj in [os.path.join(d, 'game.json') for _, d in libpaths.all_games(os.path.join(ROOT, 'games')) if os.path.exists(os.path.join(d, 'game.json'))]:
        try:
            imp = json.load(open(gj, encoding='utf-8')).get('import_dir', '')
        except (OSError, ValueError):
            continue
        if imp and want in (os.path.normcase(os.path.abspath(imp)), os.path.normcase(os.path.abspath(os.path.join(imp, 'files')))):
            return os.path.basename(os.path.dirname(gj))
    return None


def unpack_all(files, out, game=None):
    ""
    game = game or game_of_files(files)
    n = unpack_ea(files, out)
    if n:
        say(f'EA archives: {n} members unpacked')
    if game and game_dir(game):
        try:
            run(game, files, out)
        except (RuntimeError, ValueError, OSError) as e:
            say(f'{game}: the game\'s own unpacker could not run ({e})')


def find(game, magic):
    ""
    gd = game_dir(game)
    if not gd:
        raise SystemExit(f'guestunpack: error: no ported game {game!r}')
    funcs = functions(os.path.join(gd, 'src'))
    b = [ord(x) for x in magic[:3]]
    hits = []
    for a, body in funcs.items():
        pos = [body.find(f', {v});') for v in b]
        if all(p > 0 for p in pos) and pos == sorted(pos) and pos[2] - pos[0] < 1500:
            callers = [x for x, t in funcs.items() if f'f_{a}(c)' in t]
            hits.append((a, callers))
    for a, cl in hits:
        print(f'  {a}  compares the first bytes with {magic[:3]!r}; called by {", ".join(cl) or "(nothing direct)"}')
    if not hits:
        print(f'  no routine compares bytes with {magic[:3]!r}')
    return 0


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'list':
        for f in sorted(glob.glob(os.path.join(DESC, '*.json'))):
            for d in descriptions(os.path.basename(f)[:-5]):
                print(f'  {os.path.basename(f)[:-5]}  {d["magic"]!r:8} entry {d["entry"]}  {d.get("note", "")}')
        return 0
    if a[0] == 'all' and len(a) >= 3:
        import clierr
        clierr.need(a[1])
        unpack_all(a[1], a[2]); return 0
    if a[0] == 'find' and len(a) >= 3:
        return find(a[1], a[2])
    if a[0] == 'run' and len(a) >= 4:
        import clierr
        clierr.need(a[2])
        return run(a[1], a[2], a[3], int(a[a.index('--limit') + 1]) if '--limit' in a else 0)
    print(__doc__)
    return 2


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
