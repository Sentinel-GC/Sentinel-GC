#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --disc --elf --game --lines --secs env: -"""






import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import gameprofile
import argparse
import os
import re
import json
import signal
import subprocess
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def run_with_stats(binary, elf, disc, secs, cmd=None, cwd=None):
    env = dict(os.environ, NODVDTRACE='1')
    if 'MEMCARD_A' not in env:
        env.setdefault('NOMEMCARD', '1')
    p = subprocess.Popen(cmd or [binary, elf, disc], stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, env=env,
                         cwd=cwd or ROOT, text=True, errors='replace')
    t0 = time.time()
    try:
        _, err = p.communicate(timeout=secs)
        status = f'exited by itself after {time.time() - t0:.1f}s with code {p.returncode}'
    except subprocess.TimeoutExpired:
        p.send_signal(signal.SIGTERM)
        _, err = p.communicate()
        status = f'still running after {secs}s (normal for a working game loop)'
    return status, p.returncode, err


def gdb_stack(binary, elf, disc, secs, crashed, run=None, cwd=None):
    cmd = ['gdb', '-q', '-batch', '-ex', 'run', '-ex', 'bt 25', '--args'] + (run or [binary, elf, disc])
    env = dict(os.environ, NOTRACE='1', NODVDTRACE='1')
    if 'MEMCARD_A' not in env:
        env.setdefault('NOMEMCARD', '1')
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=cwd or ROOT, text=True,
                         errors='replace')
    if not crashed:
        time.sleep(secs)


        kids = []
        for d in os.listdir('/proc'):
            if d.isdigit():
                try:
                    if open(f'/proc/{d}/stat').read().rsplit(')', 1)[1].split()[1] == str(p.pid):
                        kids.append(int(d))
                except (OSError, IndexError):
                    pass
        for k in kids:
            os.kill(k, signal.SIGINT)
    out, _ = p.communicate(timeout=secs + 120)
    return [l for l in out.split('\n') if l.startswith('#') or 'signal' in l.lower()]


def guest_frames(stack):
    frames = []
    for l in stack:
        m = re.search(r'in (f_[0-9a-f]{8}|hle_\w+|\w+) \(', l)
        if not m:
            continue
        name = m.group(1)
        g = re.search(r'guest:(\d+)', l)
        pc = (int(g.group(1)) + 0x80000000) if g else None
        frames.append((name, pc))
    return frames


def load_names(game):
    names = {}
    path = os.path.join(ROOT, 'config', f'{game}.names')
    if os.path.exists(path):
        for l in open(path):
            l = l.split('#')[0].split()
            if len(l) >= 2:
                names[int(l[0], 16)] = l[1]
    return names


