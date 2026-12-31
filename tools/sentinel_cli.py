#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all --clipstate --dry-run --first --force --fresh --state env: -"""



















import json
import os
import re
import platform
import subprocess
import sys
import time
import zipfile

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROG = os.environ.get('SENTINEL_PROGRAM') or os.path.dirname(ENGINE)
TOOLS = os.path.join(ENGINE, 'tools')
IMPORT = os.path.join(PROG, 'import')
GAMES = os.path.join(ENGINE, 'games')
PY = sys.executable
IS_WIN = platform.system() == 'Windows'
GCISO = os.path.join(PROG, 'gciso.exe' if IS_WIN else 'gciso')
if not os.path.exists(GCISO):
    GCISO = os.path.join(ENGINE, 'build', 'gciso')
sys.path.insert(0, TOOLS)
import libpaths


def GD(game):
    ""
    return libpaths.game_dir(game, GAMES, PROG)


def GR(game):
    ""
    return libpaths.games_root(game, GAMES, PROG)


def stream(args, cwd=ENGINE, env=None):
    ""
    p = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                         encoding='utf-8', errors='replace')
    for line in p.stdout:
        print('  ' + line.rstrip(), flush=True)
    return p.wait()


class Quit(Exception):
    pass


def ask(prompt):
    try:
        return input(prompt).strip().strip('"').strip()
    except EOFError:
        raise Quit()


def pick(title, items):
    if not items:
        return None
    print(title)
    for i, (label, _) in enumerate(items, 1):
        print(f'  {i:2d}  {label}')
    s = ask('Number (Enter = back): ')
    return items[int(s) - 1][1] if s.isdigit() and 1 <= int(s) <= len(items) else None


def imports():
    return [(d, p) for d, p in libpaths.all_imports(IMPORT, PROG) if os.path.exists(os.path.join(p, 'sys', 'boot.bin'))]


def games():
    out = []
    for g, gd in libpaths.all_games(GAMES, PROG):
        p = os.path.join(gd, 'game.json')
        if os.path.exists(p):
            j = json.load(open(p, encoding='utf-8'))
            out.append((f'{j["title"]}  [{j["id"]}]  built {j.get("built", "?")}', g))
    return out


def do_import(iso=None):
    iso = iso or ask('Drag a GameCube .iso/.gcm file into this window, then press Enter:\n> ')
    if not iso:
        return 1
    if not os.path.exists(iso):
        print(f'  not found: {iso}'); return 1
    name = os.path.splitext(os.path.basename(iso))[0]
    idir = libpaths.import_dir_for_new(IMPORT, PROG)
    out = os.path.join(idir, name)
    print(f'Importing {iso}\n  -> {out}  (about 1.4 GB, 1-3 minutes)')
    os.makedirs(idir, exist_ok=True)
    mark = out + libpaths.IMPORTING
    open(mark, 'w').write(iso)
    rc = stream([GCISO, 'info', iso]) or stream([GCISO, 'extract', iso, out])
    if rc == 0:
        os.remove(mark)
    print('  done.' if rc == 0 else '  FAILED (see above) - import it again.')
    return rc


def disc_copy_missing(game):
    ""


    return libpaths.disc_copy_missing(GD(game))


def do_repair(iso, game=None):
    ""

    if not iso or not os.path.isfile(iso):
        print(f'  Repair needs the disc image - not found: {iso}'); return 1
    game = game or game_of_iso(iso)
    out = disc_copy_missing(game) if game else ''
    if not game or not out:
        print(f'  Nothing to repair: {"its unpacked disc is in place" if game else "no built game uses this disc"}.'); return 1
    print(f'Repairing {game}: unpacking {iso}\n  -> {out}  (about 1.4 GB, 1-3 minutes; the build, saves and settings are kept)')
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    mark = out + libpaths.IMPORTING
    open(mark, 'w').write(iso)
    rc = stream([GCISO, 'info', iso]) or stream([GCISO, 'extract', iso, out])
    if rc == 0:
        os.remove(mark)
        gpu_unblame(game)
    print('  repaired - the game starts again.' if rc == 0 and not disc_copy_missing(game) else '  FAILED (see above) - try Repair again.')
    return 0 if rc == 0 and not disc_copy_missing(game) else 1


