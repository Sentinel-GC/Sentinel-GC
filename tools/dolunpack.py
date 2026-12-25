#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --max-insns env: -"""















import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_INSNS = 400_000_000

HARNESS = r'''
#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "modules.h"
int interp_step(Ctx *c, u32 pc, u32 w, u32 *npc);
const u32 g_entry = 0; const FnEnt g_func_table[1]; const unsigned g_func_count = 0;
const char g_engine_version[] = "dolunpack"; const char g_game_title[] = "dolunpack";   /* (the Windows side names its window by it) */
extern Ctx *g_ctx;
int main(int argc, char **argv) {
    g_mem = calloc(1, 0x02000000);
    FILE *f = fopen(argv[1], "rb"); if (!f) return 3;
    static u8 dol[0x1800000]; size_t n = fread(dol, 1, sizeof dol, f); fclose(f);
    if (n < 0x100) return 3;
    u32 off[18], adr[18], sz[18];
    for (int k = 0; k < 18; k++) { off[k] = __builtin_bswap32(*(u32 *)(dol + 4 * k)); adr[k] = __builtin_bswap32(*(u32 *)(dol + 0x48 + 4 * k));
                                   sz[k] = __builtin_bswap32(*(u32 *)(dol + 0x90 + 4 * k)); }
    u32 bss = __builtin_bswap32(*(u32 *)(dol + 0xD8)), bsz = __builtin_bswap32(*(u32 *)(dol + 0xDC)), entry = __builtin_bswap32(*(u32 *)(dol + 0xE0));
    for (u32 a = 0; a < bsz; a++) g_mem[(bss + a) & 0x01FFFFFF] = 0;
    static u8 orig[0x01800000]; static u8 known[0x01800000 / 4];
    for (int k = 0; k < 18; k++) if (sz[k] && off[k] + sz[k] <= n) {
        memcpy(g_mem + (adr[k] & 0x01FFFFFF), dol + off[k], sz[k]);
        memcpy(orig + (adr[k] & 0x01FFFFFF), dol + off[k], sz[k]);
        if (k < 7) for (u32 a = 0; a < sz[k]; a += 4) known[((adr[k] & 0x01FFFFFF) + a) / 4] = 1;
    }
    wr32(0x80000028u, 0x01800000u);                     /* memory size (OS globals the start-up code may read) */
    wr32(0x800000F0u, 0x01800000u);
    static Ctx C; g_ctx = &C; C.msr = 0x2032u;
    unsigned long long maxn = strtoull(argv[3], 0, 10), i = 0;
    u32 pc = entry;
    for (i = 0; i < maxn; i++) {
        u32 p = pc & 0x01FFFFFF, w = rd32(pc);
        if (p < 0x01800000u && known[p / 4] && memcmp(g_mem + p, orig + p, 4)) {
            printf("UNPACKED %08x %llu\n", pc, i);
            FILE *o = fopen(argv[2], "wb"); if (!o) return 4;
            memcpy(dol + 0, dol, 0);
            for (int k = 0; k < 18; k++) if (sz[k] && off[k] + sz[k] <= n) memcpy(dol + off[k], g_mem + (adr[k] & 0x01FFFFFF), sz[k]);
            fwrite(dol, 1, n, o); fclose(o);
            if (argc > 4) { FILE *r = fopen(argv[4], "wb"); if (r) { fwrite(g_mem, 1, 0x01800000, r); fclose(r); } }   /* RAM then (02 #437) */
            unsigned long long changed = 0;
            for (int k = 0; k < 7; k++) for (u32 a = 0; a < sz[k]; a += 4) changed += memcmp(g_mem + (adr[k] & 0x01FFFFFF) + a, orig + (adr[k] & 0x01FFFFFF) + a, 4) != 0;
            printf("CHANGED %llu\n", changed);
            return 0;
        }
        u32 npc = pc + 4;
        if (interp_step(&C, pc, w, &npc)) npc = C.lr;      /* a return (blr): back to the caller */
        pc = npc;
        if (pc < 0x80000000u || pc >= 0x81800000u) { printf("LEFT %08x %llu\n", pc, i); return 1; }
    }
    printf("NOT-PACKED %llu\n", i);
    return 1;
}
'''


