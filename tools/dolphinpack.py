#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --dolphin --keep --out env: -"""





















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, gzip, os, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIFO_ID = '00000000'
MARK = b'SENTINEL_FIFO_HIRES'


def patched(exe):
    try:
        return MARK in open(exe, 'rb').read()
    except OSError:
        return False


def sentinel_dump(gxc, out):
    ""
    src, d = gxc, tempfile.mkdtemp(prefix='dolphinpack_s_')
    try:
        if gxc.endswith('.gz'):
            src = os.path.join(d, 'f.gxc'); open(src, 'wb').write(gzip.open(gxc).read())
        os.makedirs(out, exist_ok=True)
        subprocess.run([os.path.join(ROOT, 'build', 'gxreplay'), src, os.path.join(d, 'x.png')], capture_output=True,
                       timeout=600, stdin=subprocess.DEVNULL, env=dict(os.environ, HDDUMP=out))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    mips = {}
    try:
        for line in open(os.path.join(out, 'texmips.txt'), encoding='utf-8'):
            f = line.split()
            if len(f) == 2:
                mips.setdefault(f[0], set()).add(int(f[1]))
    except OSError:
        pass
    return {f: os.path.join(out, f) for f in os.listdir(out) if f.startswith('tex1_') and f.endswith('.png')}, mips


def dolphin_run(dff, user, exe, frames=0, wait=150, gfx=None):
    ""
    os.makedirs(os.path.join(user, 'Config'), exist_ok=True)
    g = {'InternalResolution': '1'}; g.update(gfx or {})
    open(os.path.join(user, 'Config', 'GFX.ini'), 'w').write(
        '[Settings]\n' + ''.join(f'{k} = {v}\n' for k, v in g.items()) + '[Hacks]\nImmediateXFBEnable = True\n')
    import dolphinframe
    env = dict(os.environ, VK_ICD_FILENAMES=dolphinframe.LVP, SENTINEL_FIFO_HIRES='1')
    cmd = [exe, '-u', user, '-p', 'headless', '-v', 'Vulkan', '-C', 'Dolphin.Interface.UsePanicHandlers=False',
           '-C', 'Dolphin.Interface.ConfirmStop=False', '-C', 'Dolphin.Core.EnableCheats=False']
    if frames:
        cmd += ['-C', 'Dolphin.Movie.DumpFrames=True', '-C', 'GFX.Settings.DumpFramesAsImages=True']
    p = subprocess.Popen(cmd + ['-e', dff], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=env)
    t0, got = time.time(), None
    fd = os.path.join(user, 'Dump', 'Frames')
    while time.time() - t0 < wait and p.poll() is None:
        if frames:
            n = len(glob.glob(os.path.join(fd, 'framedump_*.png')))
            if n >= frames + 2:
                got = os.path.join(fd, f'framedump_{frames}.png'); break
        time.sleep(0.5)
    p.kill(); p.wait(timeout=10)
    return got


def sentinel_reuse(pack, gxc, out):
    ""


    import re, dolphinframe, hdtex
    src, d = gxc, os.path.join(out, 'reuse')
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    if gxc.endswith('.gz'):
        src = os.path.join(d, 'f.gxc'); open(src, 'wb').write(gzip.open(gxc).read())
    conv = os.path.join(d, 'layer')
    r = subprocess.run([hdtex.converter(), pack, FIFO_ID, conv, '--quiet'], capture_output=True, text=True, timeout=600)
    m = re.search(r'(\d+) HD textures converted', r.stdout + r.stderr)
    exe = os.path.join(ROOT, 'build', 'gxreplay')
    run = lambda png, env: subprocess.run([exe, src, png], capture_output=True, text=True, timeout=600,
                                          stdin=subprocess.DEVNULL, env=dict(os.environ, GPU='1', **env))
    run(os.path.join(d, 'plain.png'), {})
    q = run(os.path.join(d, 'pack.png'), {'HDTEX': '1', 'HDTEX_DIR': conv})
    k = re.search(r'\[hdtex\] replaced (\d+) of (\d+)', q.stderr + q.stdout)
    ch = 0.0
    if os.path.isfile(os.path.join(d, 'plain.png')) and os.path.isfile(os.path.join(d, 'pack.png')):
        ch = dolphinframe.compare(os.path.join(d, 'plain.png'), os.path.join(d, 'pack.png'))['differ']
    return {'converted': int(m[1]) if m else 0, 'replaced': int(k[1]) if k else 0, 'looked': int(k[2]) if k else 0, 'changed': ch}


