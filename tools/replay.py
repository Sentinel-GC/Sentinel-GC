#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --capture --dump --engine --env --force --gpu --out --today-code env: -"""

























import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_once(L, rec, out, extra_env, timeout=None):
    card = rec + '.cardA'
    env = dict(os.environ, REPLAY=rec, NOTRACE='1', NODVDTRACE='1', SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    if os.path.exists(card):
        tmp = os.path.join(out, 'card.raw')
        shutil.copyfile(card, tmp)
        env['MEMCARD_A'] = tmp
    env.update(extra_env)


    timeout = timeout or int(os.environ.get('REPLAY_TIMEOUT', '3600'))
    os.makedirs(out, exist_ok=True)
    logp = os.path.join(out, 'replay_stream.txt')
    with open(logp, 'w') as lf:
        p = subprocess.Popen([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=subprocess.DEVNULL, stderr=lf)
        try:
            rc = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait(); rc = -9
    text = open(logp, errors='replace').read()
    if rc == -9:
        ok = re.findall(r'\[replay\] field (\d+) matches the recording', text)
        text += (f'\n[replay] TIMEOUT after {timeout} s (the cloud replays slower than the recording; longer: REPLAY_TIMEOUT=s in the environment of replay.py or --env REPLAY_TIMEOUT=s): '
                 f'no divergence up to VI field {ok[-1] if ok else "?"} (last check that matched)\n')
    return rc, text


def recorded_engine(rec):
    ""

    try:
        head = open(rec, 'rb').read(400).decode('latin-1')
    except OSError:
        return None
    m = re.search(r'^build .*?(?:engine|dev) ([0-9a-f]{7,40})', head, re.M)
    return m.group(1) if m else None


TRANSLATOR = ['tools/recomp.py', 'tools/funcs.py', 'tools/emit.py', 'tools/elfimg.py', 'tools/rel.py', 'tools/gcport.py']


def translator_changed(commit, game):
    ""
    r = subprocess.run(['git', '-C', ROOT, 'diff', '--name-only', commit, '--'] + TRANSLATOR + [f'config/{game}.json'],
                       capture_output=True, text=True)
    return [os.path.basename(f) for f in r.stdout.split()] if r.returncode == 0 else []


def launch_import(game):
    ""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    try:
        import gamelist
        for g in gamelist.games():
            if game in (g['pc'], g['cloud']):
                return f'/home/user/import/{g["import"]}'
    except Exception:
        pass
    return json.load(open(os.path.join(ROOT, 'games', game, 'game.json')))['import_dir']


def engine_launch(game, L, commit, today_code=False):
    ""


    base = os.path.join('/home/user/engines', commit)
    if not os.path.isdir(os.path.join(base, 'runtime')):
        os.makedirs('/home/user/engines', exist_ok=True)
        r = subprocess.run(['git', '-C', ROOT, 'worktree', 'add', '--detach', base, commit], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f'git worktree add {commit} failed: {r.stderr.strip()[-300:]}')
    src = os.path.join(base, 'src_' + game)
    changed = [] if today_code else translator_changed(commit, game)
    mark = os.path.join(src, '.made_by')
    made = open(mark).read().strip() if os.path.exists(mark) else ('today' if os.path.isdir(src) else '')
    if os.path.isdir(src) and made != (commit if changed else 'today'):
        shutil.rmtree(src); shutil.rmtree(os.path.join(base, 'obj_' + game), ignore_errors=True)
    if changed and not os.path.isdir(src):



        print(f'replay: the translator changed since engine {commit} ({", ".join(changed)}): re-converting {game} '
              f'with that commit\'s translator (a few minutes; Twilight Princess ~25) ...', flush=True)
        imp = launch_import(game)
        env = dict(os.environ, SCANRUN='0')
        r = subprocess.run([sys.executable, os.path.join(base, 'tools', 'gcport.py'), 'port', imp, '--target', 'linux',
                            '--name', game], cwd=base, capture_output=True, text=True, env=env)
        gsrc = os.path.join(base, 'games', game, 'src')
        if r.returncode or not os.path.isdir(gsrc):
            raise RuntimeError(f'old translator ({commit}) could not convert {game}: {(r.stdout + r.stderr).strip()[-400:]}')
        shutil.copytree(gsrc, src)
        open(mark, 'w').write(commit)
    elif not os.path.isdir(src):
        shutil.copytree(os.path.join(ROOT, 'games', game, 'src'), src)
        open(mark, 'w').write('today')
    exe = os.path.join(base, game)
    r = subprocess.run([sys.executable, os.path.join(base, 'tools', 'build.py'), '--game', game, '--target', 'linux', '--src', src,
                        '--obj', os.path.join(base, 'obj_' + game), '--exe', exe, '--jobs', str(os.cpu_count() or 2)],
                       capture_output=True, text=True)
    if r.returncode or not os.path.exists(exe):
        raise RuntimeError(f'build of {game} on engine {commit} failed: {(r.stdout + r.stderr).strip()[-400:]}')
    return dict(L, exe=exe)


def missing_before(L, rec):
    ""

    logf = re.sub(r'\.rec$', '_log.txt', rec)
    files_dir = L['args'][2] if len(L.get('args', [])) > 2 else None
    if not (os.path.exists(logf) and files_dir and os.path.isdir(files_dir)):
        return []
    m = re.search(r'\[stats\] files read \(\d+\): (.*)', open(logf, errors='replace').read())
    if not m:
        return []

    want = {w.strip() for w in re.split(r'\(\d+\)', m.group(1)) if w.strip()}
    have = set()
    for _, _, fs in os.walk(files_dir):
        have.update(f.lower() for f in fs)
    return sorted(w for w in want if w.lower() not in have)


GAME_KEYS = ('WIDESCREEN', 'WS_ASPECT', 'CP_STATUS_NOWAIT', 'XFB_TEX', 'DVD_SPEED_MBPS', 'CPU_TUNE', 'AUDIO_CATCHUP', 'AUDIO_WAITMIX')


def recorded_settings(rec):
    ""




    logf = re.sub(r'\.rec$', '_log.txt', rec)
    if not os.path.exists(logf):
        return {}, 'no log'
    text = open(logf, errors='replace').read(400000)
    m = re.search(r'^\[record\] game settings:(.*)$', text, re.M)
    if m:
        d = {}
        for tok in m.group(1).split():
            if '=' in tok:
                k, v = tok.split('=', 1)
                if k in GAME_KEYS:
                    d[k] = v
        d.update(recorded_codes(rec, text))
        return d, 'line'
    d = {'WIDESCREEN': '1'} if re.search(r'^\[render\] widescreen 16:9 on', text, re.M) else {}
    d.update(recorded_codes(rec, text))
    return d, 'old log'


def recorded_codes(rec, text):
    ""



    if os.path.exists(rec + '.codes'):
        return {}
    m = re.search(r'^\[codes\] \d+ code\(s\) from (.+?), (\d+) on, applied every field:(.*)$', text, re.M)
    if not m or m.group(2) == '0' or not os.path.exists(m.group(1)):
        return {}
    names = [n.strip() for n in m.group(3).split(';')]
    names = [n for n in names if n and not n.endswith(' (off)')]
    import tempfile
    fd, onf = tempfile.mkstemp(prefix='sentinel_codeson_', suffix='.txt')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(''.join(n + '\n' for n in names))
    return {'CODES_FILE': m.group(1), 'CHEATS_ON': onf}


def summary(log):
    keep = []
    for l in log.splitlines():
        if l.startswith('[replay]') or l.startswith(('[unimpl]', '[hwnote]', '[hang]')) or 'GARBAGE' in l or 'DESYNC' in l \
                or 'DROPPED' in l or l.startswith('[capture]'):
            keep.append(l[:220])
    missing = sorted(set(re.findall(r'not copied yet \(disc offset [0-9a-f]+\): (\S+)', log)))
    return keep, missing


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    if len(a) < 2:
        print(__doc__); return 2
    game, rec = a[0], os.path.abspath(a[1])
    lj = os.path.join(ROOT, 'games', game, 'launch.json')
    if not os.path.exists(lj):
        print(f'replay: no games/{game}/launch.json - port it first (gcport.py port <import>)'); return 1
    if not os.path.exists(rec):
        print(f'replay: {rec} not found (stage it: stageimport.py recording <game folder on the PC> <runN>)'); return 1
    L = json.load(open(lj))
    eng = a[a.index('--engine') + 1] if '--engine' in a and a.index('--engine') + 1 < len(a) else None
    if eng == 'auto':
        eng = recorded_engine(rec)
        print(f'replay: recording made with engine {eng or "(unknown: recorded before NFREC3)"}')
    if eng:
        print(f'replay: building {game} with the runtime of engine {eng} (first time ~3 min) ...')
        try:
            L = engine_launch(game, L, eng, today_code='--today-code' in a)
        except RuntimeError as e:
            print(f'replay: {e}'); return 1
    gone = missing_before(L, rec)
    if gone and '--force' not in a:
        print(f'replay: STOPPED before running - {len(gone)} file(s) the session read are not in the cloud copy of the disc: '
              f'{", ".join(gone[:10])}{" ..." if len(gone) > 10 else ""}\n'
              f'  A replay that reads a missing file gets zeros and diverges or spins (2026-10-15: one ran 20 minutes).\n'
              f'  Stage them: stageimport.py needed <runN_log.txt> <listing.json> --root "<PC import folder>" --have '
              f'{L["args"][2] if len(L["args"]) > 2 else "<cloud import>/files"}   (or --force to replay anyway)')
        return 1
    opt = lambda n: a[a.index(n) + 1] if n in a else None
    out = opt('--out') or f'/tmp/replay_{game}_{os.path.splitext(os.path.basename(rec))[0]}'
    os.makedirs(out, exist_ok=True)
    env = {}
    for i, x in enumerate(a):
        if x == '--env' and i + 1 < len(a) and '=' in a[i + 1]:
            k, v = a[i + 1].split('=', 1); env[k] = v
    if 'REPLAY_TIMEOUT' in env:
        os.environ['REPLAY_TIMEOUT'] = env['REPLAY_TIMEOUT']
    if '--gpu' in a:
        env['GPU'] = '1'
    rs, how = recorded_settings(rec)
    took = {k: v for k, v in rs.items() if k not in env}
    env.update(took)
    if how == 'no log':
        print('replay: NOTE no session log next to the recording - the settings the game ran with (widescreen ...) are '
              'unknown; give them with --env K=V if the replay diverges early')
    elif took or how == 'old log':
        print('replay: the session\'s game settings' + (' (old log: only widescreen is known)' if how == 'old log' else '') + ': '
              + (' '.join(f'{k}={v}' for k, v in sorted(took.items())) or 'none'))
    print(f'replay: {game} <- {rec}' + ('' if os.path.exists(rec + '.efb') else '  (no .efb: recorded before v1.43k)'))
    frames = [int(x) for x in opt('--capture').split(',')] if opt('--capture') else []
    code, log = 0, ''
    if frames:
        for f in frames:
            gxc = os.path.join(out, f'f{f}.gxc')
            e = dict(env, CAPTURE_FRAME=str(f), CAPTURE_FILE=gxc, CAPTURE_EXIT='1')
            c, lg = run_once(L, rec, out, e)
            log += lg
            png = os.path.join(out, f'f{f}.png')
            if os.path.exists(gxc):
                subprocess.run([os.path.join(ROOT, 'build', 'gxreplay'), gxc, png], capture_output=True,
                               env=dict(os.environ, GPU='1'))
                print(f'  frame {f}: {gxc} -> {png if os.path.exists(png) else "(render failed)"}')
            else:
                print(f'  frame {f}: NOT captured (the replay ended or diverged before it?)')
                code = c or 3
    else:
        if opt('--dump'):
            p = opt('--dump').split(':')
            env.update(DUMP_FRAMES=out, DUMP_FROM=p[0], DUMP_EVERY=p[1] if len(p) > 1 else '60', GX_THREAD='0')
            if len(p) > 2 and p[2]:
                env.update(DUMP_LIST=','.join(str(f) for f in range(int(p[0]), int(p[2]) + 1, int(p[1] or 60))), DUMP_EXIT='30')
        code, log = run_once(L, rec, out, env)
    open(os.path.join(out, 'replay_log.txt'), 'w').write(log)
    keep, missing = summary(log)
    for l in keep[:30]:
        print('  ' + l)
    if missing:
        print(f'  {len(missing)} file(s) the replay read are missing here: {", ".join(os.path.basename(m) for m in missing[:8])}'
              f'{" ..." if len(missing) > 8 else ""}  -> stageimport.py needed <run log> <listing> ...')
    pngs = sorted(f for f in os.listdir(out) if f.endswith('.png'))
    print(f'replay: output in {out} ({len(pngs)} png, replay_log.txt)')
    st = re.sub(r'\.rec$', '', rec) + '_shots'
    if os.path.exists(os.path.join(st, 'shots.txt')):
        print(f'replay: this recording has snapshots of the PC screen ({st}): tools/shotcompare.py {game} "{rec}" '
              f'compares them with the replay (marks = moments flagged with F8)')
    end = any('END of recording' in l for l in keep)
    div = any('DIVERGED' in l for l in keep)
    return 0 if end or (frames and not div and code == 0) else 3 if div else (code or 1)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
