#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --no-exit-on-restart --no-window --port --program env: -"""
















import csv
import hashlib
import http.server
import json
import os
import platform
import re
import safefile
import secrets
import shutil
import struct
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse

TOOLS = os.path.dirname(os.path.abspath(__file__))





MODEL_FILE_RE = (r'^(model\.json|model\.bin|hd\.json|tex_[0-9a-f]{4,8}\.png|hd_[0-9a-f]{4,8}(_(?:ai|pack|mine|gfill|gpack|gai|gtry))?\.bin|'
                 r'moves\.json|move_\d{1,4}\.bin|flat\.json|snd_[a-z0-9_]{1,24}_\d{1,4}\.wav)$')

def _theme_ids():
    ""

    try:
        src = open(os.path.join(TOOLS, 'sentinel_ui.html'), encoding='utf-8').read()
        body = src[src.index('const THEMES = {'):]
        body = body[:body.index('\n};')]
        ids = tuple(re.findall(r'^  ([a-z]+): \{name:', body, re.M))
        return ids or ('original',)
    except (OSError, ValueError):
        return ('original',)


THEME_IDS = _theme_ids()
ENGINE = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
IS_WIN = platform.system() == 'Windows'
PY = sys.executable
if os.path.basename(PY).lower() == 'pythonw.exe' and os.path.exists(os.path.join(os.path.dirname(PY), 'python.exe')):
    PY = os.path.join(os.path.dirname(PY), 'python.exe')
A = sys.argv[1:]
if A and A[0] in ('-h', '--help'):
    print(__doc__); sys.exit(0)
if '--program' in A and (A.index('--program') + 1 >= len(A) or A[A.index('--program') + 1].startswith('--')):
    sys.stderr.write('sentinel_app.py: error: option --program needs a value (see sentinel_app.py --help)\n'); sys.exit(2)
PROG = os.path.abspath(A[A.index('--program') + 1]) if '--program' in A else os.path.dirname(ENGINE)
os.environ['SENTINEL_PROGRAM'] = PROG


def _engine_zip_sig():
    try:
        s = os.stat(os.path.join(PROG, 'engine.zip'))
        return (s.st_size, int(s.st_mtime))
    except OSError:
        return None


ENGINE_ZIP_AT_START = _engine_zip_sig()


def engine_waiting():
    ""
    now = _engine_zip_sig()
    return bool(now and now != ENGINE_ZIP_AT_START)


ENGINE_WAITING_MSG = ('an engine update arrived after Sentinel opened and is not installed yet: close Sentinel completely '
                      '(console window too) and open it again, then press Update (building now would use the old engine)')
GAMES = os.path.join(ENGINE, 'games')
os.environ['SENTINEL_PROG'] = PROG
IMPORT = os.path.join(PROG, 'import')
CACHE = os.path.join(PROG, 'cache')
SETTINGS = os.path.join(PROG, 'sentinel_settings.json')
LOG = os.path.join(PROG, 'sentinel_log.txt')
import libpaths
import playguard
import selfupdate


GALLERY_ART_BUSY = set()
GALLERY_ART_TRIED = set()


def gallery_art_soon(game, once=False):
    ""
    if game in GALLERY_ART_BUSY or (once and game in GALLERY_ART_TRIED):
        return
    GALLERY_ART_BUSY.add(game)
    if once:
        GALLERY_ART_TRIED.add(game)

    def go():
        try:
            import hdauto
            hdauto.art_list(game)
        except Exception as e:
            print(f'  (art from the disc: {e})')
        finally:
            GALLERY_ART_BUSY.discard(game)
    threading.Thread(target=go, daemon=True).start()

def dolphin_key(name):
    ""
    m = re.match(r'^tex1_(\d+)x(\d+)(?:_m)?_([0-9a-f]{16})(?:_([0-9a-f]{16}))?_(\d+)\.png$', name)
    if not m:
        return None
    return {'w': int(m.group(1)), 'h': int(m.group(2)), 'tex': int(m.group(3), 16), 'tlut': int(m.group(4) or '0', 16), 'fmt': int(m.group(5))}


def gallery_pack_keys(game):
    ""

    import hdtex
    out = set()
    for d in hdtex.mode_dirs(game, 'pack', GAMES):
        try:
            idx = open(os.path.join(d, 'hdtex.idx'), 'rb').read()
        except OSError:
            continue
        if idx[:8] != b'SHDIDX1\0':
            continue
        for i in range(struct.unpack('<I', idx[8:12])[0]):
            tex, _tl, ow, oh, fmt = struct.unpack('<QQHHB', idx[12 + 64 * i:12 + 64 * i + 21])
            out.add((tex, ow, oh, fmt))
    return out


def reader_fresh(mid, mj):
    ""




    if isinstance(mj, str):
        try:
            mj = json.load(open(mj, encoding='utf-8'))
        except (OSError, ValueError):
            return True
    if mid.startswith('hal_'):
        import haldat
        return 'lod' in mj and mj.get('rv', 0) >= haldat.RV and (not mid.endswith('.all') or 'swaps' in mj)
    if mid.startswith('eagl_'):
        import eaglmodel
        return mj.get('rv', 0) >= eaglmodel.RV
    if mid.startswith('hvs_'):
        import hunterjam
        return mj.get('rv', 0) >= hunterjam.RV
    if mid.startswith('nfsu_'):
        import nfsumodel
        return mj.get('rv', 0) >= nfsumodel.RV
    if mid.startswith('gma_'):
        import gmamodel
        return mj.get('rv', 0) >= gmamodel.RV
    if mid.startswith('j3d_'):
        import j3dmodel
        return mj.get('rv', 0) >= j3dmodel.RV
    if mid.startswith('edb_'):
        import edbmodel
        return mj.get('rv', 0) >= edbmodel.RV
    if mid.startswith('rl_'):
        import rlmodel
        return mj.get('rv', 0) >= rlmodel.RV
    if mid.startswith('nud_'):
        import nudmodel
        return mj.get('rv', 0) >= nudmodel.RV
    if mid.startswith('hsf_'):
        import hsfmodel
        return mj.get('rv', 0) >= hsfmodel.RV
    if mid.startswith('pkm_'):
        import pikminmod
        return mj.get('rv', 0) >= pikminmod.RV
    if mid.startswith('ttyd_'):
        import ttydmodel
        return mj.get('rv', 0) >= ttydmodel.RV
    if mid.startswith('sc2_'):
        import sc2model
        return mj.get('rv', 0) >= sc2model.RV
    return True


def dmodel_extract(files, mid, d):
    ""
    if mid.startswith('j3d_'):
        import j3dmodel
        j3dmodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('hal_'):
        import haldat
        haldat.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('hvs_'):
        import hunterjam
        hunterjam.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('eagl_'):
        import eaglmodel
        eaglmodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('gma_'):
        import gmamodel
        gmamodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('nfsu_'):
        import nfsumodel
        nfsumodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('edb_'):
        import edbmodel
        edbmodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('rl_'):
        import rlmodel
        rlmodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('nud_'):
        import nudmodel
        nudmodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('hsf_'):
        import hsfmodel
        hsfmodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('pkm_'):
        import pikminmod
        pikminmod.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('ttyd_'):
        import ttydmodel
        ttydmodel.extract(files, mid, d, log=lambda *a: None)
    elif mid.startswith('sc2_'):
        import sc2model
        sc2model.extract(files, mid, d, log=lambda *a: None)
    else:
        import discmodel
        discmodel.extract(files, mid, d, log=lambda *a: None)
    gallery_add_model_textures(d)
    import modelpack
    modelpack.pack(d)
    try:
        os.remove(os.path.join(d, 'thumb.png'))
    except OSError:
        pass


def gallery_add_model_textures(d):
    ""






    import hdauto
    work = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(d))), 'hdauto')
    orig = os.path.join(work, 'orig')
    if not os.path.isdir(orig):
        try:
            os.makedirs(orig, exist_ok=True)
            open(os.path.join(work, hdauto.SEEDED), 'w').write('the Gallery\'s model pictures only - the disc is read the first time the textures are\n')
        except OSError:
            return 0
    try:
        keys = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8')).get('tex_keys') or {}
    except (OSError, ValueError):
        return 0
    n = 0
    for tid, k in keys.items():
        try:
            nm, src = tex_dolphin_name(k), os.path.join(d, f'tex_{tid}.png')
        except (KeyError, TypeError):
            continue
        if os.path.isfile(src) and not os.path.exists(os.path.join(orig, nm)):
            try:
                shutil.copyfile(src, os.path.join(orig, nm)); n += 1
            except OSError:
                pass
    return n






DMODEL_PREP = {'lock': threading.Lock(), 'last': 0.0, 'games': set(), 'done': {}, 'busy': None, 'want': set(), 'total': {}}


def dmodel_refresh(game, files, mid, d):
    ""

    k = (game, mid)
    if k in DMODEL_PREP['want']:
        return
    DMODEL_PREP['want'].add(k)

    def run():
        try:
            with DMODEL_PREP['lock']:
                DMODEL_PREP['busy'] = k
                dmodel_extract_child(files, mid, d)
        except Exception as ex:
            log(f'disc model {game}/{mid}: read again: {type(ex).__name__}: {str(ex)[:120]}')
        finally:
            DMODEL_PREP['busy'] = None
            DMODEL_PREP['want'].discard(k)
    threading.Thread(target=run, daemon=True).start()


TRY_LAYER_SEEN = {}


def try_layer_fresh(game):
    ""



    import hdtex, hdpick
    src = os.path.join(GD(game), 'hdpick_try')
    try:
        newest = max((os.path.getmtime(os.path.join(src, f)) for f in os.listdir(src) if f.lower().endswith('.png')), default=0)
    except OSError:
        return
    if not newest or TRY_LAYER_SEEN.get(game) == newest:
        return
    TRY_LAYER_SEEN[game] = newest
    idx = os.path.join(GD(game), hdtex.LAYERS['try'], 'hdtex.idx')
    if os.path.isfile(idx) and os.path.getmtime(idx) >= newest:
        return
    n = hdpick.rebuild_try(game, log)
    log(f'gallery: {game} - the Second AI layer built from {n} retried picture(s) for the model viewer')


def quiet_startup():
    ""

    if not IS_WIN:
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags |= 0x00000080
    return si


def dmodel_extract_child(files, mid, d, timeout=900):
    ""





    code = 'import sys; sys.path.insert(0, sys.argv[1]); import clierr; import sentinel_app as A; A.dmodel_extract(sys.argv[2], sys.argv[3], sys.argv[4])'
    flags = (0x08000000 | 0x00004000) if IS_WIN else 0
    pre = None if IS_WIN else (lambda: os.nice(10))
    r = subprocess.run([sys.executable, '-c', code, os.path.dirname(os.path.abspath(__file__)), files, mid, d], capture_output=True, text=True,
                       timeout=timeout, creationflags=flags, preexec_fn=pre, stdin=subprocess.DEVNULL, startupinfo=quiet_startup())



    if r.returncode != 0:
        tail = [x for x in (r.stderr or '').strip().splitlines() if x.strip()]
        raise RuntimeError(tail[-1][:200] if tail else f'the reader stopped (exit {r.returncode})')


class DmodelWorker:
    ""



    CODE = ('import sys; sys.path.insert(0, sys.argv[1]); import clierr; import sentinel_app as A\n'
            'for line in sys.stdin:\n'
            '    f, m, d = line.rstrip("\\n").split("\\t")\n'
            '    try:\n'
            '        A.dmodel_extract(f, m, d); print("ok", flush=True)\n'
            '    except Exception as ex:\n'
            '        print("err " + type(ex).__name__ + ": " + str(ex).replace("\\n", " ")[:160], flush=True)\n')

    def __init__(self):
        self.p = None

    def start(self):
        flags = (0x08000000 | 0x00004000) if IS_WIN else 0
        pre = None if IS_WIN else (lambda: os.nice(10))
        self.p = subprocess.Popen([sys.executable, '-c', self.CODE, os.path.dirname(os.path.abspath(__file__))], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1, creationflags=flags,
                                  preexec_fn=pre, startupinfo=quiet_startup())

    def read(self, files, mid, d, timeout=900):
        if self.p is None or self.p.poll() is not None:
            self.start()
        import queue
        q = queue.Queue()
        self.p.stdin.write(f'{files}\t{mid}\t{d}\n'); self.p.stdin.flush()
        threading.Thread(target=lambda: q.put(self.p.stdout.readline()), daemon=True).start()
        try:
            line = q.get(timeout=timeout)
        except queue.Empty:
            self.stop(); raise RuntimeError(f'the reader took over {timeout} s')
        if not line:
            self.stop(); raise RuntimeError('the reader stopped')
        if not line.startswith('ok'):
            raise RuntimeError(line[4:].strip() or 'the reader failed')

    def stop(self):
        if self.p is not None:
            try:
                self.p.stdin.close(); self.p.wait(timeout=5)
            except Exception:
                try:
                    self.p.kill()
                except OSError:
                    pass
            self.p = None


def dmodel_prepare(game, files, ids):
    if game in DMODEL_PREP['games']:
        return False
    DMODEL_PREP['games'].add(game)

    def run():
        try:
            os.nice(10)
        except (AttributeError, OSError):
            pass
        n = 0
        W = DmodelWorker()
        todo = [m_ for m_ in ids if not m_.startswith('frame_') and not (reader_fresh(m_, os.path.join(GD(game), 'models', m_, 'model.json'))
                and os.path.isfile(os.path.join(GD(game), 'models', m_, 'model.json')))]
        DMODEL_PREP['total'][game] = len(todo)
        for mid in ids:
            if mid.startswith('frame_'):
                continue
            d = os.path.join(GD(game), 'models', mid)
            if reader_fresh(mid, os.path.join(d, 'model.json')) and os.path.isfile(os.path.join(d, 'model.json')):
                continue
            while (any(j.status == 'running' for j in JOBS.values()) or time.time() - DMODEL_PREP['last'] < 3):
                time.sleep(1)
            try:
                with DMODEL_PREP['lock']:
                    DMODEL_PREP['busy'] = (game, mid)
                    if load_settings().get('models_prepare_off'):
                        break
                    W.read(files, mid, d)
                n += 1; DMODEL_PREP['done'][game] = n
            except Exception as ex:
                log(f'model prepare {game}/{mid}: {type(ex).__name__}: {str(ex)[:120]}')
            finally:
                DMODEL_PREP['busy'] = None
            time.sleep(0.05)
        W.stop()
        log(f'model prepare {game}: {n} model(s) read ahead')
        DMODEL_PREP['total'].pop(game, None)
    threading.Thread(target=run, daemon=True).start()
    return True


def flag_texture(game, body):
    ""


    n = str((body or {}).get('n') or ''); model = str(body.get('model') or ''); tid = str(body.get('tid') or '')
    if not re.fullmatch(r'tex1_\d+x\d+_[0-9a-f]{16}(_[0-9a-f]{16})?_\d+\.png', n):
        return {'ok': False, 'error': 'not a texture name'}
    base = os.path.join(GD(game), 'texmarks', time.strftime('%Y%m%d') + '_viewer')
    os.makedirs(base, exist_ok=True)
    k = 1 + sum(1 for x in os.listdir(base) if x.startswith('mark') and x.endswith('_textures'))
    d = os.path.join(base, f'mark{k}_textures'); os.makedirs(d, exist_ok=True)
    w, h = re.match(r'tex1_(\d+)x(\d+)_', n).groups(); fmt = n[:-4].rsplit('_', 1)[1]
    with open(os.path.join(d, 'textures.txt'), 'w', encoding='utf-8') as f:
        f.write(f'# Sentinel "Flag this one" from the model viewer ({time.strftime("%Y-%m-%d %H:%M")}), model {model}\n'
                f'# <HD pack name> <w>x<h> fmt <f> <hd = an HD replacement was shown | -> <k>\n{n[:-4]} {w}x{h} fmt {fmt} - 0\n')
    src = os.path.join(GD(game), 'models', model, f'tex_{tid}.png') if re.fullmatch(r'[\w.\-]+', model) and re.fullmatch(r'[\w.\-]+', tid) else ''
    if src and os.path.isfile(src):
        shutil.copyfile(src, os.path.join(d, n))
    return {'ok': True, 'folder': f'texmarks/{os.path.basename(base)}/mark{k}_textures'}


def tex_dolphin_name(k):
    ""
    return (f"tex1_{k['w']}x{k['h']}_{k['tex']}_{k['tlut']}_{k['fmt']}.png" if k['fmt'] in (8, 9, 10)
            else f"tex1_{k['w']}x{k['h']}_{k['tex']}_{k['fmt']}.png")


def hd_stamp(dirs, extra=''):
    ""



    h = hashlib.sha1(extra.encode('utf-8', 'replace'))
    for d in dirs:
        try:
            st = os.stat(os.path.join(d, 'hdtex.idx'))
            h.update(f'|{d}|{st.st_mtime_ns}|{st.st_size}'.encode('utf-8', 'replace'))
        except OSError:
            pass
    return h.hexdigest()[:12]


def game_env_set(game, changes, reset=False, legacy=False):
    ""


    import sentinel_settings
    e = legacy_env() if legacy else game_env(game)
    if reset:
        e = {k: v for k, v in e.items() if k not in sentinel_settings.KEYS}
    e = sentinel_settings.apply(e, changes or {}, allow_default=not legacy)
    ov = [] if legacy else sentinel_settings.overrides_recommended(changes, sentinel_settings.recommended(GD(game)))
    if ov:
        e = sentinel_settings.with_rec_skip(e, ov)
    if legacy:
        write_legacy_env(e)
    else:
        safefile.write_json(os.path.join(GD(game), 'env.json'), e)



    with LOCK:
        for it in LIB['items']:
            if (legacy and it.get('legacy')) or (not legacy and it.get('game') == game):
                it['env'] = dict(e)
                it['eff'] = legacy_env() if legacy else eff_env(game)
                it['gx_thread'] = e.get('GX_THREAD', '1') != '0'
    threading.Thread(target=scan_library, daemon=True).start()
    return e


def gallery_hd_on(game, use):
    ""




    if use == 'orig' or eff_env(game).get('HDTEX', '') not in ('', '0'):
        return {}
    was = game_env(game).get('HDTEX', '')
    env = game_env_set(game, {'HDTEX': 'mine'})
    log(f'gallery: {game}: HD textures were off - switched to Your choices (a texture was chosen for the game)')
    return {'hd_on': 'mine', 'hd_was': was, 'env': env, 'eff': eff_env(game)}


DMODEL_TEXUSE = {}

GAME_HD_MODES = {'gfill': 'fill', 'gpack': 'pack', 'gai': 'ai'}


def dmodel_texuse(game):
    ""



    md = os.path.join(GD(game), 'models')
    try:
        ds = [x for x in os.listdir(md) if os.path.isfile(os.path.join(md, x, 'model.json'))]
    except OSError:
        return {'tex': {}, 'models': {}}
    sig = (len(ds), max((os.path.getmtime(os.path.join(md, x, 'model.json')) for x in ds), default=0))
    if DMODEL_TEXUSE.get(game, (None,))[0] == sig:
        return DMODEL_TEXUSE[game][1]
    tex, models = {}, {}
    for x in ds:
        try:
            keys = json.load(open(os.path.join(md, x, 'model.json'), encoding='utf-8')).get('tex_keys') or {}
        except (OSError, ValueError):
            continue
        names = {}
        for tid, k in keys.items():
            try:
                names.setdefault(tex_dolphin_name(k), []).append(tid)
            except (KeyError, TypeError):
                continue
        models[x] = sorted(names)
        for n, tids in names.items():
            tex.setdefault(n, []).append([x, tids])
    out = {'tex': tex, 'models': models}
    DMODEL_TEXUSE[game] = (sig, out)
    return out


DMODEL_SFX = {}


JAUDIO_T = {}


def jaudio_tables(files):
    ""
    if not files or not os.path.isdir(files):
        return []
    if files not in JAUDIO_T:
        try:
            import jaudiowaves
            JAUDIO_T[files] = jaudiowaves.tables(files)
        except Exception as e:
            log(f'soundboard: wave archives of {os.path.basename(files)} not read ({type(e).__name__}: {e})'); JAUDIO_T[files] = []
    return JAUDIO_T[files]


