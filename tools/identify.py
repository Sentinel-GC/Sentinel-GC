#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --json env: -"""











import json
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def header(sysdir):
    b = open(os.path.join(sysdir, 'boot.bin'), 'rb').read(0x440)
    if struct.unpack('>I', b[0x1C:0x20])[0] != 0xC2339F3D:
        raise SystemExit('identify: sys/boot.bin is not a GameCube disc header')
    title = b[0x20:0x400].split(b'\0')[0].decode('latin-1').strip()
    return b[0:6].decode('latin-1'), title, b[6] + 1, b[7]


def is_dol(path):
    try:
        h = open(path, 'rb').read(0x100)
    except OSError:
        return False
    if len(h) < 0x100:
        return False
    offs = struct.unpack('>18I', h[0:0x48]); addrs = struct.unpack('>18I', h[0x48:0x90])
    sizes = struct.unpack('>18I', h[0x90:0xD8]); entry = struct.unpack('>I', h[0xE0:0xE4])[0]
    used = [(o, a, s) for o, a, s in zip(offs, addrs, sizes) if s]
    return bool(used) and all(o >= 0x100 and 0x80000000 <= a < 0x81800000 for o, a, s in used) and 0x80000000 <= entry < 0x81800000


def is_gc_elf(path):
    ""


    try:
        h = open(path, 'rb').read(52)
    except OSError:
        return False
    if len(h) < 52 or h[4] != 1 or h[5] != 2:
        return False
    etype, mach = struct.unpack('>HH', h[16:20])
    entry = struct.unpack('>I', h[24:28])[0]

    return etype == 2 and mach in (0, 20) and 0x80000000 <= entry < 0x81800000


def kind(path):
    try:
        m = open(path, 'rb').read(4)
    except OSError:
        return None
    if m == b'\x7fELF':
        return 'elf' if is_gc_elf(path) else 'elf-data'

    if path.lower().endswith('.rel'):
        return 'rel'
    if path.lower().endswith('.dol') and is_dol(path):
        return 'dol'
    return None


