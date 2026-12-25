#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --keep-screen --model --only --volume env: -"""






















import json
import os
import shutil
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
SCREEN_SIZES = {(320, 224), (640, 448), (640, 480), (320, 240), (608, 448), (304, 224), (640, 528), (320, 264)}
MODEL_PATHS = [os.environ.get('HDMAKE_MODEL', ''), os.path.join(ROOT, 'build', 'EDSR_x4_cv5.pb'),
               '/home/user/srmodels/EDSR_x4_cv5.pb']


def dump(game, out, recs):
    L = json.load(open(os.path.join(ROOT, 'games', game, 'launch.json')))
    os.makedirs(out, exist_ok=True)
    total = 0
    for r in recs:
        env = {k: v for k, v in os.environ.items() if k not in ('REC', 'HDTEX', 'SHOTS_DIR')}
        import clips as _cl; env.update(_cl.session_settings(r))
        env.update(REPLAY=r, HDDUMP=out, VOLUME='0', NOTRACE='1', NODVDTRACE='1', GPU='1', HIDDENWINDOW='1',
                   HDDUMP_SKIP_MOVIES='1')
        if os.path.basename(out) == 'orig':
            env['HDLEARN'] = os.path.join(os.path.dirname(out), 'answers')
        if not sys.platform.startswith('win'):
            env.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', GPU_NODRAW='1')
        card = r + '.cardA'
        if os.path.exists(card):
            tmp = os.path.join(out, '.card.raw'); shutil.copy(card, tmp); env['MEMCARD_A'] = tmp
        p = subprocess.run([L['exe']] + L['args'], cwd=L.get('cwd'), env=env, capture_output=True, text=True,
                           errors='replace', timeout=7200)
        end = 'END' if '[replay] END of recording' in p.stderr else 'stopped where it went its own way' if 'DIVERGED' in p.stderr else 'ended'
        n = next((l.split()[2] for l in p.stderr.splitlines() if l.startswith('[hdtex] dumped ')), '0')
        print(f'[hdmake] {os.path.basename(r)}: {n} textures ({end})', flush=True)
    try:
        os.remove(os.path.join(out, '.card.raw'))
    except OSError:
        pass
    for f in os.listdir(out):
        if f.startswith('tex1_') and f.endswith('.png') and not wanted(f):
            os.remove(os.path.join(out, f))
    total = len([f for f in os.listdir(out) if f.startswith('tex1_')])
    print(f'[hdmake] dump: {total} different textures in {out}')
    return total





SHPG_FMT = {30: 14, 25: 9, 22: 6, 21: 5, 24: 8, 26: 4, 28: 1, 27: 3}
SHPG_TLUT = {48: 0, 49: 1, 50: 2}


