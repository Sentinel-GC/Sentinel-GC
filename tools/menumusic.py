#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --log --redo --secs env: -"""


































import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, TOOLS)
GAMES = os.environ.get('SENTINEL_GAMES') or os.path.join(ROOT, 'games')
PROG = os.environ.get('SENTINEL_PROGRAM') or os.path.dirname(ROOT)
CLIP_SECS = 45
RUN_SECS = 110
LONG_SECS = 300
MINE = ('mine.wav', 'mine.mp3', 'mine.ogg', 'mine.flac', 'mine.m4a')

PRESS_SCRIPT = ('720:START,726:,1020:START,1026:,1320:A,1326:,1620:A,1626:,'
                '1800:START,1806:,2400:START,2406:')


def gdir(game):
    try:
        import libpaths
        return libpaths.game_dir(game, GAMES, PROG)
    except Exception:
        return os.path.join(GAMES, game)


def folder(game):
    return os.path.join(gdir(game), 'menumusic')







AUDIO_ENGINE = 'sound-1'


def audio_engine():
    ""
    return AUDIO_ENGINE


def outdated_engine(v):
    ""

    return bool(v) and v != AUDIO_ENGINE and not re.fullmatch(r'[0-9a-f]{12}', str(v))





import array
import math
import operator


class Pcm:
    ""
    def __init__(self, rate, ch, data):
        self.rate, self.ch, self.data = rate, ch, data

    def __len__(self):
        return len(self.data) // self.ch

    def frames(self, f0, f1):
        f0, f1 = max(0, int(f0)), min(len(self), int(f1))
        return Pcm(self.rate, self.ch, self.data[f0 * self.ch:max(f0, f1) * self.ch])

    def chan(self, c=0):
        return self.data[c::self.ch]


def from_bytes(rate, ch, b):
    a = array.array('h')
    a.frombytes(b[:len(b) - len(b) % 2])
    if sys.byteorder != 'little':
        a.byteswap()
    return Pcm(rate, ch, a)


def read_wav(path):
    w = wave.open(path)
    return from_bytes(w.getframerate(), w.getnchannels(), w.readframes(w.getnframes()))


def write_wav(path, p):
    a = p.data
    if sys.byteorder != 'little':
        a = array.array('h', a); a.byteswap()
    w = wave.open(path, 'wb')
    w.setnchannels(p.ch); w.setsampwidth(2); w.setframerate(p.rate)
    w.writeframes(a.tobytes()); w.close()


def _ms(a):
    ""
    return sum(map(operator.mul, a, a)) / len(a) if len(a) else 0.0


def stretches(p, hop_s=0.25, quiet_db=-42.0, gap_s=1.5, skip_s=3.0):
    ""

    hop = max(1, int(p.rate * hop_s)) * p.ch
    nb = len(p.data) // hop
    if nb == 0:
        return []
    thr = (32768 * 10 ** (quiet_db / 20)) ** 2
    loud = [_ms(p.data[i * hop:(i + 1) * hop:3]) > thr for i in range(nb)]
    runs, start, quiet = [], None, 0
    for i, on in enumerate(loud):
        if on:
            if start is None:
                start = i
            quiet = 0
        elif start is not None:
            quiet += 1
            if quiet * hop_s > gap_s:
                runs.append((start, i - quiet + 1)); start = None; quiet = 0
    if start is not None:
        runs.append((start, nb - quiet))
    out = [(max(s * hop_s, skip_s), e * hop_s) for s, e in runs if e * hop_s > skip_s]
    return sorted([r for r in out if r[1] - r[0] > 0], key=lambda r: r[0] - r[1])


def _norm(v):
    n = len(v); mu = sum(v) / n
    sd = math.sqrt(max(sum((x - mu) ** 2 for x in v) / n, 1e-18))
    return [(x - mu) / sd for x in v]


