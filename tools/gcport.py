#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --jobs --name --no-known --tag --target env: -"""



















import json
import os
import platform
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
GAMES = os.path.join(ROOT, 'games')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
PY = sys.executable or 'python3'
IS_WIN = platform.system() == 'Windows'
sys.path.insert(0, TOOLS)


def step(n, msg):
    print(f'[port] step {n}/6 {msg}', flush=True)


def fail(msg):
    print(f'[port] FAILED {msg}', flush=True)
    sys.exit(1)


def run(args, what):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        fail(f'{what}: ' + ' | '.join((r.stderr or r.stdout).strip().splitlines()[-6:]))
    return r.stdout


def fst_files(fst_path):
    ""

    b = open(fst_path, 'rb').read()
    n = int.from_bytes(b[8:12], 'big')
    names = n * 12
    out, stack = [], [(n, '')]
    for i in range(1, n):
        while stack and i >= stack[-1][0]:
            stack.pop()
        w0, w1, w2 = (int.from_bytes(b[i * 12 + k:i * 12 + k + 4], 'big') for k in (0, 4, 8))
        end = b.index(b'\0', names + (w0 & 0xFFFFFF))
        name = b[names + (w0 & 0xFFFFFF):end].decode('latin-1')
        path = (stack[-1][1] + '/' if stack and stack[-1][1] else '') + name
        if w0 >> 24:
            stack.append((w2, path))
        else:
            out.append((path, w2))
    return out


def mkdisc_name_bytes(name):
    ""
    import mkdisc
    return b'/'.join(mkdisc.fst_name_bytes(p) for p in name.split('/'))


def write_pending(path, files):
    ""
    with open(path, 'wb') as f:
        for name, size in files:
            f.write(mkdisc_name_bytes(name) + f' {size}\n'.encode('ascii'))


def pending_files(imp):
    ""


    man = os.path.join(imp, 'manifest.txt')
    if os.path.exists(man):
        out = []





        for line in open(man, 'rb').read().split(b'\n'):
            parts = line.split(None, 2)
            if line.startswith(b'#') or len(parts) < 3 or not parts[2].strip(b' \t\r\n').startswith(b'files/'):
                continue
            out.append((parts[2].strip(b' \t\r\n')[6:].decode('latin-1'), parts[1].decode('ascii', 'replace')))
        return out
    fst = os.path.join(imp, 'sys', 'fst.bin')
    if os.path.exists(fst):
        print('[port] no manifest.txt in the import: the disc file list comes from sys/fst.bin', flush=True)
        return [(p, str(s)) for p, s in fst_files(fst)]
    return []



PREFLIGHT_STAMP = 'preflight_stamp.json'


PREFLIGHT_TOOLS = ('sdknames.py', 'dolphinini.py', 'scanrun.py', 'gcport.py')


def preflight_key(gdir):
    ""




    import hashlib
    import convstamp
    try:
        st = json.load(open(os.path.join(gdir, 'convert_stamp.json')))
    except (OSError, ValueError):
        return None
    h = hashlib.sha1(('v2 scanrun=' + os.environ.get('SCANRUN', '1') + '\0' + json.dumps(st.get('key'), sort_keys=True)).encode())
    for f, sig in sorted(((convstamp._base(f), s) for f, s in (st.get('files') or {}).items())):
        h.update((f + '\0' + convstamp.canon(sig) + '\0').encode())
    for tname in PREFLIGHT_TOOLS:
        h.update((tname + '\0' + convstamp.canon(convstamp._sig(os.path.join(TOOLS, tname))) + '\0').encode())
    return h.hexdigest()


