"""Part of Sentinel GC (see README.md). usage: options:  env: -"""





import re
from funcs import sext, branch_target

LR_SPR, CTR_SPR, XER_SPR = 8, 9, 1


class Unimpl(Exception):
    pass


def ra0(a):
    return f'R({a})' if a else '0'


def mask32(mb, me):
    if mb <= me:
        m = ((0xFFFFFFFF >> mb) & (0xFFFFFFFF << (31 - me))) & 0xFFFFFFFF
    else:
        m = ((0xFFFFFFFF >> mb) | (0xFFFFFFFF << (31 - me))) & 0xFFFFFFFF
    return m


REPORT_KINDS = {'report': 0, 'panic': 1, 'gaveup': 2}
VALUE_HOOKS = {'rt_ws_aspect', 'rt_ws_halftan', 'rt_ws_footangle', 'rt_ws_try'}
CTX_HOOKS = {'rt_n64_projection', 'rt_n64_tlut', 'rt_n64_rdptri', 'rt_rel_capture'}


GX_ST_SIZE = {'wr32': 4, 'wr16': 2, 'wr8': 1}


class FuncCtx:
    def __init__(self, tr, start, end):
        self.tr, self.start, self.end = tr, start, end










SS_SITE_DERIVED = re.compile(r'R\((\d+)\) = (?:rd32\(R\(1\) \+ 0x00000000u\)|R\(1\) \+ 0x[0-9a-f]{8}u|R\(1\) \| R\(1\));')
SS_JUMP_TOKEN = re.compile(r'@SSJ\{([^@]*)\}@')
SS_JUMP_TOKEN_CALL = re.compile(r'@SSJ\{([^@]*)\}@((?:RS_[0-9a-f]+: )?)(.*?) return;')


def ss_site_kind(w):
    ""

    op = w >> 26
    rd, ra, rb = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
    if op in (32, 33, 14, 15) and rd == 1 and ra != 1:
        return (ra,) if ra else ()
    if op == 31:
        xo = (w >> 1) & 0x3FF
        if xo in (23, 55, 266) and rd == 1 and 1 not in (ra, rb):
            return tuple(r for r in (ra, rb) if r)
        if xo == 444 and ra == 1 and rd != 1 and rb != 1:
            return tuple(sorted({rd, rb}))
    return None


def ss_sites(reach, words, labels, codes, back=48):
    ""


    out, const = [], []
    for pc in sorted(reach):
        regs = ss_site_kind(words[pc])
        if regs is None:
            continue
        if not regs:
            const.append(pc)
            continue
        derived = bool(regs)
        for r in regs:
            ok, p = False, pc
            while p not in labels and pc - p < 4 * back:
                p -= 4
                if p not in reach:
                    break
                code = codes.get(p, '')
                if 'c->lr = 0x' in code or 'call_indirect' in code or 'return;' in code or 'goto ' in code:
                    break
                if re.search(rf'(?<![\w.])R\({r}\) = ', code):
                    m = SS_SITE_DERIVED.search(code)
                    ok = bool(m and int(m.group(1)) == r)
                    break
            if not ok:
                derived = False
                break
        if not derived:
            out.append(pc)






    if const and (out or any(w >> 26 == 46 and ((w >> 21) & 31) <= 1 for w in (words[p] for p in reach))):
        out = sorted(out + const)
    return out


def eh_transfer_funcs(words, funcs):
    ""




    out = set()
    for a, e in funcs:
        lmw = sp = mtlr = frame = blr = False
        for pc in range(a, min(e, a + 4 * 96), 4):
            w = words.get(pc)
            if w is None:
                break
            op, rd, ra = w >> 26, (w >> 21) & 31, (w >> 16) & 31
            if op == 37 and rd == 1 and ra == 1:
                frame = True
            elif op == 46 and rd == 13 and ra != 1:
                lmw = True
            elif op == 32 and rd == 1 and ra != 1:
                sp = True
            elif (w & 0xFC1FFFFF) == 0x7C0803A6:
                mtlr = True
            elif w == 0x4E800020:
                blr = True
                break
        if lmw and sp and mtlr and blr and not frame:
            out.add(a)
    return out


def ss_fill(text, on):
    ""
    if not on:
        return SS_JUMP_TOKEN.sub('', text.replace('@SSR@', ''))
    text = text.replace('@SSR@', 'if (ss_on_ && g_ss_n) rt_ss_ret(c, ss_old_); ')





    def jump(m):
        lab, call = m.group(2), m.group(3)
        return (f'if (ss_on_ && (g_ss_n || (u32)(R(1) - ss_old_ + 0x10000u) > 0x20000u) && rt_ss_jump(c, ss_old_, {m.group(1)}, ss_lr_in_)) '
                f'{{ u32 to_ = rt_ss_take_to(); if (to_ && to_ != ss_lr_in_) call_indirect(c, to_); return; }} {lab}{call} return;')
    return SS_JUMP_TOKEN_CALL.sub(jump, text)