def identify(imp, use_known=True, known_entry=None):
    imp = os.path.abspath(imp)
    sysdir, files = os.path.join(imp, 'sys'), os.path.join(imp, 'files')
    gid, title, disc, ver = header(sysdir)
    known = json.load(open(os.path.join(ROOT, 'tools', 'knowngames.json'))).get(gid, {}) if use_known else {}
    if known_entry is not None:
        known = known_entry
    exes, data_elfs = [], 0
    for dp, _, fs in os.walk(files):
        for f in fs:
            p = os.path.join(dp, f)
            k = kind(p) if f.lower().endswith(('.elf', '.dol', '.rel', '.plf')) or os.path.getsize(p) > 4 else None
            if k == 'elf-data':
                data_elfs += 1
                continue
            if k and (f.lower().endswith(('.elf', '.dol', '.rel')) or k == 'elf'):
                exes.append((os.path.relpath(p, imp).replace(os.sep, '/'), k, os.path.getsize(p)))
    warnings, hints = [], []
    if data_elfs:
        hints.append(f'{data_elfs} ELF file(s) that are not GameCube programs (other CPU / object files: game data) - not modules')

    import hashlib
    mh = hashlib.sha1(open(os.path.join(sysdir, 'main.dol'), 'rb').read()).hexdigest()
    dup = [e for e in exes if e[1] == 'dol' and hashlib.sha1(open(os.path.join(imp, e[0]), 'rb').read()).hexdigest() == mh]
    for e in dup:
        hints.append(f'{e[0]} is a copy of sys/main.dol - not a separate module')
    exes = [e for e in exes if e not in dup]

    import rel as relmod
    rels, seen = [], set()
    for e in exes:
        if e[1] != 'rel':
            continue
        try:
            r = relmod.load(os.path.join(imp, e[0]))
        except (relmod.RelError, OSError, IndexError, struct.error) as x:
            warnings.append(f'{e[0]}: not a usable REL ({x}) - skipped')
            continue
        tag = 'r' + (re.sub(r'[^a-z0-9]', '', os.path.splitext(os.path.basename(e[0]))[0].lower())[:14] or str(r.id))
        while tag in seen:
            tag += 'x'
        seen.add(tag)
        rels.append({'tag': tag, 'path': e[0], 'id': r.id, 'code': sum(x.size for x in r.exec_sections())})

    import rarc
    for dp, _, fs in os.walk(files):
        for f in sorted(fs):
            if not f.lower().endswith(('.arc', '.szs', '.rarc')):
                continue
            ap = os.path.join(dp, f)
            try:
                mem = rarc.rel_members(ap)
            except (ValueError, OSError, IndexError, struct.error) as x:
                warnings.append(f'{os.path.relpath(ap, imp)}: archive not readable ({x}) - its RELs (if any) skipped')
                continue
            for mp, b in mem:
                path = os.path.relpath(ap, imp).replace(os.sep, '/') + relmod.ARC_SEP + mp
                try:
                    r = relmod.Rel(b, path)
                except (relmod.RelError, IndexError, struct.error) as x:
                    warnings.append(f'{path}: not a usable REL ({x}) - skipped')
                    continue
                tag = 'r' + (re.sub(r'[^a-z0-9]', '', os.path.splitext(os.path.basename(mp))[0].lower())[:14] or str(r.id))
                while tag in seen:
                    tag += 'x'
                seen.add(tag)
                rels.append({'tag': tag, 'path': path, 'id': r.id, 'code': sum(x.size for x in r.exec_sections())})
            if mem:
                hints.append(f'{os.path.relpath(ap, imp)} holds {len(mem)} REL module(s) - recompiled like loose .rel files')
    if rels:
        hints.append(f'{len(rels)} REL module(s) (e.g. {rels[0]["path"]}): each is recompiled at its own canonical address')
    dol = open(os.path.join(sysdir, 'main.dol'), 'rb').read()
    for e in exes:
        if e[1] == 'elf' and os.path.basename(e[0]).encode() in dol:
            hints.append(f'sys/main.dol mentions {os.path.basename(e[0])}: probably a loader that runs it')
    short = known.get('short_title')
    if not short:
        parts = [x.strip() for x in re.split(r'[:(]', re.sub(r'^(the|james bond)\s+', '', title, flags=re.I)) if x.strip()]
        short = parts[0] if parts else gid
        if len(short) < 5 and len(parts) > 1:
            short = parts[1]
        short = short[:24]
    name = known.get('name') or re.sub(r'[^a-z0-9]+', '', short.lower())[:16] or gid.lower()
    main = known.get('main_exe', 'sys/main.dol')



    modules = dict(known.get('modules', {}))
    listed = set(modules.values()) | set(known.get('skip_exes', []))
    for e in exes:
        if e[1] in ('elf', 'dol') and e[0] != main and e[0] not in listed:
            tag = re.sub(r'[^a-z0-9]', '', os.path.splitext(os.path.basename(e[0]))[0].lower())[:12] or f'm{len(modules)}'
            while tag in modules:
                tag += 'x'
            modules[tag] = e[0]
            if 'modules' in known:
                hints.append(f'{e[0]}: a GameCube program on the disc that the known-game entry did not list - added as module {tag}')




    for dp, _, fs in os.walk(files):
        for f in sorted(fs):
            fp = os.path.join(dp, f)
            try:
                with open(fp, 'rb') as fh:
                    th = fh.read(0x40)
                    if len(th) < 0x40 or struct.unpack('>I', th[:4])[0] != 0xAE0F38A2:
                        continue
                    doff, dlen = struct.unpack('>II', th[0x1C:0x24])
                    if not doff or dlen < 0x100 or doff + dlen > os.path.getsize(fp):
                        warnings.append(f'{os.path.relpath(fp, imp)}: a .tgc without a usable program - skipped'); continue
                    out = os.path.join(imp, 'tgcdol', os.path.splitext(f)[0] + '.dol')
                    if not os.path.exists(out) or os.path.getsize(out) != dlen:
                        os.makedirs(os.path.dirname(out), exist_ok=True)
                        fh.seek(doff); open(out, 'wb').write(fh.read(dlen))
            except OSError as x:
                warnings.append(f'{os.path.relpath(fp, imp)}: not readable ({x})'); continue
            rel_out = os.path.relpath(out, imp).replace(os.sep, '/')
            tag = 'tgc' + re.sub(r'[^a-z0-9]', '', os.path.splitext(f)[0].lower())[:12]
            while tag in modules:
                tag += 'x'
            modules[tag] = rel_out
            hints.append(f'{os.path.relpath(fp, imp)} is a disc inside a file (TGC): its program ({dlen} bytes) becomes module {tag}')
    return {'id': gid, 'title': title, 'short_title': short, 'name': name, 'disc': disc, 'version': ver,
            'import_dir': imp, 'main_exe': main, 'modules': modules, 'rels': rels, 'executables': exes,
            'hle': known.get('hle', {}), 'savecontext': known.get('savecontext'), 'value_hooks': known.get('value_hooks', {}), 'cheat_switches': known.get('cheat_switches', []), 'cheat_calls': known.get('cheat_calls', []), 'report_hooks': known.get('report_hooks', {}), 'embedded_dol': known.get('embedded_dol', []), 'known_fixes': known.get('known_fixes', []), 'dsi_handler': known.get('dsi_handler'), 'known': bool(known),
            'why': known.get('why', ''), 'warnings': warnings, 'hints': hints}


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if not a:
        print(__doc__); sys.exit(2)
    r = identify(a[0])
    if '--json' in a:
        print(json.dumps(r, indent=1)); return
    print(f'{r["id"]}  {r["title"]}  (disc {r["disc"]}, v{r["version"]})  -> name "{r["name"]}"'
          + ('  [known game: tools/knowngames.json]' if r['known'] else ''))
    print(f'  main executable: {r["main_exe"]}')
    for t, p in r['modules'].items():
        print(f'  module {t:12s} {p}')
    for x in r['rels']:
        print(f'  REL    {x["tag"]:12s} {x["path"]} (id {x["id"]}, code {x["code"]:#x})')
    print(f'  executables on the disc: {len(r["executables"])}')
    for h in r['hints']:
        print('  hint: ' + h)
    for w in r['warnings']:
        print('  WARNING: ' + w)
    if r['why']:
        print('  known-game note: ' + r['why'])


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
