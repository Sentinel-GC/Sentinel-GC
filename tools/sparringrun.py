#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dolphin --keep-port --renderers env: -"""












import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'sparring'))
import sparringbuild
import answers

RESULTS = os.path.join(ROOT, 'build', 'sparring', 'results.json')
REGISTRY = os.path.join(ROOT, 'config', 'sparring_tests.json')
DOLPHIN = '/home/user/dolphin-emu/dolphin/build/Binaries/dolphin-emu-nogui'
RUN_SECONDS = 4
RENDERER_NAMES = {0: 'software', 1: 'OpenGL', 2: 'Vulkan'}


def port(test):
    gd = os.path.join(ROOT, 'games', test)
    shutil.rmtree(gd, ignore_errors=True)
    r = subprocess.run([sys.executable, os.path.join(TOOLS, 'gcport.py'), 'port', os.path.join(ROOT, 'build', 'sparring', test, 'disc'),
                        '--target', 'linux', '--name', test], cwd=ROOT, capture_output=True, text=True, env=dict(os.environ, SCANRUN='0'),
                       timeout=1800)
    if r.returncode or not os.path.exists(os.path.join(gd, 'launch.json')):
        raise RuntimeError('the port failed: ' + (r.stdout + r.stderr)[-600:])
    return json.load(open(os.path.join(gd, 'launch.json')))


class NotApplicable(Exception):
    pass


def sentinel_picture(L, renderer, out_png, secs=RUN_SECONDS):
    d = tempfile.mkdtemp(prefix='sparring_')
    try:
        env = {k: v for k, v in os.environ.items() if k not in ('REC', 'REPLAY', 'GX_THREAD', 'RENDERER', 'SHOTS_DIR', 'GPU')}
        if renderer == 1:
            env['GPU'] = '1'
        elif renderer == 2:
            cap = os.path.join(d, 'frame.gxc')
            env.update(GPU='1', CAPTURE_FRAME='40', CAPTURE_FILE=cap)
            env.update(HIDDENWINDOW='1', VOLUME='0', HOSTAUDIO_SIM='1', RUN_SECONDS=str(secs), NOMEMCARD='1', NOTRACE='1', NODVDTRACE='1')
            subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, capture_output=True, timeout=secs + 120)
            if not os.path.exists(cap):
                raise NotApplicable('no GX frame to capture (the test draws with the CPU only)')
            subprocess.run(['make', '-s', 'gxreplay-vk'], cwd=ROOT, capture_output=True, timeout=1800)
            r = subprocess.run([os.path.join(ROOT, 'build', 'gxreplay_vk'), cap, out_png], cwd=ROOT, capture_output=True, text=True,
                               env=dict(os.environ, GPU='1', RENDERER='vulkan', VK_ICD_FILENAMES='/opt/lavapipe/lvp_icd.json'), timeout=600)
            if not os.path.exists(out_png):
                raise RuntimeError('the Vulkan replay drew no picture: ' + (r.stderr or '')[-300:])
            return out_png
        env.update(DUMP_FRAMES=d, DUMP_FROM='1', HIDDENWINDOW='1', VOLUME='0', HOSTAUDIO_SIM='1',
                   RUN_SECONDS=str(secs), NOMEMCARD='1', NOTRACE='1', NODVDTRACE='1')
        r = subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, capture_output=True, text=True, errors='replace',
                           timeout=secs + 120)
        pngs = sorted(glob.glob(os.path.join(d, '*.png')))
        from PIL import Image
        for f in reversed(pngs):
            try:
                Image.open(f).load(); shutil.copy(f, out_png); return out_png
            except Exception:
                continue
        raise RuntimeError(f'no picture shown (exit {r.returncode}): ' + (r.stderr or '')[-400:])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def dolphin_picture(dol, out_png, secs=25):
    u = tempfile.mkdtemp(prefix='sparring_dolphin_')
    try:
        cmd = [DOLPHIN, '-u', u, '-p', 'headless', '-v', 'Vulkan', '-C', 'Dolphin.Movie.DumpFrames=True',
               '-C', 'GFX.Settings.DumpFramesAsImages=True', '-C', 'GFX.Settings.InternalResolution=1',
               '-C', 'Dolphin.Interface.UsePanicHandlers=False', '-C', 'Dolphin.Core.SkipIPL=True', '-C', 'GFX.Settings.Crop=True', '-e', dol]
        import signal
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                             env=dict(os.environ, VK_ICD_FILENAMES='/opt/lavapipe/lvp_icd.json'))
        time.sleep(secs)
        p.send_signal(signal.SIGINT)
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait()
        pngs = sorted(glob.glob(os.path.join(u, 'Dump', 'Frames', '*.png')), key=lambda f: int(f.rsplit('_', 1)[-1][:-4]))
        if not pngs:
            raise RuntimeError('Dolphin saved no picture')
        from PIL import Image
        for f in reversed(pngs):
            try:
                Image.open(f).load(); shutil.copy(f, out_png); break
            except Exception:
                continue
        return out_png
    finally:
        shutil.rmtree(u, ignore_errors=True)