class Translator:
    def __init__(self, img, ana, config=None):
        self.img, self.ana = img, ana
        config = config or {}
        self.hle = {int(k, 16): v for k, v in config.get('hle', {}).items()}
        self.savectx = int(config['savecontext'], 16) if 'savecontext' in config else None
        self.resume_entries = config.get('resume_entries', True)


        self.setjmp = int(config['setjmp'], 16) if config.get('setjmp') else None
        self.line_directives = bool(config.get('line_directives'))




        self.gx_direct = bool(config.get('gx_store_direct'))




        self.vhooks = {}
        for k, v in (config.get('value_hooks') or {}).items():
            if v.get('fn') not in VALUE_HOOKS or not (0 <= int(v.get('fpr', -1)) < 32):
                raise ValueError(f'value_hooks {k}: unknown function {v.get("fn")!r} or register {v.get("fpr")!r} (known: {sorted(VALUE_HOOKS)})')
            self.vhooks[int(k, 16)] = (int(v['fpr']), v['fn'])



        self.rhooks, self.rhooks_skipped = {}, []
        for k, v in (config.get('report_hooks') or {}).items():
            kind, expect = (v.get('kind'), v.get('expect')) if isinstance(v, dict) else (v, None)
            if kind not in REPORT_KINDS:
                raise ValueError(f'report_hooks {k}: unknown kind {kind!r} (known: {sorted(REPORT_KINDS)})')
            a = int(str(k), 16)
            if expect is not None and ana.words.get(a) != int(str(expect), 16):
                self.rhooks_skipped.append(a); continue
            self.rhooks[a] = REPORT_KINDS[kind]



        self.chooks, self.chooks_skipped = {}, []
        for h in (config.get('ctx_hooks') or []):
            if h.get('fn') not in CTX_HOOKS:
                raise ValueError(f'ctx_hooks {h.get("addr")}: unknown function {h.get("fn")!r} (known: {sorted(CTX_HOOKS)})')
            a = int(str(h['addr']), 16)
            if any(ana.words.get(int(str(k), 16)) != int(str(v), 16) for k, v in (h.get('expect_words') or {}).items()):
                self.chooks_skipped.append(a); continue
            self.chooks[a] = h['fn']






        self.cswitch, self.cswitch_skipped = {}, []
        for h in (config.get('cheat_switches') or []):
            a = int(str(h['addr']), 16); w = ana.words.get(a)
            if w is None or w != int(str(h['expect']), 16) or (w >> 26) not in (14, 15) or (w >> 16) & 31 or (w >> 21) & 31 != int(h['gpr']):
                self.cswitch_skipped.append(a); continue
            self.cswitch[a] = (int(h['gpr']), int(str(h['word']), 16))








        self.ccall, self.ccall_skipped = {}, []
        for h in (config.get('cheat_calls') or []):
            a = int(str(h['addr']), 16)
            if ana.words.get(a) != int(str(h['expect']), 16):
                self.ccall_skipped.append(a); continue
            regs = {}
            for k, v in (h.get('regs') or {}).items():
                v = str(v)
                regs[int(k)] = ('r', int(v[1:])) if v[:1] == 'r' else ('n', int(v, 0))
                if not (0 <= int(k) <= 31) or (regs[int(k)][0] == 'r' and not 0 <= regs[int(k)][1] <= 31):
                    raise ValueError(f'cheat_calls {h["addr"]}: register {k} / {v} out of range')
            lp = h.get('loop') or {'gpr': 0, 'from': 0, 'to': 1}
            self.ccall[a] = (int(str(h['word']), 16), int(str(h['fn']), 16), regs,
                             (int(lp['gpr']), int(lp['from']), int(lp['to'])) if h.get('loop') else None)
        self.words = ana.words
        self.starts = ana.starts
        self.eh_xfer = set()
        self.stats = {'unimpl': {}, 'indirect_targets': 0, 'odd_branch': 0}


        self.rel = config.get('rel')
        self.dol_calls = set()

    def cheat_call_code(self, pc):
        ""



        wd, fn, regs, lp = self.ccall[pc]
        sets = ''.join(f' c->r[{k}] = ' + (f'_sv.r[{v[1]}]' if v[0] == 'r' else f'0x{v[1] & 0xffffffff:08x}u') + ';'
                       for k, v in sorted(regs.items()))
        loop_set = f' c->r[{lp[0]}] = _i;' if lp else ''
        lo, hi = (lp[1], lp[2]) if lp else (0, 1)
        return (f'{{ if (rd32(0x{wd:08x}u)) {{ extern void call_indirect(Ctx *, u32); Ctx _sv; '
                f'__builtin_memcpy(&_sv, c, __builtin_offsetof(Ctx, sr)); '
                f'for (u32 _i = {lo}u; _i < {hi}u; _i++) {{{sets}{loop_set} c->lr = (0x{pc:08x}u); '
                f'call_indirect(c, 0x{fn:08x}u); __builtin_memcpy(c->r, _sv.r, sizeof c->r); }} '
                f'__builtin_memcpy(c, &_sv, __builtin_offsetof(Ctx, sr)); }} }}')


    def flow(self, pc, w):
        ""
        op = w >> 26
        if op == 18:
            t, _ = branch_target(w, pc)
            return (not (w & 1)), ([] if w & 1 else [t])
        if op == 16:
            t, _ = branch_target(w, pc)
            bo = (w >> 21) & 31
            if w & 1:
                return False, []
            return ((bo & 0x14) == 0x14), [t]
        if op == 19:
            xo = (w >> 1) & 0x3FF
            bo = (w >> 21) & 31
            if xo in (16, 528):
                if w & 1:
                    return False, []
                return ((bo & 0x14) == 0x14), []
            if xo == 50:
                t = self.static_srr0(pc)
                return True, ([t] if t is not None else [])
        return False, []

    def static_srr0(self, pc):
        ""
        reg = None
        for back in range(1, 10):
            w = self.words.get(pc - 4 * back)
            if w is None:
                return None
            if reg is None:
                if w >> 26 == 31 and ((w >> 1) & 0x3FF) == 467 and (((w >> 16) & 31) | (((w >> 11) & 31) << 5)) == 26:
                    reg = (w >> 21) & 31
                    lo = None
                continue
            op = w >> 26
            if op in (24, 14) and lo is None:
                rd, ra = ((w >> 16) & 31, (w >> 21) & 31) if op == 24 else ((w >> 21) & 31, (w >> 16) & 31)
                if rd == reg and ra == reg:
                    lo = (w & 0xFFFF) if op == 24 else sext(w & 0xFFFF, 16)
                    continue
            if op == 15 and ((w >> 21) & 31) == reg and lo is not None:
                return (((w & 0xFFFF) << 16) + lo) & 0xFFFFFFFF
        return None

    def jump_in(self, fc):
        ""


        return (f'ppc_jump_in(c, c->ctr, 0x{fc.start:08x}u, 0x{fc.end - fc.start:x}u, lr_in_);')

    def cond(self, bo, bi):
        pre = ''
        parts = []
        if not bo & 4:
            pre = 'c->ctr--; '
            parts.append('c->ctr==0' if bo & 2 else 'c->ctr!=0')
        if not bo & 16:
            parts.append(('' if bo & 8 else '!') + f'CRB({bi})')
        return pre, (' && '.join(parts) if parts else '1')

    def jump(self, fc, t, pc=None):
        ""
        if fc.start <= t < fc.end:
            if pc is not None and t <= pc:
                return f'{self.idle_mark(fc, t, pc)}IRQCHKP(0x{pc:08x}u); goto L_{t:08x};'
            return f'goto L_{t:08x};'
        if t in self.starts:
            return f'@SSJ{{0x{t:08x}u}}@f_{t:08x}(c); return;'
        self.stats['odd_branch'] += 1
        return f'@SSJ{{0x{t:08x}u}}@call_indirect(c, 0x{t:08x}u); return;'

    def call(self, t, pc, fc=None):
        if self.setjmp is not None and t == self.setjmp and t in self.starts:
            if fc is not None:
                fc.sj.add(pc)
            return (f'c->lr = 0x{pc + 4:08x}u; if (setjmp(jb_sj_{pc:08x}) == 0) {{ hle_setjmp_first(c, &jb_sj_{pc:08x}); '
                    f'f_{t:08x}(c); }} else hle_setjmp_resumed(c);' + (f' SJ_{pc:08x}:;' if self.resume_entries else ''))
        if self.savectx is not None and t == self.savectx:
            if fc is not None:
                fc.needs_jb = True
            return f'c->lr = 0x{pc + 4:08x}u; if (setjmp(jb_save) == 0) hle_save_first(c, &jb_save); else hle_save_resumed(c);'
        if t in self.starts:
            return f'c->lr = 0x{pc + 4:08x}u; f_{t:08x}(c);'
        self.stats['odd_branch'] += 1
        return f'c->lr = 0x{pc + 4:08x}u; call_indirect(c, 0x{t:08x}u);'


    SENT_S, SENT_U = 0x1BEEF, 0xBEEF

    def reloc_insn(self, fc, pc, w):
        ""



        mid, typ, tsec, add = self.rel['relocs'][pc]
        op = w >> 26
        own = mid == self.rel['id']
        tag = self.rel['tag']
        if typ == 10:
            if own and tsec in self.rel['exec']:
                return None

            link = 1 if w == 0x60000000 else 0 if w == 0x4E800020 else (w & 1)
            if mid == 0:
                if add in self.rel.get('dol_starts', ()):
                    self.dol_calls.add(add)
                    call = f'fdol_{add:08x}(c);'
                else:
                    call = f'call_indirect(c, 0x{add:08x}u);'
                return (f'c->lr = 0x{pc + 4:08x}u; ' + call) if link else f'@SSJ{{0x{add:08x}u}}@' + call + ' return;'
            e = f'rel_addr({mid}u, {tsec}, 0x{add:08x}u)'
            return f'c->lr = 0x{pc + 4:08x}u; call_indirect(c, {e});' if link else f'@SSJ{{{e}}}@call_indirect(c, {e}); return;'
        if typ in (11, 12, 13):
            if own and tsec in self.rel['exec']:
                return None
            raise Unimpl(f'REL14 to module {mid}')
        if typ not in (3, 4, 5, 6):
            raise Unimpl(f'relocation type {typ} in code')
        if mid == 0:
            return None
        e = f'(g_relb_{tag}[{tsec}] + 0x{add:08x}u)' if own else f'rel_addr({mid}u, {tsec}, 0x{add:08x}u)'
        field = {6: f'((((E) + 0x8000u) >> 16) & 0xFFFFu)', 5: f'(((E) >> 16) & 0xFFFFu)'}.get(typ, '((E) & 0xFFFFu)')
        field = field.replace('E', e)
        rd, ra, rb, rc = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, w & 1
        h = getattr(self, f'op{op}', None)
        if op in (15, 25):
            code = h(fc, pc, w, rd, ra, rb, 0, self.SENT_U, rc)
            lit, rep = f'0x{self.SENT_U << 16:08x}u', f'((u32){field} << 16)'
        elif op == 24:
            code = h(fc, pc, w, rd, ra, rb, 0, self.SENT_U, rc)
            lit, rep = f'0x{self.SENT_U:x}u', f'((u32){field})'
        elif op in (12, 13, 14) or 32 <= op <= 45 or 48 <= op <= 55:
            code = h(fc, pc, w, rd, ra, rb, self.SENT_S, 0, rc)
            lit, rep = f'0x{self.SENT_S:08x}u', f'((u32)(s32)(s16){field})'
        else:
            raise Unimpl(f'relocation on op{op}')
        if code.count(lit) < 1:
            raise Unimpl(f'relocation on op{op} (sentinel not found)')
        return code.replace(lit, rep)


    def translate(self, start, end):
        if start in self.hle:
            return f'void f_{start:08x}(Ctx *c) {{ hle_{self.hle[start]}(c); }}'
        fc = FuncCtx(self, start, end)
        fc.needs_jb = False
        fc.needs_d = False
        fc.resume = []
        fc.sj = set()
        words = self.words
        reach, labels = set(), set()
        jt_here = {}
        work = [start]
        while work:
            pc = work.pop()
            while start <= pc < end and pc not in reach:
                reach.add(pc)
                w = words[pc]
                term, tg = self.flow(pc, w)
                for t in tg:
                    if start <= t < end:
                        labels.add(t)
                        work.append(t)
                if w == 0x4E800420 and pc in self.ana.jumptables:
                    _, targets = self.ana.jumptables[pc]
                    jt_here[pc] = [t for t in targets if start <= t < end]
                    for t in jt_here[pc]:
                        labels.add(t)
                        work.append(t)
                if term:
                    break
                try:
                    self.insn(fc, pc, w, probe=True)
                except Unimpl:
                    break
                pc += 4
        fc.jt = jt_here
        fc.labels, fc.reach = labels, reach

        fc.fprf = any(words[p] >> 26 == 63 and ((words[p] >> 1) & 0x3FF) in (64, 583) for p in reach)
        out = [f'void f_{start:08x}(Ctx *c) {{',





               '  u32 t = 0, ea = 0; u64 tt = 0; double d0 = 0, d1 = 0, d2 = 0, d3 = 0; (void)t; (void)ea; (void)tt; (void)d0; (void)d1; (void)d2; (void)d3;']
        codes, line_of = {}, {}
        for pc in sorted(reach):
            w = words[pc]
            if pc in labels:
                out.append(f'L_{pc:08x}:;')
            try:
                code = self.insn(fc, pc, w)
            except Unimpl as e:
                key = str(e)
                self.stats['unimpl'][key] = self.stats['unimpl'].get(key, 0) + 1
                code = f'ppc_unimpl(c, 0x{pc:08x}u, 0x{w:08x}u); return;'
            if pc in self.vhooks:
                r, fn = self.vhooks[pc]
                code = (f'{{ extern float rt_ws_try(float, u32); F({r}) = (double)rt_ws_try((float)F({r}), 0x{pc:08x}u); }} ' if fn == 'rt_ws_try'
                        else f'{{ extern float {fn}(float); F({r}) = (double){fn}((float)F({r})); }} ') + code
                self.stats['value_hooks'] = self.stats.get('value_hooks', 0) + 1
            if pc in self.chooks:
                code = f'{{ extern void {self.chooks[pc]}(Ctx *, u32); {self.chooks[pc]}(c, 0x{pc:08x}u); }} ' + code
            if pc in self.ccall:
                code = self.cheat_call_code(pc) + ' ' + code
                self.stats['cheat_calls'] = self.stats.get('cheat_calls', 0) + 1
            if pc in self.cswitch:
                g, wd = self.cswitch[pc]
                code = code + f' {{ u32 _cs = rd32(0x{wd:08x}u); if (_cs) c->r[{g}] = _cs; }}'
                self.stats['cheat_switches'] = self.stats.get('cheat_switches', 0) + 1
                self.stats['ctx_hooks'] = self.stats.get('ctx_hooks', 0) + 1
            if pc in self.rhooks:
                code = f'{{ extern void rt_report(Ctx *, int, u32); rt_report(c, {self.rhooks[pc]}, 0x{pc:08x}u); }} ' + code
                self.stats['report_hooks'] = self.stats.get('report_hooks', 0) + 1
            code = self.resume_label(fc, pc, code)
            if self.eh_xfer:
                if (w & 1) and (w >> 26) in (16, 18, 19):
                    code += f' UWCHK(0x{start:08x}u, 0x{end - start:x}u)'
                    self.stats['eh_checks'] = self.stats.get('eh_checks', 0) + 1
                elif w == 0x4E800020 and start in self.eh_xfer:
                    code = 'rt_uw_throw(c); ' + code
            codes[pc] = code
            line_of[pc] = len(out) + (1 if self.line_directives else 0)
            if self.line_directives:
                out.append(f'#line {pc - 0x80000000 if pc >= 0x80000000 else pc} "guest"')
            out.append(f'  /* {pc:08x} {w:08x} */ {code}')

            term, _ = self.flow(pc, w)
            if not term and pc + 4 == end and not code.endswith('return;'):
                if end in self.starts:



                    rs = f'RS_{pc:08x}: ' if self.resume_entries and pc not in fc.resume else ''
                    if rs:
                        fc.resume.append(pc)
                    out.append(f'  @SSJ{{0x{end:08x}u}}@{rs}f_{end:08x}(c); return;')
                else:
                    out.append(f'  ppc_fell_off_ret(c, 0x{end:08x}u, lr_in_); return;')
            elif not term and pc + 4 not in reach and pc + 4 < end and not code.endswith('return;'):
                out.append(f'  ppc_fell_off_ret(c, 0x{pc + 4:08x}u, lr_in_); return;')
        out.append('}')





        sites = ss_sites(reach, words, labels, codes)
        if sites:
            for p in sites:
                i = line_of[p]
                head = f'  /* {p:08x} {words[p]:08x} */ '
                out[i] = head + 'ss_old_ = R(1); ss_on_ = 1; ' + out[i][len(head):]
            out[1] += (' u32 ss_old_ = 0, ss_lr_in_ = c->lr; int ss_on_ = 0; (void)ss_old_; (void)ss_on_; (void)ss_lr_in_; '
                       'extern u32 g_ss_n; extern u32 rt_ss_take_to(void); '
                       'extern void rt_ss_ret(Ctx *, u32); extern int rt_ss_jump(Ctx *, u32, u32, u32);')
            self.stats['ss_funcs'] = self.stats.get('ss_funcs', 0) + 1
            self.stats['ss_sites'] = self.stats.get('ss_sites', 0) + len(sites)
        out = [ss_fill(x, bool(sites)) if '@SS' in x else x for x in out]


        if any('ppc_fell_off_ret(' in l or 'ppc_jump_in(' in l for l in out):
            out.insert(1, '  const u32 lr_in_ = c->lr;')
        if fc.resume and self.resume_entries:



            rearm = ''.join(f' if (resume_sj_rearm(0x{p:08x}u)) {{ if (setjmp(jb_sj_{p:08x})) {{ hle_setjmp_resumed(c); '
                            f'goto SJ_{p:08x}; }} resume_sj_bind(&jb_sj_{p:08x}); }}' for p in sorted(fc.sj))
            out.insert(2, '  if (__builtin_expect(g_resume, 0)) { u32 rp_ = resume_take(c, 0x%08xu);%s switch (rp_) { %s default: resume_miss(rp_); } }'
                       % (start, rearm, ' '.join(f'case 0x{p:08x}u: goto RS_{p:08x};' for p in fc.resume)))
        if fc.needs_d:
            out[1] += ' unsigned d_;'
        if fc.needs_jb:
            out[1] += ' jmp_buf jb_save;'
        for p in sorted(fc.sj):
            out[1] += f' jmp_buf jb_sj_{p:08x};'
        return '\n'.join(out)





    RESUME_TOKENS = ('c->lr = 0x', 'IRQCHKP(', 'ppc_mtmsr_at(')




    RESUME_TAIL = re.compile(r'(?<![\w>])(f_[0-9a-f]{8}|fdol_[0-9a-f]{8})\(c\); return;|call_indirect\(c, [^;]*\); return;|ppc_jump_in\(c, [^;]*\); return;')

    def resume_label(self, fc, pc, code):
        if not self.resume_entries:
            return code
        if f'RS_{pc:08x}:' in code:
            fc.resume.append(pc)
            return code
        at = [i for i in (code.find(t) for t in self.RESUME_TOKENS) if i >= 0]
        m = self.RESUME_TAIL.search(code)
        if m:
            at.append(m.start())
        if not at:
            return code
        fc.resume.append(pc)
        i = min(at)
        return code[:i] + f'RS_{pc:08x}: ' + code[i:]


    def insn(self, fc, pc, w, probe=False):
        if self.rel is not None and pc in self.rel['relocs']:
            code = self.reloc_insn(fc, pc, w)
            if code is not None:
                return code
        op = w >> 26
        rd, ra, rb = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
        simm = sext(w & 0xFFFF, 16)
        uimm = w & 0xFFFF
        rc = w & 1
        h = getattr(self, f'op{op}', None)
        if h is None:
            raise Unimpl(f'op{op}')
        return h(fc, pc, w, rd, ra, rb, simm, uimm, rc)


    def op3(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'if (ppc_trap_cond({rd}, R({ra}), 0x{simm & 0xFFFFFFFF:08x}u)) ppc_trap(c, 0x{pc:08x}u);'

    def op7(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'R({rd}) = (u32)((s32)R({ra}) * {simm});'

    def op8(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return (f'tt = (u64)(u32)~R({ra}) + 0x{simm & 0xFFFFFFFF:08x}ull + 1; '
                f'R({rd}) = (u32)tt; c->xer_ca = (u32)(tt >> 32);')

    def op10(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'CMPU({rd >> 2}, R({ra}), 0x{uimm:x}u);'

    def op11(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'CMPS({rd >> 2}, (s32)R({ra}), {simm});'

    def op12(self, fc, pc, w, rd, ra, rb, simm, uimm, rc, rec=False):
        s = (f't = R({ra}); R({rd}) = t + 0x{simm & 0xFFFFFFFF:08x}u; '
             f'c->xer_ca = R({rd}) < t;')
        if rec:
            s += f' SETCR0(R({rd}));'
        return s

    def op13(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return self.op12(fc, pc, w, rd, ra, rb, simm, uimm, rc, rec=True)

    def op14(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        if ra == 0:
            return f'R({rd}) = 0x{simm & 0xFFFFFFFF:08x}u;'
        return f'R({rd}) = R({ra}) + 0x{simm & 0xFFFFFFFF:08x}u;'

    def op15(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        v = (uimm << 16) & 0xFFFFFFFF
        if ra == 0:
            return f'R({rd}) = 0x{v:08x}u;'
        return f'R({rd}) = R({ra}) + 0x{v:08x}u;'


    def op16(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        t, _ = branch_target(w, pc)
        bo, bi = rd, ra
        pre, cnd = self.cond(bo, bi)
        if w & 1:
            if t == pc + 4:
                return pre + f'c->lr = 0x{pc + 4:08x}u;'
            return pre + f'if ({cnd}) {{ {self.call(t, pc, fc)} }}'
        if not pre and fc.start <= t <= pc:
            sfx = self.recheck_suffix(fc, pc, bi, t)
            if sfx:





                self.stats['irq_recheck'] = self.stats.get('irq_recheck', 0) + 1
                code = ' '.join(self.insn(fc, q, self.words[q]) for q in sfx)
                fc.needs_d = True
                return (f'if ({cnd}) {{ d_ = g_irq_taken; {self.idle_mark(fc, t, pc)}if (0) {{ RS_{pc:08x}: d_ = g_irq_taken - 1; }} IRQCHKP(0x{pc:08x}u); '
                        f'if (!IRQCHK_TAKEN(d_)) goto L_{t:08x}; g_irq_rechecks++; {code} if ({cnd}) goto L_{t:08x}; }}')
        return pre + f'if ({cnd}) {{ {self.jump(fc, t, pc)} }}'

    @staticmethod
    def pure_rw(w):
        ""

        op = w >> 26
        rd, ra, rb = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
        rc = {0} if w & 1 else set()
        if op in (32, 34, 40, 42):
            return ({ra} - {0}, {rd}, set())
        if op in (10, 11):
            return ({ra}, set(), {rd >> 2})
        if op in (14, 15):
            return ({ra} - {0}, {rd}, set())
        if op == 21:
            return ({rd}, {ra}, rc)
        if op == 28:
            return ({rd}, {ra}, {0})
        if op == 24:
            return ({rd}, {ra}, set())
        if op == 31:
            xo = (w >> 1) & 0x3FF
            if xo in (0, 32):
                return ({ra, rb}, set(), {rd >> 2})
            if xo in (23, 87, 279, 343):
                return ({ra, rb} - {0} if ra else {rb}, {rd}, set())
            if xo == 444:
                return ({rd, rb}, {ra}, rc)
        return None

    POLL_MAX = 16

    def poll_loop(self, fc, t, pc):
        ""




        if not (fc.start <= t <= pc) or (pc - t) // 4 + 1 > self.POLL_MAX:
            return False
        for q in range(t, pc, 4):
            w = self.words.get(q)
            if w is None:
                return False
            op = w >> 26
            if op == 16:
                if w & 1:
                    return False
                tq = (q + sext(w & 0xFFFC, 16)) & 0xFFFFFFFF if not w & 2 else w & 0xFFFC
                if not (t <= tq <= pc + 4):
                    return False
                continue
            if op == 18:
                if w & 1:
                    return False
                tq = (q + sext(w & 0x3FFFFFC, 26)) & 0xFFFFFFFF if not w & 2 else w & 0x3FFFFFC
                if not (t <= tq <= pc + 4):
                    return False
                continue
            if self.pure_rw(w) is None:
                return False
        return True

    def idle_mark(self, fc, t, pc):
        ""
        if self.poll_loop(fc, t, pc):
            self.stats['idle_loops'] = self.stats.get('idle_loops', 0) + 1
            return f'IDLEW(0x{pc:08x}u); '
        return ''

    def recheck_suffix(self, fc, pc, bi, t):
        ""


        labels, reach = getattr(fc, 'labels', None), getattr(fc, 'reach', None)
        if labels is None:
            return None
        sfx, q = [], pc - 4
        while q >= fc.start and q in reach and self.pure_rw(self.words[q]) is not None:
            sfx.insert(0, q)
            if q in labels:
                break
            q -= 4
        def ok(seq):
            wall = set().union(*(self.pure_rw(self.words[x])[1] for x in seq)) if seq else set()
            done = set()
            for x in seq:
                r, wr, _ = self.pure_rw(self.words[x])
                if any(g in wall and g not in done for g in r):
                    return False
                done |= wr
            return True
        while sfx and not ok(sfx):
            sfx.pop(0)
        if not sfx or t >= sfx[0]:
            return None
        if not any(bi >> 2 in self.pure_rw(self.words[x])[2] for x in sfx):
            return None
        if not any(self.words[x] >> 26 in (32, 34, 40, 42) or (self.words[x] >> 26 == 31 and (self.words[x] >> 1) & 0x3FF
                   in (23, 87, 279, 343)) for x in sfx):
            return None
        return sfx

    def const_lr_target(self, pc):
        ""



        w3, w2, w1 = (self.words.get(pc - 4 * k) for k in (3, 2, 1))
        if w1 is None or w2 is None or w3 is None:
            return None
        rx = (w1 >> 21) & 31
        if w1 != (0x7C0803A6 | rx << 21):
            return None
        if w3 >> 26 != 15 or (w3 >> 21) & 31 != rx or (w3 >> 16) & 31 != 0:
            return None
        op2, d2, a2 = w2 >> 26, (w2 >> 21) & 31, (w2 >> 16) & 31
        if op2 == 14 and d2 == rx and a2 == rx:
            t = ((w3 & 0xFFFF) << 16) + ((w2 & 0xFFFF) ^ 0x8000) - 0x8000
        elif op2 == 24 and d2 == rx and a2 == rx:
            t = ((w3 & 0xFFFF) << 16) | (w2 & 0xFFFF)
        else:
            return None
        return t & 0xFFFFFFFF

    def op17(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'ppc_sc(c, 0x{pc:08x}u);'

    def op18(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        t, k = branch_target(w, pc)
        if k == 'bl':
            return self.call(t, pc, fc)
        return self.jump(fc, t, pc)

    def op19(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        xo = (w >> 1) & 0x3FF
        bo, bi = rd, ra
        if xo == 16:
            pre, cnd = self.cond(bo, bi)
            ct = self.const_lr_target(pc) if not (w & 1) else None
            if w & 1:
                body = f't = c->lr; c->lr = 0x{pc + 4:08x}u; call_indirect(c, t);'
            elif ct is not None:
                self.stats['lr_jumps'] = self.stats.get('lr_jumps', 0) + 1
                body = f'@SSJ{{0x{ct:08x}u}}@call_indirect(c, 0x{ct:08x}u); return;'
            else:
                body = '@SSR@return;'
            if cnd == '1':
                return pre + body
            return pre + f'if ({cnd}) {{ {body} }}'
        if xo == 528:
            pre, cnd = self.cond(bo | 4, bi)
            if w & 1:
                body = f'c->lr = 0x{pc + 4:08x}u; call_indirect(c, c->ctr);'
            else:
                cases = fc.jt.get(pc) if hasattr(fc, 'jt') else None
                if cases:
                    sw = ' '.join(f'case 0x{t:08x}u: goto L_{t:08x};' for t in sorted(set(cases)))
                    sel = f'relc_{self.rel["tag"]}(c->ctr)' if self.rel is not None else 'c->ctr'
                    body = f'@SSJ{{c->ctr}}@switch ({sel}) {{ {sw} default: {self.jump_in(fc)} return; }}'
                else:
                    body = f'@SSJ{{c->ctr}}@{self.jump_in(fc)} return;'
            if cnd == '1':
                return pre + body
            return pre + f'if ({cnd}) {{ {body} }}'
        if xo == 0:
            return f'c->cr[{rd >> 2}] = c->cr[{ra >> 2}];'
        crops = {257: 'a & b', 129: 'a & !b', 289: '!(a ^ b)', 225: '!(a & b)', 33: '!(a | b)',
                 449: 'a | b', 417: 'a | !b', 193: 'a ^ b'}
        if xo in crops:
            e = crops[xo].replace('a', f'CRB({ra})').replace('b', f'CRB({rb})')
            return f'SETCRB({rd}, ({e}) & 1);'
        if xo == 150:
            return ';'
        if xo == 50:
            t = self.static_srr0(pc)
            if t is not None:
                return 'ppc_rfi(c); ' + self.jump(fc, t)
            return 'ppc_rfi_jump(c); return;'
        raise Unimpl(f'op19/{xo}')


    def op20(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        sh, mb, me = rb, (w >> 6) & 31, (w >> 1) & 31
        m = mask32(mb, me)
        s = f'R({ra}) = (ROTL(R({rd}), {sh}) & 0x{m:08x}u) | (R({ra}) & 0x{(~m) & 0xFFFFFFFF:08x}u);'
        return s + (f' SETCR0(R({ra}));' if rc else '')

    def op21(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        sh, mb, me = rb, (w >> 6) & 31, (w >> 1) & 31
        m = mask32(mb, me)
        s = f'R({ra}) = ROTL(R({rd}), {sh}) & 0x{m:08x}u;'
        return s + (f' SETCR0(R({ra}));' if rc else '')

    def op23(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        mb, me = (w >> 6) & 31, (w >> 1) & 31
        m = mask32(mb, me)
        s = f'R({ra}) = ROTL(R({rd}), R({rb}) & 31) & 0x{m:08x}u;'
        return s + (f' SETCR0(R({ra}));' if rc else '')


    def op24(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        if w == 0x60000000:
            return ';'
        return f'R({ra}) = R({rd}) | 0x{uimm:x}u;'

    def op25(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'R({ra}) = R({rd}) | 0x{uimm << 16:08x}u;'

    def op26(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'R({ra}) = R({rd}) ^ 0x{uimm:x}u;'

    def op27(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'R({ra}) = R({rd}) ^ 0x{uimm << 16:08x}u;'

    def op28(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'R({ra}) = R({rd}) & 0x{uimm:x}u; SETCR0(R({ra}));'

    def op29(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        return f'R({ra}) = R({rd}) & 0x{uimm << 16:08x}u; SETCR0(R({ra}));'


    def op31(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        xo = (w >> 1) & 0x3FF
        xo9 = (w >> 1) & 0x1FF
        oe = (w >> 10) & 1
        A, B, D = f'R({ra})', f'R({rb})', f'R({rd})'
        cr0 = lambda reg: (f' SETCR0({reg});' if rc else '')
        ov = lambda expr: (f' SETOV({expr});' if oe else '')

        if xo9 == 266:
            return f't = {A} + {B};' + ov(f'(s64)(s32){A} + (s32){B}') + f' {D} = t;' + cr0(D)
        if xo9 == 40:
            return f't = {B} - {A};' + ov(f'(s64)(s32){B} - (s32){A}') + f' {D} = t;' + cr0(D)
        if xo9 == 10:
            return ov(f'(s64)(s32){A} + (s32){B}') + f'tt = (u64){A} + {B}; {D} = (u32)tt; c->xer_ca = (u32)(tt >> 32);' + cr0(D)
        if xo9 == 8:
            return ov(f'(s64)(s32)~{A} + (s32){B} + 1') + f'tt = (u64)(u32)~{A} + {B} + 1; {D} = (u32)tt; c->xer_ca = (u32)(tt >> 32);' + cr0(D)
        if xo9 == 138:
            return ov(f'(s64)(s32){A} + (s32){B} + c->xer_ca') + f'tt = (u64){A} + {B} + c->xer_ca; {D} = (u32)tt; c->xer_ca = (u32)(tt >> 32);' + cr0(D)
        if xo9 == 136:
            return ov(f'(s64)(s32)~{A} + (s32){B} + c->xer_ca') + f'tt = (u64)(u32)~{A} + {B} + c->xer_ca; {D} = (u32)tt; c->xer_ca = (u32)(tt >> 32);' + cr0(D)
        if xo9 == 202:
            return ov(f'(s64)(s32){A} + c->xer_ca') + f'tt = (u64){A} + c->xer_ca; {D} = (u32)tt; c->xer_ca = (u32)(tt >> 32);' + cr0(D)
        if xo9 == 200:
            return ov(f'(s64)(s32)~{A} + c->xer_ca') + f'tt = (u64)(u32)~{A} + c->xer_ca; {D} = (u32)tt; c->xer_ca = (u32)(tt >> 32);' + cr0(D)
        if xo9 == 234:
            return ov(f'(s64)(s32){A} + c->xer_ca - 1') + f'tt = (u64){A} + c->xer_ca + 0xFFFFFFFFull; {D} = (u32)tt; c->xer_ca = (u32)(tt >> 32);' + cr0(D)
        if xo9 == 232:
            return ov(f'(s64)(s32)~{A} + c->xer_ca - 1') + f'tt = (u64)(u32)~{A} + c->xer_ca + 0xFFFFFFFFull; {D} = (u32)tt; c->xer_ca = (u32)(tt >> 32);' + cr0(D)
        if xo9 == 104:
            return f't = (u32)-(s32){A};' + ov(f'-(s64)(s32){A}') + f' {D} = t;' + cr0(D)
        if xo9 == 235:
            return f'tt = (u64)((s64)(s32){A} * (s32){B});' + ov('(s64)tt') + f' {D} = (u32)tt;' + cr0(D)
        if xo9 == 75:
            return f'{D} = (u32)(((s64)(s32){A} * (s32){B}) >> 32);' + cr0(D)
        if xo9 == 11:
            return f'{D} = (u32)(((u64){A} * {B}) >> 32);' + cr0(D)
        if xo9 == 491:
            return ((f'c->xer_ov = ({B} == 0 || ({A} == 0x80000000u && {B} == 0xFFFFFFFFu)); c->xer_so |= c->xer_ov; ' if oe else '')
                    + f'{D} = ppc_divw({A}, {B});' + cr0(D))
        if xo9 == 459:
            return ((f'c->xer_ov = ({B} == 0); c->xer_so |= c->xer_ov; ' if oe else '') + f'{D} = {B} ? {A} / {B} : 0;' + cr0(D))
        S = f'R({rd})'
        A = f'R({ra})'
        if xo == 0:
            return f'CMPS({rd >> 2}, (s32){A}, (s32){B});'
        if xo == 32:
            return f'CMPU({rd >> 2}, {A}, {B});'
        if xo == 4:
            return f'if (ppc_trap_cond({rd}, {A}, {B})) ppc_trap(c, 0x{pc:08x}u);'
        logic = {28: f'{S} & {B}', 60: f'{S} & ~{B}', 444: f'{S} | {B}', 412: f'{S} | ~{B}',
                 316: f'{S} ^ {B}', 476: f'~({S} & {B})', 124: f'~({S} | {B})', 284: f'~({S} ^ {B})',
                 24: f'({B} & 0x20) ? 0 : ({S} << ({B} & 31))',
                 536: f'({B} & 0x20) ? 0 : ({S} >> ({B} & 31))',
                 26: f'{S} ? (u32)__builtin_clz({S}) : 32',
                 954: f'(u32)(s32)(s8){S}', 922: f'(u32)(s32)(s16){S}'}
        if xo in logic:
            return f'{A} = {logic[xo]};' + cr0(A)
        if xo == 792:
            return f'{A} = ppc_sraw(c, {S}, {B});' + cr0(A)
        if xo == 824:
            sh = rb
            if sh == 0:
                return f'{A} = {S}; c->xer_ca = 0;' + cr0(A)
            return (f't = {S}; {A} = (u32)((s32)t >> {sh}); '
                    f'c->xer_ca = ((s32)t < 0) && (t & 0x{(1 << sh) - 1:x}u);') + cr0(A)

        EA = f'({ra0(ra)} + {B})'
        EAu = f'(R({ra}) + {B})'
        ld = {23: ('rd32', ''), 87: ('rd8', ''), 279: ('rd16', ''), 343: ('rd16', '(u32)(s32)(s16)'),
              534: ('rd32le', ''), 790: ('rd16le', '')}
        ldu = {55: ('rd32', ''), 119: ('rd8', ''), 311: ('rd16', ''), 375: ('rd16', '(u32)(s32)(s16)')}
        st = {151: 'wr32', 215: 'wr8', 407: 'wr16', 662: 'wr32le', 918: 'wr16le'}
        stu = {183: 'wr32', 247: 'wr8', 439: 'wr16'}
        if xo in ld:
            fn, cv = ld[xo]
            return f'{D} = {cv}{fn}({EA});'
        if xo in ldu:
            fn, cv = ldu[xo]
            return f'ea = {EAu}; {D} = {cv}{fn}(ea); R({ra}) = ea;'
        if xo in st:
            return f'{st[xo]}({EA}, {S});'
        if xo in stu:
            return f'ea = {EAu}; {stu[xo]}(ea, {S}); R({ra}) = ea;'
        F = f'F({rd})'
        if xo == 535:
            return f'F({rd}) = P1({rd}) = RDF32({EA});'
        if xo == 567:
            return f'ea = {EAu}; F({rd}) = P1({rd}) = RDF32(ea); R({ra}) = ea;'
        if xo == 599:
            return f'F({rd}) = RDF64({EA});'
        if xo == 631:
            return f'ea = {EAu}; F({rd}) = RDF64(ea); R({ra}) = ea;'
        if xo == 663:
            return f'WRF32({EA}, {F});'
        if xo == 695:
            return f'ea = {EAu}; WRF32(ea, {F}); R({ra}) = ea;'
        if xo == 727:
            return f'WRF64({EA}, {F});'
        if xo == 759:
            return f'ea = {EAu}; WRF64(ea, {F}); R({ra}) = ea;'
        if xo == 983:
            return f'wr32({EA}, (u32)FBITS({rd}));'
        if xo == 20:
            return f'ea = {EA}; c->reserve = 1; c->reserve_addr = ea; {D} = rd32(ea);'
        if xo == 150:
            return (f'ea = {EA}; if (c->reserve && c->reserve_addr == ea) {{ wr32(ea, {S}); '
                    f'c->cr[0] = 2 | c->xer_so; }} else c->cr[0] = c->xer_so; c->reserve = 0;')
        if xo == 597:
            return f'ppc_lswi(c, {ra0(ra)}, {rd}, {rb or 32});'
        if xo == 725:
            return f'ppc_stswi(c, {ra0(ra)}, {rd}, {rb or 32});'
        if xo == 533:
            return f'ppc_lswx(c, {EA}, {rd});'
        if xo == 661:
            return f'ppc_stswx(c, {EA}, {rd});'
        if xo == 1014:
            return f'mem_zero32({EA});'
        if xo == 306:
            return f'ppc_tlbie(c, {B});'
        if xo in (54, 86, 246, 278, 598, 854, 566):
            return ';'
        if xo == 470:
            return f'ppc_dcbi(c, {EA});'
        if xo == 982:
            return f'ppc_icbi(c, {EA});'

        spr = ra | (rb << 5)
        if xo == 339:
            if spr == LR_SPR:
                return f'{D} = c->lr;'
            if spr == CTR_SPR:
                return f'{D} = c->ctr;'
            if spr == XER_SPR:
                return f'{D} = ppc_get_xer(c);'
            return f'{D} = ppc_mfspr(c, {spr});'
        if xo == 467:
            if spr == LR_SPR:
                return f'c->lr = {S};'
            if spr == CTR_SPR:
                return f'c->ctr = {S};'
            if spr == XER_SPR:
                return f'ppc_set_xer(c, {S});'
            return f'ppc_mtspr(c, {spr}, {S});'
        if xo == 371:
            return f'{D} = ppc_mftb(c, {spr});'
        if xo == 19:
            return f'{D} = ppc_get_cr(c);'
        if xo == 144:
            crm = (w >> 12) & 0xFF
            return f'ppc_set_cr(c, {S}, 0x{crm:02x});'
        if xo == 83:
            return f'{D} = c->msr;'
        if xo == 146:
            return f'ppc_mtmsr_at(c, {S}, 0x{pc:08x}u);'
        if xo == 595:
            return f'{D} = c->sr[{ra & 15}];'
        if xo == 659:
            return f'{D} = c->sr[{B} >> 28];'
        if xo == 210:
            return f'c->sr[{ra & 15}] = {S}; mmu_flush_all();'
        if xo == 242:
            return f'c->sr[{B} >> 28] = {S}; mmu_flush_all();'
        if xo == 512:
            return (f'c->cr[{rd >> 2}] = (c->xer_so << 3) | (c->xer_ov << 2) | (c->xer_ca << 1); '
                    f'c->xer_so = c->xer_ov = c->xer_ca = 0;')
        raise Unimpl(f'op31/{xo}')


    def _ld(self, rd, ra, simm, fn, cv='', upd=False):
        if upd:
            return f'ea = R({ra}) + 0x{simm & 0xFFFFFFFF:08x}u; R({rd}) = {cv}{fn}(ea); R({ra}) = ea;'
        return f'R({rd}) = {cv}{fn}({ra0(ra)} + 0x{simm & 0xFFFFFFFF:08x}u);'

    def _st(self, rd, ra, simm, fn, upd=False):
        if upd:
            return f'ea = R({ra}) + 0x{simm & 0xFFFFFFFF:08x}u; {fn}(ea, R({rd})); R({ra}) = ea;'
        if self.gx_pipe_form(ra, simm):
            return f'gx_st(R({ra}) + 0x{simm & 0xFFFFFFFF:08x}u, R({rd}), {GX_ST_SIZE[fn]});'
        return f'{fn}({ra0(ra)} + 0x{simm & 0xFFFFFFFF:08x}u, R({rd}));'

    def gx_pipe_form(self, ra, simm):
        ""

        return self.gx_direct and simm == -0x8000 and ra not in (0, 1, 2, 13)

    def op32(self, fc, pc, w, rd, ra, rb, simm, *a): return self._ld(rd, ra, simm, 'rd32')
    def op33(self, fc, pc, w, rd, ra, rb, simm, *a): return self._ld(rd, ra, simm, 'rd32', upd=True)
    def op34(self, fc, pc, w, rd, ra, rb, simm, *a): return self._ld(rd, ra, simm, 'rd8')
    def op35(self, fc, pc, w, rd, ra, rb, simm, *a): return self._ld(rd, ra, simm, 'rd8', upd=True)
    def op36(self, fc, pc, w, rd, ra, rb, simm, *a): return self._st(rd, ra, simm, 'wr32')
    def op37(self, fc, pc, w, rd, ra, rb, simm, *a): return self._st(rd, ra, simm, 'wr32', upd=True)
    def op38(self, fc, pc, w, rd, ra, rb, simm, *a): return self._st(rd, ra, simm, 'wr8')
    def op39(self, fc, pc, w, rd, ra, rb, simm, *a): return self._st(rd, ra, simm, 'wr8', upd=True)
    def op40(self, fc, pc, w, rd, ra, rb, simm, *a): return self._ld(rd, ra, simm, 'rd16')
    def op41(self, fc, pc, w, rd, ra, rb, simm, *a): return self._ld(rd, ra, simm, 'rd16', upd=True)
    def op42(self, fc, pc, w, rd, ra, rb, simm, *a): return self._ld(rd, ra, simm, 'rd16', '(u32)(s32)(s16)')
    def op43(self, fc, pc, w, rd, ra, rb, simm, *a): return self._ld(rd, ra, simm, 'rd16', '(u32)(s32)(s16)', upd=True)
    def op44(self, fc, pc, w, rd, ra, rb, simm, *a): return self._st(rd, ra, simm, 'wr16')
    def op45(self, fc, pc, w, rd, ra, rb, simm, *a): return self._st(rd, ra, simm, 'wr16', upd=True)

    def op46(self, fc, pc, w, rd, ra, rb, simm, *a):
        if ra and ra >= rd:
            return 'ea = R(%d); ' % ra + ' '.join(f'R({r}) = rd32(ea + 0x{(simm + 4 * (r - rd)) & 0xFFFFFFFF:08x}u);'
                                                for r in range(rd, 32))
        return ' '.join(f'R({r}) = rd32({ra0(ra)} + 0x{(simm + 4 * (r - rd)) & 0xFFFFFFFF:08x}u);'
                        for r in range(rd, 32))

    def op47(self, fc, pc, w, rd, ra, rb, simm, *a):
        return ' '.join(f'wr32({ra0(ra)} + 0x{(simm + 4 * (r - rd)) & 0xFFFFFFFF:08x}u, R({r}));'
                        for r in range(rd, 32))

    def _fea(self, ra, simm):
        return f'{ra0(ra)} + 0x{simm & 0xFFFFFFFF:08x}u'

    def op48(self, fc, pc, w, rd, ra, rb, simm, *a):
        return f'F({rd}) = P1({rd}) = RDF32({self._fea(ra, simm)});'

    def op49(self, fc, pc, w, rd, ra, rb, simm, *a):
        return f'ea = {self._fea(ra, simm)}; F({rd}) = P1({rd}) = RDF32(ea); R({ra}) = ea;'

    def op50(self, fc, pc, w, rd, ra, rb, simm, *a):
        return f'F({rd}) = RDF64({self._fea(ra, simm)});'

    def op51(self, fc, pc, w, rd, ra, rb, simm, *a):
        return f'ea = {self._fea(ra, simm)}; F({rd}) = RDF64(ea); R({ra}) = ea;'

    def op52(self, fc, pc, w, rd, ra, rb, simm, *a):
        if self.gx_pipe_form(ra, simm):
            return f'gx_st({self._fea(ra, simm)}, f32_bits(F({rd})), 4);'
        return f'WRF32({self._fea(ra, simm)}, F({rd}));'

    def op53(self, fc, pc, w, rd, ra, rb, simm, *a):
        return f'ea = {self._fea(ra, simm)}; WRF32(ea, F({rd})); R({ra}) = ea;'

    def op54(self, fc, pc, w, rd, ra, rb, simm, *a):
        if self.gx_pipe_form(ra, simm):
            return f'gx_st64({self._fea(ra, simm)}, f64_bits(F({rd})));'
        return f'WRF64({self._fea(ra, simm)}, F({rd}));'

    def op55(self, fc, pc, w, rd, ra, rb, simm, *a):
        return f'ea = {self._fea(ra, simm)}; WRF64(ea, F({rd})); R({ra}) = ea;'


    def _psq(self, w):
        d = sext(w & 0xFFF, 12)
        W = (w >> 15) & 1
        I = (w >> 12) & 7
        return d, W, I

    def op56(self, fc, pc, w, rd, ra, rb, *a):
        d, W, I = self._psq(w)
        return f'psq_load(c, {self._fea(ra, d)}, {rd}, {W}, {I});'

    def op57(self, fc, pc, w, rd, ra, rb, *a):
        d, W, I = self._psq(w)
        return f'ea = {self._fea(ra, d)}; psq_load(c, ea, {rd}, {W}, {I}); R({ra}) = ea;'

    def op60(self, fc, pc, w, rd, ra, rb, *a):
        d, W, I = self._psq(w)
        return f'psq_store(c, {self._fea(ra, d)}, {rd}, {W}, {I});'

    def op61(self, fc, pc, w, rd, ra, rb, *a):
        d, W, I = self._psq(w)
        return f'ea = {self._fea(ra, d)}; psq_store(c, ea, {rd}, {W}, {I}); R({ra}) = ea;'


    def op59(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        frc = (w >> 6) & 31
        xo = (w >> 1) & 31
        a, b, cc = f'F({ra})', f'F({rb})', f'ppc_f25(F({frc}))'
        ex = {18: f'{a} / {b}', 20: f'{a} - {b}', 21: f'{a} + {b}', 22: f'sqrt({b})',
              24: f'ppc_fres({b})', 25: f'{a} * {cc}', 28: f'fma({a}, {cc}, -{b})', 29: f'fma({a}, {cc}, {b})',
              30: f'-fma({a}, {cc}, -{b})', 31: f'-fma({a}, {cc}, {b})'}
        if xo not in ex:
            raise Unimpl(f'op59/{xo}')
        fp = f' ppc_fprf(c, F({rd}), 1);' if getattr(fc, 'fprf', False) else ''
        return f'F({rd}) = P1({rd}) = RNDS({ex[xo]});' + fp + (' ppc_fcr1(c);' if rc else '')

    def op63(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        frc = (w >> 6) & 31
        xo5 = (w >> 1) & 31
        xo = (w >> 1) & 0x3FF
        a, b, cc = f'F({ra})', f'F({rb})', f'F({frc})'
        r1 = ' ppc_fcr1(c);' if rc else ''
        ex = {18: f'{a} / {b}', 20: f'{a} - {b}', 21: f'{a} + {b}', 22: f'sqrt({b})',
              23: f'({a} >= 0.0) ? {cc} : {b}', 25: f'{a} * {cc}', 26: f'ppc_frsqrte({b})',
              28: f'fma({a}, {cc}, -{b})', 29: f'fma({a}, {cc}, {b})', 30: f'-fma({a}, {cc}, -{b})',
              31: f'-fma({a}, {cc}, {b})', 24: f'1.0 / {b}'}
        fp = getattr(fc, 'fprf', False)
        if xo5 in ex:
            return f'F({rd}) = {ex[xo5]};' + (f' ppc_fprf(c, F({rd}), 0);' if fp and xo5 != 23 else '') + r1
        if xo == 0 or xo == 32:
            return f'FCMP(c, {rd >> 2}, {a}, {b});'
        if xo == 12:
            return f'F({rd}) = P1({rd}) = RNDS({b});' + (f' ppc_fprf(c, F({rd}), 1);' if fp else '') + r1
        if xo == 14:
            return f't = (u32)ppc_fctiw(c, {b}, 0); SETFBITS({rd}, 0xFFF8000000000000ull | ((!t && signbit({b})) ? 0x100000000ull : 0) | t);' + r1
        if xo == 15:
            return f't = (u32)ppc_fctiw(c, {b}, 1); SETFBITS({rd}, 0xFFF8000000000000ull | ((!t && signbit({b})) ? 0x100000000ull : 0) | t);' + r1
        if xo == 40:
            return f'F({rd}) = -{b};' + r1
        if xo == 72:
            return f'F({rd}) = {b};' + r1
        if xo == 136:
            return f'F({rd}) = -fabs({b});' + r1
        if xo == 264:
            return f'F({rd}) = fabs({b});' + r1
        if xo == 583:
            return f'SETFBITS({rd}, 0xFFF8000000000000ull | (u64)c->fpscr);' + r1
        if xo == 711:
            fm = (w >> 17) & 0xFF
            return f'ppc_mtfsf(c, 0x{fm:02x}, (u32)FBITS({rb}));'
        if xo == 70:
            return f'c->fpscr &= ~(0x80000000u >> {rd});'
        if xo == 38:
            return f'c->fpscr |= (0x80000000u >> {rd});'
        if xo == 134:
            imm = (w >> 12) & 15
            sh = 28 - 4 * (rd >> 2)
            return f'c->fpscr = (c->fpscr & ~(0xFu << {sh})) | ({imm}u << {sh});'
        if xo == 64:
            sh = 28 - 4 * (ra >> 2)
            return f'c->cr[{rd >> 2}] = (c->fpscr >> {sh}) & 0xF; c->fpscr &= ~(0x9FF80700u & (0xFu << {sh}));'
        raise Unimpl(f'op63/{xo}')


    def op4(self, fc, pc, w, rd, ra, rb, simm, uimm, rc):
        frc = (w >> 6) & 31
        xo5 = (w >> 1) & 31
        xo6 = (w >> 1) & 63
        xo = (w >> 1) & 0x3FF
        a0, a1, b0, b1, c0, c1 = f'F({ra})', f'P1({ra})', f'F({rb})', f'P1({rb})', f'F({frc})', f'P1({frc})'
        m0, m1 = f'ppc_f25({c0})', f'ppc_f25({c1})'
        r1 = ' ppc_fcr1(c);' if rc else ''

        def pair(e0, e1, rnd=True):
            if rnd:
                e0, e1 = f'RNDS({e0})', f'RNDS({e1})'
            fp = ' ppc_fprf(c, d0, 1);' if rnd and getattr(fc, 'fprf', False) else ''
            return f'd0 = {e0}; d1 = {e1}; F({rd}) = d0; P1({rd}) = d1;' + fp + r1

        A5 = {
            10: (f'{a0} + {b1}', c1),
            11: (c0, f'{a0} + {b1}'),
            12: (f'{a0} * {m0}', f'{a1} * {m0}'),
            13: (f'{a0} * {m1}', f'{a1} * {m1}'),
            14: (f'fma({a0}, {m0}, {b0})', f'fma({a1}, {m0}, {b1})'),
            15: (f'fma({a0}, {m1}, {b0})', f'fma({a1}, {m1}, {b1})'),
            18: (f'{a0} / {b0}', f'{a1} / {b1}'),
            20: (f'{a0} - {b0}', f'{a1} - {b1}'),
            21: (f'{a0} + {b0}', f'{a1} + {b1}'),
            23: (f'({a0} >= 0.0) ? {c0} : {b0}', f'({a1} >= 0.0) ? {c1} : {b1}'),
            24: (f'ppc_fres({b0})', f'ppc_fres({b1})'),
            25: (f'{a0} * {m0}', f'{a1} * {m1}'),
            26: (f'ppc_frsqrte({b0})', f'ppc_frsqrte({b1})'),
            28: (f'fma({a0}, {m0}, -{b0})', f'fma({a1}, {m1}, -{b1})'),
            29: (f'fma({a0}, {m0}, {b0})', f'fma({a1}, {m1}, {b1})'),
            30: (f'-fma({a0}, {m0}, -{b0})', f'-fma({a1}, {m1}, -{b1})'),
            31: (f'-fma({a0}, {m0}, {b0})', f'-fma({a1}, {m1}, {b1})'),
        }
        if xo5 in A5:
            e0, e1 = A5[xo5]
            return pair(e0, e1, rnd=xo5 != 23)
        if xo6 in (6, 7, 38, 39):
            W, I = (w >> 10) & 1, (w >> 7) & 7
            upd = xo6 >= 38
            ea = f'(R({ra}) + R({rb}))' if upd else f'({ra0(ra)} + R({rb}))'
            fn = 'psq_load' if xo6 in (6, 38) else 'psq_store'
            s = f'ea = {ea}; {fn}(c, ea, {rd}, {W}, {I});'
            return s + (f' R({ra}) = ea;' if upd else '')
        X = {40: (f'-{b0}', f'-{b1}'), 72: (b0, b1), 136: (f'-fabs({b0})', f'-fabs({b1})'),
             264: (f'fabs({b0})', f'fabs({b1})'),
             528: (a0, b0), 560: (a0, b1), 592: (a1, b0), 624: (a1, b1)}
        if xo in X:
            e0, e1 = X[xo]
            return pair(e0, e1, rnd=False)
        if xo in (0, 32):
            return f'FCMP(c, {rd >> 2}, {a0}, {b0});'
        if xo in (64, 96):
            return f'FCMP(c, {rd >> 2}, {a1}, {b1});'
        if xo == 1014:
            return f'mem_zero32({ra0(ra)} + R({rb}));'
        raise Unimpl(f'op4/{xo}')


if __name__ == '__main__':
    import sys as _sys
    print(__doc__ + '\n(library - not run by hand; see 16_TOOL_REFERENCE.md)')
    _sys.exit(0)
