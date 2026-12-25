#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""



















import json
import os
import struct
import sys

MIN_SECS = 2.0
_OFFS = {}


def info(path):
    ""

    try:
        with open(path, 'rb') as f:
            h = f.read(0x30)
            if len(h) < 0x30 or h[:4] != b'THP\0':
                return None
            ver, maxbuf, maxaud = struct.unpack('>III', h[4:16])
            fps = struct.unpack('>f', h[16:20])[0]
            nfr, first_sz, dsz, comp_off, _offtab, first, last = struct.unpack('>IIIIIII', h[20:48])
            if not 1 <= nfr <= 10 ** 6 or not 1.0 <= fps <= 120.0 or comp_off < 0x30:
                return None
            f.seek(comp_off)
            c = f.read(0x14 + 0x40)
            n = struct.unpack('>I', c[0:4])[0]
            types = [t for t in c[4:20][:n] if t != 0xFF]
            p = comp_off + 0x14
            w = hh = 0; aud = None
            for t in types:
                f.seek(p)
                if t == 0:
                    w, hh = struct.unpack('>II', f.read(8)); p += 12 if ver >= 0x11000 else 8
                elif t == 1:
                    aud = struct.unpack('>III', f.read(12)); p += 16 if ver >= 0x11000 else 12
                else:
                    return None
            if not w or not hh:
                return None
            return {'version': ver, 'fps': fps, 'frames': nfr, 'w': w, 'h': hh, 'audio': aud, 'first': first,
                    'first_size': first_sz, 'comps': types}
    except (OSError, struct.error):
        return None


def frame_table(path):
    ""
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return [], []
    hit = _OFFS.get(path)
    if hit and hit[0] == mt:
        return hit[1], hit[2]
    inf = info(path)
    offs, sizes = [], []
    if inf:
        nc = len(inf['comps'])
        with open(path, 'rb') as f:
            off, sz, end = inf['first'], inf['first_size'], os.path.getsize(path)
            for _ in range(inf['frames']):
                if off + 8 + 4 * nc > end or sz <= 0:
                    break
                f.seek(off)
                b = f.read(8 + 4 * nc)
                nxt = struct.unpack('>I', b[0:4])[0]
                offs.append(off); sizes.append(list(struct.unpack(f'>{nc}I', b[8:8 + 4 * nc])))
                off += sz; sz = nxt
    _OFFS[path] = (mt, offs, sizes)
    return offs, sizes


def unstuff_fix(j):
    ""

    p = j.find(b'\xff\xda')
    if p < 0:
        return j
    ln = struct.unpack('>H', j[p + 2:p + 4])[0]
    s0 = p + 2 + ln
    end = j.rfind(b'\xff\xd9')
    scan = j[s0:end if end > s0 else len(j)]
    return j[:s0] + scan.replace(b'\xff', b'\xff\x00') + b'\xff\xd9'


def frame_jpeg(path, i):
    ""
    inf = info(path)
    offs, sizes = frame_table(path)
    if not inf or not 0 <= i < len(offs) or inf['comps'][0] != 0:
        return None
    nc = len(inf['comps'])
    with open(path, 'rb') as f:
        f.seek(offs[i] + 8 + 4 * nc)
        return unstuff_fix(f.read(sizes[i][0]))


def audio_pcm_chunks(path):
    ""
    import array
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import discmusic
    inf = info(path)
    if not inf or not inf['audio'] or 1 not in inf['comps']:
        return
    ch = inf['audio'][0]
    ai = inf['comps'].index(1)
    offs, sizes = frame_table(path)
    nc = len(inf['comps'])
    hist = None
    with open(path, 'rb') as f:
        for off, sz in zip(offs, sizes):
            pos = off + 8 + 4 * nc + sum(sz[:ai])
            f.seek(pos)
            a = f.read(sz[ai])
            if len(a) < 0x50:
                continue
            csz, ns = struct.unpack('>II', a[0:8])
            coefs = [list(struct.unpack('>16h', a[8 + 32 * c:40 + 32 * c])) for c in range(2)]
            hs = [list(struct.unpack('>hh', a[0x48 + 4 * c:0x4C + 4 * c])) for c in range(2)]
            if hist is None:
                hist = hs
            chans = [discmusic._dsp_decode(a[0x50 + csz * c:0x50 + csz * (c + 1)], ns, coefs[c], hs[c]) for c in range(ch)]
            out = array.array('h', [0]) * (ns * ch)
            for c in range(ch):
                out[c::ch] = array.array('h', chans[c][:ns] + [0] * (ns - len(chans[c])))
            if sys.byteorder != 'little':
                out.byteswap()
            yield out.tobytes()


def wav_stream(path):
    ""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import eamusic
    inf = info(path)
    if not inf or not inf['audio']:
        return 0, None
    ch, rate, ns = inf['audio']
    total = 44 + ns * 2 * ch

    def gen():
        yield eamusic.wav_header(ch, rate, ns)
        left = total - 44
        for chunk in audio_pcm_chunks(path):
            if left <= 0:
                break
            chunk = chunk[:left]; left -= len(chunk)
            yield chunk
        if left > 0:
            yield b'\0' * left
    return total, gen()


def _title(rel):
    base = os.path.splitext(os.path.basename(rel))[0]
    return base.replace('_', ' ').strip() or rel


def playlist(files):
    ""
    out = []
    for dp, dn, fn in os.walk(files):
        dn.sort()
        if dp[len(files):].count(os.sep) > 4:
            dn[:] = []; continue
        for f in sorted(fn):
            if not f.lower().endswith('.thp'):
                continue
            p = os.path.join(dp, f)
            inf = info(p)
            if not inf:
                continue
            secs = round(inf['frames'] / inf['fps'], 1)
            if secs < MIN_SECS:
                continue
            out.append({'file': os.path.relpath(p, files), 'title': _title(f), 'secs': secs, 'fps': round(inf['fps'], 3),
                        'frames': inf['frames'], 'w': inf['w'], 'h': inf['h'], 'sound': bool(inf['audio'])})
    return out


def main(a):
    if len(a) >= 2 and a[0] == 'list':
        L = playlist(a[1])
        print(json.dumps(L, indent=1))
        return 0 if L else 1
    if len(a) >= 5 and a[0] == 'frame':
        L = playlist(a[1])
        j = frame_jpeg(os.path.join(a[1], L[int(a[2])]['file']), int(a[3]))
        if not j:
            return 1
        open(a[4], 'wb').write(j)
        return 0
    if len(a) >= 4 and a[0] == 'audio':
        L = playlist(a[1])
        n, gen = wav_stream(os.path.join(a[1], L[int(a[2])]['file']))
        if not gen:
            return 1
        with open(a[3], 'wb') as f:
            for c in gen:
                f.write(c)
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
