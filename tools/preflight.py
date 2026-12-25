#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json --learn --out --quiet env: -"""




























import collections
import glob
import json
import os
import re
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
sys.path.insert(0, TOOLS)
CORPUS = os.environ.get('PREFLIGHT_CORPUS') or os.path.join(ROOT, 'config', 'preflight_corpus.json')
LEVELS = ('FAIL', 'WARN', 'NEW', 'INFO')
BLR, BCTR = 0x4E800020, 0x4E800420
MMIO_BLOCKS = [(0x0000, 'CP (command processor)'), (0x1000, 'PE (pixel engine)'), (0x2000, 'VI (video)'),
               (0x3000, 'PI (processor interface)'), (0x4000, 'MI (memory)'), (0x5000, 'DSP / ARAM'),
               (0x6000, 'DI (disc)'), (0x6400, 'SI (controllers)'), (0x6800, 'EXI (memory card, RTC)'),
               (0x6C00, 'AI (audio streaming)'), (0x8000, 'GX FIFO (write-gather pipe)')]

SPR_INFO = {
    22: ('DEC', True, 'decrementer timer'), 268: ('TBL', True, 'time base'), 269: ('TBU', True, 'time base'),
    284: ('TBL (write)', True, 'time base set'), 285: ('TBU (write)', True, 'time base set'),
    920: ('HID2', True, 'locked cache / paired singles / write gather enables (stored)'),
    921: ('WPAR', True, 'write-gather pipe address (v1.43k)'),
    922: ('DMA_U', True, 'locked-cache DMA (with DMA_L)'), 923: ('DMA_L', True, 'locked-cache DMA (runtime.c)'),
    1008: ('HID0', True, 'cache control (no effect needed)'), 1009: ('HID1', True, 'clock ratio (read only)'),
    1017: ('L2CR', True, 'L2 cache control (no effect needed)'), 1019: ('ICTC', True, 'instruction cache throttling'),
    1010: ('IABR', True, 'instruction breakpoint (debugger stub clears it; no effect needed)'),
    1013: ('DABR', True, 'data breakpoint (debugger stub clears it; no effect needed)'),
    952: ('MMCR0', False, 'performance monitor - counters read 0'), 956: ('MMCR1', False, 'performance monitor'),
    953: ('PMC1', False, 'performance counter - reads 0'), 954: ('PMC2', False, 'performance counter'),
    957: ('PMC3', False, 'performance counter'), 958: ('PMC4', False, 'performance counter'),
    25: ('SDR1', False, 'page table base (unused: no MMU paging)'), 282: ('EAR', False, 'external access (eciwx/ecowx)'),
    287: ('PVR', False, 'processor version - reads 0 (real: 0x00083214 Gekko)'), 955: ('SIA', False, 'performance monitor'),
    1020: ('THRM1', False, 'thermal sensor'), 1021: ('THRM2', False, 'thermal sensor'), 1022: ('THRM3', False, 'thermal sensor'),
}
for _n in range(912, 920):
    SPR_INFO[_n] = (f'GQR{_n - 912}', True, 'paired-single quantization')
for _n, _nm in ((26, 'SRR0'), (27, 'SRR1'), (272, 'SPRG0'), (273, 'SPRG1'), (274, 'SPRG2'), (275, 'SPRG3'),
                (18, 'DSISR'), (19, 'DAR'), (1, 'XER'), (8, 'LR'), (9, 'CTR')):
    SPR_INFO[_n] = (_nm, True, 'plain register')
for _n in list(range(528, 544)):
    SPR_INFO[_n] = (f'BAT{(_n - 528) // 2}', True, 'address translation (identity mapping assumed)')


FORM_NAMES = {'19/0': 'mcrf', '19/33': 'crnor', '19/129': 'crandc', '19/193': 'crxor', '19/225': 'crnand', '19/257': 'crand',
              '19/289': 'creqv', '19/417': 'crorc', '19/449': 'cror', '31/512': 'mcrxr', '31/983': 'stfiwx', '31/476': 'nand',
              '31/55': 'lwzux', '31/567': 'lfsux', '31/662': 'stwbrx', '31/918': 'sthbrx', '31/695': 'stfsux', '31/183': 'stwux',
              '31/1014': 'dcbz', '31/234': 'addme', '63/136': 'fnabs', '63/14': 'fctiw', '63/15': 'fctiwz', '63/64': 'mcrfs',
              '63/12': 'frsp', '4/18': 'ps_div', '4/23': 'ps_sel', '4x/6': 'psq_lx', '4x/7': 'psq_stx', '4x/38': 'psq_lux',
              '4x/39': 'psq_stux', '31/534': 'lwbrx', '31/790': 'lhbrx', '31/597': 'lswi', '31/725': 'stswi', '31/533': 'lswx'}


LIBS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'libknowledge.json')


def known_libraries(text, shapes=()):
    ""

    out = []
    for lib in json.load(open(LIBS)).get('libraries', []):
        m = next((k for k in lib.get('markers', []) if k in text), None)
        sh = next((x for x in shapes if x.startswith(lib['name'])), None)
        if m or sh:
            out.append((lib, f'marker "{m}"' if m else f'known bug shape "{sh}"'))
    return out


def missing_executables(game_json, mods):
    ""

    try:
        built = set((json.load(open(game_json, encoding='utf-8')).get('modules') or {}).values())
    except (OSError, ValueError):
        return []
    return sorted(v for v in (mods or {}).values() if v not in built)


def form_name(k):
    import coverage
    return FORM_NAMES.get(k) or coverage.NAMES.get(k) or k


def sext(v, bits):
    m = 1 << (bits - 1)
    return (v & (m - 1)) - (v & m)


def resolve(arg):
    ""
    if os.path.isdir(arg) and os.path.isdir(os.path.join(arg, 'sys')):
        return os.path.abspath(arg), None
    lj = os.path.join(libpaths.game_dir(arg, os.path.join(ROOT, 'games')), 'launch.json')
    if os.path.exists(lj):
        for a in json.load(open(lj))['args']:
            m = re.match(r'(.*/import/[^/]+)/', a)
            if m:
                return m.group(1), arg
    return None, None







