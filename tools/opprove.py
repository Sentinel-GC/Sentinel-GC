#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --also --top env: -"""






















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, math, os, re, shutil, struct, subprocess, sys, tempfile, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
START_SECS = 8
WAIT_CALL = 90
OPEN_SECS = 12
STREAM_READS, STREAM_FIELDS = 5, 60
STREAM_RATE = 1.0 * 1048576


PACED_FIELDS = 6

MOVIE_EXT = ('.thp', '.mad', '.vid', '.h4m', '.bik', '.mpg', '.mov', '.vp6', '.mo')


def say(msg):
    print(f'[opprove] {msg}', flush=True)


def gdir(game):
    import sentinel_operator
    return sentinel_operator.gdir(game)


def proofs_path(game, gd=None):
    return os.path.join(gd or gdir(game), 'operator_proofs.json')


def load_proofs(game, gd=None):
    try:
        return json.load(open(proofs_path(game, gd), encoding='utf-8'))
    except (OSError, ValueError):
        return {'experiments': []}


def record(game, role, addr, result, evidence, gd=None):
    p = load_proofs(game, gd)
    p['experiments'] = [x for x in p['experiments'] if not (x['role'] == role and x['addr'] == addr)]
    p['experiments'].append({'role': role, 'addr': addr, 'result': result, 'evidence': evidence, 'when': time.strftime('%Y-%m-%d %H:%M')})
    json.dump(p, open(proofs_path(game, gd), 'w', encoding='utf-8'), indent=1)


def disc_files_dir(game):
    L = json.load(open(os.path.join(gdir(game), 'launch.json'), encoding='utf-8'))
    return next((a for a in L.get('args', []) if isinstance(a, str) and os.path.basename(os.path.normpath(a)).lower() == 'files'
                 and os.path.isdir(a)), None)


def disc_movie(game):
    ""
    root = disc_files_dir(game)
    best = None
    if root:
        for dp, _dn, fs in os.walk(root):
            for f in fs:
                if f.lower().endswith(MOVIE_EXT):
                    p = os.path.join(dp, f); s = os.path.getsize(p)
                    if s > 4096 and (best is None or s < best[0]):
                        best = (s, os.path.relpath(p, root).replace(os.sep, '/'))
    return best[1] if best else None


def probe_point(game):
    ""
    import sentinel_operator
    import elfimg
    e = sentinel_operator.lookup(game, 'frame_wait')
    if not e or not e.get('addr'):
        return None
    a = int(e['addr'], 16)
    L = json.load(open(os.path.join(gdir(game), 'launch.json'), encoding='utf-8'))
    dol = next((x for x in L.get('args', []) if str(x).lower().endswith('.dol')), None)
    try:
        w = elfimg.Image(dol).read32(a)
    except Exception:
        return None
    return (a, w) if w is not None else None


def has_probe(game, a):
    ""
    import glob
    mark = f'/* {a:08x} '
    for p in glob.glob(os.path.join(gdir(game), 'src', 'code_*.c')):
        for ln in open(p, encoding='utf-8', errors='replace'):
            if ln.lstrip().startswith(mark):
                if 'rd32(0x80001800u)' in ln:
                    return True
                break
    return False


def ensure_probe(game, log=say):
    ""
    import movietest
    pp = probe_point(game)
    if not pp:
        log(f'{game}: no frame wait known (the Operator has no frame_wait finding) - cannot probe'); return False
    lp = os.path.join(gdir(game), 'learned_calls.json')
    try:
        lj = json.load(open(lp, encoding='utf-8'))
    except (OSError, ValueError):
        lj = {}
    calls = lj.get('cheat_calls') or []
    addr = f'0x{pp[0]:08x}'
    if any(str(c.get('addr', '')).lower() == addr for c in calls) and has_probe(game, pp[0]):
        return True
    calls = [c for c in calls if str(c.get('addr', '')).lower() != addr] + [
        {'addr': addr, 'expect': f'0x{pp[1]:08x}', 'word': '0x80001800', 'fn': '0x80001810',
         'why': "the Operator's probe point: the game's frame wait (VIWaitForRetrace); a test run calls a candidate here"}]
    lj['cheat_calls'] = calls
    lj['probe'] = addr
    json.dump(lj, open(lp, 'w', encoding='utf-8'), indent=1)
    log(f'{game}: converting the game again with the Operator\'s probe point (a few minutes)')
    return movietest.convert(game, log=log)