def dmodel_sfx(game, files):
    ""



    if files and os.path.isfile(os.path.join(files, 'root.olk')):
        import sc2model
        key = (files, int(os.path.getmtime(os.path.join(files, 'root.olk'))))
        if DMODEL_SFX.get(game, (None,))[0] == key:
            return DMODEL_SFX[game][1]
        try:
            R, T = sc2model.recordings(files), {k: t for k, (_p, t) in sc2model.sound_banks(files).items()}
        except (OSError, ValueError, KeyError) as e:
            log(f'soundboard {game}: {e}'); return {'groups': []}
        out = {'groups': [{'bank': b, 'name': T.get(b, b), 'kind': 'Fighters',
                           'sounds': [{'i': i, 'rate': r, 'ch': ch, 'secs': s, 'uses': []} for i, r, ch, s in L]} for b, L in R.items() if L]}
        DMODEL_SFX[game] = (key, out)
        return out
    jw = jaudio_tables(files)
    if jw:
        if DMODEL_SFX.get(game, (None,))[0] == ('jw', files, len(jw)):
            return DMODEL_SFX[game][1]
        kinds = {0: 'Music instruments', 1: 'Voices', 2: 'Effects', -1: 'Other'}; order = {'Effects': 0, 'Voices': 1, 'Music instruments': 2, 'Other': 3}
        groups = [{'bank': f'jw{k}', 'name': os.path.splitext(g['archive'])[0], 'kind': kinds[g['cls']],
                   'sounds': [{'i': w['n'], 'rate': w['rate'], 'ch': 1, 'secs': round(w['samples'] / w['rate'], 3), 'uses': []}
                              for w in g['waves'] if w['rate'] and w['size']]} for k, g in enumerate(jw) if g['path']]
        groups = [g for g in groups if g['sounds']]
        groups.sort(key=lambda g: (order[g['kind']], [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)', g['name'])]))
        out = {'groups': groups}
        DMODEL_SFX[game] = (('jw', files, len(jw)), out)
        return out
    if not files or not os.path.isdir(os.path.join(files, 'audio')):
        return {'groups': []}
    key = (files, int(os.path.getmtime(os.path.join(files, 'audio'))))
    if DMODEL_SFX.get(game, (None,))[0] == key:
        return DMODEL_SFX[game][1]
    import melsnd
    try:
        R = melsnd.recordings(files)
    except OSError:
        R = {}
    if not R:
        return {'groups': []}
    try:
        U = melsnd.sound_uses(files)
    except Exception as e:
        log(f'soundboard {game}: moves not read ({e})'); U = {}
    order = {'Fighters': 0, 'Announcer': 1, 'Common': 2, 'Stages': 3, 'Other': 4}
    groups = [{'bank': b, 'name': melsnd.BANK_NAMES.get(b, b), 'kind': melsnd.bank_kind(b),
               'sounds': [{'i': i, 'rate': r, 'ch': ch, 'secs': s, 'uses': U.get(f'{b}:{i}', [])} for i, r, ch, s in L]}
              for b, L in R.items() if L]
    groups.sort(key=lambda g: (order[g['kind']], g['name'].lower()))
    out = {'groups': groups}
    DMODEL_SFX[game] = (key, out)
    return out


def dmodel_export(game, mid, body):
    ""




    import array
    import modelexport
    fmt = str(body.get('fmt', ''))
    if fmt not in ('glb', 'stl', '3mf'):
        return {'error': 'format'}
    d = os.path.join(GD(game), 'models', mid)
    if not os.path.isfile(os.path.join(d, 'model.json')):
        return {'error': 'that model has not been read yet - open it first'}
    hide = [int(x) for x in (body.get('hide') or []) if isinstance(x, int) or str(x).isdigit()][:4000]
    pose = None
    mv, fr = body.get('move'), body.get('frame')
    if mv is not None and re.fullmatch(r'\d{1,4}', str(mv)) and isinstance(fr, int) and fr >= 0:
        mf = os.path.join(d, f'move_{int(mv)}.bin')
        if os.path.isfile(mf):
            j = (json.load(open(os.path.join(d, 'model.json'), encoding='utf-8')).get('skel') or {}).get('joints') or 0
            a = array.array('f', open(mf, 'rb').read())
            if sys.byteorder != 'little':
                a.byteswap()
            if j and len(a) % (j * 12) == 0 and fr < len(a) // (j * 12):
                o = fr * j * 12
                pose = [[[float(a[o + k * 12 + r * 4 + c]) for c in range(4)] for r in range(3)] for k in range(j)]
    paint = body.get('paint') if isinstance(body.get('paint'), list) and len(body['paint']) == 4 else None
    m = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
    name = re.sub(r'[^\w .()&+-]+', '', str(body.get('name') or m.get('name') or mid)).strip()[:80] or mid
    if pose is not None:
        name += f' - frame {fr}'
    out_d = os.path.join(PROG, 'Model exports', game); os.makedirs(out_d, exist_ok=True)
    out = os.path.join(out_d, f'{name}.{fmt}')
    try:
        rep = modelexport.export(d, fmt, out, hide, pose, float(body.get('mm') or 100), 24, bool(body.get('flip')), paint)
    except (ValueError, OSError) as e:
        return {'error': str(e)}
    rep['name'] = os.path.basename(out); rep['posed'] = pose is not None
    log(f'model export {game}/{mid} -> {out} ({rep.get("words") or rep.get("pieces")})')
    return rep


def dmodel_favs(game):
    ""
    try:
        v = json.load(open(os.path.join(GD(game), 'models', 'favorites.json'), encoding='utf-8'))
        return [str(x) for x in v if isinstance(x, str)][:2000]
    except (OSError, ValueError, TypeError):
        return []


def dmodel_meta(game):
    ""

    try:
        v = json.load(open(os.path.join(GD(game), 'models', 'meta.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return {str(k): e for k, e in list(v.items())[:5000] if isinstance(e, dict)} if isinstance(v, dict) else {}


def dmodel_meta_clean(body):
    ""
    one = lambda x, n: ' '.join(str(x or '').split())[:n]
    nick = one(body.get('nick'), 40)
    tags, seen = [], set()
    for t in body.get('tags') or []:
        t = one(t, 24).lstrip('#').strip()
        if t and t.lower() not in seen and len(tags) < 8:
            seen.add(t.lower()); tags.append(t)
    return {k: v for k, v in (('nick', nick), ('tags', tags)) if v}


DMODEL_LIST = {}
MOVIES = {}


def GD(game):
    ""
    return libpaths.game_dir(game, GAMES, PROG)
TOKEN = secrets.token_urlsafe(16)
LOCK = threading.Lock()
last_seen = time.time()
bye_at = 0.0
IDLE_LIMIT, BYE_GRACE = 15 * 60, 15
IDLE_HIDDEN = 12 * 3600
win_hidden = False


def should_exit(now, seen, bye, busy, hidden=False):
    ""




    if busy:
        return False
    if bye and seen <= bye and now - bye > BYE_GRACE:
        return True
    return now - seen > (IDLE_HIDDEN if hidden else IDLE_LIMIT)


SLEPT_AFTER = 60


def after_sleep(prev_tick, now, seen):
    ""




    return max(seen, now) if now - prev_tick > SLEPT_AFTER else seen


SONGS, SONG_LOCK, SONG_KEEP = {}, threading.Lock(), 4


def song_cache(key, n, gen):
    ""

    import hashlib
    with SONG_LOCK:
        e = SONGS.get(key)
        if e and e['n'] == n and os.path.exists(e['path']):
            close = getattr(gen, 'close', None)
            if close:
                close()
            e['used'] = time.time(); return e
        d = os.path.join(PROG, 'cache', 'songs'); os.makedirs(d, exist_ok=True)
        path = os.path.join(d, hashlib.sha1(key.encode('utf-8', 'replace')).hexdigest()[:20] + '.wav')
        e = {'path': path, 'n': n, 'have': 0, 'done': False, 'cv': threading.Condition(), 'used': time.time()}
        open(path, 'wb').close()
        SONGS[key] = e

        def work():
            try:
                with open(path, 'r+b') as f:
                    for chunk in gen:
                        f.write(chunk); f.flush()
                        with e['cv']:
                            e['have'] += len(chunk); e['cv'].notify_all()
            except Exception as x:
                log(f'song decode stopped: {x}')
            finally:
                with e['cv']:
                    e['done'] = True; e['cv'].notify_all()
        threading.Thread(target=work, daemon=True).start()
        for k in sorted(SONGS, key=lambda k: SONGS[k]['used'])[:-SONG_KEEP]:
            old = SONGS.pop(k)
            try:
                if old['done']:
                    os.remove(old['path'])
            except OSError:
                pass
        return e


def log(msg):
    try:
        import pathscrub
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + '[app] ' + pathscrub.scrub(str(msg)) + '\n')
    except OSError:
        pass


def gciso_path():
    for p in (os.path.join(PROG, 'gciso.exe' if IS_WIN else 'gciso'), os.path.join(ENGINE, 'build', 'gciso')):
        if os.path.exists(p):
            return p
    return None



def default_roms():
    ""
    for csvp in (os.path.join(PROG, 'survey', 'library.csv'),):
        if os.path.exists(csvp):
            paths = [r['path'] for r in csv.DictReader(open(csvp, encoding='utf-8', errors='replace'))]
            if paths:
                sep = '\\' if '\\' in paths[0] else '/'
                parts = [p.split(sep) for p in paths]
                common = []
                for seg in zip(*parts):
                    if all(s == seg[0] for s in seg):
                        common.append(seg[0])
                    else:
                        break
                return sep.join(common)
    return ''


def game_env(game):
    try:
        e = safefile.read_json(os.path.join(GD(game), 'env.json'))
        return {str(k): str(v) for k, v in e.items()} if isinstance(e, dict) else {}
    except (OSError, ValueError):
        return {}


ART_KINDS = ('cover', 'background', 'disc', 'title', 'cover3d', 'coverfull', 'logo', 'cart', 'back')


def art_path(gid, kind):
    ""

    gid = re.sub(r'[^A-Z0-9]', '', (gid or '').upper())
    if not gid or kind not in ART_KINDS:
        return None
    for ext in ('.png', '.jpg', '.jpeg'):
        p = os.path.join(PROG, 'Artwork', gid + ('' if kind == 'cover' else '_' + kind) + ext)
        if os.path.exists(p):
            return p
    p = os.path.join(CACHE, 'art', gid, kind + '.png')
    return p if os.path.exists(p) else None


ART_MINE_KINDS = ('cover', 'back', 'disc')


def art_mine(gid, kind):
    ""
    gid = re.sub(r'[^A-Z0-9]', '', (gid or '').upper())
    for ext in ('.png', '.jpg', '.jpeg'):
        p = os.path.join(PROG, 'Artwork', gid + ('' if kind == 'cover' else '_' + kind) + ext) if gid else ''
        if p and os.path.exists(p):
            return p
    return None


def art_info(gid):
    ""
    art = {k: int(os.path.getmtime(p)) for k in ART_KINDS for p in [art_path(gid, k)] if p}
    mine = [k for k in ART_KINDS if art_mine(gid, k)]
    try:
        meta = json.load(open(os.path.join(CACHE, 'art', re.sub(r'[^A-Z0-9]', '', (gid or '').upper()), 'meta.json'), encoding='utf-8'))
        meta = meta if isinstance(meta, dict) else {}
    except (OSError, ValueError):
        meta = {}
    gd_ = re.sub(r'[^A-Z0-9]', '', (gid or '').upper())
    dl = [k for k in ART_KINDS if gd_ and os.path.exists(os.path.join(CACHE, 'art', gd_, k + '.png'))]
    return {'art': art, 'meta': meta, 'accent': disc_accent(gid), 'artmine': mine, 'artdl': dl}


def art_lib_update(gid):
    ""

    info = art_info(gid)
    for x in LIB.get('items') or []:
        if re.sub(r'[^A-Z0-9]', '', str(x.get('id') or '').upper()) == gid:
            x.update(info)
    return info


def game_pics(game):
    ""
    try:
        import gamepics
        return gamepics.assigned(game, PROG, GAMES)
    except Exception:
        return {}


def disc_accent(gid):
    ""

    p, shape = art_path(gid, 'disc'), 'ring'
    if not p and (gid or '').upper().startswith('N64'):
        p, shape = art_path(gid, 'cart') or art_path(gid, 'cover'), 'rect'
    if not p:
        return None
    try:
        import discaccent
        d = os.path.join(CACHE, 'art', re.sub(r'[^A-Z0-9]', '', (gid or '').upper()))
        os.makedirs(d, exist_ok=True)
        return discaccent.for_game(p, os.path.join(d, 'accent.json'), shape)
    except Exception:
        return None










SHOW_DARK, SHOW_FLAT, SHOW_MAX, SHOW_NEWSCORES = 26, 12, 24, 60



SHOW_ALL, SHOW_ALL_NEWSCORES = 5000, 400
SHOWSC = {'d': None, 'dirty': False, 'lock': threading.Lock()}


def shot_score(p):
    ""
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return None
    try:
        im = Image.open(p)
        im.draft('L', (96, 72))
        st = ImageStat.Stat(im.convert('L').resize((32, 24)))
        return [round(st.mean[0], 1), round(st.stddev[0], 1)]
    except Exception:
        return [0, 0]


def shot_ok(sc):
    return sc is None or (sc[0] >= SHOW_DARK and sc[1] >= SHOW_FLAT)


def showcase_scores():
    if SHOWSC['d'] is None:
        try:
            d = json.load(open(os.path.join(CACHE, 'showcase_scores.json'), encoding='utf-8'))
            SHOWSC['d'] = d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            SHOWSC['d'] = {}
    return SHOWSC['d']


def showcase_save():
    if not SHOWSC['dirty']:
        return
    try:
        os.makedirs(CACHE, exist_ok=True)
        p = os.path.join(CACHE, 'showcase_scores.json')
        d = showcase_scores()
        if len(d) > 4000:
            for k in list(d)[:len(d) - 4000]:
                del d[k]
        json.dump(d, open(p + '.tmp', 'w', encoding='utf-8')); os.replace(p + '.tmp', p)
        SHOWSC['dirty'] = False
    except OSError:
        pass


def showcase(n=8, game='', art=True, rnd=None, every=False, newest=False):
    ""





    import random
    import playshots
    rnd = rnd or random
    n = SHOW_ALL if every else max(1, min(SHOW_MAX, int(n)))
    budget = SHOW_ALL_NEWSCORES if every else SHOW_NEWSCORES
    items = [x for x in LIB['items'] if x.get('id')]
    by_game = {x['game']: x for x in items if x.get('game')}
    buckets = []
    for name, _ in libpaths.all_games(GAMES, PROG):
        if game and name != game:
            continue
        try:
            ls = playshots.listing(name, GAMES)
        except (OSError, ValueError):
            ls = []
        it = by_game.get(name, {})
        b = [{'game': name, 'path': it.get('path', ''), 'id': it.get('id', ''), 'src': 'play', 'when': s['when'], 'wide': s['wide'], 'fav': bool(s.get('fav')),
              'file': os.path.join(playshots.folder(name, GAMES), s['file']),
              'url': f'/playshot/{urllib.parse.quote(name)}/{urllib.parse.quote(s["file"])}?t={TOKEN}'} for s in ls]
        favs = [x for x, s in zip(b, ls) if s.get('fav')] if game else []
        if newest:
            b = favs + sorted((x for x in b if x not in favs), key=lambda x: os.path.basename(x['file']), reverse=True)
        elif favs:
            b = [x for x in b if x not in favs]; rnd.shuffle(b); b = favs + b
        else:
            rnd.shuffle(b)
        buckets.append(b)
    if art and not game:
        for x in items:
            extra = []
            for k in ('background', 'title'):
                p = art_path(x['id'], k)
                if p and not any(e['file'] == p for e in extra):
                    extra.append({'game': x.get('game', ''), 'path': x.get('path', ''), 'id': x['id'], 'src': 'art', 'when': '', 'wide': False,
                                  'file': p, 'url': f'/art/{urllib.parse.quote(x["id"])}/{k}?t={TOKEN}&v={int(os.path.getmtime(p))}'})
            b = next((b for b in buckets if b and b[0]['game'] and b[0]['game'] == x.get('game')), None)
            if b is not None:
                b.extend(extra)
            elif extra:
                buckets.append(extra)
    rnd.shuffle(buckets)
    pool = sum(len(b) for b in buckets)
    out, fresh = [], 0
    with SHOWSC['lock']:
        sc = showcase_scores()
        while len(out) < n and any(buckets):
            for b in buckets:
                while b and len(out) < n:
                    s = b.pop(0)
                    try:
                        key = f'{s["file"]}|{int(os.path.getmtime(s["file"]))}'
                    except OSError:
                        continue
                    v = sc.get(key)
                    if key not in sc and fresh < budget:
                        v = shot_score(s['file']); fresh += 1
                        if v is not None:
                            sc[key] = v; SHOWSC['dirty'] = True
                    if shot_ok(v):
                        out.append({**{k: s[k] for k in ('game', 'path', 'id', 'src', 'url', 'when', 'wide')}, 'fav': s.get('fav', False), 'score': v})
                        break
        showcase_save()
    return {'shots': out, 'scored': any(x['score'] is not None for x in out), 'pool': pool}


def eff_env(game):
    ""
    import sentinel_settings
    return sentinel_settings.effective(sentinel_settings.load_all(GAMES), game_env(game), sentinel_settings.recommended(GD(game)))


def played(game):
    ""
    try:
        j = json.load(open(os.path.join(GD(game), 'playtime.json'), encoding='utf-8'))
        return j if isinstance(j, dict) else {}
    except (OSError, ValueError):
        return {}


LEGACY_SETTINGS = 'nightfire_settings.bat'


def legacy_env():
    ""
    e = {}
    try:
        for line in open(os.path.join(PROG, LEGACY_SETTINGS), encoding='utf-8', errors='replace'):
            m = re.match(r'\s*set\s+"?(\w+)=([^"\r\n]*)"?', line, re.I)
            if m:
                e[m.group(1)] = m.group(2)
    except OSError:
        pass
    return e


def write_legacy_env(e):
    lines = ['@rem engine settings written by Sentinel (Library card) - read by Play NightFire.bat / Record Mission.bat']
    lines += [f'set "{k}={v}"' for k, v in sorted(e.items()) if not (k == 'GX_THREAD' and v != '0')]
    p = os.path.join(PROG, LEGACY_SETTINGS)
    if len(lines) == 1:
        if os.path.exists(p):
            os.remove(p)
    else:
        open(p, 'w', encoding='utf-8', newline='').write('\r\n'.join(lines) + '\r\n')


PAGE_FX = ['', 'twilight', 'ghost', 'ripple', 'dissolve', 'off']
PAGE_FX_LEN = ['', '0.25', '0.5', '0.75', '1.0', '1.25']
HOVER_SIZES = ['', 'off', 'orig'] + [str(n) for n in range(110, 201, 10)] + ['300', '400']
SNAP_FX = ['', 'blur', 'slide', 'zoom', 'shuffle']
HOME_LAYOUT, PAGE_TURN, HERO_SIZE = ['', 'stack'], ['', 'vertical', 'side', 'flip'], ['', 'compact', 'full']
SIDE_MENU = ['', 'icons', 'auto']
ATTRACT = ['', '2', '5', '10', '15', '30']
CLIP_GLOW = [''] + [str(i) for i in range(21)]

CLIP_GLOW_SAT = [''] + [str(i) for i in range(1, 11)]
GLOW_PLACES = ('home', 'game', 'theatre', 'movie')
SIDE_PANEL = ['', 'replays', 'snapshots', 'clips', 'off']
SPIN_SECS = ['4', '6', '8', '10', '12', '14', '18', '24', '30', '45', '60']
SPIN_STYLES = ['', 'turn']








UI_DEFAULTS = {'dock_min': True, 'hero_size': 'compact', 'page_fx': 'ripple', 'page_turn': 'flip', 'mm_bg_on': True,
               'side_panel': 'off', 'theme': 'space', 'theme_color': 'ember', 'theme_anim': True, 'lib_view': 'home',
               'hover_size': '200', 'spin_style': 'turn', 'spin_secs': '18', 'hide_paths': True, 'update_first': [],
               'dune_grain': 'gold', 'title_repeat': True, 'hero_reel_hold': True, 'mm_shuffle': True, 'update_check': True}








PLAY_KINDS = ('play', 'record', 'playstate', 'recordstate', 'playclip')


def upd_name(import_dir):
    ""
    return os.path.basename(os.path.normpath(import_dir))


def updating(it):
    ""

    if not it or not it.get('import_dir'):
        return None
    n = upd_name(it['import_dir'])
    for j in JOBS.values():
        st = (getattr(j, 'upd', None) or {}).get(n) if j.status == 'running' else None
        if st in ('wait', 'run', 'held'):
            return st
    return None


def update_order(todo, first=None):
    ""



    first = ui_settings().get('update_first', []) if first is None else first
    if not isinstance(first, list):
        first = []
    rank = {p: i for i, p in enumerate(first[:3])}
    head = sorted((x for x in todo if x.get('path') in rank), key=lambda x: rank[x['path']])
    return head + [x for x in todo if x.get('path') not in rank], len(head)


def ui_settings():
    ""
    return {**UI_DEFAULTS, **load_settings()}


def ui_reply(s):
    ""


    return {**UI_DEFAULTS, **s}


OPENED = []


GUIDE_SAVING = {}


def guides_root():
    return os.path.join(PROG, 'guides')


def guide_save_bg(key, url, name):
    import guidecopy
    try:
        m = guidecopy.save(guides_root(), key, url, name)
        GUIDE_SAVING[key] = {'url': url, 'status': 'done', 'msg': m['title'], 'id': m['id']}
    except Exception as ex:
        log(f'guide copy {url} failed: {ex}')
        GUIDE_SAVING[key] = {'url': url, 'status': 'error', 'msg': guide_save_why(url, ex)}


def guide_save_why(url, ex):
    ""


    import urllib.error
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or 'this site').removeprefix('www.')
    code = getattr(ex, 'code', None) if isinstance(ex, urllib.error.HTTPError) else None
    if code in (401, 403, 429, 451):
        return (f"{host} doesn't let apps save its pages (it answered {code}). Open the link and save the page from your "
                f"browser instead (Ctrl+S) - the link itself stays here.")
    if isinstance(ex, urllib.error.URLError) and not code:
        return f'Could not reach {host} - check the internet connection and try again.'
    return f'Could not save a copy: {ex}'


def guide_url_ok(u):
    ""
    import urllib.parse
    if not isinstance(u, str) or len(u) > 2000:
        return False
    u = u.strip()
    try:
        p = urllib.parse.urlsplit(u)
    except ValueError:
        return False
    return p.scheme.lower() in ('http', 'https') and '.' in (p.hostname or '') and not any(c.isspace() for c in u)


def music_prefs(cur, body):
    ""


    mu = dict(cur or {})
    key_ok = lambda k: isinstance(k, str) and 0 < len(k) < 200 and '|' in k
    if 'playlists' in body:
        pls = body['playlists']
        if not isinstance(pls, list) or len(pls) > 200 or not all(
                isinstance(p, dict) and isinstance(p.get('name'), str) and 0 < len(p['name'].strip()) <= 80
                and isinstance(p.get('songs'), list) and len(p['songs']) <= 5000 and all(key_ok(k) for k in p['songs']) for p in pls):
            return 400, {'error': 'playlists must be up to 200 of {name (1-80 characters), songs: [up to 5000 song keys]}'}
        names = [p['name'].strip() for p in pls]
        if len(set(names)) != len(names):
            return 400, {'error': 'two playlists have the same name'}
        mu['playlists'] = [{'name': p['name'].strip(), 'songs': list(dict.fromkeys(p['songs']))} for p in pls]
    for k, lo, hi in (('ratings', 1, 5), ('plays', 0, 10 ** 7)):
        if k in body:
            d = body[k]
            if not isinstance(d, dict) or len(d) > 20000 or not all(key_ok(a) for a in d):
                return 400, {'error': f'{k} must map song keys ("<game>|<track>") to whole numbers {lo} - {hi}'}
            if not all(isinstance(b, int) and not isinstance(b, bool) and lo <= b <= hi for b in d.values()):
                return 400, {'error': f'{k} must be whole numbers {lo} - {hi}'}
            mu[k] = d
    if 'names' in body:
        d = body['names']
        if not isinstance(d, dict) or len(d) > 20000 or not all(key_ok(a) and isinstance(b, str) and 0 < len(b.strip()) <= 120 for a, b in d.items()):
            return 400, {'error': 'names must map song keys to names of 1 - 120 characters'}
        mu['names'] = {a: b.strip() for a, b in d.items()}
    if 'recent' in body:
        d = body['recent']
        if not isinstance(d, list) or len(d) > 50 or not all(key_ok(k) for k in d):
            return 400, {'error': 'recent must be up to 50 song keys'}
        mu['recent'] = d
    return 200, mu


def load_settings():


    s = safefile.read_json(SETTINGS)
    s.setdefault('roms_dir', default_roms())
    return s


def save_settings(s):




    safefile.write_json(SETTINGS, s)



def find_discs(root, depth=0):
    out = []
    if not root or not os.path.isdir(root) or depth > 4:
        return out
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return out
    for n in names:
        p = os.path.join(root, n)
        if os.path.isdir(p):
            out += find_discs(p, depth + 1)
        elif n.lower().endswith(('.iso', '.gcm')):
            out.append(p)
    return out


def survey_rows():
    p = os.path.join(PROG, 'survey', 'library.csv')
    rows = {}
    if os.path.exists(p):
        for r in csv.DictReader(open(p, encoding='utf-8', errors='replace')):
            rows[os.path.normcase(r['path'])] = r
    return rows


def compat(row):
    ""
    if not row:
        return 'unknown', 'Not surveyed yet (Doctor -> Survey library)'
    import survey_report
    fam, _ = survey_report.families(row)
    rel = int(row.get('rel_modules') or 0)
    if rel:
        return 'rel', (f'Uses {rel} REL modules: supported since v1.31 but not tested on a real game yet - '
                       f'import it and tell the developer (Wind Waker / Twilight Princess pack them in archives: not yet)')
    if fam & {'AX', 'Zelda'}:
        return 'ready', 'Ready to try: sound program supported (' + '+'.join(sorted(fam)) + ')'
    if not fam:
        return 'maybe', 'No sound program found by the survey - may still work'
    return 'maybe', 'Unknown sound program (' + '+'.join(sorted(fam)) + ') - may run silent'


def disc_info(path):
    ""
    st = os.stat(path)
    key = hashlib.sha1(f'{path}|{st.st_size}|{int(st.st_mtime)}'.encode()).hexdigest()[:16]
    cp = os.path.join(CACHE, 'discs', key + '.json')
    if os.path.exists(cp):
        try:
            return json.load(open(cp, encoding='utf-8'))
        except ValueError:
            pass
    g = gciso_path()
    info = {'path': path, 'id': '', 'title': os.path.splitext(os.path.basename(path))[0], 'disc': 1, 'banner': ''}
    if g:
        r = subprocess.run([g, 'info', path], capture_output=True, text=True, errors='replace')
        for l in r.stdout.splitlines():
            k, _, v = l.partition(' ')
            v = v.strip()
            if k == 'game':
                info['id'] = v.split()[-1]
            elif k == 'title':
                info['title'] = v
            elif k == 'disc':
                info['disc'] = int(v.split(',')[0])
        if info['id']:
            os.makedirs(os.path.join(CACHE, 'banners'), exist_ok=True)
            bnr = os.path.join(CACHE, 'banners', info['id'] + '.bnr')
            png = os.path.join(CACHE, 'banners', info['id'] + '.png')
            if not os.path.exists(png):
                subprocess.run([g, 'file', path, 'opening.bnr', bnr], capture_output=True)
                if os.path.exists(bnr):
                    try:
                        import banner
                        px, names = banner.decode(open(bnr, 'rb').read())
                        banner.write_png(png, px, 1)
                        json.dump(names, open(png + '.json', 'w', encoding='utf-8'))
                    except Exception as e:
                        log(f'banner {path}: {e}')
            if os.path.exists(png):
                info['banner'] = info['id']
                try:
                    names = json.load(open(png + '.json', encoding='utf-8'))
                    if names.get('long_name'):
                        info['title'] = names['long_name']
                    info['maker'] = names.get('long_maker') or names.get('maker', '')
                    info['desc'] = names.get('desc', '')
                except (OSError, ValueError):
                    pass
    os.makedirs(os.path.dirname(cp), exist_ok=True)
    json.dump(info, open(cp, 'w', encoding='utf-8'))
    return info


def ported_games():
    out = {}
    for g, gd in libpaths.all_games(GAMES, PROG):
        p = os.path.join(gd, 'game.json')
        if os.path.exists(p):
            try:
                j = json.load(open(p, encoding='utf-8'))
                j['name'] = g
                j['exe_ok'] = os.path.exists(j.get('exe', ''))
                j['library'] = libpaths.library_of(gd, GAMES, IMPORT, PROG) or 0
                out[j.get('id', g)] = j
            except ValueError:
                pass
    return out


def known_games():
    try:
        return json.load(open(os.path.join(TOOLS, 'knowngames.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


LIB = {'items': [], 'scanned': 0, 'scanning': False, 'progress': ''}

N64_LATER = [False]
N64_STATUS = {'works': "Runs through Nintendo's N64 emulator (tested)", 'partial': "Runs through Nintendo's N64 emulator, with problems",
              'no': "Does not run through Nintendo's N64 emulator yet", 'untested': "Not tested with Nintendo's N64 emulator yet"}


def n64_items(games, imported_id):
    ""


    import n64lib
    s = load_settings()
    hosts = []
    for gid, j in games.items():
        if j.get('exe_ok') and gid in imported_id and j.get('kind') != 'n64':
            for h in n64lib.hosts([imported_id[gid]]):
                hosts.append({'id': h['id'], 'title': j.get('title', gid), 'import_dir': h['import_dir'], 'tgc': h['tgc_name'],
                              'host_game': n64lib.host_game_name(h['id']),
                              'host_built': os.path.exists(os.path.join(GAMES, n64lib.host_game_name(h['id']), 'launch.json'))})
    hosts.sort(key=lambda h: (h['id'][:3] != 'PZL', h['id']))
    folder = s.get('n64_dir', '')
    LIB['n64'] = {'hosts': hosts, 'dir': folder, 'prompt': 'later' if N64_LATER[0] and not s.get('n64_prompt') else s.get('n64_prompt', ''),
                  'roms': len(n64lib.roms(folder)) if folder and os.path.isdir(folder) else 0}
    out = []
    if not hosts:
        return out


    here = {os.path.normcase(os.path.abspath(r['path'])) for r in n64lib.roms(folder)} if folder and os.path.isdir(folder) else set()
    for gid, j in games.items():
        if j.get('kind') != 'n64':
            continue
        if os.path.normcase(os.path.abspath(j.get('n64', {}).get('rom', '') or '?')) not in here:
            continue
        name, n = j['name'], j.get('n64', {})
        k = n64lib.known().get(n.get('code', ''), {})
        st = k.get('status', n.get('status', 'untested'))
        out.append({'path': 'n64:' + name, 'id': j.get('id', ''), 'title': j.get('title', name), 'disc': 1, 'banner': '',
                    'maker': 'Nintendo 64', 'desc': k.get('note', n.get('note', '')),
                    'compat': 'ready' if st == 'works' else 'maybe' if st in ('partial', 'untested') else 'unknown',
                    'compat_text': N64_STATUS.get(st, ''), 'state': 'built' if j.get('exe_ok') else 'imported',
                    'import_dir': '', 'stale': False, 'build_secs': 0, 'game': name, 'legacy': '',
                    'gx_thread': game_env(name).get('GX_THREAD', '1') != '0', 'env': game_env(name), 'eff': eff_env(name),
                    'rec': {}, 'rec_why': {}, 'played': played(name), 'pics': game_pics(name), **art_info(j.get('id')),
                    'status_note': st, 'known': True, 'hd': hd_status(name), 'shaders': shaders_status(name), 'rel': None,
                    'n64': {**n, 'status': st}})
    return out


def bench_pick_status(game):
    ""

    try:
        p = safefile.read_json(os.path.join(GD(game), 'bench_pick.json'))
        if not (isinstance(p, dict) and p.get('at')):
            return None


        try:
            p['old'] = int(p.get('method') or 1) < 2
        except (TypeError, ValueError):
            p['old'] = True
        return p
    except (OSError, ValueError):
        return None


def bench_env_as_settings(env):
    ""


    import sentinel_settings
    table = {k: [v for v, _ in c] for k, _, _, c in sentinel_settings.SETTINGS}
    out = {}
    for k, v in env.items():
        v = str(v)
        if k in table and v not in table[k] and (k, v) in (('RENDERER', 'gl'), ('RENDERER', 'opengl')):
            v = sentinel_settings.DEFAULT
        out[k] = v
    return out


def bench_pick_answer(game, answer):
    ""

    import sentinel_settings
    p = bench_pick_status(game)
    if not p:
        raise ValueError('no speed test result for this game')
    path = os.path.join(GD(game), 'env.json')
    try:
        own = safefile.read_json(path)
        own = {str(k): str(v) for k, v in own.items()} if isinstance(own, dict) else {}
    except (OSError, ValueError):
        own = {}
    if answer == 'use':
        if not p.get('env'):
            raise ValueError('nothing to use: ' + p.get('none', ''))
        p['before'] = {k: own.get(k, '') for k in p['env']}
        e = sentinel_settings.apply(own, bench_env_as_settings(p['env']), allow_default=True)
        ov = sentinel_settings.overrides_recommended(p['env'], sentinel_settings.recommended(GD(game)))
        if ov:
            e = sentinel_settings.with_rec_skip(e, ov)
        safefile.write_json(path, e)
    elif answer == 'undo':
        if p.get('answer') != 'use' or 'before' not in p:
            raise ValueError('nothing to undo')
        safefile.write_json(path, sentinel_settings.apply(own, p['before'], allow_default=True))
    elif answer != 'keep':
        raise ValueError('answer must be use, keep or undo')
    p['answer'] = answer
    safefile.write_json(os.path.join(GD(game), 'bench_pick.json'), p)
    return p


def merge_two_disc(items):
    ""


    first = {}
    for it in items:
        if it.get('id') and int(it.get('disc') or 1) == 1:
            first.setdefault(it['id'], it)
    out = []
    for it in items:
        if it.get('id') and int(it.get('disc') or 1) == 2 and it['id'] in first:
            one = first[it['id']]
            one['disc2_path'], one['two_disc'] = it['path'], True
            continue
        out.append(it)
    return out


def lib_patch_built():
    ""


    try:
        games, ev = ported_games(), engine_version()
    except Exception as e:
        log(f'library patch: {e}')
        return 0
    n = 0
    for it in list(LIB.get('items') or []):
        g = games.get(it.get('id'))
        if not g or not g.get('exe_ok') or it.get('n64'):
            continue
        stale = bool((g.get('engine', '') != ev or capture_pending(g['name'])) and it.get('import_dir'))
        if it.get('state') != 'built' or it.get('stale') != stale or it.get('game') != g['name']:
            it.update(state='built', stale=stale, game=g['name']); n += 1
    if n:
        LIB['patched'] = time.time()
    return n


LIB_LAST = 'library_last.json'


def lib_load_last():
    ""

    try:
        d = json.load(open(os.path.join(CACHE, LIB_LAST), encoding='utf-8'))
    except (OSError, ValueError):
        return 0
    items = d.get('items') if isinstance(d, dict) else None
    if not isinstance(items, list) or LIB['items']:
        return 0
    LIB['items'], LIB['cached'] = items, True
    return len(items)


def lib_save_last(items):
    try:
        os.makedirs(CACHE, exist_ok=True)
        tmp = os.path.join(CACHE, LIB_LAST + '.tmp')
        json.dump({'when': time.strftime('%Y-%m-%d %H:%M'), 'items': items}, open(tmp, 'w', encoding='utf-8'), separators=(',', ':'))
        os.replace(tmp, os.path.join(CACHE, LIB_LAST))
    except (OSError, TypeError, ValueError) as e:
        log(f'library: the list could not be kept for the next start ({e})')


def scan_library():
    with LOCK:
        if LIB['scanning']:
            LIB['again'] = True
            return
        LIB['scanning'] = True
        LIB['again'] = False
    T = {'find discs': 0.0, 'disc headers': 0.0, 'game details': 0.0, 'icons + status': 0.0}; t0 = time.time()
    try:
        roms = load_settings().get('roms_dir', '')
        discs = find_discs(roms)
        rows, games, known = survey_rows(), ported_games(), known_games()
        T['find discs'] = time.time() - t0
        imported, imported_id, imported_idd, imported_id2 = {}, {}, {}, {}
        for d, dp in libpaths.all_imports(IMPORT, PROG):
            bb = os.path.join(dp, 'sys', 'boot.bin')
            if os.path.exists(bb):
                imported.setdefault(d.lower(), dp)
                b7 = open(bb, 'rb').read(7)
                gid6 = b7[:6].decode('ascii', errors='replace')
                if len(b7) == 7:
                    imported_idd.setdefault((gid6, b7[6]), dp)
                if len(b7) < 7 or b7[6] == 0:
                    imported_id.setdefault(gid6, dp)
                else:
                    imported_id2.setdefault(gid6, dp)
        items = []
        for i, p in enumerate(discs):
            LIB['progress'] = f'{i + 1}/{len(discs)}'
            t1 = time.time()
            try:
                info = disc_info(p)
            except OSError as e:
                log(f'scan {p}: {e}')
                continue
            t2 = time.time(); T['disc headers'] += t2 - t1
            row = rows.get(os.path.normcase(p))
            ck, ctext = compat(row)
            stem = os.path.splitext(os.path.basename(p))[0]
            imp = (imported_idd.get((info['id'], max(0, int(info.get('disc') or 1) - 1))) or imported_id.get(info['id'])
                   or imported_id2.get(info['id']) or imported.get(stem.lower()))
            g = games.get(info['id'])
            kg = known.get(info['id'], {})
            legacy = None
            if kg.get('name') == 'nightfire' and os.path.exists(os.path.join(PROG, 'nightfire.exe')):
                legacy = 'Play NightFire.bat'
            state = 'built' if (g and g.get('exe_ok')) or legacy else 'imported' if imp else 'new'

            stale = bool(g and g.get('exe_ok') and (g.get('engine', '') != engine_version() or capture_pending(g['name'])) and imp)

            dimg = ''
            if g and g.get('exe_ok'):
                try:
                    dimg = __import__('mkdisc').read_path_file(os.path.join(GD(g['name']), 'vdisc', 'image.txt'))
                except OSError:
                    pass
            miss = ''
            if g and g.get('exe_ok'):
                try:
                    miss = libpaths.disc_copy_missing(GD(g['name']))
                except Exception:
                    miss = ''
            items.append({**info, 'compat': ck, 'compat_text': ctext, 'state': state, 'import_dir': imp or '', 'stale': stale and not miss,
                          'disc_missing': miss,
                          'disc_image': dimg, 'half_import': libpaths.half_import(stem, IMPORT, PROG) if state == 'new' else '',
                          'build_secs': build_secs({'import_dir': imp, 'title': info.get('title', '')}),
                          'game': g['name'] if g else '', 'legacy': legacy or '',
                          'gx_thread': (game_env(g['name']) if g else legacy_env() if legacy else {}).get('GX_THREAD', '1') != '0',
                          'env': game_env(g['name']) if g else legacy_env() if legacy else {},
                          'eff': eff_env(g['name']) if g else legacy_env() if legacy else {},
                          'rec': __import__('sentinel_settings').recommended(GD(g['name'])) if g else {},
                          'rec_why': __import__('sentinel_settings').recommended_why(GD(g['name'])) if g else {},
                          'unusual': __import__('sentinel_settings').unusual_text(eff_env(g['name']), __import__('sentinel_settings').recommended(GD(g['name']))) if g else '',
                          'played': played(g['name']) if g else {},
                          'pics': game_pics(g['name']) if g else {},
                          **art_info(info.get('id')),
                          'status_note': kg.get('sentinel_status', ''), 'known': bool(kg),
                          'hd': hd_status(g['name']) if g else {},
                          'shaders': shaders_status(g['name']) if g else {},
                          'disco': disco_status(g['name']) if g else None,
                          'bench_pick': bench_pick_status(g['name']) if g else None,
                          'rel': int(row.get('rel_modules') or 0) if row else None})
            T['game details'] += time.time() - t2
        items = merge_two_disc(items)
        items += n64_items(games, imported_id)
        order = {'built': 0, 'imported': 1, 'new': 2}


        items.sort(key=lambda x: (order[x['state']], not x['known'], {'ready': 0, 'maybe': 1, 'unknown': 2, 'rel': 3}[x['compat']],
                                  x['title'].lower()))
        for it in items:
            if it.get('game'):
                it['env'], it['eff'] = game_env(it['game']), eff_env(it['game'])
                it['gx_thread'] = it['env'].get('GX_THREAD', '1') != '0'
        LIB['items'], LIB['scanned'] = items, time.time()
        LIB.pop('cached', None)
        log(f'library: {len(items)} discs in {roms!r}')
        lib_save_last(items)
        t3 = time.time()
        try:
            import gameicon
            pref = load_settings().get('game_icon', 'disc')
            for it in items:
                if it.get('game') and it['state'] == 'built':
                    gameicon.make(GD(it['game']), PROG, pref, art_path)
        except Exception as e:
            log(f'game icons: {e}')
        try:
            sys.path.insert(0, TOOLS)
            import runreport
            runreport.write_status()
        except Exception as e:
            log(f'status: {e}')
        T['icons + status'] = time.time() - t3
        log(f'library timing: {time.time() - t0:.1f} s - ' + ', '.join(f'{k} {v:.1f} s' for k, v in T.items()))
    finally:
        LIB['scanning'] = False
        LIB['progress'] = ''
        if LIB.pop('again', False):
            threading.Thread(target=scan_library, daemon=True).start()



JOBS = {}


def prune_empty_game_dirs():
    ""
    for root in libpaths.games_dirs(GAMES, PROG):
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for n in names:
            d = os.path.join(root, n)
            for sub in (os.path.join(d, 'src'), d):
                try:
                    if os.path.isdir(sub) and not os.listdir(sub):
                        os.rmdir(sub)
                except OSError:
                    pass


def capture_pending(game):
    ""



    try:
        d = os.path.join(GD(game), 'captured_rels')
        for n in os.listdir(d):
            if n.startswith('rel_') and n.endswith('.rel') and n[4:-4].isdigit():
                done = os.path.join(GD(game), 'src', 'rgame' + n[4:-4], n)
                if not os.path.exists(done) or os.path.getsize(done) != os.path.getsize(os.path.join(d, n)):
                    import rel as _rel
                    if any(x['path'] == os.path.abspath(os.path.join(d, n)) for x in _rel.captured(GD(game))):
                        return True
    except Exception:
        pass
    return False


class TbFold:
    ""


    CHAIN = ('During handling of the above exception', 'The above exception was the direct cause')

    def __init__(self):
        self.tb, self.last = None, ''

    def _close(self):
        tb, last, self.tb, self.last = self.tb, self.last, None, ''
        log('a helper stopped with an error:\n' + '\n'.join(tb).rstrip())
        return [f'This step stopped with an error: {(last or "no reason given").strip()[:200]} - the details are in the log (Doctor page).']

    def feed(self, line):
        start = line.strip() == 'Traceback (most recent call last):'
        if self.tb is None:
            if start:
                self.tb = [line]
                return []
            return [line]
        if start or not line.strip() or line.startswith(self.CHAIN) or (not self.last and line[:1] in ' \t'):
            self.tb.append(line)
            if start:
                self.last = ''
            return []
        if not self.last:
            self.tb.append(line); self.last = line
            return []
        return self._close() + [line]

    def end(self):
        return self._close() if self.tb is not None else []


class Job:
    def __init__(self, kind, title, args, cwd):
        self.id = secrets.token_hex(4)
        self.kind, self.title, self.args, self.cwd = kind, title, args, cwd
        self.lines, self.status, self.rc, self.progress, self.t0, self.t1 = [], 'running', None, 0.0, time.time(), None
        self.total_files = 0
        self.proc = None
        JOBS[self.id] = self
        threading.Thread(target=self.run, daemon=True).start()

    def parse(self, l):
        q = re.match(r'\[clipask\] ([\w.-]+) (\d+)$', l.strip())
        if q:
            self.clipask = {**(getattr(self, 'clipask', None) or {}), 'game': q.group(1), 'minutes': int(q.group(2))}
            return
        q = re.match(r'\[shotask\] ([\w.-]+) (\d+) (\d+)$', l.strip())
        if q:
            self.clipask = {'minutes': 0, **(getattr(self, 'clipask', None) or {}), 'game': q.group(1), 'shots': int(q.group(2)), 'shot_minutes': int(q.group(3))}
            return
        c = re.match(r'\[clips\] (?:making (\d+) of (\d+)|(all done))$', l.strip())
        if c:
            cl = getattr(self, 'clips', None) or {}
            if c.group(3):
                cl['finished'] = True
            else:
                d, t = int(c.group(1)), int(c.group(2))
                if d == 0 or not cl or cl.get('finished'):
                    cl = {'t0': time.time()}
                cl.update(done=d, total=t, finished=False, secs=round(time.time() - cl['t0']))
            self.clips = cl
            return


        u = re.match(r'\[rebuildall\] started \d+/\d+: (.+?)(?: \(big - .*\))?$', l.strip()) or re.match(r'\[rebuildall\] \d+/\d+ (.+)$', l.strip())
        if u and getattr(self, 'upd', None) is not None:
            self.upd[u.group(1)] = 'run'
        u = re.match(r'---- (.+): (done|FAILED) in \d+ s ----$', l.strip())
        if u and getattr(self, 'upd', None) is not None:
            self.upd[u.group(1)] = 'done' if u.group(2) == 'done' else 'failed'
            lib_patch_built()
            threading.Thread(target=scan_library, daemon=True).start()
        u = re.match(r'\[rebuildall\] waiting: (.+) is being played', l.strip())
        if u and getattr(self, 'upd', None) is not None:
            self.upd[u.group(1)] = 'held'
        d = re.match(r'\[rebuildall\] (\d+) of (\d+) done', l.strip())
        if d:
            self.rb = None; self.progress = max(self.progress, min(0.99, int(d.group(1)) / max(1, int(d.group(2))))); return
        if l.startswith('  | ') or l.startswith('[rebuildall] started'):
            return
        self._parse(l)
        m = re.match(r'\[(?:rebuildall|prepareall|menumusicall|speedtestall|clipsall)\] (\d+)/(\d+)', l.strip())
        if m:
            self.rb = (int(m.group(1)), int(m.group(2))); self.progress = 0.0
        rb = getattr(self, 'rb', None)
        if rb:
            self.sub = self.progress if not m else 0.0
            self.progress = min(0.99, (rb[0] - 1 + self.sub) / rb[1])
            self.progress_sub = self.sub

    def _parse(self, l):
        if getattr(self, 'kind', '') == 'hdauto':
            for pat, a, b in ((r'\[shpg\] (\d+) textures', None, None), (r'\[hdauto\] upscaled (\d+)/(\d+)', .10, .80),
                              (r'\[judge\] (\d+)/(\d+)', .80, .92), (r'\[hdtex\] (\d+)/(\d+) textures', .92, .99)):
                m = re.match(pat, l.strip())
                if m and a is None:
                    self.progress = max(self.progress, 0.05)
                elif m:
                    self.progress = max(self.progress, min(0.99, a + (b - a) * int(m.group(1)) / max(1, int(m.group(2)))))
            return
        if getattr(self, 'rb', None):
            self.progress = getattr(self, 'progress_sub', 0.0)
        m = re.match(r'\[move\] copy (\d+)%', l.strip())
        if m:
            self.progress = min(0.9, int(m.group(1)) / 100 * 0.9)
        m = re.search(r'files\s+(\d+) \(', l)
        if m:
            self.total_files = int(m.group(1))
        m = re.search(r'gciso: (\d+) files\.\.\.', l)
        if m and self.total_files:
            self.progress = min(0.99, int(m.group(1)) / self.total_files)
        m = re.search(r'\[port\] step (\d)/6', l)
        if m:
            self.progress = (int(m.group(1)) - 1) / 6
        m = re.search(r'\[n64\] step (\d)/3', l)
        if m:
            self.n64step = int(m.group(1)); self.progress = max(self.progress, {1: 0.02, 2: 0.05, 3: 0.9}[self.n64step])
        if getattr(self, 'n64step', 0) == 2 and m is None and self.progress < 0.9:
            self.progress = min(0.89, 0.05 + 0.84 * self.progress)
        m = re.search(r'\[build\] compile (\d+)/(\d+)', l)
        if m:
            self.progress = (4 + int(m.group(1)) / int(m.group(2))) / 6
        m = re.match(r'\[hdtex\] (\d+)/(\d+) textures', l.strip())
        if m:
            self.progress = min(0.99, int(m.group(1)) / max(1, int(m.group(2))))
        m = re.match(r'\[prepare\] (\d+)/(\d+) ', l.strip())
        if m:
            self.progress = min(0.99, int(m.group(1)) / max(1, int(m.group(2))))
        m = re.match(r'\[artwork\] (\d+)/(\d+)$', l.strip())
        if m:
            self.progress = min(0.99, (int(m.group(1)) - 1) / max(1, int(m.group(2))))
        m = re.search(r'\[recomp\].*?(\d+)/(\d+)', l)
        if m and '[port] step 3' in ''.join(self.lines[-200:]):
            self.progress = (2 + int(m.group(1)) / max(1, int(m.group(2)))) / 6

    def run(self):
        log(f'job {self.id} {self.kind}: {self.title}')
        env = dict(os.environ, PYTHONUTF8='1', SENTINEL_NOLOG='1', PYTHONUNBUFFERED='1', SENTINEL_PROGRAM=PROG)
        try:
            os.makedirs(os.path.join(ENGINE, 'cache'), exist_ok=True)
            self.stopfile = env['SENTINEL_STOP_FILE'] = os.path.join(ENGINE, 'cache', f'jobstop_{self.id}')
        except OSError:
            self.stopfile = None
        if IS_WIN:
            try:
                import ctypes
                ctypes.windll.user32.AllowSetForegroundWindow(-1)
            except (OSError, AttributeError):
                pass
        plays = self.kind in PLAY_KINDS
        if plays:
            playguard.set_playing(True, self.title, ENGINE)
        mb = music_bridge() if plays else None
        if mb:
            env['SENTINEL_MUSIC_DIR'] = mb.dir
            g = self.args[3] if len(self.args) > 3 and self.args[2] in ('play', 'record') else ''
            if g and re.fullmatch(r'[\w.-]+', g):
                env['SENTINEL_MUSIC_PREFS'] = os.path.join(GD(g), 'music_remember.txt')
        try:
            self.proc = subprocess.Popen(self.args, cwd=self.cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, env=env, text=True, encoding='utf-8', errors='replace',
                                         creationflags=(0x08000000 if IS_WIN else 0),
                                         start_new_session=not IS_WIN)
            fold = TbFold()
            for line in self.proc.stdout:
                for line in fold.feed(line.rstrip()):
                    self.lines.append(line)
                    self.parse(line)
            for line in fold.end():
                self.lines.append(line)
            self.rc = self.proc.wait()
        except OSError as e:
            self.lines.append(f'could not start: {e}')
            self.rc = -1
        finally:
            if plays:
                playguard.set_playing(False, root=ENGINE)
            if mb:
                mb.stop()
        self.status = 'stopped' if getattr(self, 'stopped', False) else 'done' if self.rc == 0 else 'failed'
        if self.rc == 0:
            self.progress = 1.0
        self.t1 = time.time()
        log(f'job {self.id} {self.kind}: {self.status} (exit {self.rc}) in {self.t1 - self.t0:.0f} s')
        try:
            with open(LOG, 'a', encoding='utf-8') as f:
                f.write('\n'.join('    ' + l for l in self.lines[-400:]) + '\n')
        except OSError:
            pass
        if self.status == 'stopped' and self.kind in ('build', 'buildfresh', 'rebuildall'):
            prune_empty_game_dirs()
        if self.kind in ('build', 'buildfresh', 'rebuildall'):
            lib_patch_built()
        if self.kind in ('import', 'build', 'buildfresh', 'move', 'discimage', 'scan', 'survey', 'hdimport', 'hdauto', 'hdquality', 'artwork', 'prepare', 'prepareall', 'dolphinbring', 'n64setup'):
            threading.Thread(target=scan_library, daemon=True).start()
        if self.kind == 'n64setup' and self.rc == 0:
            threading.Thread(target=n64_after_setup, daemon=True).start()
        if self.kind in ('build', 'buildfresh', 'rebuildall') and self.rc == 0:
            threading.Thread(target=operator_after_build, daemon=True).start()
        if self.kind in ('build', 'buildfresh') and self.rc == 0:
            threading.Thread(target=menumusic_after_build, args=(self,), daemon=True).start()
        if self.kind in ('build', 'buildfresh') and self.rc == 0 and load_settings().get('dolphin_auto'):
            threading.Thread(target=dolphin_after_build, args=(self,), daemon=True).start()

    def brief(self):
        return {'id': self.id, 'kind': self.kind, 'title': self.title, 'status': self.status, 'rc': self.rc,
                'progress': round(self.progress, 3), 'n': len(self.lines), 'secs': round((self.t1 or time.time()) - self.t0),
                'last': self.lines[-1] if self.lines else '', 'clips': getattr(self, 'clips', None),
                'clipask': getattr(self, 'clipask', None),
                'upd': getattr(self, 'upd', None) if self.status == 'running' else None}


def music_export(items, album):
    ""


    import shutil
    import menumusic
    import mymusic
    import musicbridge
    menumusic.gdir = GD
    safe = lambda t: re.sub(r'\s+', ' ', re.sub(r'[\x00-\x1f<>:"/\\|?*]+', '', str(t or ''))).strip().strip('.')[:100] or 'song'
    folder = os.path.join(PROG, 'Music exports', safe(album or 'Songs'))
    os.makedirs(folder, exist_ok=True)
    done = []
    for n, it in enumerate(items[:5000], 1):
        key = str(it.get('key') or ''); game, _, which = key.partition('|')
        if not re.fullmatch(r'[\w.-]+', game) or not which:
            continue
        src = None
        if game == '_mymusic':
            f = (mymusic.find(PROG, which) or {}).get('file'); src = ('file', f) if f else None
        else:
            st = menumusic.status(game)
            if st.get('state') == 'mine' and which == '0':
                f = os.path.join(menumusic.folder(game), st.get('file', '')); src = ('file', f) if os.path.isfile(f) else None
            else:
                src = musicbridge.source(menumusic, game, which)
        if not src:
            continue
        base = os.path.join(folder, f'{n:02d} - {safe(it.get("title"))}')
        if src[0] == 'file':
            out = base + os.path.splitext(src[1])[1].lower(); shutil.copyfile(src[1], out)
        else:
            out = base + '.wav'
            with open(out + '.part', 'wb') as fh:
                for chunk in src[2]:
                    fh.write(chunk)
            os.replace(out + '.part', out)
        done.append(os.path.basename(out))
    return folder, done


def my_music_state():
    ""
    import mymusic
    import musicbridge
    def cov(sg):
        f, kind = mymusic.cover_of(PROG, sg)
        try:
            return {'cover': kind, 'cover_v': int(os.path.getmtime(f)) if f else 0}
        except OSError:
            return {'cover': '', 'cover_v': 0}
    return {'songs': [{k: v for k, v in sg.items() if k != 'file'} | {'ingame': musicbridge.engine_reads(sg['file'])} | cov(sg) for sg in mymusic.songs(PROG)],
            'ingame_formats': list(musicbridge.ENGINE_READS)}


def music_place_save(key, pos):
    ""

    st = load_settings(); r = dict(st.get('music_resume') or {})
    r.pop(key, None)
    if pos >= 1:
        r[key] = int(pos)
    st['music_resume'] = dict(list(r.items())[-300:])
    save_settings(st)
    return st['music_resume']


def music_bridge():
    ""

    try:
        import menumusic
        import musicbridge
        import mymusic
        menumusic.gdir = GD
        s = load_settings().get('music') or {}
        titles = {it['game']: it.get('title') or it['game'] for it in LIB['items'] if it.get('game')}
        names = [it['game'] for it in LIB['items'] if it.get('game') and it.get('state') == 'built']
        if not LIB['items']:
            names = sorted(g['name'] for g in ported_games().values() if g.get('exe_ok'))
        songs = []
        for g in names:
            try:
                songs += musicbridge.songs_of(g, menumusic.status(g), titles.get(g, g), s.get('names') or {})
            except Exception:
                pass
        try:
            own = mymusic.songs(PROG)
            songs += musicbridge.own_songs(own, s.get('names') or {})
        except Exception as e:
            log(f'music in the game: own songs not offered ({e!r})')
        if not songs:
            return None
        keys = {x[0] for x in songs}

        def on_add(name, key):
            if key not in keys:
                return
            st = load_settings()
            code, out = music_prefs(st.get('music'), {'playlists': [dict(x, songs=x['songs'] + ([key] if x['name'] == name and key not in x['songs'] else []))
                                                                   for x in (st.get('music') or {}).get('playlists') or []]})
            if code == 200:
                st['music'] = out
                save_settings(st)
                log(f'music in the game: {key} added to {name!r}')
        ownf = lambda sid: (mymusic.find(PROG, sid) or {}).get('file')
        b = musicbridge.Bridge(os.path.join(CACHE, 'musicbridge'), lambda game, which: musicbridge.source(menumusic, game, which, ownf),
                               cache=lambda key, n, gen: song_cache(key, n, gen)['path'], log=log, on_add=on_add,
                               on_pos=lambda key, at: music_place_save(key, at) if key in keys else None)
        covers = {titles.get(it['game'], it['game']): art_path(it.get('id'), 'cover') for it in LIB['items']
                  if it.get('game') in names and it.get('id')}
        song_covers = {}
        try:
            for sg in mymusic.songs(PROG):
                f, kind = mymusic.cover_of(PROG, sg)
                if kind == 'song':
                    song_covers[sg['key']] = f
                elif kind == 'album':
                    covers.setdefault(sg['album'], f)
        except Exception as e:
            log(f'music in the game: own covers not offered ({e!r})')
        b.write(musicbridge.lib_text(songs, s.get('playlists') or [], {g: p for g, p in covers.items() if p}, s.get('recent') or [], song_covers,
                                        load_settings().get('music_resume') or {}))
        return b.start()
    except Exception as e:
        log(f'music in the game: not offered ({e!r})')
        return None


MM_DISC_DONE = set()


def mm_disc_checks(names, wait=False):
    ""





    import menumusic
    if 'GD' in globals():
        menumusic.gdir = GD
    todo = [g for g in names if g not in MM_DISC_DONE]
    if not todo:
        return
    MM_DISC_DONE.update(todo)

    def run():
        for g in todo:
            try:
                if menumusic.status(g).get('disc_due'):
                    menumusic.make(g)
                    log(f'[app] soundtrack: {g} checked for songs on its disc - now {menumusic.status(g).get("source")}')
            except Exception as e:
                log(f'[app] soundtrack disc check {g}: {e!r}')
    if wait:
        run()
    else:
        threading.Thread(target=run, daemon=True).start()


def operator_after_build():
    ""


    flags = playguard.background_flags()
    for tool, cmd in (('opsig.py', 'guess'), ('opnames.py', 'build')):
        playguard.wait_while_playing(root=ENGINE)
        try:
            r = subprocess.run([PY, os.path.join(TOOLS, tool), cmd], cwd=ENGINE, capture_output=True, text=True,
                               timeout=3600, creationflags=flags)
            log(f'operator: {tool} {cmd}: exit {r.returncode}, {len((r.stdout or "").splitlines())} game(s)')
        except (OSError, subprocess.SubprocessError) as e:
            log(f'operator: {tool} {cmd}: {e}')


def menumusic_after_build(job):
    ""


    import menumusic
    menumusic.gdir = GD
    disc = job.args[-1] if job.args else ''
    same = lambda a, b: bool(a and b) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))
    for _ in range(MEDIA_WAIT):
        time.sleep(2)
        it = next((x for x in LIB['items'] if same(x.get('import_dir'), disc) and x.get('game')), None)
        if it and not LIB['scanning']:
            break
    else:
        log(f'music and movies after the build: the library never showed {disc} - not asked (the game card\'s buttons bring them in)')
        return
    try:
        mode = load_settings().get('media_after', 'ask')
        if mode == 'never':
            return
        q = media_offer(it)
        if not q:
            return
        if mode == 'ask':
            MEDIA_ASK[:] = [x for x in MEDIA_ASK if x['game'] != q['game']] + [q]
            return
        media_bring(q, [k for k in ('music', 'movies') if q.get(k)], wait=False)
    except Exception as e:
        log(f'menu music after build: {e}')


MEDIA_WAIT = 900
MEDIA_ASK = []


MEDIA_QUIET = 180


def media_ask_now(now=None):
    ""


    now = time.time() if now is None else now
    for j in list(JOBS.values()):
        if j.kind in PLAY_KINDS and (j.status == 'running' or (j.status == 'failed' and j.t1 and now - j.t1 < MEDIA_QUIET)):
            return []
    return list(MEDIA_ASK)


def media_offer(it):
    ""



    import menumusic
    menumusic.gdir = GD
    music = menumusic.status(it['game'])['state'] not in ('ready', 'mine', 'failed')
    movies = False
    try:
        import movietest as _mt
        e = _mt.entry(it['game'], seen=True)
        movies = bool(e) and len(_mt.todo(it['game'], e)) > 0
    except Exception:
        movies = False
    if not music and not movies:
        return None
    return {'game': it['game'], 'path': it['path'], 'title': it.get('title', it['game']), 'music': music, 'movies': movies}


def media_bring(q, want, wait=True):
    ""

    for k in want:
        for _ in range(1800 if wait else 1):
            if not any(j.status == 'running' for j in JOBS.values()):
                break
            time.sleep(2)
        else:
            if wait:
                log(f'[app] {q["title"]}: {k} not brought in (other jobs kept running) - the game card\'s button does it')
            return
        start_job.auto = True
        try:
            start_job('menumusic' if k == 'music' else 'movietest', q['path'])
        except Exception as e:
            log(f'[app] {q["title"]}: {k}: {e}')
        finally:
            start_job.auto = False
        time.sleep(3)


def n64_after_setup():
    ""

    for _ in range(60):
        time.sleep(2)
        if not LIB['scanning'] and LIB['scanned']:
            break
    try:
        if any(j.status == 'running' for j in JOBS.values()):
            return
        start_job.auto = True
        try:
            start_job('menumusicall', '')
        finally:
            start_job.auto = False
    except Exception as e:
        log(f'menu music after Add N64 games: {e}')


def dolphin_inventory():
    ""
    import dolphinbring
    return dolphinbring.inventory(LIB['items'], GAMES, PROG)


def dolphin_after_build(job):
    ""

    disc = job.args[-1] if job.args else ''
    it = None
    for _ in range(90):
        time.sleep(2)
        it = next((x for x in LIB['items'] if x.get('import_dir') == disc and x.get('game')), None)
        if it and not LIB['scanning'] and not any(j.status == 'running' for j in JOBS.values()):
            break
    else:
        return
    try:
        inv = dolphin_inventory()
        if any(g['game'] == it['game'] and (g['saves'] or g['textures']) for g in inv['games']):
            start_job.auto = True
            try:
                start_job('dolphinbring', it['game'])
            finally:
                start_job.auto = False
    except Exception as e:
        log(f'dolphin after build: {e}')


CLI = os.path.join(TOOLS, 'sentinel_cli.py')


def disco_status(game):
    ""
    try:
        if not os.path.exists(os.path.join(GD(game), 'discovery.json')):
            return None
        import discovery
        st = discovery.load(game)
        return {'lines': discovery.text(game, st), 'chips': discovery.chips(game, st)}
    except Exception:
        return None


def shaders_status(game):
    ""
    out = {'cache': any(os.path.exists(os.path.join(GD(game), f)) for f in ('shadercache.bin', 'shadercache.bin.vk'))}
    try:
        j = json.load(open(os.path.join(GD(game), 'shaders.json'), encoding='utf-8'))
        if isinstance(j, dict):
            out.update({k: j[k] for k in ('effects', 'new', 'when') if k in j})
            out['states'] = len(j.get('states') or {})
    except (OSError, ValueError):
        pass
    return out


def hd_status(game):
    try:
        sys.path.insert(0, TOOLS)
        import hdtex
        return hdtex.status(game)
    except Exception:
        return {}


_BT = {'mtime': None, 'title': {}, 'folder': {}}


def build_times():
    ""



    try:
        mt = os.path.getmtime(LOG)
    except OSError:
        return {}, {}
    if _BT['mtime'] == mt:
        return _BT['title'], _BT['folder']
    title, folder, jobs, cur = {}, {}, {}, None
    try:
        for line in open(LOG, encoding='utf-8', errors='replace'):
            m = re.search(r'\[app\] job (\w+) build: (?:Build|Update) (.+)$', line)
            if m:
                jobs[m.group(1)] = m.group(2).strip(); continue
            m = re.search(r'\[app\] job (\w+) build: done \(exit 0\) in (\d+) s', line)
            if m and m.group(1) in jobs:
                title[jobs[m.group(1)]] = int(m.group(2)); continue
            m = re.match(r'\s*(?:\|\s*)?Building (.+?) \(recompile', line)
            if m:
                cur = m.group(1).strip(); continue
            m = re.match(r'\s*(?:\|\s*)?done in (\d+) s\.', line)
            if m and cur:
                folder[cur] = int(m.group(1)); cur = None
    except OSError:
        pass
    _BT.update(mtime=mt, title=title, folder=folder)
    return title, folder


def build_secs(item):
    ""
    title, folder = build_times()
    f = os.path.basename(os.path.normpath(item.get('import_dir') or '')) if item.get('import_dir') else ''
    return folder.get(f) or title.get(item.get('title', '')) or 0





PICK_OWNER = ("Add-Type -AssemblyName System.Windows.Forms; "
              "$f = New-Object System.Windows.Forms.Form -Property @{TopMost=$true; ShowInTaskbar=$false; "
              "FormBorderStyle='None'; Opacity=0; StartPosition='CenterScreen'; Width=1; Height=1}; "
              "$f.Show(); $f.Activate(); $f.BringToFront(); ")


def pick_path(folder=False, what='hd'):
    ""

    if not IS_WIN:
        return ''
    desc = ('Choose a folder for Sentinel games (for example on another drive) - games moved or imported there get their '
            'own games and import folders inside it' if what == 'library' else
            'Choose where to copy the save state (for example a backup drive)' if what == 'export' else
            'Choose your N64 ROM folder (.z64 / .v64 / .n64 files from your own cartridges)' if what == 'n64' else
            'Choose the folder with your GameCube .iso and .gcm files (subfolders are included)' if what == 'roms' else
            'Choose the folder of the HD texture pack (the one with the tex1_... pictures, or the folder named after the disc ID)')
    if folder:
        ps = (PICK_OWNER +
              f"$d = New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description = '{desc}'; "
              "if ($d.ShowDialog($f) -eq 'OK') { [Console]::OutputEncoding = [Text.Encoding]::UTF8; $d.SelectedPath }")
    else:
        ps = (PICK_OWNER +
              "$d = New-Object System.Windows.Forms.OpenFileDialog; $d.Title = 'Choose an HD texture pack'; "
              "$d.Filter = 'HD texture packs (zip, 7z, 7z.001, rar)|*.zip;*.7z;*.001;*.rar|All files|*.*'; "
              "if ($d.ShowDialog($f) -eq 'OK') { [Console]::OutputEncoding = [Text.Encoding]::UTF8; $d.FileName }")
    try:
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        except (OSError, AttributeError):
            pass
        r = subprocess.run(['powershell', '-NoProfile', '-STA', '-Command', ps], capture_output=True, timeout=900,
                           creationflags=0x08000000)
        return r.stdout.decode('utf-8', 'replace').strip().splitlines()[-1] if r.stdout.strip() else ''
    except (OSError, subprocess.TimeoutExpired):
        return ''


def library_action(body):
    ""

    s = load_settings()
    roots = [x for x in s.get('library_folders') or [] if isinstance(x, str)]
    act = body.get('action', '')
    norm = lambda p: os.path.normcase(os.path.normpath(os.path.abspath(p)))
    extra = {}
    if act == 'pick':
        extra['path'] = pick_path(True, 'library')
    elif act == 'add':
        p = os.path.abspath((body.get('path') or '').strip().strip('"'))
        if not (body.get('path') or '').strip() or not os.path.isdir(p):
            raise ValueError(f'folder not found: {body.get("path", "")}')
        for inside in (PROG, ENGINE):
            if norm(p) == norm(inside) or norm(p).startswith(norm(inside) + os.sep):
                raise ValueError('that folder is inside the Project Sentinel folder - choose a folder elsewhere (another drive, or outside Project Sentinel)')
            if norm(inside).startswith(norm(p) + os.sep):
                raise ValueError('that folder holds the Project Sentinel folder - choose a folder of its own (e.g. X:\\Games)')
        if any(norm(p) == norm(r) for r in roots):
            raise ValueError('that folder is already a library folder')
        os.makedirs(os.path.join(p, 'games'), exist_ok=True)
        os.makedirs(os.path.join(p, 'import'), exist_ok=True)
        roots.append(p)
    elif act == 'remove':
        p = body.get('path') or ''
        if not any(norm(p) == norm(r) for r in roots):
            raise ValueError('not a library folder')
        L = [x for x in libpaths.describe(GAMES, IMPORT, PROG) if norm(x['path']) == norm(p)]
        imports = [n for n, d in libpaths.all_imports(IMPORT, PROG) if norm(d).startswith(norm(p) + os.sep)]
        if L and (L[0]['games'] or imports):
            raise ValueError(f'move its games out first ({", ".join(L[0]["games"] + imports)[:200]}) - nothing is deleted')
        roots = [r for r in roots if norm(r) != norm(p)]
        if s.get('new_games_to') and norm(s['new_games_to']) == norm(p):
            s['new_games_to'] = ''
    elif act == 'newgames':
        v = body.get('value') or ''
        if v not in ('', 'most_space') and not any(norm(v) == norm(r) for r in roots):
            raise ValueError('new games can go to the Project Sentinel folder, a library folder or the one with the most free space')
        s['new_games_to'] = v
    elif act != 'list':
        raise ValueError('unknown library action')
    if act in ('add', 'remove', 'newgames'):
        s['library_folders'] = roots
        save_settings(s)
        if act != 'newgames':
            threading.Thread(target=scan_library, daemon=True).start()
    return {**extra, 'libraries': libpaths.describe(GAMES, IMPORT, PROG), 'new_games_to': s.get('new_games_to', '')}


def stop_job(j):
    ""



    j.stopped = True
    sf = getattr(j, 'stopfile', None)
    if sf:
        try:
            open(sf, 'w').write(str(time.time()))
        except OSError:
            pass
    if j.proc:
        kill_tree(j.proc)
    if sf:
        try:
            pids = {int(x) for x in open(sf + '.pids').read().split() if x.isdigit()}
        except OSError:
            pids = set()
        for pid in pids:
            try:
                if IS_WIN:
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True, timeout=20, creationflags=0x08000000)
                else:
                    os.kill(pid, 15)
            except (OSError, subprocess.SubprocessError):
                pass


def kill_tree(proc):
    ""


    try:
        if IS_WIN:
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True, timeout=20,
                           creationflags=0x08000000)
        else:
            import signal
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.terminate()
    except OSError:
        pass


START_LOCK = threading.Lock()
SPEED_KINDS = ('speedtest', 'speedtestall', 'updatespeedall')


def start_job(kind, arg, note=''):
    ""




    with START_LOCK:
        now = time.time()
        for j in list(JOBS.values()):
            if j.status != 'running':
                continue
            if kind in SPEED_KINDS and j.kind in SPEED_KINDS:
                raise ValueError(f'"{j.title}" is already running - stop it first, or wait until it has finished')
            if kind in PLAY_KINDS and j.kind in PLAY_KINDS and (getattr(j, 'arg', None) == arg or now - j.t0 < 10):
                raise ValueError(f'"{j.title}" is already starting - one game window at a time')



            if arg not in (None, '', []) and getattr(j, 'arg', None) == arg:
                if j.kind == kind:
                    return j
                if kind in ('build', 'buildfresh') and j.kind in ('build', 'buildfresh'):
                    raise ValueError(f'"{j.title}" is already running for this game - wait until it has finished')
        j = _start_job(kind, arg, note)
        if j is not None:
            j.arg = arg
        return j


def _start_job(kind, arg, note=''):
    items = {x['path']: x for x in LIB['items']}
    if kind in ('build', 'buildfresh', 'rebuildall') and engine_waiting():
        raise ValueError(ENGINE_WAITING_MSG)
    if kind == 'import':
        it = items.get(arg)
        if not it:
            raise ValueError('unknown disc')
        return Job(kind, f'Import {it["title"]}', [PY, CLI, 'import', arg], ENGINE)
    if kind == 'repair':
        it = items.get(arg)
        if not it or not it.get('disc_missing'):
            raise ValueError('nothing to repair for this game')
        return Job(kind, f'Repair {it["title"]}', [PY, CLI, 'repair', arg, it.get('game', '')], ENGINE)
    if kind in ('build', 'buildfresh'):
        it = items.get(arg)
        if not it or not it['import_dir']:
            raise ValueError('import the disc first')
        if kind == 'buildfresh':
            return Job(kind, f'Rebuild {it["title"]} from scratch', [PY, CLI, 'build', '--fresh'] + (['--disc2', it['disc2_path']] if it.get('disc2_path') else []) + [it['import_dir']], ENGINE)
        d2 = ['--disc2', it['disc2_path']] if it.get('disc2_path') else []
        return Job(kind, f'{"Update" if it["state"] == "built" else "Build"} {it["title"]}', [PY, CLI, 'build'] + d2 + [it['import_dir']], ENGINE)
    if kind == 'n64setup':
        n = LIB.get('n64') or {}
        folder = arg or load_settings().get('n64_dir', '')
        if not n.get('hosts'):
            raise ValueError("build Zelda Collector's Edition (or the Ocarina of Time - Master Quest disc) first - its N64 emulator plays the N64 games")
        if not folder or not os.path.isdir(folder):
            raise ValueError(f'N64 ROM folder not found: {folder}')
        busy = [j for j in JOBS.values() if j.status == 'running' and j.kind in ('n64setup', 'build', 'buildfresh', 'rebuildall')]
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished, then add the N64 games')
        return Job('n64setup', 'Add N64 games', [PY, os.path.join(TOOLS, 'n64lib.py'), 'setup', folder, n['hosts'][0]['import_dir'],
                                                 GAMES, os.path.join(ENGINE, 'n64')], ENGINE)
    if kind == 'move':
        game, _, dest = arg.partition('\n')
        if not re.match(r'^[\w.-]+$', game or '') or not os.path.isdir(GD(game)):
            raise ValueError('unknown game')
        busy = [j for j in JOBS.values() if j.status == 'running']
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished (or stop it), then move the game')
        import gamemove
        pl = gamemove.plan(game, dest)
        if not pl['ok']:
            raise ValueError(pl['why'])
        return Job(kind, f'Move {pl["title"]} to {dest}', [PY, os.path.join(TOOLS, 'gamemove.py'), 'move', game, dest], ENGINE)
    if kind == 'discimage':
        game, _, rest = arg.partition('\n')
        what, _, image = rest.partition('\n')
        if not re.match(r'^[\w.-]+$', game or '') or not os.path.isdir(GD(game)) or what not in ('use', 'off'):
            raise ValueError('unknown game')
        busy = [j for j in JOBS.values() if j.status == 'running']
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished (or stop it), then try again')
        if what == 'off':
            return Job(kind, f'{game}: back to the unpacked copy', [PY, os.path.join(TOOLS, 'discimage.py'), 'off', game], ENGINE)
        if not image or not os.path.isfile(image):
            raise ValueError(f'the disc image is not there: {image or "(none)"}')
        return Job(kind, f'{game}: read from the disc image (test)', [PY, os.path.join(TOOLS, 'discimage.py'), 'use', game, image], ENGINE)
    if kind == 'rebuildall':


        busy = [j for j in JOBS.values() if j.status == 'running' and j.kind not in PLAY_KINDS]
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished (or stop it), then press Update all games again')
        built = [x for x in sorted(LIB['items'], key=lambda x: x['title'].lower()) if x['state'] == 'built' and x['import_dir']]
        if not built:
            raise ValueError('no built games to rebuild')


        todo = built if arg == 'all' else [x for x in built if x.get('stale')]
        if not todo:
            raise ValueError(f'all {len(built)} built games are already up to date with the installed engine - nothing to rebuild '
                             '("Rebuild everything from scratch" converts them all again)')
        todo, nfirst = update_order(todo)
        dirs = [x['import_dir'] for x in todo]
        title = f'Rebuild all games from scratch ({len(dirs)})' if arg == 'all' else f'Update out-of-date games ({len(dirs)} of {len(built)})'
        j = Job(kind, title, [PY, CLI, 'rebuild-all'] + (['--fresh'] if arg == 'all' else []) + ([f'--first={nfirst}'] if nfirst else []) + dirs, ENGINE)
        inplay = {str(p.args[3]) for p in JOBS.values() if p.status == 'running' and p.kind in PLAY_KINDS and len(getattr(p, 'args', [])) > 3}
        j.upd = {**{upd_name(x['import_dir']): ('held' if x.get('game') and x['game'] in inplay else 'wait') for x in todo}, **(getattr(j, 'upd', None) or {})}
        return j
    if kind in ('play', 'record', 'playstate', 'recordstate', 'playclip', 'speedtest', 'prepare'):
        it0 = items.get(arg.rpartition('|')[0] if kind in ('playstate', 'recordstate', 'playclip') and '|' in arg else arg)
        st0 = updating(it0)
        if st0 in ('wait', 'run'):
            uj = next(j for j in JOBS.values() if j.status == 'running' and getattr(j, 'upd', None))
            nd = sum(1 for v in uj.upd.values() if v in ('done', 'failed'))
            raise ValueError(f'{it0["title"]} is {"being updated right now" if st0 == "run" else "waiting for its update"} '
                             f'({nd} of {len(uj.upd)} games done) - it can be played as soon as its own update has finished. '
                             'Games already updated can be played now.')
    if kind in ('play', 'record', 'playstate', 'recordstate', 'playclip'):
        for j in JOBS.values():
            if j.status == 'running' and j.kind in ('menumusic', 'menumusicall', 'songcollect', 'soundtest', 'movietest') and j.proc:
                j.stopped = True
                kill_tree(j.proc)
    if kind in ('play', 'record'):
        it = items.get(arg)
        if not it:
            raise ValueError('unknown disc')
        if it['legacy'] and not it['game']:
            return Job(kind, f'{"Record" if kind == "record" else "Play"} {it["title"]}', [PY, CLI, 'legacy-' + kind], ENGINE)
        if not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'{"Record" if kind == "record" else "Play"} {it["title"]}', [PY, CLI, kind, it['game']], ENGINE)
    if kind == 'playstate':
        disc, _, st = arg.rpartition('|')
        it = items.get(disc)
        if not it or not it['game']:
            raise ValueError('build the game first')
        import savestates
        if not savestates.NAME.match(st):
            raise ValueError('no such save state')
        return Job('play', f'Play {it["title"]} from a save state', [PY, CLI, 'play', it['game'], '--state', st], ENGINE)
    if kind == 'cliprenderall':
        return Job(kind, 'Making waiting clips', [PY, os.path.join(TOOLS, 'clips.py'), 'renderall'], ENGINE)
    if kind == 'sessionkeep':
        p = (arg or '').split('\n')
        if len(p) != 3 or not re.match(r'^[\w.-]+$', p[0]) or not os.path.isdir(GD(p[0])) or not all(re.match(r'^(all|later|none|[1-9]\d{0,2})$', x) for x in p[1:]):
            raise ValueError('unknown game or choice')
        return Job(kind, 'Keeping what you chose from your session', [PY, os.path.join(TOOLS, 'sessionkeep.py')] + p, ENGINE)
    if kind == 'cliprender':
        if not re.match(r'^[\w.-]+$', arg or '') or not os.path.isdir(GD(arg)):
            raise ValueError('unknown game')
        return Job(kind, 'Making your clip', [PY, os.path.join(TOOLS, 'clips.py'), 'render', arg], ENGINE)
    if kind == 'playclip':
        disc, _, cf = arg.rpartition('|')
        it = items.get(disc)
        if not it or not it['game']:
            raise ValueError('build the game first')
        import clips
        cf, _, sec = cf.partition('@')
        if sec:
            if not clips.NAME.match(cf) or not cf.endswith('.mp4') or not re.fullmatch(r'\d+(\.\d+)?(~\d+)?', sec):
                raise ValueError('no such clip')
            sec, _, ld = sec.partition('~')
            if ld and int(ld) not in clips.LEADINS:
                raise ValueError('lead-in: 0, 3, 5, 10, 15 or 20 seconds')
            return Job('play', f'Play {it["title"]} from your clip ({int(float(sec)) // 60}:{int(float(sec)) % 60:02d} into it)',
                       [PY, CLI, 'play', it['game'], '--jumpin', f'{cf}@{sec}' + (f'~{ld}' if ld else '')], ENGINE)
        cf, _, jk = cf.partition('#')
        if not clips.NAME.match(cf) or not cf.endswith('.mp4') or (jk and not jk.isdigit()):
            raise ValueError('no such clip')
        st = cf[:-4] + (f'.j{int(jk)}.state' if jk else '.state')
        return Job('play', f'Play {it["title"]} from your clip', [PY, CLI, 'play', it['game'], '--clipstate', st], ENGINE)
    if kind == 'recordstate':
        disc, _, st = arg.rpartition('|')
        it = items.get(disc)
        if not it or not it['game']:
            raise ValueError('build the game first')
        import savestates
        if not savestates.NAME.match(st):
            raise ValueError('no such save state')
        return Job('record', f'Record {it["title"]} from a save state', [PY, CLI, 'record', it['game'], '--state', st], ENGINE)
    if kind == 'discovery':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Look on the disc of {it["title"]} again', [PY, os.path.join(TOOLS, 'discovery.py'), 'run', it['game'], '--force', 'all'], ENGINE)
    if kind == 'menumusic':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Menu music for {it["title"]}', [PY, os.path.join(TOOLS, 'menumusic.py'), 'make', it['game']]
                   + ([] if getattr(start_job, 'auto', False) else ['--redo']), ENGINE)
    if kind == 'soundexport':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Export the soundtrack of {it["title"]}', [PY, os.path.join(TOOLS, 'menumusic.py'), 'export', it['game'], '--title', it['title']], ENGINE)
    if kind == 'modelsnap':
        g, clip, sec = (arg.split('|') + ['', '', ''])[:3]
        if not re.match(r'^[\w.-]+$', g) or not re.match(r'^[^/\\|]+\.mp4$', clip) or not re.match(r'^\d+(\.\d+)?$', sec):
            raise ValueError('which replay and moment?')
        return Job(kind, f'3D model of {clip} at {int(float(sec)) // 60}:{int(float(sec)) % 60:02d}',
                   [PY, os.path.join(TOOLS, 'capmodel.py'), 'snap', g, clip, sec], ENGINE)
    if kind == 'textures':
        if not re.match(r'^[\w.-]+$', arg) or not os.path.isdir(GD(arg)):
            raise ValueError('which game?')
        return Job(kind, f'Reading the textures of {arg}', [PY, os.path.join(TOOLS, 'hdauto.py'), 'collect', arg], ENGINE)
    if kind == 'movietest':
        it = items.get(arg) or next((x for x in items.values() if x.get('game') == arg), None)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Movies of {it["title"]} through the game\'s own player', [PY, os.path.join(TOOLS, 'movietest.py'), 'run', it['game']], ENGINE)
    if kind == 'soundtest':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Sound test: every song of {it["title"]}', [PY, os.path.join(TOOLS, 'soundtest.py'), 'run', it['game']], ENGINE)
    if kind == 'songcollect':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Collect songs for {it["title"]}', [PY, os.path.join(TOOLS, 'songcollect.py'), 'run', it['game'], '--menu'], ENGINE)
    if kind == 'menumusicall':
        busy = [j for j in JOBS.values() if j.status == 'running' and j.kind not in ('artwork',)]
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished (or stop it), then press it again')
        return Job(kind, 'Menu music for all games', [PY, os.path.join(TOOLS, 'menumusic.py'), 'all'], ENGINE)
    if kind == 'importcheats':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Import cheats for {it["title"]}', [PY, os.path.join(TOOLS, 'importcheats.py'), it['game']], ENGINE)
    if kind == 'speedtest':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Speed test {it["title"]}', [PY, CLI, 'speedtest', it['game']], ENGINE)
    if kind == 'prepare':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        busy = [j for j in JOBS.values() if j.status == 'running' and j.kind in ('play', 'record', 'speedtest', 'speedtestall', 'updatespeedall', 'prepare', 'prepareall', 'build', 'buildfresh', 'rebuildall')]
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished, then press Prepare shaders again')
        return Job(kind, f'Prepare shaders for {it["title"]}', [PY, CLI, 'prepare', it['game']], ENGINE)
    if kind == 'speedtestall':
        busy = [j for j in JOBS.values() if j.status == 'running']
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished (or stop it), then press Speed test all games again')
        gl = [x['game'] for x in sorted(LIB['items'], key=lambda x: x['title'].lower()) if x['state'] == 'built' and x['game']]
        if not gl:
            raise ValueError('no built games yet')
        return Job(kind, f'Speed test all games ({len(gl)})', [PY, CLI, 'speedtest-all'] + gl, ENGINE)
    if kind == 'updatespeedall':
        busy = [j for j in JOBS.values() if j.status == 'running']
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished (or stop it), then press it again')
        built = [x for x in sorted(LIB['items'], key=lambda x: x['title'].lower()) if x['state'] == 'built' and x['import_dir'] and x['game']]
        if not built:
            raise ValueError('no built games yet')
        dirs = [x['import_dir'] for x in update_order([x for x in built if x.get('stale')])[0]]
        j = Job(kind, f'Update {len(dirs)} game(s), then Speed test all {len(built)}', [PY, CLI, 'update-then-speedtest'] + dirs + ['--'] + [x['game'] for x in built], ENGINE)
        j.upd = {**{upd_name(d): 'wait' for d in dirs}, **(getattr(j, 'upd', None) or {})}
        return j
    if kind == 'prepareall':
        busy = [j for j in JOBS.values() if j.status == 'running']
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished (or stop it), then press Prepare shaders for all games again')
        gl = [x['game'] for x in sorted(LIB['items'], key=lambda x: x['title'].lower()) if x['state'] == 'built' and x['game']]
        if not gl:
            raise ValueError('no built games yet')
        return Job(kind, f'Prepare shaders for all games ({len(gl)})', [PY, CLI, 'prepare-all'] + gl, ENGINE)
    if kind == 'dolphinbring':
        gl = arg if isinstance(arg, list) else [arg]
        gl = [g for g in gl if isinstance(g, str) and re.match(r'^[\w.-]+$', g) and os.path.isdir(GD(g))]
        if not gl:
            raise ValueError('no built game to bring Dolphin\'s saves / HD textures into')
        t = f'Bring in from Dolphin: {next((x["title"] for x in LIB["items"] if x.get("game") == gl[0]), gl[0])}' if len(gl) == 1 \
            else f'Bring in from Dolphin ({len(gl)} games)'
        return Job(kind, t, [PY, os.path.join(TOOLS, 'dolphinbring.py'), 'bring'] + gl, ENGINE)
    if kind == 'hdimportpack':
        a = arg if isinstance(arg, dict) else {}
        it = items.get(a.get('path', ''))
        pack = str(a.get('pack', ''))
        if not it or not it['game']:
            raise ValueError('build the game first')
        if not pack or not os.path.exists(pack):
            raise ValueError('that pack is not there any more')
        return Job('hdimport', f'HD textures for {it["title"]}', [PY, CLI, 'hdimport', it['game'], pack], ENGINE)
    if kind == 'hdimport':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'HD textures for {it["title"]}', [PY, CLI, 'hdimport', it['game']], ENGINE)
    if kind == 'hdquality':
        a = arg if isinstance(arg, dict) else {}
        it = items.get(a.get('path', ''))
        q = a.get('quality')
        if not it or not it['game']:
            raise ValueError('build the game first')
        if q not in ('standard', 'best'):
            raise ValueError('quality must be standard or best')
        busy = [j for j in JOBS.values() if j.status == 'running' and j.kind in ('play', 'record', 'hdimport', 'hdauto', 'hdquality')]
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished, then choose the quality again')
        return Job(kind, f'HD textures at {q.title()} quality for {it["title"]}', [PY, CLI, 'hdquality', it['game'], q], ENGINE)
    if kind == 'hdauto':
        a = arg if isinstance(arg, dict) else {'path': arg}
        it = items.get(a.get('path', ''))
        if not it or not it['game']:
            raise ValueError('build the game first')
        busy = [j for j in JOBS.values() if j.status == 'running' and j.kind in ('play', 'record', 'speedtest', 'speedtestall', 'updatespeedall', 'prepare', 'prepareall', 'build', 'buildfresh', 'rebuildall', 'hdimport', 'hdauto', 'hdquality')]
        if busy:
            raise ValueError(f'wait until "{busy[0].title}" has finished, then press Make HD textures again')
        return Job(kind, f'Make HD textures for {it["title"]}', [PY, CLI, 'hdauto', it['game']] + (['--all'] if a.get('all') else []) + (['--force'] if a.get('force') else []), ENGINE)
    if kind == 'send':
        it = items.get(arg)
        if not it or not it['game']:
            raise ValueError('build the game first')
        return Job(kind, f'Send {it["title"]} to the developer', [PY, CLI, 'send', it['game']] + (['--note', note] if note.strip() else []), ENGINE)
    if kind == 'migrate':
        it = items.get(arg)
        if not it or not it['legacy']:
            raise ValueError('only the hand-built NightFire install can be moved')
        return Job(kind, 'Move hand-built NightFire to NightFireByHand', [PY, CLI, 'migrate-nightfire'], ENGINE)
    if kind == 'artwork':
        sel = [items[arg]] if arg in items else list(items.values())
        ids = {}
        for it in sel:
            if it.get('id') and re.match(r'^[A-Z0-9]{6}$', it['id']):
                ids.setdefault(it['id'], it['id'] + ':' + urllib.parse.quote(it.get('title', ''), safe=''))
            elif it.get('id') and re.match(r'^N64-[A-Z0-9]{4}$', it['id']):
                ids.setdefault(it['id'], it['id'].replace('-', '') + ':' + urllib.parse.quote(it.get('title', ''), safe=''))
        if not ids:
            raise ValueError('no discs in the library yet')
        args = [PY, os.path.join(TOOLS, 'artwork.py'), 'fetch', PROG, '--ids', ','.join(ids.values())]
        if arg == 'force':
            args.append('--force')
        return Job(kind, 'Download artwork and descriptions' if len(ids) > 1 else f'Artwork for {sel[0]["title"]}', args, ENGINE)
    if kind == 'report':
        return Job(kind, 'Report for the developer', [PY, CLI, 'report'], ENGINE)
    if kind == 'setup':
        return Job(kind, 'Engine self-test', [PY, os.path.join(TOOLS, 'setup_sentinel.py'), 'install'], ENGINE)
    if kind == 'survey':
        g = gciso_path()
        roms = load_settings().get('roms_dir', '')
        if not g or not os.path.isdir(roms):
            raise ValueError('set the ROMS folder in Settings first')
        os.makedirs(os.path.join(PROG, 'survey'), exist_ok=True)
        return Job(kind, 'Survey the library', [g, 'survey', roms, os.path.join(PROG, 'survey', 'library.csv')], PROG)
    if kind == 'scan':
        return Job(kind, 'Rescan the library', [PY, '-c', 'pass'], ENGINE)
    raise ValueError(f'unknown action {kind}')



