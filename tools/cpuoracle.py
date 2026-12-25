#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dolphin --forms --fpscr --keep --n --out --rounds --seed env: -"""


















import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'audit'))
import dolphindiff as dd

WIN = 0x80400000
WSZ = 0x1000
CODE = 0x80300000
STATE = 4 * 32 + 8 * 32 + 8 * 32 + 8 + 4 * 6 + 4 * 8
PS_NAMES = {(4, 18): 'ps_div', (4, 20): 'ps_sub', (4, 21): 'ps_add', (4, 23): 'ps_sel', (4, 24): 'ps_res',
            (4, 25): 'ps_mul', (4, 26): 'ps_rsqrte', (4, 28): 'ps_msub', (4, 29): 'ps_madd', (4, 30): 'ps_nmsub',
            (4, 31): 'ps_nmadd', (4, 10): 'ps_sum0', (4, 11): 'ps_sum1', (4, 12): 'ps_muls0', (4, 13): 'ps_muls1',
            (4, 14): 'ps_madds0', (4, 15): 'ps_madds1', (4, 6): 'psq_lx', (4, 7): 'psq_stx', (4, 38): 'psq_lux',
            (4, 39): 'psq_stux', (4, 40): 'ps_neg', (4, 72): 'ps_mr', (4, 136): 'ps_nabs', (4, 264): 'ps_abs',
            (4, 528): 'ps_merge00', (4, 560): 'ps_merge01', (4, 592): 'ps_merge10', (4, 624): 'ps_merge11',
            (4, 0): 'ps_cmpu0', (4, 32): 'ps_cmpo0', (4, 64): 'ps_cmpu1', (4, 96): 'ps_cmpo1',
            (56, None): 'psq_l', (57, None): 'psq_lu', (60, None): 'psq_st', (61, None): 'psq_stu'}

