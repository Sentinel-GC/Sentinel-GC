#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --append-preflight --hitch --learn --learn-hw --out --secs env: -"""



























import glob
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
sys.path.insert(0, os.path.join(ROOT, 'tools'))


def pad_script(secs):
    steps, end = [], int(secs * 60)
    f = 12 * 60
    k = 0
    while f < min(end, 40 * 60):
        steps += [f'{f}:{"START" if k % 2 == 0 else "A"}', f'{f + 6}:']
        f += 60; k += 1
    while f < end:
        steps += [f'{f}:A', f'{f + 6}:', f'{f + 20}:SU', f'{f + 60}:SR', f'{f + 80}:']
        f += 90
    return ','.join(steps)


CRASH = [(r'\[recomp\] indirect call to unknown address ([0-9a-f]{8})', 'crash: call to untranslated code at {0}'),
         (r'untranslated instruction.*?([0-9a-f]{8})', 'stopped: untranslated instruction at {0}'),
         (r'^\[hang\] (.*)', 'the game stopped: {0}'),
         (r'(OSPanic.*)', '{0}'),
         (r'\[gx\] (DESYNC.*)', 'GX command stream: {0}'),
         (r'\[gx\] GPU ABORT: (.*)', 'GPU reset by the game (TP froze this way, 02 #232): {0}'),
         (r'(Segmentation fault|Access violation|fatal signal.*|\[crash\].*)', 'engine crash: {0}')]