def log_files():
    cands = [('Sentinel', LOG), ('Setup', os.path.join(ENGINE, 'setup_log.txt'))]
    for g in ported_games().values():
        cands.append((f'{g.get("short_title") or g["name"]} (last run)', os.path.join(GD(g['name']), f'{g["name"]}_log.txt')))
    cands.append(('NightFire (Play NightFire.bat)', os.path.join(PROG, 'nightfire_log.txt')))

    cands += [('Speed test results', os.path.join(PROG, 'support', 'bench.txt')),
              ('Speed test history', os.path.join(PROG, 'support', 'bench_history.txt'))]
    for g in ported_games().values():
        t = g.get('short_title') or g['name']
        cands += [(f'{t} (pre-flight scan)', os.path.join(GD(g['name']), 'preflight.txt')),
                  (f'{t} (HD texture import)', os.path.join(GD(g['name']), 'hdtex', 'hdtex_report.txt'))]
    out = []
    for name, p in cands:
        if os.path.exists(p):
            out.append({'name': name, 'path': p, 'size': os.path.getsize(p), 'mtime': os.path.getmtime(p)})
    return out


def tail(p, n=200):
    try:
        with open(p, 'rb') as f:
            f.seek(max(0, os.path.getsize(p) - 200_000))
            return '\n'.join(f.read().decode('utf-8', errors='replace').splitlines()[-n:])
    except OSError as e:
        return str(e)


