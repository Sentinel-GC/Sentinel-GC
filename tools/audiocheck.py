#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --clip --from --png --step --to env: -"""










import struct
import sys
import wave

import numpy as np


def load(path):
    w = wave.open(path, 'rb')
    rate, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    data = np.frombuffer(w.readframes(n), dtype='<i2').astype(np.float64)
    if ch == 2:
        data = data.reshape(-1, 2)
    else:
        data = np.stack([data, data], 1)
    return rate, data


def db(x):
    return 20 * np.log10(max(x, 1e-9) / 32768.0)


def analyse(rate, d, step):
    rows = []
    hop = int(rate * step)
    for s in range(0, len(d) - hop + 1, hop):
        seg = d[s:s + hop]
        l, r = seg[:, 0], seg[:, 1]
        rms_l, rms_r = np.sqrt(np.mean(l ** 2)), np.sqrt(np.mean(r ** 2))
        peak = np.max(np.abs(seg))
        clip = int(np.sum(np.abs(seg) >= 32767))
        corr = float(np.corrcoef(l, r)[0, 1]) if rms_l > 1 and rms_r > 1 else float('nan')
        m = (l + r) / 2
        spec = np.abs(np.fft.rfft(m * np.hanning(len(m))))
        f = np.fft.rfftfreq(len(m), 1 / rate)
        dom = f[np.argmax(spec[1:]) + 1] if spec[1:].max() > 0 else 0
        cen = float(np.sum(f * spec) / np.sum(spec)) if spec.sum() > 0 else 0
        dc = float(np.mean(m))
        rows.append((s / rate, db(rms_l), db(rms_r), peak, clip, corr, dom, cen, dc))
    return rows


def verdict(rows, total):
    if not rows:
        return 'EMPTY: no audio frames'
    loud = [r for r in rows if max(r[1], r[2]) > -60]
    clip = sum(r[4] for r in rows)
    out = []
    if not loud:
        out.append('SILENT (all below -60 dBFS)')
    if clip > 0.001 * total:
        out.append(f'CLIPPING ({clip} samples)')
    if any(abs(r[8]) > 2000 for r in rows):
        out.append('DC OFFSET')
    if loud and all(r[7] > 8000 for r in loud):
        out.append('HISS-LIKE (spectral centroid > 8 kHz everywhere: decoder garbage?)')
    if loud and np.std([max(r[1], r[2]) for r in loud]) < 0.3 and len(loud) > 4:
        out.append('CONSTANT LEVEL (a stuck tone or buzz?)')
    return 'verdict: ' + ('; '.join(out) if out else f'plausible ({len(loud)}/{len(rows)} steps with sound)')


def spectrogram_png(rate, d, out, t0, t1):
    from PIL import Image, ImageDraw
    m = d[int(t0 * rate):int(t1 * rate)].mean(1)
    n, hop = 1024, 256
    frames = max(1, (len(m) - n) // hop)
    W = min(frames, 1600)
    cols = np.linspace(0, frames - 1, W).astype(int)
    spec = np.array([np.abs(np.fft.rfft(m[c * hop:c * hop + n] * np.hanning(n))) for c in cols]).T
    spec = 20 * np.log10(spec + 1e-3)
    spec = np.clip((spec - spec.max() + 80) / 80, 0, 1)
    H = 256
    img = (spec[:H][::-1] * 255).astype(np.uint8)
    env_h = 100
    canvas = Image.new('RGB', (W, H + env_h + 14), (0, 0, 0))
    canvas.paste(Image.fromarray(img, 'L').convert('RGB').resize((W, H)), (0, env_h + 14))
    dr = ImageDraw.Draw(canvas)
    seg = np.array_split(np.abs(m), W)
    for x, s in enumerate(seg):
        h = int(env_h * (s.max() / 32768 if len(s) else 0))
        dr.line([(x, env_h - h), (x, env_h)], fill=(80, 200, 80))
    top_hz = rate / 2 * H / (n // 2)
    dr.text((4, env_h + 1), f'{t0:.1f}-{t1:.1f}s   waveform (top) / spectrogram 0-{top_hz/1000:.0f} kHz (bottom)',
            fill=(255, 255, 0))
    canvas.save(out)


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        sys.exit(2)
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    rate, d = load(a[0])
    t0, t1 = float(opt('--from', 0)), float(opt('--to', len(d) / rate))
    if opt('--clip'):
        w = wave.open(opt('--clip'), 'wb')
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(d[int(t0 * rate):int(t1 * rate)].astype('<i2').tobytes())
        w.close()
        print(f'wrote {opt("--clip")} ({t1 - t0:.1f}s)')
        return
    sel = d[int(t0 * rate):int(t1 * rate)]
    rows = analyse(rate, sel, float(opt('--step', 1.0)))
    print(f'{a[0]}: {rate} Hz, {len(d) / rate:.1f}s; showing {t0:.1f}-{t1:.1f}s')
    print('   time   L dBFS  R dBFS   peak  clip   corr   dom Hz  centroid')
    for t, l, r, pk, cl, co, dom, cen, dc in rows:
        print(f'{t + t0:7.1f}  {l:7.1f} {r:7.1f}  {pk:5.0f} {cl:5d}  {co:5.2f}  {dom:7.0f}  {cen:7.0f}')
    print(verdict(rows, sel.size))
    if opt('--png'):
        spectrogram_png(rate, d, opt('--png'), t0, t1)
        print(f'png: {opt("--png")}')


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__); sys.exit(0)
    import clierr; clierr.run(main)
