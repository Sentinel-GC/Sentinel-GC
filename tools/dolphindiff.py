#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dolphin --env --func --max --n --no-ghidra --out --rec --vi --with-scratch env: -"""































import json
import os
import re
import socket
import struct
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOLPHIN = '/home/user/dolphin/build/Binaries/dolphin-emu-nogui'
RET = 0x80000F00
MEM = 0x1800000
CH = 0x80000
CTX_SIZE = 744 + 1024 * 4 + 8

GDB_SNAP = r'''
import gdb, os, json
out = os.environ['FD_OUT']; fn = os.environ['FD_FN']; vi = int(os.environ['FD_VI'])
gdb.execute("set pagination off"); gdb.execute("set confirm off")
gdb.execute("handle SIGSEGV SIGUSR1 SIGUSR2 SIGPIPE nostop noprint pass")
gdb.execute("break %s if *(unsigned int*)&g_vi_fields >= %d" % (fn, vi))
gdb.execute("run")
inf = gdb.selected_inferior()
def dump(tag):
    m = int(gdb.parse_and_eval("(unsigned long)*(unsigned char**)&g_mem"))
    c = int(gdb.parse_and_eval("(unsigned long)*(void**)&g_ctx"))
    open("%s/ram_%s.bin" % (out, tag), "wb").write(bytes(inf.read_memory(m, 0x1800000)))
    open("%s/ctx_%s.bin" % (out, tag), "wb").write(bytes(inf.read_memory(c, int(os.environ['FD_CTX']))))
dump("pre")
info = {"vi": int(gdb.parse_and_eval("*(unsigned int*)&g_vi_fields"))}
mod = os.environ.get('FD_MOD')
if mod:
    info["relb"] = [int(gdb.parse_and_eval("((unsigned int*)&g_relb_r%s)[%d]" % (mod, i))) for i in range(16)]
open(out + "/gdb.json", "w").write(json.dumps(info))
gdb.execute("delete")
gdb.execute("finish")
dump("post")
gdb.execute("kill")
'''


def opt(a, name, default=None):
    return a[a.index(name) + 1] if name in a else default


def launch(game):
    p = os.path.join(ROOT, 'games', game, 'launch.json')
    if not os.path.exists(p):
        sys.exit(f'dolphindiff: no games/{game}/launch.json (build the game first)')
    return json.load(open(p))


def func_info(game, fn):
    ""

    m = re.fullmatch(r'f_(8[0-9a-f]{7})', fn)
    if m:
        return int(m.group(1), 16), '', None
    m = re.fullmatch(r'fr([a-z0-9]+)_(9[0-9a-f]{7})', fn)
    if not m:
        sys.exit(f'dolphindiff: --func must be f_8xxxxxxx or frMODULE_9xxxxxxx, not {fn}')
    mod, addr = m.group(1), int(m.group(2), 16)
    tab = os.path.join(ROOT, 'games', game, 'src', 'r' + mod, 'table.c')
    rng = None
    if os.path.exists(tab):
        t = open(tab).read()
        lo = re.search(r'\.code_lo = 0x([0-9a-f]+)u, \.code_hi = 0x([0-9a-f]+)u', t)
        sec = re.search(r'rsec\[\] = \{(.*?)\};', t, re.S)
        if lo and sec:
            secs = re.findall(r'\{0x([0-9a-f]+)u, 0x([0-9a-f]+)u, (\d)\}', sec.group(1))
            idx = next((i for i, s in enumerate(secs) if s[2] == '1' and int(s[0], 16) == int(lo.group(1), 16)), 1)
            rng = [int(lo.group(1), 16), int(lo.group(2), 16), idx,
                   [(i, int(x[1], 16)) for i, x in enumerate(secs) if int(x[1], 16)]]
    return addr, mod, rng


