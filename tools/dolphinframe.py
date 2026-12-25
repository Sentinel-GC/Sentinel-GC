#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dolphin --out --wait env: -"""















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, gzip, os, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOLPHIN_GFX = '/home/user/dolphin-emu/dolphin/build/Binaries/dolphin-emu-nogui'
LVP = '/opt/lavapipe/lvp_icd.json'


def dolphin_draw(gxc, out_png, exe=None, wait=90, log=print, env_add=None):
    ""
    import gxc2dff
    exe = exe or DOLPHIN_GFX
    if not os.path.exists(exe):
        raise RuntimeError(f'no Dolphin with graphics at {exe}')
    d = tempfile.mkdtemp(prefix='dolphinframe_')
    try:
        dff = os.path.join(d, 'f.dff'); gxc2dff.write_dff(gxc2dff.read_gxc(gxc), dff)
        u = os.path.join(d, 'user'); os.makedirs(u)
        env = dict(os.environ, VK_ICD_FILENAMES=LVP, **(env_add or {}))
        cmd = [exe, '-u', u, '-p', 'headless', '-v', 'Vulkan',
               '-C', 'Dolphin.Movie.DumpFrames=True', '-C', 'GFX.Settings.DumpFramesAsImages=True',
               '-C', 'GFX.Settings.InternalResolution=1', '-C', 'GFX.Hacks.ImmediateXFBEnable=True', '-C', 'Dolphin.Core.EnableCheats=False',
               '-C', 'Dolphin.Interface.UsePanicHandlers=False', '-C', 'Dolphin.Core.WiimoteContinuousScanning=False',
               '-C', 'Dolphin.Interface.ConfirmStop=False', '-e', dff]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, text=True)
        t0, pngs = time.time(), []
        while time.time() - t0 < wait and p.poll() is None:
            pngs = sorted(glob.glob(os.path.join(u, 'Dump', 'Frames', '**', '*.png'), recursive=True), key=os.path.getmtime)
            if len(pngs) >= 3:
                time.sleep(0.5); break
            time.sleep(0.5)
        p.kill()
        out = (p.communicate(timeout=10)[0] or '')[-600:]
        if not pngs:
            raise RuntimeError('Dolphin saved no frame: ' + out.strip().replace('\n', ' | ')[-300:])
        shutil.copy(pngs[min(2, len(pngs) - 1)], out_png)
        return out_png
    finally:
        shutil.rmtree(d, ignore_errors=True)


def sentinel_draw(gxc, out_png, env_add=None):
    exe = os.path.join(ROOT, 'build', 'gxreplay')
    src, d = gxc, tempfile.mkdtemp(prefix='dolphinframe_s_')
    try:
        if gxc.endswith('.gz'):
            src = os.path.join(d, 'f.gxc'); open(src, 'wb').write(gzip.open(gxc).read())
        subprocess.run([exe, src, out_png], capture_output=True, timeout=600, stdin=subprocess.DEVNULL, env=dict(os.environ, **(env_add or {})))
        if not os.path.exists(out_png):
            raise RuntimeError('Sentinel\'s replay wrote no picture')
        return out_png
    finally:
        shutil.rmtree(d, ignore_errors=True)


def picture_lines(gxc):
    ""

    import gxc2dff
    g = gxc2dff.read_gxc(gxc); c = g['cmds']
    h = None; reg = int.from_bytes(g['bp'][4 * 0x4A:4 * 0x4A + 3][::-1], 'big')
    i = 0
    while True:
        i = c.find(b'\x61', i)
        if i < 0 or i + 5 > len(c):
            break
        r, v = c[i + 1], int.from_bytes(c[i + 2:i + 5], 'big')
        if r == 0x4A:
            reg = v
        elif r == 0x52 and v & 0x4000:
            h = ((reg & 0x3FF) + 1, ((reg >> 10) & 0x3FF) + 1)
        i += 1
    return h


def compare(a_png, b_png, marked=None, thresh=32, lines=None):
    ""

    from PIL import Image
    a = Image.open(a_png).convert('RGB'); b = Image.open(b_png).convert('RGB')
    if lines:
        a = a.crop((0, 0, min(lines[0], a.size[0]), min(lines[1], a.size[1])))
    if b.size != a.size:
        b = b.resize(a.size, Image.BILINEAR)
    gw, gh = a.size[0] // 4, a.size[1] // 4
    A, B = a.resize((gw, gh), Image.BOX).load(), b.resize((gw, gh), Image.BOX).load()
    far = []
    for y in range(gh):
        for x in range(gw):
            if max(abs(A[x, y][k] - B[x, y][k]) for k in range(3)) > thresh:
                far.append((x, y))
    if marked:
        m = a.copy(); px = m.load()
        for x, y in far:
            for yy in range(4 * y, 4 * y + 4):
                for xx in range(4 * x, 4 * x + 4):
                    r, g, bb = px[xx, yy]; px[xx, yy] = (min(255, r // 2 + 128), g // 2, bb // 2)
        m.save(marked)
    return {'differ': len(far) / max(1, gw * gh), 'blocks': gw * gh, 'size': a.size}


def main(a):
    if len(a) >= 3 and a[0] == 'draw':
        exe = a[a.index('--dolphin') + 1] if '--dolphin' in a else None
        wait = float(a[a.index('--wait') + 1]) if '--wait' in a else 90
        d = dolphin_draw(a[1], a[2] + '.dolphin.png', exe, wait)
        s = sentinel_draw(a[1], a[2] + '.sentinel.png')
        r = compare(s, d, marked=a[2] + '.diff.png', lines=picture_lines(a[1]))
        print(f"dolphinframe: {d}, {s}: {r['differ']:.1%} of {r['blocks']} blocks differ (marked: {a[2]}.diff.png)")
        return 0
    if len(a) >= 3 and a[0] == 'compare':
        r = compare(a[1], a[2], marked=a[a.index('--out') + 1] if '--out' in a else None)
        print(f"dolphinframe: {r['differ']:.1%} of {r['blocks']} blocks differ")
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
