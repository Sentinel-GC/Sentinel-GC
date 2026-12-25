#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --canon --dol-funcs --extra-starts --lines --rel-starts --tag env: -"""

















import os
import sys
import time
import json
import re

import convstamp
convstamp.child()
from elfimg import Image
from funcs import Analysis
from emit import Translator

FILE_BUDGET = 60000



def apply_code_patches(img, patches):
    ""



    patched, skipped = set(), []
    for pt in patches:
        ad, sz, val = int(str(pt['addr']), 0), int(pt.get('size', 4)), int(str(pt['value']), 0)
        sec = img.section_at(ad)
        if not sec or not sec.exec or not sec.data:
            continue
        off = ad - sec.addr
        if 'expect_words' in pt:
            bad = None
            for wa, wv in pt['expect_words'].items():
                wa = int(str(wa), 0); s2 = img.section_at(wa)
                got = int.from_bytes(s2.data[wa - s2.addr:wa - s2.addr + 4], 'big') if s2 and s2.data else None
                if got != int(str(wv), 0):
                    bad = got if got is not None else 0
                    break
            if bad is not None:
                skipped.append((pt, bad))
                continue
        if 'expect' in pt:
            found = int.from_bytes(sec.data[off:off + sz], 'big')
            if found != int(str(pt['expect']), 0):
                skipped.append((pt, found))
                continue
        sec.data = sec.data[:off] + val.to_bytes(sz, 'big') + sec.data[off + sz:]
        patched.update(range(ad & ~3, ((ad + sz + 3) & ~3), 4))
    return patched, skipped


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(2)
    src, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    t0 = time.time()
    tag = sys.argv[sys.argv.index('--tag') + 1] if '--tag' in sys.argv else ''
    is_rel = src.lower().endswith('.rel')
    relinfo = None
    if is_rel:
        import rel as relmod
        if not tag:
            raise SystemExit('a REL needs --tag NAME (its functions are named f<NAME>_XXXXXXXX)')
        base = int(sys.argv[sys.argv.index('--canon') + 1], 0) if '--canon' in sys.argv else 0x90000000
        r = relmod.Rel(open(src, 'rb').read(), os.path.basename(src))
        img, relocs, canon = relmod.canonical_image(r, base)
        dol_starts = set()
        if '--dol-funcs' in sys.argv:
            dol_starts = {int(x, 16) for x in re.findall(r'\{0x([0-9a-f]{8})u, f_', open(sys.argv[sys.argv.index('--dol-funcs') + 1]).read())}
        if '--rel-starts' in sys.argv:
            xs = set()
            for l in open(sys.argv[sys.argv.index('--rel-starts') + 1]):
                if l.strip() and not l.startswith('#'):
                    sec, off = l.split()[:2]
                    if int(sec) in canon and r.sections[int(sec)].exec:
                        xs.add(canon[int(sec)] + int(off, 0))
            img.extra_starts = set(img.extra_starts) | xs
            print(f'{src}: {len(xs)} entry points called from other REL modules')
        relinfo = {'tag': tag, 'id': r.id, 'relocs': relocs, 'canon': canon, 'rel': r,
                   'exec': {x.idx: x.size for x in r.exec_sections()}, 'dol_starts': dol_starts}
        print(f'{src}: REL id {r.id}, {len(r.relocs)} relocations ({len(relocs)} in code), canonical {base:#010x}')
    else:
        img = Image(src)
        if '--extra-starts' in sys.argv:
            xs = {int(l.split()[0], 16) for l in open(sys.argv[sys.argv.index('--extra-starts') + 1]) if l.strip() and not l.startswith('#')}
            img.extra_starts = sorted(xs)
            print(f'{src}: {len(xs)} extra function starts (code used only by REL modules)')
    print(f'{src}: entry 0x{img.entry:08x}')




    patched = set()
    if not is_rel:
        pargs = [a for i, a in enumerate(sys.argv) if i >= 3 and not a.startswith('--') and sys.argv[i - 1] not in
                 ('--tag', '--canon', '--dol-funcs', '--extra-starts', '--rel-starts')]
        pcfg = json.load(open(pargs[0])) if pargs else {}
        if pcfg.get('embedded_dol'):
            img = Image(src, pcfg['embedded_dol'])
            for sec in img.remapped:
                print(f'{src}: embedded {sec.name} ({sec.size:#x} bytes, loaded at {sec.load_addr:#010x}) translated for {sec.addr:#010x}')
        patched, skipped = apply_code_patches(img, pcfg.get('code_patches', []))
        for pt, found in skipped:
            print(f'{src}: known fix skipped: {pt.get("name", "?")} at {pt["addr"]} - this disc\'s code differs '
                  f'(expected {pt["expect"]}, found 0x{found:x}; another version of the game?)')
        if patched:
            print(f'{src}: {len(pcfg.get("code_patches", []))} code patch write(s) applied: ' +
                  ', '.join(sorted({str(pt.get("name", "")) for pt in pcfg["code_patches"]})))
    ana = Analysis(img)
    funcs = ana.find_functions()
    valued = ('--tag', '--canon', '--dol-funcs', '--extra-starts', '--rel-starts')
    args = [a for i, a in enumerate(sys.argv) if i >= 3 and not a.startswith('--') and sys.argv[i - 1] not in valued]
    if is_rel and not args:
        cfg = {'hle': {}}
    elif args:
        cfg = json.load(open(args[0]))
    else:
        import sdkscan
        found, info = sdkscan.scan(src)
        cfg = sdkscan.make_config(found, info)
        json.dump(cfg, open(os.path.join(outdir, 'config.auto.json'), 'w'), indent=2)
        print(f'  auto-config: {cfg["hle"]}')
    cfg['line_directives'] = '--lines' in sys.argv
    cfg['gx_store_direct'] = True
    if relinfo:
        cfg['rel'] = relinfo
    tr = Translator(img, ana, cfg)
    from emit import eh_transfer_funcs
    tr.eh_xfer = eh_transfer_funcs(ana.words, funcs)
    if tr.eh_xfer:
        print(f'  C++ exceptions: the throw runtime\'s jump to a catch block is at {", ".join("%08x" % a for a in sorted(tr.eh_xfer))} - calls check for it')
    fname = (lambda a: f'f{tag}_{a:08x}')
    rename0 = (lambda text: re.sub(r'\bf_([0-9a-f]{8})\b', lambda m: f'f{tag}_' + m.group(1), text)) if tag else (lambda t: t)
    rename = (lambda text: rename0(text).replace('fdol_', 'f_'))




    import glob as _glob
    from keepfile import keep
    fileno, budget, fh = 0, 0, None
    n_instr = 0
    for a, e in funcs:
        if fh is None or budget > FILE_BUDGET:
            if fh:
                fh.close()
            fh = keep(os.path.join(outdir, f'code_{fileno:03d}.c'))
            fh.write('#include "funcs.h"\n\n')
            fileno += 1
            budget = 0
        body = rename(tr.translate(a, e))
        fh.write(body + '\n\n')
        budget += (e - a) // 4
        n_instr += (e - a) // 4
    fh.close()
    for old_f in _glob.glob(os.path.join(outdir, 'code_[0-9][0-9][0-9].c')):
        if int(os.path.basename(old_f)[5:8]) >= fileno:
            os.remove(old_f)


    with keep(os.path.join(outdir, 'funcs.h')) as h:
        h.write('#pragma once\n#include "ppc.h"\n')
        for name in sorted(set(cfg.get('hle', {}).values())):
            h.write(f'void hle_{name}(Ctx *c);\n')
        for a, _ in funcs:
            h.write(f'void {fname(a)}(Ctx *c);\n')
        if relinfo:
            h.write(f'extern u32 g_relb_{tag}[];\nu32 rel_addr(u32 id, int sec, u32 add);\n')
            for a in sorted(tr.dol_calls):
                h.write(f'void f_{a:08x}(Ctx *c);\n')
            conv = ' '.join(f'if (a - g_relb_{tag}[{sx}] < 0x{sz:x}u) return 0x{relinfo["canon"][sx]:08x}u + (a - g_relb_{tag}[{sx}]);'
                            for sx, sz in sorted(relinfo['exec'].items()))
            h.write(f'static inline u32 relc_{tag}(u32 a) {{ {conv} return a; }}   /* run-time -> canonical code address */\n')


    code = [sec for sec in img.sections if sec.exec and sec.data]
    lo, hi = funcs[0][0], funcs[-1][1]
    words = []
    for sec in code:
        for off in range(0, len(sec.data) - 3, 4):
            w = int.from_bytes(sec.data[off:off + 4], 'big')
            if w and lo <= sec.addr + off < hi and sec.addr + off not in patched and sec not in getattr(img, 'remapped', []):
                words.append((sec.addr + off, w))
    step = max(1, len(words) // 64)
    samples = words[::step][:64]
    tbl = f'g_func_table{"_" + tag if tag else ""}'
    if relinfo:
        r = relinfo['rel']
        with keep(os.path.join(outdir, 'table.c')) as t:
            t.write('#include "funcs.h"\n#include "modules.h"\n\n')
            t.write(f'const FnEnt {tbl}[] = {{\n')
            for a, _ in funcs:
                t.write(f'  {{0x{a:08x}u, {fname(a)}}},\n')
            t.write('};\n')
            t.write(f'u32 g_relb_{tag}[{r.nsec}];\n')
            t.write('static const RelSec rsec[] = {' + ', '.join(
                f'{{0x{relinfo["canon"].get(x.idx, 0):08x}u, 0x{x.size:x}u, {int(x.exec)}}}' for x in r.sections) + '};\n')
            t.write(f'static RelInfo rinfo = {{{r.id}u, {r.nsec}, rsec, g_relb_{tag}, 0}};\n')
            t.write(f'static GuestModule mod = {{.name = "{tag}", .file = "{os.path.basename(src)}", .funcs = {tbl}, '
                    f'.nfuncs = {len(funcs)}, .entry = 0x{img.entry:08x}u, .code_lo = 0x{funcs[0][0]:08x}u, '
                    f'.code_hi = 0x{funcs[-1][1]:08x}u, .rel = &rinfo}};\n')
            t.write('__attribute__((constructor)) static void reg(void) { rt_register_module(&mod); }\n')
        st = tr.stats
        print(f'  wrote {fileno} source files, {len(funcs)} functions, {n_instr} instruction slots, '
              f'{len(tr.dol_calls)} direct DOL calls in {time.time() - t0:.1f}s')
        if st['unimpl']:
            print('  untranslated instructions:', sorted(st['unimpl'].items(), key=lambda x: -x[1])[:20])
        return
    with keep(os.path.join(outdir, 'table.c')) as t:
        t.write('#include "funcs.h"\n#include "modules.h"\n\n')
        t.write(f'const FnEnt {tbl}[] = {{\n')
        for a, _ in funcs:
            t.write(f'  {{0x{a:08x}u, {fname(a)}}},\n')
        t.write('};\n')
        if not tag:
            t.write(f'const unsigned g_func_count = {len(funcs)};\n')
            t.write(f'const u32 g_entry = 0x{img.entry:08x}u;\n')
            if cfg.get('dsi_handler'):
                t.write(f'const u32 g_dsi_handler_ptr = {int(str(cfg["dsi_handler"]), 0):#010x}u;\n')
            try:
                import musyxscan
                mx = musyxscan.scan(tr.words)
            except Exception as e:
                mx = None; print(f'  musyx scan skipped ({e})')
            if mx:
                t.write(f'const s32 g_musyx_sv_r13 = {mx["sv_r13"]};\nconst u32 g_musyx_sv_size = {mx["sv_size"]}u;\n'
                        f'const u32 g_musyx_fx_off = {mx["fx_off"]}u;   /* MusyX music voices (at {", ".join(f"{a:08x}" for a in mx["at"])}) */\n')
                print(f'  MusyX found: music notes go on the Music slider (fxFlag +0x{mx["fx_off"]:x}, voice 0x{mx["sv_size"]:x} bytes)')
        if patched and not tag:
            pw = []
            for ad in sorted(patched):
                for sec in code:
                    if sec.addr <= ad < sec.addr + len(sec.data) - 3 and sec not in getattr(img, 'remapped', []):
                        pw.append((ad, int.from_bytes(sec.data[ad - sec.addr:ad - sec.addr + 4], 'big'))); break
            t.write('const u32 g_code_patch_words[] = {' + ''.join(f'0x{ad:08x}u,0x{w:08x}u,' for ad, w in pw) + '0u,0u};   /* address, word as translated */\n')
        t.write('static const u32 samp_addr[] = {' + ','.join(f'0x{a:08x}u' for a, _ in samples) + '};\n')
        t.write('static const u32 samp_val[] = {' + ','.join(f'0x{w:08x}u' for _, w in samples) + '};\n')
        name = tag or 'main'
        t.write(f'static GuestModule mod = {{"{name}", "{os.path.basename(src)}", {tbl}, {len(funcs)}, '
                f'0x{img.entry:08x}u, 0x{lo:08x}u, 0x{hi:08x}u, samp_addr, samp_val, {len(samples)}}};\n')
        t.write('__attribute__((constructor)) static void reg(void) { rt_register_module(&mod); }\n')

    st = tr.stats
    print(f'  wrote {fileno} source files, {len(funcs)} functions, {n_instr} instruction slots '
          f'in {time.time() - t0:.1f}s')
    print(f'  branches to non-function addresses: {st["odd_branch"]}')
    if st['unimpl']:
        print('  untranslated instructions:', sorted(st['unimpl'].items(), key=lambda x: -x[1])[:20])


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    clierr.run(main)