RULES = {
    'untranslated-ref':  ('history', 'code the game points to (calls, pointers, constants built in registers, REL '
                                     'references) that the function finder never translated -> crash at that address'),
    'unreached-funcs':   ('present', 'unreachable blocks that look like whole functions (a missed entry point?)'),
    'ghidra-switch-differs': ('present', 'a switch whose cases Ghidra\'s own analysis sees differently (v2.01u, 02 #555: '
                                         'one of the two found the wrong jump table; tools/ghidraswitch.py)'),
    'untranslated-insn': ('present', 'an instruction form the translator lacks'),
    'untested-insn':     ('present', 'instruction forms with no instruction test in tools/audit/harness.py'),
    'fpscr-readers':     ('present', 'code reading the FP result class (mcrfs/mffs): FPRF must be computed there'),
    'gekko-estimates':   ('present', 'frsqrte/fres/ps_rsqrte/ps_res: table estimates on Gekko, not exact'),
    'spr-unemulated':    ('present', 'special registers Sentinel stores without emulating'),
    'lmw-base-in-range': ('present', 'lmw that loads its own base register (address must be taken once)'),
    'locked-cache':      ('present', 'locked L1 cache (dcbz_l, locked-cache DMA)'),
    'switch-span-crosses-start': ('present', 'a function start between a switch\'s bctr and its farthest case: the cases past '
                                     'it land in another "function" and the jump goes nowhere (v1.70 Star Fox Assault froze at '
                                     'start, 02 #266); guessed starts there are ignored (INFO), a real one = WARN'),
    'nonlocal-jumps':    ('present', 'the C library\'s setjmp / longjmp: a longjmp must unwind the host stack (v1.52c, 02 '
                                     '#228); a setjmp the recompiler cannot see (called through a pointer) = WARN'),
    'hw-read-unset':     ('present', 'hardware registers the game reads that the runtime never sets (read 0)'),
    'hw-unknown':        ('present', 'hardware registers the runtime source never mentions'),
    'dvd-streaming':     ('present', 'DVD audio streaming (DI E1) with stream files on the disc'),
    'dsp-program':       ('present', 'the DSP sound program (known hash -> which emulation; unknown -> WARN)'),
    'movies':            ('present', 'movie files decoded by the game on the CPU'),
    'library-risks':     ('present', 'known libraries (tools/libknowledge.json, GHIDRA-SCAN 4) and what went wrong with them in '
                                     'other games - where to look first'),
    'known-shapes':      ('present', 'known bug shapes (tools/knownshapes.json, GHIDRA-SCAN 5): library routines with a known '
                                     'Sentinel problem, patched at conversion (Rogue Leader / Super Monkey Ball MusyX clock, 02 #281)'),
    'rel-modules':       ('present', 'REL modules loaded at run time: scanned like the main executable (v1.43z) and '
                                     'their references into the DOL must be translated'),
    'extra-executables': ('present', 'extra executables / ELF files on the disc (module or data?)'),
    'missing-executable': ('present', 'a program file on the disc that the built game does not contain (it crashes on '
                                      'loading it: NightFire\'s driving.elf, v1.59a, 02 #239)'),
    'own-fault-handler': ('present', 'the game runs its own virtual memory (the SDK\'s VMBASE: a page table and its own '
                                     'page-fault handler at 0x300) - the path behind the 2.01d stack overflow on Windows (Prince '
                                     'of Persia, From Russia With Love, Everything or Nothing, Splinter Cell, Hit & Run, X-Men '
                                     'Legends II; 02 #467): test it on Windows first'),
    'never-seen':        ('present', 'features no learned game has (config/preflight_corpus.json)'),
    'entry-patches-code': ('present', 'the DOL entry point is a stub that writes instructions into the program before __start '
                                      '(Tony Hawk\'s Pro Skater 3, 02 #269): converted as patched (tools/bootpatch.py)'),

    'test-run-features': ('run', 'hardware features the running game uses that Sentinel does not emulate, crashes'),
    'test-run-graphics': ('run', 'special graphics features the running game switched on (runtime/hwcov.c inventory)'),
    'test-run-hardware': ('run', 'hardware registers/bits the running game sets that Sentinel never reads and no learned '
                                 'game set (tools/hwcov.py vs config/hwcov_corpus.json; v1.44d, 02 #203)'),
    'test-run-diff':     ('run', 'the test run behaved differently from the previous Build\'s (crash, stall, primitives, '
                                 'disc files, modules, features): regression alarm (scanrun.compare; v1.44d, 02 #203)'),
    'test-run-hitch':    ('run', 'the game survives a 1.5 s GPU hitch (scanrun --hitch: GPU=1 + GX_DELAY; cloud / backtest '
                                 'only): it keeps drawing and does not reset its GPU (TP froze, v1.52f 02 #232)'),
}



TESTED_ELSEWHERE = {'63/26': 'fpesttest.py', '59/24': 'fpesttest.py', '4/26': 'fpesttest.py', '4/24': 'fpesttest.py',
                    '63/64': 'fprftest.py', '46': 'lmwtest.py'}

