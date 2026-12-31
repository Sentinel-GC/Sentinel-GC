#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --all --game --list --out --quick --replay --san --scene env: -"""



























import json
import os
import re
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import gameprofile


LOG_PATTERNS = [
    (r'\[window\] maximise left to Windows', 'TITLE STRIP MAXIMISE (v2.01t, 02 #544): SDL gave no screen area for the window\'s monitor, so the maximise button asked Windows instead - on the PC that did nothing for the borderless window (check the monitor setup)'),
    (r'\[vk\] this graphics device offers no pixel logic operations', 'LOGIC OPERATIONS (v2.01o, 02 #492): this Vulkan device cannot do them - shadow / darkening passes of some games (Kirby Air Ride, Dave Mirra, Bloody Roar, Twilight Princess, The Two Towers) come out as plain copies; use the OpenGL renderer for those games'),
    (r'\[clip\] sound kept in step: [\d.]+ s of silence', 'CLIP SOUND (v2.01n, clipsync.c, 02 #484): while this clip was made the game handed over less sound than game time - silence was put where the sound was missing and the rest played very slightly slower, so the sound stays with the picture (information, not an error; several seconds of silence = the game made no sound for that long, e.g. a load)'),
    (r'\[sj\] too many waiting commands, one dropped', 'OWN SOUND ENGINE (v2.01L, Zelda family, sj_mix.c): the game sent more sound commands than the queue holds - one was dropped (sound may be missing)'),
    (r'\[sj\] unknown sound command [0-9a-f]+', 'OWN SOUND ENGINE (v2.01L, sj_mix.c): a sound command the engine does not know - tell the developer which game'),
    (r'\[sj\] unknown sound source \d+: silence', 'OWN SOUND ENGINE (v2.01L, sj_mix.c): a kind of sound source the engine does not know - that voice is silent'),
    (r'\[sx\] unknown sound command [0-9a-f]+, list stopped', 'OWN SOUND ENGINE (v2.01L, common mixer, sx_ax.c): an unknown command ended the sound command list for that frame'),
    (r'\[clip\] NOT YOUR PLAY from VI field \d+ on: the replay left its recording.*', 'CLIP FROM A REPLAY THAT LEFT ITS RECORDING (v2.01L, 02 #478): the clip-making replay diverged - the clip ends there; look why the session does not replay (a session begun mid-run? quietstarttest)'),
    (r'\[clip\] FAILED .*: no picture reached the clip by VI field \d+.*', 'CLIP WITHOUT PICTURES (v2.00u, 02 #440): the hidden replay drew nothing to record (no GPU / software picture off) - stopped 10 s past the clip\'s end'),
    (r'\[replay\] chain: .* \(or its \.state\) is missing - the replay ends with segment .*', 'CHAINED REPLAY (v2.00u REPLAY_CHAIN): the next recording part (or its state) is gone - the replay / clip ends at that part'),
    (r'\[stats\] audio clock: [\d.]+ s of sound time dropped after late buffers \((?:[1-9]\d*(?:\.\d+)?|0\.[1-9]\d*)? ?%.*', 'AUDIO CLOCK (v2.00o, 02 #418): sound time dropped after late buffers - the game made less sound than it plays (run-dry gaps; AUDIO_CATCHUP=1 keeps the pace)'),
    (r'\[picture\] (live: the shrink failed|Auto while playing: no small image).*', 'LIVE AUTO (v2.00h PIC_AUTO=live): the picture could not be shrunk for measuring (GL error / no small Vulkan image) - Auto while playing does nothing; report the renderer and card'),
    (r'\[ramdump\] (cannot write|writing \S+ failed|cannot read RAMDUMP).*', 'MEMORY SNAPSHOTS (RAMDUMP, value finder v1.99i) stopped: a file could not be written (disk full?) or the setting was unreadable'),
    (r'\[ctx\] guest stack \d+ started again: parked stack fiber \d+ dropped.*', 'GUEST STACK FIBERS: a stack restarted, its parked fiber dropped (v1.90 Mega Man X; normal - report if it repeats every frame)'),
    (r'\[stats\] guest stack fibers: .*dropped.*', 'GUEST STACK FIBERS stats at exit (v1.90): started / recycled / dropped / switches'),
    (r'\[rjit\] could not compile.*', 'RUN-TIME TRANSLATION: TinyCC refused a batch of regions - the interpreter runs them (v1.89; slower, same result: report it)'),
    (r'\[rjit\] run-time translation: \d+ regions compiled \((?!0 failed)\d+ failed.*', 'RUN-TIME TRANSLATION: some regions failed to compile (v1.89; the interpreter ran them)'),
    (r'\[vk\] (clear |copy |)shader error.*', 'VULKAN: a renderer shader did not compile (v1.77; the game stops)'),
    (r'\[vk\] effect shader failed.*', 'VULKAN: a per-effect shader failed - the ubershader draws it (v1.77; slower, same picture)'),
    (r'\[vk\] RESULT no Vulkan.*', 'VULKAN check (VKPROBE=1): no usable Vulkan on this PC (v1.77)'),
    (r'\[vk\] .*(fail|missing|lost|refused|error|too many|not found|no Vulkan|cannot).*', 'VULKAN: the renderer could not start or lost the device (v1.77; a window falls back to OpenGL, a running game stops)'),
    (r'\[vk\] \d+ frames; draws: .*\((\d+) failed\).*', 'VULKAN stats at exit: effect shaders that failed (v1.77)'),
    (r'\[stats\] WARNING: window events read on another thread.*', 'WINDOW EVENTS read off the window\'s thread (v1.98b, 02 #343: two threads pumping SDL events = the player\'s Prime crash)'),
    (r'\[gl\] submit thread: BUG.*', 'GL SUBMIT THREAD counts as the window\'s thread (v1.98b, 02 #343)'),
    (r'ERROR: AddressSanitizer: \S+', 'memory error (ASan)'),
    (r'runtime error: .*', 'undefined behaviour (UBSan)'),
    (r'\[gx\] DESYNC: .*', 'GX command stream desync'),
    (r'\[replay\] \S+ was recorded from a save state, but \S+ is missing.*', 'a STATE-REPLAY recording without its .state file (v1.75h)'),
    (r'\[render\] GPU copy at \S+ \(\S+\): the game wrote other data there since.*', 'a stale GPU copy dropped instead of written into RAM (v1.75g, 02 #283; info - the fix working)'),
    (r'\[state\] (a failed thread rebuild was woken|a rebuilt thread was woken|the loader was woken|no running thread|no restart point).*', 'save state: a rebuilt thread woken the wrong way (v1.71, notes 31)'),
    (r'\[state\] (could not load|resume: ).*', 'save state: a load that did not fit this build (fell back to the undo state / a restart)'),
    (r'\[gx\] DESYNC total: .*', 'GX command stream desyncs in this run (count; the first 3 are shown)'),
    (r'\[gx\] FIFO OVERRUN: .*', 'the game overwrote GPU commands the GP had not read yet (FIFO watermarks, 02 #240)'),
    (r'\[gx\] GPU ABORT: .*', 'the game reset the GPU (GXAbortFrame, its GPU-hang watchdog) - the GX thread was too slow; Twilight Princess froze this way (02 #232)'),
    (r'\[render\] HIDDEN: .*', 'every draw of a frame hidden behind the depth buffer - black picture (02 #118 #230)'),
    (r'\[filter\] the .* filter could not be built.*', 'picture filter shader failed on this PC (shown unfiltered; v1.52)'),
    (r'\[hdtex\] .*(missing|damaged|no converted pack).*', 'HD textures: converted pack missing or damaged (v1.45)'),
    (r'\[gl\] per-effect shader failed.*', 'per-effect shader did not compile on this driver - the ubershader drew it (v1.46, render_spec.inc)'),
    (r'\[gl\] shader thread: could not take its context.*', 'shader compile thread had no GL context - shaders compiled in place (v1.46)'),
    (r'\[recomp\] indirect call to unknown address .*', 'translator: call to unknown address'),
    (r'\[modules\] executable missing from this build: .*', 'the game loaded a program that is not in this build - recompile it as a module (02 #239)'),
    (r'\[recomp\] bad .*', 'translator: bad instruction'),
    (r'\[recomp\] \d+ bad memory accesses so far.*', 'guest bad memory accesses (rate-limited log)'),
    (r'\[recomp\] registers at the first bad access:.*', 'BAD MEMORY ACCESS (v2.02d, 02 #966): the registers at the game\'s FIRST read / write outside its memory - which pointer was bad'),
    (r'\[recomp\] memory at the first bad access written to .*', 'BAD MEMORY ACCESS (v2.02d, 02 #966, FAULT_DUMP=file): the game\'s whole memory at its first bad access is in that file'),
    (r'\[ax\] unknown command .*', 'audio: unknown AX command'),
    (r'\[zelda\] unknown .*', 'audio: JSystem/Zelda sound program - unknown command or sample source'),
    (r'\[dsp\] mailbox queue overflow.*', 'audio: DSP mailbox overflow (mails dropped)'),
    (r'\[dvd\] unknown command .*', 'disc: unknown DI command'),
    (r'\[dvd\] read of file not copied yet.*', 'disc: file missing from the workspace copy'),
    (r'\[dvd\] short read .*', 'disc: short read from a host file'),
    (r'\[dvd\] disc\.idx: bad image line.*', 'disc: a damaged "read from the disc image" line in the virtual disc index'),
    (r'\[dvd\] .*THE IMAGE CANNOT BE OPENED.*', 'disc: the disc image the game reads from cannot be opened (moved / renamed / drive not connected)'),
    (r'\[stats\] music streamed from the disc: .* [1-9]\d* reads of missing stream files', 'disc: music stream (.adp) missing from the workspace copy (v1.43y)'),
    (r'\[(sdl|gl)\] .*(failed|missing).*', 'window/GL/audio init failure'),
    (r'\[gl\] (shader error|link error|missing).*', 'GPU renderer: GL error'),
    (r'\[pad\] (WARNING|unknown button).*', 'input script problem'),
    (r'\[input\] controls.txt: unknown key.*', 'controls.txt problem'),
    (r'\[input\] controls: (unknown|Pad Stick must|Deadzone).*', 'controls file problem (v1.48 Controls page)'),
    (r'\[slow\] frame .*', 'graphics driver stall when presenting a frame (v1.48a, what was new in it)'),
    (r'\[shot\] screenshot FAILED.*', 'screenshot could not be read or saved (v1.80: the Vulkan window reads the picture)'),
    (r'\[stats\] bad memory accesses=[1-9]\d*.*', 'guest bad memory accesses'),
    (r'\[ctx\] .*(failed|abort|too many).*', 'thread/fiber failure'),
    (r'\[bench\] FAILED.*', 'benchmark failed'),
    (r'\[replay\] DIVERGED.*', 'replay diverged from the recording'),
    (r'\[gx\] DROPPED.*', 'GPU pipe data dropped (no GPU, no RAM FIFO)'),
    (r'\[unimpl\] .*', 'game uses a feature the runtime does not emulate'),
    (r'\[hwnote\] .*', 'game uses a minor hardware feature the runtime does not emulate (v1.43k)'),
    (r'\[hwon\] .*', 'game switched on a hardware feature the runtime does not emulate - no effect yet (v1.61)'),
    (r'\[render\] GARBAGE.*', 'garbage geometry (huge triangles / impossible overdraw)'),
    (r'\[replay\] cannot open.*', 'replay: recording missing/unreadable'),
    (r'\[replay\] WARNING: recorded by a DIFFERENT build.*', 'replay: the recording was made by another build (v1.43j)'),
    (r'\[hang\] .*', 'game stopped itself (OSPanic / assert) - see the [hang] message (v1.43f)'),
]


