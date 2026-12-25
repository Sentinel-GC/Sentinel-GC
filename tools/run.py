#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --audio --capture --dump-every --dump-from --env --force --list --out --pad --script --secs --sheet --turbo --watch env: -"""



















import gzip
import json
import os
import shutil
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))


def pad_last_field(pad):
    ""

    last, base = 0, 0
    for t in pad.split(','):
        t = t.strip()
        if not t:
            continue
        if t.startswith('@'):
            base = last
            continue
        head = t.split(':')[0]
        try:
            f = int(head.split('-')[1].split('/')[0]) if '-' in head else int(head)
        except ValueError:
            continue
        last = max(last, base + f)
    return last


def main():
    a = sys.argv[1:]
    if not a or a[0].startswith('-'):
        print(__doc__)
        sys.exit(2)
    game = a[0]
    opt = {'turbo': None, 'script': None, 'pad': None, 'secs': None, 'out': None, 'dump-every': None, 'dump-from': None,
           'capture': None, 'watch': None}
    flags, env_extra = set(), {}
    i = 1
    while i < len(a):
        k = a[i][2:]
        if k in ('sheet', 'list', 'audio', 'force'):
            flags.add(k); i += 1
        elif k not in opt and k != 'env':
            sys.exit(f'run: unknown option --{k} (see run.py with no arguments)')
        elif k == 'env':
            kk, vv = a[i + 1].split('=', 1); env_extra[kk] = vv; i += 2
        else:
            opt[k] = a[i + 1]; i += 2
    scripts_path = os.path.join(ROOT, 'config', f'{game}.scripts.json')
    scripts = json.load(open(scripts_path)) if os.path.exists(scripts_path) else {}
    if 'list' in flags:
        for name, sc in scripts.items():
            if not name.startswith('_'):
                print(f'{name:10s} reaches {sc.get("reaches")}')
        return
    pad = opt['pad'] or ''
    reach = 0
    if opt['script']:
        sc = scripts[opt['script']]
        pad = sc['pad']
        reach = max(sc.get('reaches', {}).values() or [0])
    last_field = pad_last_field(pad)
    target = max(reach, last_field, int(opt['capture'] or 0), int(opt['dump-from'] or 0))
    turbo = int(opt['turbo'] or 1)
    secs = int(opt['secs']) if opt['secs'] else int(target / 60 * 1.15 / turbo) + (20 if turbo == 1 else 15)
    out = opt['out'] or f'/tmp/run_{game}_{opt["script"] or "custom"}'
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    env = dict(os.environ, NOTRACE='1', NODVDTRACE='1', **env_extra)
    if 'MEMCARD_A' not in env:
        env.setdefault('NOMEMCARD', '1')
    if pad:
        env['PAD_SCRIPT'] = pad
    if turbo > 1:
        env['TURBO'] = str(turbo)
    if opt['dump-every'] or opt['dump-from']:
        env['DUMP_FRAMES'] = out
        env['DUMP_EVERY'] = opt['dump-every'] or '60'
        if opt['dump-from']:
            env['DUMP_FROM'] = opt['dump-from']
    cap = None
    if opt['capture']:
        cap = os.path.join(out, f'frame_{int(opt["capture"]):05d}.gxc')
        env.update(CAPTURE_FRAME=opt['capture'], CAPTURE_FILE=cap, CAPTURE_EXIT='1')
    if opt['watch']:
        env['MEMWATCH'] = opt['watch']
    if 'audio' in flags:
        env['AUDIO_DUMP'] = os.path.join(out, 'audio.wav')
    launch = os.path.join(ROOT, 'games', game, 'launch.json')
    if os.path.exists(launch):
        L = json.load(open(launch))
        binary, cmd, cwd = L['exe'], [L['exe']] + L.get('args', []), L.get('cwd', ROOT)
    else:
        binary = os.path.join(ROOT, 'build', game, game)
        import gameprofile
        cmd, cwd = [binary, os.path.join(ROOT, gameprofile.load(game)['main_exe_path']), 'vdisc'], ROOT



    real, others = os.path.realpath(binary), []
    for pid in (x for x in os.listdir('/proc') if x.isdigit()):
        try:
            if os.path.realpath(f'/proc/{pid}/exe') == real and int(pid) != os.getpid():
                others.append(pid)
        except OSError:
            pass
    if others and 'force' not in flags:
        sys.exit(f'run: another {game} instance is running (pid {" ".join(others)}); kill it or pass --force')
    print(f'run: {game} script={opt["script"] or "-"} secs={secs} out={out}', flush=True)
    t0 = time.time()
    with open(os.path.join(out, 'log.txt'), 'w') as log:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            p.wait(timeout=secs)
        except subprocess.TimeoutExpired:
            p.send_signal(signal.SIGTERM)
            p.wait()
    dt = time.time() - t0
    lines = open(os.path.join(out, 'log.txt'), errors='replace').read().splitlines()
    keep = ('[pad]', '[gx] DESYNC', '[recomp]', 'not copied yet', '[modules]', '[capture]', '[watch]', '[stats]',
            '[gx] ', '[render]', '[dsp] reset', '[ax]', '[sdl] audio')
    shown, seen = [], set()
    for l in lines:
        if l.startswith(keep):
            key = l[:60] if l.startswith('[recomp] bad') else l
            if key in seen:
                continue
            seen.add(key)
            shown.append(l[:300])
    print('\n'.join(shown[-60:]))
    aborted = p.returncode not in (0, -signal.SIGTERM, 143) and not cap
    print(f'run: {"ABORTED (code %d)" % p.returncode if aborted else "ok"} after {dt:.0f}s; log {out}/log.txt')
    if cap and os.path.exists(cap):
        with open(cap, 'rb') as f, gzip.open(cap + '.gz', 'wb') as g:
            shutil.copyfileobj(f, g)
        os.remove(cap)
        print(f'capture: {cap}.gz  (build/gxreplay {cap}.gz out.png; DRAWLOG=1 for per-draw info)')
    if 'sheet' in flags and env.get('DUMP_FRAMES'):
        import contactsheet
        try:
            files = contactsheet.make_sheet(os.path.join(out, 'sheet.png'), [out])
            print(f'sheet: {out}/sheet.png ({len(files)} frames)')
        except SystemExit as e:
            print(e)
    if 'audio' in flags and os.path.exists(os.path.join(out, 'audio.wav')):
        subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'audiocheck.py'), os.path.join(out, 'audio.wav'),
                        '--step', '5', '--png', os.path.join(out, 'audio.png')])
        print(f'audio: {out}/audio.wav, spectrogram {out}/audio.png (dumping frames stalls the game -> repeated 5 ms '
              'buffers in the wav; judge audio from runs without --dump-*)')
    sys.exit(1 if aborted else 0)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
