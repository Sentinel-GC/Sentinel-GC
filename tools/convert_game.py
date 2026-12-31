"""Part of Sentinel GC (see README.md). usage: options:  env: -"""







import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
PY = sys.executable or 'python3'


def drop_old_modules(src, plan, log=lambda m: print(m, flush=True)):
    ""


    import shutil
    keep = {x['tag'] for x in plan.get('rels', [])} | set(plan.get('modules') or {}) | {'learned'}
    gone = []
    for dn in sorted(os.listdir(src)):
        dp = os.path.join(src, dn)
        if os.path.isdir(dp) and dn not in keep and os.path.exists(os.path.join(dp, 'table.c')):
            shutil.rmtree(dp, ignore_errors=True)
            gone.append(dn)
            log(f'[port] module {dn} is no longer part of this game: its old generated code removed')
    return gone


def module_fixes():
    ""



    p = os.path.join(TOOLS, 'knownmodulefixes.json')
    if not os.path.exists(p):
        return [], []
    k = json.load(open(p, encoding='utf-8'))
    return list(k.get('fixes', [])), list(k.get('ctx_hooks', []))


def convert(imp, plan, gdir, gname, src, step, run, on_file=lambda rel: None):
    ""

    step(2, 'analyze (SDK functions)')
    import sdkscan



    imp_main = os.path.join(imp, plan['main_exe'])
    try:
        import dolunpack
        if dolunpack.looks_packed(imp_main):
            up = os.path.join(gdir, 'prepare', 'main.unpacked.dol')
            os.makedirs(os.path.dirname(up), exist_ok=True)
            st = dolunpack.run(imp_main, up)
            if st[0] == 'unpacked' and os.path.exists(up):
                print(f'[port] {plan["main_exe"]} unpacks itself at boot: converted as unpacked ({st[3]} code words, '
                      f'first run at {st[1]:08x})', flush=True)
                imp_main = up
            else:
                print(f'[port] {plan["main_exe"]} looks packed but did not unpack itself here ({st[0]}) - converted as it is', flush=True)
    except Exception as x:
        print(f'[port] self-unpacking check skipped: {type(x).__name__}: {x}', flush=True)

    def ws_try_hooks(have):
        ""

        if os.environ.get('SENTINEL_WS_TRY') != '1':
            return {}
        try:
            ws = json.load(open(os.path.join(gdir, 'widescreen.json'), encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        taken = {int(k, 16) for k in have}
        out = {}
        for c in ws.get('constants', []):
            for q in c.get('sites', []):
                a = int(q['hook_at'], 16)
                if q.get('hook_ok') and a not in taken and c.get('type') == 'float':
                    out[f'0x{a:08x}'] = {'fpr': q['fpr'], 'fn': 'rt_ws_try'}
        if out:
            print(f'[port] widescreen proof build: {len(out)} try place(s) (SENTINEL_WS_TRY=1, tools/opwide.py prove)', flush=True)
        return out

    def config_for(exe_rel, extra):
        found, info = sdkscan.scan(imp_main if exe_rel == plan['main_exe'] else os.path.join(imp, exe_rel))
        cfg = sdkscan.make_config(found, info)
        cfg['hle'].update(extra.get('hle', {}))
        if extra.get('savecontext'):
            cfg['savecontext'] = extra['savecontext']
        if extra.get('value_hooks'):
            cfg['value_hooks'] = extra['value_hooks']
        if exe_rel == plan['main_exe']:
            tries = ws_try_hooks(cfg.get('value_hooks') or {})
            if tries:
                cfg['value_hooks'] = {**tries, **(cfg.get('value_hooks') or {})}
        if extra.get('cheat_switches'):
            cfg['cheat_switches'] = extra['cheat_switches']
        if extra.get('cheat_calls'):
            cfg['cheat_calls'] = extra['cheat_calls']
        if extra.get('report_hooks'):
            cfg.setdefault('report_hooks', {}).update({f'{int(str(k), 16):08x}': v for k, v in extra['report_hooks'].items()})
        for k in ('embedded_dol', 'dsi_handler'):
            if extra.get(k):
                cfg[k] = extra[k]
        return cfg, len(found)
    src = os.path.join(gdir, 'src')
    os.makedirs(src, exist_ok=True)
    main_cfg, nfound = config_for(plan['main_exe'], plan)



    lcj = os.path.join(gdir, 'learned_calls.json')
    if os.path.exists(lcj):
        try:
            got = [c for c in json.load(open(lcj, encoding='utf-8')).get('cheat_calls', []) if isinstance(c, dict) and c.get('addr')]
        except (OSError, ValueError):
            got = []
        have = {int(str(c['addr']), 0) for c in main_cfg.get('cheat_calls', [])}
        add = [c for c in got if int(str(c['addr']), 0) not in have]
        if add:
            main_cfg['cheat_calls'] = list(main_cfg.get('cheat_calls', [])) + add
            print(f'[port] learned calls: {", ".join(c["addr"] for c in add)} (games/<game>/learned_calls.json)', flush=True)




    cpj = os.path.join(gdir, 'code_patches.json')
    chosen = json.load(open(cpj)) if os.path.exists(cpj) else {}
    pts = list(chosen.get('patches', []))
    for q in list(plan.get('known_fixes', [])) + list(main_cfg.get('shape_fixes', [])):
        if not any(int(str(x['addr']), 0) == int(str(q['addr']), 0) for x in pts):
            pts.append(dict(q))
    if chosen.get('dolphin_defaults', True):
        try:
            import dolphinini
            from elfimg import Image as _Img
            dimg_ = _Img(imp_main)
            info = dolphinini.parse(plan['id'], int(plan.get('version') or 0))
            for c in info['patches']:
                if c['enabled']:
                    for ad, sz, v in dolphinini.patch_lines(c):
                        sec = dimg_.section_at(ad)
                        if sec and sec.exec and not any(int(str(q['addr']), 0) == ad for q in pts):
                            pts.append({'addr': f'0x{ad:08x}', 'size': {'byte': 1, 'word': 2, 'dword': 4}[sz],
                                        'value': f'0x{v:x}', 'name': c['name'] + ' (Dolphin default)'})
        except Exception as x:
            print(f'[port] Dolphin default patches skipped: {type(x).__name__}: {x}', flush=True)
    try:
        import bootpatch
        from elfimg import Image as _Img2
        for q in bootpatch.entry_patches(_Img2(imp_main)):
            if not any(int(str(x['addr']), 0) == int(q['addr'], 0) for x in pts):
                pts.append(q)
    except Exception as x:
        print(f'[port] boot stub check skipped: {type(x).__name__}: {x}', flush=True)
    if pts:
        main_cfg['code_patches'] = pts
        print(f'[port] code patches: {", ".join(sorted({p.get("name", "?") for p in pts}))}', flush=True)
    json.dump(main_cfg, open(os.path.join(src, 'config.merged.json'), 'w'), indent=1)
    print(f'[port] {plan["main_exe"]}: {nfound} SDK functions recognised', flush=True)
    step(3, 'recompile (PowerPC -> C)')
    extra = []


    import learncode
    learned = learncode.build(os.path.join(gdir, 'learned_code.txt'), src, log=lambda m: print(f'[port] {m}', flush=True))
    if plan.get('rels'):
        import rel as relmod
        from elfimg import Image
        dimg = Image(imp_main)
        in_code = dimg.is_exec
        targets = set()
        for x in plan['rels']:
            try:
                targets |= relmod.dol_code_targets(relmod.Rel(relmod.read_bytes(imp, x['path']), x['path']), in_code)
            except Exception as e:
                print(f'[port] note: {x["path"]}: relocations not read ({e})', flush=True)
        tf = os.path.join(src, 'rel_dol_targets.txt')
        with open(tf, 'w') as f:
            f.write('# main-executable code addresses referenced by REL modules (gcport -> recomp --extra-starts)\n')
            f.writelines(f'{a:08x}\n' for a in sorted(targets))
        extra = ['--extra-starts', tf]
        print(f'[port] REL modules refer to {len(targets)} code addresses in {plan["main_exe"]}', flush=True)


    ptr = []
    try:
        ptr = [int(l.split()[0], 16) for l in open(os.path.join(gdir, 'pointer_starts.txt')) if l.strip() and not l.startswith('#')]
    except (OSError, ValueError):
        ptr = []
    if ptr:
        print(f'[port] {len(ptr)} routine(s) reached only through a pointer translated too (pointer_starts.txt)', flush=True)
    if learned.get('main') or ptr:
        tf = os.path.join(src, 'rel_dol_targets.txt')
        old = [l for l in open(tf) if l.strip() and not l.startswith('#')] if extra else []
        with open(tf, 'w') as f:
            f.write('# main-executable code addresses: referenced by REL modules + learned at run time (learncode) + reached through a pointer (pointer_starts.txt)\n')
            f.writelines(sorted({l.strip() + '\n' for l in old} | {f'{a:08x}\n' for a in (learned.get('main') or [])} | {f'{a:08x}\n' for a in ptr}))
        extra = ['--extra-starts', tf]
    run([PY, os.path.join(TOOLS, 'recomp.py'), imp_main, src,
         os.path.join(src, 'config.merged.json'), '--lines'] + extra, f'recompile {plan["main_exe"]}')
    for tag, rel in plan['modules'].items():
        on_file(rel)
        msrc = os.path.join(src, tag)
        os.makedirs(msrc, exist_ok=True)
        mcfg, _ = config_for(rel, {})
        mfix, mhooks = module_fixes()
        if mfix:
            mcfg['code_patches'] = mfix
        if mhooks:
            mcfg['ctx_hooks'] = mhooks
        json.dump(mcfg, open(os.path.join(msrc, 'config.merged.json'), 'w'), indent=1)
        mx = []
        if learned.get(tag):
            with open(os.path.join(msrc, 'learned_starts.txt'), 'w') as f:
                f.writelines(f'{a:08x}\n' for a in learned[tag])
            mx = ['--extra-starts', os.path.join(msrc, 'learned_starts.txt')]
        run([PY, os.path.join(TOOLS, 'recomp.py'), os.path.join(imp, rel), msrc, os.path.join(msrc, 'config.merged.json'),
             '--lines', '--tag', tag] + mx, f'recompile module {tag} ({rel})')
        print(f'[port] module {tag}: {rel} recompiled', flush=True)



    import rel as relmod
    drop_old_modules(src, plan)
    base, nrel = 0x90000000, 0
    xmod = {}
    try:
        rl = []
        for x in plan.get('rels', []):
            try:
                rl.append(relmod.Rel(relmod.read_bytes(imp, x['path']), x['path']))
            except Exception:
                pass
        xmod = relmod.module_code_targets(rl)
        if xmod:
            print(f'[port] REL modules call {sum(len(v) for v in xmod.values())} entry points in {len(xmod)} other REL modules', flush=True)
    except Exception as e:
        print(f'[port] note: cross-module entry points not read ({e})', flush=True)
    for x in plan.get('rels', []):
        rsrc = os.path.join(src, x['tag'])
        os.makedirs(rsrc, exist_ok=True)
        data = relmod.read_bytes(imp, x['path'])
        plain = os.path.join(rsrc, os.path.basename(x['path']))
        if not plain.lower().endswith('.rel'):
            plain += '.rel'
        open(plain, 'wb').write(data)
        xs = []
        if xmod.get(x.get('id')):
            xf = os.path.join(rsrc, 'rel_module_targets.txt')
            with open(xf, 'w') as f:
                f.write('# section offset: entry points other REL modules call (gcport -> recomp --rel-starts)\n')
                f.writelines(f'{sec} {off:#x}\n' for sec, off in sorted(xmod[x['id']]))
            xs = ['--rel-starts', xf]
        r = subprocess.run([PY, os.path.join(TOOLS, 'recomp.py'), plain, rsrc, '--tag', x['tag'], '--canon', hex(base),
                            '--dol-funcs', os.path.join(src, 'table.c')] + xs, cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            print(f'[port] WARNING REL {x["path"]} not recompiled: {(r.stderr or r.stdout).strip().splitlines()[-1:]}', flush=True)
            for f in os.listdir(rsrc):
                if f.endswith('.c'):
                    os.remove(os.path.join(rsrc, f))
            continue
        _, end = relmod.canon_layout(relmod.Rel(data, x['path']), base)
        base = (end + 0xFFFF) & ~0xFFFF
        nrel += 1
        unt = [l for l in r.stdout.splitlines() if 'untranslated' in l]
        print(f'[port] REL {x["tag"]}: {x["path"]} (id {x["id"]}) recompiled' + (f' - {unt[0].strip()}' if unt else ''), flush=True)
    if plan.get('rels'):
        print(f'[port] {nrel} of {len(plan["rels"])} REL modules recompiled', flush=True)


    maps = [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(imp, 'files')) for f in fs if f.lower().endswith('.map')]
    if maps and not os.path.exists(os.path.join(ROOT, 'config', f'{gname}.names')):
        big = max(maps, key=os.path.getsize)
        r = subprocess.run([PY, os.path.join(TOOLS, 'mapnames.py'), big, '--game', gname, '--src', src],
                           capture_output=True, text=True)
        print(f'[port] names: {(r.stdout.strip().splitlines() or ["mapnames failed"])[-1]}', flush=True)


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__ + '\nusage: (none - gcport.py port runs it: python3 tools/gcport.py port <imported dir>)')
    print(__doc__ + '\nusage: (none - gcport.py port runs it: python3 tools/gcport.py port <imported dir>)')