def load_cfg(game):
    sc = json.load(open(os.path.join(ROOT, 'config', f'{game}.scripts.json')))
    bh = sc.get('bughunt')
    if not bh:
        sys.exit(f'bughunt: no "bughunt" entry in config/{game}.scripts.json (copy the one from nightfire.scripts.json)')
    for s in bh['scenes']:
        if 'script' in s and 'pad' not in s:
            s['pad'] = sc[s['script']]['pad']
        if 'bench_scene' in s and 'pad' not in s:
            s['pad'] = sc['bench']['scenes'][s['bench_scene']]['pad']
    kp = os.path.join(ROOT, 'config', f'{game}.known_issues.json')
    known = json.load(open(kp)) if os.path.exists(kp) else []
    return bh, [k for k in known if isinstance(k, dict) and 'pattern' in k]


def frame_check(path):
    try:
        from PIL import Image, ImageStat
        im = Image.open(path).convert('L')
        st = ImageStat.Stat(im)
        return st.mean[0], st.stddev[0]
    except Exception:
        return None


def chroma_noise(path):
    ""


    try:
        import numpy as np
        from PIL import Image
        a = np.asarray(Image.open(path).convert('RGB')).astype(np.int32)
        rg, bg = a[:, :, 0] - a[:, :, 1], a[:, :, 2] - a[:, :, 1]
        return float(np.abs(np.diff(rg, axis=1)).mean() + np.abs(np.diff(bg, axis=1)).mean())
    except Exception:
        return None