def made_here(gname, gdir, files):
    ""


    try:
        r = subprocess.run([PY, os.path.join(TOOLS, 'gamedata.py'), 'import', gname, '--files', files, '--stamp', gdir],
                           cwd=ROOT, capture_output=True, text=True, timeout=1800)
        line = next((l for l in r.stdout.splitlines() if l.startswith('gamedata import ')), '')
        if r.returncode or not line:
            print(f'[port] cheats from the game\'s own tables skipped: {(r.stderr or r.stdout).strip()[-300:] or "no answer"}', flush=True)
        elif 'no cheat settings' not in line:
            print(f'[port] cheats from the game\'s own tables: {line.split(": ", 1)[1]}', flush=True)
    except Exception as x:
        print(f'[port] cheats from the game\'s own tables skipped: {type(x).__name__}: {x}', flush=True)


def names_here(gname):
    ""

    if os.path.exists(os.path.join(ROOT, 'config', gname + '.sdk.names')):
        return False
    try:
        r = subprocess.run([PY, os.path.join(TOOLS, 'sdknames.py'), gname, '--write'], cwd=ROOT, capture_output=True,
                           text=True, timeout=900)
        print(f'[port] SDK routines: {(r.stdout.strip().splitlines() or ["sdknames failed"])[0][10:]} (the list was missing - made again)', flush=True)
    except Exception as x:
        print(f'[port] SDK routine names skipped: {type(x).__name__}: {x}', flush=True)
    return True


def preflight_reuse(gdir, same, key):
    ""

    if not same or os.environ.get('SENTINEL_PREFLIGHT') == 'always':
        return None
    return preflight_kept(gdir, key)


def preflight_kept(gdir, key):
    ""



    import convstamp
    sp = os.path.join(gdir, PREFLIGHT_STAMP)
    try:
        st = json.load(open(sp))
    except (OSError, ValueError):
        return None
    if not key or not isinstance(st.get('extra'), str):
        return None
    if st.get('key') == key:
        return st
    if 'v' in st:
        return None
    try:
        fresh = os.path.getmtime(sp) >= os.path.getmtime(os.path.join(gdir, 'src', 'table.c'))
    except OSError:
        return None

    if fresh and all(convstamp.is_equiv_new(convstamp._sig(os.path.join(TOOLS, n))) for n in PREFLIGHT_TOOLS if n != 'gcport.py'):
        st.update(key=key, v=2)
        try:
            json.dump(st, open(sp, 'w'), indent=0)
        except OSError:
            pass
        return st
    return None


def boot_id(d):
    ""
    try:
        b = open(os.path.join(d, 'sys', 'boot.bin'), 'rb').read(7)
    except OSError:
        return None
    return (b[:6].decode('ascii', errors='replace'), b[6]) if len(b) == 7 else None


def import_candidates(imp):
    ""
    par = os.path.dirname(os.path.abspath(imp))
    out = [os.path.join(par, n) for n in sorted(os.listdir(par)) if os.path.isdir(os.path.join(par, n))] if os.path.isdir(par) else []
    try:
        out += [p for _n, p in libpaths.all_imports(par)]
    except Exception:
        pass
    seen, res = set(), []
    for p in out:
        k = os.path.normcase(os.path.abspath(p))
        if k not in seen:
            seen.add(k); res.append(p)
    return res


def _other_disc(imp, want, cands):
    me = boot_id(imp)
    if not me:
        return None
    for c in (cands if cands is not None else import_candidates(imp)):
        if os.path.normcase(os.path.abspath(c)) != os.path.normcase(os.path.abspath(imp)) and boot_id(c) == (me[0], want):
            return c
    return None


def disc2_import(imp, cands=None):
    ""
    me = boot_id(imp)
    return _other_disc(imp, 1, cands) if me and me[1] == 0 else None


def disc1_import(imp, cands=None):
    ""
    me = boot_id(imp)
    return _other_disc(imp, 0, cands) if me and me[1] == 1 else None


