#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --chunk --ids --secs env: -"""





















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import json, math, os, re, shutil, subprocess, sys, tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
import songcollect as sc
import menumusic

CHUNK = 10
SILENT_DB = -28.0



def entry(game):
    ""
    import sentinel_operator
    return sentinel_operator.spec(game, 'sound_test', sc.gdir(game))


def ids_of(spec):
    out = []
    for part in str(spec).split(','):
        if '-' in part:
            a, b = part.split('-', 1); out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out


def level_db(p):
    m = p.chan(0)
    return 10 * math.log10(menumusic._ms(m[::4]) / (32768.0 ** 2) + 1e-12)


STARTS = re.compile(r'^\[sndtest\] song (\d+) starts at VI field \d+, music sample (\d+)', re.M)
DONE = re.compile(r'^\[sndtest\] done: .* music sample (\d+)', re.M)


def songs_of(log_text, p):
    ""
    st = [(int(a), int(b)) for a, b in STARTS.findall(log_text)]
    d = DONE.search(log_text)
    end = int(d.group(1)) if d else len(p)
    out = []
    for i, (n, s) in enumerate(st):
        e = st[i + 1][1] if i + 1 < len(st) else end
        out.append((n, p.frames(s + p.rate, e - p.rate // 2)))
    return out


def keep(game, st, n, seg, log=print, base=None):
    ""

    if len(seg) < sc.MIN_PIECE * seg.rate * 0.5:
        return None, 'too short'
    db = level_db(seg)
    if db < SILENT_DB or (base and db < base[0] + 6.0):
        return None, f'silent ({db:.0f} dB{f", no-song level {base[0]:.0f}" if base else ""}): no song with this number'
    if base and len(base[1]) >= 60 and sc.similar(sc.outline(seg), base[1]) >= sc.SAME:
        return None, 'what the game plays with no song (not a song)'
    secs = len(seg) / seg.rate
    lp = menumusic.find_loop(seg, 0, secs, min_s=sc.MIN_PIECE / 2) if secs >= sc.MIN_PIECE + 8 else None
    s1 = min(secs, lp[1] + 2.0) if lp and lp[1] >= sc.MIN_PIECE / 2 else secs
    piece = seg.frames(0, s1 * seg.rate)
    o = sc.outline(seg)
    same = [t for t in st['songs'] if sc.similar(o, t.get('outline', [])) >= sc.SAME]
    if same:
        return None, f'the same as {same[0].get("title")} (kept already)'
    k = len(st['songs']) + 1
    name = f'song_{k:02d}.wav'
    os.makedirs(sc.outdir(game), exist_ok=True)
    menumusic.write_wav(os.path.join(sc.outdir(game), name), menumusic.fade(piece, 0.3, 2.0))
    st['songs'].append({'file': name, 'title': f'Song {k} (sound test #{n})', 'artist': '', 'secs': round(s1, 1), 'looped': bool(lp),
                        'from': f'sound test #{n}', 'outline': [round(x, 2) for x in o], 'soundtest': n})
    return name, ''


def run_chunk(game, e, ids, secs, log=print, gap=None):
    ""
    L = json.load(open(os.path.join(sc.gdir(game), 'launch.json'), encoding='utf-8'))
    d = tempfile.mkdtemp(prefix='sentinel_soundtest_')
    wav = os.path.join(d, 'music.wav'); logp = os.path.join(d, 'log.txt')
    start = int(float(e.get('start_secs', 40)) * 59.94)
    gap = int(e.get('gap', 120) if gap is None else gap)
    spec = (f'play={e["play"]};' + (f'stop={e["stop"]};' if e.get('stop') else '')
            + f'gap={gap};ids={",".join(map(str, ids))};secs={secs};start={start}')
    env = dict(os.environ, SOUND_TEST=spec, MUSIC_DUMP=wav, VOICE_VOL='0', SFX_VOL='0', MUSIC_VOL='100', HIDDENWINDOW='1', VOLUME='0',
               NOTRACE='1', LEARN='0', AUTOSAVE='0', AUTO_RECORD='0', MEMCARD_A=os.path.join(d, 'card.raw'),
               RUN_SECONDS=str(int(start / 59.94 + len(ids) * (secs + gap / 59.94 + 1) + 60)))
    for k in ('REC', 'REPLAY', 'PAD_SCRIPT', 'SHOTS_DIR', 'FULLSCREEN', 'PROFILE', 'STATE_LOAD', 'STATE_TEST', 'AUDIO_DUMP', 'TURBO',
              'MUSIC_UP', 'VOICE_UP', 'SFX_UP', 'DASHCAM', 'CLIP_AUTO', 'HDLEARN'):
        env.pop(k, None)
    if e.get('pad'):
        env['PAD_SCRIPT'] = e['pad']
    if sys.platform != 'win32':
        env.setdefault('SDL_VIDEODRIVER', 'dummy'); env.setdefault('SDL_AUDIODRIVER', 'dummy'); env.setdefault('HOSTAUDIO_SIM', os.devnull)
    try:
        with open(logp, 'w', encoding='utf-8', errors='replace') as lf:
            subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=lf, stderr=subprocess.STDOUT,
                           timeout=int(env['RUN_SECONDS']) + 300, creationflags=(0x08000000 if sys.platform == 'win32' else 0))
        text = open(logp, encoding='utf-8', errors='replace').read()
        p = sc.read_dump(wav) if os.path.exists(wav) else None
        return text, p
    except subprocess.TimeoutExpired:
        return '', None
    finally:
        shutil.rmtree(d, ignore_errors=True)


ANSWERED = re.compile(r'^\[sndtest\] song (\d+): the game\'s function answered (-?\d+)', re.M)


def answers_of(text):
    ""
    return {int(n): int(r) for n, r in ANSWERED.findall(text)}


def scan(game, e, ids, log=print):
    ""


    text, _ = run_chunk(game, e, ids, 1, log, gap=30)
    return answers_of(text)


def run(game, ids=None, secs=None, chunk=None, log=print):
    e = entry(game)
    if not e:
        log(f'soundtest: {game}: no sound test known for this game'); return None
    ids = ids or ids_of(e.get('ids', '0-60'))
    secs = int(secs or e.get('secs', 60))
    chunk = int(chunk or e.get('per_run', CHUNK))
    st = sc.load(game)
    s = st.setdefault('soundtest', {})
    ans = {int(k): v for k, v in (s.get('answers') or {}).items()}
    ask = [n for n in ids if n not in ans]
    if ask:
        log(f'soundtest: {game}: asking the game which of {len(ask)} numbers are songs')
        got = scan(game, e, ask, log)
        if not got:
            log(f'soundtest: {game}: the game answered nothing - stopped'); return []
        ans.update(got); s['answers'] = {str(k): v for k, v in sorted(ans.items())}; sc.save(game, st)
        ok = sorted(n for n, r in got.items() if r >= 0)
        log(f'soundtest: {game}: {len(ok)} song(s) play here: {ok}; '
            f'{sum(1 for r in got.values() if r < 0 and r != -120)} more numbers are songs the game cannot play on this screen')
    tried = set(s.get('tried', []))
    todo = [n for n in ids if ans.get(n, -1) >= 0 and n not in tried]
    new = []
    while todo:
        part, todo = todo[:chunk], todo[chunk:]
        log(f'soundtest: {game}: songs {", ".join(map(str, part))} ({secs} s each) through the game\'s own music code')
        text, p = run_chunk(game, e, part, secs, log)
        got = songs_of(text, p) if p else []
        if not got:
            log(f'soundtest: {game}: the run played no song ({"no [sndtest] lines" if p else "no music written"}) - stopped')
            break
        for n, seg in got:
            name, why = keep(game, st, n, seg, log)
            log(f'  #{n}: ' + (f'kept as {name}' if name else why))
            if name:
                new.append(name)
        done = {n for n, _ in got}
        s['tried'] = sorted(set(s.get('tried', [])) | done)
        sc.save(game, st)
        if len(done) < len(part):
            break
    log(f'soundtest: {game}: {len(new)} new song(s), {len(st["songs"])} in the Soundtrack in all')
    return new


def main(a):
    if len(a) >= 2 and a[0] == 'run':
        ids = secs = chunk = None
        if '--ids' in a:
            ids = ids_of(a[a.index('--ids') + 1])
        if '--secs' in a:
            secs = int(a[a.index('--secs') + 1])
        if '--chunk' in a:
            chunk = int(a[a.index('--chunk') + 1])
        r = run(a[1], ids, secs, chunk)
        if r:
            subprocess.run([sys.executable, os.path.join(TOOLS, 'menumusic.py'), 'make', a[1], '--redo'])
        return 2 if r is None else 0
    if len(a) == 2 and a[0] == 'info':
        e = entry(a[1])
        st = sc.load(a[1])
        print(json.dumps({'sound_test': e, 'tried': st.get('soundtest', {}).get('tried', []),
                          'songs': [t['title'] for t in st.get('songs', []) if 'soundtest' in t]}, indent=1))
        return 0 if e else 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