HARNESS = r'''
#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
const u32 g_dsi_handler_ptr = 0x80000F00u;
#include "modules.h"
const u32 g_entry = 0; const FnEnt g_func_table[1]; const unsigned g_func_count = 0;
const char g_engine_version[] = "cpuoracle"; extern Ctx *g_ctx;
%(funcs)s
typedef void (*TF)(Ctx *);
static const TF tf[] = {%(tf)s};
static const signed char tmem[] = {%(tmem)s};   /* -1: no memory access; else the index register (rB) or 32 = none */
static u64 rs;
static u64 rnd(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return rs; }
static double rdbl(void) {
    float f; u32 b;
    switch (rnd() %% 9) {
    case 0: return (double)(float)((s64)(rnd() %% 20001) - 10000) / 128.0;
    case 1: return (double)(s32)rnd() / 65536.0;
    case 2: b = (u32)rnd() & 0xBFFFFFFFu; memcpy(&f, &b, 4); return f;
    case 3: return 0.0;
    case 4: return -(double)(rnd() %% 1000) - 0.5;
    case 5: b = (u32)rnd() & 0x807FFFFFu; memcpy(&f, &b, 4); return f;           /* single denormal */
    case 6: return (double)((s64)(rnd() %% 2001) - 1000) * 1e-39;                /* tiny (02 #286) */
    case 7: return (double)((s64)(rnd() %% 2001) - 1000) * 1.0e-20;
    default: return (double)(rnd() %% 100000) * 0.001;
    }
}
static void setup(Ctx *c, int mem) {
    memset(c, 0, sizeof *c);
    for (int i = 0; i < 32; i++)       /* a memory form: every register points into the window (rB a small offset) */
        c->r[i] = (mem >= 0 || (rnd() & 1)) ? 0x80400000u + 0x400u + ((u32)rnd() %% 0x800u & ~3u) : (u32)rnd();
    if (mem >= 0 && mem < 32) c->r[mem] = (u32)rnd() %% 0x100u & ~3u;
    for (int i = 0; i < 32; i++) { c->f[i] = rdbl(); c->ps1[i] = rdbl(); }
    for (int i = 0; i < 8; i++) c->cr[i] = (u8)(rnd() & 15);
    c->xer_so = rnd() & 1; c->xer_ov = rnd() & 1; c->xer_ca = rnd() & 1; c->xer_bc = rnd() & 0x7F;
    c->ctr = (u32)rnd(); c->lr = 0x80000F00u; c->fpscr = (u32)rnd() & 0x00000007u;    /* NI + RN random, no enables */
    c->msr = 0x2032u;
    for (int i = 0; i < 8; i++) {
        static const u32 ty[5] = {0, 4, 5, 6, 7};
        c->spr[912 + i] = (ty[rnd() %% 5] << 16) | (((u32)rnd() & 63) << 24) | ty[rnd() %% 5] | (((u32)rnd() & 63) << 8);
    }
}
static void dump(FILE *f, const Ctx *c) {
    fwrite(c->r, 4, 32, f); fwrite(c->f, 8, 32, f); fwrite(c->ps1, 8, 32, f); fwrite(c->cr, 1, 8, f);
    u32 x[6] = {c->xer_so, c->xer_ov, c->xer_ca, c->xer_bc, c->ctr, c->fpscr}; fwrite(x, 4, 6, f);
    fwrite(&c->spr[912], 4, 8, f);
}
int main(int argc, char **argv) {
    g_mem = calloc(1, 0x02000000);
    { void fma_init(void); fma_init(); }   /* the engine's FMA choice (the CPU instruction honours the rounding mode) */
    int rounds = atoi(argv[2]); u64 seed = strtoull(argv[3], 0, 10);
    FILE *f = fopen(argv[1], "wb");
    static Ctx A; static u8 mem0[0x1000];
    int n = (int)(sizeof tf / sizeof tf[0]);
    for (int i = 0; i < n; i++)
        for (int r = 0; r < rounds; r++) {
            rs = seed * 1000003ull + (u64)i * 977ull + (u64)r * 31ull + 1;
            for (u32 k = 0; k < 0x1000; k++) mem0[k] = (u8)rnd();
            setup(&A, tmem[i]);
            memcpy(g_mem + 0x00400000, mem0, 0x1000);
            dump(f, &A); fwrite(mem0, 1, 0x1000, f);
            g_ctx = &A; ppc_fpscr_sync(&A); tf[i](&A); ppc_fpscr_sync(&A);
            { Ctx z; memset(&z, 0, sizeof z); z.fpscr = 0; ppc_fpscr_sync(&z); }   /* back to IEEE for the harness */
            dump(f, &A); fwrite(g_mem + 0x00400000, 1, 0x1000, f);
        }
    fclose(f);
    return 0;
}
'''


def parse_state(b):
    o = 0
    r = struct.unpack_from('<32I', b, o); o += 128
    f0 = struct.unpack_from('<32Q', b, o); o += 256
    f1 = struct.unpack_from('<32Q', b, o); o += 256
    cr = b[o:o + 8]; o += 8
    so, ov, ca, bc, ctr, fpscr = struct.unpack_from('<6I', b, o); o += 24
    gqr = struct.unpack_from('<8I', b, o)
    return {'r': list(r), 'f0': list(f0), 'f1': list(f1), 'cr': list(cr), 'so': so, 'ov': ov, 'ca': ca, 'bc': bc,
            'ctr': ctr, 'fpscr': fpscr, 'gqr': list(gqr)}


