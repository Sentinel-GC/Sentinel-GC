#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""



















import json
import math
import os
import re
import struct
import sys

MIN_SECS = 30.0
CHUNK = 4096


def _clamp(v):
    return -32768 if v < -32768 else 32767 if v > 32767 else v



def hps_info(path):
    ""
    try:
        with open(path, 'rb') as f:
            h = f.read(0x80)
            if len(h) < 0x80 or h[:8] != b' HALPST\0':
                return None
            rate, ch = struct.unpack('>II', h[8:16])
            if ch not in (1, 2) or not 8000 <= rate <= 48000:
                return None
            coefs = [list(struct.unpack('>16h', h[0x20 + 0x38 * c:0x40 + 0x38 * c])) for c in range(ch)]
            size = os.path.getsize(path)
            blocks, seen, off = [], set(), 0x80
            while 0x80 <= off < size and off not in seen and len(blocks) < 100000:
                seen.add(off)
                f.seek(off)
                bh = f.read(0x20)
                if len(bh) < 0x20:
                    break
                dsize, end_nib, nxt = struct.unpack('>III', bh[:12])
                if dsize == 0 or off + 0x20 + dsize > size:
                    break
                blocks.append((off, dsize, end_nib))
                if nxt == 0xFFFFFFFF or nxt <= off:
                    break
                off = nxt
    except OSError:
        return None
    if not blocks:
        return None
    frames = sum(_nibbles_to_samples(e + 1) for _, _, e in blocks)
    return {'rate': rate, 'channels': ch, 'blocks': blocks, 'coefs': coefs, 'frames': frames}


def _nibbles_to_samples(n):
    whole, rest = divmod(n, 16)
    return whole * 14 + (rest - 2 if rest > 2 else 0)