class Scan:
    def __init__(self, imp, name=None):
        import identify
        from elfimg import Image
        from funcs import Analysis
        from emit import Translator
        self.imp, self.name = imp, name
        self.plan = identify.identify(imp)
        self.name = name or self.plan.get('name') or self.plan.get('id')
        self.exe = os.path.join(imp, self.plan['main_exe'])
        self.exe = self.unpacked(self.exe)
        self.findings = []
        self.fired = {}
        self.features = collections.defaultdict(set)
        self.img = Image(self.exe)
        rd = os.path.join(libpaths.game_dir(name or '', os.path.join(ROOT, 'games')), 'src', 'rel_dol_targets.txt') if name else ''
        if rd and os.path.exists(rd):
            self.img.extra_starts = sorted(int(l.split()[0], 16) for l in open(rd) if l.strip() and not l.startswith('#'))
        elif self.plan.get('rels'):
            import rel as relmod
            t = set()
            for x in self.plan['rels']:
                try:
                    t |= relmod.dol_code_targets(relmod.Rel(relmod.read_bytes(imp, x['path']), x['path']), self.img.is_exec)
                except Exception:
                    pass
            self.img.extra_starts = sorted(t)
        self.ana = Analysis(self.img, log=lambda *a: None)
        self.ana.find_jumptables()
        self.funcs = self.ana.find_functions()
        self.tr = Translator(self.img, self.ana, {})
        self.words = self.ana.words
        self.raw = open(self.exe, 'rb').read()

    def add(self, level, area, msg, note='', rule=''):
        assert not rule or rule in RULES, rule
        self.findings.append((level, area, msg, note))
        if rule and (rule not in self.fired or LEVELS.index(level) < LEVELS.index(self.fired[rule])):
            self.fired[rule] = level


    def unpacked(self, exe):
        ""



        try:
            import dolunpack
            if not dolunpack.looks_packed(exe):
                return exe
            up = os.path.join(libpaths.game_dir(self.name or '', os.path.join(ROOT, 'games')), 'prepare', 'main.unpacked.dol')
            if not (self.name and os.path.exists(up)):
                import tempfile
                up = os.path.join(tempfile.mkdtemp(prefix='preflight_unpack_'), 'main.unpacked.dol')
                if dolunpack.run(exe, up)[0] != 'unpacked' or not os.path.exists(up):
                    return exe
            self.unpacked_from = exe
            return up
        except Exception:
            return exe

    def ghidra_switch_check(self):
        ""

        try:
            import ghidraswitch
            r = ghidraswitch.load(self.name, libpaths.game_dir(self.name or '', os.path.join(ROOT, 'games'))) if self.name else None
        except Exception:
            r = None
        if not r:
            return
        bad = [d for d in r.get('differ', []) if d.get('kind', 'conflict') != 'superset']
        for d in bad[:8]:
            self.add('WARN', 'code', f'switch at {d["bctr"]}: Ghidra sees {d["ghidra"]} case(s), Sentinel {d["ours"]} (only Sentinel: '
                     f'{" ".join(d["only_ours"]) or "-"}; only Ghidra: {" ".join(d["only_ghidra"]) or "-"}) - one of the two '
                     f'found the wrong jump table; Sentinel\'s is the one translated (ghidraswitch.py show {self.name})',
                     '02 #555', rule='ghidra-switch-differs')
        if len(bad) > 8:
            self.add('WARN', 'code', f'{len(bad) - 8} more switch(es) where Ghidra and Sentinel disagree (ghidraswitch.py show '
                     f'{self.name})', '02 #555', rule='ghidra-switch-differs')

    def converted_starts(self, referenced):
        ""
        out = getattr(self, 'out', None)
        if not out or not referenced:
            return set()
        want = {f'void f_{a:08x}(Ctx *c) {{': a for a, _ in referenced}
        got = set()
        for p in glob.glob(os.path.join(out, 'src', 'code_*.c')):
            try:
                for ln in open(p, errors='replace'):
                    if ln.startswith('void f_') and ln.rstrip() in want:
                        got.add(want[ln.rstrip()])
            except OSError:
                pass
        return got

    def reach(self):
        words, tr, jts = self.words, self.tr, self.ana.jumptables
        reached, orphans = set(), []
        for s, e in self.funcs:
            r, work = set(), [s]
            while work:
                pc = work.pop()
                while s <= pc < e and pc not in r:
                    r.add(pc)
                    w = words[pc]
                    term, tg = tr.flow(pc, w)
                    work += [t for t in tg if s <= t < e]
                    if w == BCTR and pc in jts:
                        work += [t for t in jts[pc][1] if s <= t < e]
                    if term:
                        break
                    pc += 4
            reached |= r
            run = []
            for pc in range(s, e, 4):
                if pc in r or words.get(pc, 0) in (0, 0x60000000):
                    if run:
                        orphans.append(run); run = []
                    continue
                run.append(pc)
            if run:
                orphans.append(run)



        from emit import FuncCtx, Unimpl
        fc = FuncCtx(tr, 0, 0xFFFFFFFF); fc.jt = {}; fc.needs_jb = False
        import bisect
        starts = sorted(a for a, _ in self.funcs)
        self.datafn = set()
        for a, e in self.funcs:
            w0 = words.get(a, 0)
            bad = w0 == 0
            if not bad:
                try:
                    tr.insn(fc, a, w0, probe=True)
                except Unimpl:
                    bad = True
                except Exception:
                    pass
            if bad or any(words[p] >> 26 == 0 for p in range(a, e, 4) if p in reached):
                self.datafn.add(a)
        drop = {p for a, e in self.funcs if a in self.datafn for p in range(a, e, 4)}
        self.reached = reached - drop
        orphans = [r for r in orphans if r[0] not in drop]
        return orphans

    def code_refs(self):
        ""

        refs = collections.defaultdict(set)
        words = self.words
        for pc, w in words.items():
            if w >> 26 != 15:
                continue
            reg, hi = (w >> 21) & 31, (w & 0xFFFF) << 16
            for k in range(1, 64):
                x = words.get(pc + 4 * k)
                if x is None:
                    break
                op = x >> 26
                if op == 15 and ((x >> 21) & 31) == reg:
                    break
                if op == 14 and ((x >> 16) & 31) == reg:
                    t = (hi + sext(x & 0xFFFF, 16)) & 0xFFFFFFFF
                elif op == 24 and ((x >> 21) & 31) == reg:
                    t = hi | (x & 0xFFFF)
                else:
                    continue
                if t in words:
                    refs[t].add(f'code {pc:08x}')
                break
        for sec in self.img.data_sections():
            d = sec.data
            for i in range(0, len(d) - 3, 4):
                v = struct.unpack('>I', d[i:i + 4])[0]
                if v in words and not v & 3:
                    refs[v].add(f'data {sec.addr + i:08x}')
        return refs

    def run_consts(self, run):
        ""
        out, inrun = set(), set(run)
        for pc in run:
            w = self.words[pc]
            if w >> 26 != 15:
                continue
            reg, hi = (w >> 21) & 31, (w & 0xFFFF) << 16
            for k in range(1, 16):
                x = self.words.get(pc + 4 * k)
                if x is None or pc + 4 * k not in inrun:
                    break
                if x >> 26 == 14 and ((x >> 16) & 31) == reg:
                    out.add((hi + sext(x & 0xFFFF, 16)) & 0xFFFFFFFF); break
                if x >> 26 == 24 and ((x >> 21) & 31) == reg:
                    out.add(hi | (x & 0xFFFF)); break
        return out

    def check_switches(self):
        ""





        ana = self.ana
        spans = getattr(ana, 'switch_spans', [])
        dropped = getattr(ana, 'dropped_in_switch', [])
        if dropped:
            self.add('INFO', 'code', f'{len(dropped)} guessed function start(s) inside switches ignored (a data word or code '
                     'constant that only looks like a code address): ' + ' '.join(f'{a:08x}' for a in dropped[:8])
                     + (' ...' if len(dropped) > 8 else ''), '02 #199 #266', rule='switch-span-crosses-start')
        if getattr(self.img, 'remapped', None) or not spans:
            return
        import bisect
        ss = sorted(s for s, _ in self.funcs)
        sset = set(ss)
        ends = lambda p: p in (0x4E800020, 0x4E800420, 0x4C000064, 0) or (p >> 26 == 18 and not p & 1)
        cut = []
        for bc, (_, tg) in ana.jumptables.items():
            lo, hi = min(min(tg), bc), max(tg)
            if hi - lo > 0x10000:
                continue
            i = bisect.bisect_right(ss, lo)
            if i >= len(ss) or ss[i] > hi:
                continue
            a = ss[i]



            if ends(self.words.get(a - 4, 0)) or all(t in sset for t in tg if t >= a):
                continue
            cut.append((bc, a))
        for lo, a in cut[:8]:
            self.add('WARN', 'code', f'the switch at {lo:08x} (its jump) is cut by the function start {a:08x} (between its jump and its '
                     'farthest case): its cases past the cut are in another function - the jump to them fails (a game '
                     'freeze or crash there)', '02 #199 #266', rule='switch-span-crosses-start')
        if len(cut) > 8:
            self.add('WARN', 'code', f'... {len(cut) - 8} more switches cut by a function start', '02 #266', rule='switch-span-crosses-start')
        self.features['switch_cut'] = {f'{lo:08x}' for lo, _ in cut}

    def check_code(self):
        try:
            import bootpatch
            bp = bootpatch.entry_patches(self.img)
            if bp:
                what = ', '.join(f'{q["addr"][2:]} = {int(q["value"], 16):08x}' for q in bp[:4])
                cm = os.path.join(getattr(self, 'out', None) or '', 'src', 'config.merged.json')
                have = set()
                if getattr(self, 'out', None) and os.path.exists(cm):
                    try:
                        have = {int(str(x['addr']), 0) for x in json.load(open(cm)).get('code_patches', [])}
                    except (OSError, ValueError, KeyError):
                        pass
                missing = [q for q in bp if int(q['addr'], 0) not in have]
                if getattr(self, 'out', None) and os.path.exists(cm) and missing:
                    self.add('FAIL', 'code', f'the entry point {self.img.entry:08x} writes {len(bp)} instruction(s) into the program '
                             f'before __start ({what}) but this build converted the ORIGINAL code: what runs is not what the CPU '
                             'would run (a crash at boot: Tony Hawk\'s Pro Skater 3)', '02 #269', rule='entry-patches-code')
                else:
                    self.add('INFO', 'code', f'the entry point {self.img.entry:08x} writes {len(bp)} instruction(s) into the program '
                             f'before __start ({what}) - converted as the CPU will run them (code patches)', '02 #269',
                             rule='entry-patches-code')
        except Exception:
            pass
        orphans = self.reach()
        starts = {s for s, _ in self.funcs}
        self.ptr_starts = []
        jt = set(getattr(self.ana, 'jt_targets', ()) or ())
        refs = self.code_refs()
        n_fn, n_words = len(self.funcs), len(self.words)
        self.add('INFO', 'code', f'{os.path.basename(self.exe)}: {n_words} code words, {n_fn} functions, '
                 f'{100 * len(self.reached) / max(1, n_words):.1f} % of the code reachable from them')
        likely, referenced = [], []
        for run in orphans:
            a = run[0]
            ws = [self.words[p] for p in run]
            ends = any(w in (BLR, BCTR, 0x4C000064) or (w >> 26 == 18 and not w & 1) for w in ws)
            prev = self.words.get(a - 4, 0)
            after_end = prev in (BLR, BCTR, 0x4C000064) or (prev >> 26 == 18 and not prev & 1)
            if len(run) >= 2 and ends and after_end:
                likely.append(a)



            inrun = set(run)
            consts = self.run_consts(run)
            def outside(p):
                ext = []
                for r in refs.get(p, set()):
                    a2 = int(r[5:], 16)
                    if r.startswith('code ') and a2 in inrun:
                        continue
                    if r.startswith('data ') and any(c <= a2 < c + 0x400 for c in consts):
                        continue
                    ext.append(r)
                return ext
            hit = [p for p in run if p not in starts and outside(p)]
            if hit:
                referenced.append((hit[0], sorted(outside(hit[0]))[:2]))





                if hit[0] == a and len(run) >= 2 and ends and after_end and a not in jt:
                    self.ptr_starts.append(a)
        self.ghidra_switch_check()
        done = self.converted_starts(referenced)
        for a, why in referenced[:12]:
            if a in done:
                self.add('INFO', 'code', f'code at {a:08x} is reached only through a pointer ({", ".join(why)}) - translated '
                         'as a routine of its own (pointer_starts.txt)', '02 #552', rule='untranslated-ref')
                continue
            self.add('FAIL', 'code', f'untranslated code at {a:08x} is referenced ({", ".join(why)}): a call through that '
                     f'pointer crashes with "indirect call to unknown address {a:08x}"'
                     + (' - written to pointer_starts.txt: the next Update translates it' if a in self.ptr_starts else
                        ' - a SWITCH CASE (a jump table holds it), not a routine: check which switch the table belongs to'
                        if a in jt else ''),
                     '02 #165 #189', rule='untranslated-ref')
        if len(referenced) > 12:
            self.add('FAIL', 'code', f'... {len(referenced) - 12} more referenced untranslated addresses', '02 #189', rule='untranslated-ref')
        if likely:
            self.add('WARN', 'code', f'{len(likely)} unreachable code blocks that look like whole functions (after a '
                     f'return, ending in one) - dead code, or functions only reached by a computed pointer: '
                     + ' '.join(f'{a:08x}' for a in likely[:10]) + (' ...' if len(likely) > 10 else ''), '02 #189', rule='unreached-funcs')
        self.features['orphan_referenced'] = {f'{a:08x}' for a, _ in referenced}
        ind = sum(1 for p in self.reached if self.words[p] in (0x4E800421, BCTR))
        self.add('INFO', 'code', f'{ind} indirect branches (bctr/bctrl: function pointers, switch tables, virtual calls)')


    def check_cpu(self):
        from emit import FuncCtx, Unimpl
        import coverage
        sys.argv, saved = ['harness', '1'], sys.argv
        try:
            import harness
        finally:
            sys.argv = saved
        tested = {coverage.key(w) for _, w, _ in harness.T} | {'16', '18', '19/16', '19/528'}

        tested |= set(TESTED_ELSEWHERE)
        forms = collections.Counter()
        unimpl = collections.Counter()
        seen = set()
        fc = FuncCtx(self.tr, 0, 0xFFFFFFFF); fc.jt = {}; fc.needs_jb = False
        sprs_r, sprs_w = collections.Counter(), collections.Counter()
        spr_fn = collections.defaultdict(set)
        import bisect
        starts = sorted(a for a, _ in self.funcs)
        fn_of = lambda p: starts[bisect.bisect_right(starts, p) - 1]
        datafn = self.datafn
        if datafn:
            self.add('INFO', 'cpu', f'{len(datafn)} "functions" are data kept in the code section (first word no '
                     f'instruction, e.g. {min(datafn):08x}): never executed, ignored here')
        for pc in self.reached:
            if fn_of(pc) in datafn:
                continue
            w = self.words[pc]
            k = coverage.key(w)
            forms[k] += 1
            if w >> 26 == 31 and ((w >> 1) & 0x3FF) in (339, 467):
                spr = ((w >> 16) & 31) | (((w >> 11) & 31) << 5)
                (sprs_r if ((w >> 1) & 0x3FF) == 339 else sprs_w)[spr] += 1
                spr_fn[fn_of(pc)].add(spr)
            if w in seen:
                continue
            seen.add(w)
            try:
                self.tr.insn(fc, pc, w, probe=True)
            except Unimpl as e:
                unimpl[str(e)] += 1
            except Exception:
                pass
        for k, n in unimpl.most_common():
            self.add('FAIL', 'cpu', f'instruction form {k} is not translated ({n} distinct words): those code paths stop '
                     f'with "untranslated instruction"', 'emit.py', rule='untranslated-insn')
        unt = {k: n for k, n in forms.items() if k not in tested}
        if unt:
            self.add('WARN', 'cpu', 'instruction forms with no instruction test (tools/audit/harness.py): ' +
                     ', '.join(f'{form_name(k)} x{n}' for k, n in sorted(unt.items(), key=lambda x: -x[1])[:12]), rule='untested-insn')
        self.features['forms'] = set(forms)

        fp_ops = lambda w: (w >> 26 == 59) or (w >> 26 == 63 and (((w >> 1) & 31) in (18, 20, 21, 22, 24, 25, 26, 28, 29, 30, 31)
                                                                   or ((w >> 1) & 0x3FF) in (0, 32, 12))) or (w >> 26 == 4)
        readers, cross = 0, []
        for s, e in self.funcs:
            first_fp = None
            for pc in range(s, e, 4):
                w = self.words.get(pc, 0)
                if pc in self.reached and fp_ops(w) and first_fp is None:
                    first_fp = pc
                if pc in self.reached and w >> 26 == 63 and ((w >> 1) & 0x3FF) in (64, 583):
                    readers += 1
                    field = (w >> 18) & 7
                    if ((w >> 1) & 0x3FF) == 64 and field in (3, 4) and first_fp is None:
                        cross.append(pc)
        if readers:
            self.add('INFO', 'cpu', f'{readers} FPSCR reads (mcrfs/mffs): the result class (FPRF) is kept in those '
                     f'functions (supported since v1.43v)', '02 #190', rule='fpscr-readers')
            self.features['fpscr_reader'] = {'yes'}


        from funcs import branch_target
        keeps = set()
        for s0, e0 in self.funcs:
            if any(self.words.get(p, 0) >> 26 == 63 and ((self.words[p] >> 1) & 0x3FF) in (64, 583) for p in range(s0, e0, 4)):
                keeps.add(s0)
        preds = collections.defaultdict(set)
        for p in self.reached:
            t, k = branch_target(self.words[p], p)
            if t is not None:
                preds[t].add(fn_of(p))
        cross = [pc for pc in cross if not (preds.get(fn_of(pc), set()) & keeps)]
        for pc in cross[:6]:
            self.add('WARN', 'cpu', f'mcrfs at {pc:08x} reads the FP result class before its function computed one - '
                     f'it depends on the CALLER\'s last FP result (FPRF is only kept inside FPSCR-reading functions)', '02 #190', rule='fpscr-readers')


        flen = dict(self.funcs)
        dumps = {f for f, ss in spr_fn.items() if len(ss) >= 6 or (flen[f] - f) <= 12}
        quiet = []
        for spr, n in sorted((sprs_r + sprs_w).items()):
            name, ok, what = SPR_INFO.get(spr, (f'SPR {spr}', None, 'unknown special register'))
            rw = ('r' if spr in sprs_r else '') + ('w' if spr in sprs_w else '')
            self.features['spr'].add(name)
            if ok is not False and ok is not None:
                continue
            outside = [f for f, ss in spr_fn.items() if spr in ss and f not in dumps]
            if not outside:
                quiet.append(name)
            elif ok is False:
                self.add('WARN', 'cpu', f'uses {name} ({what}; {rw}) in {len(outside)} function(s), e.g. f_{outside[0]:08x}',
                         'runtime.c ppc_mtspr', rule='spr-unemulated')
            else:
                self.add('WARN', 'cpu', f'uses special register {spr} ({rw}) Sentinel has no entry for, in f_{outside[0]:08x} '
                         f'- stored, no effect', rule='spr-unemulated')
        if quiet:
            self.add('INFO', 'cpu', f'unemulated special registers only in OS register dump / init code or SDK accessors (PPCMtpmc1...; harmless): '
                     + ', '.join(quiet), rule='spr-unemulated')
        lmw_in = [p for p in self.reached if self.words[p] >> 26 == 46 and 0 < ((self.words[p] >> 16) & 31) >= ((self.words[p] >> 21) & 31)]
        if lmw_in:
            self.add('INFO', 'cpu', f'{len(lmw_in)} lmw with the base register among the loaded ones (e.g. {lmw_in[0]:08x}; '
                     f'the SDK debugger stub): address taken once since v1.43w', '02 #191', rule='lmw-base-in-range')
        est = collections.Counter()
        for p in self.reached:
            w = self.words[p]
            if (w >> 26 == 63 and ((w >> 1) & 31) == 26) or (w >> 26 == 4 and ((w >> 1) & 31) == 26):
                est['frsqrte/ps_rsqrte'] += 1
            elif (w >> 26 == 59 and ((w >> 1) & 31) == 24) or (w >> 26 == 4 and ((w >> 1) & 31) == 24):
                est['fres/ps_res'] += 1
        if est:
            self.add('INFO', 'cpu', 'estimate instructions (Gekko table results, emulated since v1.43y): ' +
                     ', '.join(f'{k} x{n}' for k, n in est.most_common()), '02 #196', rule='gekko-estimates')
        try:
            import sdkscan
            sj = [f for f, e in self.funcs if sdkscan.SIGS['Setjmp'][0]([self.words[a] for a in range(f, e, 4) if a in self.words])]
            lj = [f for f, e in self.funcs if sdkscan.SIGS['Longjmp'][0]([self.words[a] for a in range(f, e, 4) if a in self.words])]
        except Exception:
            sj = lj = []
        if sj or lj:
            def bl_to(t):
                return [p for p in self.reached if self.words[p] >> 26 == 18 and self.words[p] & 3 == 1 and
                        (p + (((self.words[p] & 0x03FFFFFC) ^ 0x02000000) - 0x02000000)) & 0xFFFFFFFF == t]
            sites = [p for t in sj for p in bl_to(t)]
            ljs = [p for t in lj for p in bl_to(t)]
            ptr = [t for t in sj if t.to_bytes(4, 'big') in self.raw]
            if lj and not sj:
                self.add('WARN', 'cpu', f'longjmp at {lj[0]:08x} but no recognised setjmp: a longjmp would return into the code it '
                         f'jumps out of (crash)', '02 #228', rule='nonlocal-jumps')
            elif ptr:
                self.add('WARN', 'cpu', f'setjmp {ptr[0]:08x} is also referenced as data (called through a pointer?): such a call '
                         f'site cannot be bound - a longjmp to it returns normally ("[ctx] longjmp ... without a bound setjmp")',
                         '02 #228', rule='nonlocal-jumps')
            else:
                self.add('INFO', 'cpu', f'setjmp / longjmp in use: {len(sites)} setjmp call site(s), {len(ljs)} longjmp call(s) - '
                         f'each setjmp site is bound to its host frame since v1.52c', '02 #228', rule='nonlocal-jumps')
            self.features['nonlocal_jumps'] = {'setjmp'}
        if any(self.words[p] >> 26 == 4 and ((self.words[p] >> 1) & 0x3FF) == 1014 for p in self.reached):
            self.add('INFO', 'cpu', 'dcbz_l (locked-cache line clear): locked cache in use (emulated: g_lockedcache)', rule='locked-cache')
            self.features['locked_cache'] = {'dcbz_l'}


    def mmio_mentions(self):
        try:
            import hwcov
            cons = hwcov.scan().get('mmio', {})
        except Exception:
            cons = {}
        src = ''.join(open(f, errors='replace').read() for f in glob.glob(os.path.join(ROOT, 'runtime', '*.c')))
        return cons, src

    def check_hw(self):
        words = self.words
        acc = collections.defaultdict(set)
        streaming = []
        for pc in self.reached:
            w = words[pc]


            if (w & 0xFFFF) == 0xE100 and ((w >> 26 == 15 and not (w >> 16) & 31) or w >> 26 == 25):
                streaming.append((pc, 0xE100))
            if w >> 26 != 15 or (w & 0xFFFF) not in (0xCC00, 0xCD00):
                continue
            base = {(w >> 21) & 31: 0}
            for k in range(1, 48):
                x = words.get(pc + 4 * k)
                if x is None or x >> 26 in (16, 18) or x == BLR:
                    break
                op, rt, ra = x >> 26, (x >> 21) & 31, (x >> 16) & 31
                if op == 14 and ra in base:
                    base[rt] = base[ra] + sext(x & 0xFFFF, 16)
                    continue
                if 32 <= op <= 55 and ra in base:
                    off = (base[ra] + sext(x & 0xFFFF, 16)) & 0xFFFF
                    acc[off].add('w' if op in (36, 37, 38, 39, 44, 45, 52, 53, 54, 55) else 'r')
                    if rt in base and op < 36:
                        del base[rt]
                    continue
                if rt in base and op not in (36, 37, 38, 39, 44, 45):
                    del base[rt]
                if not base:
                    break
        cons, src = self.mmio_mentions()
        by_block = collections.defaultdict(list)
        unknown = []
        for off in sorted(acc):
            blk = max((b for b in MMIO_BLOCKS if b[0] <= off), key=lambda b: b[0])
            by_block[blk[1]].append(off)
            self.features['mmio'].add(f'{off:04x}:{"".join(sorted(acc[off]))}')
            mentioned = (off in cons or (off & ~1) in cons or (off & ~3) in cons or re.search(rf'0x0*{off:x}\b', src, re.I)
                         or re.search(rf'0x0*{off & ~3:x}\b', src, re.I))
            if not mentioned and off < 0x8000:
                unknown.append(off)


        known_ok = {0x401C: 'MI', 0x401E: 'MI', 0x4020: 'MI', 0x4022: 'MI', 0x4024: 'MI'}
        harmless = [o for o in unknown if o in known_ok]
        if harmless:
            self.add('INFO', 'hardware', 'memory-protection status registers (read 0 = no fault, as on a healthy console): '
                     + ' '.join(f'{0xCC000000 + o:08x}' for o in harmless))
        unknown = [o for o in unknown if o not in known_ok]
        readonly = [o for o in unknown if acc[o] == {'r'}]
        unknown = [o for o in unknown if o not in readonly]
        self.add('INFO', 'hardware', 'registers addressed with constants: ' +
                 '; '.join(f'{b} {len(v)}' for b, v in sorted(by_block.items())))
        if readonly:
            self.add('WARN', 'hardware', 'registers the game READS that the runtime never sets (read 0): ' +
                     ' '.join(f'{0xCC000000 + o:08x}' for o in readonly[:16]), 'hw.c mmio_read', rule='hw-read-unset')
        if unknown:
            self.add('INFO', 'hardware', 'registers the runtime source never mentions (plain storage, no hardware effect): ' +
                     ' '.join(f'{0xCC000000 + o:08x}{"".join(sorted(acc[o]))}' for o in unknown[:16]), rule='hw-unknown')
        if streaming:
            exts = {os.path.splitext(f)[1].lower() for f in self.disc_files()}


            if exts & {'.adp', '.dtk'}:


                self.add('INFO', 'hardware', f'DVD audio streaming (DI command E1 at {streaming[0][0]:08x}) and stream files '
                         f'on the disc ({", ".join(sorted(exts & {".adp", ".dtk"}))}): music streamed from '
                         f'the disc: emulated (runtime/dtk.c, v1.43y)', '[dtk] music stream starts', rule='dvd-streaming')
                self.features['dvd_streaming'] = {'yes'}
            else:
                self.add('INFO', 'hardware', 'DVD audio streaming code is linked in (DI command E1) but the disc has no '
                         'ADP/DTK stream files - probably unused', rule='dvd-streaming')


    def known_ucodes(self):
        known = {}
        ax = open(os.path.join(ROOT, 'runtime', 'ax.c'), errors='replace').read()
        m = re.search(r'known\[\]\s*=\s*\{([^}]*)\}', ax)
        for h in re.findall(r'0x([0-9a-fA-F]{8})', m.group(1) if m else ''):
            known[int(h, 16)] = 'AX (emulated)'
        zl = open(os.path.join(ROOT, 'runtime', 'zelda.c'), errors='replace').read()
        for h, nm in re.findall(r'\{\s*0x([0-9a-fA-F]{8})\s*,\s*[^,]+,\s*"([^"]+)"\s*\}', zl):
            known[int(h, 16)] = f'Zelda-type ({nm} family, emulated)'
        return known

    def check_sound(self):
        known, b = self.known_ucodes(), self.raw
        found = []
        for i in range(0, len(b) - 16, 4):
            if b[i] != 0x02 or b[i + 1] != 0x9F or b[i + 4] != 0x02 or b[i + 5] != 0x9F:
                continue
            h = 0
            for k in range(min(0x6000, len(b) - i)):
                h ^= b[i + k]; h = ((h << 3) | (h >> 29)) & 0xFFFFFFFF
                if h in known:
                    found.append((i, k + 1, h)); break
        if found:
            for i, n, h in found[:3]:
                self.add('INFO', 'sound', f'DSP sound program at file offset {i:#x} ({n} bytes, hash {h:08x}): {known[h]}', rule='dsp-program')
                self.features['ucode'].add(f'{h:08x}')
        else:
            vt = next((i for i in range(0, len(b) - 16, 4) if b[i:i + 2] == b'\x02\x9f' and b[i + 4:i + 6] == b'\x02\x9f'
                       and b[i + 8:i + 10] == b'\x02\x9f'), None)


            learned = os.path.exists(CORPUS) and self.plan.get('id') in json.load(open(CORPUS))
            self.add('INFO' if learned else 'WARN', 'sound', ('a DSP program is in the executable (vector table at file offset %#x) but its hash is '
                     'not in the runtime\'s lists' % vt if vt is not None else 'no DSP program found in the executable') +
                     ' - only the boot log ("[ax] ucode hash" / "[zelda]") can tell whether the sound is emulated '
                     '(Mario Kart: not matched here, emulated at run time)' + ('; this game is learned (ported and played: '
                     'its sound works)' if learned else ''), 'ax.c / zelda.c', rule='dsp-program')
        txt = b.decode('latin-1')
        libs = sorted(set(re.findall(r'<< Dolphin SDK - (\w+)\s+release build: ([A-Za-z]{3} +\d+ \d{4})', txt)))
        if libs:
            self.add('INFO', 'sound', 'SDK libraries (version strings): ' + ', '.join(f'{n} {d}' for n, d in libs))
            self.features['sdk'] = {n for n, _ in libs}
        try:
            import sdkscan
            pt, hits = sdkscan.shape_patches(self.words, self.funcs)
            for name, at in hits.items():
                self.add('INFO' if len(at) == 1 else 'WARN', 'sound' if 'MusyX' in name else 'code',
                         f'known bug shape "{name}" at {", ".join(f"{x:08x}" for x in at)}: ' +
                         ('patched at conversion (tools/knownshapes.json)' if len(at) == 1 else
                          'found more than once - ambiguous, NOT patched (check by hand)'), rule='known-shapes')
                self.features['shapes'].add(name)
        except Exception as x:
            self.add('INFO', 'code', f'known bug shapes not looked up: {type(x).__name__}: {x}')
        mids = [n for n in ('MusyX', 'JAudio', 'JSystem', 'CRI', 'Criware', 'RenderWare', 'Bink', 'HVQM', 'Sofdec', 'FMOD',
                            'Miles', 'GameCube SDK', 'Factor 5') if n in txt]
        if mids:
            self.add('INFO', 'sound', 'middleware names in the executable: ' + ', '.join(mids))
            self.features['middleware'] = set(mids)
        for lib, how in known_libraries(txt, self.features.get('shapes', set())):
            for r in lib.get('risks', []):
                self.add('INFO', 'library', f'{lib["name"]} ({lib.get("by", "")}; {how}): {r}', rule='library-risks')
            self.features['libraries'].add(lib['name'])


    def check_vm(self):
        ""


        import sdknames
        db, sizes = sdknames.load_db()
        names = sdknames.name_starts(self.words, [f for f, _ in self.funcs], db, sizes)
        vm = sorted({n for n, _ in names.values() if 'VMBASE' in n})
        if vm:
            self.add('WARN', 'code', f'the game runs its own virtual memory ({", ".join(vm[:3])}{" ..." if len(vm) > 3 else ""}): its page '
                     f'faults go through its own handler - the path of the 2.01d Windows stack overflow (fixed in 2.01e); play it '
                     f'on Windows first', '02 #467', rule='own-fault-handler')

    def check_rels(self):
        rels = self.plan.get('rels') or []
        if not rels:
            return
        import rel as relmod
        base, nfn, nmod, bad = 0x90000000, 0, 0, []
        sums = collections.Counter()




        dol_starts = {a for a, _ in self.funcs}
        unreached = collections.defaultdict(set)
        offcalls, ncalls, ids = collections.Counter(), collections.Counter(), collections.defaultdict(list)
        for x in rels:
            try:
                r = relmod.Rel(relmod.read_bytes(self.imp, x['path']), x['path'])
                n = os.path.basename(x['path'])
                ids[r.id].append(n)
                for mid, _sec, _pos, typ, _ts, add in r.relocs:
                    if mid == 0 and typ in (1, 4, 5, 6, 10) and not add & 3 and self.img.is_exec(add) and add not in dol_starts:
                        unreached[add].add(n)
                    if mid == 0 and typ == 10:
                        ncalls[n] += 1
                        offcalls[n] += add not in dol_starts
            except Exception:
                pass




        stale = {n for n, k in offcalls.items() if k >= 2}
        for n in sorted(stale):
            twins = [m for i, ms in ids.items() if n in ms for m in ms if m != n]
            self.add('WARN', 'rel', f'{n} looks like a leftover module built against another version of the main program: '
                     f'{offcalls[n]} of its {ncalls[n]} calls into it land in the middle of functions'
                     + (f' (it also shares its module id with {", ".join(twins[:3])})' if twins else '')
                     + ' - those references are ignored; if the game ever loaded it, it would crash there', '02 #266',
                     rule='untranslated-ref')
        unreached = {a: ms for a, ms in unreached.items() if not ms <= stale}
        for a in sorted(unreached)[:8]:
            self.add('FAIL', 'rel', f'module(s) {", ".join(sorted(unreached[a])[:3])} refer to main-executable code at {a:08x} '
                     f'that is not a translated function: a call there crashes with "indirect call to unknown address '
                     f'{a:08x}"', '02 #165 #203', rule='untranslated-ref')
        if len(unreached) > 8:
            self.add('FAIL', 'rel', f'... {len(unreached) - 8} more main-executable addresses modules refer to, untranslated',
                     '02 #203', rule='untranslated-ref')
        for x in rels:
            try:
                r = relmod.Rel(relmod.read_bytes(self.imp, x['path']), x['path'])
                m = ModScan(self, r, base)
                m.check_code(); m.check_cpu()
                _, end = relmod.canon_layout(r, base)
                base = (end + 0xFFFF) & ~0xFFFF
            except Exception as e:
                bad.append(f'{x["path"]}: {type(e).__name__}: {e}')
                continue
            nmod += 1; nfn += len(m.funcs)
            for lv, area, msg, note in m.findings:
                if lv == 'FAIL':
                    self.add('FAIL', 'rel', f'{os.path.basename(x["path"])}: {msg}', note,
                             rule='untranslated-ref' if 'untranslated code' in msg else 'rel-modules')
                elif lv == 'WARN':
                    sums[(area, msg.split(':')[0][:60])] += 1
            self.features['forms'] |= m.features.get('forms', set())
        self.add('INFO', 'rel', f'{nmod} of {len(rels)} REL modules scanned ({nfn} functions) with the same code + CPU '
                 f'checks as the main executable' + (f'; unreadable: {"; ".join(bad[:3])}' if bad else ''), '02 #165',
                 rule='rel-modules')
        for (area, what), n in sums.most_common(4):
            self.add('INFO', 'rel', f'{n} module(s): {what}', rule='rel-modules')


    def disc_files(self):
        if getattr(self, '_files', None) is None:
            self._files = {}
            man = os.path.join(self.imp, 'manifest.txt')
            if os.path.exists(man):
                for l in open(man, errors='replace'):
                    p = l.split(None, 2)
                    if len(p) == 3 and not l.startswith('#'):
                        self._files[p[2].strip()] = int(p[1])
            else:
                for dp, _, fn in os.walk(os.path.join(self.imp, 'files')):
                    for f in fn:
                        self._files[os.path.relpath(os.path.join(dp, f), self.imp)] = os.path.getsize(os.path.join(dp, f))
        return self._files

    def check_disc(self):
        files = list(self.disc_files().items())
        if False:
            pass
        ext = collections.Counter(os.path.splitext(f)[1].lower() for f, _ in files)
        tot = sum(s for _, s in files) / 2**20
        self.add('INFO', 'disc', f'{len(files)} files, {tot:.0f} MB; most common types: ' +
                 ', '.join(f'{e or "(none)"} {n}' for e, n in ext.most_common(8)))
        movies = {e: n for e, n in ext.items() if e in ('.thp', '.mad', '.h4m', '.bik', '.sfd', '.mpg', '.mov', '.vp6', '.str')}
        if movies:
            self.add('INFO', 'disc', 'movie files (decoded by the game\'s own code on the CPU): ' +
                     ', '.join(f'{e} {n}' for e, n in movies.items()), rule='movies')
        streams = {e: n for e, n in ext.items() if e in ('.adp', '.dtk', '.dsp', '.ast', '.hps', '.brstm', '.sab')}
        if streams:
            self.add('INFO', 'disc', 'audio stream files: ' + ', '.join(f'{e} {n}' for e, n in streams.items()) +
                     (' (.adp = DVD audio streaming, see hardware)' if '.adp' in streams else ''))
        rels = self.plan.get('rels') or []
        mods = self.plan.get('modules') or {}
        if rels:
            self.add('INFO', 'disc', f'{len(rels)} REL module files (recompiled at canonical addresses; scanned: see rel)', '02 #165', rule='rel-modules')
        if mods:
            self.add('INFO', 'disc', f'{len(mods)} extra executables loaded at run time: ' + ', '.join(sorted(mods)), rule='extra-executables')
        if self.name:
            missing = missing_executables(os.path.join(libpaths.game_dir(self.name, os.path.join(ROOT, 'games')), 'game.json'), mods)
            if missing:
                self.add('FAIL', 'disc', f'program file(s) on the disc not in this build: {", ".join(missing)} - the game crashes '
                         'when it loads one ("executable missing from this build"); Build the game again', '02 #239',
                         rule='missing-executable')
        for h in self.plan.get('hints') or []:
            if 'ELF' in h or '.dol' in h:
                self.add('INFO', 'disc', f'identify: {h}', rule='extra-executables')
        self.features['disc_types'] = {e for e in ext if e}
        self.features['rel'] = {'yes'} if rels else set()


    def check_new(self):
        corpus = json.load(open(CORPUS)) if os.path.exists(CORPUS) else {}
        gid = self.plan.get('id')
        others = {g: v for g, v in corpus.items() if g != gid}
        if not others:
            self.add('INFO', 'new', 'no learned games yet (config/preflight_corpus.json): run --learn on ported games')
            return
        for key in ('forms', 'spr', 'mmio', 'ucode', 'sdk', 'middleware', 'disc_types'):
            seen = set().union(*(set(v.get(key, [])) for v in others.values()))

            new = sorted(self.features.get(key, set()) - seen)
            if not new:
                continue
            if key == 'disc_types':
                new = [e for e in new if e in ('.thp', '.h4m', '.mad', '.bik', '.sfd', '.str', '.adp', '.dtk', '.rel', '.elf',
                                               '.dol', '.mpg', '.vp6')]
                if not new:
                    continue
            if key == 'forms':
                new = [f'{form_name(k)}' for k in new]
            self.add('INFO' if gid in corpus else 'NEW', 'new', ('only this game among the learned ones - ' if gid in corpus else '') + f'{key}: ' + ', '.join(new[:14]) + (' ...' if len(new) > 14 else '') +
                     f'  (none of {len(others)} learned games: {", ".join(sorted(v.get("name", g) for g, v in others.items()))})', rule='never-seen')


    def run(self):
        self.add('INFO', 'game', f'{self.plan.get("id")} "{self.plan.get("title")}" main executable {self.plan["main_exe"]}')
        for step in (self.check_code, self.check_switches, self.check_cpu, self.check_rels, self.check_hw, self.check_sound, self.check_vm, self.check_disc, self.check_new):
            try:
                step()
            except Exception as e:
                self.add('WARN', 'scan', f'{step.__name__} failed: {type(e).__name__}: {e}')
        return self

    def text(self):
        out = [f'Sentinel pre-flight scan: {self.plan.get("id")} {self.plan.get("title")} ({self.name})',
               'FAIL = will break; WARN = may break / unsupported; NEW = no ported game has this; INFO = facts', '']
        for lv in LEVELS:
            for level, area, msg, note in self.findings:
                if level == lv:
                    out.append(f'[{level}] {area:8s} {msg}' + (f'  [{note}]' if note else ''))
        n = collections.Counter(f[0] for f in self.findings)
        out += ['', 'summary: ' + ', '.join(f'{n[l]} {l}' for l in LEVELS),
                'rules fired: ' + (', '.join(f'{r} ({lv})' for r, lv in sorted(self.fired.items())) or 'none')]
        return '\n'.join(out) + '\n'

    def as_json(self):
        return {'game': self.name, 'id': self.plan.get('id'), 'title': self.plan.get('title'),
                'findings': [dict(zip(('level', 'area', 'msg', 'note'), f)) for f in self.findings],
                'features': {k: sorted(v) for k, v in self.features.items()}, 'rules_fired': self.fired}