def snap(a):
    game = a[1]; fn = opt(a, '--func'); vi = int(opt(a, '--vi', '0')); out = opt(a, '--out')
    if not fn or not out:
        sys.exit(__doc__)
    os.makedirs(out, exist_ok=True)
    addr, mod, rng = func_info(game, fn)
    L = launch(game)
    env = dict(os.environ, FD_OUT=out, FD_FN=fn, FD_VI=str(vi), FD_CTX=str(CTX_SIZE), HIDDENWINDOW='1')
    env.setdefault('GPU', '1')
    if mod:
        env['FD_MOD'] = mod
    if opt(a, '--rec'):
        env['REPLAY'] = opt(a, '--rec')
    for i, x in enumerate(a):
        if x == '--env' and i + 1 < len(a) and '=' in a[i + 1]:
            k, v = a[i + 1].split('=', 1); env[k] = v
    gs = os.path.join(out, 'snap_gdb.py'); open(gs, 'w').write(GDB_SNAP)
    t0 = time.time()
    r = subprocess.run(['gdb', '-batch', '-x', gs, '--args', L['exe']] + L['args'], cwd=L['cwd'], env=env,
                       stdout=open(os.path.join(out, 'sentinel.log'), 'w'), stderr=subprocess.STDOUT, timeout=3600)
    if not os.path.exists(os.path.join(out, 'ram_post.bin')):
        sys.exit(f'dolphindiff snap: the function was not reached / did not return (see {out}/sentinel.log)')
    g = json.load(open(os.path.join(out, 'gdb.json')))
    guest = addr
    if mod:
        guest = (g['relb'][rng[2]] + (addr - rng[0])) & 0xFFFFFFFF if rng else None
        if guest is None:
            sys.exit('dolphindiff snap: module code range not found in table.c')
    info = {'game': game, 'func': fn, 'canonical': addr, 'guest': guest, 'module': mod, 'vi': g['vi'], 'dol': L['args'][0],
            'env': {k: env[k] for k in env if k in ('REPLAY', 'GPU') or k in [x.split('=', 1)[0] for x in a if '=' in x]}}
    if rng:
        info['mod_lo'], info['mod_hi'] = rng[0], rng[1]; info['mod_base'] = g['relb'][rng[2]]
        info['mod_secs'] = [[g['relb'][i], n] for i, n in rng[3] if g['relb'][i]]
    json.dump(info, open(os.path.join(out, 'snap.json'), 'w'), indent=1)
    print(f'dolphindiff snap: {fn} (guest {guest:08x}) at VI field {g["vi"]}, {time.time() - t0:.0f} s -> {out}')
    return 0


class Stub:
    ""
    def __init__(self, port):
        self.s = None
        for _ in range(200):
            try:
                self.s = socket.create_connection(('127.0.0.1', port), timeout=60); break
            except OSError:
                time.sleep(0.3)
        if not self.s:
            raise RuntimeError('no GDB stub')
        self.s.settimeout(600); self.buf = b''

    def packet(self):
        while True:
            i = self.buf.find(b'$')
            if i >= 0:
                j = self.buf.find(b'#', i)
                if j >= 0 and len(self.buf) >= j + 3:
                    d = self.buf[i + 1:j]; self.buf = self.buf[j + 3:]
                    self.s.sendall(b'+')
                    return d.decode('latin1')
            d = self.s.recv(1 << 20)
            if not d:
                raise EOFError('Dolphin closed the connection')
            self.buf += d

    def cmd(self, c, reply=True):
        b = c.encode('latin1')
        self.s.sendall(b'$' + b + b'#' + b'%02x' % (sum(b) & 0xFF))
        return self.packet() if reply else None

    def reg(self, i, v, bits=32):
        r = self.cmd(f'P{i:x}=' + (f'{v:08x}' if bits == 32 else f'{v:016x}'))
        if r != 'OK':
            raise RuntimeError(f'register {i}: {r}')


