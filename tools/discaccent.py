"""Part of Sentinel GC (see README.md). usage: options:  env: -"""











import colorsys
import json
import os
import sys

DARK_INK, WHITE_INK = (13, 24, 22), (255, 255, 255)
PANEL = (58, 42, 29)
FALLBACK_DARK = {'bg': '#111111', 'ink': '#ffffff', 'check': '#d8d2c8', 'edge': True, 'kind': 'dark'}
FALLBACK_LIGHT = {'bg': '#f4f1ec', 'ink': '#111111', 'check': '#f4f1ec', 'edge': False, 'kind': 'light'}


def _lum(c):
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _hex(c):
    return '#%02x%02x%02x' % tuple(int(round(v)) for v in c)


def ring_pixels(w, h, rgba, step=None):
    ""
    step = step or max(1, min(w, h) // 80)
    out = []
    cx, cy, R = w / 2.0, h / 2.0, min(w, h) / 2.0
    for y in range(0, h, step):
        for x in range(0, w, step):
            q = 4 * (y * w + x)
            if rgba[q + 3] < 200:
                continue
            rr = ((x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2) ** 0.5 / R
            if 0.42 <= rr <= 0.95:
                out.append((rgba[q], rgba[q + 1], rgba[q + 2]))
    return out


def accent_from_pixels(px):
    if not px:
        return dict(FALLBACK_DARK)
    bins = {}
    for c in px:
        h, l, s = colorsys.rgb_to_hls(*(v / 255.0 for v in c))
        if l > 0.9 or l < 0.08 or s < 0.25:
            continue
        bins.setdefault(int(h * 18) % 18, []).append(c)
    big = max(bins.values(), key=len) if bins else []
    if len(big) < 0.15 * len(px):
        light = sum(colorsys.rgb_to_hls(*(v / 255.0 for v in c))[1] for c in px) / len(px)
        return dict(FALLBACK_LIGHT if light >= 0.5 else FALLBACK_DARK)
    med = tuple(sorted(c[i] for c in big)[len(big) // 2] for i in range(3))
    h, l, s = colorsys.rgb_to_hls(*(v / 255.0 for v in med))
    s = max(s, 0.45)
    for step in range(40):
        for sign in (1, -1):
            L = min(0.85, max(0.2, l + sign * step * 0.015))
            c = tuple(v * 255 for v in colorsys.hls_to_rgb(h, L, s))
            for ink in (DARK_INK, WHITE_INK):
                if contrast(c, ink) >= 4.5 and contrast(c, PANEL) >= 1.8:
                    return {'bg': _hex(c), 'ink': _hex(ink), 'check': _hex(c), 'edge': False, 'kind': 'colour'}
    light = sum(colorsys.rgb_to_hls(*(v / 255.0 for v in c))[1] for c in px) / len(px)
    return dict(FALLBACK_LIGHT if light >= 0.5 else FALLBACK_DARK)


def rect_pixels(w, h, rgba, step=None):
    ""

    step = step or max(1, min(w, h) // 80)
    out = []
    for y in range(int(h * 0.05), int(h * 0.95), step):
        for x in range(int(w * 0.05), int(w * 0.95), step):
            q = 4 * (y * w + x)
            if rgba[q + 3] >= 200:
                out.append((rgba[q], rgba[q + 1], rgba[q + 2]))
    return out


def accent(png, shape='ring'):
    import discicon
    img = discicon.png_rgba(png)
    if not img:
        return None
    w, h, rgba = img
    return accent_from_pixels(rect_pixels(w, h, rgba) if shape == 'rect' else ring_pixels(w, h, rgba))


def for_game(disc_png, cache_json, shape='ring'):
    ""
    try:
        mt = int(os.path.getmtime(disc_png))
    except OSError:
        return None
    try:
        c = json.load(open(cache_json, encoding='utf-8'))
        if c.get('src_mtime') == mt and c.get('v') == 1 and c.get('shape', 'ring') == shape:
            return c.get('accent')
    except (OSError, ValueError):
        pass
    try:
        a = accent(open(disc_png, 'rb').read(), shape)
    except OSError:
        a = None
    try:
        json.dump({'v': 1, 'src_mtime': mt, 'accent': a, 'shape': shape}, open(cache_json, 'w', encoding='utf-8'))
    except OSError:
        pass
    return a


def main():
    a = sys.argv[1:]
    if len(a) != 2 or a[0] != 'show':
        print(__doc__); return 2
    print(json.dumps(accent(open(a[1], 'rb').read())))
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main())
