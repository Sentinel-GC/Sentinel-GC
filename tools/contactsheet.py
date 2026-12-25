#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --cols --crop --from --max --sheet --to --width env: -"""






import glob
import os
import re
import sys

from PIL import Image, ImageDraw


def num(path):
    m = re.findall(r'(\d+)', os.path.basename(path))
    return int(m[-1]) if m else 0


def make_sheet(out, inputs, cols=4, width=320, maxn=16, lo=None, hi=None, crop=None):
    files = []
    for p in inputs:
        if os.path.isdir(p):
            files += sorted(glob.glob(os.path.join(p, 'frame_*.png')) + glob.glob(os.path.join(p, 'snap_*.png')), key=num)
        else:
            files.append(p)
    files = [f for f in files if (lo is None or num(f) >= lo) and (hi is None or num(f) <= hi)]
    if len(files) > maxn:
        step = len(files) / maxn
        files = [files[int(i * step)] for i in range(maxn)]
    if not files:
        raise SystemExit('contactsheet: no frames')
    ims = []
    for f in files:
        im = Image.open(f).convert('RGB')
        if crop:
            im = im.crop(crop)
        h = int(im.height * width / im.width)
        ims.append(im.resize((width, h)))
    h = max(i.height for i in ims)
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * width, rows * h), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    for k, (im, f) in enumerate(zip(ims, files)):
        x, y = (k % cols) * width, (k // cols) * h
        sheet.paste(im, (x, y))
        d.rectangle([x, y, x + 52, y + 12], fill=(0, 0, 0))
        d.text((x + 2, y), str(num(f)), fill=(255, 255, 0))
    sheet.save(out)
    return files


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__)
        sys.exit(2)
    opts = {'cols': 4, 'width': 320, 'max': 16, 'from': None, 'to': None, 'crop': None}
    pos = []
    i = 0
    while i < len(a):
        if a[i].startswith('--'):
            k = a[i][2:]
            v = a[i + 1]
            opts[k] = tuple(int(x) for x in v.split(',')) if k == 'crop' else int(v)
            i += 2
        else:
            pos.append(a[i])
            i += 1
    files = make_sheet(pos[0], pos[1:], opts['cols'], opts['width'], opts['max'], opts['from'], opts['to'], opts['crop'])
    print(f'{pos[0]}: {len(files)} frames: ' + ' '.join(str(num(f)) for f in files))


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    import os as _o; sys.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); import clierr
    clierr.run(main)
