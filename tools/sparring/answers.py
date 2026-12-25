"""Part of Sentinel GC (see README.md). usage: options:  env: -"""







TOL = 4
BARS = [(200, 100, 50), (32, 224, 64), (48, 80, 240), (255, 255, 255)]


def rgb565(c):
    ""
    r, g, b = c[0] >> 3, c[1] >> 2, c[2] >> 3
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))


def intensity(c):
    ""
    y = int(0.257 * c[0] + 0.504 * c[1] + 0.098 * c[2] + 16 + 0.5)
    return (y, y, y)


def box(cs):
    ""
    return tuple(sum(c[k] for c in cs) // 4 for k in range(3))


def sp00_hello():
    cols = [(255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0), (255, 0, 255), (255, 0, 0), (0, 0, 255), (0, 0, 0)]
    return [(f'bar {i}', [(40 + 80 * i, y) for y in (10, 240, 470)], c, TOL) for i, c in enumerate(cols)]


def sp01_quads():
    q = [((40, 40, 280, 200), (200, 100, 50)), ((360, 40, 600, 200), (32, 224, 64)), ((40, 280, 280, 440), (48, 80, 240)),
         ((360, 280, 600, 440), (255, 255, 255))]
    out = []
    for i, ((x0, y0, x1, y1), c) in enumerate(q):
        out.append((f'quad {i} inside', [((x0 + x1) // 2, (y0 + y1) // 2), (x0 + 8, y0 + 8), (x1 - 9, y1 - 9)], c, TOL))
        out.append((f'quad {i} corners (exact pixels)', [(x0, y0), (x1 - 1, y0), (x0, y1 - 1), (x1 - 1, y1 - 1)], c, TOL))
        out.append((f'quad {i} edges outside', [(x0 - 1, y0), (x1, y0), (x0, y0 - 1), (x0, y1)], (32, 32, 32), TOL))
    return out


def sp04_copy():
    out = []
    for i, c in enumerate(BARS):
        out.append((f'RGB565 full, bar {i}', [(320 + 48 * i + 24, y) for y in (10, 64, 120)], rgb565(c), TOL))
        out.append((f'RGB565 half, bar {i}', [(320 + 24 * i + 12, y) for y in (165, 192, 220)], rgb565(c), TOL))
        out.append((f'I8 full, bar {i}', [(48 * i + 24, y) for y in (170, 224, 280)], intensity(c), TOL))
    out.append(('RGB565 full: stripes column for column', [(320 + 192 + 2 * k, 64) for k in range(8)], (255, 255, 255), TOL))
    out.append(('RGB565 full: stripes column for column (black)', [(320 + 193 + 2 * k, 64) for k in range(8)], (0, 0, 0), TOL))
    out.append(('RGB565 half: stripes box-filtered to one grey', [(320 + 96 + k, 192) for k in range(0, 32, 5)],
                rgb565(box([(255, 255, 255), (0, 0, 0), (255, 255, 255), (0, 0, 0)])), TOL))
    out.append(('I8 full: stripes', [(192 + 2 * k, 224) for k in range(8)], intensity((255, 255, 255)), TOL))
    out.append(('I8 full: stripes (black)', [(193 + 2 * k, 224) for k in range(8)], intensity((0, 0, 0)), TOL))
    out.append(('nothing outside the copies', [(600, 64), (300, 300), (500, 400)], (32, 32, 32), TOL))
    return out


def sp05_lights():
    ""


    amb, light = (40, 40, 40), (160, 120, 80)
    lit = lambda a: tuple(min(255, int(amb[k] + a * light[k] + 0.5)) for k in range(3))
    q = [((30, 60), lit(0), 'light off: ambient only'), ((180, 60), lit(1.0), 'diffuse N.L = 1'),
         ((330, 60), lit(0.5), 'diffuse N.L = 0.5'), ((480, 60), lit(0), 'diffuse, facing away: clamped to 0'),
         ((30, 260), lit(1.0), 'specular N.H = 1'), ((180, 260), lit(0.25), 'specular N.H = 0.5 -> 0.25'),
         ((330, 260), lit(0), 'specular, facing away from the light: 0')]
    out = []
    for (x0, y0), c, name in q:
        out.append((name, [(x0 + 60, y0 + 80), (x0 + 6, y0 + 6), (x0 + 113, y0 + 153)], c, TOL))
    out.append(('nothing where no quad is drawn', [(540, 340), (15, 30), (320, 240)], (32, 32, 32), TOL))
    return out


def sp02_ripple():
    ""


    def sq(texel):
        return texel // 8
    out = []

    for name, x0, ds, dt in (('Q0 plain', 64, 0, 0), ('Q1 +4 texels in s', 256, 4, 0), ('Q2 -4 texels in t', 448, 0, -4)):
        white, black = [], []
        for kx in range(8):
            for ky in range(8):
                for ox, oy in ((4, 4), (4, 12), (12, 4), (12, 12)):
                    px, py = x0 + 16 * kx + ox, 96 + 16 * ky + oy
                    tx, ty = (16 * kx + ox) // 2 + ds, (16 * ky + oy) // 2 + dt
                    if not (0 <= tx < 64 and 0 <= ty < 64) or tx % 8 in (0, 7) or ty % 8 in (0, 7):
                        continue
                    (white if (sq(tx) + sq(ty)) & 1 else black).append((px, py))
        out.append((f'{name}: white squares', white, (255, 255, 255), TOL))
        out.append((f'{name}: black squares', black, (0, 0, 0), TOL))
    out.append(('nothing outside the quads', [(30, 300), (220, 160), (620, 400)], (32, 32, 32), TOL))
    return out


def sp06_clock():
    ""


    out = []
    for row, name in ((0, 'time base ticks per frame'), (1, 'decrementer ticks per frame'), (2, 'reference bar (drawn)')):
        y0 = 60 + row * 140
        ys = (y0 + 10, y0 + 40, y0 + 70)
        out.append((f'{name}: long enough (white at 316)', [(x, y) for x in (100, 316) for y in ys], (255, 255, 255), TOL))
        out.append((f'{name}: not too long (black at 324)', [(x, y) for x in (324, 500) for y in ys], (0, 0, 0), TOL))
    out.append(('background between the bars', [(320, 170), (320, 310), (320, 450)], (32, 32, 32), TOL))
    return out


def sp07_irq():
    ""



    out = []
    for row, name in ((0, 'DI0 (line 1) raised'), (1, 'DI1 (line 264) raised'), (2, 'DI2 (line 263, second half) raised')):
        y0 = 40 + row * 110
        ys = (y0 + 10, y0 + 35, y0 + 60)
        out.append((f'{name}: enough (white at 312)', [(x, y) for x in (100, 312) for y in ys], (255, 255, 255), TOL))
        out.append((f'{name}: not too many (black at 328)', [(x, y) for x in (328, 500) for y in ys], (0, 0, 0), TOL))
    out.append(('DI0 and DI2 never raised together (bar 4 empty)', [(x, y) for x in (8, 100, 312) for y in (380, 405, 430)],
                (0, 0, 0), TOL))
    out.append(('background between the bars', [(320, 125), (320, 235), (320, 345)], (32, 32, 32), TOL))
    return out


CPU_DRAWN = {'sp00_hello', 'sp06_clock', 'sp07_irq'}


TESTS = {'sp00_hello': (sp00_hello, 'xfb-cpu-drawn'), 'sp01_quads': (sp01_quads, 'gfx-basic'),
         'sp04_copy': (sp04_copy, 'gfx-screen-copies-to-textures-efb-copy'), 'sp05_lights': (sp05_lights, 'gfx-lighting'),
         'sp02_ripple': (sp02_ripple, 'gfx-indirect-textures'), 'sp06_clock': (sp06_clock, 'timing-clock'), 'sp07_irq': (sp07_irq, 'timing-interrupts')}


def judge(test, img):
    ""
    rows, ok_all = [], True
    for name, pts, want, tol in TESTS[test][0]():
        worst, got = 0, None
        for p in pts:
            px = img.getpixel(p)[:3]
            d = max(abs(px[k] - want[k]) for k in range(3))
            if d >= worst:
                worst, got = d, px
        ok = worst <= tol
        ok_all &= ok
        rows.append((name, ok, worst, got, want))
    return ok_all, rows