def start_call(d, exe, info):
    ""
    if not os.path.exists(exe):
        sys.exit(f'dolphindiff: no Dolphin at {exe} (notes 16 "dolphindiff.py": build it with the patch)')
    ram = open(os.path.join(d, 'ram_pre.bin'), 'rb').read()[:MEM]
    cx = open(os.path.join(d, 'ctx_pre.bin'), 'rb').read()
    r = struct.unpack_from('<32I', cx, 0); f0 = struct.unpack_from('<32Q', cx, 128); f1 = struct.unpack_from('<32Q', cx, 384)
    cr = cx[640:648]
    lr, ctr, so, ov, ca, bc, fpscr, msr = struct.unpack_from('<8I', cx, 648)
    spr = struct.unpack_from('<1024I', cx, 744)
    crv = 0
    for i in range(8):
        crv |= (cr[i] & 0xF) << (28 - 4 * i)
    port = 23400 + os.getpid() % 500
    udir = os.path.join(d, 'dolphin_user'); os.makedirs(udir, exist_ok=True)
    p = subprocess.Popen([exe, '-p', 'headless', '-v', 'Null', '-u', udir, '-C', f'Dolphin.General.GDBPort={port}',
                          '-C', 'Dolphin.Core.CPUCore=0', '-C', 'Dolphin.Interface.UsePanicHandlers=False',
                          '-C', 'Dolphin.Interface.DebugModeEnabled=True', '-e', info['dol']],
                         stdout=open(os.path.join(d, 'dolphin.log'), 'w'), stderr=subprocess.STDOUT)
    try:
        g = Stub(port)
        g.cmd('?')
        for o in range(0, MEM, CH):
            rr = g.cmd(f'M{0x80000000 + o:x},{CH:x}:' + ram[o:o + CH].hex())
            if rr != 'OK':
                raise RuntimeError(f'memory write {o:x}: {rr}')
        for i in range(32): g.reg(i, r[i])
        for i in range(32): g.reg(32 + i, f0[i], 64)
        for i in range(32): g.reg(200 + i, f1[i], 64)
        for i in range(8): g.reg(232 + i, spr[912 + i])
        g.reg(66, crv); g.reg(67, RET); g.reg(68, ctr)
        g.reg(69, (so << 31) | (ov << 30) | (ca << 29) | (bc & 0x7F))
        g.reg(65, msr & ~0x8000)
        g.reg(70, fpscr)
        g.reg(64, info['guest'])
        g.cmd(f'Z0,{RET:x},4')
    except Exception:
        p.kill(); raise
    return g, p


def cont(g, secs=300):
    ""
    g.s.settimeout(secs)
    try:
        g.cmd('c')
    except (TimeoutError, socket.timeout):
        g.s.sendall(b'\x03'); g.s.settimeout(30); g.packet()
        raise RuntimeError(f'the call did not return within {secs} s (stuck at pc {g.cmd("p40")})')
    g.s.settimeout(600)
    return int(g.cmd('p40'), 16)


def stop(g, p):
    try:
        g.cmd('k', reply=False)
    except OSError:
        pass
    time.sleep(0.5); p.kill()


def run(a):
    d = a[1]; exe = opt(a, '--dolphin', DOLPHIN)
    info = json.load(open(os.path.join(d, 'snap.json')))
    t0 = time.time()
    g, p = start_call(d, exe, info)
    try:
        pc = cont(g)
        if pc != RET:
            raise RuntimeError(f'Dolphin stopped at {pc:08x}, not at the return')
        out = bytearray()
        for o in range(0, MEM, CH):
            out += bytes.fromhex(g.cmd(f'm{0x80000000 + o:x},{CH:x}'))
        open(os.path.join(d, 'ram_dol.bin'), 'wb').write(out)
    finally:
        stop(g, p)
    print(f'dolphindiff run: Dolphin returned from {info["func"]} - {time.time() - t0:.0f} s')
    return 0