GROUP_TITLES = [('card', 'Game card'), ('picture', 'Picture'), ('display', 'Display'), ('speed', 'Speed'), ('sound', 'Sound'),
                ('speakers', 'Speakers'), ('recording', 'Recording'), ('saves', 'Saves'), ('advanced', 'Advanced')]


def manual_page():
    ""


    import html as _h
    import sentinel_settings
    page = open(os.path.join(TOOLS, 'manual', 'manual.html'), encoding='utf-8').read()
    rows = sentinel_settings.as_json()
    tag = re.compile(r'\s*\((?:v\d+\.\d+[a-z]*\d*)(?:[^()]*)\)|\s*\bv\d+\.\d+[a-z]*\d*:?\s*')
    out = []
    known = [g for g, _ in GROUP_TITLES]
    for g, title in GROUP_TITLES + [(x, x.title()) for x in sorted({r.get('group') or '' for r in rows} - set(known)) if x]:
        items = [r for r in rows if (r.get('group') or '') == g]
        if not items:
            continue
        out.append(f'<h3>{_h.escape(title)}</h3>\n<dl>')
        for r in items:
            hp = tag.sub(' ', r.get('help') or '').strip()
            hp = re.sub(r'\s{2,}', ' ', hp).replace(' .', '.').replace('( ', '(')
            ch = ', '.join(c['text'] for c in r.get('choices') or [] if c.get('text'))
            out.append(f'<dt>{_h.escape(r["label"])}</dt><dd>{_h.escape(hp)}' + (f' <i>Choices: {_h.escape(ch)}.</i>' if ch else '') + '</dd>')
        out.append('</dl>')
    return page.replace('<!--SETTINGS-->', '\n'.join(out))