def analyse(err, rc, secs):
    out = {'unimpl': [], 'hwnote': [], 'hwon': [], 'problems': [], 'crash': [], 'files': 0, 'rels': [], 'vi': 0, 'prims': 0, 'gx': [],
           'rc': rc, 'secs': secs}
    for l in err.splitlines():
        m = re.match(r'\[unimpl\] ([^:]+): (.*?)( \(not emulated; reported once\))?$', l)
        if m and m.group(1) not in [u[0] for u in out['unimpl']]:
            out['unimpl'].append((m.group(1), m.group(2)))
        m = re.match(r'\[hwnote\] ([^:]+): (.*?)( \(minor, not emulated; reported once\))?$', l)
        if m and m.group(1) not in [u[0] for u in out['hwnote']]:
            out['hwnote'].append((m.group(1), m.group(2)))
        m = re.match(r'\[hwon\] ([^:]+): (.*?)( \(switched on, not emulated - no effect so far; reported once\))?$', l)
        if m and m.group(1) not in [u[0] for u in out['hwon']]:
            out['hwon'].append((m.group(1), m.group(2)))
        for pat, fmt in CRASH:
            m = re.search(pat, l, re.M)
            if m:
                msg = fmt.format(*m.groups())
                if msg not in out['crash']:
                    out['crash'].append(msg)
        m = re.search(r'\[modules\] REL (\S+) .*linked', l)
        if m and m.group(1) not in out['rels']:
            out['rels'].append(m.group(1))
        m = re.search(r'\[stats\] .*vi_fields=(\d+)', l)
        if m:
            out['vi'] = int(m.group(1))
        m = re.match(r'\[gx\] \d+ bytes, (\d+) primitives', l)
        if m:
            out['prims'] = int(m.group(1))
        if l.startswith('[stats] graphics features used:'):
            out['gx'] = [x.strip() for x in l.split(':', 1)[1].split(';') if x.strip()]
        if l.startswith('[stats] files read'):
            out['files'] = len(re.findall(r'\S+\(\d+\)', l))
        m = re.search(r'\[stats\] ARAM DMAs: (\d+),.*completed late \(> 2x the transfer time\): (\d+)', l)
        if m:
            out.setdefault('late', {})['ARAM DMA'] = int(m.group(2))
            out.setdefault('late_of', {})['ARAM DMA'] = int(m.group(1))
        m = re.search(r'\[stats\] hardware completions late \(> 2x their time after due\): DI (\d+)/(\d+), AI (\d+)/(\d+), '
                      r'EXI (\d+)/(\d+)', l)
        if m:
            v = list(map(int, m.groups()))
            out.setdefault('late', {}).update({'DI': v[0], 'AI': v[2], 'EXI': v[4]})
            out.setdefault('late_of', {}).update({'DI': v[1], 'AI': v[3], 'EXI': v[5]})
        if l.startswith('[stats] hardware polls'):
            out['spin'] = {a: int(n) for a, n in re.findall(r'(cc00[0-9a-f]{4})=(\d+)', l)}




    frames = [int(x) for x in re.findall(r'^\[render\] frames=(\d+)', err, re.M)]
    perf = [(int(a), float(b)) for a, b in re.findall(r'^\[perf\] (\d+) s: ([\d.]+) fps', err, re.M)]
    out['frames'] = frames[-1] if frames else None
    if frames and frames[-1] == 0 and secs >= 20:
        out['crash'].append(f'stopped: the game showed no picture in the whole {secs} s run (0 frames drawn) - stuck before '
                            f'its first picture (an assert / OSPanic that parks its thread prints nothing)')
    elif perf and any(f >= 1 for _, f in perf):
        dead = 0
        for w, f in reversed(perf):
            if f >= 0.5:
                break
            dead += w
        if dead >= 30:
            out['crash'].append(f'stopped: the game showed no new picture for the last {dead} s of the run (it had been '
                                f'drawing) - stuck, waiting forever, or parked by an assert')

    if re.search(r'^\[stats\] sound output: .* MONO the whole run', err, re.M):
        out['problems'].append('sound: MONO the whole run (left == right in every audible buffer - SRAM sound mode? 02 #123)')

    if re.search(r'^\[stats\] sound DMA rate: .* played 1\.5x fast', err, re.M):
        out['problems'].append('sound: the AX mixer\'s 32 kHz sound went out at 48 kHz - plays 1.5x fast and high (AI DMA rate bit)')


    m = re.search(r'^\[render\] HIDDEN: (\d+) of (\d+) draws in frame (\d+)', err, re.M)
    if m:
        out['crash'].append(f'picture: {m.group(1)} of {m.group(2)} draws in frame {m.group(3)} were hidden behind the depth '
                            f'buffer - a black / missing picture (a depth clear at the near plane? 02 #118 #230)')


    m = re.search(r'^\[stats\] controller reads=(\d+), last at VI field (\d+)', err, re.M)


    if m and out['vi'] >= 1800 and int(m.group(2)) < out['vi'] - min(1800, out['vi'] // 2):
        out['crash'].append(f'stopped: the game stopped reading its controller at VI field {m.group(2)} (of {out["vi"]}) - '
                            f'buttons pressed after that are lost (a stuck menu / dialog; 02 #229)')


    nre = len(re.findall(r'^\[main\] the game restarts itself', err, re.M))
    if nre >= 3:
        out['crash'].append(f'stopped: the game restarted itself {nre} times in the run - a restart loop (a program it '
                            f'starts that does not start here? OSExec, 02 #306)')


    m = re.search(r'^\[game\] Unhandled Exception (\d+)', err, re.M)
    if m:
        out['crash'].append(f'stopped: the game\'s OS reports "Unhandled Exception {m.group(1)}" (exception {m.group(1)} reached '
                            f'the OS default handler - a page fault its own handler should take? 02 #434)')



    m = re.search(r'^\[rjit\] run-time translation: (\d+) regions compiled \((\d+) failed, (\d+) dropped after code changes\), '
                  r'(\d+) native runs; ([\d.]+) s compiling \((\d+) words\), (\d+) words re-checked after code changes; ([^(]+?) \(', err, re.M)
    if m:
        out['rjit'] = {'regions': int(m.group(1)), 'failed': int(m.group(2)), 'dropped': int(m.group(3)), 'runs': int(m.group(4)),
                       'compile_s': float(m.group(5)), 'words': int(m.group(6)), 'backend': m.group(8).strip(),
                       'left': [(op, int(n)) for op, n in re.findall(r'^\[rjit\] left to the interpreter: (op \d+(?: xo \d+)?) x (\d+)$', err, re.M)]}
    m = re.search(r'^\[rjit\] verify: (\d+) regions checked against the interpreter, (\d+) differ, (\d+) not checkable', err, re.M)
    if m:
        out.setdefault('rjit', {})['verify'] = {'checked': int(m.group(1)), 'differ': int(m.group(2)), 'skipped': int(m.group(3)),
                                                'first': re.findall(r'^\[rjit\] VERIFY MISMATCH: (.*)$', err, re.M)[:3]}
    m = re.search(r'^\[learn\] (\d+) routine\(s\) ran without a translation \((\d+) calls, (\d+) instructions interpreted\)', err, re.M)
    if m:
        out.setdefault('rjit', {})['learn'] = {'routines': int(m.group(1)), 'calls': int(m.group(2)), 'interp': int(m.group(3))}
    try:
        import bughunt
        for pat, label in bughunt.LOG_PATTERNS:
            if any(re.search(pat, l) for l in err.splitlines()) and label not in out['problems']:
                out['problems'].append(label)
    except Exception:
        pass
    out['ok'] = not out['crash'] and rc in (0, None)
    return out


def text(r):
    first = (f'[RUN] test run: {r["secs"]} s with no window, {r.get("script", "generic controller pattern")} - reached VI field {r["vi"]}, '
             f'{r["prims"]} primitives drawn, {r["files"]} disc files read')
    if r['rels']:
        first += ', modules linked: ' + ', '.join(r['rels'][:8]) + (' ...' if len(r['rels']) > 8 else '')
    L = [first]
    for c in r['crash']:
        L.append(f'[FAIL] run      {c}')
    for k, m in r['unimpl']:
        L.append(f'[WARN] run      uses {k} - not emulated yet: {m}')
    for k, m in r['hwnote']:
        L.append(f'[INFO] run      uses {k} - minor, not emulated: {m}')
    for k, m in r.get('hwon', []):
        if k not in [x for x, _ in r['unimpl'] + r['hwnote']]:
            L.append(f'[INFO] run      switched on {k} - not emulated, not needed yet: {m}')
    for c in r.get('changes', []):
        L.append(f'[WARN] run      changed since the last test run (last Build): {c}')
    for h in r.get('hwnew', [])[:10]:
        L.append(f'[WARN] run      hardware bits Sentinel never reads, not seen in a learned game: {h}')
    if len(r.get('hwnew', [])) > 10:
        L.append(f'[WARN] run      ... {len(r["hwnew"]) - 10} more never-seen unread hardware bits')
    if r.get('gx'):
        L.append('[INFO] run      special graphics features it switched on: ' + '; '.join(r['gx']))
    rj = r.get('rjit') or {}
    if rj.get('regions') or (rj.get('learn') or {}).get('routines'):
        ln = rj.get('learn') or {}
        msg = (f'[INFO] run      code made while it runs: {ln.get("routines", 0)} routine(s) without a translation '
               f'({ln.get("interp", 0)} instructions interpreted)')
        if rj.get('regions'):
            msg += (f'; run-time translation ({rj.get("backend", "?")}): {rj["regions"]} regions, {rj["runs"]} runs, '
                    f'{rj["compile_s"]} s translating, {rj["dropped"]} dropped after the game rewrote its code'
                    + (f', {rj["failed"]} FAILED to translate' if rj.get('failed') else ''))
        L.append(msg + ' - its speed depends on the run-time translator, not the conversion')
        vf = rj.get('verify') or {}
        if vf.get('checked'):
            L.append(f'[{"WARN" if vf.get("differ") else "INFO"}] run      run-time translation checked against the interpreter: '
                     f'{vf["checked"]} regions, {vf["differ"]} differ, {vf["skipped"]} not checkable (hardware / clock / the check run crashed)')
            for x in vf.get('first', []):
                L.append(f'[WARN] run      translation differs: {x[:220]} - RJIT_BACKEND=tcc / RJIT=0 for this game until fixed')
        if rj.get('left'):
            L.append('[INFO] run      instructions the code generator leaves to the interpreter (add these next): '
                     + ', '.join(f'{op} x{n}' for op, n in rj['left'][:8]))
    for p in r['problems']:
        if 'feature the runtime' in p:
            continue
        if not any(p.lower() in c.lower() for c in r['crash']):
            L.append(f'[INFO] run      log problem: {p}')
    if r['rc'] not in (0, None) and not r['crash']:
        L.append(f'[FAIL] run      the game exited with code {r["rc"]} before the {r["secs"]} s were up')
    L.append('run summary: ' + ('OK' if r['ok'] else 'PROBLEM') + f' ({len(r["crash"])} crash/stop, {len(r["unimpl"])} '
             f'not-emulated features, {len(r["hwnote"])} minor)')
    return '\n'.join(L) + '\n'


REC_SECS = 120


def recording(gdir):
    ""



    p = os.environ.get('SCANRUN_REC')
    if not p:
        recs = sorted(glob.glob(os.path.join(gdir, 'recordings', '*.rec')), key=os.path.getmtime)
        p = recs[-1] if recs else None
    if not p or not os.path.exists(p) or os.environ.get('SCANRUN_REC') == '0':
        return None
    try:
        import rec2pad
        sc = rec2pad.script(open(p, 'rb').read(), until=REC_SECS * 60)
    except Exception:
        return None
    if not sc:
        return None
    card = p + '.cardA'
    return f'recording {os.path.basename(p)} (the recorded presses)', sc, card if os.path.exists(card) else None


HITCH_MS = 1500


def run(game, secs=60, hitch=False):
    gdir = libpaths.game_dir(game, os.path.join(ROOT, 'games'))
    L = json.load(open(os.path.join(gdir, 'launch.json')))
    import shutil
    import tempfile
    card = os.path.join(tempfile.mkdtemp(prefix='scanrun_'), 'scanrun_cardA.raw')
    hwpath = os.path.join(os.path.dirname(card), 'hwcov.json')
    rec = recording(gdir) if secs == 60 else None
    script, label = pad_script(secs), 'generic controller pattern'
    if rec:
        label, script, rcard = rec
        secs = REC_SECS
        if rcard:
            shutil.copyfile(rcard, card)
    env = dict(os.environ, NOWINDOW='1', MEMCARD_A=card, NOTRACE='1', NODVDTRACE='1', SDL_VIDEODRIVER='dummy',
               SDL_AUDIODRIVER='dummy', RUN_SECONDS=str(secs), PAD_SCRIPT=script, HWCOV=hwpath,
               RASTER_EVERY='120', RJIT_FALLBACK_STATS='1',
               RJIT_VERIFY='400')

    for k in ('REC', 'REPLAY', 'GPU', 'STALL', 'AUDIO_DUMP', 'SHOTS_DIR', 'PROFILE', 'BENCH', 'NOMEMCARD', 'MEMCARD_B'):
        env.pop(k, None)
    if hitch:
        env.update(GPU='1', GX_DELAY=f'{os.environ.get("HITCH_FRAME", "240")}:{HITCH_MS}')
        env.pop('RASTER_EVERY', None)
        label += f' + a {HITCH_MS} ms GPU stop'
    t0 = time.time()
    try:
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
        p = subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, text=True, errors='replace', timeout=secs * 4 + 120, creationflags=flags)
        err, rc = p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        err = e.stderr.decode(errors='replace') if isinstance(e.stderr, bytes) else (e.stderr or '')
        rc = None
        err += '\n[hang] the test run did not end by itself (RUN_SECONDS) - killed\n'
    r = analyse(err, rc, secs)
    r['wall_s'] = round(time.time() - t0, 1)
    r['script'] = label
    hw_check(r, game, hwpath)
    return r, err


