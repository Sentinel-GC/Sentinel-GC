#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --depth --dolphin --env --explain --max --out --rec --top --vi env: -"""




















import json
import os
import pickle
import re
import struct
import subprocess
import sys
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import dolphindiff as dd

PG = 4096
NPG = dd.MEM // PG
HW_SDK = re.compile(r'^_*(OS|GX|DVD|AI|AR|ARQ|DSP|PAD|SI|VI|EXI|CARD|AX|PPC|DB|TRK|__start|__init)')
HW_ADDR = re.compile(r'0x[cC][cCdD]0[0-9a-fA-F]{5}u')
CALL = re.compile(r'\b(f_8[0-9a-f]{7}|fr[a-z0-9]+_9[0-9a-f]{7})\(c\)')

GDB_SWEEP = r'''
import gdb, os, json, zlib, pickle
out = os.environ['FD_OUT']; top = os.environ['FD_TOP']; vi = int(os.environ['FD_VI'])
funcs = [x for x in os.environ['FD_FUNCS'].split(',') if x]
mods = [x for x in os.environ.get('FD_MODS', '').split(',') if x]
PG = 4096; MEM = 0x1800000; NPG = MEM // PG
gdb.execute("set pagination off"); gdb.execute("set confirm off")
gdb.execute("handle SIGSEGV SIGUSR1 SIGUSR2 SIGPIPE nostop noprint pass")
gdb.execute("break %s if *(unsigned int*)&g_vi_fields >= %d" % (top, vi))
gdb.execute("run")
inf = gdb.selected_inferior()
M = int(gdb.parse_and_eval("(unsigned long)*(unsigned char**)&g_mem"))
CTXP = int(gdb.parse_and_eval("(unsigned long)*(void**)&g_ctx"))
CTX = int(os.environ['FD_CTX'])
def ram(): return bytes(inf.read_memory(M, MEM))
base = ram()
open(out + "/base.z", "wb").write(zlib.compress(base, 1))
relb = {m: [int(gdb.parse_and_eval("((unsigned int*)&g_relb_r%s)[%d]" % (m, i))) for i in range(16)] for m in mods}
info = {"vi": int(gdb.parse_and_eval("*(unsigned int*)&g_vi_fields")), "relb": relb, "calls": []}
gdb.execute("delete")
def delta(a, b):
    return {i: b[i * PG:(i + 1) * PG] for i in range(NPG) if a[i * PG:(i + 1) * PG] != b[i * PG:(i + 1) * PG]}
done = set(); state = {"top_done": False}
class Exit(gdb.FinishBreakpoint):
    def __init__(self, frame, name, pre):
        super().__init__(frame, internal=True); self.name = name; self.pre = pre
    def stop(self):
        post = ram()
        rec = pickle.load(open(out + "/calls/" + self.name + ".tmp", "rb"))
        rec["post"] = delta(self.pre, post)
        open(out + "/calls/" + self.name + ".z", "wb").write(zlib.compress(pickle.dumps(rec), 1))
        os.remove(out + "/calls/" + self.name + ".tmp")
        info["calls"].append(self.name)
        if self.name == top:
            state["top_done"] = True
            return True
        return False
    def out_of_scope(self):
        info.setdefault("lost", []).append(self.name)
class Entry(gdb.Breakpoint):
    def __init__(self, name):
        super().__init__(name, internal=True); self.name = name
    def stop(self):
        if self.name in done:
            return False
        done.add(self.name); self.enabled = False
        pre = ram()
        ctx = bytes(inf.read_memory(CTXP, CTX))
        rec = {"name": self.name, "ctx": ctx, "pre": delta(base, pre),
               "vi": int(gdb.parse_and_eval("*(unsigned int*)&g_vi_fields"))}
        pickle.dump(rec, open(out + "/calls/" + self.name + ".tmp", "wb"))
        try:
            Exit(gdb.newest_frame(), self.name, pre)
        except Exception as e:
            info.setdefault("errors", []).append("%s: %s" % (self.name, e))
        return False
os.makedirs(out + "/calls", exist_ok=True)
# the top call itself: its entry state is the base
pickle.dump({"name": top, "ctx": bytes(inf.read_memory(CTXP, CTX)), "pre": {}, "vi": info["vi"]},
            open(out + "/calls/" + top + ".tmp", "wb"))
done.add(top)
Exit(gdb.newest_frame(), top, base)
for f in funcs:
    if f != top:
        try:
            Entry(f)
        except Exception as e:
            info.setdefault("errors", []).append("%s: %s" % (f, e))
while not state["top_done"]:
    try:
        gdb.execute("continue")
    except gdb.error as e:
        info.setdefault("errors", []).append(str(e)); break
open(out + "/capture.json", "w").write(json.dumps(info))
gdb.execute("kill")
'''


