#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --only env: -"""





















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, os, re, shutil, subprocess, sys, tempfile, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
import libpaths
import clips

GAMES = os.environ.get('SENTINEL_GAMES') or os.path.join(ROOT, 'games')
MOVIE_EXT = ('.thp', '.mad', '.vid', '.h4m', '.bik', '.str', '.sfd', '.vp6', '.mov', '.mpg', '.m2v', '.mo', '.mobi', '.mvd')
WAIT_CALL = 240
OPEN_SECS = 30
MAX_SECS = 900


def gdir(game):
    return libpaths.game_dir(game, GAMES)


def launch(game):
    return json.load(open(os.path.join(gdir(game), 'launch.json'), encoding='utf-8'))


def entry(game, seen=False):
    ""



    import sentinel_operator
    e = sentinel_operator.spec(game, 'movie_test', gdir(game))
    if e or not seen:
        return e
    try:
        return learn(game, log=lambda *a: None, write=False)
    except Exception:
        return None


def learned(game):
    try:
        return json.load(open(os.path.join(gdir(game), 'learned_calls.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def seen_players(game):
    ""

    out = []
    for d in {gdir(game), (launch(game).get('cwd') if os.path.exists(os.path.join(gdir(game), 'launch.json')) else None)} - {None}:
        try:
            for ln in open(os.path.join(d, 'movieplayers.txt'), encoding='utf-8', errors='replace'):
                f = ln.rstrip('\n').split('\t')
                if len(f) >= 5 and re.match(r'^[0-9a-f]{8}$', f[2]) and re.match(r'^[0-9a-f]{8}$', f[3]):
                    out.append(tuple(f[:5]))
        except OSError:
            pass
    return out


def spelled_prefix(p, rel):
    ""




    p = p.lstrip()
    d = os.path.dirname(rel).replace('\\', '/').strip('/')
    if d:
        n = p.replace('\\', '/')
        if n.lower().endswith(d.lower() + '/'):
            extra = p[:len(p) - len(d) - 1]
            if extra and extra[-1] not in '/\\:':
                return p[len(extra):]
    return p


def learn(game, log=print, write=True):
    ""



    seen = seen_players(game)
    if not seen:
        return None
    from collections import Counter
    player, first = Counter((x[2], x[3]) for x in seen).most_common(1)[0][0]
    pre = Counter()
    for rel, sp, pl, _fw, _cs in seen:
        if pl != player:
            continue
        b = os.path.basename(rel).lower(); i = sp.lower().rfind(b)
        if i >= 0 and i + len(b) == len(sp):
            pre[spelled_prefix(sp[:i], rel)] += 1
    prefix = pre.most_common(1)[0][0] if pre else ''
    old = learned(game)
    ent = {'_why': 'v2.01t movie player finder (tools/movietest.py learn; runtime/dvd.c movie_player_note): seen '
                   f'{len(seen)} time(s) opening a movie', 'player': f'0x{player}',
           'cheat_calls': [{'addr': f'0x{player}', 'expect': f'0x{first}', 'word': '0x80001800', 'fn': '0x80001810',
                            'why': 'the game\'s own movie player: a movie-test run plays the asked movie first when the game starts its first one'}],
           'movie_test': {'play': f'0x{player}', 'path': prefix + '{file}', 'start_secs': 0.05, 'args_try': [[0, 0], [1, 1]],
                          'why': f'learned: the player {player}, the game spells a movie "{prefix}<file>"'}}
    if old.get('player') == ent['player'] and old.get('movie_test', {}).get('path') == ent['movie_test']['path']:
        return old.get('movie_test')
    if not write:
        return ent['movie_test']
    json.dump(ent, open(os.path.join(gdir(game), 'learned_calls.json'), 'w', encoding='utf-8'), indent=1)
    log(f'movietest: {game}: the game\'s movie player is {player} (it spells a movie "{prefix}<file>") - learned')
    return ent['movie_test']


def has_call(game):
    ""
    src = os.path.join(gdir(game), 'src')
    try:
        return any('0x80001810u' in open(os.path.join(src, f), encoding='utf-8', errors='replace').read()
                   for f in os.listdir(src) if f.startswith('code_') and f.endswith('.c'))
    except OSError:
        return False


def convert(game, log=print):
    ""
    try:
        imp = json.load(open(os.path.join(gdir(game), 'game.json'), encoding='utf-8'))['import_dir']
    except (OSError, ValueError, KeyError):
        return False
    log(f'movietest: {game}: converting the game again with its movie player call (a few minutes)')
    p = subprocess.run([sys.executable, os.path.join(TOOLS, 'gcport.py'), 'port', imp, '--name', game], cwd=ROOT,
                       capture_output=True, text=True, errors='replace', creationflags=(0x08000000 if sys.platform == 'win32' else 0))
    if p.returncode:
        log('  the conversion failed: ' + ((p.stdout + p.stderr).strip().splitlines() or ['?'])[-1][:200])
    return p.returncode == 0


def disc_movies(game, e):
    ""
    L = launch(game)
    files = next((a for a in L.get('args', []) if isinstance(a, str) and os.path.basename(os.path.normpath(a)).lower() == 'files'
                  and os.path.isdir(a)), None)
    if not files:
        return []
    skip = re.compile(e['skip'], re.I) if e.get('skip') else None
    out = []
    for dp, _dn, fs in os.walk(files):
        for f in sorted(fs):
            if f.lower().endswith(MOVIE_EXT) and not (skip and skip.search(f)):
                p = os.path.join(dp, f)
                out.append((libpaths.rel_name(p, files), os.path.getsize(p)))
    return sorted(out)


def name_of(rel):
    ""
    return re.sub(r'[^\w.-]+', '_', os.path.splitext(os.path.basename(rel))[0])[:80] or 'movie'


def kept_whole(game, rel):
    c = clips.captured(gdir(game)).get(name_of(rel))
    return bool(c and not c.get('partial') and os.path.exists(os.path.join(clips.movies_dir(gdir(game)), c.get('file', ''))))


def run_one(game, e, rel, log=print, args=None):
    ""
    L = launch(game)
    gd = gdir(game)
    md = clips.movies_dir(gd); os.makedirs(md, exist_ok=True)
    name = name_of(rel)
    work = os.path.join(md, name + '.part.mp4')
    d = tempfile.mkdtemp(prefix='sentinel_movietest_')
    start = int(float(e.get('start_secs', 30)) * 59.94)
    path = e.get('path', '{file}').replace('{file}', os.path.basename(rel)).replace('{path}', rel)
    a2, a3 = args if args else (int(e.get('a2', 0)), int(e.get('a3', 0)))
    spec = (f'play={e["play"]};a2={a2};a3={a3};secs=0;start={start};strs={path}' + (';swap=1' if e.get('swap') else ''))
    env = dict(os.environ, SOUND_TEST=spec, CLIP_OUT=work, CLIP_FROM='call', CLIP_TO=str(start + 1 + int(MAX_SECS * 59.94)),
               CLIP_STATE='0', CLIP_THUMB_SECS='3', HIDDENWINDOW='1', VOLUME='0', NOTRACE='1', LEARN='0', AUTOSAVE='0', AUTO_RECORD='0', MOVIE_CAPTURE='0',
               MEMCARD_A=os.path.join(d, 'card.raw'), RUN_SECONDS=str(int(start / 59.94 + MAX_SECS + WAIT_CALL + 30)))
    for k in ('REC', 'REPLAY', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'STATE_TEST', 'AUDIO_DUMP', 'TURBO',
              'MUSIC_DUMP', 'DASHCAM', 'CLIP_AUTO', 'HDLEARN', 'MUSIC_VOL', 'VOICE_VOL', 'SFX_VOL'):
        env.pop(k, None)
    if e.get('pad'):
        env['PAD_SCRIPT'] = e['pad']
    if sys.platform != 'win32':
        env.setdefault('SDL_VIDEODRIVER', 'dummy'); env.setdefault('SDL_AUDIODRIVER', 'dummy'); env.setdefault('HOSTAUDIO_SIM', os.devnull)
        env.setdefault('GPU', '1')
    if os.environ.get('MOVIETEST_LOG'):
        logp = os.environ['MOVIETEST_LOG']
    else:
        logp = None
    logp = logp or os.path.join(d, 'log.txt')
    env.pop('NODVDTRACE', None)
    base = os.path.basename(rel).lower()
    never = False
    try:
        with open(logp, 'w', encoding='utf-8', errors='replace') as lf:
            pr = subprocess.Popen([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=lf, stderr=subprocess.STDOUT,
                                  creationflags=(0x08000000 if sys.platform == 'win32' else 0))
            t0 = time.time(); called = None; opened = False
            while pr.poll() is None:
                time.sleep(1)
                try:
                    tx = open(logp, encoding='utf-8', errors='replace').read()
                except OSError:
                    tx = ''
                mk = '[sndtest] the game made the call'
                if called is None and mk in tx:
                    called = time.time()
                if called and not opened:
                    opened = any(base in ln.lower() for ln in tx.splitlines() if ln.startswith('[dvd] read') and tx.find(ln) > tx.find('[sndtest] song 0 starts'))
                late = called is None and time.time() - t0 > WAIT_CALL
                if (called and not opened and time.time() - called > OPEN_SECS) or late or time.time() - t0 > int(env['RUN_SECONDS']) + 300:
                    never = 'late' if late else 'open' if called is not None and not opened else ''
                    pr.kill(); pr.wait(); break
        text = open(logp, encoding='utf-8', errors='replace').read()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if never:
        for p in (work, work[:-4] + '.jpg'):
            try:
                os.remove(p)
            except OSError:
                pass
        return None, (f'the game never started a movie within {WAIT_CALL} s of starting (its player is called then)' if never == 'late'
                      else f'the game\'s player never read the file within {OPEN_SECS} s of the call')
    st = re.search(r'^\[sndtest\] the game made the call at VI field (\d+)', text, re.M)
    an = re.search(r'^\[sndtest\] song \d+: the game\'s function answered (-?\d+)', text, re.M)
    dn = re.search(r'^\[sndtest\] done: .* at VI field (\d+)', text, re.M)

    def drop():
        for p in (work, work[:-4] + '.jpg'):
            try:
                os.remove(p)
            except OSError:
                pass
    if not st:
        drop(); return None, 'the game never reached the moment the movie player can be called'
    if not an or not dn:
        drop(); return None, 'the game\'s movie player did not come back (the movie did not end)'
    secs = (int(dn.group(1)) - int(st.group(1))) / 59.94
    if secs < 1.0 or not os.path.exists(work) or os.path.getsize(work) < 10000:
        drop()
        if any(base in ln.lower() for ln in text.splitlines() if ln.startswith('[dvd] read') and text.find(ln) > text.find('[sndtest] song 0 starts')):
            return None, ('ASYNC: the player read the file and came back at once - this game plays its movies in the background '
                          '(started here, shown by its main loop): not supported yet')
        return None, f'the player came back at once ({secs:.1f} s): it did not play this file'
    out = os.path.join(md, name + '.mp4')
    os.replace(work, out)
    if os.path.exists(work[:-4] + '.jpg'):
        os.replace(work[:-4] + '.jpg', out[:-4] + '.jpg')
    m = clips.captured(gd)
    m[name] = {'file': name + '.mp4', 'disc_file': rel, 'partial': False, 'secs': round(secs, 1), 'when': int(time.time()),
               'from': 'movie test'}
    tmp = os.path.join(md, 'captured.json.tmp')
    json.dump(m, open(tmp, 'w', encoding='utf-8'), indent=1); os.replace(tmp, os.path.join(md, 'captured.json'))
    return name, f'{secs:.0f} s'


def state(game):
    try:
        return json.load(open(os.path.join(clips.movies_dir(gdir(game)), 'movietest.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def save_state(game, s):
    md = clips.movies_dir(gdir(game)); os.makedirs(md, exist_ok=True)
    json.dump(s, open(os.path.join(md, 'movietest.json'), 'w', encoding='utf-8'), indent=1)


def todo(game, e=None):
    ""
    e = e or entry(game)
    if not e:
        return []
    failed = state(game).get('failed', {})
    sig = sig_now()
    return [rel for rel, _sz in disc_movies(game, e) if not kept_whole(game, rel) and failed.get(rel) != sig]


def sig_now():
    ""
    import hashlib
    h = hashlib.sha1()
    for p in (os.path.join(TOOLS, 'movietest.py'), os.path.join(ROOT, 'runtime', 'sndtest.c'), os.path.join(TOOLS, 'knowngames.json')):
        try:
            h.update(open(p, 'rb').read())
        except OSError:
            pass
    return h.hexdigest()[:12]


def run(game, only=None, log=print):
    e = entry(game)
    if not e and learn(game, log):
        e = entry(game)
    if not e:
        log(f'movietest: {game}: no movie test known for this game - the player is learned the first time the game is seen '
            f'opening a movie (play it, or Update)'); return None
    if not has_call(game):
        if not convert(game, log) or not has_call(game):
            log(f'movietest: {game}: the game could not be converted with its movie player call - stopped'); return None
    want = [r for r in todo(game, e) if not only or name_of(r) == only or r == only]
    made = []
    s = state(game)
    for rel in want:
        log(f'movietest: {game}: the game plays {rel} (hidden)')
        t0 = time.time()
        tries = e.get('args_try') or [None]
        for k, args in enumerate(tries):
            name, why = run_one(game, e, rel, log, args)
            if why.startswith('ASYNC') and not e.get('swap'):
                log('  the player starts movies in the background - trying again with our movie put into the game\'s own call')
                e = dict(e, swap=1, args_try=[args])
                lj = learned(game)
                if lj.get('movie_test'):
                    lj['movie_test']['swap'] = 1
                    json.dump(lj, open(os.path.join(gdir(game), 'learned_calls.json'), 'w', encoding='utf-8'), indent=1)
                name, why = run_one(game, e, rel, log, args)
            if name or k + 1 == len(tries) or 'never started a movie' in why or why.startswith('ASYNC'):
                break
            log(f'  not with {args}: {why} - trying {tries[k + 1]}')
        if name and tries[0] is not None and len(tries) > 1:
            e = dict(e, a2=args[0], a3=args[1], args_try=[args])
            lj = learned(game)
            if lj.get('movie_test'):
                lj['movie_test'].update(a2=args[0], a3=args[1], args_try=[args])
                json.dump(lj, open(os.path.join(gdir(game), 'learned_calls.json'), 'w', encoding='utf-8'), indent=1)
        if name:
            made.append(name); log(f'  kept {name}.mp4 ({why}, made in {time.time() - t0:.0f} s)')
            s.setdefault('failed', {}).pop(rel, None)
        else:
            log(f'  not kept: {why}'); s.setdefault('failed', {})[rel] = sig_now()
        save_state(game, s)
    log(f'movietest: {game}: {len(made)} movie(s) kept, {len(want) - len(made)} not')
    return made


def main(a):
    if len(a) >= 2 and a[0] == 'run':
        r = run(a[1], a[a.index('--only') + 1] if '--only' in a else None)
        return 2 if r is None else 0
    if len(a) == 2 and a[0] == 'learn':
        e = learn(a[1])
        print(json.dumps({'learned': e, 'seen': seen_players(a[1])}, indent=1))
        return 0 if e else 2
    if len(a) == 2 and a[0] == 'info':
        e = entry(a[1])
        print(json.dumps({'movie_test': e, 'movies': [r for r, _ in disc_movies(a[1], e)] if e else [],
                          'kept': sorted(clips.captured(gdir(a[1]))), 'todo': todo(a[1], e) if e else []}, indent=1))
        return 0 if e else 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