NOISE_LIMIT = 10.0


def run_scene(binary, elf, s, out, san):
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith(('.png', '.txt')):
            os.remove(os.path.join(out, f))
    env = dict(os.environ, NOTRACE='1', NODVDTRACE='1', RUN_SECONDS=str(s['secs']),
               DUMP_FRAMES=out, DUMP_EVERY=str(s.get('dump_every', 300)))
    if s.get('replay'):
        env['REPLAY'] = os.path.join(ROOT, s['replay'])
    else:
        env['PAD_SCRIPT'] = s['pad']
    if s.get('turbo', 1) > 1:
        env['TURBO'] = str(s['turbo'])
    env.update({k: str(v) for k, v in s.get('env', {}).items()})
    if 'MEMCARD_A' not in env:
        env.setdefault('NOMEMCARD', '1')
    if san:
        env['ASAN_OPTIONS'] = 'detect_leaks=0:detect_stack_use_after_return=0:halt_on_error=1:abort_on_error=0'
        env['UBSAN_OPTIONS'] = 'print_stacktrace=1:halt_on_error=1'
    t0 = time.time()
    with open(os.path.join(out, 'log.txt'), 'w') as log:
        p = subprocess.Popen([binary, elf, 'vdisc'], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        hang = False
        try:
            p.wait(timeout=s['secs'] + 60)
        except subprocess.TimeoutExpired:
            hang = True
            p.send_signal(signal.SIGKILL)
            p.wait()
    return p.returncode, hang, time.time() - t0


def analyse(s, out, code, hang):
    lines = open(os.path.join(out, 'log.txt'), errors='replace').read().splitlines()
    issues = []
    seen = {}
    for i, l in enumerate(lines):
        for pat, label in LOG_PATTERNS:
            m = re.search(pat, l)
            if m:
                msg = m.group(0)[:200]
                norm = re.sub(r'; next bytes.*|\bn=\d+', '', msg)
                key = (label, re.sub(r'0x[0-9a-f]+|[0-9a-f]{8}', '#', norm))
                if key in seen:
                    seen[key][3] += 1
                else:
                    detail = ''
                    if label.startswith(('memory error', 'undefined')):
                        frames = [x.strip() for x in lines[i + 1:i + 30] if re.match(r'\s*#\d+ ', x)][:4]
                        detail = ' | '.join(frames)
                    seen[key] = [label, msg, detail, 1]
    issues = list(seen.values())
    if hang:
        issues.append(['hang', f'still running {s["secs"] + 60} s after start (RUN_SECONDS={s["secs"]})', '', 1])
    elif code == 3 and s.get('replay'):
        pass
    elif code not in (0, 143, -15):
        sig = -code if code < 0 else None
        name = signal.Signals(sig).name if sig and sig in signal.Signals._value2member_map_ else f'exit code {code}'
        issues.append(['crash', f'process ended with {name}', '', 1])
    started = False
    for l in lines:
        m = re.search(r'\[perf\] [\d.]+ s: ([\d.]+) fps', l)
        if m:
            fps = float(m.group(1))
            if fps >= 1:
                started = True
            elif started:
                issues.append(['freeze', f'no new frame for 10 s ({l[:70]})', '', 1])
                break
    if s.get('replay') and not hang and not any('[replay] END' in l or '[replay] DIVERGED' in l for l in lines):
        issues.append(['not reached', 'replay stopped before the end of the recording (RUN_SECONDS too short?)', '', 1])
    diverged = any('[replay] DIVERGED' in l for l in lines)
    if not started and s['secs'] >= 30 and not diverged:
        issues.append(['freeze', 'never presented frames at >= 1 fps', '', 1])
    fr = ' '.join(l for l in lines if l.startswith('[stats] files read'))
    for f in s.get('expect_files', []):
        if not (re.search(f[3:], fr) if f.startswith('re:') else f in fr):
            issues.append(['not reached', f'{f} never read: the input script ended up somewhere else', '', 1])
    dumps = sorted(f for f in os.listdir(out) if f.endswith('.png'))
    for f in dumps:
        cn = chroma_noise(os.path.join(out, f))
        if cn is not None and cn > NOISE_LIMIT:
            issues.append(['noise', f'frame {f} looks like coloured static (chroma noise {cn:.1f} > {NOISE_LIMIT})', '', 1])
            break
    if s.get('replay') and dumps:


        run = 0
        for f in dumps:
            st = frame_check(os.path.join(out, f))
            run = run + 1 if st and (st[0] < 4 or st[1] < 2) else 0
            if run == 4:
                issues.append(['blank', f'4 dumped frames in a row are black/flat, up to {f}', '', 1]); break
    elif s.get('check_last_frame', True) and dumps:
        st = frame_check(os.path.join(out, dumps[-1]))
        if st and (st[0] < 4 or st[1] < 2):
            issues.append(['blank', f'last frame {dumps[-1]} is {"black" if st[0] < 4 else "one flat colour"} '
                                    f'(mean {st[0]:.1f}, stddev {st[1]:.1f})', '', 1])
    return issues, dumps


def main():
    a = sys.argv[1:]
    if a and a[0] in ('-h', '--help'):
        print(__doc__); return 0
    game = a[a.index('--game') + 1] if '--game' in a else None
    prof = gameprofile.load(game)
    game = prof['game']
    bh, known = load_cfg(game)
    if '--list' in a:
        for s in bh['scenes']:
            print(f'{s["name"]:14s} {s["secs"]:4d} s turbo {s.get("turbo", 1)}  expects {s.get("expect_files", [])}  {s.get("about", "")}')
        return
    if '--replay' in a:
        rp = os.path.abspath(a[a.index('--replay') + 1])
        bh['scenes'] = [{'name': 'replay_' + os.path.splitext(os.path.basename(rp))[0], 'replay': rp,
                         'secs': int(a[a.index('--secs') + 1]) if '--secs' in a else 7200, 'dump_every': 600}]
    names = [a[i + 1] for i, x in enumerate(a) if x == '--scene']
    scenes = [s for s in bh['scenes'] if (s['name'] in names) if names] or \
        [s for s in bh['scenes'] if not s.get('slow') or '--all' in a]
    if '--quick' in a:
        scenes = scenes[:1]
    san = '--san' in a
    outroot = a[a.index('--out') + 1] if '--out' in a else '/tmp/bughunt'
    binary = os.path.join(ROOT, 'build', 'san', f'{game}_san') if san else os.path.join(ROOT, 'build', game, game)
    if san:
        subprocess.run(['make', '-s', '-j8', f'GAME={game}', 'san'], cwd=ROOT, check=True)
    if not os.path.exists(binary):
        sys.exit(f'bughunt: {binary} missing (make GAME={game})')
    others = subprocess.run(['pgrep', '-f', binary], capture_output=True, text=True).stdout.split()
    if others:
        sys.exit(f'bughunt: another instance of {binary} is running (pid {" ".join(others)}); it would skew the run')
    elf = os.path.join(ROOT, prof['main_exe_path'])
    new_total, report = 0, []
    print(f'bughunt: {game}, {len(scenes)} scene(s), {"SANITIZER build" if san else "normal build"}, logs in {outroot}/')
    for s in scenes:
        out = os.path.join(outroot, s['name'])
        code, hang, dt = run_scene(binary, elf, s, out, san)
        issues, dumps = analyse(s, out, code, hang)
        new, old = [], []
        for it in issues:
            text = f'{it[0]}: {it[1]}'
            k = next((k for k in known if re.search(k['pattern'], text) and
                      (not k.get('scenes') or s['name'] in k['scenes'])), None)
            (old if k else new).append((it, k))
        new_total += len(new)
        status = 'NEW ISSUES' if new else ('known issues only' if old else 'clean')
        print(f'\n[{s["name"]}] {status}  ({dt:.0f} s, {len(dumps)} frames dumped, log {out}/log.txt)')
        for it, _ in new:
            print(f'  NEW   {it[0]}: {it[1]}' + (f'  (x{it[3]})' if it[3] > 1 else ''))
            if it[2]:
                print(f'        stack: {it[2]}')
        for it, k in old:
            print(f'  known {it[0]}: {it[1][:110]}' + (f'  (x{it[3]})' if it[3] > 1 else '') + f'  -- {k.get("note", "")}')
    print(f'\nbughunt: {new_total} new issue(s) in {len(scenes)} scene(s)')
    sys.exit(1 if new_total else 0)


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
