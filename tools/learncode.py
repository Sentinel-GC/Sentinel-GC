#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --extra-starts --tag env: -"""











import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)

MAX_WORDS = 4096


def parse(path):
    ""
    starts, codes, seen = {}, [], set()
    try:
        lines = open(path, encoding='utf-8', errors='replace').read().splitlines()
    except OSError:
        return {}, []
    for l in lines:
        p = l.split()
        if not p or p[0].startswith('#'):
            continue
        try:
            if p[0] == 'start' and len(p) == 3 and re.match(r'^[\w.-]{1,31}$', p[1]):
                starts.setdefault(p[1], set()).add(int(p[2], 16))
            elif p[0] == 'code' and len(p) >= 4:
                entry, lo = int(p[1], 16), int(p[2], 16)
                words = [int(x, 16) for x in p[3:]]
                if (0x80000000 <= lo <= entry < lo + 4 * len(words) <= 0x81800000 and not lo & 3 and not entry & 3
                        and len(words) <= MAX_WORDS and (entry, lo, tuple(words)) not in seen):
                    seen.add((entry, lo, tuple(words))); codes.append((entry, lo, words))
        except ValueError:
            continue
    return {k: sorted(v) for k, v in starts.items()}, codes


def parse_blocks(path, limit=16384):
    ""
    out, seen = [], set()
    try:
        lines = open(path, encoding='utf-8', errors='replace').read().splitlines()
    except OSError:
        return []
    for l in lines:
        p = l.split()
        if len(p) < 3 or p[0] != 'block':
            continue
        try:
            pc, words = int(p[1], 16), [int(x, 16) for x in p[2:]]
        except ValueError:
            continue
        if 0x80000000 <= pc < 0x81800000 and not pc & 3 and len(words) <= 128 and (pc, tuple(words)) not in seen:
            seen.add((pc, tuple(words))); out.append((pc, words))
            if len(out) >= limit:
                break
    return out




_BLOCK_STOP = re.compile(r'\breturn\b|\bgoto\b|\bL_[0-9a-f]{8}|\bRS_|IRQCHK|setjmp|ppc_unimpl|call_indirect|c->lr = |ppc_mtmsr|'
                         r'\bf_[0-9a-f]{8}\(|ppc_sc|ppc_rfi|ppc_trap')


def translate_blocks(blocks, log=print):
    ""


    from funcs import Analysis
    from emit import Translator, FuncCtx, Unimpl
    bodies, tabs, regs, n = [], [], [], 0
    for i, (pc, words) in enumerate(blocks):
        img = _Img(pc, words, pc)
        try:
            ana = Analysis(img, log=lambda *a, **k: None)
            ana.find_functions()
            tr = Translator(img, ana, {'hle': {}, 'line_directives': False, 'resume_entries': False})
        except Exception as ex:
            log(f'[learn] block {pc:08x}: not translated ({ex})'); continue
        end = pc + 4 * len(words)
        fc = FuncCtx(tr, pc, end)
        fc.needs_jb = fc.needs_d = False; fc.resume, fc.sj, fc.jt, fc.labels = [], set(), {}, set()
        fc.reach = set(range(pc, end, 4)); fc.fprf = True
        lines, k = [], 0
        for k, w in enumerate(words):
            a = pc + 4 * k
            try:
                code = tr.insn(fc, a, w)
            except (Unimpl, Exception):
                break
            if _BLOCK_STOP.search(code) or fc.needs_jb or fc.sj:
                break
            lines.append(f'  /* {a:08x} {w:08x} */ {code}')
        else:
            k = len(words)
        if k < 2:
            continue
        d = ' unsigned d_;' if fc.needs_d else ''
        bodies.append(f'static u32 jb{i}(Ctx *c) {{\n  u32 t = 0, ea = 0; u64 tt = 0; double d0 = 0, d1 = 0, d2 = 0, d3 = 0;{d} (void)t; (void)ea; (void)tt; '
                      f'(void)d0; (void)d1; (void)d2; (void)d3;\n' + '\n'.join(lines) + f'\n  return 0x{pc + 4 * k:08x}u;\n}}')
        tabs.append(f'static const u32 jw{i}[] = {{{",".join(f"0x{w:08x}u" for w in words[:k])}}};\n'
                    f'static JitBlock jbk{i} = {{.pc = 0x{pc:08x}u, .n = {k}, .words = jw{i}, .fn = jb{i}}};\n')
        regs.append(f'jit_register(&jbk{i});')
        n += 1
    return bodies, tabs, regs, n


def write_blocks(blocks, outdir, log=print):
    ""
    from keepfile import keep
    path = os.path.join(outdir, 'code_blocks.c')
    if not blocks:
        if os.path.exists(path):
            os.remove(path)
        return 0
    os.makedirs(outdir, exist_ok=True)
    bodies, tabs, regs, n = translate_blocks(blocks, log)
    with keep(path) as f:
        f.write('/* v1.88 run-time translation stage 1 (tools/learncode.py from learned_code.txt "block" lines; runtime/jit.c) */\n'
                '#include "ppc.h"\n#include "modules.h"\n\n' + '\n\n'.join(bodies) + '\n\n' + ''.join(tabs)
                + f'__attribute__((constructor)) static void reg_blocks(void) {{ {" ".join(regs)} }}\n')
    return n


class _Img:
    ""
    def __init__(self, lo, words, entry):
        from elfimg import Section
        data = b''.join(w.to_bytes(4, 'big') for w in words)
        self.path = f'learned@{lo:08x}'
        self.sections = [Section('learned', lo, data, len(data), True)]
        self.entry, self.extra_starts, self.remapped = entry, [entry], []

    def section_at(self, a):
        s = self.sections[0]
        return s if s.addr <= a < s.end else None

    def is_exec(self, a):
        return self.section_at(a) is not None

    def read32(self, a):
        s = self.section_at(a)
        if s is None or a + 4 > s.end:
            return None
        return int.from_bytes(s.data[a - s.addr:a - s.addr + 4], 'big')

    def exec_sections(self):
        return self.sections

    def data_sections(self):
        return []


