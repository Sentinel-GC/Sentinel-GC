#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --save --secs env: -"""























import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, json, os, re, resource, shutil, subprocess, sys, tempfile, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
KEEP = os.path.join(ROOT, 'config', 'idleproof.json')
DROP = ('IDLE_SLEEP', 'REC', 'REPLAY', 'GPU', 'MEMCARD_A', 'STALL', 'RUN_SECONDS', 'AUDIO_DUMP')


def games():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'config', '*.deep.json'))):
        g = os.path.basename(p)[:-len('.deep.json')]
        lj = os.path.join(ROOT, 'games', g, 'launch.json')
        if os.path.exists(lj) and os.path.exists(json.load(open(lj))['exe']):
            out.append(g)
    return out


def base_env(game):
    cfg = json.load(open(os.path.join(ROOT, 'config', f'{game}.deep.json')))
    env = {k: v for k, v in os.environ.items() if k not in DROP}
    env.update(NOMEMCARD='1', NOTRACE='1', NODVDTRACE='1', SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    env.update(cfg.get('env', {}))
    import sentinel_settings
    for k, v in sentinel_settings.recommended(os.path.join(ROOT, 'games', game)).items():
        env.setdefault(k, v)
    if cfg.get('card'):
        env.pop('NOMEMCARD', None)
        env['MEMCARD_A'] = os.path.join(tempfile.mkdtemp(prefix='idleproof_card_'), 'cardA.raw')
        if cfg.get('card_file'):
            import deeprun
            deeprun.card_copy(os.path.join(ROOT, cfg['card_file']), env['MEMCARD_A'])
    return env


def play(game, env, secs):
    ""
    L = json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))
    if secs:
        env = dict(env, RUN_SECONDS=str(secs))
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    log = tempfile.TemporaryFile('w+', errors='replace')
    try:
        subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=subprocess.DEVNULL, stderr=log,
                       stdin=subprocess.DEVNULL, timeout=(secs or 120) * 4 + 120)
    except subprocess.TimeoutExpired:
        pass
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    log.seek(0)
    return log.read(), (r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime)


def measure(err):
    ""
    rows = [(float(a), float(b)) for a, b in re.findall(r'^\[perf\] \d+ s: ([\d.]+) fps, ([\d.]+) VI/s', err, re.M)][1:]
    m = re.search(r'^\[gx\] \d+ bytes, (\d+) primitives', err, re.M)
    bad = [l for l in err.splitlines() if re.search(r'^\[(crash|hang)\]|\[gx\] (DESYNC|DROPPED)|OSPanic', l)]
    return {'fps': round(sum(r[0] for r in rows) / len(rows), 2) if rows else None,
            'vis': round(sum(r[1] for r in rows) / len(rows), 2) if rows else None,
            'prims': int(m.group(1)) if m else 0, 'problems': [b[:160] for b in bad[:3]]}


def judge(off, on, replay_end, replay_slept):
    ""
    why = []
    if off['fps'] is None or on['fps'] is None:
        why.append('no speed lines ([perf]) in a run')
    else:
        if on['fps'] < off['fps'] - 2:
            why.append(f"slower with the saver: fps {off['fps']} -> {on['fps']}")
        if off['vis'] is not None and on['vis'] is not None and on['vis'] < off['vis'] - 1:
            why.append(f"slower with the saver: VI/s {off['vis']} -> {on['vis']}")
    if on['prims'] < 0.9 * off['prims']:
        why.append(f"drew less with the saver: {on['prims']} vs {off['prims']} GX primitives")
    if on['problems']:
        why.append('problems with the saver on: ' + ' | '.join(on['problems']))
    if not replay_end:
        why.append('its recording did not replay to END')
    if replay_slept:
        why.append('the replay slept (replays are driven by the recording)')
    return ('proven' if not why else 'unsure'), why


MIN_SAVED = 0.10


def run(game, secs=45, log=print, modes=('2', '1')):
    ""
    if game not in games():
        raise SystemExit(f'idleproof: {game} has no deep run here (config/{game}.deep.json + a built game)')
    env = base_env(game)
    e_off, c_off = play(game, dict(env, IDLE_SLEEP='0'), secs)
    tried = []
    for mode in modes:
        r = one(game, env, secs, mode, e_off, c_off)
        tried.append({'mode': mode, 'verdict': r['verdict'], 'why': r['why'], 'cpu_saved': r['cpu_saved']})
        if r['verdict'] == 'proven':
            break
    r['tried'] = tried
    log(f"  {game}: {r['verdict'].upper()}" + (f" with IDLE_SLEEP={r['mode']}" if r['verdict'] == 'proven' else '')
        + f" - CPU {r['cpu_off_s']} s -> {r['cpu_on_s']} s"
        + (f" ({100 * r['cpu_saved']:.0f} % saved)" if r['cpu_saved'] is not None else '')
        + f", fps {r['off']['fps']} -> {r['on']['fps']}"
        + ''.join(f"; mode {t['mode']}: " + '; '.join(t['why']) for t in tried if t['why']))
    return r