def knowledge_list():
    k = os.path.join(ENGINE, 'knowledge')
    if not os.path.isdir(k):
        return []
    out = []
    for f in sorted(os.listdir(k)):
        if f.endswith('.md'):
            title = f[:-3].split('_', 1)[-1].replace('_', ' ').capitalize()
            try:
                for l in open(os.path.join(k, f), encoding='utf-8', errors='replace'):
                    if l.startswith('# '):
                        title = l[2:].strip()
                        break
            except OSError:
                pass
            out.append({'file': f, 'title': title})
    return out






UPDATE = {'offer': None, 'state': 'idle', 'pct': 0, 'error': '', 'asked': 0.0}
UPDATE_LOCK = threading.Lock()


def update_release():
    return os.environ.get('SENTINEL_RELEASE') or selfupdate.release_of(ENGINE)


def update_check(force=False):
    ""
    mine = update_release()
    if not mine or not ui_settings().get('update_check', True):
        UPDATE['offer'] = None
        return None
    cache = os.path.join(PROG, 'cache', 'update_check.json')
    try:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
    except OSError:
        pass
    off = selfupdate.check(mine, cache, force=force)
    if not ui_settings().get('update_check', True):
        off = None
    if (off or {}).get('version') != (UPDATE['offer'] or {}).get('version'):
        log('app: update check - ' + (f"release {off['version']} is out (this is {mine})" if off else f'this is the newest release ({mine})'))
    UPDATE['offer'] = off
    UPDATE['asked'] = time.time()
    return off


def update_watch():
    while True:
        try:
            if UPDATE['state'] in ('idle', 'error'):
                update_check()
        except Exception as e:
            log(f'app: update check failed: {type(e).__name__}: {e}')
        time.sleep(3600)


def update_fetch():
    off = UPDATE['offer']
    try:
        selfupdate.download(off, PROG, lambda got, size: UPDATE.__setitem__('pct', int(got * 100 / max(size, 1))))
        UPDATE.update(state='ready', pct=100, error='')
        log(f"app: update {off['version']} downloaded and checked (engine.zip, {off['size']} bytes) - installed at the restart")
    except selfupdate.UpdateError as e:
        UPDATE.update(state='error', error=str(e))
        log(f'app: update not downloaded: {e}')
    except Exception as e:
        UPDATE.update(state='error', error='the update could not be downloaded: try again')
        log(f'app: update download failed: {type(e).__name__}: {e}')


def update_brief():
    off = UPDATE['offer']
    if not off and UPDATE['state'] != 'ready':
        return None
    return {'version': (off or {}).get('version', ''), 'size': (off or {}).get('size', 0), 'page': (off or {}).get('page', selfupdate.PAGE),
            'direct': bool((off or {}).get('sha256')), 'state': UPDATE['state'], 'pct': UPDATE['pct'], 'error': UPDATE['error']}


def engine_version():
    try:
        return open(os.path.join(ENGINE, 'VERSION'), encoding='utf-8').read().strip()
    except OSError:
        return 'development tree'