def compare_bytes(pre, sen, dol, info, mx=40, pages=None):
    ""

    lo, hi, base = info.get('mod_lo'), info.get('mod_hi'), info.get('mod_base')
    mods = info.get('mods') or ([[lo, hi, base]] if lo is not None else [])
    res = {'sentinel': 0, 'dolphin': 0, 'same': 0, 'different': 0, 'ignored': 0, 'scratch': 0, 'addrs': []}
    lines = []
    n = min(len(pre), len(sen), len(dol))
    sp = info.get('sp')
    idx = (a for pg in sorted(pages) for a in range(pg * 4096, min(n, pg * 4096 + 4096), 4)) if pages is not None \
        else range(0, n - 3, 4)
    for a in idx:
        p, s, o = pre[a:a + 4], sen[a:a + 4], dol[a:a + 4]
        if s == p and o == p:
            continue
        res['sentinel'] += s != p; res['dolphin'] += o != p
        if s == o:
            res['same'] += 1; continue
        if sp and sp - 0x20000 <= 0x80000000 + a < sp:
            res['scratch'] += 1; continue
        sv, ov = struct.unpack('>I', s)[0], struct.unpack('>I', o)[0]
        if ov == RET:
            res['ignored'] += 1; continue
        if any(m[0] <= sv < m[1] and m[2] is not None and (m[2] + sv - m[0]) & 0xFFFFFFFF == ov for m in mods):
            res['ignored'] += 1; continue
        res['different'] += 1
        res.setdefault('addrs', [])
        if len(res['addrs']) < 256:
            res['addrs'].append(0x80000000 + a)
        if len(lines) < mx:
            fp, fs, fo = (struct.unpack('>f', x)[0] for x in (p, s, o))
            lines.append(f'  {0x80000000 + a:08x}: before {p.hex()} ({fp:.6g})  Sentinel {s.hex()} ({fs:.6g})  '
                         f'Dolphin {o.hex()} ({fo:.6g})')
    return res, lines


def compare(a):
    d = a[1]; mx = int(opt(a, '--max', '40'))
    info = json.load(open(os.path.join(d, 'snap.json')))
    rd = lambda n: open(os.path.join(d, n), 'rb').read()[:MEM]
    if '--with-scratch' not in a:
        info = dict(info, sp=struct.unpack_from('<I', open(os.path.join(d, 'ctx_pre.bin'), 'rb').read(), 4)[0])
    res, lines = compare_bytes(rd('ram_pre.bin'), rd('ram_post.bin'), rd('ram_dol.bin'), info, mx)
    print(f'dolphindiff compare: {info["func"]} at VI field {info["vi"]} ({info["game"]}): words written - Sentinel '
          f'{res["sentinel"]}, Dolphin {res["dolphin"]}; same result {res["same"]}; return addresses {res["ignored"]}; '
          f'dead stack scratch {res["scratch"]}; '
          f'DIFFERENT {res["different"]}')
    if lines:
        print('\n'.join(lines))
    print('dolphindiff:', 'MATCH - Sentinel computed what Dolphin computes' if not res['different'] else
          f'{res["different"]} DIFFERENT word(s): a translation / CPU-semantics difference in this call (or below it)')
    json.dump(res, open(os.path.join(d, 'compare.json'), 'w'))
    return 1 if res['different'] else 0

STORES = {36: 'stw', 37: 'stwu', 38: 'stb', 39: 'stbu', 44: 'sth', 45: 'sthu', 47: 'stmw', 52: 'stfs', 53: 'stfsu',
          54: 'stfd', 55: 'stfdu', 60: 'psq_st', 61: 'psq_stu'}


def store_at(word):
    ""
    op = word >> 26
    if op not in STORES:
        return None
    rs, ra, d = (word >> 21) & 31, (word >> 16) & 31, word & 0xFFFF
    if op in (60, 61):
        d &= 0xFFF; d = d - 0x1000 if d & 0x800 else d
    else:
        d = d - 0x10000 if d & 0x8000 else d
    reg = 'f' if op >= 52 else 'r'
    return f'{STORES[op]} {reg}{rs},{"-" if d < 0 else ""}0x{abs(d):x}(r{ra})', d


