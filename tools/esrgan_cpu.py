#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --depth --filter --selftest --sparse env: -"""















import os
import struct
import sys
import time

DEFAULT = '/home/user/upscayl/resources/models/upscayl-standard-4x'


def load(param, binf):
    ""
    import numpy as np
    lines = open(param).read().split('\n')[2:]
    raw = open(binf, 'rb').read(); off = 0
    layers = []
    for ln in lines:
        t = ln.split()
        if not t:
            continue
        typ, ni, no = t[0], int(t[2]), int(t[3])
        ins, outs = t[4:4 + ni], t[4 + ni:4 + ni + no]
        kv = dict(p.split('=', 1) for p in t[4 + ni + no:])
        L = dict(typ=typ, ins=ins, outs=outs, kv=kv)
        if typ == 'Convolution':
            O, n = int(kv['0']), int(kv['6'])
            tag = struct.unpack_from('<I', raw, off)[0]; off += 4
            if tag == 0x01306B47:
                w = np.frombuffer(raw, '<f2', n, off).astype(np.float32); off += n * 2; off += (-off) % 4
            elif tag == 0:
                w = np.frombuffer(raw, '<f4', n, off).copy(); off += n * 4
            else:
                raise ValueError(f'unknown weight tag {tag:#x}')
            L['b'] = np.frombuffer(raw, '<f4', O, off).copy() if kv.get('5', '0') == '1' else np.zeros(O, np.float32)
            off += O * 4 if kv.get('5', '0') == '1' else 0
            L['w'] = w.reshape(O, -1); L['act'] = kv.get('9', '0')
            L['slope'] = float(kv['-23310'].split(',')[1]) if '-23310' in kv else 0.0
        elif typ not in ('Input', 'Split', 'Concat', 'Eltwise', 'BinaryOp', 'Interp'):
            raise ValueError(f'layer type {typ} not supported (ESRGAN graphs only)')
        layers.append(L)
    if off != len(raw):
        raise ValueError(f'model weights: read {off} of {len(raw)} bytes - not this graph')
    return layers


def run(layers, x):
    ""
    import numpy as np
    blobs = {'data': x}
    for L in layers:
        t = L['typ']
        if t == 'Input':
            continue
        a = [blobs[i] for i in L['ins']]
        if t == 'Convolution':
            C, H, W = a[0].shape
            xp = np.pad(a[0], ((0, 0), (1, 1), (1, 1)))
            cols = np.stack([xp[:, dy:dy + H, dx:dx + W] for dy in range(3) for dx in range(3)], 1).reshape(C * 9, H * W)
            r = (L['w'] @ cols).reshape(-1, H, W) + L['b'][:, None, None]
            if L['act'] == '2':
                r = np.where(r > 0, r, r * L['slope'])
            elif L['act'] == '1':
                r = np.maximum(r, 0)
        elif t == 'Split':
            for o in L['outs']:
                blobs[o] = a[0]
            continue
        elif t == 'Concat':
            r = np.concatenate(a, 0)
        elif t == 'Eltwise':
            c = [float(v) for v in L['kv']['-23301'].split(',')[1:]] if '-23301' in L['kv'] else [1.0] * len(a)
            r = sum(ci * ai for ci, ai in zip(c, a))
        elif t == 'BinaryOp':
            r = a[0] + a[1]
        else:
            r = a[0].repeat(2, 1).repeat(2, 2)
        blobs[L['outs'][0]] = r
    return blobs[layers[-1]['outs'][0]]


def upscale_rgba(layers, rgba):
    import numpy as np
    from PIL import Image
    y = run(layers, rgba[..., :3].astype(np.float32).transpose(2, 0, 1) / 255)
    out = (np.clip(y, 0, 1).transpose(1, 2, 0) * 255 + 0.5).astype(np.uint8)
    a = np.asarray(Image.fromarray(rgba[..., 3]).resize((out.shape[1], out.shape[0]), Image.BICUBIC))
    return np.dstack([out, a])


def selftest():
    import tempfile
    import numpy as np
    d = tempfile.mkdtemp(prefix='esrgan_selftest_')
    p, b = os.path.join(d, 'm.param'), os.path.join(d, 'm.bin')
    open(p, 'w').write('7767517\n4 4\nInput in 0 1 data\nConvolution c0 1 1 data x 0=3 1=3 5=1 6=81\n'
                       'Interp up 1 1 x y 0=1 1=2.0 2=2.0\nConvolution c1 1 1 y output 0=3 1=3 5=1 6=81\n')
    w = np.zeros((3, 3, 3, 3), np.float32)
    for c in range(3):
        w[c, c, 1, 1] = 1.0
    open(b, 'wb').write(b''.join(struct.pack('<I', 0) + w.tobytes() + np.zeros(3, np.float32).tobytes() for _ in range(2)))
    L = load(p, b)
    x = np.random.RandomState(1).rand(3, 4, 5).astype(np.float32)
    y = run(L, x)
    bad = int(y.shape != (3, 8, 10)) + int(not np.allclose(y[:, ::2, ::2], x))
    print(f'esrgan_cpu selftest: {"FAIL" if bad else "PASS"} ({bad} wrong)')
    return 1 if bad else 0


def main():
    a = sys.argv[1:]
    if '--selftest' in a:
        return selftest()
    opts = dict(zip(a[::2], a[1::2]))
    if '-i' not in opts or '-o' not in opts:
        print(__doc__); return 2
    import numpy as np
    from PIL import Image
    m = os.environ.get('ESRGAN_MODEL') or DEFAULT
    if not os.path.exists(m + '.param'):
        print(f'esrgan_cpu: no model at {m}.param - see esrgan_cpu.py --help (git clone upscayl)'); return 1
    layers = load(m + '.param', m + '.bin')
    os.makedirs(opts['-o'], exist_ok=True)
    names = sorted(f for f in os.listdir(opts['-i']) if f.lower().endswith('.png'))
    t0 = time.time()
    for i, f in enumerate(names, 1):
        im = np.asarray(Image.open(os.path.join(opts['-i'], f)).convert('RGBA'))
        Image.fromarray(upscale_rgba(layers, im)).save(os.path.join(opts['-o'], f))
        print(f'[esrgan] {i}/{len(names)} {f} ({time.time() - t0:.0f} s)', flush=True)
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