def _dsp_decode(data, nsamp, coefs, hist):
    out, h1, h2 = [], hist[0], hist[1]
    p = 0
    while len(out) < nsamp and p + 8 <= len(data):
        ps = data[p]
        c1, c2 = coefs[2 * ((ps >> 4) & 7)], coefs[2 * ((ps >> 4) & 7) + 1]
        scale = 1 << (ps & 15)
        for k in range(14):
            b = data[p + 1 + k // 2]
            n = (b >> 4) if k % 2 == 0 else (b & 15)
            if n >= 8:
                n -= 16
            s = _clamp((n * scale * 2048 + 1024 + c1 * h1 + c2 * h2) >> 11)
            h2, h1 = h1, s
            out.append(s)
            if len(out) >= nsamp:
                break
        p += 8
    hist[0], hist[1] = h1, h2
    return out


def hps_pcm_chunks(path, skip=0):
    ""
    import array
    inf = hps_info(path)
    if not inf:
        return
    ch = inf['channels']
    hist = [[0, 0] for _ in range(ch)]
    done = 0
    with open(path, 'rb') as f:
        for off, dsize, end_nib in inf['blocks']:
            n = _nibbles_to_samples(end_nib + 1)
            if done + n <= skip:
                done += n; continue
            f.seek(off)
            b = f.read(0x20 + dsize)
            per = dsize // ch
            chans = []
            for c in range(ch):
                ps, h1, h2 = struct.unpack('>Hhh', b[0x0C + 8 * c:0x12 + 8 * c])
                if done == skip or not chans:
                    hist[c] = [h1, h2]
                chans.append(_dsp_decode(b[0x20 + per * c:0x20 + per * (c + 1)], n, inf['coefs'][c], hist[c]))
            a = array.array('h', [0]) * (n * ch)
            for c in range(ch):
                a[c::ch] = array.array('h', chans[c][:n] + [0] * (n - len(chans[c])))
            if done < skip:
                del a[:(skip - done) * ch]
            done += n
            if sys.byteorder != 'little':
                a.byteswap()
            yield a.tobytes()








AFC_COEFS = ((0, 0), (2048, 0), (0, 2048), (1024, 1024), (4096, -2048), (3584, -1536), (3072, -1024), (4608, -2560),
             (4200, -2248), (4800, -2300), (5120, -3072), (2048, -2048), (1024, -1024), (-1024, 1024), (-1024, 0), (-2048, 0))


def ast_info(path):
    ""
    try:
        with open(path, 'rb') as f:
            h = f.read(0x40)
            if len(h) < 0x40 or h[:4] != b'STRM':
                return None
            fmt, bits, ch = struct.unpack('>HHH', h[8:14])
            rate, ns = struct.unpack('>II', h[0x10:0x18])
            if fmt not in (0, 1) or bits != 16 or not 1 <= ch <= 8 or not 4000 <= rate <= 96000:
                return None
            blocks, off, end = [], 0x40, os.path.getsize(path)
            while off + 0x20 <= end:
                f.seek(off)
                b = f.read(0x20)
                if b[:4] != b'BLCK':
                    break
                bs = struct.unpack('>I', b[4:8])[0]
                if not bs or off + 0x20 + bs * ch > end:
                    break
                blocks.append((off, bs))
                off += 0x20 + bs * ch
            return {'fmt': fmt, 'rate': rate, 'channels': ch, 'frames': ns, 'blocks': blocks} if blocks else None
    except OSError:
        return None


def _afc_decode(data, hist):
    out, h1, h2 = [], hist[0], hist[1]
    for p in range(0, len(data) - 8, 9):
        hb = data[p]
        scale, (c1, c2) = 1 << (hb >> 4), AFC_COEFS[hb & 15]
        for k in range(16):
            b = data[p + 1 + k // 2]
            n = (b >> 4) if k % 2 == 0 else (b & 15)
            if n >= 8:
                n -= 16
            s = _clamp(((n * scale) << 11) + c1 * h1 + c2 * h2 >> 11)
            h2, h1 = h1, s
            out.append(s)
    hist[0], hist[1] = h1, h2
    return out


def ast_pcm_chunks(path, skip=0):
    ""
    import array
    inf = ast_info(path)
    if not inf:
        return
    ch, done, left = inf['channels'], 0, inf['frames']
    hist = [[0, 0] for _ in range(ch)]
    with open(path, 'rb') as f:
        for off, bs in inf['blocks']:
            if left <= 0:
                break
            n = bs // 2 if inf['fmt'] == 1 else bs // 9 * 16
            n = min(n, left)
            if done + n <= skip and inf['fmt'] == 1:
                done += n; left -= n; continue
            f.seek(off)
            b = f.read(0x20 + bs * ch)
            chans = []
            for c in range(ch):
                d = b[0x20 + bs * c:0x20 + bs * (c + 1)]
                if inf['fmt'] == 1:
                    a = array.array('h'); a.frombytes(d[:2 * n])
                    if sys.byteorder == 'little':
                        a.byteswap()
                    chans.append(list(a))
                else:
                    chans.append(_afc_decode(d, hist[c])[:n])
            a = array.array('h', [0]) * (n * ch)
            for c in range(ch):
                a[c::ch] = array.array('h', chans[c][:n] + [0] * (n - len(chans[c])))
            if done < skip:
                del a[:max(0, skip - done) * ch]
            done += n; left -= n
            if sys.byteorder != 'little':
                a.byteswap()
            if len(a):
                yield a.tobytes()






def dsp_header(b):
    ""
    if len(b) < 0x60:
        return None
    ns, nn, rate = struct.unpack('>III', b[0:12])
    fmt = struct.unpack('>H', b[0x0E:0x10])[0]
    if fmt != 0 or not 4000 <= rate <= 96000 or not ns or nn < ns or nn > ns * 2 + 64:
        return None
    coefs = list(struct.unpack('>16h', b[0x1C:0x3C]))
    h1, h2 = struct.unpack('>hh', b[0x40:0x44])
    return ns, nn, rate, coefs, h1, h2


def dsp_pcm_chunks(paths, skip=0):
    ""
    import array
    hs, datas = [], []
    for p in paths:
        with open(p, 'rb') as f:
            b = f.read()
        h = dsp_header(b[:0x60])
        if not h:
            return
        hs.append(h); datas.append(b[0x60:])
    ns = min(h[0] for h in hs)
    hist = [[h[4], h[5]] for h in hs]
    per = CHUNK // 14 * 14
    for start in range(0, ns, per):
        n = min(per, ns - start)
        chans = [_dsp_decode(datas[c][start // 14 * 8:(start + n + 13) // 14 * 8], n, hs[c][3], hist[c]) for c in range(len(hs))]
        if start + n <= skip:
            continue
        a = array.array('h', [0]) * (n * len(hs))
        for c in range(len(hs)):
            a[c::len(hs)] = array.array('h', chans[c][:n] + [0] * (n - len(chans[c])))
        if start < skip:
            del a[:(skip - start) * len(hs)]
        if sys.byteorder != 'little':
            a.byteswap()
        yield a.tobytes()


def _dsp_pair(fn):
    ""
    import re
    pairs, alone = {}, []
    for f in fn:
        m = re.match(r'(.*?)[_ -]?([LR])\.dsp$', f, re.I)
        if m:
            pairs.setdefault(m.group(1).lower(), {})[m.group(2).upper()] = f
        else:
            alone.append(f)
    out = []
    for k, v in sorted(pairs.items()):
        if 'L' in v and 'R' in v:
            out.append((v['L'], v['R']))
        else:
            alone += list(v.values())
    return out + [(f,) for f in sorted(alone)]



def adx_header(b):
    ""
    if len(b) < 0x14 or b[0] != 0x80 or b[1] != 0:
        return None
    doff = struct.unpack('>H', b[2:4])[0] + 4
    enc, fsz, bits, ch = b[4], b[5], b[6], b[7]
    rate, samples = struct.unpack('>II', b[8:16])
    cut = struct.unpack('>H', b[16:18])[0]
    if enc != 3 or fsz != 18 or bits != 4 or ch not in (1, 2) or not 8000 <= rate <= 48000 or not samples:
        return None
    if doff >= 6 and b[doff - 6:doff] != b'(c)CRI' and len(b) >= doff:
        return None
    a = math.sqrt(2.0) - math.cos(2.0 * math.pi * cut / rate)
    bb = math.sqrt(2.0) - 1.0
    c = (a - math.sqrt((a + bb) * (a - bb))) / bb
    return doff, ch, rate, samples, int(math.floor(c * 8192)), int(math.floor(-c * c * 4096))


def adx_pcm_chunks(path, offset, size, skip=0):
    import array
    with open(path, 'rb') as f:
        f.seek(offset)
        head = f.read(min(size, 0x800))
        h = adx_header(head)
        if not h:
            return
        doff, ch, rate, samples, k1, k2 = h
        hist = [[0, 0] for _ in range(ch)]
        fb = 18 * ch
        first = min(skip // 32, samples // 32)
        f.seek(offset + doff + first * fb)
        done, left = first * 32, size - doff - first * fb
        while done < samples and left >= fb:
            nf = min(CHUNK // 32, left // fb)
            b = f.read(nf * fb)
            left -= len(b)
            nf = len(b) // fb
            if not nf:
                break
            a = array.array('h', [0]) * (nf * 32 * ch)
            for fr in range(nf):
                for c in range(ch):
                    p = fr * fb + 18 * c
                    scale = struct.unpack('>H', b[p:p + 2])[0]
                    if scale & 0x8000:
                        nf = fr; break
                    h1, h2 = hist[c]
                    for k in range(32):
                        v = b[p + 2 + k // 2]
                        n = (v >> 4) if k % 2 == 0 else (v & 15)
                        if n >= 8:
                            n -= 16
                        s = _clamp(n * scale + ((k1 * h1 + k2 * h2) >> 12))
                        h2, h1 = h1, s
                        a[(fr * 32 + k) * ch + c] = s
                    hist[c] = [h1, h2]
                else:
                    continue
                break
            n = min(nf * 32, samples - done)
            del a[n * ch:]
            if done < skip:
                del a[:max(0, skip - done) * ch]
            done += nf * 32
            if sys.byteorder != 'little':
                a.byteswap()
            if len(a):
                yield a.tobytes()
            if nf * fb < len(b):
                break


def afs_entries(path):
    ""
    try:
        with open(path, 'rb') as f:
            h = f.read(8)
            if h[:4] != b'AFS\0':
                return []
            n = struct.unpack('<I', h[4:8])[0]
            if not 0 < n < 100000:
                return []
            toc = f.read(8 * (n + 1))
            ents = [struct.unpack('<II', toc[8 * i:8 * i + 8]) for i in range(n)]
            names = [''] * n
            doff, dsz = struct.unpack('<II', toc[8 * n:8 * n + 8]) if len(toc) >= 8 * (n + 1) else (0, 0)
            if doff and dsz >= 0x30 * n and doff + dsz <= os.path.getsize(path):
                f.seek(doff)
                d = f.read(0x30 * n)
                names = [d[0x30 * i:0x30 * i + 32].split(b'\0')[0].decode('latin-1') for i in range(n)]
            return [(o, s, names[i]) for i, (o, s) in enumerate(ents)]
    except OSError:
        return []
















SSD_RATE = 32000
_IMA_STEP = (7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130,
             143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166,
             1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132,
             7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767)
_IMA_NEXT = (-1, -1, -1, -1, 2, 4, 6, 8) * 2
_IMA_DELTA = None


def _ima_tables():
    ""
    global _IMA_DELTA
    if _IMA_DELTA is None:
        d = []
        for i, s in enumerate(_IMA_STEP):
            row = []
            for n in range(16):
                v = (s >> 3) + ((s >> 2) if n & 1 else 0) + ((s >> 1) if n & 2 else 0) + (s if n & 4 else 0)
                row.append((-v if n & 8 else v, min(88, max(0, i + _IMA_NEXT[n]))))
            d.append(row)
        _IMA_DELTA = d
    return _IMA_DELTA


def _ima_decode(data, state):
    ""
    tab = _ima_tables()
    p, i = state
    out = []
    add = out.append
    for x in data:
        d, i = tab[i][x >> 4]
        p += d
        p = 32767 if p > 32767 else -32768 if p < -32768 else p
        add(p)
        d, i = tab[i][x & 15]
        p += d
        p = 32767 if p > 32767 else -32768 if p < -32768 else p
        add(p)
    state[0], state[1] = p, i
    return out


def ssd_info(path):
    ""

    smf = None
    for ext in ('.smf', '.SMF'):
        if os.path.exists(path[:-4] + ext):
            smf = path[:-4] + ext
    if not smf:
        return None
    try:
        b = open(smf, 'rb').read(1 << 20)
        size = os.path.getsize(path)
    except OSError:
        return None
    if len(b) < 20:
        return None
    n1, n2, o1, o2 = struct.unpack('>4I', b[:16])
    if o1 != 0x14 or o2 != o1 + 52 * n1 or len(b) != o2 + 32 * n2 or not n1 or size < 4096:
        return None
    marks = []
    for k in range(n1):
        e = b[o1 + 52 * k:o1 + 52 * k + 52]
        pos, two = struct.unpack('>I', e[4:8])[0], struct.unpack('>I', e[12:16])[0]
        i0, p0, i1, p1 = struct.unpack('>HhHh', e[44:52])
        if two != 2:
            return None
        fr = pos // 4
        if pos % 8 == 0 and fr < size and i0 >> 8 <= 88 and i1 >> 8 <= 88:
            marks.append((fr, [[p0, i0 >> 8], [p1, i1 >> 8]]))
    return {'rate': SSD_RATE, 'channels': 2, 'frames': size - size % 2, 'marks': sorted(marks, key=lambda m: m[0])}


def ssd_check(path):
    ""

    inf = ssd_info(path)
    m = next((m for m in (inf or {}).get('marks', []) if 0 < m[0] <= 4 << 20), None)
    if not m:
        return None
    with open(path, 'rb') as f:
        b = f.read(m[0])
    return all(_ima_decode(b[c::2], st := [0, 0]) is not None and st == m[1][c] for c in (0, 1))


def ssd_pcm_chunks(path, skip=0):
    ""
    import array
    inf = ssd_info(path)
    if not inf:
        return
    start, st = 0, [[0, 0], [0, 0]]
    for fr, s in inf['marks']:
        if fr <= skip:
            start, st = fr, [list(s[0]), list(s[1])]
    per = CHUNK - CHUNK % 2
    with open(path, 'rb') as f:
        f.seek(start)
        pos = start
        while pos < inf['frames']:
            b = f.read(min(per, inf['frames'] - pos))
            if len(b) < 2:
                break
            b = b[:len(b) - len(b) % 2]
            n = len(b)
            L = _ima_decode(b[0::2], st[0]); R = _ima_decode(b[1::2], st[1])
            if pos + n > skip:
                a = array.array('h', [0]) * (n * 2)
                a[0::2] = array.array('h', L); a[1::2] = array.array('h', R)
                if pos < skip:
                    del a[:(skip - pos) * 2]
                if sys.byteorder != 'little':
                    a.byteswap()
                yield a.tobytes()
            pos += n



def _title(name):
    base = os.path.splitext(os.path.basename(name))[0]
    return base.replace('_', ' ').strip() or name


def playlist(files):
    ""

    songs = []
    for dp, dn, fn in os.walk(files):
        dn.sort()
        if dp[len(files):].count(os.sep) > 5:
            dn[:] = []; continue
        for f in sorted(fn):
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, files)
            low = f.lower()
            if low.endswith('.ast'):
                inf = ast_info(p)
                if inf:
                    songs.append({'file': rel, 'kind': 'ast', 'offset': 0, 'size': os.path.getsize(p), 'rate': inf['rate'],
                                  'channels': inf['channels'], 'frames': inf['frames'], 'title': _title(f.split('.')[0] + '.ast'), 'artist': ''})
                continue
            if low.endswith('.ssd'):
                inf = ssd_info(p)
                if inf:
                    num = re.sub(r'\D+', ' ', os.path.splitext(f)[0]).split()
                    songs.append({'file': rel, 'kind': 'ssd', 'offset': 0, 'size': os.path.getsize(p), 'rate': inf['rate'], 'channels': 2,
                                  'frames': inf['frames'], 'title': f'Music {int(num[-1])}' if num else _title(f), 'artist': '',
                                  '_n': int(num[-1]) if num else 0})
                continue
            if low.endswith('.hps'):
                inf = hps_info(p)
                if inf:
                    songs.append({'file': rel, 'kind': 'hps', 'offset': 0, 'size': os.path.getsize(p), 'rate': inf['rate'],
                                  'channels': inf['channels'], 'frames': inf['frames'], 'title': _title(f), 'artist': ''})
            elif low.endswith('.afs') or low.endswith('.adx'):
                ents = afs_entries(p) if low.endswith('.afs') else [(0, os.path.getsize(p), f)]
                with open(p, 'rb') as fh:
                    for i, (o, s, nm) in enumerate(ents):
                        fh.seek(o)
                        h = adx_header(fh.read(min(s, 0x800)))
                        if h:
                            songs.append({'file': rel, 'kind': 'adx', 'offset': o, 'size': s, 'rate': h[2], 'channels': h[1],
                                          'frames': h[3], 'title': _title(nm) if nm else f'{_title(f)} {i + 1}', 'artist': ''})
        dsps = [f for f in fn if f.lower().endswith('.dsp')]
        for grp in _dsp_pair(dsps):
            try:
                hs = [dsp_header(open(os.path.join(dp, f), 'rb').read(0x60)) for f in grp]
            except OSError:
                continue
            if all(hs):
                songs.append({'file': os.path.relpath(os.path.join(dp, grp[0]), files), 'kind': 'dsp', 'offset': 0,
                              'size': sum(os.path.getsize(os.path.join(dp, f)) for f in grp), 'rate': hs[0][2],
                              'channels': len(grp), 'frames': min(h[0] for h in hs), 'artist': '',
                              'title': _title(grp[0][:-5] if len(grp) == 2 else grp[0]).rstrip(' _-'),
                              'pair': [os.path.relpath(os.path.join(dp, f), files) for f in grp]})
    if any(t['kind'] == 'ssd' for t in songs):
        songs.sort(key=lambda t: (t['kind'] != 'ssd', t.pop('_n', 0)) if t['kind'] == 'ssd' else (True, 0))
    for t in songs:
        t['secs'] = round(t['frames'] / t['rate'], 1)
    return [t for t in songs if t['secs'] >= MIN_SECS]


def pcm_chunks(files, song, skip=0):
    p = os.path.join(files, song['file'])
    if song['kind'] == 'hps':
        return hps_pcm_chunks(p, skip)
    if song['kind'] == 'ast':
        return ast_pcm_chunks(p, skip)
    if song['kind'] == 'ssd':
        return ssd_pcm_chunks(p, skip)
    if song['kind'] == 'dsp':
        return dsp_pcm_chunks([os.path.join(files, q) for q in song.get('pair') or [song['file']]], skip)
    return adx_pcm_chunks(p, song['offset'], song['size'], skip)


def wav_stream(files, song, skip=0, frames=None):
    ""
    import eamusic
    ch, rate = song['channels'], song['rate']
    nfr = max(0, song['frames'] - skip)
    if frames is not None:
        nfr = min(nfr, frames)
    total = 44 + nfr * 2 * ch

    def gen():
        yield eamusic.wav_header(ch, rate, nfr)
        left = total - 44
        for chunk in pcm_chunks(files, song, skip):
            if left <= 0:
                break
            chunk = chunk[:left]; left -= len(chunk)
            yield chunk
        if left > 0:
            yield b'\0' * left
    return total, gen()


def main(a):
    if len(a) >= 2 and a[0] == 'playlist':
        songs = playlist(a[1])
        print(json.dumps(songs, indent=1))
        return 0 if songs else 1
    if len(a) >= 4 and a[0] == 'decode':
        songs = playlist(a[1])
        i = int(a[2])
        if not 0 <= i < len(songs):
            sys.stderr.write(f'discmusic.py: error: song {i} of {len(songs)}\n'); return 1
        frames = int(float(a[4]) * songs[i]['rate']) if len(a) > 4 else None
        n, gen = wav_stream(a[1], songs[i], 0, frames)
        with open(a[3], 'wb') as f:
            for c in gen:
                f.write(c)
        print(f'{a[3]}: {songs[i]["title"]} ({n} bytes)'); return 0
    if a and a[0] in ('playlist', 'decode'):
        sys.stderr.write(f'discmusic.py: error: {a[0]} needs more arguments (see discmusic.py --help)\n'); return 2
    print(__doc__)
    return 2 if a else 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    sys.exit(main(sys.argv[1:]))