def symbols(game):
    ""
    L = launch(game)
    out = subprocess.run(['nm', L['exe']], capture_output=True, text=True).stdout
    syms = []
    for line in out.splitlines():
        m = re.search(r' T (f_(8[0-9a-f]{7})|fr[a-z0-9]+_(9[0-9a-f]{7}))$', line)
        if m:
            syms.append((int(m.group(2) or m.group(3), 16), m.group(1)))
    return sorted(syms)


def owner(syms, canon):
    import bisect
    i = bisect.bisect_right([x[0] for x in syms], canon) - 1
    return syms[i] if i >= 0 else (None, '?')


def canonical(info, pc):
    lo, hi, base = info.get('mod_lo'), info.get('mod_hi'), info.get('mod_base')
    if base is not None and base <= pc < base + (hi - lo):
        return pc - base + lo
    return pc


_NAMES = {}


def sdk_name(game, start, fname=''):
    ""

    if start is None:
        return ''
    if game not in _NAMES:
        import addrnames
        _NAMES[game] = addrnames.load(game)
    m = re.match(r'fr([a-z0-9]+)_', fname or '')
    nm = _NAMES[game].name(start, m.group(1) if m else None, maxoff=1) or ''
    return nm


def source_lines(game, canon, n=4):
    ""
    src = os.path.join(ROOT, 'games', game, 'src')
    r = subprocess.run(['grep', '-rn', '-m1', '--include=*.c', f'/\\* {canon:08x} ', src], capture_output=True, text=True)
    if not r.stdout:
        return []
    f, ln = r.stdout.split(':')[0], int(r.stdout.split(':')[1])
    L = open(f, errors='replace').read().split('\n')
    return [x.rstrip()[:150] for x in L[max(0, ln - 1 - n):ln + n] if not x.startswith('#line')]


def ram_dol(d, info):
    ""
    dol = bytearray(open(info['dol'], 'rb').read())
    if not info.get('mod_base'):
        return info['dol']
    ram = open(os.path.join(d, 'ram_pre.bin'), 'rb').read()
    secs = [x for x in (info.get('mod_secs') or []) if abs(x[0] - info['mod_base']) < 0x40000] or \
        [[info['mod_base'], info['mod_hi'] - info['mod_lo']]]
    lo_, hi_ = min(b for b, n in secs), max(b + n for b, n in secs)
    if hi_ - lo_ > 0x400000:
        lo_, hi_ = info['mod_base'], info['mod_base'] + info['mod_hi'] - info['mod_lo']
    start = lo_ & ~31
    size = hi_ - start; at = start - 0x80000000
    code = ram[at:at + size]
    offs = list(struct.unpack_from('>7I', dol, 0)); addrs = list(struct.unpack_from('>7I', dol, 0x48))
    sizes = list(struct.unpack_from('>7I', dol, 0x90))
    slot = next((i for i in range(7) if sizes[i] == 0), None)
    if slot is None:
        return info['dol']
    while len(dol) % 32:
        dol.append(0)
    offs[slot], addrs[slot], sizes[slot] = len(dol), start, size
    dol += code
    struct.pack_into('>7I', dol, 0, *offs); struct.pack_into('>7I', dol, 0x48, *addrs); struct.pack_into('>7I', dol, 0x90, *sizes)
    tag = f'dd_{info["func"]}_{info["vi"]}'
    p = os.path.join(d, tag, 'sys', 'main.dol'); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'wb').write(dol)
    return p