def disasm(elf, start, count=24):
    ""

    if open(elf, 'rb').read(4) == b'\x7fELF':
        out = subprocess.run(['llvm-objdump-18', '-d', '--triple=powerpc', '--mcpu=750',
                              f'--start-address=0x{start:x}', f'--stop-address=0x{start + 4 * count:x}', elf],
                             capture_output=True, text=True).stdout
        return [l.strip() for l in out.split('\n') if re.match(r'\s*8[0-9a-f]{7}:', l)]
    import elfimg
    img = elfimg.Image(elf)
    words = []
    for k in range(count):
        a = start + 4 * k
        sec = next((x for x in img.sections if x.addr <= a < x.end and not x.nobits), None)
        if not sec:
            break
        words.append((a, sec.data[a - sec.addr:a - sec.addr + 4]))
    if not words:
        return []
    src = '\n'.join(' '.join(f'0x{b:02x}' for b in w) for _, w in words)
    out = subprocess.run(['llvm-mc-18', '--disassemble', '-triple=powerpc', '-mcpu=750'], input=src,
                         capture_output=True, text=True).stdout
    ins = [l.strip() for l in out.split('\n') if l.strip() and not l.strip().startswith('.')]
    return [f'{a:08x}: {w.hex()}  {i}' for (a, w), i in zip(words, ins)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default=None)
    ap.add_argument('--secs', type=int, default=20)
    ap.add_argument('--elf', default=None)
    ap.add_argument('--disc', default='vdisc')
    a = ap.parse_args()
    if a.elf and not os.path.exists(a.elf):
        _sys.stderr.write(f'bootreport.py: error: No such file or directory: {a.elf}\n'); _sys.exit(1)


    lj = os.path.join(ROOT, 'games', a.game or '', 'launch.json')
    run = cwd = None
    if a.game and os.path.exists(lj):
        L = json.load(open(lj))
        run, cwd = [L['exe']] + L['args'], L.get('cwd')
        binary, a.elf = L['exe'], a.elf or L['args'][0]
        gj = os.path.join(ROOT, 'games', a.game, 'game.json')
        main_exe = json.load(open(gj)).get('main_exe', '') if os.path.exists(gj) else ''
    else:
        _prof = gameprofile.load(a.game)
        a.game = _prof['game']
        a.elf = a.elf or _prof['main_exe_path']
        binary = os.path.join(ROOT, 'build', a.game, a.game)
    print(f'# Boot report: {a.game} ({a.secs}s)\n')
    status, code, err = run_with_stats(binary, a.elf, a.disc, a.secs, run, cwd)
    print(f'**Status:** {status}\n')
    lines = err.split('\n')
    fatal = [l for l in lines if l.startswith('[recomp]') or 'Assertion' in l]
    if fatal:
        print('**Fatal:**\n```\n' + '\n'.join(fatal[-5:]) + '\n```\n')
    stats = [l for l in lines if l.startswith('[stats]') or l.startswith('[gx]')]
    if stats:
        print('**Counters:**\n```\n' + '\n'.join(stats) + '\n```\n')
    miss = [l for l in lines if 'not copied yet' in l]
    if miss:
        print('**Missing disc files requested** (copy them! a missing file can stall the game silently):\n```\n' +
              '\n'.join(sorted(set(miss))) + '\n```\n')
    dsp = [l for l in lines if l.startswith('[dsp]')]
    if dsp:
        print('**DSP mail (last 6):**\n```\n' + '\n'.join(dsp[-6:]) + '\n```\n')
    mmio = [l for l in lines if l.startswith('[mmio]')]
    if mmio:
        print('**Last hardware registers touched for the first time** (the stall is usually right after these):\n```\n'
              + '\n'.join(mmio[-8:]) + '\n```\n')
    crashed = code not in (0, None) and 'still running' not in status
    stack = gdb_stack(binary, a.elf, a.disc, a.secs, crashed, run, cwd)
    frames = guest_frames(stack)
    names = load_names(a.game)
    def label(n):
        return f'{n}  [{names[int(n[2:], 16)]}]' if re.match(r'f\w*_[0-9a-f]{8}$', n) and int(n[-8:], 16) in names else n
    print('**Guest call stack** (innermost first):\n```\n' + '\n'.join(
        f'{label(n):40s}' + (f' at guest pc {pc:08x}' if pc else '') for n, pc in frames[:14]) + '\n```\n')
    target = next(((n, pc) for n, pc in frames if re.match(r'f\w*_[0-9a-f]{8}$', n)), None)
    if target:
        n, pc = target
        fstart = int(n[-8:], 16)
        start = (pc - 32) if pc else fstart
        print(f'**Code at the stall** ({n}{" around " + format(pc, "08x") if pc else ", function start"}):\n```')
        exe = a.elf
        if not n.startswith('f_'):
            tag = n[1:-9]
            mods = json.load(open(os.path.join(ROOT, 'config', f'{a.game}.json'))).get('modules', {}) \
                if os.path.exists(os.path.join(ROOT, 'config', f'{a.game}.json')) else {}
            exe = mods.get(tag, {}).get('exe', a.elf)
        for l in disasm(exe if os.path.isabs(exe) else os.path.join(ROOT, exe), max(start, fstart)):
            mark = '  <==' if pc and l.startswith(f'{pc:08x}') else ''
            print(l + mark)
        print('```\nLook for: polls of 0xCC00xxxx registers (missing hardware behaviour), loops on a RAM flag '
              '(waiting for an interrupt/callback), OSSleepThread callers (waiting for another thread/device).')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    main()