def find_loop(p, s0, s1, min_s=20.0):
    ""


    rate = p.rate
    m = p.frames(s0 * rate, s1 * rate).chan(0)
    hop = rate // 50
    nb = len(m) // hop
    if nb * 0.02 < 2 * min_s + 4:
        return None
    env = [math.log(math.sqrt(_ms(m[k * hop:(k + 1) * hop:2]) + 1e-6)) for k in range(nb)]
    off = 100
    win = min(500, (nb - off) // 2)
    if win < 250:
        return None
    ref = _norm(env[off:off + win])
    c1 = [0.0]; c2 = [0.0]
    for x in env:
        c1.append(c1[-1] + x); c2.append(c2[-1] + x * x)
    cs = []
    for lag in range(int(min_s / 0.02), nb - off - win):
        a0 = off + lag
        mu = (c1[a0 + win] - c1[a0]) / win
        sd = math.sqrt(max((c2[a0 + win] - c2[a0]) / win - mu * mu, 1e-18))
        cs.append((sum(map(operator.mul, ref, env[a0:a0 + win])) / win / sd, lag))
    if not cs or max(cs)[0] < 0.85:
        return None
    top = max(cs)[0]
    best = next(((c, lag) for i, (c, lag) in enumerate(cs)
                 if c >= top - 0.03 and (i + 1 >= len(cs) or c >= cs[i + 1][0]) and (i == 0 or c >= cs[i - 1][0])), max(cs))
    lag = best[1] * hop
    a0 = off * hop
    n = rate // 4
    ref_w = m[a0:a0 + n]
    lo, hi = max(0, a0 + lag - hop), min(len(m) - n, a0 + lag + hop)
    if hi <= lo:
        return s0, lag / rate, best[0]
    k = max(range(lo, hi), key=lambda k: sum(map(operator.mul, ref_w, m[k:k + n])))
    return s0, (k - a0) / rate, best[0]


STREAM_EXT = ('.dsp', '.ast', '.hps', '.adp', '.asf', '.afc', '.stm', '.sng', '.bgm', '.mus', '.brstm', '.idsp', '.wem')
MOVIE_EXT = ('.thp', '.mad', '.sfd', '.h4m', '.str', '.mth', '.bik', '.mov', '.mpg', '.m2v', '.vp6', '.pss', '.vid', '.mo')


def movie_spans(log):
    ""


    import re
    m0 = re.search(r'AUDIO_DUMP starts at VI field (\d+)', log)
    v0 = int(m0.group(1)) if m0 else 0
    files = {}
    for m in re.finditer(r'^\[dvd\] read (\S+) .*\(VI (\d+)\)', log, re.M):
        path = m.group(1).replace('\\', '/').lower()
        if path.endswith(MOVIE_EXT) or '/movie' in path:
            files.setdefault(path, []).append((int(m.group(2)) - v0) / 59.94)
    streams = []
    for m in re.finditer(r'^\[dvd\] read (\S+) .*\(VI (\d+)\)', log, re.M):
        if m.group(1).lower().endswith(STREAM_EXT):
            streams.append((int(m.group(2)) - v0) / 59.94)
    out = []
    for ts in files.values():
        ts.sort(); a = b = ts[0]
        for t in ts[1:]:
            if t - b > 3.0:
                out.append((a - 0.5, b + 1.5)); a = t
            b = t
        out.append((a - 0.5, b + 1.5))
    return sorted((a, b) for a, b in out if not any(a <= t <= b for t in streams))


def title_movie(log, secs, pressed=None):
    ""




    import re
    m0 = re.search(r'AUDIO_DUMP starts at VI field (\d+)', log)
    v0 = int(m0.group(1)) if m0 else 0
    files = {}
    for m in re.finditer(r'^\[dvd\] read (\S+) .*\(VI (\d+)\)', log, re.M):
        path = m.group(1).replace('\\', '/').lower()
        if path.endswith(MOVIE_EXT) or '/movie' in path:
            files.setdefault(path, []).append((int(m.group(2)) - v0) / 59.94)
    best = None
    for path, ts in files.items():
        ts.sort(); a = ts[0]
        for i in range(1, len(ts)):
            if ts[i] - ts[i - 1] > 3.0:
                a = ts[i]
        b = ts[-1]
        if b < secs - 6 or b - a < 25:
            continue
        if re.search(r'(demo|attract|intro|logo|credit)', os.path.basename(path)):
            continue
        named = re.search(r'(title|menu|front|main|select)', os.path.basename(path)) is not None
        if named or (pressed is not None and pressed is not False and a > float(pressed)):
            if best is None or (named, a) > (best[0], best[1]):
                best = (named, a)
    return best[1] if best else None


def minus(spans, cuts):
    ""
    out = []
    for s, e in spans:
        parts = [(s, e)]
        for cs, ce in cuts:
            nxt = []
            for ps, pe in parts:
                if ce <= ps or cs >= pe:
                    nxt.append((ps, pe)); continue
                if cs > ps:
                    nxt.append((ps, cs))
                if ce < pe:
                    nxt.append((ce, pe))
            parts = nxt
        out += [p for p in parts if p[1] - p[0] > 0.5]
    return sorted(out, key=lambda r: r[0] - r[1])


def analyse(path, log='', keep_movies=False, after=0.0):
    ""

    p = read_wav(path)
    rate = p.rate
    mv = movie_spans(log) if log and not keep_movies else []
    st = minus(stretches(p), mv + ([(0.0, float(after))] if after else []))
    if not st:
        return {'rate': rate, 'secs': round(len(p) / rate, 1), 'music': None, 'movies': [[round(x, 1), round(y, 1)] for x, y in mv]}
    s0, s1 = st[0]
    lp = find_loop(p, s0, s1)
    return {'rate': rate, 'secs': round(len(p) / rate, 1), 'music': [round(s0, 2), round(s1, 2)], 'movies': [[round(x, 1), round(y, 1)] for x, y in mv],
            'loop': None if not lp else {'start': round(lp[0], 3), 'period': round(lp[1], 3), 'score': round(lp[2], 3)}}


def fade(p, fin=1.0, fout=2.0):
    ""
    d = array.array('h', p.data); ch, n = p.ch, len(p)
    ni, no = min(n // 4, int(p.rate * fin)), min(n // 4, int(p.rate * fout))
    for f in range(ni):
        g = f / ni
        for c in range(ch):
            d[f * ch + c] = int(d[f * ch + c] * g)
    for f in range(no):
        g = f / no; i = (n - 1 - f) * ch
        for c in range(ch):
            d[i + c] = int(d[i + c] * g)
    return Pcm(p.rate, ch, d)


def cut(p, info, out_dir):
    ""
    rate, ch = p.rate, p.ch
    s0, s1 = info['music']
    t0 = s0 + 1.0 if s1 - s0 > CLIP_SECS + 4 else s0
    n = int(min(CLIP_SECS, s1 - t0) * rate)
    clip = fade(p.frames(t0 * rate, t0 * rate + n), 1.0, 2.0)
    write_wav(os.path.join(out_dir, 'clip.wav'), clip)
    lp = info.get('loop')
    if lp:
        p0 = int((lp['start'] + 2.0) * rate)
        L = int(lp['period'] * rate)
        full = p.frames(p0, p0 + L)
        full = Pcm(rate, ch, array.array('h', full.data))
        x = int(rate * 0.02)
        if len(full) > 4 * x and p0 + L + x <= len(p):
            tail = p.frames(p0 + L, p0 + L + x).data
            for f in range(x):
                w = f / x
                for c in range(ch):
                    i = f * ch + c
                    full.data[i] = max(-32768, min(32767, int(full.data[i] * w + tail[i] * (1 - w))))
    else:
        full = fade(p.frames(s0 * rate, s1 * rate), 1.0, 3.0)
    write_wav(os.path.join(out_dir, 'full.wav'), full)
    return len(clip) / rate, len(full) / rate, bool(lp)



def capture(game, secs, script, wav):
    lj = os.path.join(gdir(game), 'launch.json')
    L = json.load(open(lj, encoding='utf-8'))
    d = tempfile.mkdtemp(prefix='sentinel_menumusic_')
    env = dict(os.environ, AUDIO_DUMP=wav, MEMCARD_A=os.path.join(d, 'card.raw'), HIDDENWINDOW='1', VOLUME='0',
               RUN_SECONDS=str(secs), NOTRACE='1')
    for k in ('REC', 'REPLAY', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'STATE_TEST',
              'STATE_CHECKPOINT', 'NOMEMCARD', 'MEMCARD_B', 'NODVDTRACE'):
        env.pop(k, None)
    if os.environ.get('SDL_VIDEODRIVER') == 'dummy' or sys.platform != 'win32':
        env.setdefault('SDL_VIDEODRIVER', 'dummy'); env.setdefault('SDL_AUDIODRIVER', 'dummy')
    if script:
        env['PAD_SCRIPT'] = script
    err = ''
    try:
        p = subprocess.run(([] if sys.platform == 'win32' else ['timeout', '-s', 'TERM', str(secs + 20)]) + [L['exe']] + L['args'],
                           cwd=L.get('cwd'), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                           errors='replace', timeout=secs + 60, creationflags=(0x08000000 if sys.platform == 'win32' else 0))
        err = p.stderr
    except subprocess.TimeoutExpired as e:
        err = e.stderr.decode(errors='replace') if isinstance(e.stderr, bytes) else (e.stderr or '')
    finally:
        shutil.rmtree(d, ignore_errors=True)
    ok = os.path.exists(wav) and os.path.getsize(wav) > 44
    if ok:
        bad = wav_problem(wav)
        if bad:
            n_dump = err.count('[audio] AUDIO_DUMP starts')
            err += f'\n[menumusic] the sound file of this run cannot be read: {bad} (AUDIO_DUMP opened {n_dump} time(s))\n'
            print(f'[menumusic] the sound file of this run cannot be read ({bad}) - this run is skipped', flush=True)
            ok = False
    return ok, err


def wav_problem(path):
    ""
    try:
        w = wave.open(path); w.getnframes(); w.close()
        return ''
    except (wave.Error, EOFError, OSError) as e:
        try:
            with open(path, 'rb') as f:
                head = f.read(16)
            return f'{e}; {os.path.getsize(path)} bytes, starts {head.hex(" ")}'
        except OSError:
            return str(e)


def status(game):
    d = folder(game)
    for m in MINE:
        if os.path.exists(os.path.join(d, m)):
            return {'state': 'mine', 'file': m}
    try:
        j = json.load(open(os.path.join(d, 'menumusic.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {'state': 'none'}
    if j.get('source') == 'failed':
        j['state'] = 'failed' if j.get('stamp') == stamp(game) else 'none'
        return j
    if not os.path.exists(os.path.join(d, 'clip.wav')) or (j.get('source') != 'disc' and not os.path.exists(os.path.join(d, 'full.wav'))):
        return {'state': 'none'}
    if j.get('source') == 'disc':
        j['tracks'] = [t for t in j.get('tracks', []) if os.path.exists(os.path.join(j.get('music_dir', ''), t['file']))]
        if not j['tracks']:
            return {'state': 'none'}

    j['state'] = 'outdated' if j.get('source') == 'recorded' and (outdated_engine(j.get('audio_engine')) or
                                                                 j.get('stamp', stamp(game)) != stamp(game)) else 'ready'
    j['disc_due'] = j.get('source') == 'recorded' and j.get('disc_check', 0) < DISC_CHECK
    j['title'] = j.get('source') == 'disc' and os.path.exists(os.path.join(d, 'title.wav'))
    j['title_due'] = j.get('source') == 'disc' and not j['title'] and j.get('title_tried') != MAKER
    return j


def disc_playlist(game):
    ""


    try:
        L = json.load(open(os.path.join(gdir(game), 'launch.json'), encoding='utf-8'))
        files = L['args'][2] if len(L['args']) > 2 else ''
    except (OSError, ValueError, KeyError, IndexError):
        return None
    if not files or not os.path.isdir(files):
        return None
    import eamusic
    for dp, dn, fn in os.walk(files):
        if dp[len(files):].count(os.sep) > 3:
            dn[:] = []; continue
        if 'music.ini' in [f.lower() for f in fn] and any(f.lower().endswith('.asf') for f in fn):
            songs = eamusic.playlist(dp)
            if songs:
                return dp, songs, 'ea'
    import dtkmusic


    allsongs = dtkmusic.playlist(files); songs = [t for t in allsongs if t['file'].lower().endswith('.zsd')]
    if len(songs) < DTK_MIN_SONGS:




        lone = [t for t in allsongs if not t['file'].lower().endswith('.zsd')]
        loops = sum(1 for t in lone if os.path.splitext(os.path.basename(t['file']))[0].lower().endswith(('_int', '_lp', '_loop', '_intro')))
        if len(lone) >= DTK_MIN_SONGS and sum(t['secs'] for t in lone) / len(lone) >= 90 and loops * 2 < len(lone):
            songs = lone
    if len(songs) >= DTK_MIN_SONGS:
        for t, nm in zip(songs, hints(game).get('titles') or []):
            if isinstance(nm, list) and len(nm) == 2:
                t['artist'], t['title'] = nm
        k = hints(game).get('start', 0)
        if isinstance(k, int) and 0 < k < len(songs):
            songs = songs[k:] + songs[:k]
        return files, songs, 'dtk'


    import discmusic
    songs = discmusic.playlist(files)
    if len(songs) >= DTK_MIN_SONGS:
        for t, nm in zip(songs, hints(game).get('titles') or []):
            if isinstance(nm, list) and len(nm) == 2:
                t['artist'], t['title'] = nm
        k = hints(game).get('start')
        if not isinstance(k, int):
            k = next((i for w in ('menu', 'title') for i, t in enumerate(songs) if t['title'].lower().startswith(w)), 0)
        if 0 < k < len(songs):
            songs = songs[k:] + songs[:k]
        return files, songs, 'disc'


    try:
        cj = json.load(open(os.path.join(gdir(game), 'collected', 'collected.json'), encoding='utf-8'))
        songs = [{k: v for k, v in t.items() if k != 'outline'} for t in cj.get('songs', [])
                 if os.path.exists(os.path.join(gdir(game), 'collected', t.get('file', '')))]
    except (OSError, ValueError):
        songs = []
    if songs:
        return os.path.join(gdir(game), 'collected'), songs, 'wav'
    return None


DTK_MIN_SONGS = 3
DISC_CHECK = 5



def _song_pcm(music_dir, song, fmt):
    if fmt == 'wav':
        p = read_wav(os.path.join(music_dir, song['file']))
        return p.rate, p.ch, iter([p.data.tobytes() if sys.byteorder == 'little' else _swapped(p.data)])
    if fmt == 'disc':
        import discmusic
        return song['rate'], song['channels'], discmusic.pcm_chunks(music_dir, song)
    if fmt == 'dtk':
        import dtkmusic
        return dtkmusic.RATE, 2, dtkmusic.pcm_chunks(os.path.join(music_dir, song['file']), song['offset'], song['size'])
    import eamusic
    inf = eamusic.info(os.path.join(music_dir, song['file']))
    return inf['rate'], inf['channels'], eamusic.pcm_chunks(os.path.join(music_dir, song['file']))


def _swapped(a):
    b = array.array('h', a); b.byteswap(); return b.tobytes()


def make_disc(game, music_dir, songs, out, redo, fmt='ea'):
    ""

    song = songs[0]
    rate, ch, chunks = _song_pcm(music_dir, song, fmt)
    want_from, want = int(30 * rate), int(CLIP_SECS * rate)
    buf, have = [], 0
    for chunk in chunks:
        buf.append(chunk); have += len(chunk) // (2 * ch)
        if have >= want_from + want:
            break
    a = from_bytes(rate, ch, b''.join(buf))
    start = want_from if len(a) >= want_from + want else max(0, len(a) - want)
    clip = fade(a.frames(start, start + want), 1.0, 2.0)
    write_wav(os.path.join(out, 'clip.wav'), clip)
    if os.path.exists(os.path.join(out, 'full.wav')):



        if not os.path.exists(os.path.join(out, 'title.wav')):
            os.replace(os.path.join(out, 'full.wav'), os.path.join(out, 'title.wav'))
        else:
            os.remove(os.path.join(out, 'full.wav'))
    meta = {'source': 'disc', 'format': {'dtk': 'DTK (disc-streamed ADPCM)', 'disc': 'HAL HPS / CRI ADX / Nintendo AST / DSP songs', 'wav': 'songs collected from your play (tools/songcollect.py)'}.get(fmt, 'EA SCHl / EA-XA'), 'codec': fmt,
            'music_dir': music_dir, 'tracks': songs, 'rate': rate,
            'clip_secs': round(len(clip) / rate, 1), 'clip_from': f'{song["artist"]} - {song["title"]}'.strip(' -'),
            'full_secs': round(sum(t['secs'] for t in songs), 1), 'when': time.strftime('%Y-%m-%d %H:%M'), 'redo': bool(redo)}
    try:
        old = json.load(open(os.path.join(out, 'menumusic.json'), encoding='utf-8'))
        if old.get('title_tried'):
            meta['title_tried'] = old['title_tried']
    except (OSError, ValueError):
        pass
    tw = os.path.join(out, 'title.wav')
    if os.path.exists(tw):
        meta['title_secs'] = round(wav_secs(tw), 1)
    json.dump(meta, open(os.path.join(out, 'menumusic.json'), 'w', encoding='utf-8'), indent=1)
    print(f'[menumusic] {game}: menu music from the disc - {len(songs)} songs ({meta["full_secs"] / 60:.0f} min, played '
          f'one after another like the game); hover clip: 45 s of {meta["clip_from"]}', flush=True)
    return 0


def wav_secs(path):
    ""
    import wave
    try:
        with wave.open(path, 'rb') as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (OSError, EOFError, wave.Error):
        return 0.0


def title_from_disc(game, out):
    ""




    try:
        p = os.path.join(out, 'menumusic.json'); j = json.load(open(p, encoding='utf-8'))
        j['title_tried'] = MAKER
        j['title_from'] = 'disc'
        json.dump(j, open(p, 'w', encoding='utf-8'), indent=1)
    except (OSError, ValueError):
        pass
    print(f'[menumusic] {game}: the songs come from the disc - no hidden run for the start menu (Redo menu music records it)', flush=True)
    return 0


def record_title(game, out, secs=RUN_SECS):
    ""


    tmp = tempfile.mkdtemp(prefix='sentinel_mmtitle_')
    got = 0.0
    try:
        hn = hints(game)
        plan = [('left alone at its title', ''), ('with START / A presses', PRESS_SCRIPT)]
        if 'script' in hn and hn['script'] is not None:
            plan = [('with the presses the developer taught it', hn['script'])] + plan
        secs = int(hn.get('secs', secs)); best = None
        for i, (how, script) in enumerate(plan):
            wav = os.path.join(tmp, f'run{i}.wav')
            print(f'[menumusic] {game}: the game runs hidden (sound off) {how} for {secs} s to record its start-menu music ...', flush=True)
            ok, log = capture(game, secs, script, wav)
            if not ok:
                continue
            info = analyse(wav, log, bool(hn.get('keep_movies')), float(hn.get('after', 0)))
            m = info['music']
            if m and (best is None or m[1] - m[0] > best[1]['music'][1] - best[1]['music'][0]):
                best = (wav, info)
            if m and (info.get('loop') or m[1] - m[0] >= CLIP_SECS + 5):
                break
        if best and best[1]['music'][1] - best[1]['music'][0] >= 15:
            cut(read_wav(best[0]), best[1], tmp)
            shutil.move(os.path.join(tmp, 'full.wav'), os.path.join(out, 'title.wav'))
            got = wav_secs(os.path.join(out, 'title.wav'))
            print(f'[menumusic] {game}: start-menu music recorded ({got:.0f} s) - first in its Soundtrack', flush=True)
        else:
            print(f'[menumusic] {game}: no steady start-menu music heard - the Soundtrack keeps the disc\'s songs only', flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    try:
        p = os.path.join(out, 'menumusic.json'); j = json.load(open(p, encoding='utf-8'))
        j['title_tried'] = MAKER
        if got:
            j['title_secs'] = round(got, 1)
        json.dump(j, open(p, 'w', encoding='utf-8'), indent=1)
    except (OSError, ValueError):
        pass
    return got


def music_dir_out():
    ""
    return os.path.join(os.environ.get('USERPROFILE') or os.path.expanduser('~'), 'Music', 'Sentinel')


def track_stream(st, t):
    ""
    c = st.get('codec')
    if c == 'disc':
        import discmusic
        return discmusic.wav_stream(st['music_dir'], t)
    if c == 'wav':
        f = os.path.join(st['music_dir'], os.path.basename(t['file']))
        return os.path.getsize(f), iter([open(f, 'rb').read()])
    if c == 'dtk':
        import dtkmusic
        return dtkmusic.wav_stream(os.path.join(st['music_dir'], t['file']), t['offset'], t['size'])
    import eamusic
    return eamusic.wav_stream(os.path.join(st['music_dir'], t['file']))


def export(game, title='', dest=None):
    ""


    import re as _re
    st = status(game)
    if st['state'] not in ('ready', 'mine', 'outdated'):
        raise ValueError('this game has no soundtrack yet - Find all music first')
    name = _re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', title or game).strip(' .') or game
    out = os.path.join(dest or music_dir_out(), name)
    os.makedirs(out, exist_ok=True)
    d = folder(game)
    songs = []
    if st['state'] == 'mine':
        songs.append(('Your song', os.path.join(d, st['file']), None))
    elif st.get('source') == 'disc':
        if os.path.exists(os.path.join(d, 'title.wav')):
            songs.append(('Start menu (recorded from the game)', os.path.join(d, 'title.wav'), None))
        for t in st.get('tracks', []):
            songs.append((' - '.join(x for x in (t.get('artist'), t.get('title')) if x) or 'Song', None, t))
    else:
        songs.append(('Menu music', os.path.join(d, 'full.wav' if os.path.exists(os.path.join(d, 'full.wav')) else 'clip.wav'), None))
    lines, n = ['#EXTM3U'], 0
    for i, (label, src, t) in enumerate(songs, 1):
        ext = os.path.splitext(src)[1] if src else '.wav'
        fn = f'{i:02d} - ' + (_re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', label).strip(' .')[:80] or 'Song') + ext
        p = os.path.join(out, fn)
        if src:
            shutil.copyfile(src, p)
        else:
            _, gen = track_stream(st, t)
            with open(p + '.part', 'wb') as f:
                for ch in gen:
                    f.write(ch)
            os.replace(p + '.part', p)
        secs = int((t or {}).get('secs') or wav_secs(p))
        lines += [f'#EXTINF:{secs},{label}', fn]
        n += 1
        print(f'[soundexport] {i}/{len(songs)} {fn}', flush=True)
    open(os.path.join(out, name + '.m3u8'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print(f'[soundexport] {n} song(s) + the playlist {name}.m3u8 saved in {out}', flush=True)
    return out


def song_clip(st, i):
    ""


    import eamusic
    song = st['tracks'][i]
    path = os.path.join(st['music_dir'], song['file'])
    if st.get('codec') == 'disc':
        import discmusic
        rate, ch, total_f = song['rate'], song['channels'], song['frames']
        start = int(30 * rate) if total_f >= int((30 + CLIP_SECS) * rate) else max(0, total_f - int(CLIP_SECS * rate))
        chunks = discmusic.pcm_chunks(st['music_dir'], song, start)
    elif st.get('codec') == 'dtk':
        import dtkmusic
        rate, ch = dtkmusic.RATE, 2
        total_f = dtkmusic.frames(song)
        start = int(30 * rate) if total_f >= int((30 + CLIP_SECS) * rate) else max(0, total_f - int(CLIP_SECS * rate))
        _, chunks = dtkmusic.pcm_from(path, song['offset'], song['size'], start)
    else:
        inf = eamusic.info(path)
        rate, ch, total_f = inf['rate'], inf['channels'], inf['samples']
        start = int(30 * rate) if total_f >= int((30 + CLIP_SECS) * rate) else max(0, total_f - int(CLIP_SECS * rate))
        chunks = eamusic.pcm_chunks(path, start)
    n = min(int(CLIP_SECS * rate), max(0, total_f - start))
    fin, fout = min(n // 4, rate), min(n // 4, 2 * rate)

    def gen():
        yield eamusic.wav_header(ch, rate, n)
        done = 0
        for c in chunks:
            if done >= n:
                break
            a = array.array('h'); a.frombytes(c[:len(c) - len(c) % (2 * ch)])
            if sys.byteorder != 'little':
                a.byteswap()
            k = min(len(a) // ch, n - done)
            del a[k * ch:]
            for f in range(k):
                g = done + f
                m = g / fin if g < fin else (n - 1 - g) / fout if g >= n - fout else 1.0
                if m < 1.0:
                    for q in range(ch):
                        a[f * ch + q] = int(a[f * ch + q] * m)
            done += k
            if sys.byteorder != 'little':
                a.byteswap()
            yield a.tobytes()
        if done < n:
            yield b'\0' * ((n - done) * 2 * ch)
    return 44 + n * 2 * ch, gen()


MAKER = 4


def disc_id(game):
    try:
        return json.load(open(os.path.join(gdir(game), 'game.json'), encoding='utf-8')).get('id', '')
    except (OSError, ValueError):
        return ''


def hints(game):
    ""



    gid = disc_id(game)
    p = os.path.join(ROOT, 'config', 'menumusic', f'{gid}.json') if gid else ''
    try:
        return json.load(open(p, encoding='utf-8')) if p and os.path.exists(p) else {}
    except (OSError, ValueError):
        return {}


def stamp(game):
    ""
    return f'{MAKER}:' + hashlib.sha1(json.dumps(hints(game), sort_keys=True).encode()).hexdigest()[:8]


def run_report(how, secs, script, ok, log, wav):
    ""
    import re
    out = [f'run {how}, {secs} s, presses: {script or "none"}']
    if not ok:
        return out + ['  no sound file (the game did not start or ended at once)', '  last log lines: ' + ' | '.join(log.strip().splitlines()[-6:])[:600], '']
    try:
        p = read_wav(wav)
        st = stretches(p)
        out.append('  sound: ' + (', '.join(f'{a:.0f}-{b:.0f} s' for a, b in sorted(st)[:12]) or 'no sound') + f' (of {len(p) / p.rate:.0f} s)')
    except Exception as e:
        out.append(f'  sound: unreadable ({e})')
    mv = movie_spans(log)
    out.append('  movies (sound skipped): ' + (', '.join(f'{a:.0f}-{b:.0f} s' for a, b in mv) or 'none'))
    m0 = re.search(r'AUDIO_DUMP starts at VI field (\d+)', log); v0 = int(m0.group(1)) if m0 else 0
    first = {}
    for m in re.finditer(r'^\[dvd\] read (\S+) .*\(VI (\d+)\)', log, re.M):
        first.setdefault(m.group(1).replace('\\', '/').split('/files/')[-1], (int(m.group(2)) - v0) / 59.94)
    out.append('  files first read: ' + ', '.join(f'{f} {t:.0f}s' for f, t in sorted(first.items(), key=lambda x: x[1])[:40]))
    bad = [l for l in log.splitlines() if l.startswith(('[crash]', '[hang]', '[unimpl]')) or 'OSPanic' in l][:5]
    if bad:
        out.append('  problems: ' + ' | '.join(b[:160] for b in bad))
    return out + ['']


def summary_line(game):
    ""
    try:
        d = os.path.join(PROG, 'support'); os.makedirs(d, exist_ok=True)
        p = os.path.join(d, 'menumusic.txt')
        lines = [l for l in (open(p, encoding='utf-8').read().splitlines() if os.path.exists(p) else []) if l and not l.startswith(game + ' ')]
        st = status(game)
        what = (st.get('reason', '') if st['state'] == 'failed' else
                f'{len(st.get("tracks", []))} songs from the disc' if st.get('source') == 'disc' else
                f'recorded: {st.get("clip_secs")} s clip, {st.get("full_secs")} s track' + (' (loops)' if st.get('looped') else '') if 'clip_secs' in st else '')
        lines.append(f'{game} [{disc_id(game)}] {st["state"]}: {what} ({time.strftime("%Y-%m-%d %H:%M")})')
        open(p, 'w', encoding='utf-8').write('\n'.join(sorted(lines)) + '\n')
    except OSError:
        pass


def make(game, redo=False, secs=RUN_SECS):
    rc = _make(game, redo, secs)
    summary_line(game)
    return rc


def _make(game, redo=False, secs=RUN_SECS):
    if not os.path.exists(os.path.join(gdir(game), 'launch.json')):
        print(f'[menumusic] {game}: not built yet'); return 2
    st = status(game)
    if st['state'] == 'mine':
        print(f'[menumusic] {game}: your own file {st["file"]} is used - nothing to make'); return 0
    if st['state'] == 'ready' and st.get('disc_due') and not redo:


        dp = disc_playlist(game)
        if dp:
            print(f'[menumusic] {game}: the disc has a song library - it becomes the Soundtrack (the recorded start-menu music is kept, first)', flush=True)
            os.makedirs(folder(game), exist_ok=True)
            return make_disc(game, dp[0], dp[1], folder(game), redo, dp[2])
        try:
            p = os.path.join(folder(game), 'menumusic.json'); j = json.load(open(p, encoding='utf-8'))
            j['disc_check'] = DISC_CHECK; json.dump(j, open(p, 'w', encoding='utf-8'), indent=1)
        except (OSError, ValueError):
            pass
        print(f'[menumusic] {game}: no song library on the disc - the recorded menu music is kept'); return 0
    if st['state'] == 'ready' and not redo and st.get('title_due'):
        title_from_disc(game, folder(game)); return 0
    if st['state'] == 'ready' and not redo:
        print(f'[menumusic] {game}: menu music already made ({st.get("when", "")}) - kept (Redo menu music makes it again)'); return 0
    if st['state'] == 'failed' and not redo:
        print(f'[menumusic] {game}: no menu music was found before ({st.get("reason", "")}) - Redo menu music tries again'); return 1
    out = folder(game)
    os.makedirs(out, exist_ok=True)
    dp = disc_playlist(game)
    if dp:
        r = make_disc(game, dp[0], dp[1], out, redo, dp[2])
        if not os.path.exists(os.path.join(out, 'title.wav')):
            if redo:
                record_title(game, out)
            else:
                title_from_disc(game, out)
        return r
    tmp = tempfile.mkdtemp(prefix='sentinel_mmwav_')
    best = None
    try:
        hn = hints(game)
        plan = [('left alone at its title', ''), ('with START / A presses', PRESS_SCRIPT)]
        if hn.get('script') is not None:
            plan = [('with the presses the developer taught it', hn['script'])] + plan
        secs = int(hn.get('secs', secs))
        report = [f'Menu music report: {game} [{disc_id(game)}], {time.strftime("%Y-%m-%d %H:%M")}, maker {MAKER}',
                  f'hints: {json.dumps(hn) if hn else "none"}', '']
        runs = []
        for i, (how, script) in enumerate(plan):
            wav = os.path.join(tmp, f'run{i}.wav')
            print(f'[menumusic] {game}: the game runs hidden (sound off) {how} for {secs} s to record its menu music ...', flush=True)
            ok, log = capture(game, secs, script, wav)
            report += run_report(how, secs, script, ok, log, wav)
            if ok:
                runs.append((wav, log, script))
            if not ok:
                print(f'[menumusic] {game}: the game produced no sound file'); continue
            info = analyse(wav, log, bool(hn.get('keep_movies')), float(hn.get('after', 0)))
            if info.get('movies'):
                print(f'[menumusic]   (movie sound skipped: ' + ', '.join(f'{x:.0f}-{y:.0f} s' for x, y in info['movies']) + ')', flush=True)
            m = info['music']
            print(f'[menumusic]   music {m[1] - m[0]:.0f} s long at {m[0]:.0f}-{m[1]:.0f} s' + (
                  f', repeats every {info["loop"]["period"]:.1f} s' if info.get('loop') else '') if m else
                  '[menumusic]   no music heard', flush=True)
            if m and (best is None or m[1] - m[0] > best[1]['music'][1] - best[1]['music'][0]):
                best = (wav, info, script)
            if m and (m[1] - m[0] >= CLIP_SECS + 5 or info.get('loop')):
                break
        if best and not best[1].get('loop') and best[1]['music'][1] >= secs - 3 and secs < LONG_SECS:


            wav = os.path.join(tmp, 'long.wav')
            print(f'[menumusic] {game}: the menu track is longer than {secs} s - one longer hidden run ({LONG_SECS} s) to record it whole ...', flush=True)
            ok, log = capture(game, LONG_SECS, best[2], wav)
            if ok:
                info = analyse(wav, log, bool(hn.get('keep_movies')), float(hn.get('after', 0)))
                if info['music'] and info.get('loop'):
                    print(f'[menumusic]   the whole track is {info["loop"]["period"]:.1f} s (heard repeating)', flush=True)
                    best = (wav, info, best[2])
                elif info['music'] and info['music'][1] - info['music'][0] > best[1]['music'][1] - best[1]['music'][0]:
                    best = (wav, info, best[2])
        if (not best or best[1]['music'][1] - best[1]['music'][0] < 15) and not hn.get('keep_movies'):
            for wav_t, log_t, script_t in reversed(runs):
                first = next((int(x.split(':')[0]) / 59.94 for x in (script_t or '').split(',') if x.split(':')[0].isdigit() and x.split(':')[1:] and x.split(':')[1]), None)
                at = title_movie(log_t, secs, first)
                if at is None:
                    continue
                info = analyse(wav_t, log_t, True, at - 0.5)
                if info['music'] and info['music'][1] - info['music'][0] >= 15:
                    print(f'[menumusic]   the menu plays behind a movie from {at:.0f} s: its sound is the menu music', flush=True)
                    report.append(f'  the title screen is a movie (from {at:.0f} s): its sound kept as the menu music')
                    best = (wav_t, info, script_t); break
        if not best or best[1]['music'][1] - best[1]['music'][0] < 15:
            heard = [r for r in report if r.startswith('  sound:')]
            reason = ('the game made no sound at its title and menus' if not best and all('no sound' in r for r in heard) else
                      'only movie sound or short sounds were heard, no steady menu music')
            for f in ('clip.wav', 'full.wav'):
                if os.path.exists(os.path.join(out, f)):
                    os.remove(os.path.join(out, f))
            json.dump({'source': 'failed', 'reason': reason, 'stamp': stamp(game), 'when': time.strftime('%Y-%m-%d %H:%M')},
                      open(os.path.join(out, 'menumusic.json'), 'w', encoding='utf-8'), indent=1)
            open(os.path.join(out, 'report.txt'), 'w', encoding='utf-8').write('\n'.join(report + ['', f'RESULT: no menu music - {reason}']) + '\n')
            print(f'[menumusic] {game}: no menu music found ({reason}). What was tried is in {os.path.join(out, "report.txt")} '
                  f'(and Project Sentinel\\support\\menumusic.txt) for the developer; or put your own file in {out} as mine.mp3 / mine.wav'); return 1
        pcm = read_wav(best[0])
        rate = pcm.rate
        clip_s, full_s, looped = cut(pcm, best[1], out)
        meta = {'source': 'recorded', 'disc_check': DISC_CHECK, 'audio_engine': audio_engine(), 'stamp': stamp(game), 'rate': rate, 'clip_secs': round(clip_s, 1),
                'full_secs': round(full_s, 1), 'looped': looped, 'music_at': best[1]['music'],
                'when': time.strftime('%Y-%m-%d %H:%M'), 'redo': bool(redo)}
        json.dump(meta, open(os.path.join(out, 'menumusic.json'), 'w', encoding='utf-8'), indent=1)
        open(os.path.join(out, 'report.txt'), 'w', encoding='utf-8').write('\n'.join(report + ['', f'RESULT: made from the run '
             f'"{[h for h, sc in plan if sc == best[2]][0] if any(sc == best[2] for h, sc in plan) else "long"}", music at {best[1]["music"]}, '
             f'clip {clip_s:.0f} s, track {full_s:.0f} s{" (loops)" if looped else ""}']) + '\n')
        print(f'[menumusic] {game}: menu music made - {clip_s:.0f} s clip, whole track {full_s:.0f} s'
              + (' (one pass, loops seamlessly)' if looped else ''), flush=True)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def built_games():
    out = []
    try:
        import libpaths
        roots = libpaths.games_dirs(GAMES, PROG)
    except Exception:
        roots = [GAMES]
    for r in roots:
        for g in sorted(os.listdir(r)) if os.path.isdir(r) else []:
            if os.path.exists(os.path.join(r, g, 'launch.json')) and g not in out:
                try:
                    if json.load(open(os.path.join(r, g, 'game.json'), encoding='utf-8')).get('kind') == 'n64host':
                        continue
                except (OSError, ValueError):
                    pass
                out.append(g)
    return out


def main(a):
    if not a:
        print(__doc__); return 2
    if a[0] == 'make' and len(a) > 1:
        secs = int(a[a.index('--secs') + 1]) if '--secs' in a else RUN_SECS
        return make(a[1], '--redo' in a, secs)
    if a[0] == 'all':



        gs = built_games(); broken, missing, ready = [], [], 0
        for i, g in enumerate(gs, 1):
            print(f'[menumusicall] {i}/{len(gs)} {g}', flush=True)
            st = status(g)['state']
            if st in ('ready', 'mine', 'failed') and '--redo' not in a and not status(g).get('disc_due') and not status(g).get('title_due'):
                if st == 'failed': missing.append(g)
                else: ready += 1
                continue
            try:
                r = make(g, '--redo' in a or st == 'outdated')
            except Exception as e:
                print(f'[menumusic] {g}: ERROR {type(e).__name__}: {e}', flush=True); broken.append(g); continue
            if r == 1: missing.append(g)
            else: ready += 1
        print(f'[menumusicall] done: {ready} ready, {len(missing)} not available yet' +
              (f' ({", ".join(missing)})' if missing else '') + (f'; job errors on {", ".join(broken)}' if broken else ''), flush=True)
        return 1 if broken else 0
    if a[0] == 'export' and len(a) > 1:
        t = a[a.index('--title') + 1] if '--title' in a[:-1] else ''
        dst = a[a.index('--dest') + 1] if '--dest' in a[:-1] else None
        try:
            export(a[1], t, dst)
        except (ValueError, OSError) as e:
            print(f'[soundexport] {a[1]}: {e}'); return 1
        return 0
    if a[0] == 'status' and len(a) > 1:
        s = status(a[1]); print(f'{a[1]}: {s["state"]}' + (f' ({s.get("clip_secs")} s clip, {s.get("full_secs")} s track, {s.get("when")})' if 'clip_secs' in s else '')); return 0
    if a[0] == 'report' and len(a) > 1:
        p = os.path.join(folder(a[1]), 'report.txt')
        print(open(p, encoding='utf-8').read() if os.path.exists(p) else f'{a[1]}: no menu music report yet'); return 0
    if a[0] == 'list':
        print(json.dumps({g: status(g) for g in built_games()})); return 0
    if a[0] == 'analyse' and len(a) > 1:
        log = open(a[a.index('--log') + 1], errors='replace').read() if '--log' in a else ''
        print(json.dumps(analyse(a[1], log))); return 0
    if a[0] in ('make', 'status', 'report', 'analyse'):
        sys.stderr.write(f'menumusic.py: error: {a[0]} needs a {"file" if a[0] == "analyse" else "game"} (see menumusic.py --help)\n'); return 2
    sys.stderr.write(f'menumusic.py: error: unknown command {a[0]!r} (see menumusic.py --help)\n'); return 2


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