def game_of_iso(iso):
    ""
    try:
        did = open(iso, 'rb').read(6).decode('ascii')
    except (OSError, UnicodeDecodeError):
        did = None
    for g, gd in libpaths.all_games(GAMES, PROG):
        try:
            gj = json.load(open(os.path.join(gd, 'game.json'), encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if did and gj.get('id') == did and int(gj.get('disc') or 1) <= 1:
            return g
    return None


def do_build(target_dir=None):
    d = target_dir or pick('Which imported disc?', imports())
    if not d:
        print('  No imported discs yet: use "Import a disc" first.' if not imports() else ''); return 1
    if not os.path.isdir(d):
        d = next((p for n, p in libpaths.all_imports(IMPORT, PROG) if n == d), d)
    iso2 = os.environ.get('SENTINEL_DISC2', '')
    if iso2 and os.path.exists(iso2):
        sys.path.insert(0, TOOLS)
        import gcport
        if not gcport.disc2_import(d) and not gcport.disc1_import(d):
            print(f'This game has a second disc - importing it first: {os.path.basename(iso2)}', flush=True)
            rc2 = do_import(iso2)
            if rc2:
                print('  Disc 2 could not be imported - the game is built with disc 1 only (it cannot go past the disc change).', flush=True)
    print(f'Building {os.path.basename(d)} (recompile + compile: a few minutes)...')
    t = time.time()
    jb = os.environ.get('SENTINEL_BUILD_JOBS', '')
    benv = None
    try:
        import sentinel_settings
        if sentinel_settings.load_all(GAMES).get('CPU_TUNE') == 'native':
            benv = dict(os.environ, CPU_TUNE='native'); print('  built for this PC\'s processor (Settings)')
    except Exception:
        benv = None
    rc = stream([PY, os.path.join(TOOLS, 'gcport.py'), 'port', d] + (['--jobs', jb] if jb.isdigit() else []), env=benv)
    print(f'  {"done" if rc == 0 else "FAILED"} in {time.time() - t:.0f} s.' + ('' if rc == 0 else
          ' Use Doctor -> "report for the developer" to send the details.'))
    if rc == 0 and os.environ.get('SENTINEL_NOPREPARE') != '1':
        g = game_of_import(d)
        if g:
            try:
                ns = seed_shaders(g)
                prepare_shaders(g, budget=300, auto=True)
                refresh_shaders(g, seeded=ns)
            except Exception as e:
                print(f'  (shader preparation skipped: {e})')
            try:
                sys.path.insert(0, TOOLS)
                import texlearn
                if os.environ.get('SENTINEL_TEXLEARN_WAIT') == '1':
                    texlearn.auto(g)
                else:
                    lp = texlearn.start_background(g, PY)
                    print(f'  Texture format check continues in the background (log: {lp}).', flush=True)
            except Exception as e:
                print(f'  (texture format learning skipped: {e})')
    if rc == 0 and os.environ.get('SENTINEL_NOREJUDGE') != '1':
        g = game_of_import(d)
        if g:
            try:
                sys.path.insert(0, TOOLS)
                import hdauto
                hdauto.rejudge(g, only_if_old=True)
            except Exception as e:
                print(f'  (AI texture grain update skipped: {e})')
    return rc


def game_of_import(d):
    ""
    nd = os.path.normcase(os.path.normpath(os.path.abspath(d)))
    for g, gd in libpaths.all_games(GAMES, PROG):
        try:
            j = json.load(open(os.path.join(gd, 'launch.json'), encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for a in j.get('args', []):
            if os.path.normcase(os.path.normpath(os.path.abspath(a))).startswith(nd + os.sep):
                return g
    return None


def game_played_now():
    ""

    try:
        pid, game = open(os.path.join(GAMES, '.playing')).read().split()[:2]
        import clips
        return game if int(pid) != os.getpid() and clips._alive(int(pid)) else None
    except (OSError, ValueError, ImportError):
        return None


def session_open(game):
    ""

    try:
        pid = int(open(os.path.join(GAMES, f'.session_{game}')).read().split()[0])
        import clips
        return pid != os.getpid() and clips._alive(pid)
    except (OSError, ValueError, IndexError, ImportError):
        return False


def _rebuild_held(d):
    ""

    g = game_of_import(d)
    return bool(g) and (game_played_now() == g or session_open(g))


def rebuild_all(dirs, build=None, workers=None, runner=None, big=None, held=None, first=0):
    ""








    dirs = [d for d in dirs if d]
    if not dirs:
        print('  No built games to rebuild.'); return 0
    workers = rebuild_workers() if workers is None else max(1, int(workers))
    held = held or _rebuild_held
    if first:
        print('[rebuildall] first, as you chose: ' + ', '.join(os.path.basename(os.path.normpath(d)) for d in dirs[:first])
              + ' - each game can be played as soon as its own update is done', flush=True)
    if build is not None or workers == 1 or len(dirs) == 1:
        return _rebuild_serial(dirs, build or do_build, held)
    return _rebuild_parallel(dirs, workers, runner or _rebuild_one, big or _rebuild_big, held)


def rebuild_workers():
    ""

    v = os.environ.get('SENTINEL_REBUILD_WORKERS', '')
    if v.isdigit() and int(v) > 0:
        return int(v)
    return max(1, min(3, (os.cpu_count() or 2) // 4))


HELD_POLL = 5.0


def _held(held, d):
    try:
        return bool(held(d))
    except Exception:
        return False


def _rebuild_serial(dirs, build, held=None):
    ok, bad, t0 = [], [], time.time()
    queue, i, said = list(dirs), 0, set()
    while queue:

        k = next((k for k, d in enumerate(queue) if not (held and _held(held, d))), None)
        if k is None:
            for d in queue:
                if d not in said:
                    said.add(d)
                    print(f'[rebuildall] waiting: {os.path.basename(os.path.normpath(d))} is being played - it is updated when you close it', flush=True)
            time.sleep(HELD_POLL)
            continue
        d = queue.pop(k); i += 1; t = time.time()
        name = os.path.basename(os.path.normpath(d))
        print(f'[rebuildall] {i}/{len(dirs)} {name}', flush=True)
        try:
            rc = build(d) if os.path.isdir(d) else (print(f'  {name}: the imported files are missing ({d}) - import the disc again'), 1)[1]
        except Exception as e:
            print(f'  {name}: FAILED ({fail_why(e)})'); rc = 1
        (ok if rc == 0 else bad).append(name)
        print(f'---- {name}: {"done" if rc == 0 else "FAILED"} in {time.time() - t:.0f} s ----', flush=True)
    return _rebuild_done(ok, bad, t0)


def _rebuild_done(ok, bad, t0):
    print(f'[rebuildall] done in {(time.time() - t0) / 60:.1f} min: {len(ok)} rebuilt' +
          (f', {len(bad)} FAILED: {", ".join(bad)} (Doctor -> report for the developer)' if bad else ' - all games are on the new engine'))
    return 1 if bad else 0


BIG_EXE = 100 * 1024 * 1024


def _rebuild_big(d):
    ""
    g = game_of_import(d)
    try:
        exe = json.load(open(os.path.join(GD(g), 'launch.json'), encoding='utf-8'))['exe'] if g else None
        return bool(exe) and os.path.getsize(exe) > BIG_EXE
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _rebuild_one(d, jobs=None):
    ""
    env = dict(os.environ, SENTINEL_NOLOG='1', PYTHONUNBUFFERED='1')
    if jobs:
        env['SENTINEL_BUILD_JOBS'] = str(jobs)
    env['PYTHONIOENCODING'] = 'utf-8'
    r = subprocess.run([PY, os.path.abspath(__file__), 'build', d], cwd=ENGINE, env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout


def _rebuild_parallel(dirs, workers, runner, big, held=None):
    import threading
    t0 = time.time()
    jobs = max(1, (os.cpu_count() or 2) // workers)
    print(f'[rebuildall] {len(dirs)} games, {workers} at a time ({jobs} compiler jobs each); the engine is compiled once '
          'for all of them', flush=True)
    todo = list(enumerate(dirs, 1))
    sizes = {d: False for d in dirs}
    for d in dirs:
        try:
            sizes[d] = bool(big(d))
        except Exception:
            pass
    ok, bad, running, lock = [], [], {}, threading.Condition()
    out_lock = threading.Lock()

    def work(i, d):
        name = os.path.basename(os.path.normpath(d))
        t = time.time()
        try:
            if not os.path.isdir(d):
                rc, text = 1, f'  {name}: the imported files are missing ({d}) - import the disc again\n'
            else:
                try:
                    rc, text = runner(d, jobs)
                except TypeError:
                    rc, text = runner(d)
        except Exception as e:
            rc, text = 1, f'  {name}: FAILED ({fail_why(e)})\n'
        with lock:
            (ok if rc == 0 else bad).append(name)
            running.pop(d, None)
            n_done = len(ok) + len(bad)
            lock.notify_all()
        with out_lock:
            print(f'---- {name}: {"done" if rc == 0 else "FAILED"} in {time.time() - t:.0f} s ----', flush=True)
            for ln in text.splitlines():
                print('  | ' + ln)
            print(f'[rebuildall] {n_done} of {len(dirs)} done', flush=True)

    threads, said = [], set()
    with lock:
        while todo:
            pick = None
            if len(running) < workers:
                big_on = any(sizes[x] for x in running)

                free = [k for k, (_, d) in enumerate(todo) if not (held and _held(held, d))]
                pick = next((k for k in free if not (sizes[todo[k][1]] and big_on)), None)
                if not free and not running:
                    for _, d in todo:
                        if d not in said:
                            said.add(d)
                            with out_lock:
                                print(f'[rebuildall] waiting: {os.path.basename(os.path.normpath(d))} is being played - it is updated when you close it', flush=True)
            if pick is None:
                lock.wait(HELD_POLL)
                continue
            i, d = todo.pop(pick)
            running[d] = True
            with out_lock:
                print(f'[rebuildall] started {i}/{len(dirs)}: {os.path.basename(os.path.normpath(d))}' +
                      (' (big - not alongside another big game)' if sizes[d] else ''), flush=True)
            th = threading.Thread(target=work, args=(i, d), daemon=True)
            th.start(); threads.append(th)
    for th in threads:
        th.join()
    return _rebuild_done(ok, bad, t0)


def hdtex_skip_files(game):
    ""

    out = []
    try:
        gid = str(json.load(open(os.path.join(GD(game), 'game.json'), encoding='utf-8')).get('id', '')).upper()
    except (OSError, ValueError):
        gid = ''
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for p in ([os.path.join(here, 'config', 'hdtex_skip', gid + '.txt')] if gid else []) + [os.path.join(GD(game), 'hdtex_skip.txt')]:
        if os.path.isfile(p):
            out.append(p)
    return out


def game_env(game):
    ""

    import sentinel_settings
    try:
        import safefile
        e = safefile.read_json(os.path.join(GD(game), 'env.json'))
        e = {str(k): str(v) for k, v in e.items()} if isinstance(e, dict) else {}
    except (OSError, ValueError):
        e = {}
    e = sentinel_settings.effective(sentinel_settings.load_all(GAMES), e, sentinel_settings.recommended(GD(game)))
    try:
        import hdtex
        have = [n for n in ('pack', 'fill', 'ai') if hdtex.layer(game, n, GAMES) is not None]
        if hdtex.layer(game, 'mine', GAMES) is not None:
            have = ['mine'] + have
    except Exception:
        have = []
    if have and 'HDTEX_ALL' not in e:
        e['HDTEX_ALL'] = ';'.join(f'{n}={os.path.join(GD(game), hdtex.LAYERS[n])}' for n in have)
        e['HDTEX_MODE'] = e.get('HDTEX', '') if e.get('HDTEX', '0') not in ('0', '') else 'off'
    if have and 'HDTEX_SKIP' not in e:
        sk = hdtex_skip_files(game)
        if sk:
            e['HDTEX_SKIP'] = ';'.join(sk)
    if not e:
        return {}
    if e.get('HDCOLLECT', '') not in ('', '0'):
        e['HDCOLLECT'] = os.path.join(GD(game), 'hdauto', 'new')
        e['HDCOLLECT_KNOWN'] = os.path.join(GD(game), 'hdauto', 'orig')
    else:
        e.pop('HDCOLLECT', None)
    if e.get('HDTEX', '0') not in ('0', ''):

        if 'HDTEX_DIR' not in e:
            import hdtex
            dirs = hdtex.mode_dirs(game, e['HDTEX'], GAMES)

            e['HDTEX_DIR'] = ';'.join(dirs) if dirs else os.path.join(GD(game), 'hdtex')
        e['HDTEX'] = '1'


        e.setdefault('GPU_SCALE', '2')
    return e


def engine_files(game):
    ""

    return {'SHADER_CACHE': os.path.join(GD(game), 'shadercache.bin'),
            'PLAYERS_FILE': os.path.join(GAMES, 'players.txt'),
            'AUTOSCALE_FILE': os.path.join(GD(game), 'autoscale.json')}


ANSWERS_WANT = 300


def answers_env(game):
    ""
    ad = os.path.join(GD(game), 'hdauto', 'answers')
    have = len([f for f in os.listdir(ad) if f.endswith('.raw')]) if os.path.isdir(ad) else 0
    if have >= ANSWERS_WANT:
        return {}
    os.makedirs(ad, exist_ok=True)
    return {'HDLEARN': ad, 'HDLEARN_MAX': str(min(150, ANSWERS_WANT - have))}


def disc_art(game):
    ""

    import re
    try:
        gid = re.sub(r'[^A-Z0-9]', '', str(json.load(open(os.path.join(GD(game), 'game.json'), encoding='utf-8')).get('id', '')).upper())
    except (OSError, ValueError):
        return None
    if not gid:
        return None
    for p in (os.path.join(PROG, 'Artwork', gid + '_disc.png'), os.path.join(PROG, 'cache', 'art', gid, 'disc.png')):
        if os.path.exists(p):
            return p
    return None


def save_icon(game):
    ""

    import discicon
    src, out = disc_art(game), os.path.join(GD(game), 'save_icon.rgba')
    if not src:
        return None
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(src):
        if not discicon.make(src, out):
            return None
    return out


def launch_env(game):
    ""
    env = dict(os.environ)
    env.update(engine_files(game))
    env.update(game_env(game))
    import sentinel_controls
    cf = sentinel_controls.controls_file(GAMES, game)
    if cf:
        env['CONTROLS'] = cf
    try:
        import savestates
        env.update(savestates.session_env(game, GAMES))
    except Exception:
        pass
    try:
        icon = save_icon(game)
        if icon:
            env['SAVE_ICON'] = icon
    except Exception:
        pass
    try:
        import clips
        n = clips.clip_auto(env)
        if n:
            env['CLIP_AUTO'] = str(n)
    except Exception:
        pass
    env.setdefault('SAVE_BACKUP_DIR', os.path.join(PROG, 'Save backups', game))

    sd = os.path.join(PROG, 'Screenshots', game)
    try:
        os.makedirs(sd, exist_ok=True); env.setdefault('SCREENSHOT_DIR', sd)
        env.setdefault('SCREENSHOT_FORMAT', 'jpg')
    except OSError:
        pass
    return env




GPU_RISKY = (('RENDERER', 'vulkan', 'Vulkan graphics', 'OpenGL'),)
GPU_MARK, GPU_FALLBACK = 'gpu_start.json', 'gpu_fallback.json'
NOT_GRAPHICS_RX = r'sys[\\/]main\.dol: No such file|unpacked disc .* is missing'


def gpu_unblame(game):
    ""

    gd = GD(game)
    for name in (GPU_FALLBACK, GPU_MARK):
        p = os.path.join(gd, name)
        try:
            f = json.load(open(p, encoding='utf-8'))
            lg = open(f.get('log', ''), encoding='utf-8', errors='replace').read() if isinstance(f, dict) and f.get('log') else ''
        except (OSError, ValueError):
            continue
        if re.search(NOT_GRAPHICS_RX, lg):
            try:
                os.remove(p)
            except OSError:
                pass


def _settings_stamp(game):
    ""
    import sentinel_settings
    st = []
    for p in (os.path.join(GD(game), 'env.json'), os.path.join(GAMES, sentinel_settings.ALL_FILE)):
        try:
            st.append(int(os.path.getmtime(p)))
        except OSError:
            st.append(0)
    return st


def gpu_start_end(game, rc):
    ""



    if rc == 0:
        try:
            os.remove(os.path.join(GD(game), GPU_MARK))
        except OSError:
            pass


def gpu_guard(game, env, log, now=None):
    ""




    gd, out = GD(game), []
    gpu_unblame(game)
    mark, fb = os.path.join(gd, GPU_MARK), os.path.join(gd, GPU_FALLBACK)
    risky = {f'{k}={v}': (k, label, safe) for k, v, label, safe in GPU_RISKY if env.get(k, '').strip().lower() == v}
    try:
        old = json.load(open(mark, encoding='utf-8'))
    except (OSError, ValueError):
        old = None
    if old is not None:
        try:
            os.remove(mark)
        except OSError:
            pass
        if isinstance(old, dict) and old.get('option') in risky:
            json.dump({'option': old['option'], 'since': old.get('started', ''), 'log': old.get('log', ''),
                       'settings': _settings_stamp(game)}, open(fb, 'w', encoding='utf-8'), indent=1)
    try:
        f = json.load(open(fb, encoding='utf-8'))
        f = f if isinstance(f, dict) else None
    except (OSError, ValueError):
        f = None
    if f:
        opt = f.get('option')
        if opt not in risky or f.get('settings') != _settings_stamp(game):
            try:
                os.remove(fb)
            except OSError:
                pass
            if opt in risky:
                out.append(f'  trying {risky[opt][1]} again (the game\'s settings were saved since its start-up crashed on {f.get("since", "?")})')
        else:
            k, label, safe = risky.pop(opt)
            env.pop(k, None)
            out.append(f'  {label} is OFF for this game: its start-up crashed on {f.get("since", "?")} (log: {f.get("log", "?")}). '
                       f'Starting with {safe} instead. To try {label} again, pick it again in the game\'s Settings.')
    if risky:
        opt = sorted(risky)[0]
        json.dump({'option': opt, 'started': time.strftime('%Y-%m-%d %H:%M', time.localtime(now)), 'log': log},
                  open(mark, 'w', encoding='utf-8'), indent=1)
        env['GPU_START_MARK'] = mark
    return out


def cheat_codes_file(game):
    ""



    import json as _j
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    lines = []
    try:
        gl = _j.load(open(os.path.join(root, 'config', 'games.json'), encoding='utf-8'))['games']
        cloud = next((g.get('cloud') for g in gl if g.get('pc') == game or g.get('cloud') == game), game)
        dm = _j.load(open(os.path.join(root, 'config', 'debugmenus.json'), encoding='utf-8'))['games'].get(cloud) or {}
        codes = dm.get('codes') or []
        if codes and isinstance(codes, list) and str(codes[0]).startswith('$'):
            lines.append('$Developers\' menu: ' + str(codes[0])[1:] + ' {level select}')
            lines += [str(c) for c in codes[1:] if not str(c).startswith('$')]
    except (OSError, ValueError, KeyError, StopIteration):
        pass
    try:
        cloud = next((g.get('cloud') for g in gl if g.get('pc') == game or g.get('cloud') == game), game)
        for sub in ('gamecheats', 'autocheats', 'tablecheats'):


            for nm in dict.fromkeys((cloud, game)):
                ac = os.path.join(root, 'config', sub, f'{nm}.txt')
                if os.path.exists(ac):
                    lines += [l.rstrip('\n') for l in open(ac, encoding='utf-8', errors='replace') if l.strip() and not l.startswith('#')]
    except (OSError, NameError, StopIteration):
        pass
    own = os.path.join(GD(game), 'codes.txt')
    if os.path.exists(own):
        lines += [l.rstrip('\n') for l in open(own, encoding='utf-8', errors='replace') if l.strip() and not l.startswith('#')]
    if not lines:
        return None


    blocks, cur = [], None
    for l in lines:
        if l.startswith('$') or cur is None:
            cur = []; blocks.append(cur)
        cur.append(l)
    lines = [l for b in sorted(blocks, key=lambda b: not b[0].startswith('$PRESET: ')) for l in b]
    out = os.path.join(GD(game), 'codes_menu.txt')
    with open(out, 'w', encoding='utf-8') as f:
        f.write('# written by Sentinel at each start (sentinel_cli.cheat_codes_file): the in-game Cheats tab\n' + '\n'.join(lines) + '\n')
    return out


def launch(game, record=False, state=None, clipstate=None, jumpin=None):
    j = json.load(open(os.path.join(GD(game), 'launch.json'), encoding='utf-8'))
    miss = disc_copy_missing(game)
    if miss:
        print(f'  This game\'s unpacked disc is missing: {miss}\n  Use Repair on the game in the Library (it unpacks the disc image '
              f'again there - the build, saves and settings are kept).', flush=True)
        return 3
    env = launch_env(game)
    if jumpin:
        import clips
        f, _, sec = jumpin.partition('@')
        sec, _, ld = sec.partition('~')
        try:
            add, fld = clips.jumpin_env(GD(game), os.path.basename(f), sec, env, int(ld) if ld.isdigit() else None)
        except (ValueError, OSError) as e:
            print(f'  cannot jump in there: {e}'); return 1
        env.update(add); env.pop('STATE_LOAD', None)
        try:
            base = clips.meta(GD(game))['names'].get(f, '') or clips.auto_label(f)
            env['CLIP_RETRY_NAME'] = f'{re.sub(r" - retry \d+$", "", base) or "Clip"} - retry'
            if f not in clips.locked(GD(game)):
                clips.change(GD(game), {'lock': f, 'on': True})
                print(f'  {f} is locked now (kept for good: your retries never replace it; unlock it on its card)')
        except Exception:
            pass
        ld = int(env['LEADIN_FIELDS'])
        print(f'  jumping in {float(sec):.0f} s into your clip (VI field {fld}): your session is replayed fast to there'
              + (f', the last {round(ld / clips.FIELDS)} s with a countdown' if ld else '') + ', then the controls are yours')
    elif clipstate:
        import clips
        sp = os.path.join(clips.clip_dir(GD(game)), os.path.basename(clipstate))
        if not clips.NAME.match(re.sub(r'\.j\d+$', '', os.path.basename(clipstate)[:-6]) + '.mp4') or not sp.endswith('.state') or not os.path.exists(sp):
            print(f'  no memory {clipstate}'); return 1
        env['STATE_LOAD'] = sp + ':1'
        try:
            mp4 = re.sub(r'(\.j\d+)?\.state$', '.mp4', os.path.basename(sp))
            base = clips.meta(GD(game))['names'].get(mp4, '') or clips.auto_label(mp4)
            base = re.sub(r' - retry \d+$', '', base) or 'Clip'
            env['CLIP_RETRY_NAME'] = f'{base} - retry'
        except Exception:
            pass
        try:
            mp4 = re.sub(r'(\.j\d+)?\.state$', '.mp4', os.path.basename(sp))
            if mp4 not in clips.locked(GD(game)):
                clips.change(GD(game), {'lock': mp4, 'on': True})
                print(f'  {mp4} is locked now (kept for good: your retries never replace it; unlock it on its card)')
        except Exception:
            pass
        print('  jumping back in at the start of your clip (save states you make now go to your normal slots - the clip\'s own stays as it is)')
    elif state:

        import savestates
        sp = os.path.join(savestates.folder(game, GAMES), os.path.basename(state))
        if not savestates.NAME.match(os.path.basename(state)) or not os.path.exists(sp):
            print(f'  no save state {state}'); return 1
        env['STATE_LOAD'] = sp + ':1'
        print(f'  starting from the save state {os.path.basename(sp)}' + (' - the recording starts at that moment' if record else
              ' (keep your progress with a normal in-game save)'))
    try:
        import sentinel_settings
        rec = sentinel_settings.recommended(GD(game))
        if rec:
            own = {}
            try:
                import safefile
                own = safefile.read_json(os.path.join(GD(game), 'env.json'))
            except (OSError, ValueError):
                pass
            on = sentinel_settings.recommended_on(own, sentinel_settings.load_all(GAMES))
            print('  recommended settings ' + ('in use: ' + ', '.join(f'{k}={v}' for k, v in rec.items()) if on else
                  'OFF for this game ("Play with recommended settings" unticked; PLAY_RECOMMENDED=0)'))
    except Exception as e:
        print(f'  (recommended settings not read: {e})')
    if game_env(game):
        print('  game settings: ' + ', '.join(f'{k}={v}' for k, v in game_env(game).items()))
    logname = f'{game}_log.txt'



    if 'HDLEARN' not in env:
        env.update(answers_env(game))
    if record:
        rd = os.path.join(GD(game), 'recordings')
        os.makedirs(rd, exist_ok=True)
        n = 1
        while os.path.exists(os.path.join(rd, f'run{n}.rec')):
            n += 1
        env['REC'] = os.path.join(rd, f'run{n}.rec')
        logname = os.path.join('recordings', f'run{n}_log.txt')


        if env.get('RECORD_SHOTS', '1') != '0' and 'SHOTS_DIR' not in env:
            env['SHOTS_DIR'] = os.path.join(rd, f'run{n}_shots')
            os.makedirs(env['SHOTS_DIR'], exist_ok=True)
            env.setdefault('SHOTS_EVERY', '180')


        env.setdefault('GPUPROF', '1')
        print(f'  recording to {env["REC"]} - play from the start, press Esc to quit when done.')
        print('  Something looks or sounds wrong? Press F8 (or tap the controller\'s Back/View button) right then: '
              'the developer gets that moment marked, with a picture. A texture you want improved (grass, a wall)? Press F10 on it.')
    else:
        if auto_record_on(env):
            rd = os.path.join(GD(game), 'recordings')
            os.makedirs(rd, exist_ok=True)
            env['REC'] = os.path.join(rd, auto_next(rd) + '.rec')
            logname = os.path.join('recordings', os.path.basename(env['REC'])[:-4] + '_log.txt')

            env.setdefault('SOUND_LOG', env['REC'][:-4] + '_log_sounds.tsv')
            print(f'  this session is kept for the developer ({os.path.basename(env["REC"])[:-4]}; the last {AUTO_KEEP} sessions are '
                  f'kept - setting "Keep my last sessions for the developer")')
        if env.get('PLAY_SHOTS', '1') != '0' and 'SHOTS_DIR' not in env:
            import playshots
            env.update(playshots.session_env(game, GAMES))
    try:
        cf = cheat_codes_file(game)
        env.setdefault('USER_CODES', os.path.join(GD(game), 'codes.txt'))
        if cf and 'CODES_FILE' not in env:
            env['CODES_FILE'] = cf
            env.setdefault('CHEATS_ON', os.path.join(GD(game), 'cheats_on.txt'))
        env.setdefault('USER_CODES', os.path.join(GD(game), 'codes.txt'))
    except Exception as e:
        print(f'  (cheats skipped: {e})')
    try:
        gid = str(json.load(open(os.path.join(GD(game), 'game.json'), encoding='utf-8')).get('id', '')).strip()
        if gid:
            env.setdefault('GUIDES_DIR', os.path.join(PROG, 'guides', re.sub(r'[^\w.-]', '_', gid)[:80]))
    except Exception as e:
        print(f'  (guides skipped: {e})')
    try:
        import playshots
        md = [playshots.folder(game, GAMES)] + ([env['SHOTS_DIR']] if env.get('SHOTS_DIR', '').endswith('_new') else [])
        env.setdefault('MEMORIES_DIRS', ';'.join(md))
    except Exception as e:
        print(f'  (Memories folders skipped: {e})')
    try:
        import n64tex
        for k, v in n64tex.play_env(GD(game)).items():
            env.setdefault(k, v)
    except Exception as e:
        print(f'  (N64 texture pack learning skipped: {e})')
    if 'TEXMARK_DIR' not in env:
        env['TEXMARK_DIR'] = texmark_dir(game, os.path.basename(env['REC'])[:-4] if record else 'play')
    log = os.path.join(GD(game), logname)


    if 'PROFILE' not in env:
        env['PROFILE'] = os.path.splitext(log)[0] + '.prof'
    try:
        import sentinel_cards
        b = sentinel_cards.backup(GAMES, PROG, game, 'auto', only_if_changed=True)
        if b:
            print(f'  memory card backed up: Save backups\\{game}\\{b}')
    except Exception as e:
        print(f'  (memory card backup skipped: {e})')
    gpu_lines = []
    try:
        gpu_lines = gpu_guard(game, env, log)
        for line in gpu_lines:
            print(line)
    except Exception as e:
        print(f'  (graphics start check skipped: {e})')
    print(f'  starting {os.path.basename(j["exe"])} (log: {log})')
    t0 = time.time()
    with open(log, 'w') as f:
        for line in gpu_lines:
            f.write('[sentinel] ' + line.strip() + '\n')
        f.flush()
        playing = os.path.join(GAMES, '.playing')
        try:
            open(playing, 'w').write(f'{os.getpid()} {game}\n')
        except OSError:
            pass
        try:
            rc = subprocess.call([j['exe']] + j['args'], cwd=j['cwd'], stdout=f, stderr=subprocess.STDOUT, env=env)
        finally:
            try:
                os.remove(playing)
            except OSError:
                pass
    print(f'  game ended (exit {rc}).')
    gpu_start_end(game, rc)
    if env.get('N64TEX_MAP'):
        try:
            import n64tex, hdtex
            n64tex.after_play(game, GD(game), hdtex.game_id(game))
        except Exception as e:
            print(f'  (N64 HD textures not updated: {e})')
    full_fields = {}
    if not record and env.get('SHOTS_FORMAT') == 'jpg':
        try:
            import playshots
            n = playshots.collect(game, GAMES, wide=env.get('WIDESCREEN', '') not in ('', '0'),
                                  ask=bool(env.get('REC')) and env.get('CLIP_WHEN', '') in ('', 'ask'))
            if n:
                print(f'  {n} play snapshot(s) saved for the game card (newest {playshots.KEEP} kept, locked ones always)')
                full_fields = dict(playshots.LAST_FIELDS)
        except Exception as e:
            print(f'  (play snapshots skipped: {e})')
    after_run(game, log, env.get('PROFILE'), j['exe'], rc, time.time() - t0, 'record' if record else 'play')
    try:
        import clips
        clips.render_requests(game, GD(game), j, env)
    except Exception as e:
        print(f'  (clips not made: {e})')
    if full_fields and env.get('REC') and env.get('CLIP_WHEN', '') in ('', 'ask'):



        try:
            import playshots
            n, mins = playshots.ask_later(game, env['REC'], full_fields, GAMES)
            print(f'  your {n} snapshot(s) wait for your answer too - Sentinel asks which to keep', flush=True)
            print(f'[shotask] {game} {n} {mins}', flush=True)
        except Exception as e:
            print(f'  (the snapshots question was skipped: {e})')
    elif full_fields and env.get('REC'):
        try:
            import playshots

            print(f'  drawing {len(full_fields)} snapshot(s) again at full size (a hidden replay of the session - this can take as long as you played)', flush=True)
            playshots.fullsize(game, env['REC'], j, launch_env(game), GAMES, fields=full_fields)
        except Exception as e:
            print(f'  (full-size snapshots skipped: {e})')
    if not record and env.get('REC'):
        try:
            try:
                import clips
                keep_for_clips = clips.referenced_sessions(GD(game))
            except Exception:
                keep_for_clips = set()
            gone = auto_prune(os.path.dirname(env['REC']), protect=keep_for_clips)
            if gone:
                print(f'  older kept sessions removed: {", ".join(gone)}')
        except OSError as e:
            print(f'  (older kept sessions not removed: {e})')
    return rc





AUTO_KEEP = 3
AUTO_CAP = 3 * 1024 ** 3
AUTO_NAME = re.compile(r'^(auto\d+)\.rec$')


def auto_record_on(env):
    ""
    return env.get('AUTO_RECORD', '1') != '0' and 'REC' not in env and 'REPLAY' not in env


def auto_next(rd):
    ""
    ns = [int(m.group(1)[4:]) for f in os.listdir(rd) for m in [AUTO_NAME.match(f)] if m]
    return f'auto{max(ns, default=0) + 1}'


def auto_files(rd, base):
    ""
    return [f for f in os.listdir(rd) if f == base + '.rec' or f.startswith(base + '.rec.') or f.startswith(base + '_log')]


def auto_prune(rd, keep=AUTO_KEEP, cap=AUTO_CAP, protect=()):
    ""


    bases = sorted((m.group(1) for f in os.listdir(rd) for m in [AUTO_NAME.match(f)] if m),
                   key=lambda b: int(b[4:]), reverse=True)
    size = lambda b: sum(os.path.getsize(os.path.join(rd, f)) for f in auto_files(rd, b))
    kept, total, gone = [], 0, []
    for b in bases:
        s = size(b)
        if not kept or (not gone and len(kept) < keep and total + s <= cap):
            kept.append(b); total += s
        elif b in protect:
            continue
        else:
            for f in auto_files(rd, b):
                os.remove(os.path.join(rd, f))
            gone.append(b)
    return gone


def texmark_dir(game, what, now=None):
    ""

    return os.path.join(GD(game), 'texmarks', time.strftime('%Y%m%d_%H%M%S', time.localtime(now)) + '_' + what)


def add_playtime(game, secs, kind, now=None):
    ""
    p = os.path.join(GD(game), 'playtime.json')
    try:
        j = json.load(open(p, encoding='utf-8'))
        j = j if isinstance(j, dict) else {}
    except (OSError, ValueError):
        j = {}
    if kind in ('play', 'record') and secs >= 5:
        j['total_secs'] = int(j.get('total_secs', 0)) + int(secs)
        j['sessions'] = int(j.get('sessions', 0)) + 1
        j['last'] = time.strftime('%Y-%m-%d %H:%M', time.localtime(now))
        json.dump(j, open(p, 'w', encoding='utf-8'), indent=1)
    return j


def after_run(game, log, prof, exe, rc, secs, kind):
    ""
    try:
        add_playtime(game, secs, kind)
    except Exception as e:
        print(f'  (play time not saved: {e})')
    try:
        import runreport
        runreport.report(game, log, prof, exe, rc, secs, kind)
        print(f'  run report for the developer: {os.path.join(PROG, "support", "last_run.txt")}')
    except Exception as e:
        print(f'  (run report failed: {e})')
    try:
        import featrecord
        note = featrecord.after_session(game, log, PROG)
        if note:
            print(f'  {note}')
    except Exception as e:
        print(f'  (engine features not recorded: {e})')


BENCH_DEFAULT = {"variants": [{"name": "your settings", "env": {}},
                                {"name": "vertex helpers off", "env": {"VTXTHREADS": "0"}}], "rounds": 2}


def bench_variants(game):
    ""

    got = None
    for p in (os.path.join(GD(game), 'bench.json'), os.path.join(ENGINE, 'config', 'bench.json')):
        try:
            b = json.load(open(p, encoding='utf-8'))
            if b.get('variants'):
                got = got or (b, p)
        except (OSError, ValueError):
            pass
    if not got:
        return BENCH_DEFAULT
    b, p = got




    if p != os.path.join(ENGINE, 'config', 'bench.json'):
        try:
            names = {v.get('name') for v in b['variants']}
            extra = [v for v in json.load(open(os.path.join(ENGINE, 'config', 'bench.json'), encoding='utf-8')).get('variants', [])
                     if v.get('always') and v.get('name') not in names]
            if extra:
                b = dict(b, variants=list(b['variants']) + extra)
        except (OSError, ValueError):
            pass
    return b


def bench_vs_lines(variants, best, rec):
    ""

    idx, out = {v.get('name'): i for i, v in enumerate(variants)}, []
    for i, v in enumerate(variants):
        j = idx.get(v.get('vs'))
        if j is not None and j != 0 and j != i and best.get(i) and best.get(j):
            d = (best[j] - best[i]) / best[j] * 100 if rec else (best[i] - best[j]) / best[j] * 100
            out.append(f'-> "{v["name"]}" is {abs(d):.0f} % {"faster" if d > 0 else "slower"} than "{variants[j]["name"]}"'
                       + (' (within noise)' if abs(d) < 3 else ''))
    return out


def gameplay_start(log_text):
    ""


    import re as _re
    rows = []
    for l in log_text.splitlines():
        m = _re.match(r'\[perf\] ([\d.]+) s: ([\d.]+) fps, ([\d.]+) VI/s .*?\| ([\d.]+) prims', l)
        if m:
            rows.append((float(m.group(1)), float(m.group(3)), float(m.group(4))))
    if len(rows) < 3:
        return 0
    med = sorted(r[2] for r in rows)[len(rows) // 2]
    t = 0.0
    for secs, vi, prims in rows:
        if med > 0 and prims >= 0.5 * med:
            return int(t)
        t += secs * vi / 60.0
    return 0


def bench_window(text, start_s):
    ""
    import re as _re
    t, fr, wall = 0.0, 0.0, 0.0
    for l in text.splitlines():
        m = _re.match(r'\[perf\] ([\d.]+) s: ([\d.]+) fps, ([\d.]+) VI/s', l)
        if m:
            secs, fps, vi = float(m.group(1)), float(m.group(2)), float(m.group(3))
            if t >= start_s:
                fr += fps * secs; wall += secs
            t += secs * vi / 60.0
    return fr / wall if wall > 0 else 0.0


def bench_marks(log_text, limit=8):
    ""


    import re as _re
    auto = dict(_re.findall(r'^\[mark\] (\d+): AUTOMATIC - ((?:slowdown|sound crackled).*)$', log_text, _re.M))
    out, last = [], -10 ** 9
    for n, f, kind in _re.findall(r'^\[mark\] (\d+) at VI field (\d+) \(\d+:\d\d into the run\)(?: - ([a-z ]+))?', log_text, _re.M):
        f = int(f)
        if (n in auto or kind.strip() == 'slowdown') and f - last >= 1200 and len(out) < limit:
            out.append((int(n), f, auto.get(n, 'your slowdown mark').split(' | ')[0])); last = f
    return out


def bench_mark_windows(marks, before=600, after=300):
    ""

    return ','.join(f'{max(1, f - before)}:{f + after}' for _, f, _ in marks)


def bench_replay_windows(game, rec, limit=8, longest=7200):
    ""




    import clips
    gd = GD(game)
    try:
        m = clips.meta(gd)
        lk = clips.locked(gd)
    except Exception:
        return []
    def same(a, b):
        try:
            return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
        except (TypeError, ValueError):
            return False
    have = {c['file'] for c in clips.list_clips(gd)}
    cand = [(f, s_) for f, s_ in m['src'].items() if f in have and isinstance(s_, dict) and same(s_.get('rec', ''), rec)
            and isinstance(s_.get('from'), (int, float)) and isinstance(s_.get('to'), (int, float)) and s_['to'] > s_['from']]
    favs = m.get('favs') or []
    cand.sort(key=lambda x: (0 if x[0] in favs else 1 if x[0] in lk else 2, -int(x[1]['from'])))
    out = []
    for f, s_ in cand:
        a, b = int(s_['from']), int(min(s_['to'], s_['from'] + longest))
        if any(a < y and x < b for _, x, y in out):
            continue
        name = m['names'].get(f) or clips.auto_label(f) or f[:-4]
        out.append((name, a, b))
        if len(out) >= limit:
            break
    return out


def bench_recordings(game):
    ""
    rd = os.path.join(GD(game), 'recordings')
    if not os.path.isdir(rd):
        return []

    recs = [os.path.join(rd, f) for f in os.listdir(rd) if f.startswith(('run', 'auto')) and f.endswith('.rec')]



    recs = [r for r in recs if os.path.getsize(r) > 0 and bench_fingerprinted(r)]
    return sorted(recs, key=os.path.getmtime, reverse=True)


def replay_check(games_):
    ""


    import replaycheck
    if os.environ.get('SENTINEL_REPLAYCHECK', '1') == '0':
        return 0
    def run_one(game, rec, log):
        j = json.load(open(os.path.join(GD(game), 'launch.json'), encoding='utf-8'))
        env = dict(launch_env(game), HIDDENWINDOW='1', REPLAYCHECK='1')
        env['REPLAY_SECONDS'] = str(replaycheck.SECONDS)
        bench_run(j, rec, env, log, timeout=max(600, replaycheck.SECONDS * 6), keep_other_build=True)
        return open(log, encoding='utf-8', errors='replace').read()
    gl = [g for g in games_ if g and os.path.exists(os.path.join(GD(g), 'launch.json')) and bench_recordings(g)]
    if not gl:
        print('[replaycheck] no kept sessions to replay yet (every Play keeps one)', flush=True)
        return 0
    print(f'[replaycheck] replaying the newest {replaycheck.SESSIONS} session(s) of {len(gl)} game(s) on their new build '
          f'(the first {replaycheck.SECONDS} s of each)', flush=True)
    res = replaycheck.check(gl, PROG, bench_recordings, run_one, os.path.join(PROG, 'support', 'replaycheck_logs'))
    bad = [f'{g}/{n}' for g, rs in res.items() for n, v, _ in rs if v in ('EARLIER', 'FAILED')]
    print(f'[replaycheck] done: {sum(len(r) for r in res.values())} session(s); '
          + (f'{len(bad)} to look at: {", ".join(bad)}' if bad else 'every one matched at least as far as before')
          + f' - report for the developer: {os.path.join(PROG, "support", "replaycheck.txt")}', flush=True)
    return 1 if bad else 0


def bench_fingerprinted(rec):
    ""



    try:
        with open(rec, 'rb') as f:
            return f.read(7) != b'NFREC2\n'
    except OSError:
        return False


def stop_requested():
    ""
    f = os.environ.get('SENTINEL_STOP_FILE')
    return bool(f) and os.path.exists(f)


def note_game_pid(pid):
    ""
    f = os.environ.get('SENTINEL_STOP_FILE')
    if f:
        try:
            with open(f + '.pids', 'a') as o:
                o.write(f'{pid}\n')
        except OSError:
            pass


def bench_run(j, rec, env, log, timeout=1800, keep_other_build=False):
    ""

    import re as _re




    env = dict(env, VOLUME='0', VSYNC='0', PROFILE=os.path.splitext(log)[0] + '.prof')
    if rec:
        import clips as _cl; env.update(_cl.session_settings(rec))
        env['REPLAY'] = rec
        env.setdefault('REPLAY_SECONDS', '300')
    else:
        env = {k: v for k, v in env.items() if k not in ('REPLAY', 'REPLAY_SECONDS', 'REC', 'BENCH_FIELDS')}
    t0 = time.time()
    out = {'result': 'FAILED', 'wall': 0.0, 'frames': 0, 'fps': 0.0, 'build_ok': True, 'stalls': 0, 'stall_ms': 0, 'worst': 0}
    import threading
    if stop_requested():
        print('[bench] stopped by the player - no further game is started', flush=True)
        raise SystemExit(3)
    with open(log, 'w', encoding='utf-8', errors='replace') as f:
        p = subprocess.Popen([j['exe']] + j['args'], cwd=j['cwd'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env=env, text=True, errors='replace')
        note_game_pid(p.pid)
        def _watch_stop():
            while p.poll() is None:
                if stop_requested():
                    try: p.kill()
                    except Exception: pass
                    return
                time.sleep(0.5)
        threading.Thread(target=_watch_stop, daemon=True).start()


        timed_out = []
        def _stop():
            timed_out.append(1)
            try: p.kill()
            except Exception: pass
        dog = threading.Timer(timeout, _stop); dog.daemon = True; dog.start()
        try:
            for line in p.stdout:
                f.write(line); f.flush()
                if 'recorded by a DIFFERENT build' in line or 'old NFREC2 recording' in line:
                    out['build_ok'] = False
                    if not keep_other_build:
                        p.terminate()
            p.wait(timeout=60)
        except Exception:
            p.kill()
        finally:
            dog.cancel()
        if stop_requested():
            print('[bench] stopped by the player', flush=True)
            raise SystemExit(3)
        if timed_out:
            f.write(f'\n[bench] TIMEOUT: stopped after {timeout} s\n')
    out['wall'] = time.time() - t0
    text = open(log, encoding='utf-8', errors='replace').read()
    out.update(bench_parse(text))
    if not rec:
        import scanrun





        hits = [(pat, fmt, _re.search(pat, text, _re.M)) for pat, fmt in scanrun.CRASH]
        hits = [(pat, fmt.format(*[x[:120] for x in m.groups()])) for pat, fmt, m in hits if m]
        hard = [w for pat, w in hits if pat not in BENCH_SOFT]
        soft = [w for pat, w in hits if pat in BENCH_SOFT]
        why = (f'the game ended with exit code {p.returncode}' if p.returncode else 'it did not end in time and was stopped' if timed_out
               else hard[0] if hard else 'it drew no pictures' if out['frames'] <= 0 else '')
        out['result'] = 'FAILED' if why else 'LIVE'
        if why:
            out['why'] = why
        elif soft:
            out['note'] = soft[0]
    out['fps'] = out['frames'] / out['wall'] if out['wall'] > 0 else 0.0
    return out


def bench_learn(game, j, log):
    ""



    try:
        import featrecord
        featrecord.after_session(game, log, PROG)
    except Exception:
        pass
    try:
        import funcrecord
        prof, syms = os.path.splitext(log)[0] + '.prof', j['exe'] + '.syms'
        if os.path.exists(prof) and os.path.exists(syms):
            funcrecord.record(game, [(prof, syms)], store=os.path.join(PROG, 'support', 'engine_functions_pc.json'))
    except Exception:
        pass


BENCH_REBUILT_MIN = 20


def bench_parse(text):
    ""
    import re as _re
    out = {'result': 'FAILED'}
    if '[replay] END of recording' in text:
        out['result'] = 'END'
    elif '[replay] DIVERGED' in text:
        out['result'] = 'DIVERGED'
    elif '[bench] TIMEOUT' in text:
        out['result'] = 'TIMEOUT'
    m = _re.search(r'\[render\] frames=(\d+)', text)
    out['frames'] = int(m.group(1)) if m else 0

    st = [int(x) for x in _re.findall(r'^\[slow\] frame \d+: present (\d+) ms', text, _re.M)]
    out['stalls'], out['stall_ms'], out['worst'] = len(st), sum(st), max(st, default=0)
    m = _re.search(r'\[gl\] driver calls: (\d+) per frame', text)
    out['glcalls'] = int(m.group(1)) if m else 0

    m = _re.search(r'\[smooth\] session: \d+ frames, frame ([\d.]+) ms median, ([\d.]+) ms 99%, jitter ([\d.]+) ms', text)
    out['p99'], out['jitter'] = (float(m.group(2)), float(m.group(3))) if m else (0.0, 0.0)
    m = _re.search(r'\[gpuprof\] session: \d+ measured frames, average ([\d.]+) ms per frame', text)
    out['gpu_ms'] = float(m.group(1)) if m else 0.0






    m = _re.search(r'\[(?:vk|gl)\] vertex cache: \d+ primitives drawn from it, \d+ decoded into it \(([\d.]+) %', text)
    out['vc_pct'] = float(m.group(1)) if m else None
    m = _re.search(r'\[markbench\] session: \d+ frames \| per frame ms: GX primitives ([\d.]+)', text)
    out['gx_ms'] = float(m.group(1)) if m else 0.0
    out['rebuilt'] = sum(int(x) for x in _re.findall(r'(\d+) compiled again (?:from their descriptions|\()', text))
    out['marks'] = {int(k): (float(fps), rest) for k, fps, rest in
                    _re.findall(r'^\[markbench\] (\d+): VI fields \d+\.\.\d+: \d+ frames in [\d.]+ s = ([\d.]+) frames/s \| (.*)$', text, _re.M)}
    return out







BENCH_GAIN_MIN = 3.0


BENCH_SOFT = (r'\[gx\] (DESYNC.*)', r'\[gx\] GPU ABORT: (.*)')


def bench_summary(res, rec):
    ""
    good = ('END',) if rec else ('LIVE',)
    out = []
    for i in sorted(res):
        ok = [r for r in res[i] if r['result'] in good]
        out.append({'best': (min((r['wall'] for r in ok), default=0.0) if rec else max((r['fps'] for r in ok), default=0.0)),
                    'stalls': min((r['stalls'] for r in ok), default=0), 'p99': min((r.get('p99', 0) for r in ok), default=0),
                    'ok': bool(ok)})
    return out


def bench_gain(s0, s1, rec):
    ""
    if not (s0['ok'] and s1['ok'] and s0['best'] > 0 and s1['best'] > 0):
        return None
    return (s0['best'] - s1['best']) / s0['best'] * 100 if rec else (s1['best'] - s0['best']) / s0['best'] * 100


def bench_candidates(variants, summ, rec):
    ""
    s0, c = summ[0], []
    for i in range(1, len(variants)):
        g = bench_gain(s0, summ[i], rec)
        if g is None or g < BENCH_GAIN_MIN:
            continue
        if summ[i]['stalls'] > s0['stalls'] + 1:
            continue
        if s0['p99'] > 0 and summ[i]['p99'] > s0['p99'] * 1.15:
            continue
        c.append((g, i))
    return [i for g, i in sorted(c, reverse=True)]


def bench_combo(variants, cands):
    ""
    if not cands:
        return None
    ren = variants[cands[0]].get('env', {}).get('RENDERER')
    same = [i for i in cands if variants[i].get('env', {}).get('RENDERER') == ren]
    env = {}
    for i in same:
        for k, v in variants[i].get('env', {}).items():
            if k in env and env[k] != v:
                return None
            env[k] = v
    if len(same) < 2 or any(variants[i].get('env', {}) == env for i in range(len(variants))):
        return None
    return {'name': 'combined: ' + ' + '.join(variants[i]['name'] for i in same)[:60], 'env': env, 'combo': True}






BENCH_METHOD = 2


def bench_pick_record(game, variants, summ, rec, span_s):
    ""
    import safefile
    cands = bench_candidates(variants, summ, rec)
    pick = {'at': time.strftime('%Y-%m-%d %H:%M'), 'recording': os.path.basename(rec) if rec else '',
            'measured_s': span_s, 'answer': '', 'method': BENCH_METHOD}
    if cands:
        i = cands[0]
        pick.update(name=variants[i]['name'], env=dict(variants[i].get('env', {})),
                    gain=round(bench_gain(summ[0], summ[i], rec), 1))
    else:
        pick['none'] = ('no clean run with your settings' if not summ[0]['ok'] else
                        'your settings are already the fastest (no row was 3 % faster without more stutter)')
    safefile.write_json(os.path.join(GD(game), 'bench_pick.json'), pick)
    return pick


def speedtest(game):
    ""




    j = json.load(open(os.path.join(GD(game), 'launch.json'), encoding='utf-8'))
    bd = os.path.join(GD(game), 'bench')
    os.makedirs(bd, exist_ok=True)
    base = dict(os.environ, **engine_files(game), **game_env(game))
    base.setdefault('GPUPROF', '1')
    rec = None
    for r in bench_recordings(game):
        probe = bench_run(j, r, dict(base, RUN_SECONDS='3'), os.path.join(bd, 'probe_log.txt'), timeout=120)
        if probe['build_ok']:
            rec = r; break
        print(f'  {os.path.basename(r)}: made by an older build, skipped')
    live_dir = None
    if not rec:





        import scanrun, tempfile
        live_secs = int(os.environ.get('BENCH_LIVE_SECONDS') or 45)
        live_dir = tempfile.mkdtemp(prefix='sentinel_bench_')
        base.update(PAD_SCRIPT=scanrun.pad_script(live_secs * 3), TURBO='3', RUN_SECONDS=str(live_secs), AUTOSAVE='0',
                    MEMCARD_A=os.path.join(live_dir, 'card.raw'))
        print(f'  no recording made with this build yet: the game runs BY ITSELF for {live_secs} s per setting (fast-forward, '
              'a fixed button pattern, a blank temporary memory card - your saves are not touched). For exact numbers '
              'from your own play: play the game once, then run the speed test again.')

    try:
        start_s = gameplay_start(open(os.path.splitext(rec)[0] + '_log.txt', encoding='utf-8', errors='replace').read()) if rec else 0
    except OSError:
        start_s = 0
    span = int(os.environ.get('REPLAY_SECONDS', '300')) if 'REPLAY_SECONDS' in os.environ else 300
    if rec:
        base['REPLAY_SECONDS'] = str(start_s + span)


    marks = []
    try:
        marks = [m for m in bench_marks(open(os.path.splitext(rec)[0] + '_log.txt', encoding='utf-8', errors='replace').read())
                 if m[1] / 60 + 5 <= 900] if rec else []
    except OSError:
        pass


    reps = [r for r in bench_replay_windows(game, rec, limit=16 - len(marks)) if r[2] / 60 <= 900] if rec and 'BENCH_FIELDS' not in os.environ else []
    if (marks or reps) and 'BENCH_FIELDS' not in os.environ:
        base['BENCH_FIELDS'] = ','.join(x for x in (bench_mark_windows(marks), ','.join(f'{a}:{b}' for _, a, b in reps)) if x)
        far = max([m[1] + 300 for m in marks] + [b for _, _, b in reps])
        base['REPLAY_SECONDS'] = str(max(start_s + span, int(far / 60) + 2))
    if marks and 'BENCH_FIELDS' in base:
        print(f'  {len(marks)} slow moment(s) of this session are measured by themselves: '
              + ', '.join(f'#{n} at {f // 3600}:{f // 60 % 60:02d}' for n, f, _ in marks))
    if reps:
        print(f'  {len(reps)} of your instant replays from this session are measured by themselves: '
              + ', '.join(f'"{n}" ({a // 3600}:{a // 60 % 60:02d}, {(b - a) / 59.94:.0f} s)' for n, a, b in reps))
    if start_s:
        print(f'  menus / loading skipped: play starts at {start_s // 60}:{start_s % 60:02d} of the session; measuring {span // 60} min from there')
    b = bench_variants(game)
    variants = b['variants']
    rounds = max(1, int(os.environ.get('BENCH_ROUNDS') or b.get('rounds', 2)))
    if rec:
        print(f'  speed test: {os.path.basename(rec)} replayed as fast as this PC can, {len(variants)} setting(s) x {rounds} '
              f'round(s) - the window fast-forwards, sound is muted')
    else:
        print(f'  speed test: the game by itself, {len(variants)} setting(s) x {rounds} round(s) - the window fast-forwards, sound is muted')
    res = {i: [] for i in range(len(variants))}
    t_all = time.time()
    for rnd in range(rounds):
        for i, v in enumerate(variants):
            log = os.path.join(bd, f'v{i}_r{rnd + 1}_log.txt')
            if live_dir:
                try: os.remove(os.path.join(live_dir, 'card.raw'))
                except OSError: pass
            r = bench_run(j, rec, dict(base, **{k: str(x) for k, x in v.get('env', {}).items()}), log,
                          timeout=1800 if rec else int(base['RUN_SECONDS']) + 180)
            try:
                r['play_fps'] = bench_window(open(log, encoding='utf-8', errors='replace').read(), start_s)
            except OSError:
                r['play_fps'] = 0.0
            if rnd == 0 and r.get('rebuilt', 0) >= BENCH_REBUILT_MIN:



                print(f'    {v["name"]:28s} round {rnd + 1}: compiled {r["rebuilt"]} shader(s) again ({r["stalls"]} stall(s), worst '
                      f'{r["worst"]} ms) - measured again with them built')
                cold = r
                r = bench_run(j, rec, dict(base, **{k: str(x) for k, x in v.get('env', {}).items()}), log,
                              timeout=1800 if rec else int(base['RUN_SECONDS']) + 180)
                try:
                    r['play_fps'] = bench_window(open(log, encoding='utf-8', errors='replace').read(), start_s)
                except OSError:
                    r['play_fps'] = 0.0
                r['cold'] = {'rebuilt': cold['rebuilt'], 'stalls': cold['stalls'], 'worst': cold['worst'], 'fps': cold['fps']}
            res[i].append(r)
            bench_learn(game, j, log)
            print(f'    {v["name"]:28s} round {rnd + 1}: {r["wall"]:6.1f} s, {r["fps"]:6.1f} frames/s, {r["stalls"]} stall(s) '
                  f'(worst {r["worst"]} ms)  ({r["result"]})')
        if rnd == 0 and time.time() - t_all > 600 and rounds > 1:
            print('    (the first round took over 10 minutes: one round only)')
            break

    combo = bench_combo(variants, bench_candidates(variants, bench_summary(res, rec), rec))
    if combo:
        print(f'  "{combo["name"]}" were each faster: measuring them together too')
        variants = variants + [combo]; ci = len(variants) - 1; res[ci] = []
        for rnd in range(rounds):
            log = os.path.join(bd, f'v{ci}_r{rnd + 1}_log.txt')
            if live_dir:
                try: os.remove(os.path.join(live_dir, 'card.raw'))
                except OSError: pass
            r = bench_run(j, rec, dict(base, **{k: str(x) for k, x in combo['env'].items()}), log,
                          timeout=1800 if rec else int(base['RUN_SECONDS']) + 180)
            res[ci].append(r)
            print(f'    {combo["name"]:28s} round {rnd + 1}: {r["wall"]:6.1f} s, {r["fps"]:6.1f} frames/s ({r["result"]})')
    try:
        pk = bench_pick_record(game, variants, bench_summary(res, rec), rec, span if rec else int(base['RUN_SECONDS']))
        print('  fastest on this PC: ' + (f'"{pk["name"]}", {pk["gain"]:.0f} % faster than your settings - the Library offers to use it'
                                          if pk.get('name') else pk['none']))
    except Exception as e:
        print(f'  (fastest-settings offer not written: {e})')
    lines = [f'=== Speed test: {game}, {time.strftime("%Y-%m-%d %H:%M:%S")} ===',
             (f'recording: {os.path.basename(rec)} ({os.path.getsize(rec)} bytes)' if rec else
              f'NO RECORDING of this build: the game ran BY ITSELF {base["RUN_SECONDS"]} s per setting (fast-forward x{base["TURBO"]}, fixed button '
              'pattern, blank temporary memory card) - a rough comparison; LIVE = it ran to the end and drew pictures') + '; your settings: '
             + (', '.join(f'{k}={v}' for k, v in game_env(game).items()) or 'all defaults'),
             f'{"setting":28s} {"time s":>8s} {"frames/s":>9s} {"stalls":>7s} {"worst ms":>9s} {"GL calls/f":>10s} {"99% ms":>7s} {"jitter":>7s} {"GPU ms":>7s} {"play fps":>8s} {"GX ms":>6s} {"cached":>6s}  runs (END = replay matched the recording)']
    good = ('END',) if rec else ('LIVE',)
    best = {}
    for i, v in enumerate(variants):
        ok = [r for r in res[i] if r['result'] in good]
        t = min((r['wall'] for r in ok), default=0.0)
        fps = max((r['fps'] for r in ok), default=0.0)
        best[i] = t if rec else fps
        stl = min((r['stalls'] for r in ok), default=0)
        wst = min((r['worst'] for r in ok), default=0)
        glc = min((r.get('glcalls', 0) for r in ok), default=0)
        p99 = min((r.get('p99', 0) for r in ok), default=0); jit = min((r.get('jitter', 0) for r in ok), default=0)
        gms = min((r.get('gpu_ms', 0) for r in ok), default=0)
        pfps = max((r.get('play_fps', 0) for r in ok), default=0)
        gx = min((r.get('gx_ms', 0) for r in ok), default=0)
        vcp = [r['vc_pct'] for r in ok if r.get('vc_pct') is not None]
        vcs = f'{max(vcp):5.1f}%' if vcp else '     -'
        lines.append(f'{v["name"]:28s} {t:8.1f} {fps:9.1f} {stl:7d} {wst:9d} {glc:10d} {p99:7.1f} {jit:7.2f} {gms:7.2f} {pfps:8.1f} {gx:6.2f} {vcs:>6s}  ' + ' '.join(r['result'] for r in res[i]) +
                     (f'  env {v["env"]}' if v.get('env') else ''))
    if best.get(0):
        for i, v in enumerate(variants[1:], 1):
            if best.get(i):
                d = (best[i] - best[0]) / best[i] * 100 if rec else (best[0] - best[i]) / best[i] * 100
                lines.append(f'-> your settings are {abs(d):.0f} % {"faster" if d > 0 else "slower"} than "{v["name"]}"'
                             + (' (within noise)' if abs(d) < 3 else ''))
        lines += bench_vs_lines(variants, best, rec)
    else:
        whys = sorted({r['why'] for r in res[0] if r.get('why')})
        lines.append('-> no clean run with your settings: ' + ('the replay did not match the recording' if rec else
                     'the game did not run to the end by itself (' + ('; '.join(whys)[:300] if whys else 'crash / stop: see last_run.txt') + ')') + ' (tell the developer)')
    for i, v in enumerate(variants):
        for r in res[i]:
            if r.get('cold'):
                c = r['cold']
                lines.append(f'FIRST RUN of "{v["name"]}" compiled {c["rebuilt"]} shader(s) again (the engine or the graphics driver '
                             f'changed since they were saved): {c["fps"]:.1f} frames/s, {c["stalls"]} stall(s), worst {c["worst"]} ms - '
                             'the row above is the run after, with them built (a player has it from the second session on)')
    notes = sorted({r['note'] for i in res for r in res[i] if r.get('note')})
    if notes:
        lines.append('NOTE (measured all the same - the game went on): ' + '; '.join(n[:200] for n in notes)[:500] + ' (tell the developer)')
    if marks:
        lines.append('SLOW MOMENTS (10 s before to 5 s after each mark; frames per second there, per setting):')
        for k, (n, f, why) in enumerate(marks, 1):
            lines.append(f'  mark #{n} at {f // 3600}:{f // 60 % 60:02d} - {why}')
            fps0 = 0.0
            for i, v in enumerate(variants):
                got = [r['marks'][k] for r in res[i] if r['result'] == 'END' and k in r.get('marks', {})]
                if not got:
                    lines.append(f'    {v["name"]:28s} not measured (the replay did not reach it)'); continue
                fps, words = max(got)
                if i == 0:
                    fps0 = fps
                d = f'  ({(fps0 - fps) / fps * 100:+.0f} % for your settings)' if i and fps > 0 and fps0 > 0 else ''
                lines.append(f'    {v["name"]:28s} {fps:7.1f} frames/s{d} | {words}')
    if reps:
        lines.append('YOUR INSTANT REPLAYS (the play you kept, each by itself; frames per second there, per setting):')
        for k, (nm, a_, b_) in enumerate(reps, len(marks) + 1):
            lines.append(f'  "{nm}" at {a_ // 3600}:{a_ // 60 % 60:02d}, {(b_ - a_) / 59.94:.0f} s')
            fps0 = 0.0
            for i, v in enumerate(variants):
                got = [r['marks'][k] for r in res[i] if r['result'] == 'END' and k in r.get('marks', {})]
                if not got:
                    lines.append(f'    {v["name"]:28s} not measured (the replay did not reach it)'); continue
                fps, words = max(got)
                if i == 0:
                    fps0 = fps
                d = f'  ({(fps0 - fps) / fps * 100:+.0f} % for your settings)' if i and fps > 0 and fps0 > 0 else ''
                lines.append(f'    {v["name"]:28s} {fps:7.1f} frames/s{d} | {words}')
    text = '\n'.join(lines) + '\n'
    print(text)
    cd = os.path.join(PROG, 'support')
    os.makedirs(cd, exist_ok=True)
    open(os.path.join(cd, 'bench.txt'), 'w', encoding='utf-8').write(text)
    with open(os.path.join(cd, 'bench_history.txt'), 'a', encoding='utf-8') as h:
        h.write(text + '\n')
    try:
        import runreport
        log0 = os.path.join(bd, 'v0_r1_log.txt')
        runreport.report(game, log0, os.path.splitext(log0)[0] + '.prof', j['exe'], 0 if best.get(0) else 1,
                         res[0][0]['wall'], 'speedtest',
                         recording=f'{os.path.basename(rec)} ({os.path.getsize(rec)} bytes)' if rec else 'none of this build (the game ran by itself)')
        print(f'  speed report for the developer: {os.path.join(cd, "bench.txt")} and last_run.txt')
    except Exception as e:
        print(f'  (report failed: {e})')
    if live_dir:
        import shutil
        shutil.rmtree(live_dir, ignore_errors=True)
    return 0 if best.get(0) else 1



def shaders_info(game):
    ""
    try:
        return json.load(open(os.path.join(GD(game), 'shaders.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _prep_run(j, env, log, timeout):
    ""
    import re as _re
    import threading
    with open(log, 'w', encoding='utf-8', errors='replace') as f:
        p = subprocess.Popen([j['exe']] + j['args'], cwd=j['cwd'], stdout=f, stderr=subprocess.STDOUT, env=env)
        dog = threading.Timer(timeout, lambda: p.poll() is None and p.kill()); dog.daemon = True; dog.start()
        try:
            p.wait()
        finally:
            dog.cancel()
            if p.poll() is None:
                p.kill()
            import procguard
            if not procguard.ensure_ended(p):
                print(f'  [prepare] WARNING: the hidden game (process {p.pid}) did not end - close it in Task Manager or '
                      'restart the PC before building it again', flush=True)
    text = open(log, encoding='utf-8', errors='replace').read()
    m = _re.findall(r'\[(?:gl|vk)\] per-effect shaders: (\d+) effects', text)
    s = _re.search(r'\[(?:gl\] shader cache: (\d+) per-effect programs|vk\] shader cache: (\d+) per-effect shaders) from earlier sessions', text)
    return (int(m[-1]) if m else -1), (int(s.group(1) or s.group(2)) if s else (0 if m else -1)), text


def state_runs(game, n):
    ""

    import savestates
    d = savestates.folder(game, GAMES)
    try:
        names = [f for f in os.listdir(d) if savestates.NAME.match(f) and f != 'undo.state']
    except OSError:
        return []
    paths = sorted(((f, os.path.join(d, f)) for f in names), key=lambda x: os.path.getmtime(x[1]), reverse=True)
    return paths[:n]


def state_pad_script(secs, load_s=2):
    ""

    f, end, steps = (load_s + 10) * 60, int((load_s + secs) * 60), []
    while f < end:
        steps += [f'{f}:A', f'{f + 6}:', f'{f + 20}:SU', f'{f + 60}:SR', f'{f + 80}:']
        f += 90
    return ','.join(steps)


def attract_script():
    ""


    return ','.join(f'{f}:A,{f + 6}:' for f in range(8 * 60, 30 * 60, 120))


def seed_shaders(game):
    ""


    sys.path.insert(0, TOOLS)
    import shaderlist
    try:
        did = str(json.load(open(os.path.join(GD(game), 'game.json'), encoding='utf-8')).get('id', ''))
    except (OSError, ValueError, AttributeError):
        did = ''
    n = shaderlist.seed(game, engine_files(game)['SHADER_CACHE'], did)
    if n:
        print(f'  shaders: {n} graphics effects come from the list shipped with Sentinel - no shader run needed, '
              'they are built for this PC\'s graphics card now', flush=True)
    return n


def refresh_shaders(game, limit=180, popen=None, clock=time.time, seeded=0):
    ""





    import re as _re
    lj = os.path.join(GD(game), 'launch.json')
    cache = engine_files(game)['SHADER_CACHE']
    if not os.path.exists(lj) or not any(os.path.exists(x) and os.path.getsize(x) > 16 for x in (cache, cache + '.vk')):
        return 0
    j = json.load(open(lj, encoding='utf-8'))
    pd = os.path.join(GD(game), 'prepare'); os.makedirs(pd, exist_ok=True)
    env = launch_env(game)
    for k in ('REC', 'REPLAY', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE'):
        env.pop(k, None)
    env.update(HIDDENWINDOW='1', VOLUME='0', SPEC_MAINWARM_MS='200', RUN_SECONDS=str(limit))
    log = os.path.join(pd, 'refresh_log.txt')
    t0, n = clock(), -1
    with open(log, 'w', encoding='utf-8', errors='replace') as f:
        p = (popen or subprocess.Popen)([j['exe']] + j['args'], cwd=j['cwd'], stdout=f, stderr=subprocess.STDOUT, env=env)
        try:
            while p.poll() is None and clock() - t0 < limit + 30:
                time.sleep(0.5)
                if n < 0:
                    m = _re.search(r'\[(?:gl|vk)\] shader cache: .*?(\d+) compiled again', open(log, encoding='utf-8', errors='replace').read())
                    if m:
                        n = int(m.group(1))
                        if seeded and n == 0:
                            n = seeded
                        elif n == 0:
                            break
                        print(f'  shaders: {n} graphics effect(s) must be built {"for this PC" if seeded else "again for the new engine"} - doing it now, '
                              f'hidden, so the first start is not slow (at most {limit // 60} min)', flush=True)
                    elif clock() - t0 > 40:
                        break
                elif seeded and clock() - t0 > 3 and int(clock() - t0 + 0.5) % 2 == 0:
                    import shaderlist
                    if max(shaderlist.built(cache), shaderlist.built(cache + '.vk')) >= seeded:
                        break
        finally:
            if p.poll() is None:
                p.kill()
            import procguard
            procguard.ensure_ended(p)
    if n > 0:
        print(f'  shaders: {n} graphics effect(s) {"built" if seeded else "built again"} in {clock() - t0:.0f} s - the first start uses them', flush=True)
    return n


def prepare_shaders(game, budget=900, auto=False):
    ""







    import re as _re
    import shutil
    import tempfile
    lj = os.path.join(GD(game), 'launch.json')
    if not os.path.exists(lj):
        print(f'  {game}: not built yet'); return 1
    cache = engine_files(game)['SHADER_CACHE']
    if auto and any(os.path.exists(x) and os.path.getsize(x) > 16 for x in (cache, cache + '.vk')):
        print('  shaders: this game already has a shader cache (kept across rebuilds) - nothing to prepare'); return 0
    j = json.load(open(lj, encoding='utf-8'))
    pd = os.path.join(GD(game), 'prepare')
    os.makedirs(pd, exist_ok=True)
    base = launch_env(game)
    for k in ('REC', 'REPLAY', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE'):
        base.pop(k, None)



    base.update(HIDDENWINDOW='1', VOLUME='0', SPEC_MAINWARM_MS='200')
    base['HDLEARN'] = os.path.join(GD(game), 'hdauto', 'answers')
    t0, before, after, runs = time.time(), -1, -1, []
    print(f'[prepare] {game}: the game runs hidden (sound off) to build its graphics effects ahead of play - '
          f'at most {budget // 60} min, you can keep using the PC')
    recs = bench_recordings(game)[:3]
    for i, r in enumerate(recs, 1):
        left = budget - (time.time() - t0)
        if left < 30:
            break
        import clips as _cl; env = dict(base, **_cl.session_settings(r), REPLAY=r)
        n1, n0, text = _prep_run(j, env, os.path.join(pd, f'replay{i}_log.txt'), left)
        how = 'to its end' if '[replay] END of recording' in text else \
              'until it went its own way (older build)' if '[replay] DIVERGED' in text else 'stopped (time limit)'
        if before < 0 and n0 >= 0:
            before = n0
        if n1 >= 0:
            after = n1
        runs.append(f'{os.path.basename(r)} replayed {how}')
        print(f'[prepare] {i}/{len(recs) + (0 if recs else 1)} {os.path.basename(r)}: replayed {how}; effects known now: {max(n1, 0)}', flush=True)



    try:
        prev = json.load(open(os.path.join(GD(game), 'shaders.json'), encoding='utf-8')).get('states', {})
    except (OSError, ValueError, AttributeError):
        prev = {}
    states_done = {}
    for name, sp in state_runs(game, 2 if auto else 4):
        mt = int(os.path.getmtime(sp))
        if prev.get(name) == mt:
            states_done[name] = mt; continue
        left = budget - (time.time() - t0)
        if left < 90:
            break
        secs = int(min(75, left - 20))
        d = tempfile.mkdtemp(prefix='sentinel_prep_')
        cp = os.path.join(d, name)
        shutil.copyfile(sp, cp)
        env = dict(base, STATE_LOAD=cp + ':2', PAD_SCRIPT=state_pad_script(secs), RUN_SECONDS=str(secs + 2),
                   MEMCARD_A=os.path.join(d, 'state_card.raw'))
        n1, n0, text = _prep_run(j, env, os.path.join(pd, f'state_{name[:-6]}_log.txt'), secs + 120)
        shutil.rmtree(d, ignore_errors=True)
        loaded = bool(_re.search(r'^\[state\] .*\bloaded\b', text, _re.M)) and 'could not load the state' not in text
        if before < 0 and n0 >= 0:
            before = n0
        if n1 >= 0:
            after = max(after, n1)
        if loaded:
            states_done[name] = mt
        runs.append(f'save state {name[:-6]} ({secs} s from the load)' if loaded else f'save state {name[:-6]}: did not load (older engine?)')
        print(f'[prepare] save state {name[:-6]}: {"played " + str(secs) + " s from it" if loaded else "did not load"}; effects known now: {max(n1, 0)}', flush=True)
    left = int(budget - (time.time() - t0))
    if not recs or (after >= 0 and after - max(before, 0) < 5 and left > 60):
        secs = max(30, min(180, left - 20))
        import scanrun
        d = tempfile.mkdtemp(prefix='sentinel_prep_')
        env = dict(base, PAD_SCRIPT=scanrun.pad_script(secs * 3), TURBO='3', RUN_SECONDS=str(secs),
                   MEMCARD_A=os.path.join(d, 'card.raw'))
        n1, n0, text = _prep_run(j, env, os.path.join(pd, 'menus_log.txt'), secs + 120)
        shutil.rmtree(d, ignore_errors=True)
        if before < 0 and n0 >= 0:
            before = n0
        if n1 >= 0:
            after = max(after, n1)
        runs.append(f'menus and attract mode by itself ({secs} s, fast-forwarded)')
        print(f'[prepare] menus and attract mode ({secs} s): effects known now: {max(n1, 0)}', flush=True)
    left = int(budget - (time.time() - t0))
    if left > 90:
        secs = max(30, min(240, left - 30))
        import scanrun
        d = tempfile.mkdtemp(prefix='sentinel_prep_')
        env = dict(base, PAD_SCRIPT=attract_script(), TURBO='3', RUN_SECONDS=str(secs), MEMCARD_A=os.path.join(d, 'card.raw'))
        n1, n0, text = _prep_run(j, env, os.path.join(pd, 'attract_log.txt'), secs + 120)
        shutil.rmtree(d, ignore_errors=True)
        if before < 0 and n0 >= 0:
            before = n0
        if n1 >= 0:
            after = max(after, n1)
        runs.append(f'the game\'s own demos, hands off at the title ({secs} s, fast-forwarded)')
        print(f'[prepare] the game\'s own demos ({secs} s): effects known now: {max(n1, 0)}', flush=True)
    secs = time.time() - t0
    if after < 0:
        print(f'[prepare] {game}: the game did not report its effects (per-effect shaders off, or it failed to start) - '
              f'see {pd}'); return 1
    if after == 0:
        print(f'[prepare] {game}: no graphics effects seen - the game stopped or got stuck before drawing anything '
              f'(its logs: {pd}; tell the developer)'); return 1
    info = {'effects': after, 'before': max(before, 0), 'new': after - max(before, 0), 'secs': round(secs),
            'when': time.strftime('%Y-%m-%d %H:%M'), 'runs': runs, 'states': states_done}
    try:
        json.dump(info, open(os.path.join(GD(game), 'shaders.json'), 'w', encoding='utf-8'), indent=1)
    except OSError:
        pass
    print(f'[prepare] done in {secs / 60:.1f} min: {after} graphics effects ready ({info["new"]} new) - each boot builds '
          f'and draws them during the logos, so they do not stutter the first time they appear')
    return 0


def once_each(names):
    ""

    return [g for k, g in enumerate(names) if g.lower() not in {x.lower() for x in names[:k]}]


def prepare_all(games_list=None):
    ""
    gl = games_list or [g for g, gd in libpaths.all_games(GAMES, PROG) if os.path.exists(os.path.join(gd, 'launch.json'))]
    gl = once_each(gl)
    bad = []
    for i, g in enumerate(gl, 1):
        print(f'[prepareall] {i}/{len(gl)} {g}', flush=True)
        try:
            if prepare_shaders(g, budget=600):
                bad.append(g)
        except Exception as e:
            print(f'  {g}: FAILED ({fail_why(e)})'); bad.append(g)
    print(f'[prepareall] done: {len(gl) - len(bad)} of {len(gl)} games prepared' + (f'; failed: {", ".join(bad)}' if bad else ''))
    return 1 if bad else 0


BENCH_MIN_FREE_GB = float(os.environ.get('BENCH_MIN_FREE_GB') or 5)


def low_drive(*paths):
    ""

    import tempfile
    for q in list(paths) + [PROG, tempfile.gettempdir()]:
        if q and libpaths.free_bytes(q) < BENCH_MIN_FREE_GB * 1e9:
            return libpaths.drive_of(q), libpaths.free_bytes(q) / 1e9
    return None


def free_note(*paths):
    ""


    import tempfile
    seen, out = set(), []
    for q in list(paths) + [PROG, tempfile.gettempdir()]:
        if not q:
            continue
        d = libpaths.drive_of(q)
        if d in seen:
            continue
        seen.add(d); out.append(f'{d} {libpaths.free_bytes(q) / 1e9:.1f} GB free')
    return ', '.join(out)


def fail_why(e, *paths):
    ""

    s = str(e)
    if isinstance(e, OSError):
        fn = getattr(e, 'filename', None)
        s += f' - at that moment: {free_note(fn, *paths)}' + (f'; file {fn}' if fn and str(fn) not in s else '')
        we = getattr(e, 'winerror', None)
        if we:
            s += f'; Windows error {we}'
    return s


def speedtest_all(games_list=None):
    ""




    gl = games_list or [g for g, gd in libpaths.all_games(GAMES, PROG) if os.path.exists(os.path.join(gd, 'launch.json'))]
    gl = once_each(gl)
    cd = os.path.join(PROG, 'support'); os.makedirs(cd, exist_ok=True)
    allp = os.path.join(cd, 'bench_all.txt')
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        except Exception:
            pass
    t0 = time.time(); done, none, bad = [], [], []
    stopped = ''
    with open(allp, 'w', encoding='utf-8') as out:
        out.write(f'=== Speed test, all games: {time.strftime("%Y-%m-%d %H:%M")} ({len(gl)} games) ===\n'
                  'A game with a recording made by THIS engine replays your own play (exact, END). A game without one runs BY '
                  'ITSELF (fast-forward, fixed buttons, blank temporary memory card: rough, LIVE).\n\n')
    for i, g in enumerate(gl, 1):
        if stop_requested():
            print('[speedtestall] stopped by the player', flush=True); stopped = 'stopped by the player'; break
        gdir = libpaths.game_dir(g, GAMES, PROG)
        print(f'[speedtestall] {i}/{len(gl)} {g}  ({free_note(gdir)})', flush=True)
        low = low_drive(gdir)
        if low:
            msg = (f'STOPPED before {g} ({i} of {len(gl)}): drive {low[0]} has only {low[1]:.1f} GB free (under {BENCH_MIN_FREE_GB:g} GB). '
                   'Nothing is wrong with the games that were measured. Free some room (Doctor > Clean up), then run it again.')
            print('[speedtestall] ' + msg, flush=True)
            with open(allp, 'a', encoding='utf-8') as out:
                out.write('=== ' + msg + ' ===\n')
            stopped = msg
            break
        bt = os.path.join(cd, 'bench.txt')
        before = os.path.getmtime(bt) if os.path.exists(bt) else 0
        try:
            os.environ['BENCH_ROUNDS'] = '1'; os.environ.setdefault('REPLAY_SECONDS', '180')
            rc = speedtest(g)
        except Exception as e:
            rc = 2; why = fail_why(e, gdir); print(f'  {g}: FAILED ({why})')
        else:
            why = ''
        with open(allp, 'a', encoding='utf-8') as out:
            if os.path.exists(bt) and os.path.getmtime(bt) > before:
                bt_text = open(bt, encoding='utf-8').read()
                out.write(bt_text + '\n'); done.append(g)
                if 'NO RECORDING of this build' in bt_text:
                    none.append(g)
                if rc:
                    bad.append(g)
            else:
                out.write(f'--- {g}: NOT TESTED - the speed test could not run this game at all' + (f': {why}' if why else ' (see sentinel_log.txt)') + '\n\n'); bad.append(g)
    with open(allp, 'a', encoding='utf-8') as out:
        out.write(f'=== done in {(time.time() - t0) / 60:.0f} min: {len(done)} of {len(gl)} games measured - {len(done) - len(none)} by '
                  f'replaying your own play (exact), {len(none)} by themselves (no recording of this engine: rough)'
                  + (f'; {len(bad)} WITHOUT A CLEAN RUN ({", ".join(bad)})' if bad else '')
                  + (f'. Ran by themselves: {", ".join(none)}' if none else '') + (' - STOPPED EARLY, a drive was nearly full' if stopped else '') + ' ===\n')
    print(f'[speedtestall] done: {len(done)} of {len(gl)} games measured ({len(done) - len(none)} replays of your play, {len(none)} by '
          f'themselves{", " + str(len(bad)) + " without a clean run" if bad else ""}) -> {allp}')
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        except Exception:
            pass
    return 0


def launch_legacy(kind):
    ""
    bat = os.path.join(PROG, 'Record Mission.bat' if kind == 'record' else 'Play NightFire.bat')
    t0 = time.time()
    rc = subprocess.call(['cmd', '/c', bat], cwd=PROG)
    if kind == 'record':
        rd = os.path.join(PROG, 'recordings')
        logs = sorted((os.path.join(rd, f) for f in os.listdir(rd) if f.endswith('_log.txt')), key=os.path.getmtime) if os.path.isdir(rd) else []
        log = logs[-1] if logs else os.path.join(PROG, 'nightfire_log.txt')
    else:
        log = os.path.join(PROG, 'nightfire_log.txt')
    prof = os.path.splitext(log)[0] + '.prof'
    print(f'  game ended (exit {rc}).')
    after_run('nightfire', log, prof, os.path.join(PROG, 'nightfire.exe'), rc, time.time() - t0, kind)
    return rc


def do_play(record=False, game=None, state=None, clipstate=None, jumpin=None):
    g = game or pick('Which game?', games())
    if not g:
        print('  No built games yet.' if not games() else ''); return 1
    return launch(g, record, state, clipstate, jumpin)


REPORT_CAP_MB = float(os.environ.get('REPORT_CAP_MB', '150') or 150)
REPORT_SKIP_DIRS = ('outbox', 'parts', 'vulkan_test')


def report_arc(path, base, prefix=''):
    ""



    return (prefix.rstrip('/') + '/' if prefix else '') + libpaths.rel_name(path, base)


def report_files(prog, game_dirs, import_dirs, cap_mb=None):
    ""


    cap = (REPORT_CAP_MB if cap_mb is None else cap_mb) * 2 ** 20
    small, recs, left = [], [], []
    for g, gd in game_dirs:
        for dp, dn, fs in os.walk(gd):
            dn[:] = [d for d in dn if d not in ('obj', 'src')]
            for f in fs:
                if f.endswith(('.json', '.txt', '.rec', '.cardA', '.cardB', '.log', '.prof', '.syms')):
                    full = os.path.join(dp, f)
                    (recs if f.endswith('.rec') else small).append((full, report_arc(full, gd, f'engine/games/{g}')))
    for d, pth in import_dirs:
        m = os.path.join(pth, 'manifest.txt')
        if os.path.exists(m):
            small.append((m, f'import/{d}/manifest.txt'))
    cl = os.path.join(prog, 'support')
    for dp, dn, fs in os.walk(cl) if os.path.isdir(cl) else []:
        if os.path.normcase(dp) == os.path.normcase(cl):
            dn[:] = [d for d in dn if d not in REPORT_SKIP_DIRS]
        for f in fs:
            full = os.path.join(dp, f)
            if f.lower().endswith(('.zip', '.7z')) or '.zip.part' in f.lower():
                left.append((report_arc(full, prog), os.path.getsize(full) / 2 ** 20, 'an archive'))
            else:
                small.append((full, report_arc(full, prog)))
    for f in ('nightfire_log.txt', 'nightfire_log.prof', 'nightfire.exe.syms', 'sentinel_log.txt'):
        if os.path.exists(os.path.join(prog, f)):
            small.append((os.path.join(prog, f), f))

    def size(x):
        try:
            return os.path.getsize(x[0])
        except OSError:
            return 0

    def mtime(x):
        try:
            return os.path.getmtime(x[0])
        except OSError:
            return 0
    take, used = [], 0
    for x in sorted(small, key=size) + sorted(recs, key=mtime, reverse=True):
        n = size(x)
        if n >= 64 << 20:
            left.append((x[1], n / 2 ** 20, 'over 64 MB'))
        elif used + n > cap:
            left.append((x[1], n / 2 ** 20, f'the report is full ({cap / 2 ** 20:.0f} MB)'))
        else:
            take.append(x); used += n
    return take, left


def do_report():
    ""
    rd = os.path.join(PROG, 'reports')
    os.makedirs(rd, exist_ok=True)
    z = os.path.join(rd, time.strftime('sentinel_report_%Y%m%d_%H%M.zip'))
    take, left = report_files(PROG, list(libpaths.all_games(GAMES, PROG)), list(imports()))
    part = z + '.part'
    try:
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
            sys.path.insert(0, TOOLS)
            import pathscrub
            for full, arc in take:
                try:
                    pathscrub.zip_add(zf, full, arc)
                except (OSError, ValueError) as e:
                    left.append((arc, 0, f'could not be read ({e.__class__.__name__})'))
            try:
                import doctor
                doc = '\n'.join(doctor.text(doctor.summary(PROG, ENGINE))) + '\n'
            except Exception as e:
                doc = f'doctor: {e}\n'
            zf.writestr('system.txt', pathscrub.scrub(f'{platform.platform()}\n{platform.processor()}\npython {sys.version}\n' + doc))
            zf.writestr('left_out.txt', ''.join(f'{n}  {mb:.1f} MB  {why}\n' for n, mb, why in left) or 'nothing was left out\n')
        os.replace(part, z)
    finally:
        if os.path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass
    print(f'  report: {z} ({os.path.getsize(z) / 2 ** 20:.1f} MB, {len(take)} files' + (f'; {len(left)} left out - listed in left_out.txt' if left else '') + ')'
          '\n  Tell the developer: "the Sentinel report is in Project Sentinel\\reports".')
    return 0


def do_doctor():
    item = pick('Doctor:', [('Self-test of the engine (setup check)', 'setup'), ('Make a report for the developer (logs, recordings, game info)', 'report'),
                            ('Summarise a game log', 'pclog')])
    if item == 'setup':
        return stream([PY, os.path.join(TOOLS, 'setup_sentinel.py'), 'install'])
    if item == 'report':
        return do_report()
    if item == 'pclog':
        g = pick('Which game?', games())
        if g:
            return stream([PY, os.path.join(TOOLS, 'pclog.py'), os.path.join(GD(g), f'{g}_log.txt')])
    return 0


def do_knowledge():
    k = os.path.join(ENGINE, 'knowledge')
    print(f'  The notes (The developer\'s methodology, lessons, bug registry, tool manuals) are in:\n  {k}')
    print('  Start with 00_START_HERE.md, 17_LESSONS_AND_SELF_IMPROVEMENT.md, 18_UNIFIED_PROGRAM_ROADMAP.md.')
    if IS_WIN and os.path.isdir(k):
        os.startfile(k)
    return 0


def menu():
    while True:
        print('\n================ Project Sentinel ================')
        print('  1  Import a disc (.iso)        5  List games')
        print('  2  Build a game                6  Doctor (self-test, report for the developer)')
        print('  3  Play a game                 7  Knowledge (notes)')
        print('  4  Test session for the developer    Q  Quit')
        c = ask('Choose: ').lower()
        if c == 'q':
            return
        {'1': do_import, '2': do_build, '3': do_play, '4': lambda: do_play(record=True),
         '5': lambda: print('\n'.join('  ' + l for l, _ in games()) or '  (no games built yet)'),
         '6': do_doctor, '7': do_knowledge}.get(c, lambda: None)()


class _Tee:
    ""
    def __init__(self, stream, path):
        self.s = stream
        try:
            self.f = open(path, 'a', encoding='utf-8', errors='replace')
            self.f.write(f'\n===== {time.strftime("%Y-%m-%d %H:%M:%S")} sentinel {" ".join(sys.argv[1:])}\n')
        except OSError:
            self.f = None
    def write(self, t):
        self.s.write(t)
        if self.f:
            self.f.write(t); self.f.flush()
        return len(t)
    def flush(self):
        self.s.flush()
    def isatty(self):
        return self.s.isatty()


def main():
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); return
    if os.environ.get('SENTINEL_NOLOG') != '1':
        sys.stdout = _Tee(sys.stdout, os.path.join(PROG, 'sentinel_log.txt'))
    a = sys.argv[1:]
    if not a:
        if not sys.stdin or not sys.stdin.isatty():
            print(__doc__)
            return
        try:
            return menu()
        except (Quit, KeyboardInterrupt):
            return
    cmd = a[0]
    if cmd == 'import' and len(a) > 1:
        sys.exit(do_import(a[1]))
    if cmd == 'repair' and len(a) > 1:
        sys.exit(do_repair(a[1], a[2] if len(a) > 2 else None))
    if cmd in ('build', 'rebuild-all') and '--fresh' in a[1:]:
        a = [x for x in a if x != '--fresh']
        os.environ['SENTINEL_CONVERT'] = 'always'
        print(f'  From scratch: the game is converted again from its disc files (SENTINEL_CONVERT={os.environ.get("SENTINEL_CONVERT")}).', flush=True)
    if cmd == 'build' and '--disc2' in a[1:-1]:
        i = a.index('--disc2'); os.environ['SENTINEL_DISC2'] = a[i + 1]; a = a[:i] + a[i + 2:]
    if cmd == 'build' and len(a) > 1:
        sys.exit(do_build(a[1]))
    if cmd == 'rebuild-all':
        nf = next((int(x[8:]) for x in a[1:] if x.startswith('--first=') and x[8:].isdigit()), 0)
        dirs = [x for x in a[1:] if not x.startswith('--first=')]
        rc = rebuild_all(dirs, first=nf)
        try:
            replay_check([game_of_import(d) for d in dirs])
        except Exception as e:
            print(f'[replaycheck] skipped: {e}', flush=True)
        sys.exit(rc)
    if cmd in ('play', 'record') and len(a) > 1:
        st = a[a.index('--state') + 1] if '--state' in a[:-1] else None
        cs = a[a.index('--clipstate') + 1] if '--clipstate' in a[:-1] else None
        ji = a[a.index('--jumpin') + 1] if '--jumpin' in a[:-1] else None


        mark = os.path.join(GAMES, f'.session_{a[1]}')
        try:
            open(mark, 'w').write(f'{os.getpid()} {a[1]}\n')
        except OSError:
            mark = None
        try:
            rc = do_play(cmd == 'record', a[1], st, cs, ji)
        finally:
            if mark:
                try:
                    os.remove(mark)
                except OSError:
                    pass
        sys.exit(rc)
    if cmd == 'replay-check':
        sys.exit(replay_check(a[1:] or [g for _, g in games()]))
    if cmd == 'collect-features':
        import featrecord
        sys.exit(featrecord.collect(PROG))
    if cmd == 'games':
        print('\n'.join(l for l, _ in games()))
        return
    if cmd == 'report':
        sys.exit(do_report())
    if cmd == 'speedtest' and len(a) > 1:
        sys.exit(speedtest(a[1]))
    if cmd == 'prepare' and len(a) > 1:
        sys.exit(prepare_shaders(a[1]))
    if cmd == 'speedtest-all':
        sys.exit(speedtest_all(a[1:] or None))
    if cmd == 'update-then-speedtest':
        sep = a.index('--') if '--' in a else len(a)
        dirs, gl = a[1:sep], a[sep + 1:]
        rc = 0
        if dirs:
            print(f'[update+speed] 1 of 2: updating {len(dirs)} out-of-date game(s)', flush=True)
            rc = rebuild_all(dirs) or 0
            try:
                replay_check([game_of_import(d) for d in dirs])
            except Exception as e:
                print(f'[replaycheck] skipped: {e}', flush=True)
            if rc:
                print('[update+speed] some games did not update - their Speed test uses the build they have', flush=True)
        else:
            print('[update+speed] 1 of 2: every game is up to date - nothing to update', flush=True)
        print(f'[update+speed] 2 of 2: Speed test of {len(gl) if gl else "every"} game(s)', flush=True)
        rc2 = speedtest_all(gl or None) or 0
        sys.exit(rc or rc2)
    if cmd == 'prepare-all':
        sys.exit(prepare_all(a[1:] or None))
    if cmd == 'hdimport' and len(a) > 1:
        import hdtex
        try:
            hdtex.import_pack(a[1], a[2] if len(a) > 2 else None)
        except RuntimeError as e:
            print(f'HD textures: {e}'); sys.exit(1)
        return
    if cmd == 'hdquality' and len(a) > 2:
        import hdtex
        try:
            r = hdtex.requality(a[1], a[2])
        except RuntimeError as e:
            print(f'HD texture quality: {e}'); sys.exit(1)
        sys.exit(1 if any(v.startswith('kept') for v in r.values()) and not any(v == 'done' for v in r.values()) else 0)
    if cmd == 'texlearn' and len(a) > 1:
        sys.path.insert(0, TOOLS)
        import texlearn
        texlearn.auto(a[1], force=True)
        return
    if cmd == 'hdauto' and len(a) > 1:
        sys.path.insert(0, TOOLS)
        import hdauto
        sys.exit(hdauto.main_args(['run', a[1]] + a[2:]))
    if cmd == 'send' and len(a) > 1:
        sys.path.insert(0, TOOLS)
        import sendsupport
        note = a[a.index('--note') + 1] if '--note' in a and a.index('--note') + 1 < len(a) else ''
        rest = [x for i, x in enumerate(a[2:], 2) if x != '--note' and a[i - 1] != '--note']
        sys.exit(0 if sendsupport.pack(a[1], rest[0] if rest else None, PROG, note=note) else 1)
    if cmd in ('legacy-play', 'legacy-record'):
        sys.exit(launch_legacy(cmd.split('-')[1]))
    if cmd == 'migrate-nightfire':
        import migrate_nightfire
        sys.exit(migrate_nightfire.migrate(PROG, os.path.join(os.path.dirname(os.path.abspath(PROG)), 'NightFireByHand'),
                                           '--dry-run' in a))
    if cmd == 'status':
        import runreport
        runreport.write_status(); print(os.path.join(PROG, 'support', 'status.txt'))
        return
    print(__doc__)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
