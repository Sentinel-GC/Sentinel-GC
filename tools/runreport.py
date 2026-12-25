#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --exe --game --kind --log --prof --rc --secs --status env: -"""

















import json
import os
import threading
import re
import shutil
import subprocess
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
PROG = os.environ.get('SENTINEL_PROGRAM') or os.path.dirname(ROOT)
SUPPORT = os.path.join(PROG, 'support')
GAMES = os.path.join(ROOT, 'games')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libpaths
PY = sys.executable or 'python3'
KEEP = 10


def sh(args):
    r = subprocess.run(args, capture_output=True, text=True, errors='replace')
    return (r.stdout or '') + (r.stderr or '')


def engine_installed():
    try:
        return open(os.path.join(ROOT, 'VERSION'), encoding='utf-8').read().strip()
    except OSError:
        return 'development tree'


def prof_seconds(prof):
    ""
    fps, smp = {}, {}
    for line in open(prof, errors='replace'):
        m = re.match(r'# fps (\d+) (\d+)', line)
        if m:
            fps[int(m.group(1))] = int(m.group(2))
        elif not line.startswith('#'):
            p = line.split()
            if len(p) == 4:
                smp[int(p[2])] = smp.get(int(p[2]), 0) + int(p[3])
    return fps, smp


def metrics(log_text, prof):
    ""
    m = {}
    perf = [float(x) for x in re.findall(r'\[perf\] [\d.]+ s: ([\d.]+) fps', log_text)]
    busy = [x for x in perf if x < 58]
    if perf:
        m['perf_lines'] = len(perf)
    if busy:
        m['busy_fps_avg'] = round(sum(busy) / len(busy), 1)
        m['busy_fps_min'] = round(min(busy), 1)
    glc = [float(x) for x in re.findall(r'\| GL calls ([\d.]+) per frame', log_text)]
    if glc:
        m['gl_calls_per_frame_max'] = round(max(glc))
        m['gl_calls_per_frame_avg'] = round(sum(glc) / len(glc))
    und = sum(int(x) for x in re.findall(r'\| audio underruns (\d+)', log_text))
    m['audio_underruns'] = und
    rep = (re.search(r'same sound twice in a row \(repeats = crackle\): (\d+)', log_text)
           or re.search(r'started without new sound \(repeats = crackle\): (\d+)', log_text))
    if rep:
        m['audio_repeats'] = int(rep.group(1))
    if prof and os.path.exists(prof):
        fps, _ = prof_seconds(prof)
        secs = sorted(s for s in fps if fps[s] > 0)
        if len(secs) >= 5:
            best = min(range(len(secs) - 4), key=lambda i: sum(fps[secs[j]] for j in range(i, i + 5)))
            w = secs[best:best + 5]
            m['slowest_5s_fps'] = round(sum(fps[s] for s in w) / 5, 1)
            m['slowest_5s_at'] = w[0]
            low = [fps[s] for s in secs if fps[s] < 58]
            if low:
                m['slow_seconds'] = len(low)
    return m


PHASE_SHORT = ['game', 'gx', 'vtx', 'texdec', 'gldraw', 'gltex', 'readback', 'copy', 'present', 'audio', 'idle', 'gxwait']
IDLE = 10