def judge_png(test, png):
    from PIL import Image
    im = Image.open(png).convert('RGB')
    if im.size != (640, 480):
        im = im.resize((640, 480), Image.NEAREST)
    return answers.judge(test, im)


def run_one(test, renderers, dolphin):
    if test not in answers.TESTS:
        return {'test': test, 'result': 'NO ANSWER', 'why': 'no right answer in tools/sparring/answers.py'}
    out = {'test': test, 'feature': answers.TESTS[test][1], 'time': time.strftime('%Y-%m-%d %H:%M'), 'runs': {}}
    if sparringbuild.build(test):
        out.update(result='FAIL', why='the test disc did not build'); return out
    od = os.path.join(ROOT, 'build', 'sparring', test)
    try:
        L = port(test)
    except Exception as e:
        out.update(result='FAIL', why=str(e)[:400]); return out
    ok_all = True
    for r in renderers:
        name = RENDERER_NAMES[r]
        png = os.path.join(od, f'sentinel_gpu{r}.png')
        try:
            sentinel_picture(L, r, png)
            ok, rows = judge_png(test, png)
        except NotApplicable as e:
            print(f'  {test} Sentinel {name}: not applicable ({e})'); out['runs'][name] = {'passed': None, 'why': str(e)}; continue
        except Exception as e:
            ok, rows = False, [('the run', False, 999, None, str(e)[:200])]
        ok_all &= ok
        out['runs'][name] = {'passed': ok, 'picture': png, 'checks': rows}
        print(f'  {test} Sentinel {name}: {"PASS" if ok else "FAIL"} ({sum(1 for x in rows if x[1])}/{len(rows)} checks)')
        for nm, good, worst, got, want in rows:
            if not good:
                print(f'      FAIL {nm}: got {got}, right {want} (off by {worst})')
    if dolphin and os.path.exists(DOLPHIN):
        png = os.path.join(od, 'dolphin.png')
        try:
            dolphin_picture(os.path.join(od, test + '.dol'), png)
            ok, rows = judge_png(test, png)
            rows = [x for x in rows if 'edge' not in x[0] and 'corner' not in x[0]]
            bad = [x[0] for x in rows if not x[1]]
            ok = not bad
            out['dolphin'] = {'passed': ok, 'picture': png, 'differs_from_right_answer': bad}
            print(f'  {test} Dolphin (second opinion): {"agrees with the right answer" if ok else "differs: " + "; ".join(bad[:4])}')
        except Exception as e:
            out['dolphin'] = {'passed': None, 'why': str(e)[:200]}
            print(f'  {test} Dolphin (second opinion): could not run - {str(e)[:120]}')
    out['result'] = 'PASS' if ok_all else 'FAIL'
    return out


def save(results):
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    old = {}
    try:
        old = json.load(open(RESULTS))
    except (OSError, ValueError):
        pass
    old.update({r['test']: r for r in results})
    json.dump(old, open(RESULTS, 'w'), indent=1)
    if os.environ.get('SPARRING_NO_SAVE'):
        return
    reg = json.load(open(REGISTRY))
    for r in results:
        f = r.get('feature')
        if not f:
            continue
        e = reg['tests'].setdefault(f, {'test': r['test'], 'what': '', 'right_answer': 'tools/sparring/answers.py'})
        e['program'] = f'tools/sparring/{r["test"]}.c'
        e['status'] = 'passing' if r['result'] == 'PASS' else 'failing'
        e['last'] = r['time']
    json.dump(reg, open(REGISTRY, 'w'), indent=1)
    open(REGISTRY, 'a').write('\n')


def main(a):
    if a[:1] == ['show']:
        try:
            for t, r in json.load(open(RESULTS)).items():
                print(f'  {t:16s} {r["result"]:5s} {r.get("time", "")}  ' + ', '.join(f'{k} {"PASS" if v["passed"] else "FAIL"}' for k, v in r.get('runs', {}).items()))
        except (OSError, ValueError):
            print('sparringrun: no results yet')
        return 0
    if a[:1] == ['run'] and len(a) >= 2:
        rs = [0, 1, 2]
        if '--renderers' in a:
            rs = [int(x) for x in a[a.index('--renderers') + 1].split(',')]
        ts = [t for t in sparringbuild.tests() if t in answers.TESTS] if a[1] == 'all' else [a[1]]
        res = [run_one(t, rs, '--dolphin' in a) for t in ts]
        save(res)
        bad = [r['test'] for r in res if r['result'] != 'PASS']
        print(f'sparringrun: {len(res) - len(bad)} of {len(res)} test(s) PASS' + (f'; FAIL: {", ".join(bad)}' if bad else ''))
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
