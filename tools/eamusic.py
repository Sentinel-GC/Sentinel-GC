#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""
















import configparser
import json
import os
import struct
import sys

COEF = ((0, 0), (240, 0), (460, -208), (392, -220))


def _tags(b, p, end):
    ""
    out = {}
    while p < end:
        t = b[p]; p += 1
        if t == 0xFF:
            break
        if t in (0xFC, 0xFD, 0xFE):
            continue
        n = b[p]; p += 1
        out[t] = int.from_bytes(b[p:p + n], 'big') if n <= 8 else b[p:p + n]
        p += n
    return out


def info(path):
    with open(path, 'rb') as f:
        h = f.read(8)
        if len(h) < 8 or h[:4] != b'SCHl':
            return None
        size = struct.unpack('<I', h[4:])[0]
        b = h + f.read(size - 8)
    if b[8:10] != b'PT':
        return None
    t = _tags(b, 12, size)
    ch, rate, n, codec = t.get(0x82, 1), t.get(0x84, 22050), t.get(0x85, 0), t.get(0xA0, -1)
    return {'channels': ch, 'rate': rate, 'samples': n, 'codec': codec, 'header': size,
            'secs': round(n / rate, 2) if rate else 0}


def blocks(path):
    ""
    with open(path, 'rb') as f:
        while True:
            h = f.read(8)
            if len(h) < 8:
                return
            kind, size = h[:4], struct.unpack('<I', h[4:])[0]
            if size < 8:
                return
            body = f.read(size - 8)
            if kind == b'SCDl':
                yield body
            elif kind == b'SCEl':
                return


def _xa_frames(d, p, nframes, h1, h2, out):
    ""
    for _ in range(nframes):
        fi = d[p]
        c1, c2 = COEF[(fi >> 4) & 3]
        sh = (fi & 0x0F) + 8
        for k in range(14):
            byte = d[p + 1 + k]
            for nib in (byte >> 4, byte & 0x0F):
                s = ((nib << 28) - ((nib & 8) << 29)) >> sh
                s = (s + h1 * c1 + h2 * c2 + 0x80) >> 8
                s = 32767 if s > 32767 else -32768 if s < -32768 else s
                h2, h1 = h1, s
                out.append(s)
        p += 15
    return h1, h2


def pcm_chunks(path, skip=0):
    ""

    import array
    inf = info(path)
    if not inf or inf['codec'] != 0x0A:
        raise ValueError(f'{os.path.basename(path)}: not an EA-XA stream ({inf})')
    ch = inf['channels']
    for d in blocks(path):
        if len(d) < 4 + 4 * ch:
            continue
        ns = struct.unpack('>I', d[:4])[0]
        if skip >= ns:
            skip -= ns
            continue
        offs = struct.unpack(f'>{ch}I', d[4:4 + 4 * ch])
        base = 4 + 4 * ch
        nframes = (ns + 27) // 28
        chans = []
        for c in range(ch):
            p = base + offs[c]
            if p + 4 + nframes * 15 > len(d):
                break
            h1, h2 = struct.unpack('>hh', d[p:p + 4])
            s = []
            _xa_frames(d, p + 4, nframes, h1, h2, s)
            chans.append(s[:ns])
        if len(chans) != ch:
            continue
        a = array.array('h', [0]) * (ns * ch)
        for c in range(ch):
            a[c::ch] = array.array('h', chans[c])
        if sys.byteorder != 'little':
            a.byteswap()
        if skip:
            a = a[skip * ch:]; skip = 0
        yield a.tobytes()


def wav_header(ch, rate, frames):
    data = frames * ch * 2
    return (b'RIFF' + struct.pack('<I', 36 + data) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, ch, rate, rate * ch * 2, ch * 2, 16)
            + b'data' + struct.pack('<I', data))


def wav_stream(path):
    ""
    inf = info(path)
    total = 44 + inf['samples'] * inf['channels'] * 2

    def gen():
        yield wav_header(inf['channels'], inf['rate'], inf['samples'])
        left = total - 44
        for chunk in pcm_chunks(path):
            if left <= 0:
                break
            chunk = chunk[:left]; left -= len(chunk)
            yield chunk
        if left > 0:
            yield b'\0' * left
    return total, gen()


def playlist(music_dir):
    ""
    ini = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        ini.read(os.path.join(music_dir, 'music.ini'), encoding='latin-1')
    except configparser.Error:
        pass
    out = []
    n = ini.getint('music', 'numtunes', fallback=0) if ini.has_section('music') else 0
    names = [f'track{i}.asf' for i in range(n)] if n else sorted(
        (f for f in os.listdir(music_dir) if f.lower().endswith('.asf')), key=lambda s: (len(s), s))
    for i, f in enumerate(names):
        p = os.path.join(music_dir, f)
        if not os.path.exists(p):
            continue
        inf = info(p)
        if not inf or inf['codec'] != 0x0A:
            continue
        sec = f'track{i}'
        out.append({'file': f, 'title': ini.get(sec, 'name', fallback='').strip() or os.path.splitext(f)[0],
                    'artist': ini.get(sec, 'artist', fallback='').strip(), 'album': ini.get(sec, 'album', fallback='').strip(),
                    'secs': inf['secs']})
    return out


def main(a):
    if not a:
        print(__doc__); return 2
    if a[0] == 'info' and len(a) > 1:
        i = info(a[1]); print(json.dumps(i)); return 0 if i else 1
    if a[0] == 'decode' and len(a) > 2:
        n, g = wav_stream(a[1])
        with open(a[2], 'wb') as f:
            for c in g:
                f.write(c)
        print(f'eamusic: {a[2]} ({n} bytes)'); return 0
    if a[0] == 'playlist' and len(a) > 1:
        print(json.dumps(playlist(a[1]), indent=1)); return 0
    sys.stderr.write(f'eamusic.py: error: unknown command {a[0]!r} (see eamusic.py --help)\n'); return 2


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