def spellings(path):
    ""
    b = path.replace('/', '\\')
    return [path, '/' + path, '//' + path, b, '\\' + b]


def experiment(game, addr, path, log=say):
    ""

    sp = spellings(path)
    import movietest
    L = movietest.launch(game)
    d = tempfile.mkdtemp(prefix='sentinel_opprove_')
    start = int(START_SECS * 59.94)
    env = dict(os.environ, SOUND_TEST=f'play=0x{addr:08x};a2=0;a3=0;secs={OPEN_SECS};start={start};ids=0-{len(sp) - 1};strs=' + '|'.join(sp), HIDDENWINDOW='1', VOLUME='0',
               NOTRACE='1', LEARN='0', AUTOSAVE='0', AUTO_RECORD='0', MOVIE_CAPTURE='0', MEMCARD_A=os.path.join(d, 'card.raw'),
               RUN_SECONDS=str(START_SECS + WAIT_CALL + OPEN_SECS * len(sp) + 30))
    for k in ('REC', 'REPLAY', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'STATE_TEST', 'AUDIO_DUMP', 'TURBO',
              'MUSIC_DUMP', 'DASHCAM', 'CLIP_AUTO', 'HDLEARN', 'NODVDTRACE', 'CLIP_OUT'):
        env.pop(k, None)
    if sys.platform != 'win32':
        env.setdefault('SDL_VIDEODRIVER', 'dummy'); env.setdefault('SDL_AUDIODRIVER', 'dummy'); env.setdefault('HOSTAUDIO_SIM', os.devnull)
    logp = os.path.join(d, 'log.txt')
    base = os.path.basename(path).lower()
    result, why = 'refuted', ''
    try:
        with open(logp, 'w', encoding='utf-8', errors='replace') as lf:
            pr = subprocess.Popen([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=lf, stderr=subprocess.STDOUT,
                                  creationflags=(0x08000000 if sys.platform == 'win32' else 0))
            t0, called = time.time(), None
            while pr.poll() is None:
                time.sleep(0.5)
                tx = open(logp, encoding='utf-8', errors='replace').read()
                if called is None and '[sndtest] the game made the call' in tx:
                    called = time.time()
                if called:


                    k, hit, vis, nbytes = None, None, [], 0
                    for ln in tx.splitlines():
                        m = re.match(r'\[sndtest\] song (\d+) starts', ln)
                        if m:
                            if hit is not None:
                                break
                            k = int(m.group(1))
                        elif k is not None and ln.startswith('[dvd] read') and base in ln.lower():
                            hit = k
                            v = re.search(r' len ([0-9a-f]+) .*\(VI (\d+)\)', ln)
                            if v:
                                vis.append(int(v.group(2))); nbytes += int(v.group(1), 16)
                    done = hit is not None and ('[sndtest] song %d starts' % (hit + 1) in tx or '[sndtest] done:' in tx)
                    if hit is not None and (done or (vis and vis[-1] - vis[0] >= STREAM_FIELDS and len(vis) >= STREAM_READS)):
                        r_ok, secs, rate = verdict(vis, nbytes)
                        result = 'proven' if r_ok else 'loader'
                        why = (f'the game read {path} after the call with "{sp[hit]}": {len(vis)} read(s), {nbytes // 1024} KB over '
                               f'{secs:.1f} s ({rate / 1024:.0f} KB/s)' + ('' if r_ok else ' (taken at once: a file loader, not a movie player)'))
                        break
                    if '[sndtest] done:' in tx or time.time() - called > OPEN_SECS * len(sp) + 10:
                        why = f'no read of {path} after a call with any of {len(sp)} spellings'; break
                elif time.time() - t0 > START_SECS + WAIT_CALL:
                    why = 'the game never reached its frame wait with the call raised'; result = 'untested'; break
            if pr.poll() is None:
                pr.kill(); pr.wait()
            if not why and result != 'proven':
                tx = open(logp, encoding='utf-8', errors='replace').read()
                why = 'the run ended (crashed or stopped) after the call' if called else 'the run ended before the call'
                result = 'refuted' if called else 'untested'
    finally:
        if os.environ.get('OPPROVE_LOG'):
            shutil.copy(logp, os.environ['OPPROVE_LOG'])
        shutil.rmtree(d, ignore_errors=True)
    return result, why


def verdict(vis, nbytes):
    ""

    secs = (vis[-1] - vis[0] + 1) / 59.94 if vis else 0.0
    rate = nbytes / secs if secs else float('inf')
    return len(vis) >= STREAM_READS and (vis[-1] - vis[0] >= STREAM_FIELDS or (rate < STREAM_RATE and vis[-1] - vis[0] >= PACED_FIELDS)), secs, rate


def prove_movie(game, top=15, also=(), log=say):
    import opfinger
    import sentinel_operator
    path = disc_movie(game)
    if not path:
        log(f'{game}: no movie file on its disc - nothing to test'); return {}
    if not ensure_probe(game, log):
        return {}
    cands = [a for _s, a in opfinger.rank(game, 'movie_player', top)[0]]
    for e in sentinel_operator.collect(game, write=False)['entries']:
        if e['role'] == 'movie_player' and e.get('addr'):
            cands.append(int(e['addr'], 16))
    cands += [int(str(x), 16) for x in also]
    seen, res = set(), {}
    for a in cands:
        if a in seen:
            continue
        seen.add(a)
        r, why = experiment(game, a, path, log)
        res[a] = r
        log(f'{game}: {a:08x} {r}: {why}')
        if r == 'loader':
            record(game, 'movie_player', f'0x{a:08x}', 'refuted', why)
            record(game, 'file_loader', f'0x{a:08x}', 'proven', why)
        elif r != 'untested':
            record(game, 'movie_player', f'0x{a:08x}', r, why)
    return res


def _env(p, t0, t1, hop_s=0.25):
    ""
    import menumusic
    r = p.rate
    m = p.chan(0)
    hop = int(r * hop_s)
    return [10 * math.log10(menumusic._ms(m[i:i + hop:4]) + 1.0) for i in range(int(t0 * r), min(len(m), int(t1 * r)) - hop + 1, hop)]


def _music_diff_db(a, b, t0, t1):
    ""


    if a is None or b is None:
        return None
    x, y = _env(a, t0, t1), _env(b, t0 - 1, t1 + 1)
    if len(x) < 8 or len(y) < len(x):
        return None
    mx, my = sum(x) / len(x), sum(y) / len(y)
    if mx < QUIET_DB and my < QUIET_DB:
        return 0.0, round(mx - my, 1)
    if (mx < QUIET_DB) != (my < QUIET_DB):
        return 1.0, round(mx - my, 1)
    import menumusic
    nx = menumusic._norm(x)
    best = -1.0
    for k in range(0, len(y) - len(x) + 1):
        ny = menumusic._norm(y[k:k + len(x)])
        best = max(best, sum(p * q for p, q in zip(nx, ny)) / len(nx))
    lv = (sum(x) / len(x)) - (sum(y) / len(y))
    return round(1 - best, 3), round(lv, 1)


SONG_START = 40
SONG_SECS = 4
SONG_IDS = tuple(range(12))
SAME_UNLIKE = 0.35
SAME_LEVEL = 4.0
UNSTABLE = set()
QUIET_DB = 35.0


def song_experiment(game, addr, base, log=say):
    ""


    import soundtest
    e = {'play': f'0x{addr:08x}', 'start_secs': SONG_START, 'gap': 0}
    text, p = soundtest.run_chunk(game, e, list(SONG_IDS), SONG_SECS, log=log)
    if not text:
        return 'untested', 'the run did not finish'
    if '[sndtest] the game made the call' not in text and 'answered' not in text:
        return 'untested', 'the game never made the call (the probe point was not passed)'
    if p is None:
        return 'refuted', 'the run stopped before any music was written (a crash or a hang after the call)'
    return song_verdict(p, base)


def song_verdict(p, base):
    ""
    seg = [(SONG_START + i * SONG_SECS + 1.5, SONG_START + (i + 1) * SONG_SECS - 0.5) for i in range(len(SONG_IDS))]
    vs_base = [_music_diff_db(p, base, *w) for w in seg]
    lvl = [_env(p, *w) for w in seg]
    loud = [sum(e) / len(e) for e in lvl if e]
    changed = [v for i, v in enumerate(vs_base) if i not in UNSTABLE and v is not None and (v[0] > SAME_UNLIKE or abs(v[1]) > SAME_LEVEL)]
    why = (f'unlike the run without a call: {", ".join("-" if v is None else f"{v[0]:.2f} / {v[1]:+.0f} dB" for v in vs_base)} '
           f'(same: <= {SAME_UNLIKE:.2f} and within {SAME_LEVEL:.0f} dB); music level after the calls {", ".join(f"{v:.0f}" for v in loud)} dB')
    if len(changed) >= 2 and loud and min(loud) > QUIET_DB:
        return 'proven', 'the music changed after the call and plays on - ' + why
    return 'refuted', 'no song started by number - ' + why


def prove_song(game, cands, log=say):
    ""
    import soundtest
    if not ensure_probe(game, log):
        return {}
    b1, p1 = soundtest.run_chunk(game, {'play': '0', 'start_secs': SONG_START}, list(SONG_IDS), SONG_SECS, log=log)
    b2, p2 = soundtest.run_chunk(game, {'play': '0', 'start_secs': SONG_START}, list(SONG_IDS), SONG_SECS, log=log)
    if p1 is None:
        log(f'{game}: the run without a call wrote no music - cannot compare'); return {}
    seg = [(SONG_START + i * SONG_SECS + 1.5, SONG_START + (i + 1) * SONG_SECS - 0.5) for i in range(len(SONG_IDS))]
    noise = [_music_diff_db(p1, p2, *w) for w in seg] if p2 is not None else []
    log(f'{game}: two runs without a call: {noise} (the noise floor: unlikeness, level)')
    global SAME_UNLIKE, SAME_LEVEL, UNSTABLE



    UNSTABLE = {i for i, v in enumerate(noise) if v and (v[0] > 0.5 or abs(v[1]) > 6)}
    for i, v in enumerate(noise):
        if v and i not in UNSTABLE:
            SAME_UNLIKE = max(SAME_UNLIKE, v[0] + 0.15); SAME_LEVEL = max(SAME_LEVEL, abs(v[1]) + 3)
    if UNSTABLE:
        log(f'{game}: window(s) {sorted(UNSTABLE)} differ between two runs without a call - left out')
    res = {}
    for a in cands:
        r, why = song_experiment(game, a, p1, log)
        res[a] = r
        log(f'{game}: song player {a:08x} {r}: {why}')
        if r == 'proven':
            record(game, 'song_player', f'0x{a:08x}', r, why)
    return res


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'movie' and len(a) >= 2:
        top = int(a[a.index('--top') + 1]) if '--top' in a else 15
        also = a[a.index('--also') + 1:] if '--also' in a else []
        res = prove_movie(a[1], top, also)
        n = sum(1 for r in res.values() if r == 'proven')
        say(f'{a[1]}: {n} proven movie player(s) of {len(res)} tested')
        return 0 if res else 1
    if a[0] == 'try' and len(a) >= 3:
        if not ensure_probe(a[1]):
            return 1
        path = a[3] if len(a) > 3 else disc_movie(a[1])
        r, why = experiment(a[1], int(a[2], 16), path)
        say(f'{a[1]}: {a[2]} {r}: {why}')
        if r == 'loader':
            record(a[1], 'movie_player', f'0x{int(a[2], 16):08x}', 'refuted', why)
            record(a[1], 'file_loader', f'0x{int(a[2], 16):08x}', 'proven', why)
        elif r != 'untested':
            record(a[1], 'movie_player', f'0x{int(a[2], 16):08x}', r, why)
        return 0
    if a[0] == 'song' and len(a) >= 2:
        cands = [int(x, 16) for x in a[a.index('--also') + 1:]] if '--also' in a else []
        if not cands:
            import opsig
            cands = [c['addr'] for c in opsig.role_guesses('song_player', a[1]).get(a[1], [])][:int(a[a.index('--top') + 1]) if '--top' in a else 5]
        res = prove_song(a[1], cands)
        say(f'{a[1]}: {sum(1 for r in res.values() if r == "proven")} proven song player(s) of {len(res)} tested')
        return 0 if res else 1
    if a[0] == 'show' and len(a) == 2:
        for x in load_proofs(a[1])['experiments']:
            print(f'  {x["role"]:14} {x["addr"]}  {x["result"]:8} {x["evidence"][:100]}')
        return 0
    sys.stderr.write('opprove: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