def leaves_through_changed_lr(words):
    ""



    saved = set()
    for w in words:
        if w & 0xFC1FFFFF == 0x7C0802A6:
            saved.add((w >> 21) & 31)
        elif w >> 26 == 32 and (w >> 16) & 31 == 1:
            saved.add((w >> 21) & 31)
        elif w & 0xFC1FFFFF == 0x7C0803A6 and (w >> 21) & 31 not in saved:
            return True
    return False


def calls_before_saving_lr(words, lo, entry):
    ""



    for w in words:
        if w & 0xFC1FFFFF == 0x7C0802A6:
            return False
        op = w >> 26
        if (op in (16, 18) and w & 1) or (op == 19 and w & 1 and ((w >> 1) & 0x3FF) in (16, 528)):
            return True
        if op == 19 and ((w >> 1) & 0x3FF) == 16 and not w & 1:
            return False
    return False


def translate(codes, outdir, log=print):
    ""
    from funcs import Analysis
    from emit import Translator
    from keepfile import keep
    os.makedirs(outdir, exist_ok=True)
    bodies, protos, tables, n, done = [], [], [], 0, []
    for i, (entry, lo, words) in enumerate(codes):
        tag = f'learned{i}'
        if leaves_through_changed_lr(words):
            log(f'[learn] {entry:08x}: left to the interpreter (sets LR from a computed address - a jump, not a function)')
            continue
        if calls_before_saving_lr(words, lo, entry):
            log(f'[learn] {entry:08x}: left to the interpreter (calls before saving LR - the middle of a function, not its start)')
            continue
        img = _Img(lo, words, entry)
        try:
            ana = Analysis(img, log=lambda *a, **k: None)
            funcs = ana.find_functions()
            tr = Translator(img, ana, {'hle': {}, 'line_directives': False})
            text = []
            for a, e in funcs:
                text.append(re.sub(r'\bf_([0-9a-f]{8})\b', lambda m: f'f{tag}_' + m.group(1), tr.translate(a, e)))
        except Exception as ex:
            log(f'[learn] {entry:08x}: not translated ({ex})')
            continue
        bodies += text
        protos += [f'void f{tag}_{a:08x}(Ctx *c);' for a, _ in funcs]
        fe = ', '.join(f'{{0x{a:08x}u, f{tag}_{a:08x}}}' for a, _ in funcs)
        sa = ','.join(f'0x{lo + 4 * k:08x}u' for k in range(len(words)))
        sv = ','.join(f'0x{w:08x}u' for w in words)
        tables.append(f'static const FnEnt ft{i}[] = {{{fe}}};\nstatic const u32 sa{i}[] = {{{sa}}};\nstatic const u32 sv{i}[] = {{{sv}}};\n'
                      f'static GuestModule m{i} = {{.name = "{tag}", .file = "learned_code.txt", .funcs = ft{i}, .nfuncs = {len(funcs)}, '
                      f'.entry = 0x{entry:08x}u, .code_lo = 0x{lo:08x}u, .code_hi = 0x{lo + 4 * len(words):08x}u, .samp_addr = sa{i}, '
                      f'.samp_val = sv{i}, .nsamp = {len(words)}, .exact = 1}};\n')
        n += 1
        done.append(i)
    with keep(os.path.join(outdir, 'funcs.h')) as h:
        h.write('#pragma once\n#include "ppc.h"\n' + '\n'.join(protos) + '\n')
    with keep(os.path.join(outdir, 'code_000.c')) as f:
        f.write('#include "funcs.h"\n\n' + '\n\n'.join(bodies) + '\n')
    with keep(os.path.join(outdir, 'table.c')) as t:
        t.write('/* v1.83 learned code (tools/learncode.py from learned_code.txt): each routine its own exact module */\n'
                '#include "funcs.h"\n#include "modules.h"\n\n' + ''.join(tables))



        regs = ' '.join(f'rt_register_module(&m{i});' for i in done)
        t.write(f'__attribute__((constructor)) static void reg_learned(void) {{ {regs} }}\n')
    return n


def build(path, src, log=print):
    ""

    starts, codes = parse(path)
    blocks = parse_blocks(path)
    out = os.path.join(src, 'learned')
    if not codes and not blocks:
        import shutil
        shutil.rmtree(out, ignore_errors=True)
    else:
        n = translate(codes, out, log)
        log(f'[learn] {n} of {len(codes)} routine(s) the game made at run time translated (src/learned)')
        if blocks or os.path.exists(os.path.join(out, 'code_blocks.c')):
            nb = write_blocks(blocks, out, log)
            log(f'[learn] {nb} of {len(blocks)} hot block(s) of run-time code translated (src/learned/code_blocks.c)')
    if starts:
        log('[learn] functions the scan missed, now translated: ' + ', '.join(f'{m} {len(a)}' for m, a in sorted(starts.items())))
    return starts


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'show':
        st, codes = parse(a[1])
        for m, xs in sorted(st.items()):
            print(f'{m}: {len(xs)} missed function(s): ' + ' '.join(f'{x:08x}' for x in xs[:20]))
        for e, lo, w in codes:
            print(f'run-time code at {e:08x} ({4 * len(w)} bytes from {lo:08x})')
        return 0
    if len(a) >= 3 and a[0] == 'build':
        build(a[1], a[2]); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main())
