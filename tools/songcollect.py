#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --menu env: -"""
























import array
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import menumusic

MIN_PIECE = 25.0
MAX_PIECE = 600.0
SAME = 0.9
QUIET_DB = -45.0
GAP = 1.5


def gdir(game):
    return menumusic.gdir(game)


def outdir(game):
    return os.path.join(gdir(game), 'collected')


def load(game):
    try:
        return json.load(open(os.path.join(outdir(game), 'collected.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {'songs': [], 'done': []}


def save(game, st):
    os.makedirs(outdir(game), exist_ok=True)
    p = os.path.join(outdir(game), 'collected.json')
    json.dump(st, open(p + '.tmp', 'w', encoding='utf-8'), indent=1)
    os.replace(p + '.tmp', p)


def read_dump(path):
    ""

    with open(path, 'rb') as f:
        h = f.read(44)
        if len(h) < 44 or h[:4] != b'RIFF':
            return None
        rate = int.from_bytes(h[24:28], 'little') or 32000
        ch = int.from_bytes(h[22:24], 'little') or 2
        return menumusic.from_bytes(rate, ch, f.read())


def outline(p, hop_s=0.25):
    ""
    m = p.chan(0)
    hop = max(1, int(p.rate * hop_s))
    return [10 * math.log10(menumusic._ms(m[i:i + hop:4]) + 1.0) for i in range(0, len(m) - hop + 1, hop)]


def _best(a, b, win=60):
    ""

    if len(a) < win or len(b) < win:
        return 0.0
    ref = menumusic._norm(a[:win])
    bb = b + b[:win]
    best = 0.0
    for s in range(len(b)):
        w = bb[s:s + win]
        if max(w) - min(w) < 1e-6:
            continue
        best = max(best, sum(x * y for x, y in zip(ref, menumusic._norm(w))) / win)
    return best


def similar(a, b):
    ""
    return max(_best(a, b), _best(b, a))


def pieces(p):
    ""
    out = []
    for s0, s1 in sorted(menumusic.stretches(p, quiet_db=QUIET_DB, gap_s=GAP, skip_s=0.5)):
        if s1 - s0 < MIN_PIECE:
            continue
        lp = menumusic.find_loop(p, s0, s1, min_s=MIN_PIECE / 2) if s1 - s0 >= MIN_PIECE + 8 else None
        if lp and lp[1] >= MIN_PIECE / 2:
            out.append((s0, min(s1, s0 + lp[1] + 2.0 if lp[1] + 2.0 <= s1 - s0 else s1), True))
        else:
            out.append((s0, min(s1, s0 + MAX_PIECE), False))
    return out


def cut(p, st, out, source=''):
    ""
    kept = []
    os.makedirs(out, exist_ok=True)
    for s0, s1, looped in pieces(p):
        seg = p.frames(s0 * p.rate, s1 * p.rate)
        o = outline(p.frames(s0 * p.rate, (s1 - (2.0 if looped else 0)) * p.rate))
        if any(similar(o, t.get('outline', [])) >= SAME for t in st['songs']):
            continue
        n = len(st['songs']) + 1
        name = f'song_{n:02d}.wav'
        menumusic.write_wav(os.path.join(out, name), menumusic.fade(seg, 0.3, 2.0))
        t = {'file': name, 'title': f'Song {n}', 'artist': '', 'secs': round(s1 - s0, 1), 'looped': looped,
             'from': f'{source} at {int(s0 // 60)}:{int(s0 % 60):02d}' if source else '', 'outline': [round(x, 2) for x in o]}
        st['songs'].append(t); kept.append(t)
    return kept


LAST_SPLIT = None


def splittable(log_text):
    ""



    import re
    m = re.search(r'\[stats\] audio dma buffers=(\d+) ax command lists=(\d+)', log_text or '')
    if not m or int(m.group(1)) == 0:
        return None
    return int(m.group(2)) > 0


def can_split(game):
    ""


    if load(game).get('mixed'):
        return False
    logs = []
    for sub in ('', 'recordings'):
        d = os.path.join(gdir(game), sub)
        try:
            logs += [os.path.join(d, f) for f in os.listdir(d) if f.endswith('_log.txt')]
        except OSError:
            pass
    for p in sorted(logs, key=os.path.getmtime, reverse=True)[:5]:
        try:
            with open(p, encoding='utf-8', errors='replace') as fh:
                v = splittable(fh.read())
        except OSError:
            continue
        if v is not None:
            return v
    return None


LAST_WHY = ''


def why_no_music(log_text):
    ""


    t = log_text or ''
    last = next((l.strip() for l in reversed(t.splitlines()) if l.strip()), '')
    if not t.strip():
        return 'the game wrote nothing at all (it did not start)'
    if 'MUSIC_DUMP' not in t:
        return 'this game was built by an engine from before the song collector - Update the game, then collect again'
    m = re.search(r'\[stats\] audio dma buffers=(\d+)', t)
    if m and int(m.group(1)) == 0:
        return 'the replay ran but the game played no sound in it'
    if re.search(r'DIVERGED|recorded by a DIFFERENT build|went its own way|\[replay\] cannot open', t):
        return 'the recording no longer replays on this build of the game (it went its own way) - recordings made after the last Update work'
    return f'the replay ended before a second of music was written (its last line: "{last[:120]}")'


def quick_check(game, rec, secs=3, run=None):
    ""


    d = tempfile.mkdtemp(prefix='sentinel_songcheck_')
    logp = os.path.join(d, 'check_log.txt')
    try:
        import clips as _cl
        env = dict(os.environ, **_cl.session_settings(rec), REPLAY=rec, RUN_SECONDS=str(secs), HIDDENWINDOW='1', VOLUME='0', NOTRACE='1', MEMCARD_A=os.path.join(d, 'card.raw'))
        for k in ('REC', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'STATE_TEST', 'AUDIO_DUMP', 'MUSIC_DUMP', 'DASHCAM', 'AUTOSAVE', 'AUTO_RECORD'):
            env.pop(k, None)
        if sys.platform != 'win32':
            env.setdefault('SDL_VIDEODRIVER', 'dummy'); env.setdefault('SDL_AUDIODRIVER', 'dummy'); env.setdefault('HOSTAUDIO_SIM', os.devnull)
        try:
            if run:
                run(env, logp, 120)
            else:
                L = json.load(open(os.path.join(gdir(game), 'launch.json'), encoding='utf-8'))
                with open(logp, 'w', encoding='utf-8', errors='replace') as lf:
                    subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=lf, stderr=subprocess.STDOUT, timeout=120,
                                   creationflags=(0x08000000 if sys.platform == 'win32' else 0))
        except (subprocess.TimeoutExpired, OSError, ValueError):
            return ''
        try:
            text = open(logp, encoding='utf-8', errors='replace').read()
        except OSError:
            return ''
        if 'recorded by a DIFFERENT build' in text or re.search(r'\[replay\] .*DIVERGED', text):
            return 'made by an older build of the game - it cannot be replayed any more (recordings made after the last Update work)'
        if re.search(r'\[replay\] cannot open|is missing', text) and '[replay] same build' not in text:
            return 'the recording (or the save state it starts from) cannot be opened'
        return ''
    finally:
        shutil.rmtree(d, ignore_errors=True)


def replay_music(game, rec, wav, secs_max=3600):
    ""
    global LAST_SPLIT, LAST_WHY
    LAST_SPLIT = None
    LAST_WHY = ''
    L = json.load(open(os.path.join(gdir(game), 'launch.json'), encoding='utf-8'))
    d = tempfile.mkdtemp(prefix='sentinel_songcollect_')
    import clips as _cl
    env = dict(os.environ, **_cl.session_settings(rec), REPLAY=rec, MUSIC_DUMP=wav, VOICE_VOL='0', SFX_VOL='0', MUSIC_VOL='100', HIDDENWINDOW='1',
               VOLUME='0', NOTRACE='1', MEMCARD_A=os.path.join(d, 'card.raw'))
    for k in ('REC', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'STATE_TEST', 'AUDIO_DUMP',
              'MUSIC_UP', 'VOICE_UP', 'SFX_UP', 'DASHCAM', 'AUTOSAVE', 'AUTO_RECORD'):
        env.pop(k, None)
    if sys.platform != 'win32':
        env.setdefault('SDL_VIDEODRIVER', 'dummy'); env.setdefault('SDL_AUDIODRIVER', 'dummy')
        env.setdefault('HOSTAUDIO_SIM', os.devnull)
    logp = os.path.join(d, 'replay_log.txt')
    try:
        with open(logp, 'w', encoding='utf-8', errors='replace') as lf:
            subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=lf,
                           stderr=subprocess.STDOUT, timeout=secs_max, creationflags=(0x08000000 if sys.platform == 'win32' else 0))
    except subprocess.TimeoutExpired:
        pass
    finally:
        try:
            text = open(logp, encoding='utf-8', errors='replace').read()
            LAST_SPLIT = splittable(text)
            LAST_WHY = why_no_music(text)
            try:
                os.makedirs(outdir(game), exist_ok=True)
                with open(os.path.join(outdir(game), 'last_replay_log.txt'), 'w', encoding='utf-8', errors='replace') as kf:
                    kf.write(f'{os.path.basename(rec)}\n' + text[-200000:])
            except OSError:
                pass
        except OSError:
            LAST_WHY = 'the game did not start (no log was written)'
        shutil.rmtree(d, ignore_errors=True)
    return os.path.exists(wav) and os.path.getsize(wav) > 44 + 32000 * 4


def recordings(game):
    r = os.path.join(gdir(game), 'recordings')
    try:
        return sorted((os.path.join(r, f) for f in os.listdir(r) if f.endswith('.rec')), key=os.path.getmtime)
    except OSError:
        return []


def run(game, recs=None):
    st = load(game)
    done = set(st.get('done', []))
    recs = recs or [r for r in recordings(game) if os.path.basename(r) not in done]
    new = []
    for r in recs:
        no = quick_check(game, r)
        if no:
            print(f'songcollect: {game} {os.path.basename(r)}: skipped - {no}', flush=True)
            st.setdefault('done', []).append(os.path.basename(r)); save(game, st)
            continue
        tmp = tempfile.mkdtemp(prefix='sentinel_songs_')
        try:
            wav = os.path.join(tmp, 'music.wav')
            if replay_music(game, r, wav) and LAST_SPLIT is False:

                print(f'songcollect: {game} {os.path.basename(r)}: this game mixes its own sound, so its music cannot be '
                      f'separated from the sound effects and voices - nothing was kept (no mixed "songs")', flush=True)
                st['mixed'] = True
            elif os.path.exists(wav) and os.path.getsize(wav) > 44 + 32000 * 4:
                p = read_dump(wav)
                if p and len(p):
                    k = cut(p, st, outdir(game), os.path.basename(r))
                    new += k
                    print(f'songcollect: {game} {os.path.basename(r)}: {len(k)} new song(s)', flush=True)
            else:
                print(f'songcollect: {game} {os.path.basename(r)}: no music written - {LAST_WHY or "the recording did not replay"}', flush=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        st.setdefault('done', []).append(os.path.basename(r))
        save(game, st)
    print(f'songcollect: {game}: {len(new)} new, {len(st["songs"])} collected in all')
    return new


def main(a):
    if len(a) >= 2 and a[0] == 'run':
        menu = '--menu' in a
        recs = [x for x in a[2:] if x != '--menu']
        new = run(a[1], recs or None)
        if menu and new:
            subprocess.run([sys.executable, os.path.join(TOOLS, 'menumusic.py'), 'make', a[1], '--redo'])
        return 0
    if len(a) == 3 and a[0] == 'cut':
        p = read_dump(a[1]) or menumusic.read_wav(a[1])
        st = {'songs': [], 'done': []}
        k = cut(p, st, a[2], os.path.basename(a[1]))
        print(json.dumps([{x: t[x] for x in t if x != 'outline'} for t in k], indent=1))
        return 0
    if len(a) == 2 and a[0] == 'list':
        print(json.dumps([{x: t[x] for x in t if x != 'outline'} for t in load(a[1])['songs']], indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