def check(gxc, out, exe=None, log=print):
    import dolphinframe, gxc2dff, hdpick
    from PIL import Image
    exe = exe or dolphinframe.DOLPHIN_GFX
    if not patched(exe):
        raise RuntimeError(f'{exe} is not the patched graphics Dolphin (tools/dolphin/fifo-hires.patch, then ninja dolphin-emu-nogui)')
    os.makedirs(out, exist_ok=True)
    dff = os.path.join(out, 'f.dff'); gxc2dff.write_dff(gxc2dff.read_gxc(gxc), dff)
    pics, mips = sentinel_dump(gxc, os.path.join(out, 'sentinel'))
    if not pics:
        raise RuntimeError('Sentinel saved no texture of this frame')

    u = os.path.join(out, 'u_names'); shutil.rmtree(u, ignore_errors=True)
    dolphin_run(dff, u, exe, frames=0, wait=40, gfx={'DumpTextures': 'True', 'DumpBaseTextures': 'True', 'DumpMipTextures': 'False'})
    dn = {os.path.basename(f) for f in glob.glob(os.path.join(u, 'Dump', 'Textures', '**', '*.png'), recursive=True)}
    seen = {n for p in pics for n in hdpick.dolphin_names(p, mips) if p[:-4] in mips}
    unknown = [p for p in pics if p[:-4] not in mips]
    wrong = sorted(seen - dn)
    plain_hits = len({p for p in pics} & dn)
    log(f'names: Sentinel {len(pics)} textures, Dolphin {len(dn)}; Save pack\'s names Dolphin looks for: '
        f'{len(seen) - len(wrong)} of {len(seen)} (the old names, no "_m": {plain_hits} of {len(pics)})'
        + (f'; {len(unknown)} with no record of how they are drawn' if unknown else ''))
    for w in wrong[:10]:
        log(f'  not a Dolphin name: {w}')
    stripped = {n.replace('_m_', '_', 1) for n in dn}
    extra = sorted(stripped - set(pics))
    if extra:
        log(f'  Dolphin also loaded {len(extra)} texture(s) Sentinel did not save in this frame: ' + ', '.join(extra[:6]))

    shots = {}
    for kind in ('none', 'old', 'new'):
        u = os.path.join(out, 'u_' + kind); shutil.rmtree(u, ignore_errors=True)
        if kind != 'none':
            d = os.path.join(u, 'Load', 'Textures', FIFO_ID); os.makedirs(d)
            for p, src in pics.items():
                r, g, b, a = Image.open(src).convert('RGBA').split()
                sw = Image.merge('RGBA', (b, g, r, a))
                for nm in (hdpick.dolphin_names(p, mips) if kind == 'new' else [p]):
                    sw.save(os.path.join(d, nm))
        f = dolphin_run(dff, u, exe, frames=36, gfx={'HiresTextures': 'True'})
        if not f:
            raise RuntimeError(f'Dolphin drew no frame ({kind})')
        shots[kind] = os.path.join(out, kind + '.png'); shutil.copy(f, shots[kind])
    ch = {k: dolphinframe.compare(shots['none'], shots[k], marked=os.path.join(out, k + '.diff.png'))['differ'] for k in ('old', 'new')}
    log(f'load: the pack changed {100 * ch["new"]:.1f} % of Dolphin\'s picture (the old names: {100 * ch["old"]:.1f} %) - '
        f'pictures in {out}')




    both = os.path.join(out, 'pack_both'); shutil.rmtree(both, ignore_errors=True); os.makedirs(both)
    newp = os.path.join(out, 'u_new', 'Load', 'Textures', FIFO_ID)
    for f in os.listdir(newp):
        for nm in {f, hdpick.mip_name(f[:-4]) + '.png', f.replace('_m_', '_', 1)}:
            shutil.copyfile(os.path.join(newp, f), os.path.join(both, nm))
    ru = sentinel_reuse(both, gxc, out)
    log(f'back into Sentinel: its pack import read {ru["converted"]} pictures ({len(os.listdir(both))} files), Sentinel replaced '
        f'{ru["replaced"]} of {ru["looked"]} textures it looked up and {100 * ru["changed"]:.1f} % of its picture changed')
    ok = not wrong and ch['new'] > 0.001 and ch['new'] >= ch['old'] - 0.02 \
        and ru['replaced'] > 0 and ru['changed'] > 0.001
    log('dolphinpack: ' + ('PASS - Dolphin finds and draws Sentinel\'s pack, and Sentinel reads it back' if ok else 'FAIL'))
    return ok, {'names': len(seen), 'wrong': wrong, 'extra': extra, 'changed': ch, 'reuse': ru}


def main(a):
    if len(a) < 2 or a[0] != 'check':
        print(__doc__); return 2
    out = a[a.index('--out') + 1] if '--out' in a else tempfile.mkdtemp(prefix='dolphinpack_')
    exe = a[a.index('--dolphin') + 1] if '--dolphin' in a else None
    try:
        ok, _ = check(a[1], out, exe)
    except RuntimeError as e:
        print(f'dolphinpack: {e}'); return 2
    finally:
        if '--keep' not in a and '--out' not in a:
            for k in ('u_names', 'u_none', 'u_old', 'u_new'):
                shutil.rmtree(os.path.join(out, k), ignore_errors=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