def build(d):
    import glob
    src = os.path.join(d, 'h.c')
    open(src, 'w').write(HARNESS)
    rt = [s for s in sorted(glob.glob(os.path.join(ROOT, 'runtime', '*.c'))) if os.path.basename(s) not in ('main.c',)]
    cc, flags, libs, exe = compiler(d)
    r = subprocess.run([cc, '-O2', '-w', '-fno-strict-aliasing', '-fwrapv', '-ffp-contract=off'] + flags +
                       ['-I' + os.path.join(ROOT, 'runtime'), '-o', exe, src] + rt + libs, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError('build: ' + r.stderr[-800:])
    return exe


def compiler(d, win=None):
    ""



    win = (os.name == 'nt') if win is None else win
    if os.environ.get('CC'):
        cc = os.environ['CC']
    elif win:
        import build as _b
        lm = _b.find_toolchain('llvm-mingw')
        cc = os.path.join(lm, 'bin', 'x86_64-w64-mingw32-gcc' + ('.exe' if os.name == 'nt' else '')) if lm else None
        if not cc or not os.path.exists(cc):
            raise RuntimeError('no Windows compiler (toolchain\\llvm-mingw) for the unpack helper')
    else:
        cc = 'gcc'
    if win:
        import build as _b
        sdl = _b.find_toolchain(os.path.join('sdl2', 'SDL2-2.30.9', 'x86_64-w64-mingw32'))
        if not sdl:
            raise RuntimeError('no SDL2 for mingw (toolchain\\sdl2) for the unpack helper')
        return (cc, ['-DNO_PNG', '-DGC_MEM_OUTLINE', '-I' + os.path.join(sdl, 'include')],
                ['-static', os.path.join(sdl, 'lib', 'libSDL2.a')] + _b.SDL_WINLIBS + ['-lm', '-lpthread', '-lwinmm'],
                os.path.join(d, 'dolunpack.exe'))
    return cc, [], ['-lm', '-lpthread', '-lpng', '-ldl'], os.path.join(d, 'dolunpack')


def run(dol, out, max_insns=MAX_INSNS):
    ""
    d = tempfile.mkdtemp(prefix='dolunpack_')
    exe = build(d)
    ram = os.path.join(d, 'ram.bin')
    r = subprocess.run([exe, dol, out, str(max_insns), ram], capture_output=True, text=True, timeout=3600,
                       env=dict(os.environ, INTERP_TRACE='0'))
    t = r.stdout.split()
    extra = 0
    if t[:1] == ['UNPACKED'] and os.path.exists(ram) and os.path.exists(out):
        extra = add_written_code(out, open(ram, 'rb').read())
    import shutil
    shutil.rmtree(d, ignore_errors=True)
    if t[:1] == ['UNPACKED']:
        ch = int(t[t.index('CHANGED') + 1]) if 'CHANGED' in t else 0
        return 'unpacked', int(t[1], 16), int(t[2]), ch + extra
    if t[:1] == ['LEFT']:
        return 'left', int(t[1], 16), int(t[2]), 0
    return 'not packed', 0, int(t[1]) if len(t) > 1 else 0, 0


def add_written_code(path, ram):
    ""




    d = bytearray(open(path, 'rb').read())
    off = list(struct.unpack('>18I', d[0:72])); adr = list(struct.unpack('>18I', d[0x48:0x90])); sz = list(struct.unpack('>18I', d[0x90:0xD8]))
    bss, bsz = struct.unpack('>II', d[0xD8:0xE0])
    secs = sorted((adr[k], adr[k] + sz[k]) for k in range(18) if sz[k]) + ([(bss, bss + bsz)] if bsz else [])
    added = 0
    for k in range(7):
        if not sz[k]:
            continue
        lo = adr[k] + sz[k]
        nxt = min([a for a, _ in secs if a >= lo] + [0x81800000])
        p0, p1 = lo & 0x01FFFFFF, nxt & 0x01FFFFFF
        last = None
        for a in range(p1 - 4, p0 - 4, -4):
            if ram[a:a + 4] != b'\0\0\0\0':
                last = a + 4
                break
        if last is None or last - p0 < 0x100:
            continue
        hi = (last + 31) & ~31
        words = struct.unpack(f'>{(hi - p0) // 4}I', ram[p0:hi])
        ins = sum(1 for w in words if w and (w >> 26) not in (1, 2, 5, 6, 9, 22, 30, 58, 62))
        if ins * 2 < len(words):
            continue
        free = next((j for j in range(7) if not sz[j]), None)
        if free is None:
            break
        fo = (len(d) + 31) & ~31
        d += b'\0' * (fo - len(d)) + ram[p0:hi]
        off[free], adr[free], sz[free] = fo, lo, hi - p0
        added += len(words)
    if added:
        d[0:72] = struct.pack('>18I', *off); d[0x48:0x90] = struct.pack('>18I', *adr); d[0x90:0xD8] = struct.pack('>18I', *sz)
        open(path, 'wb').write(bytes(d))
    return added


def looks_packed(dol):
    ""
    d = open(dol, 'rb').read()
    off = struct.unpack('>18I', d[0:72]); sz = struct.unpack('>18I', d[0x90:0xD8])
    for k in range(7):
        if sz[k] < 0x10000:
            continue
        b = d[off[k]:off[k] + sz[k]]
        bad = sum(1 for i in range(0, len(b) - 3, 4) if (b[i] >> 2) in (1, 2, 5, 6, 9, 22, 30, 58, 62))
        if bad * 50 > len(b) // 4:
            return True
    return False


def main(a):
    if len(a) >= 2 and a[0] == 'check':
        if not looks_packed(a[1]):
            print(f'{a[1]}: not packed (its code sections are instructions)'); return 1
        tmp = tempfile.mktemp(suffix='.dol')
        st = run(a[1], tmp)
        print(f'{a[1]}: {st[0]}' + (f' - it unpacks {st[3]} words and then runs them from {st[1]:08x} ({st[2]} instructions)'
                                     if st[0] == 'unpacked' else ''))
        if os.path.exists(tmp):
            os.remove(tmp)
        return 0 if st[0] == 'unpacked' else 1
    if len(a) >= 3 and a[0] == 'unpack':
        mx = int(a[a.index('--max-insns') + 1]) if '--max-insns' in a else MAX_INSNS
        st = run(a[1], a[2], mx)
        if st[0] != 'unpacked':
            print(f'{a[1]}: {st[0]} - nothing written'); return 1
        print(f'{a[2]}: written - {st[3]} words of code unpacked by the program itself, first run at {st[1]:08x} '
              f'after {st[2]} instructions')
        return 0
    if a and a[0] in ('check', 'unpack'):
        sys.stderr.write(f'dolunpack.py: error: {a[0]} needs more arguments (see dolunpack.py --help)\n'); return 2
    print(__doc__)
    return 2 if a else 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