def body(game, fn):
    ""
    src = os.path.join(ROOT, 'games', game, 'src')
    r = subprocess.run(['grep', '-rl', '--include=*.c', f'^void {fn}(Ctx', src], capture_output=True, text=True)
    if not r.stdout:
        return ''
    t = open(r.stdout.split()[0], errors='replace').read()
    i = t.find(f'\nvoid {fn}(Ctx')
    j = t.find('\n}\n', i)
    return t[i:j] if i >= 0 else ''


def sdk_names(game):
    p = os.path.join(ROOT, 'config', f'{game}.sdk.names'); out = {}
    if os.path.exists(p):
        for line in open(p):
            if re.match(r'[0-9a-fA-F]{8} ', line):
                out[int(line[:8], 16)] = line.split()[1]
    return out


_NAMES = {}


def real_name(game, f, addr):
    ""
    if game not in _NAMES:
        import addrnames
        _NAMES[game] = addrnames.load(game)
    m = re.match(r'fr([a-z0-9]+)_', f)
    return _NAMES[game].name(addr, m.group(1) if m else None, maxoff=1) or ''


def calltree(game, top, depth, mx):
    ""
    names = sdk_names(game)
    order, kids, skip, sdk = [], {}, {}, {}
    level = [top]; seen = {top}
    for lv in range(depth + 1):
        nxt = []
        for f in level:
            m = re.search(r'_([89][0-9a-f]{7})$', f)
            addr = int(m.group(1), 16) if m else 0
            nm = names.get(addr, '') if f.startswith('f_') else ''
            real = nm or real_name(game, f, addr)
            if real:
                sdk[f] = real
            b = body(game, f)
            if f != top and nm and HW_SDK.match(nm):
                skip[f] = f'SDK hardware/OS routine {nm}'; continue
            if f != top and HW_ADDR.search(b):
                skip[f] = 'touches a hardware register (0xCC00xxxx)'; continue
            if not b:
                skip[f] = 'no translated source found'; continue
            order.append(f)
            cs = []
            for c in CALL.findall(b):
                if c not in cs and c != f:
                    cs.append(c)
            kids[f] = cs
            if lv < depth:
                for c in cs:
                    if c not in seen:
                        seen.add(c); nxt.append(c)
        level = nxt
    return order[:mx], kids, skip, sdk


def guest_addr(f, relb, game):
    ""
    a, mod, rng = dd.func_info(game, f)
    if not mod:
        return a, None
    if not rng or mod not in relb:
        return None, None
    base = relb[mod][rng[2]]
    return (base + a - rng[0]) & 0xFFFFFFFF, [rng[0], rng[1], base]