GDB_WATCH = r'''
import gdb, os, json
out = os.environ['FD_OUT']; fn = os.environ['FD_FN']; vi = int(os.environ['FD_VI'])
targets = [int(x, 16) for x in os.environ['FD_TARGETS'].split(',')]
gdb.execute("set pagination off"); gdb.execute("set confirm off")
gdb.execute("handle SIGSEGV SIGUSR1 SIGUSR2 SIGPIPE nostop noprint pass")
gdb.execute("break %s if *(unsigned int*)&g_vi_fields >= %d" % (fn, vi))
gdb.execute("run")
m = int(gdb.parse_and_eval("(unsigned long)*(unsigned char**)&g_mem"))
ret = gdb.selected_frame().older().pc()
gdb.execute("delete")
gdb.execute("tbreak *%d" % ret)
for t in targets:
    gdb.execute("watch -l *(unsigned int*)%d" % (m + t - 0x80000000))
hits = []
inf = gdb.selected_inferior()
for _ in range(200):
    gdb.execute("continue")
    f = gdb.selected_frame()
    if f.pc() == ret:
        break
    frames = []
    k = f
    while k is not None and len(frames) < 6:
        sal = k.find_sal()
        fn_, ln_ = (sal.symtab.filename if sal.symtab else ""), sal.line
        if fn_.endswith(".h"):          # always-inline helpers (f32_bits) own the return address: the C statement before it
            for off in range(1, 400):
                s2 = gdb.find_pc_line(k.pc() - off)
                if s2.symtab and s2.symtab.filename.endswith(".c"):
                    fn_, ln_ = s2.symtab.filename, s2.line
                    break
        frames.append({"func": k.name() or "?", "file": fn_, "line": ln_})
        k = k.older()
    vals = {"%08x" % t: bytes(inf.read_memory(m + t - 0x80000000, 4)).hex() for t in targets}
    hits.append({"frames": frames, "vals": vals})
open(out + "/sentinel_writers.json", "w").write(json.dumps(hits))
gdb.execute("kill")
'''


def debug_exe(d, game, fn):
    ""
    L = launch(game)
    src = os.path.join(ROOT, 'games', game, 'src')
    r = subprocess.run(['grep', '-rl', '--include=*.c', f'^void {fn}(Ctx', src], capture_output=True, text=True)
    files = r.stdout.split()
    obj = os.path.join(ROOT, 'games', game, 'obj')
    rsp = os.path.join(obj, 'objs.rsp')
    if not files or not os.path.exists(rsp):
        return None
    import ast
    fl = ast.literal_eval(open(os.path.join(obj, 'flags.txt')).read())
    cc, cflags = fl[0], [x for x in fl[1] if x != '-g0'] + ['-g', '-fno-inline']
    f = files[0]; rel = os.path.relpath(f, ROOT)
    o = os.path.join(d, 'dbg_' + os.path.basename(os.path.dirname(f)) + '_' + os.path.basename(f) + '.o')
    want = os.path.join(obj, rel[:-2] + '.o')
    lines = open(rsp).read().split('\n')
    if not any(want in x for x in lines):
        return None
    if subprocess.run([cc] + cflags + ['-I' + os.path.dirname(f), '-c', f, '-o', o]).returncode:
        return None
    rsp2 = os.path.join(d, 'objs_dbg.rsp')
    open(rsp2, 'w').write('\n'.join(('"' + o + '"') if want in x else x for x in lines))
    exe = os.path.join(d, 'sentinel_dbg')
    if subprocess.run([cc, '-o', exe, '@' + rsp2, '-lm', '-lpthread', '-lpng', '-ldl']).returncode:
        return None
    return exe


def sentinel_writers(d, info, targets, a):
    ""
    exe = debug_exe(d, info['game'], info['func'])
    if not exe:
        print('  (Sentinel side: could not build the -g copy - names only)')
        exe = launch(info['game'])['exe']
    L = launch(info['game'])
    gs = os.path.join(d, 'watch_gdb.py'); open(gs, 'w').write(GDB_WATCH)
    env = dict(os.environ, FD_OUT=d, FD_FN=info['func'], FD_VI=str(info['vi']), HIDDENWINDOW='1',
               FD_TARGETS=','.join(f'{t:x}' for t in targets[:4]))
    env.setdefault('GPU', '1')
    sj = json.load(open(os.path.join(d, 'snap.json')))
    for k, v in sj.get('env', {}).items():
        env[k] = v
    subprocess.run(['gdb', '-batch', '-x', gs, '--args', exe] + L['args'], cwd=L['cwd'], env=env,
                   stdout=open(os.path.join(d, 'sentinel_watch.log'), 'w'), stderr=subprocess.STDOUT, timeout=3600)
    p = os.path.join(d, 'sentinel_writers.json')
    return json.load(open(p)) if os.path.exists(p) else []


