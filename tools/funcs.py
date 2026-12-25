"""Part of Sentinel GC (see README.md). usage: options:  env: -"""
import bisect
import os
import struct


def sext(v, bits):
    m = 1 << (bits - 1)
    return (v & (m - 1)) - (v & m)


def branch_target(w, pc):
    ""
    op = w >> 26
    if op == 18:
        li = sext(w & 0x03FFFFFC, 26)
        t = (li if w & 2 else pc + li) & 0xFFFFFFFF
        return t, ('bl' if w & 1 else 'b')
    if op == 16:
        bd = sext(w & 0xFFFC, 16)
        t = (bd if w & 2 else pc + bd) & 0xFFFFFFFF
        return t, ('bcl' if w & 1 else 'bc')
    return None, None


def is_prologue(w):

    return ((w >> 16) == 0x9421 and (w & 0x8000)) or w == 0x7C0802A6


class Analysis:
    def __init__(self, img, log=print):
        self.img = img
        self.log = log
        self.words = {}
        for s in img.exec_sections():
            for i in range(0, s.size - 3, 4):
                self.words[s.addr + i] = struct.unpack('>I', s.data[i:i + 4])[0]
        self.code_lo = min(s.addr for s in img.exec_sections())
        self.code_hi = max(s.end for s in img.exec_sections())
        self.starts = set()
        self.jumptables = {}
        self.jt_bounded = set()
        self.jt_targets = set()

    def in_code(self, a):
        return a in self.words



    _LOGIC = {28, 60, 444, 124, 316, 476, 412, 284, 24, 536, 792, 824, 26, 954, 922}
    _NOWRITE = {0, 32, 4, 151, 183, 215, 247, 407, 439, 662, 918, 150, 54, 86, 246, 278, 470, 1014, 598, 467, 144, 146,
                210, 242, 982, 854, 663, 695, 727, 759, 983, 661, 725}

    def _writes(self, x):
        ""
        op, rd, ra = x >> 26, (x >> 21) & 31, (x >> 16) & 31
        if op in (20, 21, 23, 24, 25, 26, 27, 28, 29):
            return {ra}
        if op in (7, 8, 12, 13, 14, 15, 32, 34, 40, 42, 46, 48, 50):
            return {rd} if op < 48 else set()
        if op in (33, 35, 41, 43):
            return {rd, ra}
        if op == 31:
            xo = (x >> 1) & 0x3FF
            if xo in self._NOWRITE:
                return {ra} if xo in (183, 247, 439, 695, 759, 661) else set()
            return {ra} if xo in self._LOGIC else {rd}
        return set()

    def _preds_map(self):
        if getattr(self, '_preds', None) is None:
            pr = {}
            for a, x in self.words.items():
                op = x >> 26
                if op == 18 and not x & 1:
                    off = x & 0x3FFFFFC
                    t = (off - 0x4000000 if off & 0x2000000 else off) + (0 if x & 2 else a)
                    pr.setdefault(t & 0xFFFFFFFF, []).append(a)
                elif op == 16 and not x & 1:
                    off = x & 0xFFFC
                    t = (off - 0x10000 if off & 0x8000 else off) + (0 if x & 2 else a)
                    pr.setdefault(t & 0xFFFFFFFF, []).append(a)
            self._preds = pr
        return self._preds

    @staticmethod
    def _ends_flow(x):
        ""
        return x is not None and ((x >> 26 == 18 and not x & 1) or x in (0x4E800420, 0x4E800020, 0x4C000064))

    def flow_table(self, at, reg, limit=4000):
        ""


        preds = self._preds_map()
        found, seen, steps = set(), set(), 0
        stack = [(at - 4, reg, None)]
        while stack:
            a, r, lo = stack.pop()
            while True:
                if (a, r, lo) in seen:
                    break
                seen.add((a, r, lo))
                steps += 1
                x = self.words.get(a)
                if x is None or steps > limit:
                    return None
                op = x >> 26
                if isinstance(r, tuple):
                    if op == 36 and (x >> 16) & 31 == 1 and sext(x & 0xFFFF, 16) == r[1]:
                        r = (x >> 21) & 31
                    elif 1 in self._writes(x) or (op == 37 and (x >> 16) & 31 == 1):
                        return None
                else:
                    if (op == 18 and x & 1) or x == 0x4E800421:
                        if r == 0 or 3 <= r <= 12:
                            return None
                    if op == 15 and ((x >> 21) & 31) == r:
                        if lo is None:
                            return None
                        found.add((((x & 0xFFFF) << 16) + lo) & 0xFFFFFFFF)
                        break
                    if op == 14 and ((x >> 21) & 31) == r and lo is None and (x >> 16) & 31:
                        r, lo = (x >> 16) & 31, sext(x & 0xFFFF, 16)
                    elif op == 32 and ((x >> 21) & 31) == r and (x >> 16) & 31 == 1:
                        r = ('s', sext(x & 0xFFFF, 16))

                    elif r in self._writes(x):
                        return None
                ps = [s for s in preds.get(a, ())]
                prev = self.words.get(a - 4)
                if prev is not None and not self._ends_flow(prev):
                    ps.append(a)
                if not ps:
                    break
                for s in ps[1:]:
                    stack.append((a - 4 if s == a else s, r, lo))
                s = ps[0]
                a = a - 4 if s == a else s

            if len(found) > 1:
                return None
        return found.pop() if len(found) == 1 else None

    def find_jumptables(self):
        ""
        for pc, w in self.words.items():
            if w != 0x4E800420:
                continue
            hi = lo = None
            base_reg = None
            limit = None
            table_regs = None
            other = False

            for back in range(1, 17):
                p = pc - 4 * back
                x = self.words.get(p)
                if x is None:
                    break
                op = x >> 26
                if op == 31 and ((x >> 1) & 0x3FF) == 23 and table_regs is None:
                    table_regs = {(x >> 16) & 31, (x >> 11) & 31}
                if op == 15 and hi is None and base_reg is not None and ((x >> 21) & 31) == base_reg:
                    hi = (x & 0xFFFF) << 16
                elif op in (14, 24) and lo is None:
                    rd, ra = (x >> 21) & 31, (x >> 16) & 31
                    if op == 24:
                        rd, ra = ra, (x >> 21) & 31



                    if rd == ra or (table_regs is not None and rd in table_regs):
                        base_reg = ra
                        lo = sext(x & 0xFFFF, 16) if op == 14 else (x & 0xFFFF)
                elif op == 10 and limit is None:
                    limit = (x & 0xFFFF) + 1
                if hi is not None and lo is not None and limit is not None:
                    break



                if op == 18 or (op == 19 and ((x >> 1) & 0x3FF) in (16, 528) and (x >> 21) & 0x14 == 0x14):


                    y = self.words.get(p - 4)
                    if op == 18 and not (x & 1) and y is not None and y >> 26 == 16 and not (y & 3) and ((y & 0xFFFC) == 8):
                        continue
                    break




            flow_tab = None
            if (hi is None or lo is None) and os.environ.get('SENTINEL_JT_FLOW', '1') != '0':
                for back in range(1, 8):
                    x = self.words.get(pc - 4 * back)
                    if x is not None and x >> 26 == 31 and ((x >> 1) & 0x3FF) == 23:
                        flow_tab = self.flow_table(pc - 4 * back, (x >> 16) & 31)
                        break
                if flow_tab is not None:
                    hi, lo = flow_tab & 0xFFFF0000, flow_tab & 0xFFFF
                    other = True
            if hi is None or lo is None:

                base = None
                for back in range(1, 8):
                    x = self.words.get(pc - 4 * back)
                    if x is not None and x >> 26 == 31 and ((x >> 1) & 0x3FF) == 23:
                        base = (x >> 16) & 31
                        break
                if base is None:
                    continue
                for back in range(1, 3000):
                    p = pc - 4 * back
                    x = self.words.get(p)
                    if x is None:
                        break




                    if x >> 26 == 14 and ((x >> 21) & 31) == base and ((x >> 16) & 31) != 0:
                        src = (x >> 16) & 31
                        for gap in range(1, 9):
                            y = self.words.get(p - 4 * gap)
                            if y is not None and y >> 26 == 15 and ((y >> 21) & 31) == src:
                                hi, lo = (y & 0xFFFF) << 16, sext(x & 0xFFFF, 16)
                                other = src != base
                                break
                        if hi is not None:
                            t0 = self.img.read32((hi + lo) & 0xFFFFFFFF)
                            if t0 is not None and self.in_code(t0):
                                break
                            hi = None
                if hi is None:
                    continue
            table = (hi + lo) & 0xFFFFFFFF



            rel = False
            for k in range(1, 5):
                y = self.words.get(pc - 4 * k)
                if y is None or (y >> 26 == 31 and ((y >> 1) & 0x3FF) == 23):
                    break
                if y >> 26 == 31 and ((y >> 1) & 0x3FF) == 266:
                    rel = True
                    break
            if limit is None:



                for k in range(1, 33):
                    y = self.words.get(pc - 4 * k)
                    if y is None or (y >> 26 == 18 and not y & 1) or y in (0x4E800020, 0x4E800420):
                        break
                    if y >> 26 == 10:
                        limit = (y & 0xFFFF) + 1
                        break
                if limit is None and rel:
                    continue
            targets = []
            n = limit if limit is not None else 512
            for i in range(n):
                t = self.img.read32(table + 4 * i)
                if t is not None and rel:
                    t = (table + (t - 0x100000000 if t & 0x80000000 else t)) & 0xFFFFFFFF
                if t is None or not self.in_code(t):
                    break
                targets.append(t)





            if targets and getattr(self.img, 'remapped', None) and max(abs(t - pc) for t in targets) > 0x10000:
                self.jt_rejected = getattr(self, 'jt_rejected', 0) + 1
                continue



            if targets and other:
                q = pc - 4
                while q > pc - 0x8000 and self.words.get(q) not in (None, 0x4E800020):
                    q -= 4
                if self.words.get(q) == 0x4E800020 and max(targets) < q:
                    self.jt_rejected = getattr(self, 'jt_rejected', 0) + 1
                    continue
            if targets:
                if limit is not None and len(targets) == limit:
                    self.jt_bounded.add(pc)
                self.jumptables[pc] = (table, targets)
                self.jt_targets.update(targets)
        self.log(f'  jump tables: {len(self.jumptables)} ({len(self.jt_targets)} case targets)')


    def data_code_pointers(self):
        ptrs = set()
        for s in self.img.data_sections():
            d = s.data
            for i in range(0, len(d) - 3, 4):
                v = struct.unpack('>I', d[i:i + 4])[0]
                if v & 3 == 0 and self.in_code(v):
                    ptrs.add(v)



        for s in getattr(self.img, 'remapped', ()):
            d = s.data
            for i in range(0, len(d) - 3, 4):
                v = struct.unpack('>I', d[i:i + 4])[0]
                if v & 3 or not self.in_code(v) or v in ptrs:
                    continue
                prev, w = self.words.get(v - 4), self.words.get(v)
                if prev in (0x4E800020, 0x4E800420, 0x4C000064) or (prev is not None and prev >> 26 == 18 and not prev & 1) \
                        or (w is not None and is_prologue(w)):
                    ptrs.add(v)
        return ptrs

    def find_functions(self):
        img = self.img
        self.find_jumptables()
        starts = {img.entry} | set(getattr(img, 'extra_starts', ()))
        for s in img.exec_sections():
            starts.add(s.addr)

        calls = set()
        for pc, w in self.words.items():
            t, k = branch_target(w, pc)
            if k in ('bl',) and self.in_code(t):
                starts.add(t); calls.add(t)
        n_bl = len(starts)

        dptr = self.data_code_pointers() - self.jt_targets
        starts |= dptr
        n_ptr = len(starts) - n_bl

        n_pro = 0
        for pc, w in self.words.items():
            if is_prologue(w) and pc not in starts:
                prev = self.words.get(pc - 4)
                if prev is None or prev in (0x4E800020, 0x4E800420, 0) or (prev >> 26 == 18 and not prev & 1):
                    starts.add(pc)
                    n_pro += 1
        weak = set()



        def likely_start(v):
            prev, w = self.words.get(v - 4), self.words.get(v)
            return (prev is None or prev in (0x4E800020, 0x4E800420, 0x4C000064, 0) or (prev >> 26 == 18 and not prev & 1)
                    or (w is not None and is_prologue(w)))
        for v in dptr:
            if not likely_start(v):
                weak.add(v)




        for v in set(getattr(img, 'extra_starts', ())) - calls - {img.entry}:


            if not likely_start(v) or v in self.jt_targets:
                weak.add(v)


        n_k = 0
        data_insns = getattr(img, 'data_addr_insns', ())
        for pc, w in self.words.items():
            if w >> 26 != 15 or pc in data_insns:
                continue
            reg, hi = (w >> 21) & 31, (w & 0xFFFF) << 16
            past = False
            for k in range(1, 64):
                x = self.words.get(pc + 4 * k)
                if x is None:
                    break
                op = x >> 26


                if (op == 15 and ((x >> 21) & 31) == reg) or (op == 19 and ((x >> 1) & 0x3FF) in (16, 50, 528)):
                    break
                if op in (16, 18):




                    if op == 18 and not x & 1:
                        break
                    if op == 18 and reg < 14:
                        break
                    past = True
                    continue
                if op == 14 and ((x >> 16) & 31) == reg:
                    t = (hi + sext(x & 0xFFFF, 16)) & 0xFFFFFFFF
                elif op == 24 and ((x >> 21) & 31) == reg:
                    t = hi | (x & 0xFFFF)
                else:
                    continue
                if past:
                    prev = self.words.get(t - 4)
                    if not (prev in (0x4E800020, 0x4E800420, 0x4C000064) or (prev is not None and prev >> 26 == 18 and not prev & 1)):
                        break
                if t & 3 == 0 and self.in_code(t) and t not in starts and t not in self.jt_targets:
                    starts.add(t)
                    weak.add(t)
                    n_k += 1
                break
        self.log(f'  starts: {n_bl} call targets, +{n_ptr} data pointers, +{n_pro} prologues, +{n_k} code constants')



        spans = []
        for bc, (_, tg) in self.jumptables.items():
            lo, hi = min(min(tg), bc), max(tg)


            if hi - lo <= 0x10000 or (bc in self.jt_bounded and hi - lo <= 0x40000):
                spans.append((lo, hi))
        def in_span(a):
            return any(lo < a <= hi for lo, hi in spans)
        def same_span(a, b):
            return any(lo <= a <= hi and lo < b <= hi for lo, hi in spans)
        embedded = bool(getattr(self.img, 'remapped', None))
        dropped = {a for a in weak if in_span(a)}
        starts -= dropped
        self.split_guard = len(dropped)
        self.dropped_in_switch = sorted(dropped)
        self.switch_spans = sorted(spans)

        added_total = 0
        while True:
            ss = sorted(starts)
            added = set()
            for pc, w in self.words.items():
                t, k = branch_target(w, pc)
                if k not in ('b', 'bc') or not self.in_code(t):
                    continue
                i = bisect.bisect_right(ss, pc) - 1
                fstart = ss[i]
                fend = ss[i + 1] if i + 1 < len(ss) else self.code_hi
                if not (fstart <= t < fend) and t not in starts:
                    if same_span(pc, t) and not embedded:
                        self.split_guard += 1
                        continue



                    added.add(t)
            if not added:
                break
            starts |= added
            added_total += len(added)
        self.log(f'  +{added_total} tail-call targets')



        n_cut = 0
        ss = sorted(starts)
        for bc, (_, tg) in (self.jumptables.items() if embedded else ()):
            lo, hi = min(min(tg), bc), max(tg)
            if hi - lo > 0x10000:
                continue
            i = bisect.bisect_right(ss, bc) - 1
            fstart = ss[i] if i >= 0 else bc
            fend = ss[i + 1] if i + 1 < len(ss) else self.code_hi
            out = [t for t in tg if not (fstart <= t < fend) and t not in starts]
            if out:
                starts |= set(out)
                n_cut += len(set(out))
        if n_cut:
            self.log(f'  +{n_cut} case targets of switches cut by a function start')
        self.starts = starts
        ss = sorted(starts)
        self.funcs = []
        for i, a in enumerate(ss):
            end = ss[i + 1] if i + 1 < len(ss) else None
            sec = img.section_at(a)
            if end is None or end > sec.end:
                end = sec.end
            self.funcs.append((a, end))
        self.log(f'  total functions: {len(self.funcs)}')
        return self.funcs


if __name__ == '__main__':
    import sys as _sys
    print(__doc__ + '\n(library - not run by hand; see 16_TOOL_REFERENCE.md)')
    _sys.exit(0)