def bleed(rgba):
    ""

    import numpy as np
    a = rgba[:, :, 3]
    if a.min() > 0 or a.max() == 0:
        return rgba
    rgb = rgba[:, :, :3].astype(np.float32); known = a > 0
    out = rgb.copy(); filled = known.copy()
    for _ in range(64):
        if filled.all():
            break
        acc = np.zeros_like(rgb); cnt = np.zeros(a.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            sh = np.roll(np.roll(out * filled[..., None], dy, 0), dx, 1); m = np.roll(np.roll(filled, dy, 0), dx, 1)
            acc += sh; cnt += m
        new = (~filled) & (cnt > 0)
        out[new] = acc[new] / cnt[new][:, None]; filled |= new
    res = rgba.copy(); res[:, :, :3] = np.clip(out, 0, 255).astype(np.uint8)
    return res


def disc(src, out):
    ""
    import struct
    sys.path.insert(0, TOOLS)
    import gxtex
    from PIL import Image
    os.makedirs(out, exist_ok=True)
    seen, files, entries, bad = set(), 0, 0, 0
    for dp, dn, fn in os.walk(src):
        for f in sorted(fn):
            try:
                d = open(os.path.join(dp, f), 'rb').read()
            except OSError:
                continue
            i = d.find(b'SHPG')
            if i >= 0:
                files += 1
            while i >= 0:
                try:
                    n = struct.unpack('>I', d[i + 8:i + 12])[0]
                    for k in range(n if 0 < n < 4096 else 0):
                        e = i + struct.unpack('>I', d[i + 16 + 8 * k + 4:i + 16 + 8 * k + 8])[0]
                        t = d[e]
                        if t not in SHPG_FMT:
                            continue
                        w, h = struct.unpack('>HH', d[e + 4:e + 8]); fmt = SHPG_FMT[t]
                        if not (0 < w <= 1024 and 0 < h <= 1024):
                            continue
                        tex = d[e + 16:e + 16 + gxtex.tex_bytes(w, h, fmt)]
                        pal, tf = None, 2
                        if fmt in (8, 9):
                            a = e + int.from_bytes(d[e + 1:e + 4], 'big')
                            tf = SHPG_TLUT.get(d[a], 2); cnt = struct.unpack('>H', d[a + 4:a + 6])[0]
                            pal = d[a + 16:a + 16 + 2 * cnt]
                        entries += 1
                        name = gxtex.dolphin_name(w, h, fmt, tex, pal)
                        if name in seen:
                            continue
                        seen.add(name)
                        Image.fromarray(bleed(gxtex.decode(tex, w, h, fmt, pal, tf))).save(os.path.join(out, name))
                except (struct.error, ValueError, IndexError):
                    bad += 1
                i = d.find(b'SHPG', i + 4)
    print(f'[hdmake] disc: {len(seen)} different textures from {entries} entries in {files} files ({bad} unreadable blocks) -> {out}')
    return len(seen)


def patch_model(src, dst):
    ""

    def varint(b, p):
        r = s = 0
        while True:
            c = b[p]; p += 1; r |= (c & 0x7f) << s; s += 7
            if c < 0x80:
                return r, p

    def enc(v):
        o = bytearray()
        while True:
            c = v & 0x7f; v >>= 7
            o.append(c | 0x80 if v else c)
            if not v:
                return bytes(o)

    def fields(b):
        p, out = 0, []
        while p < len(b):
            k, p = varint(b, p); f, w = k >> 3, k & 7
            if w == 0:
                v, p = varint(b, p)
            elif w == 2:
                n, p = varint(b, p); v = b[p:p + n]; p += n
            elif w == 5:
                v = b[p:p + 4]; p += 4
            elif w == 1:
                v = b[p:p + 8]; p += 8
            else:
                raise ValueError('protobuf wire type %d' % w)
            out.append((f, w, v))
        return out

    def build(fl):
        o = bytearray()
        for f, w, v in fl:
            o += enc(f << 3 | w)
            o += enc(v) if w == 0 else (enc(len(v)) + v if w == 2 else v)
        return bytes(o)
    new = []
    for f, w, v in fields(open(src, 'rb').read()):
        if f == 1 and w == 2:
            nd = fields(v)
            if any(x[0] == 2 and x[2] == b'DepthToSpace' for x in nd):
                for x in list(nd):
                    if x[0] == 5:
                        ent = fields(x[2])
                        if any(e[0] == 1 and e[2] == b'block_size' for e in ent):
                            nd.append((5, 2, build([(1, 2, b'blocksize') if e[0] == 1 else e for e in ent])))
                v = build(nd)
        new.append((f, w, v))
    open(dst, 'wb').write(build(new))


class Upscaler:
    def __init__(self, model=None):
        import cv2
        self.cv2, self.net = cv2, None
        for m in [model] + MODEL_PATHS:
            if m and os.path.exists(m):
                try:
                    self.net = cv2.dnn.readNetFromTensorflow(m); self.model = m; break
                except cv2.error:
                    fixed = m + '.cv5.pb'
                    try:
                        patch_model(m, fixed); self.net = cv2.dnn.readNetFromTensorflow(fixed); self.model = fixed; break
                    except Exception:
                        pass
        print(f'[hdmake] upscaler: {"EDSR network (" + os.path.basename(self.model) + ")" if self.net is not None else "Lanczos + sharpen (no network model found)"}')

    def sr4(self, bgr):
        cv2, np = self.cv2, __import__('numpy')
        if self.net is None:
            return cv2.resize(bgr, (bgr.shape[1] * 4, bgr.shape[0] * 4), interpolation=cv2.INTER_LANCZOS4)
        self.net.setInput(cv2.dnn.blobFromImage(bgr.astype(np.float32), 1.0))
        return np.clip(self.net.forward()[0].transpose(1, 2, 0), 0, 255).astype(np.uint8)

    def hd(self, path):
        import numpy as np
        from PIL import Image, ImageFilter
        cv2 = self.cv2
        im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if im.ndim == 2:
            im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGRA)
        if im.shape[2] == 3:
            im = np.dstack([im, np.full(im.shape[:2], 255, np.uint8)])
        a = im[:, :, 3]; rgb = im[:, :, :3].astype(np.float32); m = (a > 0).astype(np.float32)
        if m.min() == 0 and m.max() > 0:
            acc = rgb * m[:, :, None]; w = m.copy()
            for _ in range(16):
                acc2 = cv2.blur(acc, (3, 3)); w2 = cv2.blur(w, (3, 3)); fill = (w == 0) & (w2 > 0)
                acc[fill] = acc2[fill] / w2[fill][:, None]; w[fill] = 1
            rgb = acc
        rgb = np.clip(rgb, 0, 255).astype(np.uint8)
        H, W = rgb.shape[:2]
        g = cv2.cvtColor(rgb, cv2.COLOR_BGR2GRAY).astype(float); hf = np.abs(g - cv2.GaussianBlur(g, (0, 0), 1.0))
        natural = np.median(hf) / max(hf.mean(), 1e-6) > 0.45
        if natural:
            dn = cv2.fastNlMeansDenoisingColored(rgb, None, 5, 5, 3, 9) if min(H, W) >= 8 else rgb
            lz = cv2.resize(rgb, (W * 4, H * 4), interpolation=cv2.INTER_LANCZOS4)
            up = Image.fromarray(cv2.cvtColor(cv2.addWeighted(self.sr4(dn), 0.6, lz, 0.4, 0), cv2.COLOR_BGR2RGB))
        else:
            up = Image.fromarray(cv2.cvtColor(self.sr4(rgb), cv2.COLOR_BGR2RGB)).filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
        if a.min() < 255:
            up.putalpha(Image.fromarray(a).resize(up.size, Image.LANCZOS))
        return up, 'natural' if natural else 'graphic'