def main():
    a = sys.argv[1:]
    if not a or '-h' in a or '--help' in a:
        print(__doc__); return 0 if a else 2
    game = a[0]; top = dd.opt(a, '--top'); vi = int(dd.opt(a, '--vi', '0')); out = dd.opt(a, '--out')
    depth = int(dd.opt(a, '--depth', '4')); mx = int(dd.opt(a, '--max', '80')); exe = dd.opt(a, '--dolphin', dd.DOLPHIN)
    if not top or not out:
        print(__doc__); return 2
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    order, kids, skip, sdk = calltree(game, top, depth, mx)
    print(f'dolphinsweep: {top}: {len(order)} function(s) to test, {len(skip)} skipped (hardware / OS / no source)')
    mods = sorted({m.group(1) for f in order for m in [re.match(r'fr([a-z0-9]+)_', f)] if m})
    L = dd.launch(game)
    env = dict(os.environ, FD_OUT=out, FD_TOP=top, FD_VI=str(vi), FD_FUNCS=','.join(order), FD_MODS=','.join(mods),
               FD_CTX=str(dd.CTX_SIZE), HIDDENWINDOW='1')
    env.setdefault('GPU', '1')
    if dd.opt(a, '--rec'):
        env['REPLAY'] = dd.opt(a, '--rec')
    for i, x in enumerate(a):
        if x == '--env' and i + 1 < len(a) and '=' in a[i + 1]:
            k, v = a[i + 1].split('=', 1); env[k] = v
    gs = os.path.join(out, 'sweep_gdb.py'); open(gs, 'w').write(GDB_SWEEP)
    subprocess.run(['gdb', '-batch', '-x', gs, '--args', L['exe']] + L['args'], cwd=L['cwd'], env=env,
                   stdout=open(os.path.join(out, 'sentinel.log'), 'w'), stderr=subprocess.STDOUT, timeout=7200)
    cj = os.path.join(out, 'capture.json')
    if not os.path.exists(cj):
        sys.exit(f'dolphinsweep: the Sentinel run did not reach {top} at VI field {vi} (see {out}/sentinel.log)')
    cap = json.load(open(cj))
    print(f'dolphinsweep: Sentinel captured {len(cap["calls"])} call(s) at VI field {cap["vi"]} ({time.time() - t0:.0f} s)'
          + (f'; errors: {cap["errors"][:3]}' if cap.get('errors') else ''))
    base = zlib.decompress(open(os.path.join(out, 'base.z'), 'rb').read())
    allmods = []
    for m in mods:
        tab = os.path.join(ROOT, 'games', game, 'src', 'r' + m, 'table.c')
        x = re.search(r'\.code_lo = 0x([0-9a-f]+)u, \.code_hi = 0x([0-9a-f]+)u', open(tab).read()) if os.path.exists(tab) else None
        if x and m in cap['relb']:
            allmods.append([int(x.group(1), 16), int(x.group(2), 16), cap['relb'][m][1]])
    results = {}

    info0 = {'dol': L['args'][0], 'guest': 0x80003154}
    dpre = os.path.join(out, 'dolphin'); os.makedirs(dpre, exist_ok=True)
    open(os.path.join(dpre, 'ram_pre.bin'), 'wb').write(base)
    open(os.path.join(dpre, 'ctx_pre.bin'), 'wb').write(pickle.loads(zlib.decompress(
        open(os.path.join(out, 'calls', top + '.z'), 'rb').read()))['ctx'] if os.path.exists(os.path.join(out, 'calls', top + '.z')) else b'\0' * dd.CTX_SIZE)
    g, p = dd.start_call(dpre, exe, info0)
    held = bytearray(base)
    try:
        for f in order:
            cz = os.path.join(out, 'calls', f + '.z')
            if not os.path.exists(cz):
                results[f] = {'status': 'not reached'}; continue
            rec = pickle.loads(zlib.decompress(open(cz, 'rb').read()))
            pre = bytearray(base)
            for i, pg in rec['pre'].items():
                pre[i * PG:(i + 1) * PG] = pg
            sen = bytearray(pre)
            for i, pg in rec['post'].items():
                sen[i * PG:(i + 1) * PG] = pg
            ga, modinfo = guest_addr(f, cap['relb'], game)
            if ga is None:
                results[f] = {'status': 'skipped', 'why': 'REL module base unknown'}; continue

            for i in range(NPG):
                o = i * PG
                if held[o:o + PG] != pre[o:o + PG]:
                    rr = g.cmd(f'M{0x80000000 + o:x},{PG:x}:' + bytes(pre[o:o + PG]).hex())
                    if rr != 'OK':
                        raise RuntimeError(f'memory write {o:x}: {rr}')
            held = pre
            set_regs(g, rec['ctx'], ga)
            try:
                pc = dd.cont(g, 120)
            except RuntimeError as e:
                results[f] = {'status': 'Dolphin did not return', 'why': str(e)}
                g, p, held = restart(g, p, dpre, exe, info0, base)
                continue
            if pc != dd.RET:
                results[f] = {'status': 'Dolphin stopped elsewhere', 'why': f'{pc:08x}'}
                g, p, held = restart(g, p, dpre, exe, info0, base); continue
            dol = bytearray()
            for o in range(0, dd.MEM, dd.CH):
                dol += bytes.fromhex(g.cmd(f'm{0x80000000 + o:x},{dd.CH:x}'))
            held = dol
            pages = {i for i in range(NPG) if sen[i * PG:(i + 1) * PG] != pre[i * PG:(i + 1) * PG]
                     or dol[i * PG:(i + 1) * PG] != pre[i * PG:(i + 1) * PG]}
            spc = struct.unpack_from('<I', rec['ctx'], 4)[0]
            res, lines = dd.compare_bytes(pre, sen, dol, {'mods': allmods, 'sp': spc}, 6, pages)
            results[f] = {'status': 'DIFFERENT' if res['different'] else 'MATCH', 'different': res['different'],
                          'sentinel': res['sentinel'], 'dolphin': res['dolphin'], 'lines': lines, 'vi': rec['vi'],
                          'addrs': res['addrs'][:16]}
            print(f'  {f:24s} {results[f]["status"]:10s} ' + (f'{res["different"]} word(s)' if res['different'] else
                  f'{res["same"]} word(s) equal') + (f'  [{sdk[f]}]' if f in sdk else ''), flush=True)
    finally:
        dd.stop(g, p)
    tested = {f for f, r in results.items() if r['status'] in ('MATCH', 'DIFFERENT')}
    diff = [f for f in order if results.get(f, {}).get('status') == 'DIFFERENT']
    suspects = suspects_of(diff, kids)
    rep = [f'dolphinsweep {game} --top {top} at VI field {cap["vi"]}: {len(tested)} tested, {len(diff)} DIFFERENT, '
           f'{len(order) - len(tested)} not compared, {len(skip)} skipped',
           'SUSPECTS (differ, and none of their own tested callees differ - the difference starts here): ' +
           (', '.join(f + (f' [{sdk[f]}]' if f in sdk else '') for f in suspects) or 'none - Sentinel matches Dolphin'), '']
    for f in order:
        r = results.get(f, {'status': 'not run'})
        rep.append(f'{f:24s} {r["status"]}' + (f' ({r["different"]})' if r.get('different') else '') +
                   (f' - {r["why"]}' if r.get('why') else '') + (f'  [{sdk[f]}]' if f in sdk else ''))
        for line in r.get('lines', [])[:3]:
            rep.append('    ' + line.strip())
    for f, why in skip.items():
        rep.append(f'{f:24s} skipped - {why}')
    open(os.path.join(out, 'sweep.txt'), 'w').write('\n'.join(rep) + '\n')
    json.dump({'top': top, 'vi': cap['vi'], 'results': results, 'skip': skip, 'suspects': suspects, 'kids': kids},
              open(os.path.join(out, 'sweep.json'), 'w'), indent=1)
    print('\n'.join(rep[:2]))
    print(f'dolphinsweep: report {out}/sweep.txt ({time.time() - t0:.0f} s)')
    if suspects and '--explain' in a:
        sub = os.path.join(out, 'explain_' + suspects[0])
        dd.snap(['snap', game, '--func', suspects[0], '--vi', str(results[suspects[0]]['vi']), '--out', sub] +
                (['--rec', dd.opt(a, '--rec')] if dd.opt(a, '--rec') else []) +
                [x for i, x in enumerate(a) if x == '--env' or (i > 0 and a[i - 1] == '--env')])
        dd.run(['run', sub, '--dolphin', exe])
        if dd.compare(['compare', sub]):
            dd.explain(['explain', sub])
    return 1 if diff else 0