def one(game, env, secs, mode, e_off, c_off):
    d = tempfile.mkdtemp(prefix='idleproof_')
    try:
        rec = os.path.join(d, 'on.rec')
        e_on, c_on = play(game, dict(env, IDLE_SLEEP=mode, REC=rec), secs)
        e_rp, _ = play(game, dict(env, IDLE_SLEEP=mode, REPLAY=rec), 0) if os.path.exists(rec) else ('', 0)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    off, on = measure(e_off), measure(e_on)
    end = 'END of recording' in e_rp
    slept = 'heat saver: the game thread slept' in e_rp
    verdict, why = judge(off, on, end, slept)
    m = re.search(r'heat saver: the game thread slept ([\d.]+) s', e_on)
    saved = round(1 - c_on / c_off, 3) if c_off > 0 else None
    if verdict == 'proven' and (saved or 0) < MIN_SAVED:
        verdict, why = 'no gain', [f'only {100 * (saved or 0):.0f} % less CPU (under {100 * MIN_SAVED:.0f} %)']
    r = {'game': game, 'mode': mode, 'verdict': verdict, 'why': why, 'secs': secs, 'when': time.strftime('%Y-%m-%d %H:%M'),
         'cpu_off_s': round(c_off, 1), 'cpu_on_s': round(c_on, 1), 'cpu_saved': saved,
         'slept_s': float(m.group(1)) if m else 0.0, 'off': off, 'on': on, 'replay_end': end}
    dv = re.search(r'\[replay\] (DIVERGED|STALLED).*', e_rp)
    if dv:
        r['replay_note'] = dv.group(0)[:200]
    return r


def save(results):
    kept = json.load(open(KEEP)) if os.path.exists(KEEP) else {}
    for r in results:
        kept[r['game']] = {k: r[k] for k in ('verdict', 'mode', 'why', 'cpu_saved', 'cpu_off_s', 'cpu_on_s', 'secs', 'when', 'tried')}
    with open(KEEP, 'w') as f:
        json.dump(dict(sorted(kept.items())), f, indent=1); f.write('\n')
    print(f'kept {os.path.relpath(KEEP, ROOT)} ({len(kept)} games)')


GAMEDEFAULTS = os.path.join(TOOLS, 'gamedefaults.json')
WHY = 'CPU saver proven for this game (v2.02c Part E, tools/idleproof.py): {pct} % less CPU in {secs} s of its deep run, not slower, its recording replays exactly'


def apply(kept=None, table=GAMEDEFAULTS, log=print):
    ""


    kept = kept if kept is not None else (json.load(open(KEEP)) if os.path.exists(KEEP) else {})
    t = json.load(open(table, encoding='utf-8'))
    on, off = [], []
    for g, r in sorted(kept.items()):
        try:
            gid = json.load(open(os.path.join(ROOT, 'games', g, 'game.json'), encoding='utf-8'))['id']
        except (OSError, ValueError, KeyError):
            continue
        ent = t.setdefault(gid, {'name': g, 'settings': {}})
        st = ent.setdefault('settings', {})
        why = ent.get('why', {})
        if not isinstance(why, dict):
            why = {k: why for k in st}
        mine = str(why.get('IDLE_SLEEP', '')).startswith('CPU saver proven')
        if r.get('verdict') == 'proven':
            st['IDLE_SLEEP'] = str(r.get('mode', '2'))
            why['IDLE_SLEEP'] = WHY.format(pct=round(100 * (r.get('cpu_saved') or 0)), secs=r.get('secs'))
            on.append(g)
        elif mine:
            st.pop('IDLE_SLEEP', None); why.pop('IDLE_SLEEP', None)
            off.append(g)
        ent['why'] = why
        if not st:
            t.pop(gid)
    with open(table, 'w', encoding='utf-8') as f:
        json.dump(t, f, indent=1, ensure_ascii=False); f.write('\n')
    log(f'idleproof apply: CPU saver recommended for {len(on)} games' + (f', taken off {len(off)}' if off else ''))
    return on, off


def main(a):
    secs = int(a[a.index('--secs') + 1]) if '--secs' in a[:-1] else 45
    if len(a) >= 2 and a[0] == 'run':
        r = run(a[1], secs)
        if '--save' in a:
            save([r])
        return 0
    if a[:1] == ['all']:
        res = [run(g, secs) for g in games()]
        n = sum(r['verdict'] == 'proven' for r in res)
        print(f'idleproof: {n} of {len(res)} games proven')
        if '--save' in a:
            save(res)
        return 0
    if a[:1] == ['apply']:
        apply()
        return 0
    if a[:1] == ['show']:
        print(open(KEEP).read() if os.path.exists(KEEP) else 'no config/idleproof.json yet (idleproof.py all --save)')
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