class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json'):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def gallery_file(self, parts, version):
        ""




        if len(parts) < 2 or not re.match(r'^[\w.-]+$', parts[0]) or not os.path.isdir(GD(parts[0])):
            return self.send(404, {})
        w = os.path.join(GD(parts[0]), 'hdauto'); orig = os.path.join(w, 'orig'); ai = os.path.join(w, 'judged')
        if parts[1:] == ['list']:
            names = sorted(f for f in (os.listdir(orig) if os.path.isdir(orig) else []) if f.startswith('tex1_') and f.endswith('.png'))
            try:
                art = {x.strip() for x in open(os.path.join(w, 'art.txt'), encoding='utf-8')}
            except OSError:
                art = None



                if names:
                    gallery_art_soon(parts[0])
            gal = {}
            try:
                gal = dict(x.rstrip('\n').split('\t', 1) for x in open(os.path.join(w, 'gallery.txt'), encoding='utf-8') if '\t' in x)
            except (OSError, ValueError):
                pass
            try:
                sig = open(os.path.join(w, 'art.sig'), encoding='utf-8').read().strip()
            except OSError:
                sig = ''
            try:
                import hdauto as _ha
                if art is not None and names and sig != _ha.GALLERY_SIG:
                    gallery_art_soon(parts[0], once=True)
            except Exception:
                pass
            aiset = set(os.listdir(ai)) if os.path.isdir(ai) else set()
            hdset = set(os.listdir(os.path.join(w, 'hd'))) if os.path.isdir(os.path.join(w, 'hd')) else set()
            packset = gallery_pack_keys(parts[0])
            try:
                import hdauto
                order = {n: i for i, n in enumerate(hdauto.seen_first(parts[0], names))}
            except Exception:
                order = {}
            out = []
            for n in names:
                m = re.match(r'^tex1_(\d+)x(\d+)_', n)
                if m:
                    k = dolphin_key(n)
                    out.append({'n': n, 'w': int(m.group(1)), 'h': int(m.group(2)), 'ai': n in aiset, 'art': bool(art and n in art), 'gal': gal.get(n, ''),
                                'aiq': n in hdset and n not in aiset,
                                'pack': bool(k and (k['tex'], k['w'], k['h'], k['fmt']) in packset),
                                'seen': order.get(n, 10 ** 6)})
            running = any(j.kind == 'textures' and j.status == 'running' and parts[0] in j.title for j in JOBS.values()) \
                or parts[0] in GALLERY_ART_BUSY


            flip = False
            try:
                import discmodel
                L = json.load(open(os.path.join(GD(parts[0]), 'launch.json'), encoding='utf-8'))
                files = L['args'][2] if len(L['args']) > 2 else ''
                flip = bool(files and os.path.isdir(files) and discmodel.paks(files))
            except (OSError, ValueError, KeyError, IndexError):
                pass
            try:
                import hdpick
                hdpick.GD = GD
                picks = {k: v['use'] for k, v in hdpick.load(parts[0]).items()}
                edits = len(hdpick.edited(PROG, parts[0]))
            except Exception:
                picks, edits = {}, 0
            td = os.path.join(GD(parts[0]), 'hdpick_try')
            try:
                hdpick.split_tries(parts[0])
            except Exception:
                pass
            tries = set(os.listdir(td)) if os.path.isdir(td) else set()
            td1 = os.path.join(GD(parts[0]), 'hdpick_try1')
            tries1 = set(os.listdir(td1)) if os.path.isdir(td1) else set()
            for t in out:
                if t['n'] in tries1:
                    t['ai1'] = True
                    try:
                        sp1 = open(os.path.join(td1, t['n'] + '.src'), encoding='utf-8').read().split()
                        t['ai1scale'] = sp1[2] if len(sp1) > 2 else ''
                    except OSError:
                        pass
                if t['n'] in picks:
                    t['pick'] = picks[t['n']]
                if t['n'] in tries:
                    t['try'] = True
                    if t['n'] + '.src' in tries:
                        try:
                            sp = open(os.path.join(td, t['n'] + '.src'), encoding='utf-8').read().split()
                            t['trysrc'] = sp[0] if sp else 'orig'; t['trymodel'] = sp[1] if len(sp) > 1 else 'second'
                            t['tryscale'] = sp[2] if len(sp) > 2 else ''
                        except OSError:
                            pass
            try:
                import hdauto as _ha
                noisy = _ha.noise_left(parts[0], orig)
            except Exception:
                noisy = False
            return self.send(200, {'textures': out, 'art_known': art is not None, 'running': running, 'flip': flip, 'edits': edits, 'noisy': noisy})
        if len(parts) == 3 and parts[1] == 'hd' and re.match(r'^tex1_[\w.-]+\.png$', parts[2]):
            import discmodel, hdtex
            k = dolphin_key(parts[2])
            hit = discmodel.hd_find(hdtex.mode_dirs(parts[0], 'pack', GAMES), {'tex': f"{k['tex']:016x}", 'w': k['w'], 'h': k['h'],
                                    'fmt': k['fmt'], 'tlut': f"{k['tlut']:016x}"}) if k else None
            if not hit:
                return self.send(404, {})
            codec, w, h, data = hit
            return self.send(200, struct.pack('<4sIII', b'SDHD', codec, w, h) + data, 'application/octet-stream')
        if len(parts) == 3 and parts[1] == 'img' and re.match(r'^tex1_[\w.-]+\.png$', parts[2]):
            if version == 'ai' and os.path.isfile(os.path.join(GD(parts[0]), 'hdpick_try1', parts[2])):
                ai = os.path.join(GD(parts[0]), 'hdpick_try1')
            elif version == 'ai' and not os.path.isfile(os.path.join(ai, parts[2])):
                ai = os.path.join(w, 'hd')
            p = os.path.join(ai if version == 'ai' else os.path.join(GD(parts[0]), 'hdpick') if version == 'mine'
                             else os.path.join(GD(parts[0]), 'hdpick_try') if version == 'try' else orig, parts[2])
            if not os.path.isfile(p):
                return self.send(404, {})
            return self.send(200, open(p, 'rb').read(), 'image/png')
        return self.send(404, {})

    def dmodel_file(self, parts):
        ""


        import discmodel
        if parts == ['view.js']:
            return self.send(200, open(os.path.join(TOOLS, 'discmodel_view.js'), encoding='utf-8').read(), 'text/javascript; charset=utf-8')
        if len(parts) < 2 or not re.match(r'^[\w.-]+$', parts[0]):
            return self.send(404, {})
        try:
            L = json.load(open(os.path.join(GD(parts[0]), 'launch.json'), encoding='utf-8'))
            files = L['args'][2] if len(L['args']) > 2 else ''
        except (OSError, ValueError, KeyError, IndexError):
            files = ''





        mdir = os.path.join(GD(parts[0]), 'models')
        if parts[1:] == ['favs']:
            return self.send(200, dmodel_favs(parts[0]))
        if parts[1:] == ['meta']:
            return self.send(200, dmodel_meta(parts[0]))
        if parts[1:] == ['proof']:
            import gamedraw
            try:
                return self.send(200, gamedraw.proof_any(parts[0]))
            except (OSError, ValueError) as e:
                log(f'proof {parts[0]}: {e}'); return self.send(200, {'models': {}, 'moves': {}})
        if parts[1:] == ['sfx']:
            return self.send(200, dmodel_sfx(parts[0], files))
        if len(parts) == 3 and parts[1] == 'sfx' and re.match(r'^[a-z0-9_]{1,24}_\d{1,4}\.wav$', parts[2]):
            import melsnd
            sd = os.path.join(GD(parts[0]), 'models', '_sounds'); f = os.path.join(sd, 'snd_' + parts[2])
            if not os.path.isfile(f):
                bank, idx = parts[2][:-4].rsplit('_', 1)
                try:
                    if bank.startswith('sc2_'):
                        import sc2model
                        b = sc2model.wav(files, f'{bank}:{int(idx)}')
                    elif re.match(r'^jw\d+$', bank):
                        import jaudiowaves
                        T = jaudio_tables(files)
                        b = jaudiowaves.wav(files, f'{T[int(bank[2:])]["archive"]}:{int(idx)}', T)
                        if not b:
                            raise ValueError('not decodable')
                    else:
                        b = melsnd.wav(files, f'{bank}:{int(idx)}')
                except Exception as ex:
                    log(f'soundboard {parts[0]}/{parts[2]}: {type(ex).__name__}: {ex}')
                    return self.send(404, {})
                os.makedirs(sd, exist_ok=True); open(f, 'wb').write(b)
            return self.send(200, open(f, 'rb').read(), 'audio/wav')
        if parts[1:] == ['texuse']:
            return self.send(200, dmodel_texuse(parts[0]))
        if len(parts) == 3 and parts[2] == 'thumb.png' and re.match(r'^[\w.-]+$', parts[1]):
            tp = os.path.join(mdir, parts[1], 'thumb.png')



            if not os.path.isfile(tp):
                return self.send(404, {})
            return self.send(200, open(tp, 'rb').read(), 'image/png')
        import capmodel
        snaps = []
        for f in capmodel.frames(parts[0]):
            try:
                mj = json.load(open(os.path.join(GD(parts[0]), 'models', f, 'model.json'), encoding='utf-8'))
            except (OSError, ValueError):
                continue
            snaps.append({'name': f, 'title': mj.get('name', f), 'id': 'frame', 'kind': 'frame', 'group': 'Scenes from your replays'})
        if parts[1:] == ['list']:
            out = list(reversed(snaps))
            if files and os.path.isdir(files):



                for n, t, g in discmodel.models_all(files):
                    out.append({'name': n, 'title': t, 'id': n, 'group': g})
                    v = discmodel.suit_variant(n)
                    if v:
                        out[-1].update(base='suit:' + v[0], btitle=v[0], variant=v[1], vkind='Suit')
                key = (files, int(os.path.getmtime(files)))
                if DMODEL_LIST.get(parts[0], (None,))[0] != key:
                    import j3dmodel, haldat, gmamodel
                    more = [{'name': i, 'title': j3dmodel.title(arc, nm), 'id': i, 'kind': 'j3d', 'group': j3dmodel.group(arc, nm)} for i, arc, nm in j3dmodel.models(files)]
                    for m in more:
                        if m['id'].startswith('j3d_kart_'):
                            m.update(base='kart:all', btitle='Kart', variant=m['title'][7:], vkind='Kart')
                    try:
                        import melsnd
                        CRY = melsnd.pokemon_cries(files)
                    except Exception as ex:
                        log(f'pokemon cries: {type(ex).__name__}: {ex}'); CRY = {}
                    SWP = {}
                    for i, rel, n in haldat.models(files):
                        m = {'name': i, 'title': haldat.title(rel, n), 'id': i, 'kind': 'hal', 'group': haldat.group(rel, n)}
                        if re.match(r'Pl[A-Z][a-z]', os.path.basename(rel)):
                            pk = os.path.basename(rel)[:4]
                            if pk not in SWP:
                                SWP[pk] = len(haldat.part_swaps(files, rel, 999))
                            if SWP[pk]:
                                m['swaps'] = SWP[pk]
                        if n.startswith('item3_') and CRY.get(int(n[6:])):
                            m['cry'] = [k.replace(':', '_') for k in CRY[int(n[6:])]]
                        v = haldat.variant(rel, n)
                        if v:
                            m.update(base='hal:' + v[0], btitle=v[0], variant=v[1], vkind='Outfit')
                        more.append(m)
                    more += [{'name': i, 'title': n, 'id': i, 'kind': 'gma', 'group': gmamodel.group(rel, n)} for i, rel, n in gmamodel.models(files)]
                    import hsfmodel
                    more += [{'name': i, 'title': n, 'id': i, 'kind': 'hsf', 'group': hsfmodel.group(rel)} for i, rel, n in hsfmodel.models(files)]
                    import pikminmod
                    more += [{'name': i, 'title': n, 'id': i, 'kind': 'pkm', 'group': pikminmod.group(rel)} for i, rel, n in pikminmod.models(files)]
                    import ttydmodel
                    more += [{'name': i, 'title': n, 'id': i, 'kind': 'ttyd', 'group': ttydmodel.group(n)} for i, rel, n in ttydmodel.models(files)]
                    import sc2model
                    for e in sc2model.entries(files):
                        m = {'name': e['id'], 'title': e['title'], 'id': e['id'], 'kind': 'sc2', 'group': e['group']}
                        m.update({k: e[k] for k in ('base', 'btitle', 'variant', 'vkind', 'weapons', 'wnames') if k in e})
                        more.append(m)
                    import hunterjam
                    HM = hunterjam.models(files)
                    HW = sorted(hunterjam.weapons(files)) if HM else []
                    for i, rel, p in HM:
                        m = {'name': i, 'title': hunterjam.title(rel, p), 'id': i, 'kind': 'hvs', 'group': hunterjam.group(rel, p)}
                        if HW and p.upper().startswith('HUNTERS/') and p.endswith('/' + hunterjam.ACTOR):
                            m['weapons'] = HW
                            m['wkind'] = {w: hunterjam.WEAPON_KIND.get(w, '') for w in HW}
                        more.append(m)
                    import eaglmodel
                    for i, rel, mem, n in eaglmodel.models(files):
                        t, g = eaglmodel.title(rel, mem, n, files), eaglmodel.group(rel, mem, n)
                        P = eaglmodel.paints(files, rel) if g in ('Cars', 'Traffic') else []
                        more.append({'name': i, 'title': t, 'id': i, 'kind': 'eagl', 'group': g})
                        if P:
                            SW = eaglmodel.paint_swatches(files, rel)
                            lab_ = lambda c, lab: SW[c][1] if c in SW and SW[c][1] else lab
                            more[-1].update(base=i, btitle=t, variant=lab_(*P[0]), vkind='Paint')
                            if P[0][0] in SW:
                                more[-1]['swatch'] = SW[P[0][0]][0]
                            more += [dict({'name': f'{i}_p{c}', 'title': f'{t} - paint {lab_(c, lab)}', 'id': f'{i}_p{c}', 'kind': 'eagl', 'group': g,
                                           'base': i, 'btitle': t, 'variant': lab_(c, lab), 'vkind': 'Paint'}, **({'swatch': SW[c][0]} if c in SW else {}))
                                     for c, lab in P[1:]]
                    import nfsumodel
                    NP = nfsumodel.paints(files)
                    NPL = [[k, '#%02x%02x%02x' % rgb] for _h, k, _l, rgb in NP]
                    for i, rel, c in nfsumodel.models(files):
                        m = {'name': i, 'title': nfsumodel.title(rel, c), 'id': i, 'kind': 'nfsu', 'group': nfsumodel.group(rel, c)}
                        if NPL:
                            f = nfsumodel.car_paint(files, c)
                            m.update(paints=NPL, paint=next((k for k, q in enumerate(NP) if q[0] == f), 0))
                        try:
                            T = nfsumodel.trims(nfsumodel.solids(open(os.path.join(files, rel), 'rb').read()))
                            if any(T.values()):
                                m['trim'] = T
                        except (OSError, ValueError, struct.error):
                            pass
                        more.append(m)
                    import edbmodel
                    try:
                        more += [{'name': i, 'title': t, 'id': i, 'kind': 'edb', 'group': g} for i, _l, _c, t, g in edbmodel.models(files)]
                    except (OSError, ValueError, struct.error):
                        pass
                    import rlmodel
                    try:
                        more += rlmodel.entries(files)
                    except (OSError, ValueError, struct.error, rlmodel.zlib.error):
                        pass
                    import nudmodel
                    try:
                        more += nudmodel.entries_list(files)
                    except (OSError, ValueError, struct.error):
                        pass
                    DMODEL_LIST[parts[0]] = (key, sorted(more, key=lambda m: m['title'].lower()))
                out += DMODEL_LIST[parts[0]][1]
                if not load_settings().get('models_prepare_off'):
                    dmodel_prepare(parts[0], files, [m['id'] for m in DMODEL_LIST[parts[0]][1] if '_p' not in m['id'][5:]])
            return self.send(200, out)
        if len(parts) == 3 and parts[2] == 'fresh' and re.match(r'^[\w.-]+$', parts[1]):
            d_ = os.path.join(GD(parts[0]), 'models', parts[1])
            return self.send(200, {'fresh': (parts[0], parts[1]) not in DMODEL_PREP['want'] and reader_fresh(parts[1], os.path.join(d_, 'model.json'))})
        if not parts[1].startswith('frame_') and (not files or not os.path.isdir(files)):
            return self.send(404, {})
        if len(parts) == 3 and re.match(r'^[\w.-]+$', parts[1]) and re.match(MODEL_FILE_RE, parts[2]):
            d = os.path.join(GD(parts[0]), 'models', parts[1])
            try:
                mj0 = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
                fresh = 'tex_keys' in mj0 and reader_fresh(parts[1], mj0)
            except (OSError, ValueError):
                fresh = False; mj0 = None
            if not fresh and parts[1].startswith('frame_'):
                return self.send(404, {})
            DMODEL_PREP['last'] = time.time()



            stale_now = (not fresh and isinstance(mj0, dict) and 'tex_keys' in mj0 and mj0.get('bin')
                         and os.path.isfile(os.path.join(d, 'model.bin')))
            if stale_now:
                dmodel_refresh(parts[0], files, parts[1], d)
            if not fresh and not stale_now:
                try:
                    with DMODEL_PREP['lock']:
                        dmodel_extract(files, parts[1], d)
                except Exception as ex:
                    log(f'disc model {parts[0]}/{parts[1]}: {type(ex).__name__}: {ex}')
                    return self.send(404, {'error': str(ex)})



            if parts[2] in ('model.json', 'model.bin'):
                try:
                    import modelpack
                    modelpack.pack(d)
                except (OSError, ValueError, struct.error) as ex:
                    log(f'disc model {parts[0]}/{parts[1]}: pack: {ex}')
                if parts[2] == 'model.bin':
                    f = os.path.join(d, 'model.bin')
                    return self.send(200, open(f, 'rb').read(), 'application/octet-stream') if os.path.isfile(f) else self.send(404, {})
            if parts[2] in ('model.json', 'hd.json') or parts[2].startswith('hd_'):
                try:
                    m = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
                except (OSError, ValueError):
                    return self.send(404, {})
                import hdtex





                mdirs = {'': hdtex.mode_dirs(parts[0], '1', GAMES), 'ai': hdtex.mode_dirs(parts[0], 'ai', GAMES),
                         'pack': hdtex.mode_dirs(parts[0], 'pack', GAMES)}
                mine = os.path.join(GD(parts[0]), hdtex.LAYERS['mine'])
                picks = hdtex.layer(parts[0], 'mine', GAMES) is not None
                mdirs['mine'] = [mine] if picks else []



                for md, gm in GAME_HD_MODES.items():
                    L_ = hdtex.mode_dirs(parts[0], gm, GAMES)
                    mdirs[md] = ([mine] if picks else []) + L_ if L_ else []


                try_layer_fresh(parts[0])
                trys = hdtex.layer(parts[0], 'try', GAMES) is not None
                mdirs['gtry'] = [os.path.join(GD(parts[0]), hdtex.LAYERS['try'])] + mdirs['ai'] if trys else []
                keys = m.get('tex_keys') or {}
                kept = set()
                if mdirs['mine']:
                    import hdpick
                    kept = {n for n, p in hdpick.load(parts[0]).items() if p.get('use') == 'orig'}
                    if kept:
                        keys_m = {t: k for t, k in keys.items() if k and tex_dolphin_name(k) not in kept}
                    else:
                        keys_m = keys
                else:
                    keys_m = keys
                if parts[2] in ('model.json', 'hd.json'):
                    dirs = mdirs['']
                    m['hd'] = [t for t, k in keys.items() if dirs and discmodel.hd_has(dirs, k)]
                    m['hdm'] = {md: [t for t, k in (keys_m if md == 'mine' or md in GAME_HD_MODES else keys).items() if mdirs[md] and discmodel.hd_has(mdirs[md], k)]
                                for md in ('ai', 'pack', 'mine') + tuple(GAME_HD_MODES) + ('gtry',) if mdirs[md]}



                    m['hds'] = {md: hd_stamp(dd, ','.join(sorted(kept)) if md == 'mine' or md in GAME_HD_MODES else '') for md, dd in mdirs.items() if dd}
                    if parts[2] == 'hd.json':
                        return self.send(200, {k: m[k] for k in ('hd', 'hdm', 'hds')})
                    if stale_now:
                        m['stale'] = True
                    return self.send(200, m)
                mm = re.match(r'^hd_([0-9a-f]{4,8})(?:_(ai|pack|mine|gfill|gpack|gai|gtry))?\.bin$', parts[2])
                if not mm:
                    return self.send(404, {})
                md = mm.group(2) or ''
                dirs = mdirs[md]
                k = (keys_m if md == 'mine' or md in GAME_HD_MODES else keys).get(mm.group(1))
                got = discmodel.hd_find(dirs, k) if k and dirs else None
                if not got:
                    return self.send(404, {})
                codec, w, h, data = got
                return self.send(200, struct.pack('<4sIII', b'SDHD', codec, w, h) + data, 'application/octet-stream')
            if parts[2].startswith('snd_'):


                import melsnd
                sd = os.path.join(GD(parts[0]), 'models', '_sounds'); f = os.path.join(sd, parts[2])
                if not os.path.isfile(f):
                    bank, idx = parts[2][4:-4].rsplit('_', 1)
                    try:
                        b = melsnd.wav(files, f'{bank}:{int(idx)}')
                    except Exception as ex:
                        log(f'move sound {parts[0]}/{parts[2]}: {type(ex).__name__}: {ex}')
                        return self.send(404, {})
                    os.makedirs(sd, exist_ok=True); open(f, 'wb').write(b)
                return self.send(200, open(f, 'rb').read(), 'audio/wav')
            if parts[2] == 'flat.json':
                import modelpack
                try:
                    return self.send(200, modelpack.unpack(d))
                except (OSError, ValueError) as ex:
                    log(f'flat {parts[0]}/{parts[1]}: {ex}'); return self.send(404, {})
            if parts[2] == 'moves.json' or parts[2].startswith('move_'):



                if parts[1].startswith('hvs_'):
                    return self.hunter_moves(parts, d, files)
                if parts[1].startswith('rl_') and not parts[1].startswith('rl_l'):
                    return self.rl_moves(parts, d, files)
                if parts[1].startswith('sc2_'):
                    return self.sc2_moves(parts, d, files)
                if not parts[1].startswith('hal_'):
                    return self.send(200, []) if parts[2] == 'moves.json' else self.send(404, {})
                import halanim, haldat
                try:
                    m = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
                except (OSError, ValueError):
                    return self.send(404, {})
                if not m.get('skel'):
                    return self.send(200, []) if parts[2] == 'moves.json' else self.send(404, {})
                ml = os.path.join(d, 'moves.json')
                try:
                    old = json.load(open(ml, encoding='utf-8'))
                    stale = bool(old) and ('charge' not in old[0] or 'fx' not in old[0])
                except (OSError, ValueError):
                    stale = True
                if stale:
                    bid = parts[1][:-4] if parts[1].endswith('.all') else parts[1]
                    rel, root = next(((r, n_) for i, r, n_ in haldat.models(files) if i == bid), (None, None))
                    if root and root.startswith(('item', 'effect')):
                        rel_f = None
                    else:
                        rel_f = rel
                    try:
                        import melsnd
                        SND = melsnd.move_sounds(files, rel_f) if rel_f else {}
                        CHG = melsnd.charges(files, rel_f) if rel_f else {}
                        FXS = melsnd.move_effects(files, rel_f) if rel_f else {}
                    except Exception as ex:
                        log(f'move sounds {parts[0]}/{parts[1]}: {type(ex).__name__}: {ex}'); SND, CHG, FXS = {}, {}, {}
                    offs = {k: off for k, (_mv, off, _sz) in enumerate(halanim.bank(halanim.bank_path(files, rel_f)))} if rel_f and halanim.bank_path(files, rel_f) else {}
                    L = [{'i': i, 'name': n, 'title': halanim.pretty(n), 'frames': fr, 'joints': m['skel']['joints'], 'fps': 60,
                          'snd': [[f_, k_.replace(':', '_'), v_] for f_, k_, v_ in SND.get(offs.get(i), [])],
                          'charge': CHG.get(offs.get(i), -1), 'fx': [[f_, n_] for f_, n_ in FXS.get(offs.get(i), [])]}
                         for i, n, fr in (halanim.moves_for(files, rel, root) if rel else [])]

                    have = {x['i'] for x in L}
                    L += [{'i': f'c{k}', 'name': '', 'title': t, 'chain': [[a, n_] for a, n_ in ps], 'snd': [], 'charge': -1}
                          for k, (t, ps) in enumerate(halanim.chains([x[0] for x in halanim.bank(halanim.bank_path(files, rel_f))] if rel_f and halanim.bank_path(files, rel_f) else []))
                          if all(a in have for a, _n in ps)]
                    json.dump(L, open(ml, 'w'), separators=(',', ':'))
                if parts[2] == 'moves.json':
                    return self.send(200, json.load(open(ml, encoding='utf-8')))
                f = os.path.join(d, parts[2])
                if not os.path.isfile(f):
                    try:
                        _h, b = halanim.export(files, parts[1], int(parts[2][5:-4]), m)
                    except Exception as ex:
                        log(f'move {parts[0]}/{parts[1]}/{parts[2]}: {type(ex).__name__}: {ex}')
                        return self.send(404, {})
                    open(f, 'wb').write(b)
                return self.send(200, open(f, 'rb').read(), 'application/octet-stream')
            f = os.path.join(d, parts[2])
            if not os.path.isfile(f):
                return self.send(404, {})
            return self.send(200, open(f, 'rb').read(), 'image/png')
        return self.send(404, {})

    def hunter_moves(self, parts, d, files):
        ""

        import hunterjam
        try:
            m = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
        except (OSError, ValueError):
            return self.send(404, {})
        if not m.get('skel'):
            return self.send(200, []) if parts[2] == 'moves.json' else self.send(404, {})
        ml = os.path.join(d, 'moves.json')
        try:
            fresh = all('kind' in x for x in json.load(open(ml, encoding='utf-8')))
        except (OSError, ValueError):
            fresh = False
        if not fresh:
            try:
                L = [{'i': i, 'name': n, 'title': hunterjam.move_title(n), 'kind': hunterjam.move_kind(n), 'frames': fr, 'joints': m['skel']['joints'], 'fps': fps, 'snd': [],
                      'cues': [[f_, c_] for f_, c_ in cues], 'charge': -1} for i, n, fr, fps, cues in hunterjam.moves(files, parts[1])]
            except Exception as ex:
                log(f'hunter moves {parts[0]}/{parts[1]}: {type(ex).__name__}: {ex}'); L = []
            json.dump(L, open(ml, 'w'), separators=(',', ':'))
        if parts[2] == 'moves.json':
            return self.send(200, json.load(open(ml, encoding='utf-8')))
        f = os.path.join(d, parts[2])
        if not os.path.isfile(f):
            try:
                _h, b = hunterjam.export_move(files, parts[1], int(parts[2][5:-4]), m)
            except Exception as ex:
                log(f'hunter move {parts[0]}/{parts[1]}/{parts[2]}: {type(ex).__name__}: {ex}')
                return self.send(404, {})
            open(f, 'wb').write(b)
        return self.send(200, open(f, 'rb').read(), 'application/octet-stream')

    def rl_moves(self, parts, d, files):
        ""

        import rlmodel
        try:
            m = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
        except (OSError, ValueError):
            return self.send(404, {})
        if not m.get('skel'):
            return self.send(200, []) if parts[2] == 'moves.json' else self.send(404, {})
        ml = os.path.join(d, 'moves.json')
        if not os.path.isfile(ml):
            try:
                L = [{'i': i, 'name': n, 'title': n.replace('_', ' ').capitalize(), 'kind': '', 'frames': fr, 'joints': m['skel']['joints'],
                      'fps': 30 if parts[1].startswith('rl_pil_') else 24, 'snd': [], 'cues': [], 'charge': -1} for i, n, fr in rlmodel.moves(files, parts[1])]
            except Exception as ex:
                log(f'rl moves {parts[0]}/{parts[1]}: {type(ex).__name__}: {ex}'); L = []
            json.dump(L, open(ml, 'w'), separators=(',', ':'))
        if parts[2] == 'moves.json':
            return self.send(200, json.load(open(ml, encoding='utf-8')))
        f = os.path.join(d, parts[2])
        if not os.path.isfile(f):
            try:
                _h, b = rlmodel.export_move(files, parts[1], int(parts[2][5:-4]), m)
            except Exception as ex:
                log(f'rl move {parts[0]}/{parts[1]}/{parts[2]}: {type(ex).__name__}: {ex}')
                return self.send(404, {})
            open(f, 'wb').write(b)
        return self.send(200, open(f, 'rb').read(), 'application/octet-stream')

    def sc2_moves(self, parts, d, files):
        ""

        import sc2motion
        try:
            m = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
        except (OSError, ValueError):
            return self.send(404, {})
        if not m.get('skel'):
            return self.send(200, []) if parts[2] == 'moves.json' else self.send(404, {})
        ml = os.path.join(d, 'moves.json')
        if not os.path.isfile(ml):
            try:
                L = [{'i': i, 'name': f'move{i}', 'title': f'Move {i + 1}', 'kind': '', 'frames': fr, 'joints': m['skel']['joints'],
                      'fps': fps, 'snd': [], 'cues': [], 'charge': -1} for i, fr, fps in sc2motion.moves(files, parts[1])]
            except Exception as ex:
                log(f'sc2 moves {parts[0]}/{parts[1]}: {type(ex).__name__}: {ex}'); L = []
            json.dump(L, open(ml, 'w'), separators=(',', ':'))
        if parts[2] == 'moves.json':
            return self.send(200, json.load(open(ml, encoding='utf-8')))
        f = os.path.join(d, parts[2])
        if not os.path.isfile(f):
            try:
                _h, b = sc2motion.export(files, parts[1], int(parts[2][5:-4]), m)
            except Exception as ex:
                log(f'sc2 move {parts[0]}/{parts[1]}/{parts[2]}: {type(ex).__name__}: {ex}')
                return self.send(404, {})
            open(f, 'wb').write(b)
        return self.send(200, open(f, 'rb').read(), 'application/octet-stream')

    def send_media(self, path, ctype):
        ""



        try:
            size = os.path.getsize(path)
        except OSError:
            return self.send(404, {})
        start, end, code = 0, size - 1, 200
        m = re.match(r'^bytes=(\d*)-(\d*)$', (self.headers.get('Range') or '').strip())
        if m and size:
            if m.group(1):
                start = int(m.group(1)); end = int(m.group(2)) if m.group(2) else size - 1
            elif m.group(2):
                start = max(0, size - int(m.group(2)))
            end = min(end, size - 1)
            if start > end:
                self.send_response(416); self.send_header('Content-Range', f'bytes */{size}'); self.send_header('Content-Length', '0')
                self.end_headers(); return
            code = 206
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(end - start + 1))
        if code == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            with open(path, 'rb') as f:
                f.seek(start); left = end - start + 1
                while left > 0:
                    b = f.read(min(left, 1 << 20))
                    if not b:
                        break
                    self.wfile.write(b); left -= len(b)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def movies_file(self, parts, q=None):
        ""


        import discmovies
        if not parts or not re.match(r'^[\w.-]+$', parts[0]) or not os.path.isdir(GD(parts[0])):
            return self.send(404, {})


        import clips as _clips
        mvd = _clips.movies_dir(GD(parts[0]))
        if parts[1:] == ['test']:
            try:
                import movietest as _mt
                e = _mt.entry(parts[0], seen=True)
                return self.send(200, {'available': bool(e), 'todo': len(_mt.todo(parts[0], e)) if e else 0,
                                       'running': any(j.kind == 'movietest' and j.status == 'running' for j in JOBS.values())})
            except Exception as ex:
                return self.send(200, {'available': False, 'todo': 0, 'error': str(ex)})
        if len(parts) == 3 and parts[1] == 'cap' and re.match(r'^[\w.-]+\.(mp4|jpg)$', parts[2]):
            f = os.path.join(mvd, parts[2])
            if not os.path.isfile(f):
                return self.send(404, {})
            if q and q.get('glow') and f.endswith('.mp4'):
                g = _clips.glow_strip(f, os.path.join(CACHE, 'glow'))
                return self.send(200, open(g, 'rb').read(), 'image/png') if g else self.send(404, {})
            return self.send_media(f, 'video/mp4' if f.endswith('.mp4') else 'image/jpeg')
        try:
            L = json.load(open(os.path.join(GD(parts[0]), 'launch.json'), encoding='utf-8'))
            files = L['args'][2] if len(L['args']) > 2 else ''
        except (OSError, ValueError, KeyError, IndexError):
            files = ''
        cap = []
        for nm, c in sorted(_clips.captured(GD(parts[0])).items(), key=lambda x: x[1].get('when', 0)):
            if isinstance(c, dict) and os.path.isfile(os.path.join(mvd, c.get('file', ''))):
                cap.append({'title': os.path.splitext(os.path.basename(c.get('disc_file') or nm))[0].replace('_', ' '),
                             'file': c.get('disc_file') or nm,
                            'secs': c.get('secs', 0), 'captured': True, 'partial': bool(c.get('partial')),
                            'video': f'/movies/{parts[0]}/cap/{c["file"]}', 'thumb': f'/movies/{parts[0]}/cap/{c["file"][:-4]}.jpg', 'sound': True})
        if not files or not os.path.isdir(files):
            return self.send(200, cap) if parts[1:] == ['list'] else self.send(404, {})
        key = (parts[0], files)
        mv = MOVIES.get(key)
        if mv is None or parts[1:] == ['list'] and time.time() - mv[0] > 60:
            mv = MOVIES[key] = (time.time(), discmovies.playlist(files))
        movies = mv[1]
        if parts[1:] == ['list']:
            have = {os.path.basename(m.get('file', '')).lower() for m in movies}
            return self.send(200, movies + [c for c in cap if os.path.basename(c['file']).lower() not in have])
        if len(parts) < 3 or not parts[1].isdigit() or int(parts[1]) >= len(movies):
            return self.send(404, {})
        path = os.path.join(files, movies[int(parts[1])]['file'])
        if len(parts) == 4 and parts[2] == 'frame' and re.match(r'^\d+\.jpg$', parts[3]):
            j = discmovies.frame_jpeg(path, int(parts[3][:-4]))
            if not j:
                return self.send(404, {})
            self.send_response(200)
            self.send_header('Content-Type', 'image/jpeg'); self.send_header('Content-Length', str(len(j)))
            self.send_header('Cache-Control', 'max-age=3600'); self.end_headers()
            self.wfile.write(j)
            return None
        if len(parts) == 3 and parts[2] == 'sound.wav':
            n, gen = discmovies.wav_stream(path)
            if not gen:
                return self.send(404, {})




            return self.send_stream(n, gen, 'audio/wav')
        return self.send(404, {})

    def send_stream(self, n, gen, ctype, key=None):
        if key and n:
            return Handler.send_song_cached(self, song_cache(key, n, gen), ctype)
        return Handler.send_stream_plain(self, n, gen, ctype)

    def send_song_cached(self, e, ctype):
        ""




        n = e['n']
        start, end, code = 0, n - 1, 200
        m = re.match(r'^bytes=(\d*)-(\d*)$', (self.headers.get('Range') or '').strip())
        if m:
            if m.group(1):
                start = int(m.group(1)); end = int(m.group(2)) if m.group(2) else n - 1
            elif m.group(2):
                start = max(0, n - int(m.group(2)))
            end = min(end, n - 1)
            if start > end:
                self.send_response(416); self.send_header('Content-Range', f'bytes */{n}'); self.send_header('Content-Length', '0')
                self.end_headers(); return None
            code = 206
        self.send_response(code)
        self.send_header('Content-Type', ctype); self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(max(0, end - start + 1)))
        if code == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{n}')
        self.send_header('Cache-Control', 'no-store'); self.end_headers()
        pos = start
        try:
            fh = open(e['path'], 'rb')
        except OSError:
            with SONG_LOCK:
                for k_, v_ in list(SONGS.items()):
                    if v_ is e:
                        SONGS.pop(k_, None)
            self.wfile.write(b'\0' * max(0, end - start + 1)); return None
        try:
            with fh as f:
                while pos <= end:
                    with e['cv']:
                        while e['have'] <= pos and not e['done']:
                            e['cv'].wait(5)
                        have = e['have']
                    if have <= pos:
                        self.wfile.write(b'\0' * (end - pos + 1)); break
                    f.seek(pos); b = f.read(min(1 << 16, have - pos, end + 1 - pos))
                    if not b:
                        break
                    self.wfile.write(b); pos += len(b)
        except (BrokenPipeError, ConnectionResetError):
            pass
        e['used'] = time.time()
        return None

    def send_stream_plain(self, n, gen, ctype):
        ""




        start, end, code = 0, n - 1, 200
        m = re.match(r'^bytes=(\d*)-(\d*)$', (self.headers.get('Range') or '').strip())
        if m and n:
            if m.group(1):
                start = int(m.group(1)); end = int(m.group(2)) if m.group(2) else n - 1
            elif m.group(2):
                start = max(0, n - int(m.group(2)))
            end = min(end, n - 1)
            if start > end:
                self.send_response(416); self.send_header('Content-Range', f'bytes */{n}'); self.send_header('Content-Length', '0')
                self.end_headers(); return None
            code = 206
        self.send_response(code)
        self.send_header('Content-Type', ctype); self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(max(0, end - start + 1)))
        if code == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{n}')
        self.send_header('Cache-Control', 'no-store'); self.end_headers()
        pos = 0
        try:
            for chunk in gen:
                a, b = pos, pos + len(chunk); pos = b
                if b <= start:
                    continue
                self.wfile.write(chunk[max(0, start - a):max(0, min(b, end + 1) - a)])
                if b > end:
                    break
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            close = getattr(gen, 'close', None)
            if close:
                close()
        return None

    def menumusic_file(self, parts):
        ""

        import menumusic
        menumusic.gdir = GD
        if not parts or not re.match(r'^[\w.-]+$', parts[0]) or not os.path.isdir(GD(parts[0])):
            return self.send(404, {})
        game, rest = parts[0], parts[1:]
        st = menumusic.status(game)
        types = {'.wav': 'audio/wav', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.flac': 'audio/flac', '.m4a': 'audio/mp4'}
        if len(rest) == 2 and rest[0] == 'clip' and rest[1].isdigit() and st.get('source') == 'disc':

            if int(rest[1]) >= len(st.get('tracks', [])):
                return self.send(404, {})
            try:
                n, gen = menumusic.song_clip(st, int(rest[1]))
            except (OSError, ValueError, KeyError) as e:
                return self.send(500, {'error': str(e)})
            return self.send_stream(n, gen, 'audio/wav')
        if len(rest) == 2 and rest[0] == 'track' and rest[1].isdigit() and st.get('source') == 'disc':
            tr = st.get('tracks', [])
            if int(rest[1]) >= len(tr):
                return self.send(404, {})
            t = tr[int(rest[1])]
            if st.get('codec') == 'disc':
                import discmusic
                n, gen = discmusic.wav_stream(st['music_dir'], t)
            elif st.get('codec') == 'wav':
                f = os.path.join(st['music_dir'], os.path.basename(t['file']))
                if not os.path.isfile(f):
                    return self.send(404, {})
                n = os.path.getsize(f)
                def gen(f=f):
                    with open(f, 'rb') as fh:
                        while True:
                            b = fh.read(1 << 16)
                            if not b:
                                return
                            yield b
                gen = gen()
            elif st.get('codec') == 'dtk':
                import dtkmusic
                n, gen = dtkmusic.wav_stream(os.path.join(st['music_dir'], t['file']), t['offset'], t['size'])
            else:
                import eamusic
                n, gen = eamusic.wav_stream(os.path.join(st['music_dir'], t['file']))
            return self.send_stream(n, gen, 'audio/wav', key=f"{game}|{rest[1]}|{st.get('codec')}|{t.get('file')}|{t.get('offset')}|{t.get('size')}|{n}")
        if len(rest) != 1 or not (rest[0] in ('clip.wav', 'full.wav', 'title.wav') or rest[0] in menumusic.MINE):
            return self.send(404, {})
        p = os.path.join(menumusic.folder(game), rest[0])
        if not os.path.exists(p):
            return self.send(404, {})
        return self.send_media(p, types.get(os.path.splitext(p)[1].lower(), 'application/octet-stream'))

    def authed(self):
        host = self.headers.get('Host', '')
        return host.startswith(('127.0.0.1', 'localhost')) and self.headers.get('X-Token') == TOKEN

    def do_GET(self):
        global last_seen
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ('/', '/index.html'):
            return self.send(200, open(os.path.join(TOOLS, 'sentinel_ui.html'), encoding='utf-8').read(), 'text/html; charset=utf-8')
        if u.path == '/favicon.ico':
            return self.send(204, b'')
        if u.path in ('/manual', '/manual/'):
            return self.send(200, manual_page(), 'text/html; charset=utf-8')
        if u.path.startswith('/manual/pics/'):
            f = u.path[len('/manual/pics/'):]
            p = os.path.join(TOOLS, 'manual', 'pics', f)
            if not re.match(r'^[\w-]+\.(jpg|png)$', f) or not os.path.isfile(p):
                return self.send(404, b'')
            return self.send(200, open(p, 'rb').read(), 'image/jpeg' if f.endswith('.jpg') else 'image/png')
        if u.path.startswith('/fonts/') and re.fullmatch(r'/fonts/Inter-(Regular|Medium|SemiBold|Bold)\.woff', u.path):
            try:
                return self.send(200, open(os.path.join(TOOLS, 'fonts', os.path.basename(u.path)), 'rb').read(), 'font/woff')
            except OSError:
                return self.send(404, b'')
        if u.path == '/icon.svg':
            try:
                return self.send(200, open(os.path.join(TOOLS, 'installer', 'sentinel_logo.svg'), encoding='utf-8').read(), 'image/svg+xml')
            except OSError:
                return self.send(404, b'')
        if u.path.startswith('/art/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            parts = u.path.split('/')
            p = art_path(parts[2], parts[3].split('.')[0]) if len(parts) >= 4 else None
            if not p:
                return self.send(404, {})
            return self.send(200, open(p, 'rb').read(), 'image/jpeg' if p.lower().endswith(('.jpg', '.jpeg')) else 'image/png')
        if u.path.startswith('/playshot/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            import playshots
            parts = u.path.split('/')
            if len(parts) != 4 or not re.match(r'^[\w.-]+$', parts[2]) or not playshots.NAME.match(parts[3]):
                return self.send(404, {})
            p = os.path.join(playshots.folder(parts[2], GAMES), parts[3])
            return self.send(200, open(p, 'rb').read(), 'image/jpeg') if os.path.exists(p) else self.send(404, {})
        if u.path.startswith('/clip/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            import clips
            parts = u.path.split('/')
            if len(parts) != 4 or not re.match(r'^[\w.-]+$', parts[2]) or not clips.NAME.match(parts[3]):
                return self.send(404, {})
            p = os.path.join(clips.clip_dir(GD(parts[2])), parts[3])
            if q.get('glow') and p.endswith('.mp4') and os.path.exists(p):
                g = clips.glow_strip(p, os.path.join(CACHE, 'glow'))
                return self.send(200, open(g, 'rb').read(), 'image/png') if g else self.send(404, {})
            return self.send_media(p, 'video/mp4' if p.endswith('.mp4') else 'image/jpeg') if os.path.exists(p) else self.send(404, {})
        if u.path.startswith('/gamepic/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            import gamepics
            parts = u.path.split('/')
            if len(parts) != 4 or not re.match(r'^[\w.-]+$', parts[2]) or not gamepics.NAME.match(parts[3]):
                return self.send(404, {})
            p = os.path.join(gamepics.folder(parts[2], PROG), parts[3])
            return self.send(200, open(p, 'rb').read(), 'image/jpeg' if p.endswith('.jpg') else 'image/bmp') if os.path.exists(p) else self.send(404, {})
        if u.path.startswith('/savestate/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            import savestates
            parts = u.path.split('/')
            if len(parts) != 4 or not re.match(r'^[\w.-]+$', parts[2]) or not savestates.THUMB.match(parts[3]):
                return self.send(404, {})
            p = os.path.join(savestates.folder(parts[2], GAMES), parts[3])
            return self.send(200, open(p, 'rb').read(), 'image/bmp') if os.path.exists(p) else self.send(404, {})
        if u.path.startswith('/movies/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            return self.movies_file(u.path.split('/')[2:], q)
        if u.path.startswith('/dmodel/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            return self.dmodel_file(u.path.split('/')[2:])
        if u.path.startswith('/gallery/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            return self.gallery_file(u.path.split('/')[2:], q.get('v', ['orig'])[0])
        if u.path.startswith('/menumusic/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            return self.menumusic_file(u.path.split('/')[2:])
        if u.path.startswith('/mymusic/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            import mymusic
            if u.path == '/mymusic/cover':
                sg = mymusic.find(PROG, q.get('song', [''])[0])
                f = mymusic.cover_of(PROG, sg)[0] if sg else mymusic.cover_file(PROG, album=q.get('album', [''])[0])
                if not f:
                    return self.send(404, {})
                return self.send_media(f, mymusic.COVER_TYPES[f.rsplit('.', 1)[-1]])
            sg = mymusic.find(PROG, u.path[9:].split('/')[0])
            if not sg:
                return self.send(404, {})
            return self.send_media(sg['file'], mymusic.TYPES.get(os.path.splitext(sg['file'])[1].lower(), 'application/octet-stream'))
        if u.path.startswith('/banner/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            gid = re.sub(r'[^A-Z0-9]', '', u.path[8:].split('.')[0].upper())
            p = os.path.join(CACHE, 'banners', gid + '.png')
            return self.send(200, open(p, 'rb').read(), 'image/png') if os.path.exists(p) else self.send(404, {})
        if not self.authed():
            return self.send(403, {'error': 'token'})
        last_seen = time.time()
        if u.path == '/api/state':
            import sentinel_settings
            return self.send(200, {'version': engine_version(), 'program': PROG, 'settings': ui_settings(),
                                   'home': os.path.expanduser('~'),
                                   'engine_settings': sentinel_settings.as_json(),
                                   'setting_groups': sentinel_settings.groups_json(),
                                   'all_env': sentinel_settings.load_all(GAMES),
                                   'library': LIB['items'], 'scanning': LIB['scanning'], 'scan_progress': LIB['progress'],
                                   'jobs': [j.brief() for j in sorted(JOBS.values(), key=lambda j: -j.t0)][:20],
                                   'libraries': libpaths.describe(GAMES, IMPORT, PROG),
                                   'n64': LIB.get('n64', {}),
                                   'windows': IS_WIN, 'goodbye': bye_at > 0,
                                   'engine_waiting': engine_waiting(),
                                   'update': update_brief(),
                                   'mediaask': media_ask_now(),

                                   'modelprep': {'busy': list(DMODEL_PREP['busy']) if DMODEL_PREP['busy'] else None,
                                                 'done': dict(DMODEL_PREP['done']), 'total': dict(DMODEL_PREP['total']),
                                                 'want': len(DMODEL_PREP['want'])}})
        if u.path.startswith('/api/job/'):
            j = JOBS.get(u.path[9:])
            if not j:
                return self.send(404, {'error': 'no such job'})
            since = int(q.get('since', ['0'])[0])
            return self.send(200, {**j.brief(), 'lines': j.lines[since:since + 2000], 'from': since})
        if u.path == '/api/logs':
            return self.send(200, log_files())
        if u.path == '/api/dolphinwelcome':
            try:
                inv = dolphin_inventory()
            except Exception as e:
                inv = {'found': False, 'games': [], 'users': [], 'saves_games': 0, 'texture_games': 0, 'problem': str(e)}
            st = load_settings()
            return self.send(200, {**inv, 'welcome': st.get('dolphin_welcome', ''), 'auto': bool(st.get('dolphin_auto'))})
        if u.path == '/api/mymusic':
            return self.send(200, my_music_state())
        if u.path == '/api/menumusic':
            try:
                import menumusic
            except Exception as e:
                log(f'[app] menu music: tools/menumusic.py could not be loaded: {e!r}')
                return self.send(500, {'error': f'menumusic.py: {e}'})
            menumusic.gdir = GD
            out = {}



            names = [it['game'] for it in LIB['items'] if it.get('game') and it.get('state') == 'built']
            if not LIB['items']:
                names = sorted(g['name'] for g in ported_games().values() if g.get('exe_ok'))
            for name in names:
                it = {'game': name}
                if it['game'] not in out:
                    try:
                        st = menumusic.status(it['game'])
                    except Exception as e:
                        st = {'state': 'none', 'error': str(e)}
                    st.pop('music_dir', None)
                    try:
                        import soundtest as _stt
                        if _stt.entry(it['game']):
                            st['soundtest'] = True
                    except Exception:
                        pass
                    out[it['game']] = st
            due = [g for g, s in out.items() if s.get('disc_due')]
            if due:
                mm_disc_checks(due)


            summ = ', '.join(f'{g} {s.get("state")}' + (f' ({s["error"]})' if s.get('error') else '') for g, s in sorted(out.items()))
            if summ != getattr(Handler, 'mm_logged', None):
                Handler.mm_logged = summ
                log(f'[app] menu music list for the page: {summ or "no built games in the library"}')
            return self.send(200, out)
        if u.path == '/api/playshots':
            import playshots
            game = q.get('game', [''])[0]
            if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                return self.send(400, {'error': 'unknown game'})
            return self.send(200, {'shots': playshots.listing(game, GAMES), 'keep': playshots.KEEP})
        if u.path == '/api/clipfavs':
            import clips
            out = {}
            for g, gd in libpaths.all_games(GAMES, PROG):
                f = clips.meta(gd)['favourite']
                if f and os.path.exists(os.path.join(gd, 'clips', f)):
                    out[g] = f
            return self.send(200, {'favs': out})
        if u.path == '/api/allclips':
            import clips
            out = []
            for g, gd in libpaths.all_games(GAMES, PROG):
                for c in clips.listing(gd):
                    out.append(dict(c, game=g))
            return self.send(200, {'clips': out})
        if u.path == '/api/clips':
            import clips
            game = q.get('game', [''])[0]
            if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                return self.send(400, {'error': 'unknown game'})
            return self.send(200, {'clips': clips.listing(GD(game)), 'slots': clips.prefs()['slots'], 'reels': clips.reels(GD(game))})
        if u.path == '/api/cheats':
            game = q.get('game', [''])[0]
            if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                return self.send(400, {'error': 'unknown game'})
            import cheatlist
            return self.send(200, {'cheats': cheatlist.entries(game), 'on': cheatlist.on_names(GD(game))})
        if u.path == '/api/soundsplit':
            game = q.get('game', [''])[0]
            if not re.match(r'^[\w.-]+$', game):
                return self.send(400, {'error': 'game?'})
            import songcollect
            return self.send(200, {'split': songcollect.can_split(game)})
        if u.path == '/api/showcase':
            game = q.get('game', [''])[0]
            if game and (not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game))):
                return self.send(400, {'error': 'unknown game'})
            try:
                n = int(q.get('n', ['8'])[0])
            except ValueError:
                return self.send(400, {'error': 'n must be a number'})
            return self.send(200, showcase(n, game, q.get('art', ['1'])[0] != '0', every=q.get('all', [''])[0] == '1',
                                           newest=q.get('newest', [''])[0] == '1'))
        if u.path == '/api/gamepics':
            import gamepics
            game = q.get('game', [''])[0]
            if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                return self.send(400, {'error': 'unknown game'})
            return self.send(200, gamepics.listing(game, PROG, GAMES))
        if u.path == '/api/savestates':
            import savestates
            game = q.get('game', [''])[0]
            if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                return self.send(400, {'error': 'unknown game'})
            return self.send(200, savestates.listing(game, GAMES))
        if u.path == '/api/guidecopies':
            import guidecopy
            key = q.get('game', [''])[0]
            if not key or len(key) > 1024:
                return self.send(400, {'error': 'game'})
            return self.send(200, {'copies': guidecopy.listing(guides_root(), key), 'saving': GUIDE_SAVING.get(key)})
        if u.path.startswith('/guidecopy/'):
            if q.get('t', [''])[0] != TOKEN:
                return self.send(403, {'error': 'token'})
            import guidecopy
            parts = u.path.split('/')
            if len(parts) != 5 or not re.fullmatch(r'[\w.-]{1,80}', parts[2]) or not re.fullmatch(r'[0-9a-f]{12}', parts[3]):
                return self.send(404, {})
            d = os.path.join(guides_root(), parts[2], parts[3])
            if parts[4] == 'page' and os.path.exists(os.path.join(d, 'meta.json')):
                return self.send(200, guidecopy.view_html(guides_root(), parts[2], parts[3], '?t=' + TOKEN).encode('utf-8'), 'text/html; charset=utf-8')
            m = re.fullmatch(r'img\d{3}\.(png|gif|webp|jpg)', parts[4])
            if m and os.path.exists(os.path.join(d, parts[4])):
                return self.send(200, open(os.path.join(d, parts[4]), 'rb').read(), {'jpg': 'image/jpeg'}.get(m.group(1), 'image/' + m.group(1)))
            return self.send(404, {})
        if u.path == '/api/controls':
            import sentinel_controls
            game = q.get('game', [''])[0]
            if game and (not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game))):
                return self.send(400, {'error': 'unknown game'})
            return self.send(200, {**sentinel_controls.load(GAMES, game or None), 'page': sentinel_controls.page_json()})
        if u.path == '/api/cards':
            import sentinel_cards
            game = q.get('game', [''])[0]
            if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                return self.send(400, {'error': 'unknown game'})
            r = sentinel_cards.info(GAMES, PROG, game)
            try:
                r['dolphin'] = sentinel_cards.dolphin_saves(GAMES, PROG, game)
            except (OSError, ValueError) as e:
                r['dolphin'] = {'sources': [], 'users': [], 'problem': str(e)}
            return self.send(200, r)
        if u.path == '/api/doctor':
            import doctor
            return self.send(200, doctor.summary(PROG, ENGINE))
        if u.path == '/api/doctor/config_backups':
            import doctor
            return self.send(200, doctor.config_backups(os.path.join(PROG, 'Save backups')))
        if u.path == '/api/log':
            p = q.get('path', [''])[0]
            if p not in [x['path'] for x in log_files()]:
                return self.send(403, {'error': 'not a log'})
            return self.send(200, {'text': tail(p)})
        if u.path in ('/api/support/status', '/api/support/lastrun', '/api/support/bench'):
            cl = os.path.join(PROG, 'support')
            if u.path.endswith('status'):
                try:
                    sys.path.insert(0, TOOLS)
                    import runreport
                    runreport.write_status()
                except Exception as e:
                    log(f'status: {e}')
            p = os.path.join(cl, {'status': 'status.txt', 'lastrun': 'last_run.txt', 'bench': 'bench.txt'}[u.path.rsplit('/', 1)[1]])
            txt = open(p, encoding='utf-8', errors='replace').read() if os.path.exists(p) else ''
            return self.send(200, {'text': txt, 'path': p})
        if u.path == '/api/gametables':
            import gametables
            lib = [x for x in list(LIB['items'] or []) if x.get('id') and not x.get('n64')]
            ent = [{'game': x.get('game') or '', 'id': x['id'], 'title': x.get('title') or '', 'path': x.get('path') or '',
                    'played_secs': int((x.get('played') or {}).get('total_secs') or 0)} for x in lib]
            gds = [GD(x['game']) for x in lib if x.get('game') and x.get('state') == 'built']
            rows = gametables.compat(entries=ent)
            paths = {e['id']: e['path'] for e in ent}
            for r in rows:
                r['path'] = paths.get(r['id'], '')
            cov = [dict(c, path=paths.get(c.get('id'), '')) for c in gametables.coverage(gds=gds)]
            return self.send(200, {'coverage': cov, 'compat': rows, 'kinds': gametables.KINDS, 'ratings': [[k, gametables.RATING_TEXT[k], gametables.RATING_HELP[k]] for k in gametables.RATINGS]})
        if u.path == '/api/knowledge':
            return self.send(200, knowledge_list())
        if u.path.startswith('/api/knowledge/'):
            f = os.path.basename(urllib.parse.unquote(u.path[15:]))
            p = os.path.join(ENGINE, 'knowledge', f)
            if not f.endswith('.md') or not os.path.exists(p):
                return self.send(404, {'error': 'no such note'})
            return self.send(200, {'text': open(p, encoding='utf-8', errors='replace').read()})
        return self.send(404, {'error': 'not found'})

    def do_PUT(self):
        ""
        global last_seen
        if not self.authed():
            return self.send(403, {'error': 'token'})
        last_seen = time.time()
        u = urllib.parse.urlparse(self.path)
        if u.path != '/api/hdupload':
            return self.send(404, {'error': 'not found'})
        name = os.path.basename(urllib.parse.parse_qs(u.query).get('name', [''])[0].replace('\\', '/'))
        sys.path.insert(0, TOOLS)
        import hdtex
        if not name or name.startswith('.') or not hdtex.archive_kind(name) and not re.search(r'\.(7z\.\d{3}|r\d\d)$', name, re.I):
            return self.send(400, {'error': 'drop a .zip, .7z (all of its .001 .002 ... pieces) or .rar texture pack'})
        n = int(self.headers.get('Content-Length') or 0)
        d = os.path.join(PROG, hdtex.DROP)
        os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, name)
        try:
            if shutil.disk_usage(d).free < n + (256 << 20):
                return self.send(507, {'error': 'not enough free disk space for that pack'})
            with open(dst + '.part', 'wb') as f:
                left = n
                while left > 0:
                    b = self.rfile.read(min(left, 1 << 20))
                    if not b:
                        break
                    f.write(b); left -= len(b)
            if left:
                os.remove(dst + '.part')
                return self.send(400, {'error': 'the copy was cut off'})
            os.replace(dst + '.part', dst)
        except OSError as e:
            return self.send(500, {'error': str(e)})
        log(f'hd: {name} dropped onto the window ({n / 2**20:.0f} MB) -> {d}')
        ids = hdtex.pack_ids(dst)
        return self.send(200, {'path': dst, 'ids': ids, 'games': [hdtex.built_ids().get(i) for i in ids if hdtex.built_ids().get(i)]})

    def do_POST(self):
        global last_seen, bye_at, win_hidden
        u0 = urllib.parse.urlparse(self.path)
        if u0.path == '/api/bye':
            if urllib.parse.parse_qs(u0.query).get('t', [''])[0] == TOKEN:
                bye_at = time.time()
            return self.send(204, b'')
        if u0.path == '/api/seen':
            q = urllib.parse.parse_qs(u0.query)
            if q.get('t', [''])[0] == TOKEN:
                win_hidden = q.get('hidden', ['0'])[0] == '1'
                last_seen = time.time()
            return self.send(204, b'')
        if not self.authed():
            return self.send(403, {'error': 'token'})
        last_seen = time.time()
        n = int(self.headers.get('Content-Length') or 0)
        if u0.path == '/api/mymusic/add':
            import mymusic
            if n <= 0 or n > mymusic.MAX_SONG:
                return self.send(413, {'error': 'the file is empty or too large'})
            data, q = self.rfile.read(n), urllib.parse.parse_qs(u0.query)
            try:
                sg = mymusic.add(PROG, q.get('name', [''])[0], data)
            except (ValueError, OSError) as e:
                return self.send(400, {'error': str(e)})
            log(f"music: own song added - {sg['rel']}")
            return self.send(200, my_music_state())
        if u0.path == '/api/mymusic/cover':
            import mymusic
            if n > mymusic.MAX_COVER:
                return self.send(413, {'error': 'the picture is too large (12 MB at most)'})
            data, q = (self.rfile.read(n) if n > 0 else b''), urllib.parse.parse_qs(u0.query)
            song, album = q.get('song', [''])[0], q.get('album', [''])[0]
            try:
                f = mymusic.set_cover(PROG, data, song=song or None, album=None if song else album)
            except (ValueError, OSError) as e:
                return self.send(400, {'error': str(e)})
            log(f"music: cover {'set' if f else 'removed'} for {'song ' + song if song else 'album ' + repr(album)}")
            return self.send(200, my_music_state())
        try:
            body = json.loads(self.rfile.read(n) or b'{}')
        except ValueError:
            return self.send(400, {'error': 'bad json'})
        u = urllib.parse.urlparse(self.path).path
        try:
            if u == '/api/uiframes':


                f = {k: body.get(k) for k in ('frames', 'p50', 'p95', 'max', 'drops', 'glow', 'sat', 'view', 'details',
                                              'videos', 'halos', 'disc', 'theme', 'w', 'h')}
                log('ui frames (2 min): ' + ', '.join(f'{k}={v}' for k, v in f.items()))
                return self.send(200, {'ok': True})
            if u == '/api/vidquality':


                f = {k: str(body.get(k))[:120] for k in ('where', 'game', 'file', 'w', 'h', 'secs', 'frames', 'dropped', 'pct',
                                                          'glow', 'videos')}
                busy = [f'{j.kind} ({j.title[:40]})' for j in JOBS.values() if j.status == 'running']
                log('video lag: ' + ', '.join(f'{k}={v}' for k, v in f.items()) + f', jobs running={busy or "none"}')
                return self.send(200, {'ok': True})
            if u == '/api/flagtex':
                game = str(body.get('game', ''))
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'ok': False, 'error': 'unknown game'})
                return self.send(200, flag_texture(game, body))
            if u == '/api/gallery':
                import base64, hdpick
                hdpick.GD = GD
                game, name, act = str(body.get('game', '')), str(body.get('n', '')), body.get('action')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                png = base64.b64decode(str(body.get('png', '')).split(',', 1)[-1] or b'', validate=False) if body.get('png') else None
                try:
                    if act == 'pick':
                        n = hdpick.set_pick(game, name, str(body.get('use', '')), png)
                        return self.send(200, {'ok': True, 'picks': hdpick.load(game), 'layer': n, **gallery_hd_on(game, str(body.get('use', '')))})
                    if act == 'retry':
                        if str(body.get('src') or 'orig') != 'orig' or body.get('png'):
                            return self.send(400, {'error': 'a retry starts from the original picture only'})
                        hdpick.retry(game, name, src='orig', png=None,
                                     model=str(body.get('model') or 'second'), scale=str(body['scale']) if body.get('scale') else None)
                        return self.send(200, {'ok': True})
                    if act == 'delver':
                        r = hdpick.delete_version(game, name, str(body.get('v', '')), log)
                        log(f'gallery: {game} {name} - the {body.get("v")} version to the Recycle Bin ({r["files"]} file(s))')
                        return self.send(200, dict(r, ok=True, picks=hdpick.load(game), waiting=hdpick.cleanup_waiting(game)))
                    if act == 'clear':
                        hdpick.clear(game, name)
                        return self.send(200, {'ok': True, 'picks': hdpick.load(game)})
                    if act == 'export':
                        out = hdpick.export(PROG, game, name, str(body.get('v', 'orig')), png)
                        if IS_WIN:
                            subprocess.Popen(['explorer', '/select,', out])
                        return self.send(200, {'ok': True, 'file': out})
                    if act == 'edits':
                        return self.send(200, {'edited': hdpick.edited(PROG, game), 'folder': hdpick.edits_dir(PROG, game)})
                    if act == 'import':
                        if png is not None:
                            hdpick.set_pick(game, name, 'mine', png)
                            return self.send(200, {'ok': True, 'took': [name], 'picks': hdpick.load(game), **gallery_hd_on(game, 'mine')})
                        took = hdpick.take_edits(PROG, game)
                        return self.send(200, {'ok': True, 'took': took, 'picks': hdpick.load(game), **(gallery_hd_on(game, 'mine') if took else {})})
                    if act == 'cleanupplan':
                        plan = hdpick.cleanup_plan(game)
                        return self.send(200, {'files': len(plan), 'bytes': sum(b for _, _, b in plan),
                                               'textures': len({n for n, _, _ in plan}), 'waiting': hdpick.cleanup_waiting(game)})
                    if act == 'cleanup':
                        r = hdpick.cleanup(game, log)
                        log(f'gallery: {game} clean up - {r["files"]} versions of {r["textures"]} textures to the Recycle Bin ({r["bytes"] >> 20} MB)')
                        return self.send(200, dict(r, ok=True, waiting=hdpick.cleanup_waiting(game), picks=hdpick.load(game)))
                    if act == 'cleanuprestore':
                        r = hdpick.cleanup_restore(game, log)
                        log(f'gallery: {game} restore - {r["back"]} versions back from the Recycle Bin, {r["missing"]} no longer there')
                        return self.send(200, dict(r, ok=True, waiting=hdpick.cleanup_waiting(game), picks=hdpick.load(game)))
                    if act == 'savepack':
                        out = os.path.join(PROG, 'Texture packs', game + ' - my pack')
                        hdpick.replace_old_pack(out)
                        k = hdpick.save_pack(game, out, bool(body.get('ai', True)))
                        z = hdpick.zip_pack(out) if body.get('zip') else ''
                        if IS_WIN:
                            os.startfile(out)
                        return self.send(200, {'ok': True, 'folder': out, 'pictures': k, 'zip': z})
                except (ValueError, OSError, RuntimeError) as ex:
                    return self.send(400, {'error': str(ex)})
                return self.send(400, {'error': 'action'})
            if u == '/api/halfimport':
                p = str(body.get('path') or '')
                okd = [os.path.normcase(os.path.abspath(d)) for d in libpaths.import_dirs(IMPORT, PROG)]
                if not p or not os.path.isdir(p) or not os.path.exists(p + libpaths.IMPORTING) \
                        or os.path.normcase(os.path.dirname(os.path.abspath(p))) not in okd:
                    return self.send(400, {'error': 'not a stopped import'})
                try:
                    shutil.rmtree(p); os.remove(p + libpaths.IMPORTING)
                except OSError as e:
                    return self.send(500, {'error': str(e)})
                threading.Thread(target=scan_library, daemon=True).start()
                return self.send(200, {'ok': True})
            if u == '/api/artmine':
                import base64, recycle
                gid, kind = re.sub(r'[^A-Z0-9]', '', str(body.get('id', '')).upper()), str(body.get('kind', ''))
                if not gid or kind not in ART_MINE_KINDS:
                    return self.send(400, {'error': 'unknown disc or picture'})
                old = art_mine(gid, kind)
                if body.get('action') == 'remove':
                    if old:
                        recycle.put([old])
                    return self.send(200, {'ok': True, 'info': art_lib_update(gid)})
                png = base64.b64decode(str(body.get('png', '')).split(',', 1)[-1] or b'', validate=False)[:30000000]
                if not png.startswith(b'\x89PNG'):
                    return self.send(400, {'error': 'not a png'})
                if old:
                    recycle.put([old])
                os.makedirs(os.path.join(PROG, 'Artwork'), exist_ok=True)
                open(os.path.join(PROG, 'Artwork', gid + ('' if kind == 'cover' else '_' + kind) + '.png'), 'wb').write(png)
                return self.send(200, {'ok': True, 'info': art_lib_update(gid)})
            if u == '/api/dmodel':
                game, mid = str(body.get('game', '')), str(body.get('id', ''))
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)) or not re.match(r'^[\w.-]{1,80}$', mid):
                    return self.send(400, {'error': 'unknown game or model'})
                if body.get('action') == 'thumb':
                    import base64
                    png = base64.b64decode(str(body.get('png', '')).split(',', 1)[-1] or b'', validate=False)[:400000]
                    if not png.startswith(b'\x89PNG'):
                        return self.send(400, {'error': 'not a png'})
                    d = os.path.join(GD(game), 'models', mid); os.makedirs(d, exist_ok=True)
                    open(os.path.join(d, 'thumb.png'), 'wb').write(png)
                    return self.send(200, {'ok': True})
                if body.get('action') == 'texadd':


                    d = os.path.join(GD(game), 'models', mid)
                    os.makedirs(os.path.join(GD(game), 'hdauto', 'orig'), exist_ok=True)
                    return self.send(200, {'ok': True, 'added': gallery_add_model_textures(d)})
                if body.get('action') == 'shot':
                    import base64
                    m_ = re.match(r'data:image/png;base64,([A-Za-z0-9+/=]+)$', str(body.get('png') or ''))
                    if not m_ or len(m_.group(1)) > 40_000_000:
                        return self.send(400, {'error': 'not a picture'})
                    name = re.sub(r'[^\w .()&+-]+', '', str(body.get('name') or mid)).strip()[:80] or mid
                    out_d = os.path.join(PROG, 'Model exports', game); os.makedirs(out_d, exist_ok=True)
                    k, out = 1, os.path.join(out_d, name + '.png')
                    while os.path.exists(out):
                        k += 1; out = os.path.join(out_d, f'{name} ({k}).png')
                    png = base64.b64decode(m_.group(1))
                    if png[:8] != b'\x89PNG\r\n\x1a\n':
                        return self.send(400, {'error': 'not a picture'})
                    open(out, 'wb').write(png)
                    return self.send(200, {'ok': True, 'name': os.path.basename(out)})
                if body.get('action') == 'export':
                    return self.send(200, dmodel_export(game, mid, body))
                if body.get('action') == 'meta':
                    M = dmodel_meta(game); e = dmodel_meta_clean(body)
                    if e:
                        M[mid] = e
                    else:
                        M.pop(mid, None)
                    os.makedirs(os.path.join(GD(game), 'models'), exist_ok=True)
                    json.dump(M, open(os.path.join(GD(game), 'models', 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
                    return self.send(200, {'ok': True, 'meta': e})
                if body.get('action') == 'fav':
                    favs = [f for f in dmodel_favs(game) if f != mid] + ([mid] if body.get('on') else [])
                    os.makedirs(os.path.join(GD(game), 'models'), exist_ok=True)
                    json.dump(favs, open(os.path.join(GD(game), 'models', 'favorites.json'), 'w'))
                    return self.send(200, {'ok': True, 'favs': favs})
                return self.send(400, {'error': 'action'})
            if u == '/api/job':
                j = start_job(body.get('kind', ''), body.get('arg', ''), str(body.get('note') or '')[:300])
                return self.send(200, j.brief())
            if u == '/api/dolphinwelcome':
                if body.get('action') != 'bring':
                    return self.send(400, {'error': 'action must be bring'})
                st = load_settings(); st['dolphin_welcome'] = 'done'; st['dolphin_auto'] = True; save_settings(st)
                gl = [g['game'] for g in dolphin_inventory()['games'] if g['built'] and (g['saves'] or g['textures'])]
                j = start_job('dolphinbring', gl) if gl else None
                return self.send(200, {'job': j.brief() if j else None, 'games': len(gl), 'auto': True})
            if u == '/api/cheats':
                import cheatlist
                game = body.get('game', '')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                on = body.get('on')
                if not isinstance(on, list) or not all(isinstance(n, str) for n in on):
                    return self.send(400, {'error': 'on must be a list of names'})
                shown = [e['name'] for e in cheatlist.entries(game)]
                return self.send(200, {'on': cheatlist.save_on(GD(game), on, shown), 'cheats': len(shown)})
            if u == '/api/playshots':
                import playshots
                game = body.get('game', '')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                return self.send(200, {'shots': playshots.change(game, body, GAMES), 'keep': playshots.KEEP})
            if u == '/api/mediaask':
                g = str(body.get('game', ''))
                q = next((x for x in MEDIA_ASK if x['game'] == g), None)
                if not q:
                    return self.send(200, {'ok': True, 'started': []})
                MEDIA_ASK.remove(q)
                want = [k for k in ('music', 'movies') if body.get(k) and q.get(k)] if body.get('choice') == 'yes' else []
                if want:
                    threading.Thread(target=media_bring, args=(q, want), daemon=True).start()
                return self.send(200, {'ok': True, 'started': want})
            if u == '/api/clips':
                import clips
                game = body.get('game', '')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                if body.get('drop_autos'):
                    return self.send(200, {'dropped': clips.drop_autos(GD(game))})
                if body.get('export'):
                    try:
                        gj = json.load(open(os.path.join(GD(game), 'game.json'), encoding='utf-8'))
                    except (OSError, ValueError):
                        gj = {}
                    out = clips.export(GD(game), body['export'], gj.get('short_title') or gj.get('title') or game)
                    if IS_WIN:
                        subprocess.Popen(['explorer', '/select,', out])
                    if body.get('youtube'):
                        import webbrowser
                        webbrowser.open('https://www.youtube.com/upload')
                    return self.send(200, {'exported': out, 'clips': clips.listing(GD(game)), 'slots': clips.prefs()['slots'], 'reels': clips.reels(GD(game))})
                if body.get('remake') or body.get('join') or body.get('cut'):
                    try:
                        L = clips.change(GD(game), body)
                    except ValueError as e:
                        return self.send(400, {'error': str(e)})
                    j = start_job('cliprender', game)
                    return self.send(200, {'clips': L, 'slots': clips.prefs()['slots'], 'job': j.brief()})
                try:
                    L = clips.change(GD(game), body)
                except ValueError as e:
                    return self.send(400, {'error': str(e)})
                return self.send(200, {'clips': L, 'slots': clips.prefs()['slots'], 'reels': clips.reels(GD(game))})
            if u == '/api/gamepics':
                import gamepics
                game = body.get('game', '')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                try:
                    return self.send(200, gamepics.change(game, body, PROG, GAMES))
                except ValueError as e:
                    return self.send(400, {'error': str(e)})
            if u == '/api/savestates':
                import savestates
                game = body.get('game', '')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                return self.send(200, savestates.change(game, body, GAMES, pick=lambda: pick_path(True, 'export')))
            if u == '/api/pickfolder':
                what = str(body.get('what', ''))
                if what not in ('roms', 'n64'):
                    return self.send(400, {'error': 'which folder: roms or n64'})
                return self.send(200, {'path': pick_path(True, what), 'windows': IS_WIN})
            if u == '/api/hdpick':
                p = pick_path(body.get('kind') == 'folder')
                return self.send(200, {'path': p})
            if u == '/api/hdremove':
                game = body.get('game', '')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                if [j for j in JOBS.values() if j.status == 'running' and j.kind in ('play', 'record', 'hdimport', 'hdauto', 'hdquality', 'speedtest', 'prepare', 'prepareall')]:
                    return self.send(409, {'error': 'close the game (and wait for running jobs) first'})
                import hdtex
                which = str(body.get('which') or 'pack')
                try:
                    gone = hdtex.remove(game, which)
                except RuntimeError as e:
                    return self.send(400, {'error': str(e)})
                log(f'hd: removed {", ".join(gone)} of {game}')
                threading.Thread(target=scan_library, daemon=True).start()
                return self.send(200, {'ok': True})
            if u == '/api/rescan':
                lib_patch_built()
                threading.Thread(target=scan_library, daemon=True).start()
                return self.send(200, {'ok': True})
            if u == '/api/job_stop':
                j = JOBS.get(body.get('id', ''))
                if j and j.proc and j.status == 'running':
                    stop_job(j)
                return self.send(200, {'ok': True})
            if u == '/api/doctor/background':
                import bgwork
                st = body.get('stop')
                if st is None:
                    return self.send(200, {'running': bgwork.running()})
                if st == 'all':
                    n, left = bgwork.stop_all()
                else:
                    try:
                        ok = bgwork.stop(int(st))
                    except (TypeError, ValueError):
                        return self.send(400, {'error': 'not a piece of background work'})
                    n, left = (1, 0) if ok else (0, 1)
                log(f'doctor: background work stop {st}: {n} stopped, {left} not')
                return self.send(200, {'stopped': n, 'left': left, 'running': bgwork.running()})
            if u == '/api/doctor/cleanup':
                import tidy
                kinds = body.get('kinds')
                if not kinds:
                    return self.send(200, {'kinds': [{k: e[k] for k in ('kind', 'title', 'why', 'default', 'files', 'bytes')} |
                                                     {'games': sorted(e['games'].items(), key=lambda x: -x[1])[:5]} for e in tidy.scan(GAMES)]})
                busy = [j for j in JOBS.values() if j.status == 'running']
                if busy:
                    return self.send(409, {'error': f'wait until "{busy[0].title}" has finished (or stop it), then try again'})
                import bgwork
                if 'texcheck' in kinds and bgwork.running():
                    return self.send(409, {'error': 'a texture check is working in the background - stop it first (Background work, below), then try again'})
                try:
                    r = tidy.clean([str(k) for k in kinds], GAMES, dry=False)
                except ValueError as e:
                    return self.send(400, {'error': str(e)})
                log(f'doctor: cleanup {kinds}: {r["files"]} file(s), {r["bytes"]} bytes removed, {len(r["failed"])} failed')
                return self.send(200, {'done': {'files': r['files'], 'bytes': r['bytes'], 'failed': len(r['failed'])}})
            if u in ('/api/doctor/reset_settings', '/api/doctor/clear_shaders'):
                import doctor
                busy = [j for j in JOBS.values() if j.status == 'running']
                if busy and not body.get('dry'):
                    return self.send(409, {'error': f'wait until "{busy[0].title}" has finished (or stop it), then try again'})
                try:
                    r = (doctor.reset_settings(GAMES, bool(body.get('dry')), os.path.join(PROG, 'Save backups'), bool(body.get('controls')))
                         if u.endswith('reset_settings')
                         else doctor.clear_shader_caches(GAMES, bool(body.get('dry'))))
                except OSError as e:
                    return self.send(409, {'error': f'{e} - close the game first'})
                log(f'doctor: {u.rsplit("/", 1)[1]} {"(dry) " if body.get("dry") else ""}{r}')
                threading.Thread(target=scan_library, daemon=True).start()
                return self.send(200, {'done': r})
            if u == '/api/doctor/restore_config':
                import doctor
                if any(j.status == 'running' for j in JOBS.values()):
                    return self.send(409, {'error': 'wait until the running job has finished (or stop it), then try again'})
                r = doctor.restore_config(os.path.join(PROG, 'Save backups'), str(body.get('name', '')))
                log(f'doctor: restore_config {body.get("name")} -> {len(r)} file(s)')
                threading.Thread(target=scan_library, daemon=True).start()
                return self.send(200, {'done': r, 'backups': doctor.config_backups(os.path.join(PROG, 'Save backups'))})
            if u == '/api/controls':
                import sentinel_controls
                game = body.get('game', '')
                if game and (not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game))):
                    return self.send(400, {'error': 'unknown game'})
                if game and body.get('own') is False:
                    p = sentinel_controls.paths(GAMES, game)
                    if os.path.exists(p):
                        os.remove(p)
                else:
                    sentinel_controls.save(GAMES, body.get('controls') or {}, game or None)
                return self.send(200, sentinel_controls.load(GAMES, game or None))
            if u == '/api/cards':
                import sentinel_cards as sc
                game, act = body.get('game', ''), body.get('action', '')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                busy = [j for j in JOBS.values() if j.status == 'running']
                if busy and act not in ('export', 'dolphin_export', 'dolphin_folder'):
                    return self.send(409, {'error': f'wait until "{busy[0].title}" has finished (or stop it) - '
                                                    'a running game would overwrite the change'})
                try:
                    if act == 'backup':
                        r = sc.backup(GAMES, PROG, game, 'manual') or 'no card yet'
                    elif act == 'restore':
                        r = sc.restore(GAMES, PROG, game, str(body.get('file', '')))
                    elif act == 'export':
                        r = os.path.basename(sc.export(GAMES, PROG, game, int(body.get('n', -1))))
                    elif act == 'delete':
                        r = sc.delete(GAMES, PROG, game, int(body.get('n', -1)))
                    elif act == 'import':
                        r = f'slot {sc.import_drop(GAMES, PROG, game, str(body.get("file", "")))}'
                    elif act == 'fresh':
                        r = sc.fresh(GAMES, PROG, game) or 'new card'
                    elif act == 'dolphin_import':
                        r = f'slot {sc.dolphin_import(GAMES, PROG, game, int(body.get("source", -1)), body.get("save", ""), bool(body.get("replace")))}'
                    elif act == 'dolphin_export':
                        r = sc.dolphin_export(GAMES, PROG, game, int(body.get('n', -1)), int(body.get('source', -1)), bool(body.get('replace')))
                    elif act == 'dolphin_folder':
                        r = sc.set_dolphin_folder(PROG, str(body.get('folder', '')))
                    else:
                        return self.send(400, {'error': 'unknown action'})
                except OSError as e:
                    return self.send(409, {'error': f'{e} - close ' + ('Dolphin' if act.startswith('dolphin') else 'the game') + ' first'})
                log(f'cards: {game} {act} -> {r}')
                inf = sc.info(GAMES, PROG, game)
                try:
                    inf['dolphin'] = sc.dolphin_saves(GAMES, PROG, game)
                except (OSError, ValueError) as e:
                    inf['dolphin'] = {'sources': [], 'users': [], 'problem': str(e)}
                return self.send(200, {'file': r, 'info': inf})
            if u == '/api/allenv':
                import sentinel_settings
                e = {} if body.get('reset') else sentinel_settings.load_all(GAMES)
                e = sentinel_settings.apply(e, body.get('set') or {})
                os.makedirs(GAMES, exist_ok=True)
                safefile.write_json(os.path.join(GAMES, sentinel_settings.ALL_FILE), e)


                with LOCK:
                    names = [it.get('game') for it in LIB['items'] if it.get('game')]
                for gname in names:
                    try:
                        ge = game_env(gname); rec = sentinel_settings.recommended(GD(gname))
                        ch = {k: v for k, v in (body.get('set') or {}).items() if ge.get(k, '') == ''}
                        ov = sentinel_settings.overrides_recommended(ch, rec)
                        if ov and sentinel_settings.recommended_on(ge, e):
                            ge = sentinel_settings.with_rec_skip(ge, ov)
                            safefile.write_json(os.path.join(GD(gname), 'env.json'), ge)
                            with LOCK:
                                for it in LIB['items']:
                                    if it.get('game') == gname:
                                        it['env'] = dict(ge); it['eff'] = eff_env(gname)
                    except (OSError, ValueError):
                        pass
                threading.Thread(target=scan_library, daemon=True).start()
                return self.send(200, e)
            if u == '/api/uninstall':



                un = os.path.join(PROG, 'Uninstall Project Sentinel.exe')
                if not IS_WIN or not os.path.isfile(un):
                    return self.send(400, {'error': "This copy of Sentinel was not installed with SentinelSetup.exe, so there is no uninstaller - delete its folder by hand (your games folder is separate)."})
                if any(j.status == 'running' for j in JOBS.values()):
                    return self.send(400, {'error': 'a job is running - wait until it has finished (or stop it) first'})
                log('app: Uninstall Sentinel GC started from Settings - Sentinel closes')
                if not body.get('dry'):
                    subprocess.Popen([un, '/uninstall', PROG], cwd=os.path.dirname(PROG), creationflags=0x00000200, close_fds=True)
                    threading.Thread(target=lambda: (time.sleep(1.5), log('app: exiting for the uninstall'), os._exit(0)), daemon=True).start()
                return self.send(200, {'ok': True, 'uninstaller': un})
            if u == '/api/update':
                if body.get('check'):
                    update_check(force=True)
                    return self.send(200, {'update': update_brief()})
                with UPDATE_LOCK:
                    if UPDATE['state'] == 'downloading':
                        return self.send(200, {'update': update_brief()})
                    off = UPDATE['offer']
                    if not off:
                        return self.send(400, {'error': 'no newer release is known: this is the newest'})
                    if not off.get('sha256'):
                        return self.send(400, {'error': 'this release cannot be installed from here: open its page and download it', 'page': off.get('page')})
                    UPDATE.update(state='downloading', pct=0, error='')
                threading.Thread(target=update_fetch, daemon=True).start()
                return self.send(200, {'update': update_brief()})
            if u == '/api/restart':
                if any(j.status == 'running' for j in JOBS.values()):
                    return self.send(400, {'error': 'a job is running - wait until it has finished (or stop it), then restart'})
                cmd = os.environ.get('SENTINEL_RESTART_CMD')
                bat = os.path.join(PROG, 'Sentinel.bat')
                if not cmd and not (IS_WIN and os.path.exists(bat)):
                    return self.send(400, {'error': 'no Sentinel.bat next to the engine folder: close Sentinel and open it again by hand'})
                log('app: restart asked from the window' + (' (a new engine is waiting: it is installed now)' if engine_waiting() else ''))
                if cmd:
                    subprocess.Popen(cmd, shell=True)
                else:



                    flags = 0x00000008 | 0x00000200
                    subprocess.Popen([sys.executable, os.path.join(TOOLS, 'restart_helper.py'), str(os.getpid()), bat, LOG],
                                     creationflags=flags, cwd=PROG, close_fds=True)
                if '--no-exit-on-restart' not in A:
                    threading.Thread(target=lambda: (time.sleep(1.5), log('app: exiting for the restart'), os._exit(0)), daemon=True).start()
                return self.send(200, {'ok': True})
            if u == '/api/benchpick':
                game = body.get('game', '')
                if not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game)):
                    return self.send(400, {'error': 'unknown game'})
                try:
                    p = bench_pick_answer(game, body.get('answer', ''))
                except ValueError as e:
                    return self.send(400, {'error': str(e)})
                with LOCK:
                    for it in LIB['items']:
                        if it.get('game') == game:
                            it['bench_pick'] = p; it['env'] = game_env(game); it['eff'] = eff_env(game)
                return self.send(200, {'ok': True, 'pick': p, 'env': game_env(game), 'eff': eff_env(game)})
            if u == '/api/gameenv':
                game = body.get('game', '')
                legacy = game == '' and body.get('legacy')
                if not legacy and (not re.match(r'^[\w.-]+$', game) or not os.path.isdir(GD(game))):
                    return self.send(400, {'error': 'unknown game'})
                return self.send(200, game_env_set(game, body.get('set'), reset=bool(body.get('reset')), legacy=bool(legacy)))
            if u == '/api/desktopicon':
                it = next((x for x in LIB['items'] if x.get('path') == body.get('path') and x.get('game')), None)
                if not it:
                    return self.send(400, {'error': 'build the game first'})
                import gameicon
                try:
                    lnk, ico = gameicon.desktop_shortcut(GD(it['game']), it['game'], it.get('title') or it['game'], PROG, PY, CLI,
                                                         load_settings().get('game_icon', 'disc'), body.get('where') if not IS_WIN else None, art_path)
                except OSError as e:
                    return self.send(500, {'error': str(e)})
                return self.send(200, {'shortcut': lnk, 'icon': ico or ''})
            if u == '/api/music/export':
                items = body.get('items') if isinstance(body.get('items'), list) else []
                if not items or not all(isinstance(x, dict) for x in items):
                    return self.send(400, {'error': 'items must be a list of {key, title}'})
                folder, done = music_export(items, str(body.get('album') or ''))
                log(f'music: {len(done)} song(s) exported to {folder}')
                return self.send(200, {'folder': folder, 'written': done})
            if u == '/api/mymusic/remove':
                import mymusic
                if not mymusic.remove(PROG, str(body.get('id') or '')):
                    return self.send(404, {'error': 'no such song'})
                return self.send(200, my_music_state())
            if u == '/api/musicpos':
                key, pos = str(body.get('key') or ''), body.get('t')
                if not key or len(key) > 200 or not isinstance(pos, (int, float)) or isinstance(pos, bool) or not 0 <= pos < 400000:
                    return self.send(400, {'error': 'key and t (seconds) are needed'})
                return self.send(200, {'music_resume': music_place_save(key, pos)})
            if u == '/api/music':
                s = load_settings()
                code, out = music_prefs(s.get('music'), body)
                if code != 200:
                    return self.send(code, out)
                s['music'] = out
                save_settings(s)
                return self.send(200, ui_reply(s))
            if u == '/api/libprefs':
                s = load_settings()
                if 'favs' in body:
                    f = body['favs']
                    if not isinstance(f, list) or len(f) > 2000 or not all(isinstance(x, str) and len(x) < 1024 for x in f):
                        return self.send(400, {'error': 'favs must be a list of disc IDs / paths'})
                    s['favs'] = sorted(set(f))
                if 'game_icon' in body:
                    if body['game_icon'] not in ('disc', 'cover'):
                        return self.send(400, {'error': 'game_icon must be disc or cover'})
                    s['game_icon'] = body['game_icon']
                if 'lib_system' in body:
                    if body['lib_system'] not in ('', 'n64'):
                        return self.send(400, {'error': 'lib_system must be "" (GameCube) or n64'})
                    s['lib_system'] = body['lib_system']
                if 'dolphin_auto' in body:
                    s['dolphin_auto'] = bool(body['dolphin_auto'])
                if 'models_prepare_off' in body:
                    s['models_prepare_off'] = bool(body['models_prepare_off'])
                if 'dolphin_welcome' in body:
                    if body['dolphin_welcome'] not in ('', 'done', 'dismissed'):
                        return self.send(400, {'error': 'dolphin_welcome must be "", done or dismissed'})
                    s['dolphin_welcome'] = body['dolphin_welcome']
                if 'spine_header' in body:
                    if body['spine_header'] not in ('', 'always', 'off'):
                        return self.send(400, {'error': 'spine_header must be "", always or off'})
                    s['spine_header'] = body['spine_header']
                if 'show_logos' in body:
                    s['show_logos'] = bool(body['show_logos'])
                if 'page_fx_len' in body:
                    if body['page_fx_len'] not in PAGE_FX_LEN:
                        return self.send(400, {'error': 'page_fx_len must be one of ' + ', '.join(x or '(standard)' for x in PAGE_FX_LEN)})
                    s['page_fx_len'] = body['page_fx_len']
                if 'page_fx' in body:
                    if body['page_fx'] not in PAGE_FX:
                        return self.send(400, {'error': 'page_fx must be one of ' + ', '.join(x or '(default)' for x in PAGE_FX)})
                    s['page_fx'] = body['page_fx']
                if 'title_glint' in body:
                    s['title_glint'] = bool(body['title_glint'])
                if 'title_fx' in body:
                    if body['title_fx'] not in ('', 'glint', 'flash', 'scan'):
                        return self.send(400, {'error': 'title_fx must be one of (shuffle), glint, flash, scan'})
                    s['title_fx'] = body['title_fx']
                if 'belt' in body:
                    s['belt'] = bool(body['belt'])
                if 'update_check' in body:
                    s['update_check'] = bool(body['update_check'])
                    if not s['update_check']:
                        UPDATE['offer'] = None
                if 'title_repeat' in body:
                    s['title_repeat'] = bool(body['title_repeat'])
                if 'title_cols' in body:
                    if body['title_cols'] not in ('', 'classic'):
                        return self.send(400, {'error': 'title_cols must be (mixed) or classic'})
                    s['title_cols'] = body['title_cols']
                if 'launch_spin' in body:
                    s['launch_spin'] = bool(body['launch_spin'])
                if 'hero_sticky' in body:
                    s['hero_sticky'] = bool(body['hero_sticky'])
                if 'side_panel' in body:
                    if body['side_panel'] not in SIDE_PANEL:
                        return self.send(400, {'error': 'side_panel must be "" (clips + snapshots), clips, snapshots or off'})
                    s['side_panel'] = body['side_panel']
                for key, allowed, what in (('home_layout', HOME_LAYOUT, '"" (one screen) or stack'), ('page_turn', PAGE_TURN, '"" (up and down), vertical, flip (up and down, covers spin) or side'),
                                           ('hero_size', HERO_SIZE, '"" (compact), compact or full'), ('side_menu', SIDE_MENU, '"" (open), icons or auto'),
                                           ('attract', ATTRACT, '"" (off) or 2, 5, 10, 15 or 30 (minutes)'),
                                           ('clip_glow', CLIP_GLOW, '"" (5) or 0 (off) to 20 (four times as far)'),
                                           ('clip_glow_sat', CLIP_GLOW_SAT, '"" (5) or 1 (faint) to 10 (double)'),
                                           *[(f'glow_{pl}_reach', CLIP_GLOW, '"" (the page\'s own level) or 0 (off) to 20') for pl in GLOW_PLACES],
                                           *[(f'glow_{pl}_sat', CLIP_GLOW_SAT, '"" (the page\'s own level) or 1 to 10') for pl in GLOW_PLACES]):
                    if key in body:
                        if body[key] not in allowed:
                            return self.send(400, {'error': f'{key} must be {what}'})
                        s[key] = body[key]
                if 'snap_fx' in body:
                    if body['snap_fx'] not in SNAP_FX:
                        return self.send(400, {'error': 'snap_fx must be "" (crossfade), blur, slide, zoom or shuffle'})
                    s['snap_fx'] = body['snap_fx']
                if 'hero_snaps' in body:
                    s['hero_snaps'] = bool(body['hero_snaps'])
                if 'hero_reel' in body:
                    s['hero_reel'] = bool(body['hero_reel'])
                if 'hero_reel_hold' in body:
                    s['hero_reel_hold'] = bool(body['hero_reel_hold'])
                if 'hover_size' in body:
                    if body['hover_size'] not in HOVER_SIZES:
                        return self.send(400, {'error': 'hover_size must be off, 110..200 (steps of 10), orig or empty'})
                    s['hover_size'] = body['hover_size']
                if 'lib_order' in body:
                    o = body['lib_order']
                    if not isinstance(o, list) or len(o) > 5000 or not all(isinstance(x, str) and len(x) < 1024 for x in o):
                        return self.send(400, {'error': 'lib_order must be a list of disc paths'})
                    s['lib_order'] = list(dict.fromkeys(o))
                if 'view' in body:
                    if body['view'] not in ('home', 'grid', 'list', 'tables'):
                        return self.send(400, {'error': 'view must be home, grid, list or tables'})
                    s['lib_view'] = body['view']
                if 'theme' in body:
                    if body['theme'] not in THEME_IDS:
                        return self.send(400, {'error': 'unknown theme'})
                    s['theme'] = body['theme']
                if 'theme_color' in body:
                    c = body['theme_color']
                    if not isinstance(c, str) or not re.match(r'^[a-z]{0,20}$', c):
                        return self.send(400, {'error': 'unknown theme colour'})
                    s['theme_color'] = c
                if 'update_first' in body:
                    uf = body['update_first']
                    if not isinstance(uf, list) or len(uf) > 3 or not all(isinstance(x, str) and len(x) < 1024 for x in uf):
                        return self.send(400, {'error': 'update_first: up to three games'})
                    s['update_first'] = [x for i, x in enumerate(uf) if x and x not in uf[:i]]
                if 'media_after' in body:
                    if body['media_after'] not in ('ask', 'always', 'never'):
                        return self.send(400, {'error': 'media_after: ask, always or never'})
                    s['media_after'] = body['media_after']
                if 'hide_paths' in body:
                    s['hide_paths'] = bool(body['hide_paths'])
                if 'theme_anim' in body:
                    s['theme_anim'] = bool(body['theme_anim'])
                if 'dune_grain' in body:
                    if body['dune_grain'] not in ('', 'white', 'gold', 'red', 'black', 'blue'):
                        return self.send(400, {'error': 'dune_grain: "", white, gold, red, black or blue'})
                    s['dune_grain'] = body['dune_grain']
                if 'themes_hidden' in body:
                    hd = body['themes_hidden']
                    if not isinstance(hd, list) or not all(x in THEME_IDS and x != 'original' for x in hd):
                        return self.send(400, {'error': 'themes_hidden: a list of theme ids (not original)'})
                    s['themes_hidden'] = sorted(set(hd))
                if 'spin_covers' in body:
                    s['spin_covers'] = bool(body['spin_covers'])
                if 'clip_slots' in body:
                    if body['clip_slots'] not in (5, 10, 25, 0):
                        return self.send(400, {'error': 'clip_slots: 5, 10, 25 or 0 (unlimited)'})
                    s['clip_slots'] = body['clip_slots']
                if 'clip_quality' in body:
                    if body['clip_quality'] not in ('game', '720', '1080', '1440'):
                        return self.send(400, {'error': 'clip_quality: game, 720, 1080 or 1440'})
                    s['clip_quality'] = body['clip_quality']
                if 'jump_leadin' in body:
                    if body['jump_leadin'] not in (0, 3, 5, 10, 15, 20):
                        return self.send(400, {'error': 'jump_leadin: 0 (off), 3, 5, 10, 15 or 20 seconds'})
                    s['jump_leadin'] = body['jump_leadin']
                if 'hover_clip' in body:
                    if body['hover_clip'] not in ('', 'highlight', 'off'):
                        return self.send(400, {'error': 'hover_clip: "" (walk through), highlight or off'})
                    s['hover_clip'] = body['hover_clip']
                if 'spin_style' in body:
                    if body['spin_style'] not in SPIN_STYLES:
                        return self.send(400, {'error': 'spin_style: one of ' + ', '.join(repr(x) for x in SPIN_STYLES)})
                    s['spin_style'] = body['spin_style']
                if 'spin_secs' in body:
                    if str(body['spin_secs']) not in SPIN_SECS:
                        return self.send(400, {'error': 'spin_secs: one of ' + ', '.join(SPIN_SECS)})
                    s['spin_secs'] = str(body['spin_secs'])

                if 'mm_on' in body:
                    s['mm_on'] = bool(body['mm_on'])
                if 'mm_detail' in body:
                    if body['mm_detail'] not in ('clip', 'full'):
                        return self.send(400, {'error': 'mm_detail: clip or full'})
                    s['mm_detail'] = body['mm_detail']
                if 'mm_hover' in body:
                    if body['mm_hover'] not in ('off', 'clip', 'full'):
                        return self.send(400, {'error': 'mm_hover: off, clip or full'})
                    s['mm_hover'] = body['mm_hover']
                if 'mm_bg_on' in body:
                    s['mm_bg_on'] = bool(body['mm_bg_on'])
                if 'mm_bg_games' in body:
                    gl = body['mm_bg_games']
                    if not isinstance(gl, list) or len(gl) > 3 or not all(isinstance(x, str) and re.match(r'^[\w.-]*$', x) for x in gl):
                        return self.send(400, {'error': 'mm_bg_games: up to 3 game names'})
                    s['mm_bg_games'] = gl
                if 'mm_shuffle' in body:
                    s['mm_shuffle'] = bool(body['mm_shuffle'])
                if 'mm_skip' in body:
                    v = body['mm_skip']
                    if not isinstance(v, list) or len(v) > 5000 or not all(isinstance(x, str) and len(x) <= 300 and re.match(r'^[\w.-]+\|', x) for x in v):
                        return self.send(400, {'error': 'mm_skip: a list of "game|song"'})
                    s['mm_skip'] = sorted(set(v))
                if 'mm_start' in body:
                    v = body['mm_start']
                    if not isinstance(v, str) or len(v) > 300 or (v and not re.match(r'^[\w.-]+\|', v)):
                        return self.send(400, {'error': 'mm_start: "game|song" or ""'})
                    s['mm_start'] = v
                if 'mm_bg_song' in body:
                    v = body['mm_bg_song']
                    if not isinstance(v, str) or len(v) > 300 or (v and not re.match(r'^[\w.-]+\|', v)):
                        return self.send(400, {'error': 'mm_bg_song: "game|song" or ""'})
                    s['mm_bg_song'] = v
                if 'sound_profiles' in body:
                    sp = body['sound_profiles']
                    import sentinel_settings as _ss
                    snd = {k for k, *_ in _ss.SETTINGS if _ss.GROUP.get(k) in ('sound', 'speakers')}
                    if (not isinstance(sp, dict) or len(sp) > 20 or not all(isinstance(n, str) and 0 < len(n) <= 40 and isinstance(v, dict)
                            and all(k in snd and isinstance(x, str) and len(x) <= 20 for k, x in v.items()) for n, v in sp.items())):
                        return self.send(400, {'error': 'sound_profiles: {name: {sound setting: value}}, up to 20'})
                    s['sound_profiles'] = sp
                for k in ('mm_vol_bg', 'mm_vol_hover'):
                    if k in body:
                        v = body[k]
                        if not isinstance(v, (int, float)) or not 0 <= v <= 100:
                            return self.send(400, {'error': f'{k}: 0-100'})
                        s[k] = int(v)
                for k in ('mm_mute_bg', 'mm_mute_hover'):
                    if k in body:
                        s[k] = bool(body[k])
                if 'dock_min' in body:
                    s['dock_min'] = bool(body['dock_min'])
                if 'sort' in body:
                    if body['sort'] not in ('rec', 'name', 'last', 'most'):
                        return self.send(400, {'error': 'unknown sort'})
                    s['lib_sort'] = body['sort']
                save_settings(s)
                return self.send(200, ui_reply(s))
            if u == '/api/n64':
                s = load_settings()
                act = body.get('action', '')
                if act == 'pick':
                    return self.send(200, {'path': pick_path(True, 'n64')})
                if act in ('later', 'never'):
                    if act == 'never':
                        s['n64_prompt'] = act
                        save_settings(s)
                    N64_LATER[0] = act == 'later'
                    (LIB.get('n64') or {})['prompt'] = act
                    return self.send(200, ui_reply(s))
                if act == 'set':
                    p = (body.get('path') or '').strip().strip('"')
                    if not p or not os.path.isdir(p):
                        return self.send(400, {'error': f'folder not found: {p}'})
                    s['n64_dir'], s['n64_prompt'] = os.path.abspath(p), 'done'
                    save_settings(s)
                    (LIB.get('n64') or {}).update(dir=s['n64_dir'], prompt='done')
                    j = start_job('n64setup', s['n64_dir'])
                    return self.send(200, {'job': j.id, 'settings': ui_reply(s)})
                if act == 'sync':
                    j = start_job('n64setup', '')
                    return self.send(200, {'job': j.id})
                return self.send(400, {'error': 'unknown N64 action'})
            if u == '/api/library':
                return self.send(200, library_action(body))
            if u == '/api/settings':
                s = load_settings()
                roms = (body.get('roms_dir') or '').strip().strip('"')
                if roms and not os.path.isdir(roms):
                    return self.send(400, {'error': f'folder not found: {roms}'})
                s['roms_dir'] = roms
                save_settings(s)
                threading.Thread(target=scan_library, daemon=True).start()
                return self.send(200, ui_reply(s))
            if u == '/api/guide':
                game, links = body.get('game'), body.get('links')
                if not isinstance(game, str) or not game or len(game) > 1024:
                    return self.send(400, {'error': 'game must be a disc ID or path'})
                if not isinstance(links, list) or len(links) > 30:
                    return self.send(400, {'error': 'links must be a list of at most 30'})
                clean = []
                for x in links:
                    if not isinstance(x, dict) or not guide_url_ok(x.get('url')) or not isinstance(x.get('name'), str):
                        return self.send(400, {'error': 'each link needs a name and an http(s) address'})
                    clean.append({'name': x['name'].strip()[:80] or x['url'], 'url': x['url'].strip()})
                s = load_settings()
                gl = dict(s.get('guide_links') or {})
                if clean:
                    gl[game] = clean
                else:
                    gl.pop(game, None)
                s['guide_links'] = gl
                save_settings(s)
                return self.send(200, ui_settings())
            if u in ('/api/guidecopy', '/api/guidecheck', '/api/guidedel'):
                import guidecopy
                key = body.get('game')
                if not isinstance(key, str) or not key or len(key) > 1024:
                    return self.send(400, {'error': 'game must be a disc ID or path'})
                if u == '/api/guidecopy':
                    url = body.get('url')
                    if not guide_url_ok(url):
                        return self.send(400, {'error': 'only http(s) addresses can be saved'})
                    if (GUIDE_SAVING.get(key) or {}).get('status') == 'saving':
                        return self.send(409, {'error': 'a copy of another page is still being saved for this game'})
                    GUIDE_SAVING[key] = {'url': url.strip(), 'status': 'saving', 'msg': ''}
                    threading.Thread(target=guide_save_bg, args=(key, url.strip(), str(body.get('name') or '')[:80]), daemon=True).start()
                    return self.send(200, {'saving': GUIDE_SAVING[key]})
                gid = body.get('id')
                if not isinstance(gid, str) or not re.fullmatch(r'[0-9a-f]{12}', gid):
                    return self.send(400, {'error': 'id'})
                if u == '/api/guidedel':
                    return self.send(200, {'ok': guidecopy.remove(guides_root(), key, gid)})
                try:
                    return self.send(200, guidecopy.check(guides_root(), key, gid))
                except Exception as ex:
                    return self.send(200, {'error': f'Could not reach the page: {ex}'})
            if u == '/api/openurl':
                url = body.get('url')
                if not guide_url_ok(url):
                    return self.send(400, {'error': 'only http(s) addresses open'})
                OPENED.append(url.strip())
                del OPENED[:-20]
                if IS_WIN:
                    import webbrowser
                    threading.Thread(target=webbrowser.open, args=(url.strip(),), daemon=True).start()
                return self.send(200, {'ok': True})
            if u == '/api/open':
                what = body.get('what', '')
                target = {'program': PROG, 'reports': os.path.join(PROG, 'reports'), 'knowledge': os.path.join(ENGINE, 'knowledge'),
                          'support': os.path.join(PROG, 'support'),
                          'roms': load_settings().get('roms_dir', ''),
                          'hddrop': os.path.join(PROG, 'Dolphin HD Textures drop here'),
                          'artdir': os.path.join(PROG, 'Artwork'),
                          'savbackups': os.path.join(PROG, 'Save backups'),
                          'savdrop': os.path.join(PROG, 'Saves drop here'),
                          'exports': os.path.join(PROG, 'Model exports'),
                          'musicexports': os.path.join(PROG, 'Music exports')}.get(what)
                if what == 'texedits':
                    import hdpick
                    g = str(body.get('game', ''))
                    target = hdpick.edits_dir(PROG, g) if re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', g) and '..' not in g else ''
                if what == 'exports' and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', str(body.get('game', ''))) and '..' not in str(body.get('game', '')):
                    target = os.path.join(target, str(body['game']))
                if what in ('hddrop', 'artdir', 'savbackups', 'savdrop', 'texedits', 'exports', 'musicexports') and target:
                    os.makedirs(target, exist_ok=True)
                if target and os.path.isdir(target) and IS_WIN:
                    os.startfile(target)
                return self.send(200, {'ok': bool(target)})
        except ValueError as e:
            return self.send(400, {'error': str(e)})
        except Exception as e:

            import traceback
            log(f'request {u} failed: {type(e).__name__}: {str(e)[:200]} | ' + ' / '.join(x.strip() for x in traceback.format_exc().strip().splitlines()[-4:])[:400])
            return self.send(500, {'error': f'{type(e).__name__}: {str(e)[:200]}'})
        return self.send(404, {'error': 'not found'})


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True



    request_queue_size = 128


WINDOW_AWAKE = ['--disable-background-timer-throttling', '--disable-renderer-backgrounding',
                '--disable-backgrounding-occluded-windows',
                '--disable-features=IntensiveWakeUpThrottling,CalculateNativeWinOcclusion']


def open_window(url):
    if '--no-window' in A:
        return
    if IS_WIN:
        for p in (os.path.expandvars(r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe'),
                  os.path.expandvars(r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe')):
            if os.path.exists(p):




                prof = os.path.join(PROG, 'engine', 'window_profile')
                os.makedirs(prof, exist_ok=True)
                subprocess.Popen([p, f'--app={url}', '--window-size=1320,880', '--autoplay-policy=no-user-gesture-required',
                                  f'--user-data-dir={prof}', '--no-first-run', '--no-default-browser-check', *WINDOW_AWAKE])
                return
    import webbrowser
    webbrowser.open(url)


ART_SCHEMA = 2


def art_refresh_once():
    ""


    art = os.path.join(CACHE, 'art')
    mark = os.path.join(art, f'.schema{ART_SCHEMA}_tried')
    try:
        db = json.load(open(os.path.join(art, 'gametdb_EN.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return
    hq_mark = os.path.join(art, '.hq1_tried')
    logo_mark = os.path.join(art, '.logo1_tried')
    if (db.get('_schema', 1) >= ART_SCHEMA or os.path.exists(mark)) and os.path.exists(hq_mark) and os.path.exists(logo_mark):
        return
    mark = (mark if not os.path.exists(mark) and db.get('_schema', 1) < ART_SCHEMA else
            hq_mark if not os.path.exists(hq_mark) else logo_mark)
    for _ in range(600):
        if LIB['items'] and not LIB['scanning']:
            break
        time.sleep(1)
    if any(j.status == 'running' for j in JOBS.values()):
        return
    try:
        open(mark, 'w').write(time.strftime('%Y-%m-%d %H:%M'))
        job = start_job('artwork', '')
        log('app: artwork refreshed (newer details / GameTDB HQ covers, v1.79)')
        threading.Thread(target=art_once_watch, args=(job, mark), daemon=True).start()
    except (ValueError, OSError) as e:
        log(f'app: artwork refresh skipped ({e})')


def art_once_watch(job, mark):
    ""


    for _ in range(4 * 3600):
        st = getattr(job, 'status', 'done')
        if st not in ('running', 'queued', 'waiting'):
            break
        time.sleep(1)
    if getattr(job, 'status', 'done') != 'done':
        try:
            os.remove(mark)
            log(f'app: the one-time artwork run did not finish ({job.status}) - it runs again at the next start')
        except OSError:
            pass


def main():
    global last_seen
    port = int(A[A.index('--port') + 1]) if '--port' in A else 0
    srv = Server(('127.0.0.1', port), Handler)
    port = srv.server_address[1]
    url = f'http://127.0.0.1:{port}/#{TOKEN}'
    log(f'app started on port {port} (engine {engine_version()})')
    print(f'Sentinel GC is running: {url}\n(close the Sentinel window to quit)', flush=True)
    try:
        libpaths.relocate_all(GAMES, IMPORT, PROG, log)
    except Exception as e:
        log(f'[library] could not check for moved games ({e})')
    n_last = lib_load_last()
    if n_last:
        log(f'library: {n_last} games shown from the last start while the discs are read again')
    threading.Thread(target=scan_library, daemon=True).start()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=update_watch, daemon=True).start()
    if '--no-window' not in A:
        threading.Thread(target=art_refresh_once, daemon=True).start()
    open_window(url)
    idle = 0 if '--no-window' not in A else 10 ** 9
    tick = time.time()
    while True:
        time.sleep(5)
        now = time.time()
        if after_sleep(tick, now, last_seen) != last_seen:
            log(f'app: the PC slept for {int((now - tick) // 60)} min - the window gets {IDLE_LIMIT // 60} min to come back before the app quits')
            last_seen = after_sleep(tick, now, last_seen)
        tick = now
        busy = any(j.status == 'running' for j in JOBS.values()) or LIB['scanning']
        if idle == 0 and should_exit(time.time(), last_seen, bye_at, busy, win_hidden):
            log('app: window closed' + (' (it said goodbye)' if bye_at and last_seen <= bye_at else
                                        f' (no requests for {(IDLE_HIDDEN if win_hidden else IDLE_LIMIT) // 60} min'
                                        + (', hidden' if win_hidden else '') + ')') + ', exiting')
            srv.shutdown()
            return


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    try:
        main()
    except Exception:
        import traceback
        log('app CRASHED:\n' + traceback.format_exc())
        raise