def suspects_of(diff, kids):
    ""
    d = set(diff)

    def below(f, seen):
        for c in kids.get(f, []):
            if c in seen:
                continue
            seen.add(c)
            if c in d or below(c, seen):
                return True
        return False
    return [f for f in diff if not below(f, {f})]


def set_regs(g, cx, guest):
    r = struct.unpack_from('<32I', cx, 0); f0 = struct.unpack_from('<32Q', cx, 128); f1 = struct.unpack_from('<32Q', cx, 384)
    cr = cx[640:648]
    lr, ctr, so, ov, ca, bc, fpscr, msr = struct.unpack_from('<8I', cx, 648)
    spr = struct.unpack_from('<1024I', cx, 744)
    crv = 0
    for i in range(8):
        crv |= (cr[i] & 0xF) << (28 - 4 * i)
    for i in range(32): g.reg(i, r[i])
    for i in range(32): g.reg(32 + i, f0[i], 64)
    for i in range(32): g.reg(200 + i, f1[i], 64)
    for i in range(8): g.reg(232 + i, spr[912 + i])
    g.reg(66, crv); g.reg(67, dd.RET); g.reg(68, ctr)
    g.reg(69, (so << 31) | (ov << 30) | (ca << 29) | (bc & 0x7F))
    g.reg(65, msr & ~0x8000)
    g.reg(70, fpscr)
    g.reg(64, guest)


def restart(g, p, dpre, exe, info0, base):
    dd.stop(g, p)
    g, p = dd.start_call(dpre, exe, info0)
    return g, p, bytearray(base)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