def compare(prev, r):
    ""


    if not prev or not prev.get('vi') or prev.get('script') != r.get('script'):
        return []
    ch = []
    if r.get('crash') and not prev.get('crash'):
        ch.append('it crashed / stopped this time: ' + r['crash'][0][:100])
    pv, v = prev.get('vi') or 0, r.get('vi') or 0
    if pv and v < 0.85 * pv:
        ch.append(f'reached VI field {v} vs {pv} last time (slower or stalled)')
    pp, p = prev.get('prims') or 0, r.get('prims') or 0
    if pp > 1000 and (p < 0.6 * pp or p > 1.7 * pp):
        ch.append(f'drew {p} primitives vs {pp} last time')
    pf, f = prev.get('files') or 0, r.get('files') or 0
    if pf and abs(f - pf) >= 3 and abs(f - pf) > 0.1 * pf:
        ch.append(f'read {f} disc files vs {pf} last time')
    gone = [m for m in prev.get('rels', []) if m not in r.get('rels', [])]
    if gone:
        ch.append('modules no longer linked: ' + ', '.join(gone[:6]))
    new_un = [k for k, _ in r.get('unimpl', []) if k not in [x for x, _ in prev.get('unimpl', [])]]
    if new_un:
        ch.append('newly reports not emulated: ' + ', '.join(new_un[:4]))
    new_pb = [x for x in r.get('problems', []) if x not in prev.get('problems', [])]
    if new_pb:
        ch.append('new log problems: ' + ', '.join(new_pb[:4]))



    ps = prev.get('spin') or {}
    for reg, n in sorted((r.get('spin') or {}).items(), key=lambda x: -x[1]) if 'spin' in prev else []:
        if n >= 10 * ps.get(reg, 0) and n - ps.get(reg, 0) >= 1000000:
            ch.append(f'the game busy-waits on hardware register {reg} far longer: {n} repeated reads vs {ps.get(reg, 0)} '
                      f'last time (a "done" flag the runtime updates too late?)'); break
    pl = prev.get('late') or {}
    for what, n in (r.get('late') or {}).items() if 'late' in prev else []:
        tot = (r.get('late_of') or {}).get(what, 0)
        if what not in pl:
            continue
        lo = {'ARAM DMA': 1000, 'AI': 500}.get(what, 50)
        if n >= lo and n >= 5 * pl.get(what, 0) + lo // 10:
            ch.append(f'{what} completions LATE: {n} of {tot} took more than twice their hardware time vs {pl.get(what, 0)} '
                      f'last time (a "done" flag/interrupt the runtime delivers too late - the game waits for it)')
    gx_p = {x.split(' (')[0] for x in prev.get('gx', [])}
    gx_n = {x.split(' (')[0] for x in r.get('gx', [])}
    if gx_p - gx_n:
        ch.append('graphics features no longer switched on: ' + ', '.join(sorted(gx_p - gx_n)))
    return ch