def names(words):
    ""
    out = {}
    d = tempfile.mkdtemp(prefix='oracle_dis_')
    b = os.path.join(d, 'w.bin'); o = os.path.join(d, 'w.o')
    open(b, 'wb').write(b''.join(struct.pack('>I', w) for w in words))
    try:
        subprocess.run(['llvm-objcopy-18', '-I', 'binary', '-O', 'elf32-powerpc', '--rename-section=.data=.text,code', b, o],
                       capture_output=True, check=True)
        t = subprocess.run(['llvm-objdump-18', '-d', '--triple=powerpc', '--mcpu=750', o], capture_output=True, text=True).stdout
        for line in t.splitlines():
            m = re.match(r'\s*([0-9a-f]+):\s+(?:[0-9a-f]{2} ){4}\s*(\S+)', line)
            if m:
                out[words[int(m.group(1), 16) // 4]] = m.group(2)
    except (OSError, subprocess.CalledProcessError):
        pass
    for w in words:
        op = w >> 26
        if op == 4:
            xo5, xo6, xo10 = (w >> 1) & 31, (w >> 1) & 63, (w >> 1) & 0x3FF
            nm = PS_NAMES.get((4, xo6)) if xo6 in (6, 7, 38, 39) else PS_NAMES.get((4, xo5)) if 10 <= xo5 <= 31 \
                else PS_NAMES.get((4, xo10))
            out[w] = nm or f'op4/{xo10}'
        elif op in (56, 57, 60, 61):
            out[w] = PS_NAMES[(op, None)]
        out.setdefault(w, f'op{op}')
    return out


def main():
    a = sys.argv[1:]
    if not a or '-h' in a or '--help' in a or a[0] != 'run':
        print(__doc__); return 0 if ('-h' in a or '--help' in a) else 2
    a = a[1:]
    n = int(dd.opt(a, '--n', '3')); rounds = int(dd.opt(a, '--rounds', '2')); seed = int(dd.opt(a, '--seed', '1965'))
    exe = dd.opt(a, '--dolphin', dd.DOLPHIN); out = dd.opt(a, '--out') or tempfile.mkdtemp(prefix='cpuoracle_')
    only = [int(x) for x in dd.opt(a, '--forms', '').split(',') if x]
    fpscr_too = '--fpscr' in a
    os.makedirs(out, exist_ok=True)
    if not os.path.exists(exe):
        sys.exit(f'cpuoracle: no Dolphin at {exe} (notes 16 "dolphindiff.py")')
    t0 = time.time()
    import interptest
    import emit

    class Ana:
        words, starts, jumptables = {}, set(), {}

    class FC:
        start, end, jt, fprf = 0x80001000, 0x80001004, {}, False
    tr = emit.Translator(None, Ana(), {'hle': {}})
    rng = random.Random(seed)
    tests = []
    for op, xos in interptest.forms():
        if only and op not in only:
            continue
        for xo in (xos or [None]):
            got = 0
            for _ in range(n * 10):
                w = interptest.word(op, xo, rng)
                w = small_disp(w, rng)
                try:
                    code = tr.insn(FC(), 0x80001000, w)
                except Exception:
                    continue
                if any(k in code for k in interptest.SKIP) or 'c->lr' in code or not_gekko(w):
                    continue
                tests.append((w, code)); got += 1
                if got >= n:
                    break
    src = os.path.join(out, 'h.c')
    funcs = '\n'.join(f'static void t{i}(Ctx *c) {{ u32 t, ea; u64 tt; double d0, d1, d2, d3; (void)t; (void)ea; (void)tt; '
                      f'(void)d0; (void)d1; (void)d2; (void)d3; {code} }}' for i, (w, code) in enumerate(tests))
    open(src, 'w').write(HARNESS % {'funcs': funcs, 'tf': ','.join(f't{i}' for i in range(len(tests))),
                                    'tmem': ','.join(str(memform(w)) for w, _ in tests)})
    import glob
    rt = [s for s in sorted(glob.glob(os.path.join(ROOT, 'runtime', '*.c'))) if os.path.basename(s) != 'main.c']
    hx = os.path.join(out, 'h')
    r = subprocess.run(['gcc', '-O2', '-w', '-fno-strict-aliasing', '-fwrapv', '-ffp-contract=off', '-I' + os.path.join(ROOT, 'runtime'),
                        '-o', hx, src] + rt + ['-lm', '-lpthread', '-lpng', '-ldl'], capture_output=True, text=True)
    if r.returncode:
        print('cpuoracle: harness build failed\n' + r.stderr[-2000:]); return 2
    stf = os.path.join(out, 'sentinel.bin')
    subprocess.run([hx, stf, str(rounds), str(seed)], check=True, timeout=600)
    data = open(stf, 'rb').read()
    rec = STATE + WSZ
    print(f'cpuoracle: {len(tests)} instruction words x {rounds} = {len(tests) * rounds} cases; Sentinel side done '
          f'({time.time() - t0:.0f} s)', flush=True)

    info0 = {'dol': os.path.join(ROOT, 'tools', 'dolphin', 'oracle.dol'), 'guest': CODE}
    make_dol(info0['dol'])
    dpre = os.path.join(out, 'dolphin'); os.makedirs(dpre, exist_ok=True)
    open(os.path.join(dpre, 'ram_pre.bin'), 'wb').write(bytes(dd.MEM))
    open(os.path.join(dpre, 'ctx_pre.bin'), 'wb').write(bytes(dd.CTX_SIZE))
    g, p = dd.start_call(dpre, exe, info0)
    nm = names([w for w, _ in tests])
    results = {}; known = {}
    try:
        code = b''.join(struct.pack('>2I', w, 0x4E800020) for w, _ in tests)
        g.reg(65, 0x2032)
        rr = g.cmd(f'M{CODE:x},{len(code):x}:' + code.hex()); print('  code write:', rr, flush=True)
        for i, (w, _c) in enumerate(tests):
            for rd in range(rounds):
                k = i * rounds + rd
                b0 = data[(2 * k) * rec:(2 * k) * rec + rec]; b1 = data[(2 * k + 1) * rec:(2 * k + 1) * rec + rec]
                s0, s1 = parse_state(b0[:STATE]), parse_state(b1[:STATE])
                rr = g.cmd(f'M{WIN:x},{WSZ:x}:' + b0[STATE:].hex())
                if rr != 'OK': print('  window write:', rr, flush=True)
                crv = 0
                for j in range(8):
                    crv |= (s0['cr'][j] & 15) << (28 - 4 * j)
                xer0 = (s0['so'] << 31) | (s0['ov'] << 30) | (s0['ca'] << 29) | (s0['bc'] & 0x7F)
                rr = g.cmd('G' + pack_state(s0['r'], s0['f0'], s0['f1'], [CODE + 8 * i, 0x2032, crv, dd.RET, s0['ctr'],
                                                                        xer0, s0['fpscr']], s0['gqr']))
                if rr != 'OK':
                    raise RuntimeError(f'state write: {rr}')
                tc = time.time(); pc = dd.cont(g, 300)
                if time.time() - tc > 5: print(f"  slow continue: {time.time() - tc:.0f} s at test {i}", flush=True)
                why = None
                if pc != dd.RET:
                    why = f'Dolphin stopped at {pc:08x} (exception?)'
                else:
                    gr, f0, f1, sp7, _gq = unpack_state(g.cmd('g'))
                    crd, xer, ctr, fps = sp7[2], sp7[5], sp7[4], sp7[6]
                    mr = g.cmd(f'm{WIN:x},{WSZ:x}')
                    if not re.fullmatch(r'[0-9a-fA-F]+', mr or ''):
                        print('  odd memory reply:', (mr or '')[:80], flush=True); mr = g.cmd(f'm{WIN:x},{WSZ:x}')
                    mem = bytes.fromhex(mr)
                    fp_rc = (w >> 26) in (59, 63, 4) and (w & 1)
                    for j in range(32):
                        if gr[j] != s1['r'][j]:
                            why = f'r{j}: Sentinel {s1["r"][j]:08x} Dolphin {gr[j]:08x}'; break
                    if not why:
                        for j in range(32):
                            if f0[j] != s1['f0'][j]:
                                why = f'f{j}: Sentinel {fmt(s1["f0"][j])} Dolphin {fmt(f0[j])}'; break
                            if f1[j] != s1['f1'][j]:
                                why = f'ps1 f{j}: Sentinel {fmt(s1["f1"][j])} Dolphin {fmt(f1[j])}'; break
                    if not why:
                        for j in range(8):
                            dv = (crd >> (28 - 4 * j)) & 15
                            if j == 1 and fp_rc and not fpscr_too:
                                continue
                            if dv != s1['cr'][j]:
                                why = f'cr{j}: Sentinel {s1["cr"][j]:x} Dolphin {dv:x}'; break
                    if not why and ((xer >> 29) & 7) != (s1['so'] << 2 | s1['ov'] << 1 | s1['ca']):
                        why = f'xer so/ov/ca: Sentinel {s1["so"]}{s1["ov"]}{s1["ca"]} Dolphin {(xer >> 29) & 7:03b}'
                    if not why and ctr != s1['ctr']:
                        why = f'ctr: Sentinel {s1["ctr"]:08x} Dolphin {ctr:08x}'
                    if not why and mem != b1[STATE:]:
                        o = next(x for x in range(WSZ) if mem[x] != b1[STATE + x])
                        why = f'memory {WIN + o:08x}: Sentinel {b1[STATE + o]:02x} Dolphin {mem[o]:02x}'
                    if not why and fpscr_too and fps != s1['fpscr']:
                        why = f'fpscr: Sentinel {s1["fpscr"]:08x} Dolphin {fps:08x}'
                    if why:
                        why += f' (FPSCR in: NI {s0["fpscr"] >> 2 & 1} RN {s0["fpscr"] & 3})'
                        kd = known_divergence(w, why, s0)
                        if kd:
                            known.setdefault(kd, 0); known[kd] += 1; why = None
                done_n = i * rounds + rd + 1
                if done_n % 50 == 0:
                    print(f'  {done_n}/{len(tests) * rounds} cases ({time.time() - t0:.0f} s)', flush=True)
                if why:
                    with open(os.path.join(out, 'diffs_so_far.txt'), 'a') as lf:
                        lf.write(f'{nm[w]} {w:08x}: {why}\n')
                rr = results.setdefault(nm[w], {'cases': 0, 'diff': 0, 'first': None, 'words': set()})
                rr['cases'] += 1; rr['words'].add(w)
                if why:
                    rr['diff'] += 1
                    if not rr['first']:
                        rr['first'] = f'{w:08x}: {why}'
    finally:
        dd.stop(g, p)
    bad = {k: v for k, v in results.items() if v['diff']}
    rep = [f'cpuoracle: {len(results)} instructions, {sum(v["cases"] for v in results.values())} cases - '
           f'{len(bad)} instruction(s) DIFFER from Dolphin' + (' (FPSCR compared too)' if fpscr_too else ''), '']
    for k in sorted(results, key=lambda x: (-results[x]['diff'], x)):
        v = results[k]
        rep.append(f'{k:12s} {"DIFF" if v["diff"] else "PASS"} {v["diff"]}/{v["cases"]}' + (f'   {v["first"]}' if v['first'] else ''))
    for kd, nk in known.items():
        rep.append(f'known (not counted, {nk} case(s)): {kd}')
    open(os.path.join(out, 'oracle.txt'), 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep[:1] + [x for x in rep[2:] if ' DIFF ' in x][:40]))
    print(f'cpuoracle: report {out}/oracle.txt ({time.time() - t0:.0f} s)')
    if '--keep' not in a:
        for x in ('sentinel.bin', 'h'):
            try:
                os.remove(os.path.join(out, x))
            except OSError:
                pass
    return 1 if bad else 0


X31_MEM = {23, 87, 279, 343, 534, 790, 55, 119, 311, 375, 151, 215, 407, 662, 918, 183, 247, 439, 535, 567, 599, 631, 663,
           695, 727, 759, 983, 1014, 533, 661, 597, 725, 20, 150, 86, 54, 278, 246}


def memform(w):
    ""
    op = w >> 26
    if 32 <= op <= 57 or op in (60, 61):
        return 32
    if op == 31 and ((w >> 1) & 0x3FF) in X31_MEM:
        return 32 if ((w >> 1) & 0x3FF) in (597, 725) else (w >> 11) & 31
    if op == 4 and ((w >> 1) & 63) in (6, 7, 38, 39):
        return (w >> 11) & 31
    if op == 4 and ((w >> 1) & 0x3FF) == 1014:
        return (w >> 11) & 31
    return -1


def not_gekko(w):
    ""

    op, xo5, xo9 = w >> 26, (w >> 1) & 31, (w >> 1) & 0x1FF
    xo10 = (w >> 1) & 0x3FF
    return ((op in (59, 63) and xo5 == 22) or (op == 63 and xo5 == 24) or (op == 31 and xo9 in (75, 11) and (w >> 10) & 1)
            or (op == 31 and xo10 in X31_MEM and w & 1))


KNOWN = {
    'addme_subfme_ca': 'addme / subfme with XER[CA] = 1: the architecture (and Dolphin\'s JIT, adc -1) carries out '
                       'always; Dolphin\'s interpreter computes Helper_Carry(a, carry - 1) = no carry - Sentinel follows '
                       'the architecture',
    'default_nan': 'invalid operation (0/0, inf-inf ...): the console makes the default NaN 7FF8000000000000, the PC '
                   'FFF8000000000000 (sign bit only) - open item, notes 02 #291',
}


def known_divergence(w, why, s0):
    op, xo9 = w >> 26, (w >> 1) & 0x1FF
    if op == 31 and xo9 in (232, 234) and s0['ca'] == 1 and why.startswith('xer so/ov/ca') and \
            why[why.index('Sentinel ') + 9:why.index('Sentinel ') + 11] == why[why.index('Dolphin ') + 8:why.index('Dolphin ') + 10]:
        return KNOWN['addme_subfme_ca']
    if 'Sentinel fff8000000000000' in why and 'Dolphin 7ff8000000000000' in why:
        return KNOWN['default_nan']
    return None


def pack_state(r, f0, f1, sp7, gqr):
    ""
    return (''.join(f'{x:08x}' for x in r) + ''.join(f'{x:016x}' for x in f0) + ''.join(f'{x:016x}' for x in f1) +
            ''.join(f'{x:08x}' for x in sp7) + ''.join(f'{x:08x}' for x in gqr))


def unpack_state(h):
    if len(h) < 32 * 8 + 64 * 16 + 15 * 8:
        raise RuntimeError(f'short state reply ({len(h)} chars: an unpatched Dolphin? notes 16 "dolphindiff.py")')
    o = 0
    r = [int(h[o + 8 * i:o + 8 * i + 8], 16) for i in range(32)]; o += 256
    f0 = [int(h[o + 16 * i:o + 16 * i + 16], 16) for i in range(32)]; o += 512
    f1 = [int(h[o + 16 * i:o + 16 * i + 16], 16) for i in range(32)]; o += 512
    sp7 = [int(h[o + 8 * i:o + 8 * i + 8], 16) for i in range(7)]; o += 56
    gq = [int(h[o + 8 * i:o + 8 * i + 8], 16) for i in range(8)]
    return r, f0, f1, sp7, gq


def small_disp(w, rng):
    ""



    op = w >> 26
    if 32 <= op <= 55:
        if (w >> 16) & 31 == 0:
            w |= 1 << 16
        return (w & ~0xFFFF) | ((rng.randrange(-0x40, 0x40) * 8) & 0xFFFF)
    if (op == 31 and ((w >> 1) & 0x3FF) in X31_MEM) or (op == 4 and ((w >> 1) & 63) in (6, 7, 38, 39)):
        if (w >> 16) & 31 == 0:
            w |= 1 << 16
        if (w >> 16) & 31 == (w >> 21) & 31:
            w = (w & ~(31 << 16)) | ((((w >> 21) & 31) % 31 + 1) << 16)
        if (w >> 11) & 31 == (w >> 16) & 31:
            w = (w & ~(31 << 11)) | ((((w >> 16) & 31) % 31 + 1) << 11)
            if (w >> 11) & 31 == (w >> 21) & 31:
                w = (w & ~(31 << 11)) | ((((w >> 11) & 31) % 31 + 1) << 11)
        return w
    if op in (56, 57, 60, 61):
        if (w >> 16) & 31 == 0:
            w |= 1 << 16
        return (w & ~0xFFF) | ((rng.randrange(-0x40, 0x40) * 8) & 0xFFF)
    return w


def fmt(bits):
    d = struct.unpack('<d', struct.pack('<Q', bits))[0]
    return f'{bits:016x} ({d:.9g})'


def make_dol(path):
    ""
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    h = bytearray(0x100)
    struct.pack_into('>I', h, 0, 0x100); struct.pack_into('>I', h, 72, 0x80003100); struct.pack_into('>I', h, 144, 0x100)
    struct.pack_into('>I', h, 224, 0x80003100)
    body = struct.pack('>I', 0x48000000) * 64
    open(path, 'wb').write(bytes(h) + body)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