def speed_metrics(prof, log_text):
    ""

    m = {}
    per, pgx, fps, elapsed, total, ticks, cpu_ms = {}, {}, {}, None, 0, None, None
    for line in open(prof, errors='replace'):
        if line.startswith('#'):
            mf = re.match(r'# fps (\d+) (\d+)', line)
            if mf:
                fps[int(mf.group(1))] = int(mf.group(2))
            me = re.match(r'# elapsed_ms ([\d.]+)', line)
            if me:
                elapsed = float(me.group(1))
            mt = re.match(r'# ticks (\d+)', line)
            if mt:
                ticks = int(mt.group(1))
            mc = re.match(r'# cpu_ms ([\d.]+)', line)
            if mc:
                cpu_ms = float(mc.group(1))
            continue
        p = line.split()
        if len(p) == 4:
            ph, sec, n = int(p[1]), int(p[2]), int(p[3])
            if 64 <= ph < 128:
                continue
            tgt = pgx if ph >= 128 else per
            tgt.setdefault(sec, [0] * len(PHASE_SHORT))[min(ph & 63, len(PHASE_SHORT) - 1)] += n
            total += n
    m['replay_end'] = 1 if '[replay] END' in log_text else 0
    if not total:
        return m
    clock = 'wall' if re.search(r'clock wall', open(prof, errors='replace').readline()) else 'cpu'
    ms = (elapsed / ticks if elapsed and ticks else cpu_ms / total if cpu_ms else
          elapsed / total if elapsed else 1.0)
    secs = [x for x in sorted(per) if fps.get(x, 0) > 0]
    frames = sum(fps[x] for x in secs)
    if not frames:
        return m


    work = lambda xs: sum(sum(v for i, v in enumerate(per.get(x, [0] * len(PHASE_SHORT))) if i != IDLE) for x in xs) * ms
    m['work_ms_per_frame'] = round(work(secs) / frames, 2)
    allf = sum(fps.values())
    if elapsed and allf:
        m['wall_ms_per_frame'] = round(elapsed / allf, 2)
    for i, nm in enumerate(PHASE_SHORT):
        if i == IDLE:
            continue
        v = sum(per.get(x, [0] * len(PHASE_SHORT))[i] for x in secs) * ms / frames
        if v >= 0.05:
            m[f'ms_{nm}'] = round(v, 2)
        g = sum(pgx.get(x, [0] * len(PHASE_SHORT))[i] for x in secs) * ms / frames
        if g >= 0.05:
            m[f'gxthread_ms_{nm}'] = round(g, 2)
    waits = [float(x) for x in re.findall(r'\| GX thread: game waited ([\d.]+) ms per frame', log_text)]
    if waits:
        m['gx_wait_ms_per_frame_perf'] = round(sum(waits) / len(waits), 2)
    if pgx:
        m['gxthread_busy_ms_per_frame'] = round(sum(sum(v for i, v in enumerate(pgx.get(x, [0] * len(PHASE_SHORT))) if i != IDLE)
                                                    for x in secs) * ms / frames, 2)
    heavy = [x for x in secs if fps[x] < 58]
    if heavy:
        m['slow_scenes_work_ms_per_frame'] = round(work(heavy) / sum(fps[x] for x in heavy), 2)
    if len(secs) >= 5:
        b = min(range(len(secs) - 4), key=lambda i: sum(fps[secs[j]] for j in range(i, i + 5)))
        w = secs[b:b + 5]
        m['slowest_5s_work_ms_per_frame'] = round(work(w) / sum(fps[x] for x in w), 2)
        m['slowest_5s_at'] = w[0]
    m['frames'] = frames
    return m


def compare(cur, prev):
    out = []
    speed = 'work_ms_per_frame' in cur
    for k, label, better in (('busy_fps_avg', 'average fps in slow scenes', 1), ('busy_fps_min', 'lowest 10-s fps', 1),
                             ('slowest_5s_fps', 'slowest 5 seconds fps', 1), ('audio_underruns', 'audio underruns', -1),
                             ('audio_repeats', 'audio repeats (crackle)', -1),
                             ('slow_seconds', 'seconds below 58 fps', -1),
                             ('gl_calls_per_frame_avg', 'graphics-driver calls/frame', -1)):
        if k in cur and k in prev and not speed:
            d = cur[k] - prev[k]
            verdict = 'same' if abs(d) < 0.5 else ('BETTER' if d * better > 0 else 'WORSE')
            out.append(f'  {label:28s} {prev[k]:>7} -> {cur[k]:>7}  ({d:+.1f}) {verdict}')

    keys = [('wall_ms_per_frame', 'wall clock per frame (ms)'), ('work_ms_per_frame', 'work per frame (ms)'), ('slow_scenes_work_ms_per_frame', 'slow scenes (ms/frame)'),
            ('slowest_5s_work_ms_per_frame', 'slowest 5 s (ms/frame)')] + \
           [(f'ms_{p}', f'  {p} (ms/frame)') for i, p in enumerate(PHASE_SHORT) if i != IDLE] + \
           [('gxthread_busy_ms_per_frame', 'GX thread busy (ms/frame)')]
    for k, label in keys:
        if k in cur and k in prev and prev[k]:
            d = cur[k] - prev[k]
            rel = d / prev[k]

            small = k.startswith('ms_')
            noise = abs(rel) < (0.10 if small else 0.05) or (small and abs(d) < 0.15)
            verdict = 'same (within noise)' if noise else ('FASTER' if d < 0 else 'SLOWER')
            out.append(f'  {label:28s} {prev[k]:>7} -> {cur[k]:>7}  ({100 * rel:+.0f} %) {verdict}')
    return out