def guest_of_frame(fr):
    ""

    if fr.get('file') == 'guest' and fr.get('line'):
        return fr['line'] + 0x80000000, None
    if fr.get('file') and os.path.exists(fr['file']) and fr.get('line'):
        L = open(fr['file'], errors='replace').read().split('\n')
        for k in range(fr['line'] - 1, max(0, fr['line'] - 30), -1):
            m = re.search(r'/\* ([0-9a-f]{8}) ([0-9a-f]{8}) \*/', L[k])
            if m:
                found = (int(m.group(1), 16), int(m.group(2), 16))
                if store_at(found[1]):
                    return found
                for j in range(k + 1, min(len(L), k + 6)):
                    m2 = re.search(r'/\* ([0-9a-f]{8}) ([0-9a-f]{8}) \*/', L[j])
                    if m2 and store_at(int(m2.group(2), 16)):
                        return int(m2.group(1), 16), int(m2.group(2), 16)
                return found
    return None, None


def explain(a):
    ""
    d = a[1]; exe = opt(a, '--dolphin', DOLPHIN); n = int(opt(a, '--n', '4'))
    info = json.load(open(os.path.join(d, 'snap.json')))
    cj = os.path.join(d, 'compare.json')
    if not os.path.exists(cj):
        compare(['compare', d])
    res = json.load(open(cj))
    if not res.get('addrs'):
        print('dolphindiff explain: no differences to explain'); return 0
    sp = struct.unpack_from('<I', open(os.path.join(d, 'ctx_pre.bin'), 'rb').read(), 4)[0]
    heap = [x for x in res['addrs'] if not (sp - 0x8000 <= x < sp + 0x400)]
    stack = [x for x in res['addrs'] if sp - 0x8000 <= x < sp + 0x400]
    targets = (heap + stack)[:n]
    g, p = start_call(d, exe, info)
    hits = []
    try:
        for t in targets:
            g.cmd(f'Z2,{t:x},4')
        last = {t: g.cmd(f'm{t:x},4') for t in targets}
        for _ in range(64):
            pc = cont(g)
            if pc == RET:
                break
            now = {t: g.cmd(f'm{t:x},4') for t in targets}
            r1 = int(g.cmd('p1'), 16); lr = int(g.cmd('p43'), 16)
            chain = [lr]; fp = r1
            for _k in range(6):
                nfp = int(g.cmd(f'm{fp:x},4'), 16)
                if not (0x80000000 <= nfp < 0x81800000) or nfp <= fp:
                    break
                chain.append(int(g.cmd(f'm{nfp + 4:x},4'), 16)); fp = nfp
            w0 = int(g.cmd(f'm{pc:x},4'), 16); wm = int(g.cmd(f'm{pc - 4:x},4'), 16)
            for t in targets:
                if now[t] != last[t]:
                    spc, word = (pc, w0) if store_at(w0) else (pc - 4, wm)
                    hits.append({'addr': t, 'pc': spc, 'insn': (store_at(word) or ('?', 0))[0],
                                 'dolphin': now[t], 'chain': chain})
            last = now
    finally:
        stop(g, p)
    syms = symbols(info['game'])
    sen = open(os.path.join(d, 'ram_post.bin'), 'rb').read()
    swr = sentinel_writers(d, info, targets, a) if '--no-sentinel' not in a else []
    funcs = {}
    print(f'dolphindiff explain: {info["func"]} at VI field {info["vi"]} - who wrote the first {len(targets)} '
          f'differing word(s) (Dolphin write watch)')
    for t in targets:
        hs = [h for h in hits if h['addr'] == t]
        sv = sen[t - 0x80000000:t - 0x80000000 + 4]
        print(f'\n  {t:08x}: Sentinel ends with {sv.hex()} ({struct.unpack(">f", sv)[0]:.6g})')
        if not hs:
            print('    Dolphin never wrote it (only Sentinel did: Sentinel took a different path before this word)')
        prev = None
        for w in swr:
            v = w['vals'].get(f'{t:08x}')
            if v is None or v == prev:
                continue
            prev = v
            gfr = next((fr for fr in w['frames'] if fr.get('file') == 'guest' or
                        (fr.get('file') or '').endswith('.c') and '/src/' in fr['file']), None)
            gpc, word = guest_of_frame(gfr) if gfr else (None, None)
            fname = next((fr['func'] for fr in w['frames'] if re.match(r'f_|fr[a-z0-9]+_', fr['func'] or '')), '?')
            callers = []
            for fr in w['frames']:
                if re.match(r'f_|fr[a-z0-9]+_', fr['func'] or '') and fr['func'] != fname and fr['func'] not in callers:
                    callers.append(fr['func'])
            ins = store_at(word)[0] if word and store_at(word) else ''
            print(f'    Sentinel wrote {v} ({struct.unpack(">f", bytes.fromhex(v))[0]:.6g})' +
                  (f' at {gpc:08x} `{ins}`' if gpc else '') + f' in {fname}' + (lambda r: f' = {r}' if r else '')(sdk_name(info['game'], owner(syms, gpc)[0] if gpc else None, fname)) + '; called from ' +
                  (' <- '.join(callers[:3]) or '?'))
            if gpc:
                funcs.setdefault(fname, (owner(syms, gpc)[0], gpc, ins or '?'))
                for line in source_lines(info['game'], gpc):
                    print('      ' + line)
        for h in hs[-3:]:
            c = canonical(info, h['pc']); start, name = owner(syms, c)
            sdk = sdk_name(info['game'], start, name)
            dv = bytes.fromhex(h['dolphin'])
            print(f'    Dolphin wrote {h["dolphin"]} ({struct.unpack(">f", dv)[0]:.6g}) at {c:08x} `{h["insn"]}` in '
                  f'{name}{" = " + sdk if sdk else ""}; called from ' +
                  ' <- '.join(owner(syms, canonical(info, x))[1] for x in h['chain'][:4]))
            funcs.setdefault(name, (start, c, h['insn']))
            for line in source_lines(info['game'], c):
                print('      ' + line)
    if funcs and '--no-ghidra' not in a:
        import ghidra_decomp
        dol = ram_dol(d, info)
        guest = [((s - info['mod_lo'] + info['mod_base']) if info.get('mod_base') and info['mod_lo'] <= s < info['mod_hi'] else s)
                 for s, _c, _i in funcs.values()]
        ok, text = ghidra_decomp.decompile(dol, [f'0x{x:x}' for x in guest])
        outp = os.path.join(d, 'explain_ghidra.c'); open(outp, 'w').write(text)
        print(f'\n  Ghidra C of {", ".join(funcs)} -> {outp}' + ('' if ok else ' (Ghidra failed - see the file)'))
        for name, (s0, c, insn) in funcs.items():
            off = insn.split(',')[-1].split('(')[0] if ',' in insn else ''
            if off and ok:
                for line in text.splitlines():
                    if off in line and ('=' in line):
                        print(f'    {name}: {line.strip()[:140]}')
    return 0



def main():
    a = sys.argv[1:]
    if not a or '-h' in a or '--help' in a or a[0] not in ('snap', 'run', 'compare', 'all', 'explain'):
        print(__doc__); return 0 if ('-h' in a or '--help' in a) else 2
    if a[0] == 'snap':
        return snap(a)
    if a[0] == 'run':
        return run(a)
    if a[0] == 'compare':
        return compare(a)
    if a[0] == 'explain':
        return explain(a)
    snap(a)
    out = opt(a, '--out')
    run(['run', out] + (['--dolphin', opt(a, '--dolphin')] if opt(a, '--dolphin') else []))
    rc = compare(['compare', out])
    if rc:
        explain(['explain', out] + [x for x in a if x == '--no-ghidra'])
    return rc


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