class ModScan(Scan):
    ""

    def __init__(self, parent, rel, base):
        import rel as relmod
        from funcs import Analysis
        from emit import Translator
        self.parent, self.plan, self.name = parent, parent.plan, parent.name
        self.findings, self.fired = [], {}
        self.features = collections.defaultdict(set)
        self.img, relocs, canon = relmod.canonical_image(rel, base)
        self.exe = rel.name
        self.ana = Analysis(self.img, log=lambda *a: None)
        self.ana.find_jumptables()
        self.funcs = self.ana.find_functions()
        cfg = {'hle': {}, 'rel': {'tag': 'scan', 'id': rel.id, 'relocs': relocs, 'canon': canon, 'rel': rel,
                                  'exec': {x.idx: x.size for x in rel.exec_sections()}, 'dol_starts': set()}}
        self.tr = Translator(self.img, self.ana, cfg)
        self.words = self.ana.words
        self.raw = b''


def learn(s):
    corpus = json.load(open(CORPUS)) if os.path.exists(CORPUS) else {}
    corpus[s.plan.get('id') or s.name] = dict({k: sorted(v) for k, v in s.features.items() if k in
                                               ('forms', 'spr', 'mmio', 'ucode', 'sdk', 'middleware', 'disc_types')},
                                              name=s.name, title=s.plan.get('title'))
    json.dump(corpus, open(CORPUS, 'w'), indent=1, sort_keys=True)
    print(f'preflight: learned {s.name} into {os.path.relpath(CORPUS, ROOT)} ({len(corpus)} games)')