HWCORPUS = os.path.join(ROOT, 'config', 'hwcov_corpus.json')


def hw_gaps(game, hwpath):
    if not os.path.exists(hwpath) or not os.path.isdir(os.path.join(ROOT, 'runtime')):
        return None
    import hwcov
    return hwcov.gaps(hwpath, game)


def hw_check(r, game, hwpath):
    ""



    try:
        g = hw_gaps(game, hwpath)
    except Exception as e:
        r['hw_error'] = str(e)[:200]; return
    if g is None:
        return
    corpus = json.load(open(HWCORPUS)) if os.path.exists(HWCORPUS) else {}
    seen = corpus.get('gaps', {})
    r['hwgaps'] = [x['line'] for x in g]


    r['hwnew'] = [x['line'] for x in g if (f'{x["unit"]} {x["reg"]:#x}' not in seen) if x['kind'] == 'UNREAD'] + \
                 [x['line'] for x in g if x['kind'] != 'UNREAD' and
                  x['ignored'] & ~int(seen.get(f'{x["unit"]} {x["reg"]:#x}', '0'), 16)]
    r['_hwraw'] = g


def hw_key(line):
    ""
    return line.split(' (')[0]


def learn_hw(game, r):
    corpus = json.load(open(HWCORPUS)) if os.path.exists(HWCORPUS) else {'_doc': 'scanrun --learn-hw: unread hardware '
             'bits the learned games set (harmless for them); the test run reports only bits outside this', 'gaps': {}, 'games': []}
    for x in r.get('_hwraw', []):
        k = f'{x["unit"]} {x["reg"]:#x}'
        corpus['gaps'][k] = f'{int(corpus["gaps"].get(k, "0"), 16) | x["ignored"]:#x}'
    if game not in corpus['games']:
        corpus['games'].append(game)
    json.dump(corpus, open(HWCORPUS, 'w'), indent=1, sort_keys=True)
    return len(r.get('_hwraw', []))


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    game = a[0]
    secs = int(a[a.index('--secs') + 1]) if '--secs' in a else 60
    gdir = libpaths.game_dir(game, os.path.join(ROOT, 'games'))
    out = a[a.index('--out') + 1] if '--out' in a else gdir
    if not os.path.exists(os.path.join(gdir, 'launch.json')):
        print(f'scanrun: no games/{game}/launch.json'); return 2
    if '--hitch' in a:
        r, err = run(game, secs, hitch=True)
        r.pop('_hwraw', None)
        m = re.search(r'GX_DELAY: .*moved (\d+) VI fields', err)
        r['hitch_fields'] = int(m.group(1)) if m else None
        if r['hitch_fields'] is None:
            r['problems'].append('hitch: the GPU stop never happened (no GX thread / too few frames)')
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, 'scanrun_hitch.txt'), 'w').write(text(r))
        open(os.path.join(out, 'scanrun_hitch_log.txt'), 'w', errors='replace').write(err)
        json.dump(r, open(os.path.join(out, 'scanrun_hitch.json'), 'w'), indent=1)
        print(text(r)); return 0
    r, err = run(game, secs)
    if '--learn-hw' in a:
        print(f'scanrun: learned {learn_hw(game, r)} unread hardware register(s) of {game} into config/hwcov_corpus.json')
        r['hwnew'] = []
    r.pop('_hwraw', None)
    try:
        prev = json.load(open(os.path.join(out, 'scanrun.json')))
    except (OSError, ValueError):
        prev = None
    r['changes'] = compare(prev, r)
    if prev and r.get('hwnew'):
        seen = {hw_key(h) for h in prev.get('hwgaps', [])}
        r['hwnew'] = [h for h in r['hwnew'] if hw_key(h) not in seen]
    t = text(r)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'scanrun.txt'), 'w').write(t)
    open(os.path.join(out, 'scanrun_log.txt'), 'w', errors='replace').write(err)
    json.dump(r, open(os.path.join(out, 'scanrun.json'), 'w'), indent=1)
    if '--append-preflight' in a:
        pt, pj = os.path.join(gdir, 'preflight.txt'), os.path.join(gdir, 'preflight.json')
        if os.path.exists(pt):
            body = open(pt).read().split('\n--- test run')[0].rstrip('\n')
            open(pt, 'w').write(body + '\n\n--- test run (tools/scanrun.py: what the running game showed) ---\n' + t)
        if os.path.exists(pj):
            j = json.load(open(pj)); j['test_run'] = r; json.dump(j, open(pj, 'w'), indent=1)
    print(t, end='')
    return 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