def crash_function(exe, pc, base):
    ""
    if not exe:
        return f'host {pc:x}'
    try:
        sys.path.insert(0, TOOLS)
        import bisect
        import profreport
        syms = profreport.load_syms(exe)
        addrs = [a_ for a_, _ in syms]
        rel = pc - base + (0x140000000 if addrs and addrs[-1] >= 0x140000000 else 0)
        i = bisect.bisect_right(addrs, rel) - 1
        if i >= 0 and rel - addrs[i] < 0x100000:
            return f'{syms[i][1]} +0x{rel - addrs[i]:x}'
        return f'host {pc:x} (outside the exe: driver / system library)'
    except Exception as e:
        return f'host {pc:x} ({e})'


def write_status():
    os.makedirs(SUPPORT, exist_ok=True)
    L = [f'Sentinel status, {time.strftime("%Y-%m-%d %H:%M:%S")}', f'program folder: {PROG}',
         f'installed engine: {engine_installed()}']
    z = os.path.join(PROG, 'engine.zip')
    stamp = os.path.join(ROOT, 'engine_zip.stamp')
    if os.path.exists(z):
        zt = time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(z)))
        st = open(stamp, errors='replace').read().strip() if os.path.exists(stamp) else '(none)'
        L.append(f'engine.zip: {os.path.getsize(z)} bytes, {zt}; last unpacked stamp: {st}')
    L.append(f'python {sys.version.split()[0]}; toolchain: '
             + ('llvm-mingw ok' if os.path.isdir(os.path.join(ROOT, 'toolchain', 'llvm-mingw')) else 'llvm-mingw MISSING'))
    L.append('')
    L.append('games:')
    cur = engine_installed()
    for g, _gd in libpaths.all_games(GAMES):
        p = os.path.join(_gd, 'game.json')
        if not os.path.exists(p):
            continue
        try:
            j = json.load(open(p, encoding='utf-8'))
        except ValueError:
            continue
        eng = j.get('engine', '(unknown - built before v1.32)')
        stale = '' if eng == cur else '   <- STALE: rebuild to get the current engine'
        exe = j.get('exe', '')
        L.append(f'  {g:20s} {j.get("id")} built {j.get("built")} with {eng}{stale}')
        L.append(f'  {"":20s} exe {"present" if os.path.exists(exe) else "MISSING"}{" + .syms" if os.path.exists(exe + ".syms") else ""}')
    legacy = os.path.join(PROG, 'nightfire.exe')
    if os.path.exists(legacy):
        L.append(f'  nightfire (legacy)   nightfire.exe {time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(legacy)))}'
                 + (' + .syms' if os.path.exists(legacy + '.syms') else ' (no .syms: profiles unreadable)'))
    imp = os.path.join(PROG, 'import')
    if os.path.isdir(imp):
        L.append('')
        L.append('imported discs: ' + ', '.join(sorted(os.listdir(imp))))
    runs = os.path.join(SUPPORT, 'runs')
    if os.path.isdir(runs):
        L.append('')
        L.append('recent runs (support\\runs):')
        for d in sorted(os.listdir(runs))[-KEEP:]:
            s = os.path.join(runs, d, 'summary.json')
            if os.path.exists(s):
                j = json.load(open(s))
                L.append(f'  {d}: exit {j.get("rc")}, {j.get("secs", 0):.0f} s, ' +
                         ', '.join(f'{k} {v}' for k, v in j.get('metrics', {}).items()))
    try:
        import doctor
        L.append('')
        L += doctor.text(doctor.summary(PROG, ROOT))
    except Exception as e:
        L.append(f'doctor: {e}')
    log = os.path.join(PROG, 'sentinel_log.txt')
    if os.path.exists(log):
        L.append('')
        L.append('sentinel_log.txt (last 15 lines):')
        L += ['  ' + x for x in open(log, errors='replace').read().splitlines()[-15:]]


    tmp = os.path.join(SUPPORT, f'status.txt.{os.getpid()}.{threading.get_ident()}.tmp')
    open(tmp, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    os.replace(tmp, os.path.join(SUPPORT, 'status.txt'))


def _stale_line(built, inst):
    rb, ri = re.search(r'rt:([0-9a-f]{7})', built), re.search(r'rt:([0-9a-f]{7})', inst)
    same = (rb.group(1) == ri.group(1)) if rb and ri else built == inst
    return f'installed engine: {inst}' + ('' if same else '   <- DIFFERENT: the game was not rebuilt after the last update')


def marks_lines(text):
    ""

    out = []
    marks = re.findall(r'^\[mark\] (\d+) at VI field (\d+) \((\d+:\d\d) into the run\)( - (looks wrong|sounds wrong|fix this texture|slowdown|something happened))?', text, re.M)


    auto = set(re.findall(r'^\[mark\] (\d+): AUTOMATIC', text, re.M))
    own = [m for m in marks if m[0] not in auto]
    mine = [m for m in marks if m[0] in auto]
    if marks:
        lab = lambda L: ', '.join(f'#{n} at {t} (VI field {f}){" " + k.upper() if k else ""}' for n, f, t, _, k in L[:20]) + (' ...' if len(L) > 20 else '')
        if own:
            out.append(f'THE PLAYER MARKED {len(own)} moment(s) (F8 / Back = looks wrong, F9 = sounds wrong, Ctrl+F8 / Back+Up = slowdown, '
                       f'Ctrl+F9 / Back+Right = something happened): ' + lab(own))
        else:
            out.append('the player marked nothing (no F8 / F9 / Back presses)')
        if mine:
            out.append(f'SENTINEL MARKED {len(mine)} moment(s) by itself (AUTOMATIC: slowdown / freeze / sound crackle, at most one '
                       f'per 20 s - not the player\'s presses): ' + lab(mine))

        pcs = re.findall(r'^\[mark\] (\d+): your PC\'s sound output .*?-> (.+?\.wav)', text, re.M)
        if pcs:
            out.append(f'  PC sound saved at {len(pcs)} mark(s): ' + ', '.join(re.split(r'[\\\\/]', p)[-1] for _, p in pcs[:8]))
    sd = re.search(r'^\[shot\] snapshots on: (.+?) every \d+ VI fields', text, re.M)
    if sd:
        txt = os.path.join(sd.group(1), 'shots.txt')
        n = sum(1 for x in open(txt, errors='replace') if x[:1].isdigit()) if os.path.exists(txt) else 0
        out.append(f'snapshots: {n} picture(s) in {sd.group(1)} (the developer: stageimport.py recording, then stageimport.py shots '
                   f'+ shotcompare.py)')
    return out


def scan_events(pf_lines, text, rc=0):
    ""


    ev = []
    for kind, key in re.findall(r'^\[(unimpl|hwnote)\] ([^:]+):', text, re.M):
        if not any(e['what'] == key for e in ev):
            ev.append({'kind': 'feature' if kind == 'unimpl' else 'minor', 'what': key,
                       'predicted': any(f'uses {key} ' in l for l in pf_lines)})
    for a in re.findall(r'unknown address ([0-9a-f]{8})|untranslated instruction[^\n]*?([0-9a-f]{8})', text):
        a = a[0] or a[1]
        if not any(e['what'] == a for e in ev):
            ev.append({'kind': 'crash', 'what': a, 'predicted': any(a in l for l in pf_lines if l.startswith(('[FAIL]', '[WARN]')))})
    if rc not in (0, None, '0') and not any(e['kind'] == 'crash' for e in ev):
        ev.append({'kind': 'crash', 'what': f'exit code {rc} (no address)', 'predicted': False})
    return ev


def scorecard_add(game, built, ev):
    ""
    try:
        with open(os.path.join(SUPPORT, 'scan_scorecard.jsonl'), 'a') as f:
            f.write(json.dumps({'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'game': game, 'engine': built, 'events': ev}) + '\n')
    except OSError:
        pass


def preflight_lines(exe, text, rc=0, game=None, built=''):
    ""

    pf = os.path.join(os.path.dirname(exe), 'preflight.txt') if exe else ''
    if not pf or not os.path.exists(pf):
        return []
    lines = open(pf, errors='replace').read().splitlines()
    summ = next((l for l in lines if l.startswith('summary:')), '')
    out = [f'pre-flight scan of this build: {summ[9:]}  ({pf})']
    out += ['  ' + l[:220] for l in lines if l.startswith(('[FAIL]', '[NEW]'))][:8]
    rs = next((l for l in lines if l.startswith('run summary:')), '')
    if rs:
        out.append('  pre-flight test run: ' + rs[13:])
        out += ['  ' + l[:220] for l in lines if l.startswith(('[FAIL] run', '[WARN] run'))][:6]
    ev = scan_events(lines, text, rc)
    for e in ev:
        if e['kind'] == 'crash':
            out.append(f'  crash {e["what"]}: ' + ('PREDICTED by the pre-flight scan (see above)' if e['predicted'] else
                                                   'not predicted by the pre-flight scan -> add a rule for this class (notes 02)'))
    if ev:
        hit = sum(e['predicted'] for e in ev)
        miss = [e['what'] for e in ev if not e['predicted']]
        out.append(f'  scan foresaw {hit} of {len(ev)} things this run showed' + (f' (not foreseen: {", ".join(miss[:5])})' if miss else ''))
    if game:
        scorecard_add(game, built, ev)
    return out


def report(game, log, prof=None, exe=None, rc=0, secs=0.0, kind='play', recording=None):
    os.makedirs(os.path.join(SUPPORT, 'runs'), exist_ok=True)
    ts = time.strftime('%Y%m%d_%H%M%S')
    rd = os.path.join(SUPPORT, 'runs', f'{ts}_{game}')
    k = 2
    while os.path.exists(rd):
        rd = os.path.join(SUPPORT, 'runs', f'{ts}{chr(96 + k)}_{game}'); k += 1
    os.makedirs(rd, exist_ok=True)
    text = open(log, errors='replace').read() if os.path.exists(log) else ''
    L = [f'=== Sentinel run report: {game} ({kind}), {time.strftime("%Y-%m-%d %H:%M:%S")} ===']
    m = re.search(r'\[sys\] engine: (.*)', text)
    built = m.group(1).strip() if m else '(no "[sys] engine:" line: built before v1.32)'
    inst = engine_installed()
    L.append(f'exe built with: {built}')


    L.append(_stale_line(built, inst))
    L.append(f'exit code {rc}' + (' (normal)' if rc == 0 else '  <- CRASH / ABORT') + f', ran {secs:.0f} s')
    try:
        import sentinel_settings as _ss
        _gd = libpaths.game_dir(game, GAMES) or os.path.join(GAMES, game)
        _ge = json.load(open(os.path.join(_gd, 'env.json'), encoding='utf-8')) if os.path.exists(os.path.join(_gd, 'env.json')) else {}
        _rec = _ss.recommended(_gd)
        _u = _ss.unusual_text(_ss.effective(_ss.load_all(GAMES), _ge, _rec), _rec)
        L.append(f'settings not at the default: {_u}' if _u else 'settings not at the default: none (speed / TEST settings all default)')
    except (OSError, ValueError, ImportError):
        pass
    cm = re.search(r'\[crash\] (.*?) \(code ([0-9a-f]+)\) at host ([0-9a-f]+) base ([0-9a-f]+)', text)
    if cm:
        where = crash_function(exe, int(cm.group(3), 16), int(cm.group(4), 16))
        L.append(f'CRASH: {cm.group(1)} in {where}  (code {cm.group(2)}; runtime/main.c crash handler)')
    L += marks_lines(text)

    if re.search(r'^\[render\] widescreen 16:9 on', text, re.M):
        L.append('Widescreen: on (16:9)')
    hd = re.findall(r'^\[hdtex\] .*$', text, re.M)
    if hd:
        L += ['HD textures: ' + x[8:] for x in hd[-2:]]

    for pat, lab in ((r'^\[gl\] per-effect shaders: (.*)$', 'Per-effect shaders: '), (r'^\[gl\] shader cache: (.*)$', 'Shader cache: '),
                     (r'^\[render\] non-blocking screen reads: (.*)$', 'Non-blocking screen reads: ')):
        m = re.findall(pat, text, re.M)
        if m:
            L.append(lab + m[-1])
    if re.search(r'^\[gl\] per-effect shaders off', text, re.M):
        L.append('Per-effect shaders: OFF (SPECSHADERS=0)')
    L += preflight_lines(exe, text, rc, game, built)
    if rc != 0:
        L.append('')
        L.append('--- crash lines ---')
        L += ['  ' + x for x in text.splitlines() if re.search(r'\[crash\]|abort|unknown address|untranslated|fell through|trap|FAILED|assert', x)][:20]
        L.append('--- last 40 log lines ---')
        L += ['  ' + x for x in text.splitlines()[-40:]]
    hwl = [x for x in text.splitlines() if re.match(r'\[(unimpl|hwnote|hwon)\] ', x)]
    if hwl:
        L.append('')
        L.append('--- hardware Sentinel does not emulate (unimpl = matters now, hwnote = minor, hwon = switched on, no effect yet) ---')
        L += ['  ' + x for x in hwl[:30]]
    L.append('')
    L.append('--- log summary (pclog) ---')
    L.append(sh([PY, os.path.join(TOOLS, 'pclog.py'), log]).rstrip())


    mc = re.search(r'^\[card\] slot A: (?:new formatted card )?(.+?\.raw)\b', text, re.M)
    if mc and os.path.exists(mc.group(1)):
        L.append('')
        L.append('--- memory card after the run (cardtool) ---')
        try:
            import cardtool
            L += ['  ' + x for x in cardtool.listing(mc.group(1))]
        except Exception as e:
            L.append(f'  (could not read the card: {e})')
    cur = metrics(text, prof)
    if kind == 'speedtest' and prof and os.path.exists(prof):
        cur.update(speed_metrics(prof, text))
        L.append(f'SPEED TEST (replay of {recording}): engine work {cur.get("work_ms_per_frame", "?")} ms per frame, slow scenes '
                 f'{cur.get("slow_scenes_work_ms_per_frame", "?")} ms, slowest 5 s {cur.get("slowest_5s_work_ms_per_frame", "?")} ms; '
                 f'replay {"reached the END" if cur.get("replay_end") else "did NOT reach the end (diverged or stopped)"}')
        L.append('  per phase (ms/frame): ' + ', '.join(f'{k[3:]} {v}' for k, v in cur.items() if k.startswith('ms_')))
    if prof and os.path.exists(prof):
        binary = exe or ''
        pr = [PY, os.path.join(TOOLS, 'profreport.py'), prof, '--bin', binary, '--game', game, '--top', '20']
        L.append('')
        L.append('--- profile: whole run ---')
        L.append(sh(pr).rstrip())
        L.append('')
        L.append('--- profile: slowest game seconds ---')
        L.append(sh(pr + ['--worst', '8']).rstrip())
        if 'slowest_5s_at' in cur:
            a = cur['slowest_5s_at']
            L.append('')
            L.append(f'--- profile: slowest 5-second window (game seconds {a}-{a + 4}, {cur["slowest_5s_fps"]} fps) ---')
            L.append(sh(pr + ['--from', str(a), '--to', str(a + 4)]).rstrip())
    else:
        L.append('')
        L.append('(no profile for this run)')
    try:
        import playcoverage
        cr = playcoverage.analyse(game, [log] if os.path.exists(log) else [], update=True)
        L.append('')
        L.append('--- play coverage (every session so far) ---')
        L += ['  ' + x for x in playcoverage.text(cr, 8)]
    except Exception as x:
        L.append(f'(play coverage skipped: {type(x).__name__})')

    prev, skipped = None, None
    for d in sorted(os.listdir(os.path.join(SUPPORT, 'runs')), reverse=True):
        s = os.path.join(SUPPORT, 'runs', d, 'summary.json')
        if d != os.path.basename(rd) and d.endswith('_' + game) and os.path.exists(s):
            cand = json.load(open(s))
            if (kind == 'speedtest') != (cand.get('kind') == 'speedtest'):
                continue
            if kind == 'speedtest' and cand.get('recording') != recording:
                continue
            ps = cand.get('secs') or 0
            if kind != 'speedtest' and secs and ps and not (0.5 <= ps / secs <= 2):
                skipped = skipped or cand
                continue
            prev = cand
            break
    L.append('')
    L.append('--- compared with the previous run ---')
    if prev:
        L.append(f'  previous: {prev.get("time")} (built with {prev.get("built")})')
        L += compare(cur, prev.get('metrics', {})) or ['  (no comparable numbers)']
    elif skipped:
        L.append(f'  (no earlier run of similar length - the previous one ran {skipped.get("secs", 0):.0f} s vs {secs:.0f} s now; '
                 f'not compared)')
    else:
        L.append('  (first recorded run of this game)')
    L.append('')
    L.append(f'raw files: {rd}')
    out = '\n'.join(L) + '\n'
    try:
        import addrnames
        out = addrnames.annotate(out, addrnames.load(game))
    except Exception:
        pass

    for p in (log, prof):
        if p and os.path.exists(p):
            shutil.copy2(p, os.path.join(rd, os.path.basename(p)))
    if exe and os.path.exists(exe + '.syms'):
        shutil.copy2(exe + '.syms', os.path.join(rd, os.path.basename(exe) + '.syms'))
    open(os.path.join(rd, 'report.txt'), 'w', encoding='utf-8').write(out)
    json.dump({'game': game, 'time': ts, 'rc': rc, 'secs': secs, 'built': built, 'kind': kind, 'metrics': cur, 'recording': recording},
              open(os.path.join(rd, 'summary.json'), 'w'), indent=1)
    open(os.path.join(SUPPORT, 'last_run.txt'), 'w', encoding='utf-8').write(out)
    runs = sorted(os.listdir(os.path.join(SUPPORT, 'runs')))
    for d in runs[:-KEEP]:
        shutil.rmtree(os.path.join(SUPPORT, 'runs', d), ignore_errors=True)
    write_status()
    return out


def main():
    a = sys.argv[1:]
    if '--status' in a:
        write_status(); print(os.path.join(SUPPORT, 'status.txt')); return
    if '--game' not in a or '--log' not in a:
        print(__doc__); sys.exit(2)
    opt = lambda n, d=None: a[a.index(n) + 1] if n in a else d
    if not os.path.exists(opt('--log') or ''):
        sys.stderr.write(f"runreport.py: error: No such file or directory: {opt('--log')}\n"); return 1
    report(opt('--game'), opt('--log'), opt('--prof'), opt('--exe'), int(opt('--rc', '0')), float(opt('--secs', '0')),
           opt('--kind', 'play'))
    print(f'run report: {os.path.join(SUPPORT, "last_run.txt")}')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    clierr.run(main)