def port(imp, target, jobs, name=None, use_known=True):
    t0 = time.time()
    d1 = disc1_import(imp)
    if d1:
        print(f'[port] {os.path.basename(imp)} is disc 2 - the game is built from disc 1 ({os.path.basename(d1)}); disc 2 becomes its second disc', flush=True)
        imp = d1
    import identify
    step(1, 'identify')
    plan = identify.identify(imp, use_known)
    gname = name or plan['name']

    gbase = lambda n: (libpaths.games_root(n, GAMES) if any(x == n for x, _ in libpaths.all_games(GAMES))
                       else libpaths.games_root_for_import(imp, GAMES))
    gdir = os.path.join(gbase(gname), gname)
    old = os.path.join(gdir, 'game.json')
    if os.path.exists(old) and json.load(open(old)).get('id') != plan['id'] and not name:
        gname = f'{gname}_{plan["id"].lower()}'; gdir = os.path.join(gbase(gname), gname)
    os.makedirs(gdir, exist_ok=True)
    print(f'[port] {plan["id"]} "{plan["title"]}" -> games/{gname}  main {plan["main_exe"]}, {len(plan["modules"])} module(s)'
          + ('  (known game)' if plan['known'] else ''), flush=True)
    for w in plan['warnings']:
        print(f'[port] WARNING {w}', flush=True)


    import rel as _relmod
    cap = _relmod.captured(gdir, {x.get('id') for x in plan.get('rels', [])})
    if cap:
        plan['rels'] = list(plan.get('rels', [])) + cap
        print(f'[port] {len(cap)} module(s) the game made itself, saved while it ran: ' + ', '.join(f'id {x["id"]} ({x["code"] >> 10} KB of code)' for x in cap), flush=True)



    import convstamp
    src = os.path.join(gdir, 'src')
    cpj_ = os.path.join(gdir, 'code_patches.json')
    lcf_ = os.path.join(gdir, 'learned_code.txt')
    lcj_ = os.path.join(gdir, 'learned_calls.json')
    ckey = json.dumps({'plan': plan, 'known': use_known,
                       'code_patches': open(cpj_, encoding='utf-8').read() if os.path.exists(cpj_) else None,
                       'learned': open(lcf_, encoding='utf-8', errors='replace').read() if os.path.exists(lcf_) else None,
                       **({'calls': open(lcj_, encoding='utf-8').read()} if os.path.exists(lcj_) else {}),
                       **({'ws_try': open(os.path.join(gdir, 'widescreen.json'), encoding='utf-8').read()}
                          if os.environ.get('SENTINEL_WS_TRY') == '1' and os.path.exists(os.path.join(gdir, 'widescreen.json')) else {})},
                      sort_keys=True, default=str)
    if os.environ.get('SENTINEL_CONVERT') == 'always':
        same, why = False, 'asked to convert again (SENTINEL_CONVERT=always)'
    else:
        same, why = convstamp.unchanged(gdir, ckey)
    if same:
        step(2, 'analyze (SDK functions) - unchanged, skipped')
        step(3, 'recompile (PowerPC -> C) - unchanged, skipped')
        print(f'[port] the game\'s converted code is up to date ({why}): only the engine is rebuilt', flush=True)
    else:
        print(f'[port] converting the game\'s code ({why})', flush=True)
        convstamp.start(gdir)
        import convert_game
        convert_game.convert(imp, plan, gdir, gname, src, step, run, on_file=_set_current)
    if not same:
        n = convstamp.finish(gdir, ckey)
        print(f'[port] conversion recorded: {n} files it read (games/{gname}/{convstamp.STAMP})', flush=True)
    step(4, 'virtual disc')
    vdisc = os.path.join(gdir, 'vdisc')



    pending = os.devnull
    files = pending_files(imp)
    if files:
        pending = os.path.join(gdir, 'vdisc_pending.txt')
        write_pending(pending, files)
    run([PY, os.path.join(TOOLS, 'mkdisc.py'), '--id', plan['id'], '--title', plan['title'], '--sys', os.path.join(imp, 'sys'),
         os.path.join(imp, 'files'),
         os.path.join(imp, 'sys', 'apploader.img'), os.path.join(imp, 'sys', 'main.dol'), pending, vdisc], 'mkdisc')
    d2 = disc2_import(imp)
    if d2:
        pend2 = os.devnull
        f2 = pending_files(d2)
        if f2:
            pend2 = os.path.join(gdir, 'vdisc2_pending.txt')
            write_pending(pend2, f2)
        run([PY, os.path.join(TOOLS, 'mkdisc.py'), '--id', plan['id'], '--title', plan['title'], '--sys', os.path.join(d2, 'sys'),
             os.path.join(d2, 'files'),
             os.path.join(d2, 'sys', 'apploader.img'), os.path.join(d2, 'sys', 'main.dol'), pend2, os.path.join(gdir, 'vdisc2')], 'mkdisc (disc 2)')
        print(f'[port] disc 2: {os.path.basename(d2)} -> games/{gname}/vdisc2 (changed in when the game asks for it)', flush=True)


    try:
        import discimage
        discimage.apply(gdir)
    except Exception as e:
        print(f'[discimage] not applied: {e}')
    step(5, f'build ({target})')
    exe = os.path.join(gdir, gname + ('.exe' if target == 'win' else ''))


    try:
        import procguard
        if os.path.exists(exe) and procguard.running(exe):
            ended, left = procguard.end_leftovers(exe)
            if ended:
                print(f'[port] {len(ended)} copy(ies) of {os.path.basename(exe)} still running from before (a game window or a '
                      'hidden run that never closed) - ended so the new build can replace it', flush=True)
            if left:
                fail(f'{os.path.basename(exe)} is still running and could not be ended (stuck inside the graphics driver?) - '
                     'close it in Task Manager or restart the PC, then build again')
    except ImportError:
        pass
    p = subprocess.Popen([PY, os.path.join(TOOLS, 'build.py'), '--game', gname, '--target', target, '--src', src,
                          '--obj', os.path.join(gdir, 'obj', target), '--exe', exe, '--jobs', str(jobs),
                          '--title', f'{plan["title"]} (PC recompilation)'],
                         cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    last = ''
    for line in p.stdout:
        line = line.rstrip()
        last = line
        if not line.startswith('[build] compile') or line.endswith(('/1', '0')):
            print(line, flush=True)
    if p.wait():
        fail(last)
    step(6, 'finish')
    files = os.path.join(plan['import_dir'], 'files')
    launch = {'exe': exe, 'args': [os.path.join(plan['import_dir'], plan['main_exe']), vdisc, files], 'cwd': gdir}
    import build as buildmod
    plan.update({'game': gname, 'target': target, 'exe': exe, 'vdisc': vdisc, 'built': time.strftime('%Y-%m-%d %H:%M'),
                 'engine': buildmod.engine_version()})
    json.dump(plan, open(os.path.join(gdir, 'game.json'), 'w'), indent=1)
    json.dump(launch, open(os.path.join(gdir, 'launch.json'), 'w'), indent=1)
    if target == 'win':
        a = ' '.join(f'"{x}"' for x in launch['args'])
        open(os.path.join(gdir, 'Play.bat'), 'w', newline='').write(
            f'@echo off\r\ncd /d "%~dp0"\r\n"{os.path.basename(exe)}" {a} > {gname}_log.txt 2>&1\r\n')
    made_here(gname, gdir, files)
    try:
        r = subprocess.run([PY, os.path.join(TOOLS, 'preflight.py'), plan['import_dir'], '--out', gdir, '--quiet'],
                           cwd=ROOT, capture_output=True, text=True, timeout=600)
        summ = next((l for l in open(os.path.join(gdir, 'preflight.txt')) if l.startswith('summary:')), '').strip()
        print(f'[port] pre-flight scan: {summ[9:] or "no summary"} (games/{gname}/preflight.txt)', flush=True)
    except Exception as x:
        print(f'[port] pre-flight scan skipped: {type(x).__name__}: {x}', flush=True)




    pf = os.path.join(gdir, 'preflight.txt')
    pkey = preflight_key(gdir)
    kept = preflight_reuse(gdir, same, pkey)
    if kept is not None:
        try:
            with open(pf, 'a', encoding='utf-8') as f:
                f.write(kept['extra'])
            print(f'[port] SDK routines, Dolphin hints and the 60 s test run: kept from {kept.get("date", "the last update")} '
                  '(the game\'s code and the scan tools are unchanged; SENTINEL_PREFLIGHT=always redoes them)', flush=True)
        except OSError as x:
            print(f'[port] could not re-add the kept pre-flight lines: {x}', flush=True)
        names_here(gname)
    else:
        base = os.path.getsize(pf) if os.path.exists(pf) else 0
        try:
            r = subprocess.run([PY, os.path.join(TOOLS, 'sdknames.py'), gname, '--write', '--append-preflight'], cwd=ROOT,
                               capture_output=True, text=True, timeout=900)
            print(f'[port] SDK routines: {(r.stdout.strip().splitlines() or ["sdknames failed"])[0][10:]}', flush=True)
        except Exception as x:
            print(f'[port] SDK routine names skipped: {type(x).__name__}: {x}', flush=True)
        try:
            subprocess.run([PY, os.path.join(TOOLS, 'dolphinini.py'), '--preflight', gname], cwd=ROOT, capture_output=True,
                           text=True, timeout=120)
        except Exception:
            pass
        if os.environ.get('SCANRUN', '1') != '0':
            try:
                print(f'[port] pre-flight test run: 60 s with no window (what the running game uses that Sentinel lacks)...', flush=True)
                r = subprocess.run([PY, os.path.join(TOOLS, 'scanrun.py'), gname, '--secs', '60', '--append-preflight'],
                                   cwd=ROOT, capture_output=True, text=True, timeout=900)
                summ = next((l for l in r.stdout.splitlines() if l.startswith('run summary:')), 'no summary')
                print(f'[port] pre-flight test run: {summ[13:]} (games/{gname}/preflight.txt)', flush=True)
            except Exception as x:
                print(f'[port] pre-flight test run skipped: {type(x).__name__}: {x}', flush=True)
        try:
            with open(pf, encoding='utf-8', errors='replace') as f:
                f.seek(base)
                extra = f.read()
            json.dump({'key': pkey, 'v': 2, 'date': time.strftime('%Y-%m-%d %H:%M'), 'extra': extra},
                      open(os.path.join(gdir, PREFLIGHT_STAMP), 'w'), indent=0)
        except OSError:
            pass
    print(f'[port] OK games/{gname}: {os.path.basename(exe)} in {time.time() - t0:.0f} s', flush=True)


CURRENT = ''


def _set_current(rel):
    global CURRENT
    CURRENT = rel


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(2)
    opt = lambda n, d=None: a[a.index(n) + 1] if n in a else d
    if a[0] == 'port' and len(a) > 1:
        import clierr
        clierr.need(os.path.join(a[1], 'sys', 'boot.bin'))
        try:
            port(os.path.abspath(a[1]), opt('--target', 'win' if IS_WIN else 'linux'), int(opt('--jobs', str(os.cpu_count() or 2))),
                 opt('--name'), '--no-known' not in a)
        except SystemExit:
            raise
        except Exception as x:
            import traceback
            tb = traceback.extract_tb(x.__traceback__)
            where = f'{os.path.basename(tb[-1].filename)}:{tb[-1].lineno}' if tb else '?'
            print(f'[port] FAILED: {type(x).__name__}: {x} (in {where}; while working on: {CURRENT or "?"})', flush=True)
            traceback.print_exc()
            sys.exit(1)
    elif a[0] == 'games':
        for g, _gd in libpaths.all_games(GAMES):
            p = os.path.join(_gd, 'game.json')
            if os.path.exists(p):
                j = json.load(open(p))
                print(f'{g:20s} {j["id"]}  {j["title"]}  ({j.get("target")}, built {j.get("built")})')
    elif a[0] == 'launch' and len(a) > 1:
        j = json.load(open(os.path.join(libpaths.game_dir(a[1], GAMES), 'launch.json')))
        print(' '.join(f'"{x}"' if ' ' in x else x for x in [j['exe']] + j['args']))
    else:
        print(__doc__); sys.exit(2)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import clierr; clierr.run(main)