POINTER_STARTS = 'pointer_starts.txt'


def write_pointer_starts(out, starts):
    ""


    p = os.path.join(out, POINTER_STARTS)
    body = ('# routines of the main program reached only through a pointer (tools/preflight.py, 02 #552) - '
            'tools/convert_game.py translates them\n' + ''.join(f'{a:08x}\n' for a in sorted(set(starts))))
    try:
        if open(p).read() == body:
            return
    except OSError:
        if not starts:
            return
    open(p, 'w').write(body)


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    imp, name = resolve(a[0])
    if not imp:
        print(f'preflight: {a[0]} is neither an imported disc folder nor a ported cloud game'); return 2
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    s = Scan(imp, name)
    s.out = opt('--out')
    s = s.run()
    t = s.text()
    if '--quiet' not in a:
        print(t, end='')
    if opt('--out'):
        os.makedirs(opt('--out'), exist_ok=True)
        open(os.path.join(opt('--out'), 'preflight.txt'), 'w').write(t)
        json.dump(s.as_json(), open(os.path.join(opt('--out'), 'preflight.json'), 'w'), indent=1)
        write_pointer_starts(opt('--out'), getattr(s, 'ptr_starts', []))
    if opt('--json'):
        json.dump(s.as_json(), open(opt('--json'), 'w'), indent=1)
    if '--learn' in a:
        learn(s)
    return 1 if any(f[0] == 'FAIL' for f in s.findings) else 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