def wanted(name):
    try:
        w, h = [int(x) for x in name.split('_')[1].split('x')]
    except (IndexError, ValueError):
        return False
    return name.startswith('tex1_') and name.endswith('.png') and (w, h) not in SCREEN_SIZES


def upscale(src, out, model=None, only=None, keep_screen=False):
    import time
    os.makedirs(out, exist_ok=True)
    names = sorted(f for f in os.listdir(src) if (wanted(f) or keep_screen and f.startswith('tex1_') and f.endswith('.png'))
                   and (not only or f in only))
    skipped = len([f for f in os.listdir(src) if f.startswith('tex1_')]) - len(names)
    up = Upscaler(model)
    t0, kinds = time.time(), {'natural': 0, 'graphic': 0}
    for i, f in enumerate(names, 1):
        dst = os.path.join(out, f)
        if os.path.exists(dst):
            continue
        img, k = up.hd(os.path.join(src, f)); kinds[k] += 1
        img.save(dst + '.part.png'); os.replace(dst + '.part.png', dst)
        if i % 20 == 0 or i == len(names):
            print(f'[hdmake] {i}/{len(names)} upscaled ({time.time() - t0:.0f} s)', flush=True)
    print(f'[hdmake] upscale: {len(names)} textures 4x ({kinds["graphic"]} graphics, {kinds["natural"]} natural), '
          f'{skipped} screen-sized pictures (movie frames / screen copies) left out')
    return len(names)


def pack(hd, gid, out, volume_mb=None):
    files = sorted(f for f in os.listdir(hd) if f.startswith('tex1_') and f.endswith('.png'))
    readme = (f'Sentinel HD textures for {gid} - made with tools/hdmake.py from the game\'s own textures (4x).\n'
              f'{len(files)} textures. Import: drag this pack onto the Sentinel window (all pieces of a split .7z).\n')
    if out.lower().endswith('.zip'):
        import zipfile
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
            z.writestr(f'{gid}/README.txt', readme)
            for f in files:
                z.write(os.path.join(hd, f), f'{gid}/{f}')
        print(f'[hdmake] pack: {out} ({os.path.getsize(out) / 2**20:.0f} MB, {len(files)} textures)')
        return [out]
    sys.path.insert(0, TOOLS)
    import sevenzip
    entries = [(f'{gid}', None), (f'{gid}/README.txt', readme.encode())] + [(f'{gid}/{f}', open(os.path.join(hd, f), 'rb').read()) for f in files]
    first = sevenzip.write_test_archive(out, entries, 'copy', int(volume_mb * 2**20) if volume_mb else None)
    parts = sorted(p for p in os.listdir(os.path.dirname(os.path.abspath(out))) if p.startswith(os.path.basename(out)))
    print(f'[hdmake] pack: {first} ({len(parts)} file(s), {len(files)} textures)')
    return [os.path.join(os.path.dirname(os.path.abspath(out)), p) for p in parts]


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2

    def opt(k, d=None):
        return a[a.index(k) + 1] if k in a else d
    if a[0] == 'dump' and len(a) > 3:
        return 0 if dump(a[1], a[2], a[3:]) else 1
    if a[0] == 'upscale' and len(a) > 2:
        only = set(opt('--only').split(',')) if opt('--only') else None
        return 0 if upscale(a[1], a[2], opt('--model'), only, '--keep-screen' in a) else 1
    if a[0] == 'disc' and len(a) > 2:
        return 0 if disc(a[1], a[2]) else 1
    if a[0] == 'pack' and len(a) > 3:
        v = opt('--volume')
        return 0 if pack(a[1], a[2], a[3], float(v) if v else None) else 1
    if a[0] == 'all' and len(a) > 3:
        game, work = a[1], a[2]
        gid = json.load(open(os.path.join(ROOT, 'games', game, 'game.json'))).get('id', game.upper())
        dump(game, os.path.join(work, 'dump'), [x for x in a[3:] if not x.startswith('--')])
        upscale(os.path.join(work, 'dump'), os.path.join(work, 'hd'), opt('--model'))
        pack(os.path.join(work, 'hd'), gid, os.path.join(work, f'{gid}_Sentinel_HD.7z'), float(opt('--volume', '25')))
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.path.insert(0, TOOLS)
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
